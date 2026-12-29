"""
Модуль: controllers/floating_widget_manager.py
Описание: Контроллер управления плавающими виджетами редактора.
          Управляет видимостью виджетов режимов, синхронизацией свойств
          выделенных элементов, применением стиля, статусным виджетом
          и обработчиками сигналов виджетов.
"""

from PyQt5 import sip
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPen, QColor, QFont
from PyQt5.QtWidgets import QGraphicsTextItem

from ..items import (RectangleItem, EllipseItem, FilledRectItem, CloudItem,
                     LineItem, WavyLineItem, ArrowItem, CurvedArrowItem,
                     DimensionItem, TextItem)
from ..items.pasted_image_item import PastedImageItem
from ..constants import clamp_font_point_size
from ..history import (ChangePenCommand, ChangeHeadTypeCommand,
                       ChangeBrushCommand, ChangeImageOpacityCommand)
from ..theme import theme_manager


class FloatingWidgetManager:
    """
    Управляет плавающими виджетами редактора:
    видимость, синхронизация свойств, применение стиля, статусный виджет,
    обработчики сигналов виджетов.
    """

    def __init__(self, view):
        self.view = view

        # Статусный виджет
        self._resolution_text = ""
        self._status_timer = QTimer(view)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._restore_status_label)

        # Подключаем сигналы виджетов
        view.zoom_widget.zoomChanged.connect(self._on_zoom_widget_changed)
        view.zoom_widget.fitRequested.connect(self._fit_to_view)
        view.text_format_widget.bgChanged.connect(self._on_text_bg_changed)
        view.shape_mode_widget.modeChanged.connect(self._on_shape_mode_changed)
        view.ellipse_mode_widget.modeChanged.connect(self._on_ellipse_mode_changed)
        view.arrow_mode_widget.modeChanged.connect(self._on_arrow_mode_changed)
        view.arrow_head_widget.headTypeChanged.connect(self._on_arrow_head_type_changed)
        view.line_mode_widget.modeChanged.connect(self._on_line_mode_changed)
        view.image_opacity_widget.opacityChanged.connect(self._on_image_opacity_changed)
        view.image_opacity_widget.editingFinished.connect(self._finish_image_opacity_change)
        self._image_opacity_old_values = None

    # ==============================================================
    # Обработчики сигналов виджетов
    # ==============================================================

    def _on_zoom_widget_changed(self, p):
        self.view.zoomChangedByWheel.emit(p, None)

    def _fit_to_view(self):
        view = self.view
        bg = view.image_editor.background_item
        if bg is not None and not sip.isdeleted(bg) and bg.scene() is view.scene():
            view.fitInView(bg, Qt.KeepAspectRatio)
        elif view.scene() and view.scene().items():
            view.fitInView(view.scene().itemsBoundingRect(), Qt.KeepAspectRatio)
        else:
            view.resetTransform()
        view.auto_fit = False
        scale = view.transform().m11() * 100
        view.zoom_widget.set_zoom(scale)

    def _on_text_bg_changed(self, m):
        view = self.view
        view.current_text_bg = (
            QColor(255, 255, 255, 200) if m == 'white' else
            QColor(0, 0, 0, 200) if m == 'black' else None)
        if view.active_text_item:
            view.active_text_item.bg_color = view.current_text_bg
            view.active_text_item.update()
        else:
            for item in view.scene().selectedItems():
                if isinstance(item, TextItem):
                    item.bg_color = view.current_text_bg
                    item.update()

    def _on_shape_mode_changed(self, m):
        self.view.shape_mode = m

    def _on_ellipse_mode_changed(self, m):
        self.view.ellipse_mode = m

    def _on_arrow_mode_changed(self, m):
        self.view.arrow_mode = m

    def _on_arrow_head_type_changed(self, kind):
        if kind not in ('triangle', 'barbed', 'dot'):
            return
        self.view.arrow_head_type = kind
        self.view.arrow_head_widget.set_current_head_type(kind)
        selected = self.view.scene().selectedItems()
        if len(selected) == 1 and isinstance(selected[0], (ArrowItem, CurvedArrowItem)):
            item = selected[0]
            old_kind = item.head_type()
            if old_kind != kind:
                self.view.history.push(ChangeHeadTypeCommand(item, old_kind, kind))

    def _on_line_mode_changed(self, m):
        self.view.line_mode = m

    def _selected_images(self):
        return [item for item in self.view.scene().selectedItems()
                if isinstance(item, PastedImageItem)]

    def update_image_opacity_widget(self):
        images = self._selected_images()
        widget = self.view.image_opacity_widget
        if not images:
            widget.setVisible(False)
            return
        values = {item.get_image_opacity() for item in images}
        widget.set_opacity(next(iter(values)) if len(values) == 1 else 100)
        widget.setVisible(True)
        widget.raise_()

    def _on_image_opacity_changed(self, value):
        images = self._selected_images()
        if not images:
            return
        if self._image_opacity_old_values is None:
            self._image_opacity_old_values = [item.get_image_opacity() for item in images]
        for item in images:
            item.set_image_opacity(value)

    def _finish_image_opacity_change(self):
        images = self._selected_images()
        old_values = self._image_opacity_old_values
        self._image_opacity_old_values = None
        if not images or old_values is None:
            return
        new_value = images[0].get_image_opacity()
        if all(old == new_value for old in old_values):
            return
        self.view.history.push(ChangeImageOpacityCommand(images, old_values, new_value))

    # ==============================================================
    # Статусный виджет
    # ==============================================================

    def _apply_normal_status_style(self):
        """Применяет обычный (нетематический) стиль к статусной метке."""
        label = self.view.status_label
        if label is None:
            return
        normal_bg = theme_manager.get_color('status_normal_bg')
        normal_text = theme_manager.get_color('status_normal_text')
        label.setStyleSheet(
            f"background-color: rgba({normal_bg.red()}, {normal_bg.green()}, "
            f"{normal_bg.blue()}, {normal_bg.alpha()});"
            f" color: rgba({normal_text.red()}, {normal_text.green()}, "
            f"{normal_text.blue()}, {normal_text.alpha()});"
            " border-radius: 6px; padding: 4px 8px;"
        )

    def set_resolution_text(self, text):
        """Устанавливает текст разрешения в статусный виджет."""
        self._resolution_text = text
        self._apply_normal_status_style()
        self.view.status_label.setText(text)
        self.view.status_label.setToolTip(text if text else "")
        self.view.status_label.setVisible(bool(text))
        self.view.layout_manager.update_status_label_position()

    def show_status_message(self, message, duration=15000):
        """Показывает сообщение на время, затем восстанавливает текст разрешения."""
        self._apply_normal_status_style()
        self.view.status_label.setText(message)
        self.view.status_label.setToolTip(message)
        self.view.status_label.setVisible(True)
        self.view.layout_manager.update_status_label_position()
        self._status_timer.start(duration)

    def _restore_status_label(self):
        """Восстанавливает текст разрешения после сообщения."""
        if self._resolution_text:
            self.set_resolution_text(self._resolution_text)
        else:
            self.view.status_label.setVisible(False)

    # ==============================================================
    # Видимость и синхронизация
    # ==============================================================

    def sync_selection_properties(self):
        """Синхронизирует свойства выделенного элемента с виджетами."""
        view = self.view
        sel = view.scene().selectedItems()
        if not sel:
            self.update_info_widget_content(view.current_pen_color, view.pen_width)
            return
        item = sel[0]
        color = None
        width = None
        if isinstance(item, QGraphicsTextItem):
            color = item.defaultTextColor()
            if isinstance(item, TextItem):
                point_size = item.font().pointSizeF()
                width = max(1, int(round(point_size / 4.0)))
        elif isinstance(item, (RectangleItem, EllipseItem, ArrowItem,
                               CurvedArrowItem, CloudItem, LineItem, WavyLineItem)):
            if hasattr(item, 'pen'):
                pen = item.pen()
                color = pen.color()
                width = max(1, int(round(pen.widthF())))
            elif hasattr(item, '_pen'):
                color = item._pen.color()
                width = max(1, int(round(item._pen.widthF())))
        elif isinstance(item, FilledRectItem):
            brush = item.brush()
            color = brush.color() if brush.style() == Qt.SolidPattern else QColor(255, 0, 0)
            width = 2
        elif isinstance(item, DimensionItem):
            color = item._pen.color()
            width = max(1, int(round(item._pen.widthF())))
        else:
            return
        if color and color.isValid():
            self.update_info_widget_content(color, width if width is not None else 0)
        else:
            self.update_info_widget_content(QColor(0, 0, 0), 0)

    def update_resolution_for_selection(self):
        """Обновляет статусную строку при изменении выделения."""
        view = self.view
        selected = view.scene().selectedItems()
        non_bg_selected = [it for it in selected if not view._is_background_item(it)]

        if len(non_bg_selected) > 1:
            count = len(non_bg_selected)
            self.set_resolution_text(f"Выбрано: {count}")
            return

        if len(non_bg_selected) == 1:
            item = non_bg_selected[0]
            from ..items.pasted_image_item import PastedImageItem
            if isinstance(item, PastedImageItem):
                pixmap = item.original_pixmap
                if pixmap is not None and not pixmap.isNull():
                    self.set_resolution_text(f"{pixmap.width()}×{pixmap.height()}")
                    return

        view.update_resolution_from_background()

    def update_floating_widgets_visibility(self):
        """Обновляет видимость плавающих виджетов."""
        view = self.view
        # Во время реального drag не переключаем панели: selectionChanged
        # может приходить несколько раз за один жест и давать заметное
        # мигание виджетов.
        if getattr(view, "_interaction_dragging", False):
            return
        view.shape_mode_widget.setVisible(False)
        view.image_opacity_widget.setVisible(False)
        view.ellipse_mode_widget.setVisible(False)
        view.arrow_mode_widget.setVisible(False)
        view.arrow_head_widget.setVisible(False)
        view.line_mode_widget.setVisible(False)
        view.text_format_widget.setVisible(False)

        if view.image_editor.crop_mode or view.blur_controller.blur_mode:
            view.layout_manager.update_all(immediate=True)
            return

        if view.active_text_item is not None:
            view.text_format_widget.setVisible(True)
            view.text_format_widget.raise_()
            view.layout_manager.update_all(immediate=True)
            return

        selected = view.scene().selectedItems()
        if selected and all(isinstance(item, PastedImageItem) for item in selected):
            self.update_image_opacity_widget()
        # Селектор наконечника доступен и при редактировании выделенной стрелки.
        if len(selected) == 1 and isinstance(selected[0], (ArrowItem, CurvedArrowItem)):
            view.arrow_head_widget.set_current_head_type(selected[0].head_type())
            view.arrow_head_widget.setVisible(True)
            view.arrow_head_widget.raise_()
            view.layout_manager.update_all(immediate=True)
            return

        if selected:
            all_text = all(isinstance(item, TextItem) for item in selected)
            if all_text:
                view.text_format_widget.setVisible(True)
                view.text_format_widget.raise_()
                view.layout_manager.update_all(immediate=True)
                return

        if view.current_tool == 'text':
            view.text_format_widget.setVisible(True)
            view.text_format_widget.raise_()
            view.layout_manager.update_all(immediate=True)
            return

        if selected:
            view.layout_manager.update_all(immediate=True)
            return

        active_tool = view.current_tool
        if active_tool is None:
            mc = view.manipulation_controller
            if mc.right_click_temp_pointer and mc.previous_tool_for_right_click:
                active_tool = mc.previous_tool_for_right_click
            elif mc.modifier_temp_pointer and mc.previous_tool_for_modifier:
                active_tool = mc.previous_tool_for_modifier

        if active_tool == 'rect':
            view.shape_mode_widget.setVisible(True)
            view.shape_mode_widget.raise_()
        elif active_tool == 'ellipse':
            view.ellipse_mode_widget.setVisible(True)
            view.ellipse_mode_widget.raise_()
        elif active_tool == 'arrow':
            view.arrow_mode_widget.setVisible(True)
            view.arrow_head_widget.setVisible(True)
            view.arrow_mode_widget.raise_()
            view.arrow_head_widget.raise_()
        elif active_tool == 'line':
            view.line_mode_widget.setVisible(True)
            view.line_mode_widget.raise_()

        view._update_pasted_image_handles()
        view.layout_manager.update_all(immediate=True)

    def update_info_widget_content(self, color, thickness):
        self.view.info_widget.set_info(color, thickness)
        QTimer.singleShot(0, self.view.layout_manager.update_info_widget_position)

    def update_text_format_widget_visibility(self):
        self.update_floating_widgets_visibility()

    # ==============================================================
    # Применение стиля и сеттеры
    # ==============================================================

    def apply_current_style_to_selected(self, pen_color=None, pen_width=None):
        view = self.view
        for item in view.scene().selectedItems():
            if isinstance(item, DimensionItem):
                if pen_color:
                    item.setPen(QPen(pen_color, item._pen.widthF()))
                if pen_width:
                    item.setPen(QPen(item._pen.color(), pen_width))
                continue
            if isinstance(item, TextItem):
                if pen_color:
                    item.setDefaultTextColor(pen_color)
                if pen_width:
                    font = item.font()
                    font.setPointSize(clamp_font_point_size(
                        pen_width * 4, minimum=1))
                    item.setFont(font)
                item.update()
                continue
            if isinstance(item, FilledRectItem):
                if pen_color:
                    old_brush = item.brush()
                    new_brush = QColor(pen_color.red(), pen_color.green(),
                                       pen_color.blue(), 80)
                    view.history.push(ChangeBrushCommand(item, old_brush, new_brush))
                continue
            if isinstance(item, (RectangleItem, EllipseItem, ArrowItem,
                                 CurvedArrowItem, CloudItem, LineItem, WavyLineItem)):
                current_pen = item.pen()
                new_color = pen_color if pen_color else current_pen.color()
                new_width = pen_width if pen_width else current_pen.widthF()
                new_pen = QPen(new_color, new_width)
                if isinstance(item, (RectangleItem, EllipseItem, CloudItem,
                                     LineItem, WavyLineItem)):
                    new_pen.setCapStyle(Qt.RoundCap)
                    new_pen.setJoinStyle(Qt.RoundJoin)
                    if isinstance(item, LineItem) and view.line_mode == 'dashed':
                        new_pen.setStyle(Qt.DashLine)
                elif isinstance(item, CurvedArrowItem):
                    new_pen.setCapStyle(Qt.RoundCap)
                    new_pen.setJoinStyle(Qt.RoundJoin)
                view.history.push(ChangePenCommand(item, current_pen, new_pen))

    def set_pen_color(self, c):
        view = self.view
        if view.scene().selectedItems():
            self.apply_current_style_to_selected(pen_color=c)
            self.sync_selection_properties()
        else:
            view.current_pen_color = c
            self.update_info_widget_content(view.current_pen_color, view.pen_width)

    def set_pen_width(self, w):
        view = self.view
        w = max(1, min(100, int(w)))
        if view.scene().selectedItems() or view.active_text_item:
            self.apply_current_style_to_selected(pen_width=w)
            self.sync_selection_properties()
        else:
            view.pen_width = w
            view.text_size = w
            self.update_info_widget_content(view.current_pen_color, view.pen_width)

    def set_text_size(self, v):
        view = self.view
        v = max(1, min(100, int(v)))
        view.text_size = v
        point_size = clamp_font_point_size(v * 4, minimum=1)
        st = self.get_selected_text_item()
        if st:
            font = st.font()
            font.setPointSize(point_size)
            st.setFont(font)
            st.update()
        if view.active_text_item and isinstance(view.active_text_item, TextItem):
            font = view.active_text_item.font()
            font.setPointSize(point_size)
            view.active_text_item.setFont(font)
            view.active_text_item.update()

    def set_text_bg(self, bg):
        self.view.current_text_bg = bg

    # ==============================================================
    # Геттеры
    # ==============================================================

    def get_selected_text_item(self):
        for item in self.view.scene().selectedItems():
            if isinstance(item, TextItem):
                return item
        return None

    def get_selected_dimension_item(self):
        for item in self.view.scene().selectedItems():
            if isinstance(item, DimensionItem):
                return item
        return None

    def get_current_width(self):
        view = self.view
        for item in view.scene().selectedItems():
            if isinstance(item, DimensionItem):
                return max(1, int(round(item._pen.widthF())))
            if isinstance(item, TextItem):
                return max(1, int(round(item.font().pointSizeF() / 4.0)))
            if isinstance(item, FilledRectItem):
                return 2
            if isinstance(item, (RectangleItem, EllipseItem, ArrowItem,
                                 CurvedArrowItem, CloudItem, LineItem,
                                 WavyLineItem)):
                if hasattr(item, 'pen'):
                    return max(1, int(round(item.pen().widthF())))
                if hasattr(item, '_pen'):
                    return max(1, int(round(item._pen.widthF())))
        if view.active_text_item:
            return max(1, int(round(
                view.active_text_item.font().pointSizeF() / 4.0)))
        if view.current_tool == 'text':
            return view.text_size
        return view.pen_width

    # ==============================================================
    # Работа с текстом
    # ==============================================================

    def remove_empty_text(self, item):
        view = self.view
        if item.scene():
            item.scene().removeItem(item)
        if view.active_text_item is item:
            view.active_text_item = None
        self.update_floating_widgets_visibility()

    def text_editing_finished(self, item):
        view = self.view
        if view.active_text_item is item:
            view.active_text_item = None
        if isinstance(item, TextItem):
            item._editable = False
            item.setTextInteractionFlags(Qt.NoTextInteraction)

        # После завершения редактирования текста фиксируем новую границу,
        # если текст оказался за пределами исходной подложки.
        view.expand_background_to_content(margin=0)
        # expand_background_to_content() сам синхронизирует sceneRect
        # с сохранением текущего вида; прямой setSceneRect здесь вызывал
        # скачок viewport после завершения редактирования текста.

        self.update_floating_widgets_visibility()