"""Диалог настроек Screenshooter."""

import os
import math

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .constants import MAX_ANNOTATION_SCALE


class SettingsDialog(QDialog):
    """Показывает пользовательские настройки и сохраняет их после подтверждения."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(460)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        layout = QVBoxLayout(self)

        general_group = QGroupBox("Основные")
        general_layout = QFormLayout(general_group)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Системная", "system")
        self.theme_combo.addItem("Светлая", "light")
        self.theme_combo.addItem("Тёмная", "dark")
        index = self.theme_combo.findData(self.settings.theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        general_layout.addRow("Тема:", self.theme_combo)

        save_layout = QHBoxLayout()
        self.save_directory_edit = QLineEdit(self.settings.save_directory)
        self.save_directory_edit.setPlaceholderText("По умолчанию")
        save_layout.addWidget(self.save_directory_edit, 1)
        self.browse_button = QPushButton("Выбрать…")
        self.browse_button.clicked.connect(self._choose_save_directory)
        save_layout.addWidget(self.browse_button)
        general_layout.addRow("Папка сохранения:", save_layout)

        self.autostart_check = QCheckBox("Запускать Screenshooter вместе с Windows")
        self.autostart_check.setChecked(self.settings.is_autostart_enabled())
        general_layout.addRow("Автозагрузка:", self.autostart_check)

        from .context_menu import is_context_menu_enabled
        self.context_menu_check = QCheckBox("Классическое контекстное меню")
        self.context_menu_check.setChecked(
            getattr(
                self.settings, "classic_menu_enabled",
                is_context_menu_enabled(),
            )
        )
        self.context_menu_check.setToolTip(
            "Добавляет пункт «Открыть в Скриншутере» для PNG, JPG, JPEG и BMP. "
            "Снятие галочки удаляет только этот пункт."
        )
        general_layout.addRow("Контекстное меню:", self.context_menu_check)

        self.modern_menu_check = QCheckBox("Современное контекстное меню Windows 11")
        self.modern_menu_check.setChecked(
            getattr(self.settings, "modern_menu_enabled", False)
        )
        self.modern_menu_check.setToolTip(
            "Сохраняет намерение использовать современное меню Windows 11. "
            "Регистрация выполняется отдельным подписанным установочным комплектом; "
            "изменение этой настройки само по себе не устанавливает и не удаляет MSIX."
        )
        general_layout.addRow("Интеграция Windows 11:", self.modern_menu_check)

        layout.addWidget(general_group)

        annotation_group = QGroupBox("Графические элементы")
        annotation_layout = QFormLayout(annotation_group)
        self.annotation_scale_combo = QComboBox()
        for value in (1.0, 2.0, 5.0, 10.0):
            self.annotation_scale_combo.addItem(f"×{int(value)}", value)
        self.annotation_scale_combo.addItem("Своё значение", "custom")
        current_scale = float(getattr(self.settings, 'annotation_scale', 1.0))
        preset_index = self.annotation_scale_combo.findData(current_scale)
        if preset_index >= 0:
            self.annotation_scale_combo.setCurrentIndex(preset_index)
            custom_text = ""
        else:
            self.annotation_scale_combo.setCurrentIndex(self.annotation_scale_combo.findData("custom"))
            custom_text = format(current_scale, 'g').replace('.', ',')
        self.annotation_scale_edit = QLineEdit(custom_text)
        self.annotation_scale_edit.setPlaceholderText("Например, 2,5")
        self.annotation_scale_edit.setToolTip("Непустое поле задаёт положительный коэффициент для новых аннотаций. Если оно пустое, используется выбранный пресет; для «Своё значение» — ×1.")
        self.annotation_scale_combo.currentIndexChanged.connect(
            self._on_annotation_scale_choice_changed
        )
        annotation_layout.addRow("Масштаб:", self.annotation_scale_combo)
        annotation_layout.addRow("Коэффициент:", self.annotation_scale_edit)
        layout.addWidget(annotation_group)

        enhancer_group = QGroupBox("Адаптивный улучшайзер")
        enhancer_layout = QFormLayout(enhancer_group)

        self.enhancer_enabled_check = QCheckBox("Использовать адаптивное улучшение")
        self.enhancer_enabled_check.setChecked(
            getattr(self.settings, "enhancer_enabled", True)
        )
        enhancer_layout.addRow(self.enhancer_enabled_check)

        self.enhancer_scale_combo = QComboBox()
        self.enhancer_scale_combo.addItem("Автоматически", "auto")
        self.enhancer_scale_combo.addItem("1,5×", 1.5)
        self.enhancer_scale_combo.addItem("2×", 2.0)
        self.enhancer_scale_combo.addItem("3×", 3.0)
        index = self.enhancer_scale_combo.findData(
            getattr(self.settings, "enhancer_scale", "auto")
        )
        if index >= 0:
            self.enhancer_scale_combo.setCurrentIndex(index)
        enhancer_layout.addRow("Масштаб:", self.enhancer_scale_combo)

        self.enhancer_text_check = QCheckBox("Текст")
        self.enhancer_text_check.setChecked(
            getattr(self.settings, "enhancer_text", True)
        )
        enhancer_layout.addRow("Оптимизация:", self.enhancer_text_check)

        self.enhancer_lines_check = QCheckBox("Тонкие линии")
        self.enhancer_lines_check.setChecked(
            getattr(self.settings, "enhancer_lines", True)
        )
        enhancer_layout.addRow("", self.enhancer_lines_check)

        self.enhancer_ui_check = QCheckBox("Интерфейс")
        self.enhancer_ui_check.setChecked(
            getattr(self.settings, "enhancer_ui", True)
        )
        enhancer_layout.addRow("", self.enhancer_ui_check)

        self.enhancer_geometry_check = QCheckBox("Геометрия")
        self.enhancer_geometry_check.setChecked(
            getattr(self.settings, "enhancer_geometry", True)
        )
        enhancer_layout.addRow("", self.enhancer_geometry_check)

        self.enhancer_color_combo = QComboBox()
        self.enhancer_color_combo.addItem("Автоматически", "auto")
        self.enhancer_color_combo.addItem("Сохранять оригинал", "original")
        self.enhancer_color_combo.addItem("Монохромное инвертированное", "monochrome")
        # Старое значение "invert" отображаем как новый монохромный режим.
        color_mode = getattr(self.settings, "enhancer_color_mode", "auto")
        if color_mode == "invert":
            color_mode = "monochrome"
        index = self.enhancer_color_combo.findData(color_mode)
        if index >= 0:
            self.enhancer_color_combo.setCurrentIndex(index)
        enhancer_layout.addRow("Цветовая схема AutoCAD:", self.enhancer_color_combo)

        layout.addWidget(enhancer_group)

        layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=self,
        )
        buttons.button(QDialogButtonBox.Ok).setText("Сохранить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_annotation_scale_choice_changed(self, _index):
        if self.annotation_scale_combo.currentData() != 'custom':
            self.annotation_scale_edit.clear()

    def _choose_save_directory(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            "Выберите папку для сохранения скриншотов",
            self.save_directory_edit.text() or os.path.expanduser("~"),
        )
        if directory:
            self.save_directory_edit.setText(directory)

    def _apply_annotation_scale(self, scale):
        """Применяет масштаб аннотаций ко всем открытым редакторам."""
        parent_view = getattr(self.parent(), 'view', None)
        if parent_view is not None:
            if hasattr(parent_view, 'set_annotation_scale'):
                parent_view.set_annotation_scale(scale)
            else:
                parent_view.annotation_scale = scale
        app = QApplication.instance()
        if app is None:
            return
        from .app import ScreenshotApp
        for widget in app.topLevelWidgets():
            if isinstance(widget, ScreenshotApp):
                widget.apply_annotation_scale(scale)

    def _accept(self):
        custom_text = self.annotation_scale_edit.text().strip()
        if custom_text:
            try:
                annotation_scale = float(custom_text.replace(',', '.'))
            except (TypeError, ValueError):
                annotation_scale = float('nan')
            if (not math.isfinite(annotation_scale)
                    or annotation_scale <= 0
                    or annotation_scale > MAX_ANNOTATION_SCALE):
                QMessageBox.warning(
                    self,
                    "Масштаб аннотаций",
                    "Введите положительное конечное число не больше "
                    f"{MAX_ANNOTATION_SCALE:g}, например 2,5.",
                )
                self.annotation_scale_edit.setFocus()
                return
        else:
            chosen = self.annotation_scale_combo.currentData()
            annotation_scale = 1.0 if chosen == 'custom' else float(chosen)

        theme = self.theme_combo.currentData()
        save_directory = self.save_directory_edit.text().strip()
        enhancer_enabled = self.enhancer_enabled_check.isChecked()
        enhancer_scale = self.enhancer_scale_combo.currentData()
        enhancer_text = self.enhancer_text_check.isChecked()
        enhancer_lines = self.enhancer_lines_check.isChecked()
        enhancer_ui = self.enhancer_ui_check.isChecked()
        enhancer_geometry = self.enhancer_geometry_check.isChecked()
        enhancer_color_mode = self.enhancer_color_combo.currentData()
        classic_enabled = self.context_menu_check.isChecked()
        modern_enabled = self.modern_menu_check.isChecked()

        old_classic_enabled = getattr(
            self.settings, 'classic_menu_enabled', False)
        from .context_menu import set_context_menu_enabled
        if not set_context_menu_enabled(classic_enabled):
            QMessageBox.warning(
                self,
                "Контекстное меню",
                "Не удалось изменить пункт контекстного меню Windows. "
                "Проверьте, что приложение запущено в Windows.",
            )
            return

        autostart_enabled = self.autostart_check.isChecked()
        if autostart_enabled != self.settings.is_autostart_enabled():
            if autostart_enabled:
                autostart_ok = self.settings.create_autostart_shortcut()
            else:
                autostart_ok = self.settings.remove_autostart_shortcut()
            if not autostart_ok:
                if old_classic_enabled != classic_enabled:
                    set_context_menu_enabled(old_classic_enabled)
                QMessageBox.warning(
                    self,
                    "Автозагрузка",
                    "Не удалось изменить ярлык автозагрузки Windows. "
                    "Проверьте права доступа и установку pywin32.",
                )
                return

        self.settings.annotation_scale = annotation_scale
        self.settings.theme = theme
        self.settings.save_directory = save_directory
        self.settings.enhancer_enabled = enhancer_enabled
        self.settings.enhancer_scale = enhancer_scale
        self.settings.enhancer_text = enhancer_text
        self.settings.enhancer_lines = enhancer_lines
        self.settings.enhancer_ui = enhancer_ui
        self.settings.enhancer_geometry = enhancer_geometry
        self.settings.enhancer_color_mode = enhancer_color_mode
        self.settings.classic_menu_enabled = classic_enabled
        self.settings.modern_menu_enabled = modern_enabled
        self.settings.save()
        self._apply_annotation_scale(annotation_scale)
        self.accept()
