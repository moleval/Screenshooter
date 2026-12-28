"""Регрессионные тесты исправлений третьего этапа ревью."""

from pathlib import Path

import pytest
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QColor, QPen
from PyQt5.QtWidgets import QApplication, QGraphicsScene

from screenshooter.constants import MAX_ANNOTATION_SCALE
from screenshooter.items.arrow_items import ArrowItem
from screenshooter.settings import AppSettings
from screenshooter.view import EditorView


REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _write_config(tmp_path, monkeypatch, content):
    config_path = tmp_path / "broken.ini"
    config_path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(
        AppSettings, "_get_config_path", lambda self: str(config_path))
    return config_path


def test_settings_loads_malformed_values_with_defaults(tmp_path, monkeypatch):
    _write_config(
        tmp_path,
        monkeypatch,
        "[General]\n"
        "save_directory = C:/shots\n"
        "[Theme]\n"
        "theme = neon\n"
        "[Annotations]\n"
        "scale = 1e20\n"
        "[Integration]\n"
        "classic_menu_enabled = maybe\n"
        "modern_menu_enabled = yes\n"
        "[Enhancer]\n"
        "enabled = not-a-bool\n"
        "scale = not-a-number\n"
        "text = broken\n"
        "lines = true\n"
        "ui = false\n"
        "geometry = off\n"
        "color_mode = unknown-mode\n",
    )
    settings = AppSettings()
    assert settings.save_directory == "C:/shots"
    assert settings.theme == "system"
    assert settings.annotation_scale == MAX_ANNOTATION_SCALE
    assert settings.classic_menu_enabled is False
    assert settings.modern_menu_enabled is True
    assert settings.enhancer_enabled is True
    assert settings.enhancer_scale == "auto"
    assert settings.enhancer_text is True
    assert settings.enhancer_lines is True
    assert settings.enhancer_ui is False
    assert settings.enhancer_geometry is False
    assert settings.enhancer_color_mode == "auto"


@pytest.mark.parametrize("raw_scale", ["nan", "inf", "-1", "0", "abc", ""])
def test_settings_rejects_nonpositive_or_nonfinite_enhancer_scale(
        tmp_path, monkeypatch, raw_scale):
    _write_config(
        tmp_path,
        monkeypatch,
        "[General]\nsave_directory = C:/shots\n"
        "[Enhancer]\n"
        f"scale = {raw_scale}\n",
    )
    settings = AppSettings()
    assert settings.enhancer_scale == "auto"


def test_settings_load_does_not_crash_on_malformed_ini(tmp_path, monkeypatch):
    _write_config(tmp_path, monkeypatch, "not an ini at all\n[[[\n")
    settings = AppSettings()
    assert settings.theme == "system"
    assert settings.annotation_scale == 1.0
    assert settings.classic_menu_enabled is False
    assert settings.enhancer_scale == "auto"


def test_ipc_buffer_handles_partial_utf8_and_frames():
    import main as main_module

    path = "C:/Скриншоты/тест.png"
    raw = (path + "\n").encode("utf-8")
    split = len(raw) // 2
    paths, pending, overflow = main_module._consume_ipc_buffer(
        b"", raw[:split])
    assert paths == []
    assert pending == raw[:split]
    assert overflow is False

    paths, pending, overflow = main_module._consume_ipc_buffer(
        pending, raw[split:])
    assert paths == [path]
    assert pending == b""
    assert overflow is False


def test_ipc_buffer_multiple_lines_filters_extensions_and_bad_utf8():
    import main as main_module

    chunk = (
        "C:/one.png\r\n".encode("utf-8")
        + b"\xff\xfe.png\n"
        + b"C:/ignored.txt\n"
        + "C:/два.JPG\n".encode("utf-8")
        + b"C:/partial.bmp"
    )
    paths, pending, overflow = main_module._consume_ipc_buffer(b"", chunk)
    assert paths == ["C:/one.png", "C:/два.JPG"]
    assert pending == b"C:/partial.bmp"
    assert overflow is False


def test_ipc_buffer_enforces_payload_limit():
    import main as main_module

    paths, pending, overflow = main_module._consume_ipc_buffer(
        b"", b"x" * 20 + b"\n", max_payload=10)
    assert paths == []
    assert pending == b""
    assert overflow is True

    paths, pending, overflow = main_module._consume_ipc_buffer(
        b"", b"x" * 20, max_payload=10)
    assert paths == []
    assert pending == b""
    assert overflow is True


def test_ipc_client_rejects_invalid_or_oversized_paths(monkeypatch):
    import main as main_module

    assert main_module._send_to_running_instance("C:/bad\npath.png") is False
    assert main_module._send_to_running_instance(
        "C:/" + "x" * (main_module.MAX_IPC_PAYLOAD_BYTES + 10) + ".png"
    ) is False


def test_sparse_package_builder_avoids_recursive_sdk_search():
    script = (
        REPO_ROOT / "windows_context_menu" / "Build-SparsePackage.ps1"
    ).read_text(encoding="utf-8")
    assert "Get-ChildItem $sdkBin -Filter MakeAppx.exe -Recurse" not in script
    assert "Get-ChildItem $sdkBin -Filter SignTool.exe -Recurse" not in script
    assert "$sdkVersionDirectories" in script


def test_arrow_head_widget_hidden_in_crop_and_blur_modes(qapp):
    scene = QGraphicsScene()
    view = EditorView(scene)
    item = ArrowItem(QPointF(0, 0), QPointF(100, 0), QPen(QColor("red"), 2))
    scene.addItem(item)
    item.setSelected(True)

    view.widget_manager.update_floating_widgets_visibility()
    assert not view.arrow_head_widget.isHidden()

    view.image_editor.crop_mode = True
    view.widget_manager.update_floating_widgets_visibility()
    assert view.arrow_head_widget.isHidden()

    view.image_editor.crop_mode = False
    view.blur_controller.blur_mode = True
    view.widget_manager.update_floating_widgets_visibility()
    assert view.arrow_head_widget.isHidden()
