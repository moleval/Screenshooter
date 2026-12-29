"""
Модуль: theme.py
Описание: Менеджер тем оформления приложения.
          Централизованное хранилище цветов, стилей и QSS.
          Поддерживает светлую, тёмную и системную темы.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication


class ThemeManager:
    """Управляет темами оформления приложения."""

    @staticmethod
    def detect_system_theme() -> str:
        """Возвращает фактическую системную тему Windows."""
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) != 0 else "dark"
        except (ImportError, OSError, TypeError, ValueError):
            return "light"

    COLORS_LIGHT = {
        'window_bg': QColor(240, 240, 240),
        'panel_bg': QColor(240, 240, 240),
        'text': QColor(51, 51, 51),
        'text_light': QColor(255, 255, 255),
        'border': QColor(200, 200, 200),
        'selection_bg': QColor(176, 212, 241),
        'selection_border': QColor(0, 90, 158),

        'btn_bg': QColor(250, 250, 250),
        'btn_hover': QColor(228, 228, 228),
        'btn_pressed': QColor(205, 205, 205),
        'btn_text': QColor(51, 51, 51),
        'btn_green': QColor(76, 175, 80),
        'btn_red': QColor(244, 67, 54),

        'editor_bg': QColor(199, 210, 223),

        'crop_bg': QColor(90, 90, 90),
        'crop_overlay': QColor(0, 0, 0, 120),
        'crop_rect': QColor(0, 120, 215),
        'crop_label_text': QColor(51, 51, 51),
        'crop_label_bg': QColor(255, 255, 255, 180),
        'crop_cursor_outline': QColor(255, 255, 255),
        'crop_cursor_line': QColor(0, 0, 0),
        'annotation_handle': QColor(0, 120, 215),

        'status_normal_bg': QColor(255, 255, 255, 180),
        'status_normal_text': QColor(51, 51, 51),
        'status_crop_bg': QColor(0, 0, 0, 180),
        'status_crop_text': QColor(255, 255, 255),

        'float_bg': QColor(255, 255, 255, 200),
        'float_border': QColor(80, 80, 80, 180),

        'text_bg_white': QColor(255, 255, 255, 200),
        'text_bg_black': QColor(0, 0, 0, 200),

        'rubber_band': QColor(255, 200, 0),

        # --- EditorToolbarStrip и разделители ---
        'strip_bg': QColor(245, 245, 245),
        'strip_border': QColor(200, 200, 200),
        'separator_line': QColor(200, 200, 200),
        'tool_btn_hover': QColor(0, 0, 0, 20),
    }

    COLORS_DARK = {
        'window_bg': QColor(83, 83, 83),
        'panel_bg': QColor(83, 83, 83),
        'text': QColor(255, 255, 255),
        'text_light': QColor(255, 255, 255),
        'border': QColor(155, 155, 155),
        'selection_bg': QColor(0, 90, 158),
        'selection_border': QColor(176, 212, 241),

        'btn_bg': QColor(70, 70, 70),
        'btn_hover': QColor(115, 115, 115),
        'btn_pressed': QColor(130, 130, 130),
        'btn_text': QColor(255, 255, 255),
        'btn_green': QColor(76, 175, 80),
        'btn_red': QColor(244, 67, 54),

        'editor_bg': QColor(135, 135, 135),

        'crop_bg': QColor(50, 50, 50),
        'crop_overlay': QColor(0, 0, 0, 150),
        'crop_rect': QColor(0, 150, 255),
        'crop_label_text': QColor(220, 220, 220),
        'crop_label_bg': QColor(0, 0, 0, 180),
        'crop_cursor_outline': QColor(255, 255, 255),
        'crop_cursor_line': QColor(0, 0, 0),
        'annotation_handle': QColor(0, 150, 255),

        'status_normal_bg': QColor(60, 60, 60, 200),
        'status_normal_text': QColor(220, 220, 220),
        'status_crop_bg': QColor(0, 0, 0, 180),
        'status_crop_text': QColor(255, 255, 255),

        'float_bg': QColor(240, 240, 240),
        'float_border': QColor(80, 80, 80),

        'text_bg_white': QColor(255, 255, 255, 200),
        'text_bg_black': QColor(0, 0, 0, 200),

        'rubber_band': QColor(255, 255, 0),

        # --- EditorToolbarStrip и разделители ---
        'strip_bg': QColor(70, 70, 70),
        'strip_border': QColor(100, 100, 100),
        'separator_line': QColor(120, 120, 120),
        'tool_btn_hover': QColor(255, 255, 255, 25),
    }

    def __init__(self, theme_key: str = 'light'):
        self._theme_key = theme_key
        self._effective_theme = self._resolve_theme(theme_key)

    @classmethod
    def _resolve_theme(cls, theme_key: str) -> str:
        if theme_key == 'system':
            return cls.detect_system_theme()
        return theme_key if theme_key in ('light', 'dark') else 'light'

    @property
    def current_theme(self) -> str:
        return self._theme_key

    @property
    def effective_theme(self) -> str:
        return self._effective_theme

    def set_theme(self, theme_key: str):
        self._theme_key = theme_key
        self._effective_theme = self._resolve_theme(theme_key)

    def get_color(self, key: str) -> QColor:
        if self._effective_theme == 'dark':
            return self.COLORS_DARK.get(key, QColor(0, 0, 0))
        return self.COLORS_LIGHT.get(key, QColor(0, 0, 0))

    def get_rgba(self, key: str) -> str:
        color = self.get_color(key)
        return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"

    def get_qss(self) -> str:
        c = {k: self.get_color(k).name() for k in self.COLORS_LIGHT.keys()}

        selection_bg = self.get_color('selection_bg')
        selection_border = self.get_color('selection_border')
        text_bg_white = self.get_color('text_bg_white')
        text_bg_black = self.get_color('text_bg_black')
        tool_btn_hover = self.get_rgba('tool_btn_hover')

        return f"""
        QMainWindow {{
            background-color: {c['window_bg']};
        }}

        QDialog {{
            background-color: {c['window_bg']};
            color: {c['text']};
        }}
        QMessageBox {{
            background-color: {c['window_bg']};
            color: {c['text']};
        }}
        QMessageBox QLabel {{
            color: {c['text']};
            background: transparent;
        }}
        QMessageBox QPushButton {{
            background-color: {c['btn_bg']};
            color: {c['btn_text']};
            border: 1px solid {c['border']};
            border-radius: 3px;
            padding: 4px 8px;
        }}
        QMessageBox QPushButton:hover {{
            background-color: {c['btn_hover']};
        }}
        QMessageBox QPushButton:pressed {{
            background-color: {c['btn_pressed']};
        }}

        /* ===== EditorToolbarStrip (новая плоская панель) ===== */
        QWidget#editorToolbarStrip {{
            background-color: {c['strip_bg']};
            border: none;
        }}

        /* ===== ToolbarSeparator (линия разделителя) ===== */
        QFrame#toolbarSeparatorLine {{
            background-color: {c['separator_line']};
            border: none;
            max-width: 1px;
        }}

        /* ===== QToolButton (общий для QToolBar и QWidget-контейнеров) ===== */
        QToolButton {{
            padding: 2px;
            margin: 0px;
            spacing: 0px;
            font-size: 8pt;
            background-color: transparent;
            border: none;
            color: {c['text']};
        }}
        QToolButton:hover {{
            background-color: {tool_btn_hover};
        }}
        QToolButton:checked {{
            background-color: {selection_bg.name()};
            border: 2px solid {selection_border.name()};
            border-radius: 4px;
        }}

        /* ===== QPushButton ===== */
        QPushButton {{
            background-color: {c['btn_bg']};
            color: {c['btn_text']};
            border: 1px solid {c['border']};
            border-radius: 3px;
            padding: 4px 8px;
        }}
        QPushButton:hover {{
            background-color: {c['btn_hover']};
        }}
        QPushButton:pressed {{
            background-color: {c['btn_pressed']};
        }}
        QPushButton:checked {{
            background-color: {selection_bg.name()};
            border: 2px solid {selection_border.name()};
        }}
        QPushButton#applyCropBtn {{
            background-color: {c['btn_green']};
            color: {c['text_light']};
            border: none;
        }}
        QPushButton#applyCropBtn:hover {{
            background-color: #45a049;
        }}
        QPushButton#applyCropBtn:pressed {{
            background-color: #3d8b40;
        }}
        QPushButton#cancelCropBtn {{
            background-color: {c['btn_red']};
            color: {c['text_light']};
            border: none;
        }}
        QPushButton#cancelCropBtn:hover {{
            background-color: #d32f2f;
        }}
        QPushButton#cancelCropBtn:pressed {{
            background-color: #b71c1c;
        }}
        QPushButton#bgWhiteBtn {{
            background-color: rgba({text_bg_white.red()}, {text_bg_white.green()}, {text_bg_white.blue()}, {text_bg_white.alpha()});
            border: 1px solid gray;
            border-radius: 8px;
        }}
        QPushButton#bgWhiteBtn:checked {{
            border: 2px solid {selection_border.name()};
        }}
        QPushButton#bgBlackBtn {{
            background-color: rgba({text_bg_black.red()}, {text_bg_black.green()}, {text_bg_black.blue()}, {text_bg_black.alpha()});
            border: 1px solid gray;
            border-radius: 8px;
        }}
        QPushButton#bgBlackBtn:checked {{
            border: 2px solid {selection_border.name()};
        }}
        QPushButton#bgNoneBtn {{
            background-color: transparent;
            border: 1px solid gray;
            border-radius: 8px;
            font-size: 18px;
            color: {c['text']};
        }}
        QPushButton#bgNoneBtn:checked {{
            border: 2px solid {selection_border.name()};
        }}

        /* ===== QLineEdit ===== */
        QLineEdit {{
            background-color: {c['btn_bg']};
            color: {c['text']};
            border: 1px solid {c['border']};
            border-radius: 2px;
            padding: 2px;
        }}

        /* ===== QComboBox ===== */
        QComboBox {{
            background-color: {c['btn_bg']};
            color: {c['text']};
            border: 1px solid {c['border']};
            border-radius: 2px;
            padding: 2px 6px;
            min-height: 22px;
        }}
        QComboBox:hover {{
            background-color: {c['btn_hover']};
        }}
        QComboBox:disabled {{
            background-color: {c['btn_bg']};
            color: {c['border']};
        }}
        QComboBox QAbstractItemView {{
            background-color: {c['btn_bg']};
            color: {c['text']};
            border: 1px solid {c['border']};
            selection-background-color: {selection_bg.name()};
            selection-color: {c['text']};
            outline: 0;
        }}

        /* ===== QColorDialog numeric values ===== */
        QSpinBox, QDoubleSpinBox {{
            background-color: {c['btn_bg']};
            color: {c['text']};
            border: 1px solid {c['border']};
            border-radius: 2px;
        }}
        QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {{
            background-color: transparent;
            color: {c['text']};
        }}

        /* ===== QSlider ===== */
        QSlider::groove:horizontal {{
            background: {selection_bg.name()};
            height: 6px;
        }}
        QSlider::handle:horizontal {{
            background: {c['btn_bg']};
            border: 1px solid {c['border']};
            width: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }}

        /* ===== QGraphicsView ===== */
        QGraphicsView {{
            border: none;
            border-radius: 0;
        }}

        /* ===== QToolTip ===== */
        QToolTip {{
            background-color: {c['panel_bg']};
            color: {c['text']};
            border: 1px solid {c['border']};
            padding: 2px;
        }}
        """

    def apply(self, app: QApplication):
        app.setStyleSheet(self.get_qss())
        palette = QPalette()
        palette.setColor(QPalette.Window, self.get_color('window_bg'))
        palette.setColor(QPalette.WindowText, self.get_color('text'))
        palette.setColor(QPalette.Base, self.get_color('panel_bg'))
        palette.setColor(QPalette.AlternateBase, self.get_color('panel_bg'))
        palette.setColor(QPalette.Text, self.get_color('text'))
        palette.setColor(QPalette.Button, self.get_color('btn_bg'))
        palette.setColor(QPalette.ButtonText, self.get_color('btn_text'))
        palette.setColor(QPalette.Highlight, self.get_color('selection_bg'))
        palette.setColor(QPalette.HighlightedText, self.get_color('text'))
        app.setPalette(palette)


# Глобальный экземпляр менеджера тем
theme_manager = ThemeManager()