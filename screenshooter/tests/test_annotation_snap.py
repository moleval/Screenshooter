"""Тесты привязки аннотаций к ранее нарисованным аннотациям."""

import math

import pytest
from PyQt5.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QMouseEvent, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QGraphicsScene

from screenshooter.controllers.annotation_snap_controller import (
    ANNOTATION_SNAP_ANGLES,
    AnnotationSnapController,
    SnapTarget,
    annotation_snap_targets,
    collect_annotation_snap_targets,
)
from screenshooter.controllers.snap_guides_controller import SnapGuidesController
from screenshooter.items import (
    ArrowItem,
    CloudItem,
    CurvedArrowItem,
    DimensionItem,
    EllipseItem,
    FilledRectItem,
    LineItem,
    RectangleItem,
    TextItem,
    WavyLineItem,
)
from screenshooter.view import EditorView


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _make_view(qapp, width=400, height=300):
    scene = QGraphicsScene()
    view = EditorView(scene)
    view.resize(width, height)
    pm = QPixmap(width, height)
    pm.fill(QColor("white"))
    view.set_background_from_pixmap(pm)
    view.resetTransform()
    qapp.processEvents()
    return view, scene


def _labels(targets):
    result = {}
    for target in targets:
        label = target.label.split(": ", 1)[-1]
        result[label] = target.point
    return result


def _mouse_event(view, event_type, scene_pos, button=Qt.LeftButton,
                 buttons=None, modifiers=Qt.NoModifier):
    pos = view.mapFromScene(QPointF(scene_pos))
    global_pos = view.viewport().mapToGlobal(pos)
    if buttons is None:
        buttons = button if event_type != QEvent.MouseButtonRelease else Qt.NoButton
    return QMouseEvent(
        event_type,
        QPointF(pos),
        QPointF(global_pos),
        button,
        buttons,
        modifiers,
    )


def _press(view, scene_pos, modifiers=Qt.NoModifier):
    view.mousePressEvent(_mouse_event(
        view, QEvent.MouseButtonPress, scene_pos, modifiers=modifiers))


def _move(view, scene_pos, modifiers=Qt.NoModifier):
    view.mouseMoveEvent(_mouse_event(
        view, QEvent.MouseMove, scene_pos,
        button=Qt.NoButton, buttons=Qt.LeftButton, modifiers=modifiers))


def _release(view, scene_pos, modifiers=Qt.NoModifier):
    view.mouseReleaseEvent(_mouse_event(
        view, QEvent.MouseButtonRelease, scene_pos, modifiers=modifiers))


# ---------------------------------------------------------------------------
# Характерные точки аннотаций
# ---------------------------------------------------------------------------

def test_line_like_targets_start_end_center(qapp):
    view, scene = _make_view(qapp)

    line = LineItem(10, 20, 90, 60, QPen(QColor("red"), 2))
    arrow = ArrowItem(QPointF(100, 100), QPointF(180, 140),
                      QPen(QColor("red"), 2))
    dimension = DimensionItem(QPointF(0, 100), QPointF(80, 100),
                              QPen(QColor("red"), 2))
    wavy = WavyLineItem(200, 100, 280, 120, QPen(QColor("red"), 2))
    for item in (line, arrow, dimension, wavy):
        scene.addItem(item)

    line_points = _labels(annotation_snap_targets(line))
    assert line_points["начало"] == QPointF(10, 20)
    assert line_points["конец"] == QPointF(90, 60)
    assert line_points["центр"] == QPointF(50, 40)

    arrow_points = _labels(annotation_snap_targets(arrow))
    assert arrow_points["начало"] == QPointF(100, 100)
    assert arrow_points["конец"] == QPointF(180, 140)
    assert arrow_points["центр"] == QPointF(140, 120)

    dim_points = _labels(annotation_snap_targets(dimension))
    assert dim_points["начало"] == QPointF(0, 100)
    assert dim_points["конец"] == QPointF(80, 100)
    assert dim_points["центр"] == QPointF(40, 100)

    wavy_points = _labels(annotation_snap_targets(wavy))
    assert wavy_points["начало"] == QPointF(200, 100)
    assert wavy_points["конец"] == QPointF(280, 120)
    assert wavy_points["центр"] == QPointF(240, 110)


def test_curved_arrow_targets_include_curve_center_and_control(qapp):
    view, scene = _make_view(qapp)
    item = CurvedArrowItem(
        QPointF(10, 10), QPointF(110, 10), QPointF(60, 70),
        QPen(QColor("red"), 2),
    )
    scene.addItem(item)
    points = _labels(annotation_snap_targets(item))
    assert points["начало"] == QPointF(10, 10)
    assert points["конец"] == QPointF(110, 10)
    assert points["контрольная точка"] == QPointF(60, 70)
    assert points["центр"] == QPointF(60, 40)


def test_ellipse_targets_center_and_eight_circle_segments(qapp):
    view, scene = _make_view(qapp)
    rect = QRectF(100, 50, 100, 80)
    item = EllipseItem(rect, QPen(QColor("red"), 2))
    scene.addItem(item)
    targets = annotation_snap_targets(item)
    points = _labels(targets)

    assert points["центр"] == QPointF(150, 90)
    expected_angles = {0, 45, 90, 135, 180, 225, 270, 315}
    for angle in expected_angles:
        rad = math.radians(angle)
        expected = QPointF(
            rect.center().x() + rect.width() / 2 * math.cos(rad),
            rect.center().y() + rect.height() / 2 * math.sin(rad),
        )
        assert points[f"{angle}°"] == expected
    # 360° — та же точка, что 0°, дубликат не создаётся.
    assert len([t for t in targets if t.kind == "segment"]) == len(expected_angles)
    assert 360 in ANNOTATION_SNAP_ANGLES


def test_rectangle_and_text_targets_include_corners_edges_center(qapp):
    view, scene = _make_view(qapp)
    rect_item = RectangleItem(
        QRectF(40, 30, 100, 60), QPen(QColor("red"), 2))
    filled = FilledRectItem(QRectF(200, 30, 80, 40), QColor("red"))
    cloud = CloudItem(QRectF(50, 150, 100, 60), QPen(QColor("red"), 2))
    text = TextItem(view)
    text.setPlainText("Text")
    text.setPos(220, 150)
    for item in (rect_item, filled, cloud, text):
        scene.addItem(item)

    points = _labels(annotation_snap_targets(rect_item))
    assert points["центр"] == QPointF(90, 60)
    assert points["0°"] == QPointF(140, 60)
    assert points["90°"] == QPointF(90, 90)
    assert points["180°"] == QPointF(40, 60)
    assert points["270°"] == QPointF(90, 30)
    assert points["45°"] == QPointF(140, 90)
    assert points["135°"] == QPointF(40, 90)
    assert points["225°"] == QPointF(40, 30)
    assert points["315°"] == QPointF(140, 30)

    filled_points = _labels(annotation_snap_targets(filled))
    assert filled_points["центр"] == QPointF(240, 50)
    assert filled_points["45°"] == QPointF(280, 70)

    cloud_points = _labels(annotation_snap_targets(cloud))
    assert cloud_points["центр"] == QPointF(100, 180)
    assert cloud_points["315°"] == QPointF(150, 150)

    text_points = _labels(annotation_snap_targets(text))
    assert "центр" in text_points
    assert text_points["центр"] == text.mapToScene(text.rect().center())


# ---------------------------------------------------------------------------
# Контроллер точечной привязки
# ---------------------------------------------------------------------------

def test_snap_controller_snaps_point_and_shows_guide(qapp):
    view, scene = _make_view(qapp)
    line = LineItem(50, 50, 150, 50, QPen(QColor("red"), 2))
    scene.addItem(line)
    controller = AnnotationSnapController(view)
    controller.begin()

    snapped = controller.snap_point(QPointF(52, 52))
    assert snapped == QPointF(50, 50)
    assert controller.active_target is not None
    assert "начало" in controller.active_target.label
    assert controller.guides
    assert controller.labels
    assert "начало" in controller.labels[0].text()

    controller.clear()
    assert not controller.guides
    assert not controller.labels
    assert controller.active_target is None


def test_snap_controller_ignores_far_point_and_excluded_item(qapp):
    view, scene = _make_view(qapp)
    line = LineItem(50, 50, 150, 50, QPen(QColor("red"), 2))
    scene.addItem(line)
    controller = AnnotationSnapController(view)
    controller.begin()

    assert controller.snap_point(QPointF(300, 250)) == QPointF(300, 250)
    assert controller.active_target is None
    assert not controller.guides

    controller.begin(exclude=[line])
    assert controller.snap_point(QPointF(52, 52)) == QPointF(52, 52)
    controller.clear()


# ---------------------------------------------------------------------------
# Рисование: старт и конец новой аннотации притягиваются к целям
# ---------------------------------------------------------------------------

def test_drawing_line_snaps_start_and_end_to_existing_line(qapp):
    view, scene = _make_view(qapp)
    existing = LineItem(50, 50, 150, 50, QPen(QColor("red"), 2))
    scene.addItem(existing)
    view.set_tool("line")

    _press(view, QPointF(52, 52))
    assert view.temp_item is not None
    assert view.start_point == QPointF(50, 50)
    _move(view, QPointF(148, 52))
    assert view.annotation_snap_controller.active_target is not None
    assert "конец" in view.annotation_snap_controller.active_target.label
    assert view.annotation_snap_controller.guides
    _release(view, QPointF(148, 52))

    created = [
        item for item in scene.items()
        if isinstance(item, LineItem) and item is not existing
    ]
    assert len(created) == 1
    line = created[0].line()
    assert line.p1() == QPointF(50, 50)
    assert line.p2() == QPointF(150, 50)
    assert not view.annotation_snap_controller.guides


def test_drawing_line_snaps_to_ellipse_segments(qapp):
    view, scene = _make_view(qapp)
    ellipse = EllipseItem(QRectF(200, 50, 100, 80), QPen(QColor("red"), 2))
    scene.addItem(ellipse)
    view.set_tool("line")

    center = QPointF(250, 90)
    point_45 = QPointF(
        center.x() + 50 * math.cos(math.radians(45)),
        center.y() + 40 * math.sin(math.radians(45)),
    )
    point_180 = QPointF(200, 90)
    _press(view, QPointF(point_45.x() + 2, point_45.y() - 2))
    _move(view, QPointF(point_180.x() + 2, point_180.y() + 2))
    _release(view, QPointF(point_180.x() + 2, point_180.y() + 2))

    created = [
        item for item in scene.items()
        if isinstance(item, LineItem) and item is not ellipse
    ]
    assert len(created) == 1
    line = created[0].line()
    assert line.p1() == pytest.approx(point_45, abs=1e-4)
    assert line.p2() == pytest.approx(point_180, abs=1e-4)


def test_drawing_rectangle_snaps_corners_to_rectangle_targets(qapp):
    view, scene = _make_view(qapp)
    target = RectangleItem(QRectF(100, 80, 100, 60), QPen(QColor("red"), 2))
    scene.addItem(target)
    view.set_tool("rect")

    _press(view, QPointF(102, 82))
    _move(view, QPointF(198, 138))
    _release(view, QPointF(198, 138))

    created = [
        item for item in scene.items()
        if isinstance(item, RectangleItem) and item is not target
    ]
    assert len(created) == 1
    rect = created[0].rect()
    assert rect.topLeft() == pytest.approx(QPointF(100, 80), abs=1e-4)
    assert rect.bottomRight() == pytest.approx(QPointF(200, 140), abs=1e-4)


def test_text_placement_snaps_to_existing_center(qapp):
    view, scene = _make_view(qapp)
    target = LineItem(50, 50, 150, 90, QPen(QColor("red"), 2))
    scene.addItem(target)
    view.set_tool("text")
    view._first_click_after_activation = True

    _press(view, QPointF(102, 72))
    assert view.active_text_item is not None
    assert view.active_text_item.pos() == QPointF(100, 70)
    view.annotation_snap_controller.clear()


# ---------------------------------------------------------------------------
# Изменение размера и перемещение аннотаций
# ---------------------------------------------------------------------------

class _FakeResizeEvent:
    def __init__(self, view, scene_pos, modifiers=Qt.NoModifier):
        self._pos = view.mapFromScene(QPointF(scene_pos))
        self._modifiers = modifiers

    def pos(self):
        return self._pos

    def button(self):
        return Qt.LeftButton

    def modifiers(self):
        return self._modifiers


def test_resize_line_endpoint_snaps_to_annotation_start(qapp):
    view, scene = _make_view(qapp)
    target = LineItem(50, 50, 150, 50, QPen(QColor("red"), 2))
    resized = LineItem(20, 120, 80, 120, QPen(QColor("blue"), 2))
    scene.addItem(target)
    scene.addItem(resized)
    resized.setSelected(True)
    controller = view.annotation_resize_controller
    controller.sync_handles()
    assert controller.handles is not None

    assert controller.handle_mouse_press(
        _FakeResizeEvent(view, resized.line().p2()))
    assert controller.handle_mouse_move(
        _FakeResizeEvent(view, QPointF(52, 52)))
    assert view.annotation_snap_controller.active_target is not None
    controller.handle_mouse_release(_FakeResizeEvent(view, QPointF(52, 52)))

    line = resized.line()
    assert line.p1() == QPointF(20, 120)
    assert line.p2() == pytest.approx(QPointF(50, 50), abs=1e-4)
    assert not view.annotation_snap_controller.guides


def test_drag_annotation_snaps_center_to_existing_start(qapp):
    view, scene = _make_view(qapp)
    target = LineItem(50, 50, 150, 50, QPen(QColor("red"), 2))
    dragged = RectangleItem(QRectF(0, 0, 20, 20), QPen(QColor("blue"), 2))
    dragged.setPos(100, 100)
    scene.addItem(target)
    scene.addItem(dragged)

    controller = SnapGuidesController(view)
    controller.begin_drag([dragged], view.background_item)
    # Центр прямоугольника (110, 110) нужно переместить почти в (50, 50).
    snapped = controller.snap_delta(QPointF(-58, -62))
    center = dragged.sceneBoundingRect().center() + snapped
    assert center == pytest.approx(QPointF(50, 50), abs=1e-4)
    assert controller.guides
    assert controller._guide_labels
    assert "начало" in controller._guide_labels[0].text()
    controller.clear_guides()
