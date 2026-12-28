"""Регрессионные тесты формы и масштабирования наконечника с зацепами."""

import math

import pytest
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPen
from PyQt5.QtWidgets import QApplication, QGraphicsScene

from screenshooter.items.arrow_items import (
    BARBED_BACK_FACTOR,
    BARBED_HALF_FACTOR,
    BARBED_NOTCH_FACTOR,
    ArrowItem,
    CurvedArrowItem,
    _arrow_head_polygon,
    _arrow_head_size,
    _arrow_head_trim_back,
)
from screenshooter.widgets.tool_icons import create_arrow_head_icon


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _scaled_vertices(poly, end):
    return [
        QPointF(point.x() - end.x(), point.y() - end.y())
        for point in poly
    ]


def test_barbed_head_is_dart_with_swept_barbs_and_deep_notch(qapp):
    end = QPointF(100, 40)
    arrow_size = 20.0
    poly = _arrow_head_polygon(end, 0.0, arrow_size, "barbed")
    assert poly.count() == 4

    # Порядок: левое крыло, острие, правое крыло, центральная выемка.
    left_barb, tip, right_barb, notch = list(poly)
    assert tip == end
    base_back = arrow_size * math.cos(math.radians(20))
    barb_back = base_back * BARBED_BACK_FACTOR
    barb_half = arrow_size * math.sin(math.radians(20)) * BARBED_HALF_FACTOR
    notch_back = base_back * BARBED_NOTCH_FACTOR

    assert left_barb.x() == pytest.approx(end.x() - barb_back)
    assert right_barb.x() == pytest.approx(end.x() - barb_back)
    assert left_barb.y() == pytest.approx(end.y() + barb_half)
    assert right_barb.y() == pytest.approx(end.y() - barb_half)
    assert notch.x() == pytest.approx(end.x() - notch_back)
    assert notch.y() == pytest.approx(end.y())
    # Зацепы выступают назад дальше выемки, но сама выемка неглубокая:
    # форма повторяет эскиз — длинный узкий наконечник с короткими
    # загнутыми назад зацепами у основания.
    assert barb_back > notch_back
    assert BARBED_NOTCH_FACTOR < BARBED_BACK_FACTOR
    assert 0.0 < BARBED_HALF_FACTOR < 1.0
    assert barb_half / barb_back == pytest.approx(0.23, abs=0.02)
    assert notch_back / barb_back == pytest.approx(0.90, abs=0.03)


def test_barbed_head_proportions_are_scale_invariant(qapp):
    end = QPointF(0, 0)
    small = _scaled_vertices(
        _arrow_head_polygon(end, 0.4, 10.0, "barbed"), end)
    large = _scaled_vertices(
        _arrow_head_polygon(end, 0.4, 20.0, "barbed"), end)
    for small_point, large_point in zip(small, large):
        assert large_point.x() == pytest.approx(small_point.x() * 2.0)
        assert large_point.y() == pytest.approx(small_point.y() * 2.0)

    assert _arrow_head_trim_back(20.0, "barbed") == pytest.approx(
        _arrow_head_trim_back(10.0, "barbed") * 2.0)


def test_straight_and_curved_barbed_heads_use_uniform_scale(qapp):
    for visual_scale in (1.0, 3.0):
        pen_width = 2.0
        asz = _arrow_head_size(pen_width, visual_scale)
        pen = QPen(QColor("red"), pen_width)
        straight = ArrowItem(
            QPointF(0, 0), QPointF(300, 0), pen,
            head_type="barbed", visual_scale=visual_scale,
        )
        straight_distance = 300.0 - straight._line_end.x()
        assert straight_distance == pytest.approx(
            _arrow_head_trim_back(asz, "barbed"))
        assert straight_distance / asz == pytest.approx(
            _arrow_head_trim_back(14.0, "barbed") / 14.0)

        curved = CurvedArrowItem(
            QPointF(0, 0), QPointF(300, 0), QPointF(150, 120), pen,
            head_type="barbed", visual_scale=visual_scale,
        )
        end_point = curved.path().pointAtPercent(1.0)
        curved_distance = math.hypot(
            curved._end.x() - end_point.x(),
            curved._end.y() - end_point.y(),
        )
        assert curved_distance / asz == pytest.approx(
            _arrow_head_trim_back(14.0, "barbed") / 14.0, rel=1e-3)


def test_curved_head_follows_trimmed_shaft_direction(qapp):
    # На большом масштабе изгиб до точки обрезки заметен: ось наконечника
    # должна идти от видимого конца кривой к острию, а не по касательной
    # в t_cut и не по полной хорде ctrl→end.
    start, end, ctrl = QPointF(880, 65), QPointF(1310, 8), QPointF(1085, -114)
    item = CurvedArrowItem(
        start, end, ctrl, QPen(QColor("red"), 20),
        head_type="barbed", visual_scale=10.0,
    )
    asz = _arrow_head_size(20.0, 10.0)
    trim_back = _arrow_head_trim_back(asz, "barbed")
    t_cut = item._trim_parameter(trim_back)
    assert t_cut is not None
    cut_point = item._quad_bezier_point(start, ctrl, end, t_cut)
    tangent_angle = item._curve_tangent_angle(t_cut)
    secant_angle = math.atan2(end.y() - cut_point.y(), end.x() - cut_point.x())
    diff = math.atan2(
        math.sin(secant_angle - tangent_angle),
        math.cos(secant_angle - tangent_angle),
    )
    correction = diff * 0.5
    excess = abs(diff) - math.radians(5.0)
    if excess > 0:
        correction += math.copysign(excess * 0.9, diff)
    correction = max(-abs(diff), min(abs(diff), correction))
    expected = tangent_angle + correction
    angle = item._head_geometry()[1]
    assert angle == pytest.approx(expected, abs=1e-6)
    # Для ×10 ориентация должна быть около 19°.
    assert abs(angle) == pytest.approx(math.radians(19.0), abs=0.3)
    assert abs(angle - tangent_angle) > math.radians(8.0)
    assert abs(angle - secant_angle) < math.radians(1.0)


def test_barbed_head_shape_contains_barbs_and_notch(qapp):
    scene = QGraphicsScene()
    item = ArrowItem(
        QPointF(0, 0), QPointF(200, 0), QPen(QColor("red"), 2),
        head_type="barbed", visual_scale=1.0,
    )
    scene.addItem(item)
    # Остриё и центральная выемка входят в контур наконечника.
    notch = _arrow_head_polygon(
        item._end, 0.0, _arrow_head_size(2.0, 1.0), "barbed")[3]
    assert item.shape().contains(item._end)
    assert item.shape().contains(notch)
    assert item.boundingRect().contains(item._head_path.boundingRect())


def test_barbed_icon_is_generated(qapp):
    from PyQt5.QtGui import QIcon

    icon = create_arrow_head_icon("barbed")
    assert isinstance(icon, QIcon)
    assert not icon.isNull()
