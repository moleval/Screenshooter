"""Регрессионные тесты исправлений второго этапа ревью."""

import pytest
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPen, QFont
from PyQt5.QtWidgets import QApplication, QDialog, QGraphicsScene, QMessageBox

from screenshooter.constants import (
    MAX_ANNOTATION_POINT_SIZE,
    MAX_ANNOTATION_SCALE,
    clamp_annotation_scale,
    clamp_font_point_size,
)
from screenshooter.controllers.floating_widget_manager import FloatingWidgetManager
from screenshooter.history import ChangeHeadTypeCommand
from screenshooter.items.arrow_items import (
    ArrowItem,
    CurvedArrowItem,
    _arrow_head_size,
)
from screenshooter.items.shape_items import RectangleItem
from screenshooter.items.text_item import TextItem
from screenshooter.settings_dialog import SettingsDialog
from screenshooter.view import EditorView


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------------------
# 6. Единая геометрия изогнутой стрелки с учётом visual_scale
# ---------------------------------------------------------------------------

def test_curved_arrow_geometry_uses_visual_scale_for_head_shape(qapp):
    pen = QPen(QColor("red"), 2)
    start = QPointF(0, 0)
    end = QPointF(100, 100)
    ctrl = QPointF(100, 0)
    small = CurvedArrowItem(start, end, ctrl, pen, visual_scale=1.0)
    item = CurvedArrowItem(start, end, ctrl, pen, visual_scale=3.0)

    expected_size = _arrow_head_size(2.0, 3.0)
    assert expected_size == pytest.approx(30.0)
    # Раньше boundingRect()/shape()/paint() использовали размер без
    # visual_scale и не менялись при увеличении масштаба.
    assert item.boundingRect().width() > small.boundingRect().width()
    assert item.boundingRect().height() > small.boundingRect().height()
    assert item._head_path().boundingRect().width() > (
        small._head_path().boundingRect().width())


def test_curved_arrow_head_types_have_consistent_bounds(qapp):
    pen = QPen(QColor("red"), 4)
    for head_type in ("triangle", "barbed", "dot"):
        item = CurvedArrowItem(
            QPointF(0, 0), QPointF(120, 0), QPointF(60, 60), pen,
            head_type=head_type, visual_scale=2.0,
        )
        rect = item.boundingRect()
        assert rect.isValid()
        assert rect.contains(item._head_path().boundingRect())
        assert item.shape().boundingRect().intersects(rect)


def test_arrow_head_geometry_uses_scale_in_shape(qapp):
    pen = QPen(QColor("red"), 2)
    small = ArrowItem(QPointF(0, 0), QPointF(100, 0), pen,
                      head_type="triangle", visual_scale=1.0)
    item = ArrowItem(QPointF(0, 0), QPointF(100, 0), pen,
                     head_type="triangle", visual_scale=3.0)
    # При visual_scale=3 наконечник заметно больше, чем без масштаба.
    assert item._head_path.boundingRect().width() > (
        small._head_path.boundingRect().width())
    assert item.boundingRect().contains(item._head_path.boundingRect())
    assert item.shape().contains(QPointF(100, 0))


# ---------------------------------------------------------------------------
# 7. Undo/Redo смены наконечника и публичный getter
# ---------------------------------------------------------------------------

def test_arrow_head_type_change_supports_undo_redo(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    pen = QPen(QColor("red"), 2)
    item = ArrowItem(QPointF(0, 0), QPointF(100, 0), pen)
    scene.addItem(item)
    item.setSelected(True)

    assert item.head_type() == "triangle"
    view.widget_manager._on_arrow_head_type_changed("barbed")
    assert item.head_type() == "barbed"
    assert view.history.can_undo()

    view.undo()
    assert item.head_type() == "triangle"
    assert view.history.can_redo()

    view.redo()
    assert item.head_type() == "barbed"


def test_curved_arrow_head_type_change_supports_undo(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    pen = QPen(QColor("red"), 2)
    item = CurvedArrowItem(
        QPointF(0, 0), QPointF(100, 0), QPointF(50, 50), pen)
    scene.addItem(item)
    item.setSelected(True)

    view.widget_manager._on_arrow_head_type_changed("dot")
    assert item.head_type() == "dot"
    view.undo()
    assert item.head_type() == "triangle"


def test_head_type_command_directly(qapp):
    pen = QPen(QColor("red"), 2)
    item = ArrowItem(QPointF(0, 0), QPointF(50, 0), pen)
    command = ChangeHeadTypeCommand(item, "triangle", "barbed")
    command.redo()
    assert item.head_type() == "barbed"
    command.undo()
    assert item.head_type() == "triangle"


def test_invalid_head_type_is_ignored(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    pen = QPen(QColor("red"), 2)
    item = ArrowItem(QPointF(0, 0), QPointF(100, 0), pen)
    scene.addItem(item)
    item.setSelected(True)
    view.widget_manager._on_arrow_head_type_changed("invalid")
    assert item.head_type() == "triangle"
    assert not view.history.can_undo()


# ---------------------------------------------------------------------------
# 8. Верхняя граница масштаба аннотаций и безопасный размер шрифта
# ---------------------------------------------------------------------------

def test_annotation_scale_and_font_size_are_clamped(qapp):
    assert clamp_annotation_scale(1e20) == MAX_ANNOTATION_SCALE
    assert clamp_annotation_scale(float("inf")) == 1.0
    assert clamp_annotation_scale("nan") == 1.0
    assert clamp_font_point_size(1e20) == MAX_ANNOTATION_POINT_SIZE

    view = EditorView(QGraphicsScene())
    view.set_annotation_scale(1e20)
    assert view.annotation_scale == MAX_ANNOTATION_SCALE
    assert view.pen_width == 40  # 2 * MAX_ANNOTATION_SCALE
    assert view.text_size == 100  # ограничено диапазоном виджета
    view.text_size = 100000
    assert view.scaled_text_point_size() == MAX_ANNOTATION_POINT_SIZE
    font = QFont()
    font.setPointSize(view.scaled_text_point_size())
    assert font.pointSize() <= MAX_ANNOTATION_POINT_SIZE

    view.text_size = 10
    assert view.scaled_text_point_size() == 40


def test_settings_load_clamps_too_large_annotation_scale(tmp_path, monkeypatch):
    from screenshooter.settings import AppSettings

    config_path = tmp_path / "settings.ini"
    config_path.write_text(
        "[General]\nsave_directory = \n[Theme]\ntheme = system\n"
        "[Annotations]\nscale = 999999\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        AppSettings, "_get_config_path", lambda self: str(config_path))
    settings = AppSettings()
    assert settings.annotation_scale == MAX_ANNOTATION_SCALE


def test_settings_dialog_rejects_annotation_scale_above_limit(qapp, monkeypatch):
    warnings = []

    class FakeSettings:
        theme = "system"
        save_directory = ""
        classic_menu_enabled = False
        modern_menu_enabled = False
        annotation_scale = 1.0

        @staticmethod
        def is_autostart_enabled():
            return False

        def save(self):
            raise AssertionError("save must not be called for rejected dialog")

    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *args, **kwargs: warnings.append(args[2])),
    )
    dialog = SettingsDialog(FakeSettings())
    dialog.annotation_scale_combo.setCurrentIndex(
        dialog.annotation_scale_combo.findData("custom")
    )
    dialog.annotation_scale_edit.setText("999")
    dialog._accept()
    assert warnings
    assert dialog.result() != QDialog.Accepted


# ---------------------------------------------------------------------------
# 9. Согласованное редактирование толщины при annotation_scale != 1
# ---------------------------------------------------------------------------

def test_selection_width_and_apply_use_effective_units(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    view.set_annotation_scale(2.0)
    assert view.pen_width == 4
    assert view.text_size == 20

    rect_item = RectangleItem(
        QRectF(0, 0, 80, 40),
        QPen(QColor("red"), view.scaled_pen_width()),
    )
    scene.addItem(rect_item)
    scene.clearSelection()
    rect_item.setSelected(True)

    assert view.get_current_width() == 4
    view.widget_manager.sync_selection_properties()
    assert view.info_widget.thickness_label.text() == "x4"

    view.apply_current_style_to_selected(pen_width=8)
    assert rect_item.pen().widthF() == pytest.approx(8.0)
    view.widget_manager.sync_selection_properties()
    assert view.info_widget.thickness_label.text() == "x8"

    text_item = TextItem(view)
    font = QFont()
    font.setPointSize(view.scaled_text_point_size())
    text_item.setFont(font)
    scene.addItem(text_item)
    scene.clearSelection()
    text_item.setSelected(True)

    assert view.get_current_width() == 20
    view.widget_manager.sync_selection_properties()
    assert view.info_widget.thickness_label.text() == "x20"

    view.set_text_size(7)
    assert text_item.font().pointSize() == 28
    assert view.get_current_width() == 7


def test_active_text_width_is_reported_in_effective_units(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    view.set_annotation_scale(2.5)
    view.text_size = 10

    text_item = TextItem(view)
    font = QFont()
    font.setPointSize(view.scaled_text_point_size())
    text_item.setFont(font)
    scene.addItem(text_item)
    view.active_text_item = text_item
    scene.clearSelection()

    assert view.get_current_width() == 10


def test_app_with_scale_five_displays_effective_default_thickness(
        tmp_path, qapp, monkeypatch):
    from screenshooter.app import ScreenshotApp

    settings = _make_temp_settings(tmp_path, monkeypatch)
    settings.annotation_scale = 5.0
    app = ScreenshotApp(settings=settings)
    try:
        assert app.view.annotation_scale == pytest.approx(5.0)
        assert app.view.pen_width == 10
        assert app.view.scaled_pen_width() == pytest.approx(10.0)
        assert app.thickness_widget._value == 10
        assert app.view.info_widget.thickness_label.text() == "x10"

        scene = app.scene
        item = RectangleItem(
            QRectF(0, 0, 80, 40),
            QPen(QColor("red"), app.view.scaled_pen_width()),
        )
        scene.addItem(item)
        scene.clearSelection()
        item.setSelected(True)
        app._on_scene_selection_changed()
        assert app.view.get_current_width() == 10
        assert app.thickness_widget._value == 10
        app.view.widget_manager.sync_selection_properties()
        assert app.view.info_widget.thickness_label.text() == "x10"

        # Изменение масштаба в настройках меняет значение по умолчанию
        # для новых аннотаций, а не рисует поверх фактической толщины.
        scene.clearSelection()
        app.apply_annotation_scale(2.0)
        assert app.view.annotation_scale == pytest.approx(2.0)
        assert app.view.pen_width == 4
        assert app.thickness_widget._value == 4
    finally:
        app.close()


# ---------------------------------------------------------------------------
# 10. Масштаб и тема применяются ко всем открытым редакторам
# ---------------------------------------------------------------------------

def _make_temp_settings(tmp_path, monkeypatch):
    from screenshooter.settings import AppSettings

    config_path = tmp_path / "settings.ini"

    def fake_get_config_path(self):
        return str(config_path)

    monkeypatch.setattr(AppSettings, "_get_config_path", fake_get_config_path)
    settings = AppSettings()
    settings.save_directory = ""
    return settings


def test_annotation_scale_is_propagated_to_all_windows(tmp_path, qapp,
                                                       monkeypatch):
    from screenshooter.app import ScreenshotApp

    settings = _make_temp_settings(tmp_path, monkeypatch)
    monkeypatch.setattr("screenshooter.context_menu.set_context_menu_enabled",
                        lambda enabled: True)
    app1 = ScreenshotApp(settings=settings)
    app2 = ScreenshotApp(settings=settings)
    try:
        dialog = SettingsDialog(settings, None)
        dialog.annotation_scale_combo.setCurrentIndex(
            dialog.annotation_scale_combo.findData("custom")
        )
        dialog.annotation_scale_edit.setText("3,5")
        dialog._accept()
        assert dialog.result() == QDialog.Accepted
        assert settings.annotation_scale == pytest.approx(3.5)
        assert app1.view.annotation_scale == pytest.approx(3.5)
        assert app2.view.annotation_scale == pytest.approx(3.5)
        assert app1.view.pen_width == 7
        assert app2.view.pen_width == 7
        assert app1.thickness_widget._value == 7
        assert app2.thickness_widget._value == 7
    finally:
        app1.close()
        app2.close()


def test_theme_propagation_updates_all_windows(tmp_path, qapp, monkeypatch):
    from screenshooter.app import ScreenshotApp
    from screenshooter.theme import theme_manager

    settings = _make_temp_settings(tmp_path, monkeypatch)
    app1 = ScreenshotApp(settings=settings)
    app2 = ScreenshotApp(settings=settings)
    try:
        from types import SimpleNamespace
        app1._window_manager = SimpleNamespace(windows=[app1, app2])
        refreshed = []
        original = app2._refresh_theme_icons

        def tracked_refresh():
            refreshed.append(True)
            original()

        app2._refresh_theme_icons = tracked_refresh
        app1.apply_theme_to_all_windows("dark", status_window=app1)
        assert theme_manager.current_theme == "dark"
        assert refreshed
        assert app1.view.normal_background_color == theme_manager.get_color("editor_bg")
        assert app2.view.normal_background_color == theme_manager.get_color("editor_bg")
        assert app1.view.status_label.text() == "Тема: Тёмная"
    finally:
        app1.close()
        app2.close()


# ---------------------------------------------------------------------------
# 11. Побочные эффекты настроек выполняются до сохранения и не теряются
# ---------------------------------------------------------------------------

class _FakeSettings:
    def __init__(self):
        self.theme = "system"
        self.save_directory = ""
        self.annotation_scale = 1.0
        self.classic_menu_enabled = False
        self.modern_menu_enabled = False
        self.enhancer_enabled = True
        self.enhancer_scale = "auto"
        self.enhancer_text = True
        self.enhancer_lines = True
        self.enhancer_ui = True
        self.enhancer_geometry = True
        self.enhancer_color_mode = "auto"
        self._autostart = False
        self.autostart_result = True
        self.events = []

    def is_autostart_enabled(self):
        return self._autostart

    def create_autostart_shortcut(self):
        self.events.append("autostart_create")
        if self.autostart_result:
            self._autostart = True
        return self.autostart_result

    def remove_autostart_shortcut(self):
        self.events.append("autostart_remove")
        if self.autostart_result:
            self._autostart = False
        return self.autostart_result

    def save(self):
        self.events.append("save")


def _patch_settings_warnings(monkeypatch):
    warnings = []
    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *args, **kwargs: warnings.append(args[2])),
    )
    return warnings


def test_settings_dialog_keeps_state_when_context_menu_fails(qapp, monkeypatch):
    warnings = _patch_settings_warnings(monkeypatch)
    calls = []
    monkeypatch.setattr(
        "screenshooter.context_menu.set_context_menu_enabled",
        lambda enabled: calls.append(enabled) or False,
    )
    settings = _FakeSettings()
    dialog = SettingsDialog(settings)
    dialog.context_menu_check.setChecked(True)
    dialog.modern_menu_check.setChecked(True)

    dialog._accept()

    assert warnings
    assert calls == [True]
    assert dialog.result() != QDialog.Accepted
    assert settings.classic_menu_enabled is False
    assert settings.modern_menu_enabled is False
    assert "save" not in settings.events


def test_settings_dialog_rolls_back_and_stays_open_on_autostart_failure(
        qapp, monkeypatch):
    warnings = _patch_settings_warnings(monkeypatch)
    calls = []
    monkeypatch.setattr(
        "screenshooter.context_menu.set_context_menu_enabled",
        lambda enabled: calls.append(enabled) or True,
    )
    settings = _FakeSettings()
    settings.autostart_result = False
    dialog = SettingsDialog(settings)
    dialog.context_menu_check.setChecked(True)
    dialog.autostart_check.setChecked(True)

    dialog._accept()

    assert warnings
    assert calls == [True, False]
    assert dialog.result() != QDialog.Accepted
    assert settings.classic_menu_enabled is False
    assert settings.is_autostart_enabled() is False
    assert "save" not in settings.events


def test_settings_dialog_applies_side_effects_before_save(qapp, monkeypatch):
    warnings = _patch_settings_warnings(monkeypatch)
    settings = _FakeSettings()
    events = settings.events
    monkeypatch.setattr(
        "screenshooter.context_menu.set_context_menu_enabled",
        lambda enabled: events.append("context") or True,
    )
    dialog = SettingsDialog(settings)
    dialog.context_menu_check.setChecked(True)
    dialog.autostart_check.setChecked(True)

    dialog._accept()

    assert not warnings
    assert dialog.result() == QDialog.Accepted
    assert events == ["context", "autostart_create", "save"]
    assert settings.classic_menu_enabled is True
    assert settings.is_autostart_enabled() is True
