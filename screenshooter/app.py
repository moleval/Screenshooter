"""
Модуль: app.py
Описание: Главное окно приложения ScreenshotApp.
          Создаёт тулбары с инструментами аннотаций, кнопки захвата,
          управляет горячими клавишами. Интегрирует настройки, системный трей
          и темы оформления.
"""

import sys
import os
import time
import ctypes
import ctypes.wintypes
from PyQt5 import sip
from PyQt5.QtCore import Qt, QRectF, QTimer, pyqtSignal, QDir, QSettings, QEvent, QSize
from PyQt5.QtGui import QPixmap, QPainter, QImage, QColor, QIcon, QKeySequence, QGuiApplication
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QGraphicsScene, QGraphicsPixmapItem, QActionGroup,
                             QAction, QFileDialog, QMessageBox, QApplication, QSizePolicy, QDialog,
                             QStyle, QMenu, QLabel, QShortcut, QTextBrowser)

from .constants import clamp_annotation_scale
from .screen_capture import ScreenCapture
from .capture.virtual_screen import grab_screen_physical
from .export import Exporter
from .adaptive_enhancer import EnhancerOptions, enhance_image, is_dark_autocad_scheme
from .view import EditorView
from .widgets.thickness import ThicknessWidget
from .widgets.color_palette import ColorPaletteWidget
from .widgets.icon_manager import IconManager
from .settings import AppSettings
from .settings_dialog import SettingsDialog
from .utils import load_app_icon
from .theme import theme_manager
from .controllers.crop_cursor_factory import CropCursorFactory
from .ui.layout_metrics import (
    MAIN_LAYOUT_MARGIN,
    MAIN_LAYOUT_SPACING,
    TOP_ACTIONS_SPACING,
    WINDOW_MIN_HEIGHT,
    WINDOW_INITIAL_WIDTH,
    WINDOW_INITIAL_HEIGHT,
    TOOLBAR_CONTROL_HEIGHT,
    MAIN_ACTION_ICON_SIZE,
)
from .ui.annotation_toolbar import AnnotationToolbar
from .ui.image_toolbar import ImageToolbar
from .ui.options_toolbar import OptionsToolbar
from .ui.editor_toolbar_strip import EditorToolbarStrip
from .help_content import HELP_HTML


class ScreenshotApp(QMainWindow):
    capture_monitor_requested = pyqtSignal()
    capture_window_requested = pyqtSignal()
    capture_region_requested = pyqtSignal()

    # Нативное сообщение Windows: двойной клик по заголовку окна
    WM_NCLBUTTONDBLCLK = 0x00A3

    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle("Скриншотер с редактором")
        self.setGeometry(100, 100, WINDOW_INITIAL_WIDTH, WINDOW_MIN_HEIGHT)
        self.setMinimumHeight(WINDOW_MIN_HEIGHT)

        self.settings = settings if settings is not None else AppSettings()
        self.tray_manager = None

        theme_manager.set_theme(self.settings.theme)
        theme_manager.apply(QApplication.instance())

        self.setWindowIcon(load_app_icon())

        self._force_quit = False
        self._hotkey_manager = None
        self._saved_window_state = None
        self._window_state_before_fullscreen = None

        cw = QWidget()
        self.setCentralWidget(cw)
        layout = QVBoxLayout(cw)
        layout.setContentsMargins(MAIN_LAYOUT_MARGIN, MAIN_LAYOUT_MARGIN,
                                  MAIN_LAYOUT_MARGIN, MAIN_LAYOUT_MARGIN)
        layout.setSpacing(MAIN_LAYOUT_SPACING)

        top_actions_widget = QWidget()
        top_actions_layout = QHBoxLayout(top_actions_widget)
        top_actions_layout.setContentsMargins(0, 0, 0, 0)
        top_actions_layout.setSpacing(TOP_ACTIONS_SPACING)

        left_group_widget = QWidget()
        left_group_layout = QHBoxLayout(left_group_widget)
        left_group_layout.setContentsMargins(0, 0, 0, 0)
        left_group_layout.setSpacing(6)

        self.undo_btn = QPushButton()
        self.undo_btn.setIcon(IconManager.icon("undo", size=MAIN_ACTION_ICON_SIZE))
        self.undo_btn.setToolTip("Отменить")
        self.undo_btn.clicked.connect(self.undo_action)
        left_group_layout.addWidget(self.undo_btn)

        self.redo_btn = QPushButton()
        self.redo_btn.setIcon(IconManager.icon("redo", size=MAIN_ACTION_ICON_SIZE))
        self.redo_btn.setToolTip("Повторить")
        self.redo_btn.clicked.connect(self.redo_action)
        left_group_layout.addWidget(self.redo_btn)

        self.capture_buttons = []
        screens = QGuiApplication.screens()
        for index, screen in enumerate(screens):
            icon_name = "screen-1" if index == 0 else "screen-2"
            button = QPushButton()
            button.setIcon(IconManager.icon(icon_name, size=MAIN_ACTION_ICON_SIZE))
            button.setToolTip(f"Экран {index + 1}")
            button.clicked.connect(
                lambda checked=False, current_screen=screen:
                self.capture_screen(current_screen))
            self.capture_buttons.append(button)
            left_group_layout.addWidget(button)

        self.clear_btn = QPushButton()
        self.clear_btn.setIcon(
            IconManager.icon("clear", size=MAIN_ACTION_ICON_SIZE)
        )
        self.clear_btn.setToolTip("Очистить")
        self.clear_btn.clicked.connect(self.clear_scene_action)
        left_group_layout.addWidget(self.clear_btn)

        top_actions_layout.addWidget(left_group_widget)
        top_actions_layout.addStretch(1)

        self.scene = QGraphicsScene()
        self.view = EditorView(self.scene)
        self.view.set_annotation_scale(self.settings.annotation_scale)
        self.view.zoomChangedByWheel.connect(self._on_view_zoom_changed)
        self.view.zoom_widget.zoomChanged.connect(self.set_zoom)

        self.capture = ScreenCapture(self)
        self.exporter = Exporter(self.view, self.scene, self.settings)
        self.exporter.load_save_directory_from_settings()

        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.activated.connect(self._on_undo_shortcut)
        self.redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self.redo_shortcut.activated.connect(self._on_redo_shortcut)
        self.paste_shortcut = QShortcut(QKeySequence("Ctrl+V"), self)
        self.paste_shortcut.activated.connect(self._on_paste_shortcut)

        # Шорткаты полноэкранного режима
        self.fullscreen_shortcut_f11 = QShortcut(QKeySequence("F11"), self)
        self.fullscreen_shortcut_f11.activated.connect(self.toggle_fullscreen)
        self.fullscreen_shortcut_ctrl_enter = QShortcut(QKeySequence("Ctrl+Return"), self)
        self.fullscreen_shortcut_ctrl_enter.activated.connect(self.toggle_fullscreen)

        # Шорткат для справки
        self.help_shortcut = QShortcut(QKeySequence("F1"), self)
        self.help_shortcut.activated.connect(self.show_help)

        self.crop_buttons_widget = QWidget()
        crop_buttons_layout = QHBoxLayout(self.crop_buttons_widget)
        crop_buttons_layout.setContentsMargins(0, 0, 0, 0)
        crop_buttons_layout.setSpacing(6)

        self.apply_crop_btn = QPushButton("Применить")
        self.apply_crop_btn.setFixedWidth(80)
        self.apply_crop_btn.setObjectName("applyCropBtn")
        self.apply_crop_btn.clicked.connect(self.view.apply_crop)
        crop_buttons_layout.addWidget(self.apply_crop_btn)

        self.cancel_crop_btn = QPushButton("Отмена")
        self.cancel_crop_btn.setFixedWidth(60)
        self.cancel_crop_btn.setObjectName("cancelCropBtn")
        self.cancel_crop_btn.clicked.connect(self.view.cancel_crop_mode)
        crop_buttons_layout.addWidget(self.cancel_crop_btn)

        self.crop_buttons_widget.setVisible(False)
        top_actions_layout.addWidget(self.crop_buttons_widget)
        top_actions_layout.addStretch(1)

        right_group_widget = QWidget()
        right_group_layout = QHBoxLayout(right_group_widget)
        right_group_layout.setContentsMargins(0, 0, 0, 0)
        right_group_layout.setSpacing(6)

        self.copy_btn = QPushButton()
        self.copy_btn.setIcon(IconManager.icon("clipboard-paste", size=MAIN_ACTION_ICON_SIZE))
        self.copy_btn.setToolTip("В буфер")
        self.copy_btn.clicked.connect(self.copy_to_clipboard)
        right_group_layout.addWidget(self.copy_btn)

        self.insert_file_btn = QPushButton()
        self.insert_file_btn.setIcon(IconManager.icon("image-plus", size=MAIN_ACTION_ICON_SIZE))
        self.insert_file_btn.setToolTip("Вставить файл")
        self.insert_file_btn.clicked.connect(self.insert_image_from_file)
        right_group_layout.addWidget(self.insert_file_btn)

        self.insert_clipboard_btn = QPushButton()
        self.insert_clipboard_btn.setIcon(IconManager.icon("clipboard-copy", size=MAIN_ACTION_ICON_SIZE))
        self.insert_clipboard_btn.setToolTip("Из буфера")
        self.insert_clipboard_btn.clicked.connect(self.insert_image_from_clipboard)
        right_group_layout.addWidget(self.insert_clipboard_btn)

        self.save_as_btn = QPushButton()
        self.save_as_btn.setIcon(IconManager.icon("save-all", size=MAIN_ACTION_ICON_SIZE))
        self.save_as_btn.setToolTip("Сохранить как")
        self.save_as_btn.clicked.connect(self.save_image)
        right_group_layout.addWidget(self.save_as_btn)

        self.quick_save_btn = QPushButton()
        self.quick_save_btn.setIcon(IconManager.icon("save", size=MAIN_ACTION_ICON_SIZE))
        self.quick_save_btn.setToolTip("Сохранить")
        self.quick_save_btn.clicked.connect(self.quick_save)
        self.quick_save_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.quick_save_btn.customContextMenuRequested.connect(self.show_quick_save_menu)
        right_group_layout.addWidget(self.quick_save_btn)

        # Кнопка печати — стандартный системный диалог принтера.
        self.print_btn = QPushButton()
        self.print_btn.setIcon(IconManager.icon("printer", size=MAIN_ACTION_ICON_SIZE))
        self.print_btn.setToolTip("Печать")
        self.print_btn.clicked.connect(self.print_image)
        right_group_layout.addWidget(self.print_btn)

        # Кнопка настроек
        self.settings_btn = QPushButton()
        self.settings_btn.setIcon(IconManager.icon("settings", size=MAIN_ACTION_ICON_SIZE))
        self.settings_btn.setToolTip("Настройки")
        self.settings_btn.clicked.connect(self.show_settings)
        right_group_layout.addWidget(self.settings_btn)

        # Кнопка справки
        self.help_btn = QPushButton()
        self.help_btn.setIcon(IconManager.icon("help", size=MAIN_ACTION_ICON_SIZE))
        self.help_btn.setToolTip("Справка (F1)")
        self.help_btn.clicked.connect(self.show_help)
        right_group_layout.addWidget(self.help_btn)

        top_actions_layout.addWidget(right_group_widget)
        layout.addWidget(top_actions_widget)

        # Фиксируем высоту кнопок MainActionBar = 26 px
        main_action_buttons = (
            self.undo_btn,
            self.redo_btn,
            *self.capture_buttons,
            self.clear_btn,
            self.copy_btn,
            self.insert_file_btn,
            self.insert_clipboard_btn,
            self.save_as_btn,
            self.quick_save_btn,
            self.print_btn,
            self.settings_btn,
            self.help_btn,
        )
        for btn in main_action_buttons:
            btn.setFixedSize(TOOLBAR_CONTROL_HEIGHT, TOOLBAR_CONTROL_HEIGHT)
            btn.setIconSize(QSize(MAIN_ACTION_ICON_SIZE, MAIN_ACTION_ICON_SIZE))

        # Кнопки crop тоже высотой 26
        self.apply_crop_btn.setFixedHeight(TOOLBAR_CONTROL_HEIGHT)
        self.cancel_crop_btn.setFixedHeight(TOOLBAR_CONTROL_HEIGHT)

        self.top_actions_widget = top_actions_widget

        self.view.history.stack.canUndoChanged.connect(self._update_undo_buttons)
        self.view.history.stack.canRedoChanged.connect(self._update_undo_buttons)
        self._update_undo_buttons()

        self.thickness_widget = ThicknessWidget()
        self.thickness_widget.valueChanged.connect(self.change_width)
        self.color_palette = ColorPaletteWidget()
        self.color_palette.colorSelected.connect(self.set_color_from_palette)

        self.view.shape_mode_widget.modeChanged.connect(self._on_shape_mode_changed_for_color)

        action_group = QActionGroup(self)
        action_group.setExclusive(True)

        pointer_action = self._create_tool_action(
            "Выбор", None, action_group,
            icon=IconManager.icon("pointer"),
            tooltip="Выделение")
        line_action = self._create_tool_action(
            "Линия", 'line', action_group,
            icon=IconManager.icon("line"),
            tooltip="Линия")
        rect_action = self._create_tool_action(
            "Контур", 'rect', action_group,
            icon=IconManager.icon("rect"),
            tooltip="Контур")
        ellipse_action = self._create_tool_action(
            "Эллипс", 'ellipse', action_group,
            icon=IconManager.icon("ellipse"),
            tooltip="Эллипс")
        arrow_action = self._create_tool_action(
            "Стрелка", 'arrow', action_group,
            icon=IconManager.icon("arrow"),
            tooltip="Стрелка")
        text_action = self._create_tool_action(
            "Текст", 'text', action_group,
            icon=IconManager.icon("text"),
            tooltip="Текст")

        self.pointer_action = pointer_action
        self.line_action = line_action
        self.rect_action = rect_action
        self.ellipse_action = ellipse_action
        self.arrow_action = arrow_action
        self.text_action = text_action

        annotation_actions = [
            pointer_action, line_action, rect_action,
            ellipse_action, arrow_action, text_action
        ]

        crop_action = QAction("Обрезать", self)
        crop_action.setCheckable(True)
        crop_action.setIcon(IconManager.icon("crop"))
        crop_action.setToolTip("Обрезать изображение")
        crop_action.triggered.connect(self._on_crop_action_triggered)

        rotate_cw_action = QAction("Повернуть", self)
        rotate_cw_action.setIcon(IconManager.icon("rotate-cw"))
        rotate_cw_action.setToolTip("Повернуть на 90° по часовой")
        rotate_cw_action.triggered.connect(lambda: self._rotate_image(90))

        rotate_ccw_action = QAction("Повернуть", self)
        rotate_ccw_action.setIcon(IconManager.icon("rotate-ccw"))
        rotate_ccw_action.setToolTip("Повернуть на 90° против часовой")
        rotate_ccw_action.triggered.connect(lambda: self._rotate_image(-90))

        blur_action = QAction("Размыть", self)
        blur_action.setCheckable(True)
        blur_action.setIcon(IconManager.icon("blur"))
        blur_action.setToolTip("Размыть область")
        blur_action.triggered.connect(self._on_blur_action_triggered)

        trim_action = QAction("Убрать поля", self)
        trim_action.setIcon(IconManager.icon("trim"))
        trim_action.setToolTip("Убрать лишние белые поля")
        trim_action.triggered.connect(self._on_trim_action_triggered)

        self.crop_action = crop_action
        self.rotate_cw_action = rotate_cw_action
        self.rotate_ccw_action = rotate_ccw_action
        self.blur_action = blur_action
        self.trim_action = trim_action

        image_actions = [blur_action, crop_action, rotate_cw_action, rotate_ccw_action]

        annotation_toolbar = AnnotationToolbar(annotation_actions)
        image_toolbar = ImageToolbar(image_actions)
        options_toolbar = OptionsToolbar(self.thickness_widget, self.color_palette)

        editor_toolbar_strip = EditorToolbarStrip(
            annotation_toolbar,
            image_toolbar,
            options_toolbar,
            trim_action=trim_action,
            parent=cw
        )

        self.editor_toolbar_strip = editor_toolbar_strip

        layout.addWidget(editor_toolbar_strip)
        layout.addWidget(self.view)

        self.pointer_action.setChecked(True)
        self._sync_palette_to_tool(None)

        self.color_palette.set_current_color(QColor("#D25145"))
        self.screenshot_pixmap = None
        # Текущая подложка уже обработана при захвате и не должна
        # повторно проходить через enhancer при экспорте.
        self._background_enhanced = False
        self._captured_window_is_autocad = False
        self.user_zoomed = False
        self.thickness_widget.set_value_silent(self.view.get_current_width())
        self.view.widget_manager.update_info_widget_content(
            self.view.current_pen_color, self.view.pen_width)

        self.statusBar().hide()

        self.scene.selectionChanged.connect(self._on_scene_selection_changed)
        QTimer.singleShot(0, self.view.update_text_format_widget_visibility)

        self.capture_monitor_requested.connect(self.capture_monitor)
        self.capture_window_requested.connect(self.capture_window)
        self.capture_region_requested.connect(self.capture_region)

        self.view.crop_mode_changed.connect(self._on_crop_mode_changed)
        self.view.blur_mode_changed.connect(self._on_blur_mode_changed)
        self.view.background_changed.connect(self._update_image_actions_enabled)

        self._update_image_actions_enabled()

        self._update_window_minimum_width()

        # Устанавливаем стартовую ширину равной минимальной,
        # чтобы убрать зазор между ImageToolbar и OptionsToolbar
        self.resize(self.minimumWidth(), self.height())
        self.view.setFocus()

        # Фильтр для перехвата ДЩЛКМ по полю в режиме предпросмотра
        self.view.installEventFilter(self)

    # --------------------------------------------------------------
    # Динамическое вычисление минимальной ширины окна
    # --------------------------------------------------------------
    def _update_window_minimum_width(self):
        self.ensurePolished()
        self.top_actions_widget.ensurePolished()
        self.editor_toolbar_strip.ensurePolished()
        self.top_actions_widget.updateGeometry()
        self.editor_toolbar_strip.updateGeometry()
        central_layout = self.centralWidget().layout()
        central_layout.activate()

        main_action_min = self.top_actions_widget.minimumSizeHint().width()
        strip_min = self.editor_toolbar_strip.minimumSizeHint().width()

        other_min = 0
        for i in range(central_layout.count()):
            item = central_layout.itemAt(i)
            if item.widget() and item.widget() is not self.view:
                other_min = max(other_min, item.widget().minimumSizeHint().width())

        content_min = max(main_action_min, strip_min, other_min)

        margins = central_layout.contentsMargins()
        left = margins.left()
        right = margins.right()
        min_width = content_min + left + right

        self.setMinimumWidth(min_width)

        if self.width() < min_width:
            self.resize(min_width, self.height())

    # --------------------------------------------------------------
    # Режим предпросмотра (для раскладки 5+ окон)
    # --------------------------------------------------------------
    def set_preview_mode(self, preview):
        """Скрывает/показывает тулбары и плавающие виджеты
        для режима предпросмотра."""
        self.top_actions_widget.setVisible(not preview)
        self.editor_toolbar_strip.setVisible(not preview)
        self.view.zoom_widget.setVisible(not preview)
        self.view.info_widget.setVisible(not preview)

        if not preview:
            # При показе: принудительно активируем лейаут и перерисовываем
            self.centralWidget().layout().activate()
            self.top_actions_widget.raise_()
            self.editor_toolbar_strip.raise_()
            self.update()

    # --------------------------------------------------------------
    # Двойной клик по заголовку окна (разворот из предпросмотра)
    # --------------------------------------------------------------
    def nativeEvent(self, eventType, message):
        """Перехватывает двойной клик по системному заголовку окна."""
        if eventType == b"windows_genericMSG":
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == self.WM_NCLBUTTONDBLCLK:
                    window_manager = getattr(self, "_window_manager", None)
                    if window_manager is not None:
                        visible = [w for w in window_manager.windows
                                   if w.isVisible()]
                        if len(visible) >= 5:
                            # ДЩЛКМ по заголовку: развернуть на весь экран
                            window_manager.expand_window(self, fullscreen=True)
                            return True, 0
            except Exception:
                pass

        return super().nativeEvent(eventType, message)

    # --------------------------------------------------------------
    # Двойной клик по полю (разворот из предпросмотра)
    # --------------------------------------------------------------
    def eventFilter(self, watched, event):
        """Перехватывает ДЩЛКМ по полю в режиме предпросмотра."""
        if watched is self.view and event.type() == QEvent.MouseButtonDblClick:
            window_manager = getattr(self, "_window_manager", None)
            if window_manager is not None:
                visible = [w for w in window_manager.windows if w.isVisible()]
                if len(visible) >= 5:
                    # ДЩЛКМ по полю: переместить в центр
                    window_manager.expand_window(self, fullscreen=False)
                    return True
        return super().eventFilter(watched, event)

    # --------------------------------------------------------------
    # Вспомогательный метод создания tool action
    # --------------------------------------------------------------
    def _create_tool_action(self, text, tool_name, group, icon=None, tooltip=None):
        act = QAction(text, self)
        act.setCheckable(True)
        if icon:
            act.setIcon(icon)
        if tooltip:
            act.setToolTip(tooltip)
        act.triggered.connect(lambda: self.set_tool(tool_name))
        group.addAction(act)
        return act

    # --------------------------------------------------------------
    # Синхронизация палитры с инструментом
    # --------------------------------------------------------------
    def _sync_palette_to_tool(self, tool_name):
        if tool_name == 'text':
            new_color = QColor("#F9D556")
        elif tool_name == 'rect':
            new_color = QColor("#F9D556") if self.view.shape_mode == 'filled' else QColor("#D25145")
        else:
            new_color = QColor("#D25145")

        self.view.current_pen_color = new_color
        self.color_palette.set_current_color(new_color)
        self.view.widget_manager.update_info_widget_content(new_color, self.view.pen_width)

    def _on_shape_mode_changed_for_color(self, mode):
        if self.view.current_tool == 'rect':
            self._sync_palette_to_tool('rect')

    # --------------------------------------------------------------
    # Интеграция с системным треем
    # --------------------------------------------------------------
    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange and self.isMinimized():
            self._saved_window_state = self.windowState()
            QTimer.singleShot(0, self.hide)
            if self.tray_manager is not None:
                self.tray_manager.show_message(
                    "Скриншотер",
                    "Приложение свернуто в трей"
                )
        super().changeEvent(event)

    def show_from_tray(self):
        if self._saved_window_state and (self._saved_window_state & Qt.WindowMaximized):
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        self.settings.save()
        event.accept()

    def quit_app(self):
        self._force_quit = True
        self.settings.save()
        QApplication.quit()

    def is_empty(self):
        return self.view.background_item is None or sip.isdeleted(self.view.background_item)

    def has_no_pasted_images(self):
        if self.is_empty():
            return False
        from .items.pasted_image_item import PastedImageItem
        return not any(isinstance(item, PastedImageItem)
                       for item in self.scene.items())

    # --------------------------------------------------------------
    # Применение темы
    # --------------------------------------------------------------
    def _refresh_theme_icons(self):
        icon_names = {
            "pointer_action": "pointer",
            "line_action": "line",
            "rect_action": "rect",
            "ellipse_action": "ellipse",
            "arrow_action": "arrow",
            "text_action": "text",
            "crop_action": "crop",
            "rotate_cw_action": "rotate-cw",
            "rotate_ccw_action": "rotate-ccw",
            "blur_action": "blur",
            "trim_action": "trim",
        }
        for attr_name, icon_name in icon_names.items():
            action = getattr(self, attr_name, None)
            if action is not None:
                action.setIcon(IconManager.icon(icon_name))

        for button, icon_name in (
            (self.undo_btn, "undo"),
            (self.redo_btn, "redo"),
            *[(button, "screen-1" if index == 0 else "screen-2")
              for index, button in enumerate(self.capture_buttons)],
            (self.clear_btn, "clear"),
            (self.copy_btn, "clipboard-paste"),
            (self.insert_file_btn, "image-plus"),
            (self.insert_clipboard_btn, "clipboard-copy"),
            (self.save_as_btn, "save-all"),
            (self.quick_save_btn, "save"),
            (self.print_btn, "printer"),
            (self.settings_btn, "settings"),
            (self.help_btn, "help"),
        ):
            button.setIcon(IconManager.icon(icon_name, size=MAIN_ACTION_ICON_SIZE))

        self.color_palette.palette_btn.setIcon(
            IconManager.icon("palette", size=18)
        )
        self.color_palette.eyedropper_btn.setIcon(
            IconManager.icon("pipette", size=18)
        )

    def apply_annotation_scale(self, scale):
        """Применяет масштаб аннотаций к представлению и виджетам ширины."""
        scale = clamp_annotation_scale(scale, 1.0)
        if sip.isdeleted(self.view):
            return
        self.view.set_annotation_scale(scale)
        self.thickness_widget.set_value_silent(self.view.get_current_width())

    def apply_theme(self, theme_key: str, persist=True, show_status=True):
        theme_manager.set_theme(theme_key)
        theme_manager.apply(QApplication.instance())
        self._refresh_theme_icons()
        self.view.update_theme_colors()
        self.view.image_editor.status_bar_manager.reset_to_normal()
        CropCursorFactory.reset()

        if show_status:
            theme_names = {"light": "Светлая", "dark": "Тёмная", "system": "Системная"}
            label = theme_names.get(theme_key, theme_key)
            self.view.show_status_message(f"Тема: {label}", 2000)

        self._update_window_minimum_width()
        if persist:
            self.settings.set_theme(theme_key)

    def apply_theme_to_all_windows(self, theme_key, persist=False,
                                   status_window=None):
        """Применяет тему ко всем открытым редакторам приложения."""
        windows = []
        window_manager = getattr(self, "_window_manager", None)
        if window_manager is not None:
            windows = list(window_manager.windows)
        if self not in windows:
            windows.append(self)
        for window in windows:
            try:
                if hasattr(window, 'apply_theme'):
                    window.apply_theme(
                        theme_key,
                        persist=persist,
                        show_status=(window is status_window),
                    )
                else:
                    window.view.update_theme_colors()
                    window.view.image_editor.status_bar_manager.reset_to_normal()
                    window._update_window_minimum_width()
            except (RuntimeError, AttributeError):
                continue

    # --------------------------------------------------------------
    # Вставка изображений
    # --------------------------------------------------------------
    def open_image_path(self, path):
        """Открывает файл изображения, переданный из Проводника."""
        pixmap = QPixmap(os.path.abspath(path))
        if pixmap.isNull():
            QMessageBox.warning(self, "Не удалось открыть изображение",
                                f"Файл не поддерживается или недоступен:\n{path}")
            return False
        self.screenshot_pixmap = pixmap
        self._captured_window_is_autocad = False
        self.display_screenshot(source_is_autocad=False, apply_enhancer=False)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        return True

    def insert_image_from_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Вставить изображение",
            "",
            "Изображения (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                if self.view.background_item is None or sip.isdeleted(self.view.background_item):
                    self._background_enhanced = False
                    self.view.set_background_from_pixmap(pixmap)
                else:
                    self.view.add_pasted_image(pixmap)

    def insert_image_from_clipboard(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()

        if mime.hasImage():
            image = clipboard.image()
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                if not pixmap.isNull():
                    if self.view.background_item is None or sip.isdeleted(self.view.background_item):
                        self.view.set_background_from_pixmap(pixmap)
                    else:
                        self.view.add_pasted_image(pixmap)
                    return

        if mime.hasUrls():
            for url in mime.urls():
                local_path = url.toLocalFile()
                if local_path and os.path.isfile(local_path):
                    pixmap = QPixmap(local_path)
                    if not pixmap.isNull():
                        if self.view.background_item is None or sip.isdeleted(self.view.background_item):
                            self.view.set_background_from_pixmap(pixmap)
                        else:
                            self.view.add_pasted_image(pixmap)
                        return

        if mime.hasText():
            text = mime.text().strip()
            if text.startswith('file:///'):
                text = text[8:]
            text = os.path.normpath(text)
            if os.path.isfile(text):
                pixmap = QPixmap(text)
                if not pixmap.isNull():
                    if self.view.background_item is None or sip.isdeleted(self.view.background_item):
                        self.view.set_background_from_pixmap(pixmap)
                    else:
                        self.view.add_pasted_image(pixmap)
                    return

        self.view.show_status_message("Не удалось вставить изображение из буфера.", 5000)

    # --------------------------------------------------------------
    # Очистка сцены
    # --------------------------------------------------------------
    def clear_scene_action(self):
        has_bg = self.view.background_item is not None and not sip.isdeleted(self.view.background_item)
        has_items = len(self.view.scene().items()) > 0

        if not has_bg and not has_items:
            return

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Очистить сцену")
        msg_box.setText("Вы уверены, что хотите очистить сцену?")
        msg_box.setInformativeText("Все изображения, аннотации и история будут удалены.")
        msg_box.setIcon(QMessageBox.Question)

        yes_btn = msg_box.addButton("Да", QMessageBox.YesRole)
        no_btn = msg_box.addButton("Нет", QMessageBox.NoRole)

        yes_btn.setMinimumSize(60, 24)
        no_btn.setMinimumSize(60, 24)

        msg_box.setDefaultButton(yes_btn)

        yes_btn.setFocus()
        msg_box.exec_()

        if msg_box.clickedButton() == yes_btn:
            self.view.clear_scene()
            window_manager = getattr(self, "_window_manager", None)
            if window_manager is not None:
                window_manager.mark_window_reusable(self)
            self._update_image_actions_enabled()
            self._update_undo_buttons()

    # --------------------------------------------------------------
    # Активация кнопок тулбара изображения
    # --------------------------------------------------------------
    def _update_image_actions_enabled(self):
        has_bg = self.view.background_item is not None and not sip.isdeleted(self.view.background_item)
        self.crop_action.setEnabled(has_bg)
        self.rotate_cw_action.setEnabled(has_bg)
        self.rotate_ccw_action.setEnabled(has_bg)
        self.blur_action.setEnabled(has_bg)
        self.trim_action.setEnabled(has_bg)
        self.print_btn.setEnabled(has_bg)

    # --------------------------------------------------------------
    # Обработчики режимов изображения
    # --------------------------------------------------------------
    def _on_crop_action_triggered(self):
        if self.view.blur_mode:
            self.view.cancel_blur_mode()
        if self.view.crop_mode:
            self.view.cancel_crop_mode()
        else:
            self.view.start_crop_mode()
            self.pointer_action.setChecked(True)

    def _on_trim_action_triggered(self):
        if self.view.blur_mode:
            self.view.cancel_blur_mode()
        if self.view.crop_mode:
            self.view.cancel_crop_mode()
        self.pointer_action.setChecked(True)
        self.view.trim_white_fields()
        self.view.viewport().update()

    def _on_blur_action_triggered(self):
        if self.view.crop_mode:
            self.view.cancel_crop_mode()
        if self.view.blur_mode:
            self.view.cancel_blur_mode()
        else:
            self.pointer_action.setChecked(True)
            self.view.start_blur_mode()

    def _on_crop_mode_changed(self, active):
        self.crop_action.setChecked(active)
        self.crop_buttons_widget.setVisible(active)
        if active:
            self.blur_action.setChecked(False)

    def _on_blur_mode_changed(self, active):
        self.blur_action.setChecked(active)
        if active:
            self.crop_action.setChecked(False)

    def _rotate_image(self, angle):
        if self.view.blur_mode:
            self.view.cancel_blur_mode()
        if self.view.crop_mode:
            self.view.cancel_crop_mode()
        self.pointer_action.setChecked(True)
        self.view.rotate_image(angle)
        if self.view.background_item:
            self.view.setSceneRect(QRectF(self.view.background_item.pixmap().rect()))
        self.view.viewport().update()

    # --------------------------------------------------------------
    # Undo/Redo и горячие клавиши
    # --------------------------------------------------------------
    def _on_undo_shortcut(self):
        from PyQt5.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
        widget = QApplication.focusWidget()
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return
        if self.view.active_text_item and self.view.active_text_item._editable:
            return
        self.undo_action()

    def _on_redo_shortcut(self):
        from PyQt5.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
        widget = QApplication.focusWidget()
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return
        if self.view.active_text_item and self.view.active_text_item._editable:
            return
        self.redo_action()

    def _on_paste_shortcut(self):
        from PyQt5.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
        widget = QApplication.focusWidget()
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return
        if self.view.active_text_item and self.view.active_text_item._editable:
            return

        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()

        if mime.hasFormat("application/x-screenshooter-internal"):
            if self.view.clipboard_controller.has_clipboard:
                self.view.clipboard_controller.paste()
            else:
                self.view.show_status_message("Буфер обмена пуст", 3000)
            return

        if mime.hasImage() or mime.hasUrls() or mime.hasText():
            self.insert_image_from_clipboard()
            return

        if self.view.clipboard_controller.has_clipboard:
            self.view.clipboard_controller.paste()
        else:
            self.view.show_status_message("Буфер обмена пуст", 3000)

    def undo_action(self):
        self.view.undo()

    def redo_action(self):
        self.view.redo()

    def _update_undo_buttons(self):
        try:
            if hasattr(self, 'view') and self.view and hasattr(self.view, 'history'):
                self.undo_btn.setEnabled(self.view.history.can_undo())
                self.redo_btn.setEnabled(self.view.history.can_redo())
            else:
                self.undo_btn.setEnabled(False)
                self.redo_btn.setEnabled(False)
        except (RuntimeError, AttributeError):
            self.undo_btn.setEnabled(False)
            self.redo_btn.setEnabled(False)

    # --------------------------------------------------------------
    # Захват экрана — делегирование в ScreenCapture
    # --------------------------------------------------------------
    def capture_screen(self, screen=None):
        """Снимок выбранного экрана вставляется в текущую подложку."""
        if screen is None:
            self.capture.capture_screen(screen)
            return

        hotkey_manager = self._hotkey_manager
        if hotkey_manager is not None:
            hotkey_manager.capture_specific_screen_into_window(screen, self)
            return

        # Запасной путь: если менеджер горячих клавиш ещё не подключён,
        # снимаем экран напрямую и добавляем его как обычное изображение.
        pixmap = grab_screen_physical(screen)
        if pixmap.isNull():
            return

        if self.view.background_item is None or sip.isdeleted(self.view.background_item):
            self.view.set_background_from_pixmap(pixmap)
        else:
            self.view.add_pasted_image(pixmap, screen_capture=True)

    def capture_monitor(self):
        if self.capture.is_capturing():
            return
        self.capture.capture_monitor()

    def capture_window(self):
        if self.capture.is_capturing():
            return
        self.capture.capture_window()

    def capture_region(self):
        if self.capture.is_capturing():
            return
        self.capture.capture_region()

    # --------------------------------------------------------------
    # Экспорт — делегирование в Exporter
    # --------------------------------------------------------------
    def render_scene_to_image(self):
        return self.exporter.render_scene_to_image()

    def save_image(self):
        self.exporter.save_image()

    def copy_to_clipboard(self):
        self.exporter.copy_to_clipboard()

    def quick_save(self):
        self.exporter.quick_save()

    def print_image(self):
        """Печатает текущий результат через системный диалог принтера."""
        self.exporter.print_image()

    def choose_save_directory(self):
        return self.exporter.choose_save_directory()

    def show_quick_save_menu(self, pos):
        self.exporter.show_quick_save_menu(pos, self.quick_save_btn)

    # --------------------------------------------------------------
    # Отображение скриншота
    # --------------------------------------------------------------
    def _prepare_captured_pixmap(self):
        """Применяет enhancer к свежему скриншоту до показа в редакторе."""
        self._background_enhanced = False
        if self.screenshot_pixmap is None or self.screenshot_pixmap.isNull():
            return

        color_mode = getattr(self.settings, "enhancer_color_mode", "auto")
        enhancer_enabled = getattr(self.settings, "enhancer_enabled", False)

        # В режиме «Автоматически» AutoCAD с тёмной схемой переводим
        # в монохромное инвертированное представление. Светлая схема
        # AutoCAD и обычные окна сохраняют исходную цветовую схему.
        if color_mode == "auto" and self._captured_window_is_autocad:
            if is_dark_autocad_scheme(self.screenshot_pixmap.toImage()):
                color_mode = "monochrome"

        # Явный монохромный режим по-прежнему разрешён только для AutoCAD.
        if color_mode == "monochrome" and not self._captured_window_is_autocad:
            color_mode = "auto"

        if not enhancer_enabled and color_mode != "monochrome":
            return
        options = EnhancerOptions(
            enabled=True,
            scale=getattr(self.settings, "enhancer_scale", "auto"),
            text=getattr(self.settings, "enhancer_text", True),
            lines=getattr(self.settings, "enhancer_lines", True),
            ui=getattr(self.settings, "enhancer_ui", True),
            geometry=getattr(self.settings, "enhancer_geometry", True),
            color_mode=color_mode,
        )
        enhanced = enhance_image(self.screenshot_pixmap.toImage(), options)
        if enhanced is not None and not enhanced.isNull():
            self.screenshot_pixmap = QPixmap.fromImage(enhanced)
            self._background_enhanced = True

    def display_screenshot(self, source_is_autocad=False, apply_enhancer=True):
        self._captured_window_is_autocad = bool(source_is_autocad)
        if apply_enhancer:
            self._prepare_captured_pixmap()
        else:
            self._background_enhanced = False
        self.view.clear_pasted_images()
        self.scene.clear()
        self.view.active_text_item = None
        self.view.history.clear()

        # Сбрасываем ссылки на фоновое изображение
        self.view.image_editor.background_item = None
        self.view.image_editor.crop_target_item = None

        item = QGraphicsPixmapItem(self.screenshot_pixmap)
        item.setTransformationMode(Qt.SmoothTransformation)

        item.setAcceptedMouseButtons(Qt.NoButton)
        item.setZValue(-1000)

        self.scene.addItem(item)
        self.view.set_background_item(item)

        self.view.setSceneRect(QRectF(self.screenshot_pixmap.rect()))
        self.view.auto_fit = True
        self.user_zoomed = False
        self.view.fitInView(item, Qt.KeepAspectRatio)
        scale = self.view.transform().m11() * 100
        self.view.zoom_widget.set_zoom(scale)

        if self.screenshot_pixmap:
            w = self.screenshot_pixmap.width()
            h = self.screenshot_pixmap.height()
            self.view.set_resolution_text(f"{w}×{h}")
        else:
            self.view.set_resolution_text("")

        self.crop_action.setChecked(False)
        self.blur_action.setChecked(False)
        self.crop_buttons_widget.setVisible(False)

        self._update_image_actions_enabled()

    # --------------------------------------------------------------
    # Прочие методы
    # --------------------------------------------------------------
    def set_tool(self, tn):
        self.view.set_tool(tn)
        self.thickness_widget.set_value_silent(self.view.get_current_width())
        self._sync_palette_to_tool(tn)
        self.view.setFocus()

    def activate_pointer_tool(self):
        """Переключает окно на инструмент выделения (указатель)."""
        self.pointer_action.setChecked(True)
        self.set_tool(None)

    def change_width(self, v):
        transform = self.view.transform()
        self.view.auto_fit = False
        self.view.set_pen_width(v)
        self.view.setFocus()
        self.view.setTransform(transform)

    def set_color_from_palette(self, c):
        transform = self.view.transform()
        self.view.auto_fit = False
        self.view.set_pen_color(c)
        self.view.setFocus()
        self.view.setTransform(transform)

    def set_zoom(self, p, anchor_pos=None):
        self.user_zoomed = True
        self.view.auto_fit = False
        p = max(10.0, min(400.0, float(p)))
        scale = p / 100.0

        # Shift+колёсико должно масштабировать относительно центра подложки,
        # а не относительно курсора. Иначе при прокрутке у края окна подложка
        # визуально "уезжает" в сторону. Для кнопок/ползунка без anchor_pos
        # сохраняем текущий центр вида.
        if anchor_pos is not None:
            background = self.view.image_editor.background_item
            if background is not None and not sip.isdeleted(background):
                anchor_scene_pos = background.sceneBoundingRect().center()
            else:
                anchor_scene_pos = self.view.mapToScene(anchor_pos)
        else:
            anchor_scene_pos = self.view.mapToScene(
                self.view.viewport().rect().center())

        self.view.resetTransform()
        self.view.scale(scale, scale)
        self.view.centerOn(anchor_scene_pos)
        self.view.zoom_widget.set_zoom(p)

    def _on_view_zoom_changed(self, p, anchor_pos=None):
        self.set_zoom(p, anchor_pos)

    def _on_scene_selection_changed(self):
        if sip.isdeleted(self.scene):
            return
        self.view.update_text_format_widget_visibility()
        sel = self.scene.selectedItems()
        self.thickness_widget.set_value_silent(self.view.get_current_width())
        if not sel:
            self.color_palette.set_current_color(self.view.current_pen_color)

    def delete_selected(self):
        self.view.delete_selected()

    def toggle_fullscreen(self):
        """Переключает полноэкранный режим без артефактов."""
        if self.isFullScreen():
            # Выход из полноэкранного режима
            was_maximized = bool(int(self._window_state_before_fullscreen) & int(Qt.WindowMaximized))
            self._window_state_before_fullscreen = None

            # Отключаем обновление окна, чтобы скрыть промежуточные состояния
            self.setUpdatesEnabled(False)
            # Снимаем полноэкранный режим
            self.setWindowState(self.windowState() & ~Qt.WindowFullScreen)
            # Отложенно восстанавливаем нужное состояние
            QTimer.singleShot(0, lambda: self._restore_after_fullscreen(was_maximized))
        else:
            # Вход в полноэкранный режим
            self._window_state_before_fullscreen = self.windowState()
            self.setUpdatesEnabled(True)
            self.showFullScreen()

    def _restore_after_fullscreen(self, was_maximized):
        """Восстанавливает состояние окна после выхода из fullscreen."""
        if was_maximized:
            self.setWindowState(Qt.WindowMaximized)
        else:
            self.setWindowState(Qt.WindowNoState)
        self.setUpdatesEnabled(True)

    def show_settings(self):
        """Открывает окно настроек приложения."""
        previous_theme = self.settings.theme
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec_() == QDialog.Accepted:
            selected_theme = self.settings.theme
            if selected_theme != previous_theme:
                self.apply_theme_to_all_windows(
                    selected_theme, persist=False, status_window=self)
            self._update_window_minimum_width()
            if self.tray_manager is not None:
                self.tray_manager.update_windows_menu()

    def show_help(self):
        """Отображает окно справки."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Справка")
        dialog.resize(560, 480)

        # Убираем кнопку "?" в заголовке окна
        dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        # Убираем рамку/линию у самого диалога
        dialog.setStyleSheet("QDialog { border: none; }")

        layout = QVBoxLayout(dialog)
        text_browser = QTextBrowser()
        text_browser.setOpenExternalLinks(True)

        # Убираем рамку текстового поля
        text_browser.setFrameShape(QTextBrowser.NoFrame)
        text_browser.setStyleSheet("QTextBrowser { border: none; }")

        text_browser.setHtml(HELP_HTML)
        layout.addWidget(text_browser)

        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(dialog.accept)
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(close_btn)
        layout.addLayout(button_layout)

        dialog.exec_()