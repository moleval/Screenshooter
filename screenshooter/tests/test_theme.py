import pytest
from PyQt5.QtWidgets import QApplication

from screenshooter.theme import ThemeManager


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def test_dark_theme_makes_color_dialog_values_readable(qapp):
    manager = ThemeManager("dark")
    qss = manager.get_qss()

    assert "QSpinBox, QDoubleSpinBox" in qss
    assert "color: #ffffff;" in qss
    assert "QSpinBox QLineEdit, QDoubleSpinBox QLineEdit" in qss


def test_dark_theme_styles_comboboxes_and_popup(qapp):
    qss = ThemeManager("dark").get_qss()

    assert "QComboBox {" in qss
    assert "QComboBox QAbstractItemView {" in qss
    assert "background-color: #464646;" in qss
    assert "selection-color: #ffffff;" in qss
