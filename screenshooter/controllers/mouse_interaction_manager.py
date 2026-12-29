"""
Модуль: controllers/mouse_interaction_manager.py
Описание: Диспетчер событий мыши для EditorView.

Реализована маршрутизация:
  blur → crop → blur_outside → manipulation → text → drawing
  и централизованная отмена (handle_cancel).
"""

from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import QColor, QFont

from ..items import TextItem
from ..items.blur_region_item import BlurRegionItem
from ..history import AddItemCommand


class MouseInteractionManager:
    """Отвечает только за маршрутизацию событий мыши между обработчиками."""

    def __init__(self, view, blur_controller, image_editor, manipulation_controller,
                 annotation_resize_controller=None):
        self.view = view
        self.blur_controller = blur_controller
        self.image_editor = image_editor
        self.manipulation_controller = manipulation_controller
        self.annotation_resize_controller = annotation_resize_controller

    def _annotation_resize_press(self, event) -> bool:
        controller = self.annotation_resize_controller
        if controller is None:
            return False
        return controller.handle_mouse_press(event)

    def _annotation_resize_move(self, event) -> bool:
        controller = self.annotation_resize_controller
        if controller is None:
            return False
        return controller.handle_mouse_move(event)

    def _annotation_resize_release(self, event) -> bool:
        controller = self.annotation_resize_controller
        if controller is None:
            return False
        return controller.handle_mouse_release(event)

    def handle_press(self, event) -> bool:
        """Обрабатывает нажатие мыши. Возвращает True, если событие поглощено."""
        if self.blur_controller.blur_mode:
            sp = self.view.mapToScene(event.pos())
            item = self.view._interactive_item_at(sp)
            li = self.view._item_for_manipulation(item) if item else None

            # В режиме blur ручки вставленного изображения имеют приоритет
            # над ручками зоны размытия. Иначе при совпадении координат
            # активная blur-рамка перехватывает resize картинки.
            is_image_handle = False
            for pasted in self.view.pasted_images:
                if pasted.isSelected() and pasted.handles:
                    if pasted.handles.hit_test(event.pos()):
                        is_image_handle = True
                        break

            is_blur_handle = False
            active_index = self.blur_controller.active_blur_index
            if active_index is not None and active_index < len(
                self.blur_controller.blur_region_items
            ):
                active_blur = self.blur_controller.blur_region_items[active_index]
                if active_blur.handles:
                    handle_id = active_blur.handles.hit_test(QPointF(event.pos()))
                    if handle_id:
                        is_blur_handle = True

            delegate_to_manipulation = False

            if is_image_handle:
                delegate_to_manipulation = True
            elif is_blur_handle:
                pass
            elif li is not None and not self.view._is_background_item(li):
                if isinstance(li, BlurRegionItem):
                    modifiers = event.modifiers()
                    is_ctrl = bool(modifiers & Qt.ControlModifier)
                    is_shift = bool(modifiers & Qt.ShiftModifier)

                    if is_ctrl or is_shift:
                        delegate_to_manipulation = True
                    else:
                        selected = self.view.scene().selectedItems()
                        non_bg_selected = [
                            it for it in selected
                            if not self.view._is_background_item(it)
                        ]
                        if len(non_bg_selected) > 1 and li.isSelected():
                            delegate_to_manipulation = True
                else:
                    delegate_to_manipulation = True

            if delegate_to_manipulation:
                if self.manipulation_controller.handle_mouse_press(event):
                    return True

            if self.blur_controller.handle_mouse_press(event):
                return True

        elif self.image_editor.crop_mode:
            if self.image_editor.handle_mouse_press(event):
                return True

        snap_controller = getattr(self.view, "annotation_snap_controller", None)
        drawing_sp = None
        drawing_snap_consumed = False
        event_button = (
            event.button()
            if hasattr(event, "button")
            else None
        )
        if (
            self.view.current_tool in ('rect', 'ellipse', 'arrow', 'line')
            and snap_controller is not None
            and event_button == Qt.LeftButton
        ):
            raw_sp = self.view.mapToScene(event.pos())
            snap_controller.begin()
            drawing_sp = snap_controller.snap_point(raw_sp)
            if snap_controller.active_target is not None:
                drawing_snap_consumed = True

        text_sp = None
        text_snap_consumed = False
        if (
            self.view.current_tool == 'text'
            and snap_controller is not None
            and event_button == Qt.LeftButton
        ):
            raw_sp = self.view.mapToScene(event.pos())
            hit = self.view.scene().itemAt(raw_sp, self.view.transform())
            hit_li = self.view._item_for_manipulation(hit) if hit else None
            active_text = getattr(self.view, "active_text_item", None)
            editing_text = (
                active_text is not None
                and getattr(active_text, "_editable", False)
            )
            if not isinstance(hit_li, TextItem) and not editing_text:
                snap_controller.begin()
                text_sp = snap_controller.snap_point(raw_sp)
                if snap_controller.active_target is not None:
                    text_snap_consumed = True
                if not text_snap_consumed:
                    snap_controller.clear()

        if not drawing_snap_consumed and not text_snap_consumed:
            if self._annotation_resize_press(event):
                if snap_controller is not None:
                    snap_controller.clear()
                return True

            if self.manipulation_controller.handle_mouse_press(event):
                if snap_controller is not None:
                    snap_controller.clear()
                return True

        # Text tool
        if self.view.current_tool == 'text':
            sp = text_sp if text_sp is not None else self.view.mapToScene(event.pos())
            if text_snap_consumed:
                item = None
                li = None
            else:
                item = self.view.scene().itemAt(sp, self.view.transform())
                li = self.view._item_for_manipulation(item) if item else None

            if isinstance(item, TextItem) and item._editable:
                return False

            if isinstance(li, TextItem):
                if (self.view.active_text_item is not None and
                        self.view.active_text_item is not li):
                    self.view._deactivate_active_text()
                return False
            else:
                if self.view.active_text_item and self.view.active_text_item._editable:
                    self.view._deactivate_active_text()
                if text_snap_consumed or li is None or self.view._is_background_item(li):
                    if self.view._first_click_after_activation:
                        ti = TextItem(self.view, bg_color=self.view.current_text_bg)
                        ti.setDefaultTextColor(QColor("#F9D556"))
                        font = QFont()
                        font.setPointSize(self.view.scaled_text_point_size())
                        ti.setFont(font)
                        placement = sp
                        if not text_snap_consumed and snap_controller is not None:
                            snap_controller.begin()
                            placement = snap_controller.snap_point(sp)
                        if snap_controller is not None:
                            snap_controller.clear()
                        ti.setPos(placement)
                        self.view.scene().addItem(ti)
                        self.view.active_text_item = ti
                        ti.setSelected(True)
                        ti.setEditable(True)
                        self.view._first_click_after_activation = False
                        self.view.history.push(AddItemCommand(self.view.scene(), ti))
                        return True
                if snap_controller is not None:
                    snap_controller.clear()
                return False

        # Drawing tools
        if self.view.current_tool in ('rect', 'ellipse', 'arrow', 'line'):
            sp = (
                drawing_sp
                if drawing_sp is not None
                else self.view.mapToScene(event.pos())
            )
            if not drawing_snap_consumed:
                existing = self.view._interactive_item_at(sp)
                if existing is not None and not self.view._is_background_item(existing):
                    return self.manipulation_controller.handle_mouse_press(event)

            if self.view._tool is not None:
                self.view.start_point = sp
                self.view.temp_item = self.view._tool.start_draw(sp)
                if self.view.temp_item:
                    self.view.scene().addItem(self.view.temp_item)
            return True

        return False

    def handle_move(self, event) -> bool:
        """Обрабатывает перемещение мыши. Возвращает True, если событие поглощено."""
        if not self.manipulation_controller._drag_items:
            if self.blur_controller.blur_mode:
                if self.blur_controller.handle_mouse_move(event):
                    return True
            elif self.image_editor.crop_mode:
                if self.image_editor.handle_mouse_move(event):
                    return True

            if not self.image_editor.crop_mode and not self.blur_controller.blur_mode:
                if self.blur_controller.handle_blur_region_move_outside(event):
                    return True

            if self._annotation_resize_move(event):
                return True

        if self.manipulation_controller.handle_mouse_move(event):
            return True

        # Drawing tools
        if (self.view.temp_item and self.view._tool is not None and
                self.view.current_tool not in ('text',)):
            # Обновление курсора теперь выполняется в EditorView после менеджера
            sp = self.view.mapToScene(event.pos())
            snap_controller = getattr(
                self.view, "annotation_snap_controller", None)
            if snap_controller is not None:
                snap_controller.ensure_prepared()
                sp = snap_controller.snap_point(sp)
            self.view._tool.update_draw(self.view.temp_item, sp, event.modifiers())
            return True

        return False

    def handle_release(self, event) -> bool:
        """Обрабатывает отпускание мыши. Возвращает True, если событие поглощено."""
        if not self.manipulation_controller._drag_items:
            if self.blur_controller.blur_mode:
                if self.blur_controller.handle_mouse_release(event):
                    return True
            elif self.image_editor.crop_mode:
                if self.image_editor.handle_mouse_release(event):
                    return True

            if (event.button() == Qt.LeftButton and
                    not self.image_editor.crop_mode and
                    not self.blur_controller.blur_mode):
                if self.blur_controller.handle_blur_region_release_outside(event):
                    return True

            if self._annotation_resize_release(event):
                return True

        if self.manipulation_controller.handle_mouse_release(event):
            return True

        # Drawing tools
        if (self.view.temp_item and event.button() == Qt.LeftButton and
                self.view._tool is not None and self.view.current_tool not in ('text',)):
            snap_controller = getattr(
                self.view, "annotation_snap_controller", None)
            if snap_controller is not None:
                snap_controller.ensure_prepared()
                snapped_sp = snap_controller.snap_point(
                    self.view.mapToScene(event.pos()))
                self.view._tool.update_draw(
                    self.view.temp_item, snapped_sp, event.modifiers())
            if self.view._tool.finish_draw(self.view.temp_item):
                self.view.scene().clearSelection()
                self.view.temp_item.setSelected(True)
                self.view.expand_background_to_content(margin=0)
                self.view.history.push(AddItemCommand(self.view.scene(), self.view.temp_item))
                if self.view.blur_controller.blur_regions:
                    self.view.blur_controller._force_blur_recompute()
                if self.view.background_item is not None:
                    self.view.set_scene_rect_preserving_view(self.view.background_item.sceneBoundingRect())
            else:
                self.view.scene().removeItem(self.view.temp_item)
            self.view.temp_item = None
            self.view.start_point = None
            if snap_controller is not None:
                snap_controller.clear()
            return True

        return False

    def handle_cancel(self) -> bool:
        """
        Отменяет наиболее специфичную активную операцию.

        Возвращает True, если состояние было изменено или операция отменена;
        False, если отменять нечего.
        """
        # 1. Незавершённая drawing operation (temp_item) отменяется первой,
        # но активный инструмент аннотации остаётся выбранным.
        if self.view.temp_item is not None:
            if self.view.temp_item.scene() is self.view.scene():
                self.view.scene().removeItem(self.view.temp_item)
            self.view.temp_item = None
            self.view.start_point = None
            snap_controller = getattr(
                self.view, "annotation_snap_controller", None)
            if snap_controller is not None:
                snap_controller.clear()
            return True

        # 2. Отмена режима обрезки
        if self.view.image_editor.crop_mode:
            self.view.image_editor.cancel_crop_mode()
            return True

        # 3. Отмена режима размытия
        if self.view.blur_controller.blur_mode:
            self.view.blur_controller.handle_blur_escape()
            return True

        # 4. Деактивация редактируемого текста
        if self.view.active_text_item is not None and self.view.active_text_item._editable:
            self.view._deactivate_active_text()
            return True

        # 5. Активный инструмент аннотации без рисования — переключение
        # на указатель/инструмент выделения.
        if self.view.current_tool is not None:
            window = self.view.window()
            activate_pointer = getattr(window, "activate_pointer_tool", None)
            if callable(activate_pointer):
                activate_pointer()
            else:
                self.view.set_tool(None)
            return True

        # 6. Снятие выделения с восстановлением временного инструмента
        selected = self.view.scene().selectedItems()
        if selected:
            self.view.scene().clearSelection()
            self.view.manipulation_controller._restore_tool_if_needed()
            return True

        return False