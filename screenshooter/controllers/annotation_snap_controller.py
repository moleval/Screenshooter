"""
Модуль: controllers/annotation_snap_controller.py
Описание: привязка создаваемых и изменяемых аннотаций к характерным точкам
          ранее нарисованных аннотаций: началу, концу, центру, углам/сторонам
          фигур и точкам окружности/эллипса под углами 0, 45, ..., 315, 360°.
"""

import math

from PyQt5 import sip
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPen
from PyQt5.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsSimpleTextItem,
)

from ..items import (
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
from ..items.pasted_image_item import PastedImageItem


# 360° совпадает с 0°; дубликат точки убирается при построении целей.
ANNOTATION_SNAP_ANGLES = (0, 45, 90, 135, 180, 225, 270, 315, 360)

SNAP_GUIDE_COLOR = QColor(0, 170, 255, 255)
SNAP_LABEL_COLOR = QColor(255, 235, 80, 255)
SNAP_GUIDE_Z_VALUE = 9998


class SnapTarget:
    """Точка привязки в координатах сцены."""

    __slots__ = ("point", "label", "kind", "angle", "source")

    def __init__(self, point, label, kind="point", angle=None, source=None):
        self.point = QPointF(point)
        self.label = label
        self.kind = kind
        self.angle = angle
        self.source = source

    def __repr__(self):
        return (
            f"SnapTarget({self.point.x():.3f}, {self.point.y():.3f}, "
            f"{self.label!r})"
        )


def _item_name(item):
    if isinstance(item, (LineItem,)):
        return "Линия"
    if isinstance(item, WavyLineItem):
        return "Волнистая линия"
    if isinstance(item, CurvedArrowItem):
        return "Кривая стрелка"
    if isinstance(item, ArrowItem):
        return "Стрелка"
    if isinstance(item, DimensionItem):
        return "Размерная линия"
    if isinstance(item, EllipseItem):
        return "Эллипс"
    if isinstance(item, CloudItem):
        return "Облако"
    if isinstance(item, (RectangleItem, FilledRectItem)):
        return "Прямоугольник"
    if isinstance(item, TextItem):
        return "Текст"
    if isinstance(item, PastedImageItem):
        return "Изображение"
    return type(item).__name__


def _target(item, point, point_label, kind="point", angle=None):
    label = f"{_item_name(item)}: {point_label}"
    return SnapTarget(point, label, kind=kind, angle=angle, source=item)


def _rect_perimeter_point(rect, angle_degrees):
    """Точка на периметре прямоугольника: углы, середины сторон и центр.

    Для направлений 0/90/180/270 берутся середины сторон, для диагональных
    направлений 45/135/225/315 — реальные углы прямоугольника, чтобы
    привязка работала и для неквадратных фигур.
    """
    rect = QRectF(rect).normalized()
    center = rect.center()
    rx = rect.width() / 2.0
    ry = rect.height() / 2.0
    angle = math.radians(angle_degrees)
    dx = math.cos(angle)
    dy = math.sin(angle)

    def axis_offset(value, half):
        if value > 1e-9:
            return half
        if value < -1e-9:
            return -half
        return 0.0

    return QPointF(
        center.x() + axis_offset(dx, rx),
        center.y() + axis_offset(dy, ry),
    )


def _dedupe_targets(targets):
    result = []
    seen = set()
    for target in targets:
        key = (round(target.point.x(), 5), round(target.point.y(), 5))
        if key in seen:
            continue
        seen.add(key)
        result.append(target)
    return result


def annotation_snap_targets(item):
    """Возвращает характерные точки одной аннотации в координатах сцены."""
    if item is None or sip.isdeleted(item):
        return []
    if item.scene() is None:
        return []

    targets = []

    if isinstance(item, LineItem):
        line = item.line()
        start = item.mapToScene(line.p1())
        end = item.mapToScene(line.p2())
        targets.extend([
            _target(item, start, "начало", "start"),
            _target(item, end, "конец", "end"),
            _target(item, QPointF((start.x() + end.x()) / 2.0,
                                  (start.y() + end.y()) / 2.0),
                    "центр", "center"),
        ])
    elif isinstance(item, WavyLineItem):
        start = item.mapToScene(QPointF(item._x1, item._y1))
        end = item.mapToScene(QPointF(item._x2, item._y2))
        targets.extend([
            _target(item, start, "начало", "start"),
            _target(item, end, "конец", "end"),
            _target(item, QPointF((start.x() + end.x()) / 2.0,
                                  (start.y() + end.y()) / 2.0),
                    "центр", "center"),
        ])
    elif isinstance(item, (ArrowItem, DimensionItem)):
        start = item.mapToScene(QPointF(item._start))
        end = item.mapToScene(QPointF(item._end))
        targets.extend([
            _target(item, start, "начало", "start"),
            _target(item, end, "конец", "end"),
            _target(item, QPointF((start.x() + end.x()) / 2.0,
                                  (start.y() + end.y()) / 2.0),
                    "центр", "center"),
        ])
    elif isinstance(item, CurvedArrowItem):
        start = item.mapToScene(QPointF(item._start))
        end = item.mapToScene(QPointF(item._end))
        ctrl = item.mapToScene(QPointF(item._ctrl))
        center = QPointF(
            (start.x() + 2.0 * ctrl.x() + end.x()) / 4.0,
            (start.y() + 2.0 * ctrl.y() + end.y()) / 4.0,
        )
        targets.extend([
            _target(item, start, "начало", "start"),
            _target(item, end, "конец", "end"),
            _target(item, center, "центр", "center"),
            _target(item, ctrl, "контрольная точка", "control"),
        ])
    elif isinstance(item, EllipseItem):
        rect = QRectF(item.rect()).normalized()
        center = rect.center()
        rx = rect.width() / 2.0
        ry = rect.height() / 2.0
        targets.append(_target(
            item, item.mapToScene(center), "центр", "center"))
        for angle in ANNOTATION_SNAP_ANGLES:
            rad = math.radians(angle)
            local = QPointF(
                center.x() + rx * math.cos(rad),
                center.y() + ry * math.sin(rad),
            )
            targets.append(_target(
                item, item.mapToScene(local), f"{angle}°",
                kind="segment", angle=angle))
    elif isinstance(item, (RectangleItem, FilledRectItem, CloudItem, TextItem)):
        rect = QRectF(item.rect()).normalized()
        targets.append(_target(
            item, item.mapToScene(rect.center()), "центр", "center"))
        for angle in ANNOTATION_SNAP_ANGLES:
            local = _rect_perimeter_point(rect, angle)
            targets.append(_target(
                item, item.mapToScene(local), f"{angle}°",
                kind="segment", angle=angle))
    elif isinstance(item, PastedImageItem):
        rect = item.sceneBoundingRect().normalized()
        targets.append(_target(
            item, rect.center(), "центр", "center"))
        for angle in ANNOTATION_SNAP_ANGLES:
            point = _rect_perimeter_point(rect, angle)
            targets.append(_target(
                item, point, f"{angle}°", kind="segment", angle=angle))
    else:
        return []

    return _dedupe_targets(targets)


def collect_annotation_snap_targets(scene, exclude=(), background_item=None):
    """Собирает точки привязки всех аннотаций сцены, кроме исключённых."""
    if scene is None:
        return []
    excluded = [item for item in (exclude or []) if item is not None]
    targets = []
    for item in scene.items():
        if any(item is excluded_item for excluded_item in excluded):
            continue
        if background_item is not None and item is background_item:
            continue
        if item.zValue() >= 2000:
            continue
        if item.parentItem() is not None:
            continue
        targets.extend(annotation_snap_targets(item))
    return targets


def add_point_snap_guide(scene, target, guides, labels, zoom):
    """Рисует маркер и подпись активной точечной привязки."""
    if scene is None or target is None:
        return
    zoom = max(abs(float(zoom or 1.0)), 1e-6)
    point = target.point
    color = SNAP_GUIDE_COLOR
    pen = QPen(color, 2, Qt.SolidLine)
    pen.setCosmetic(True)

    radius = 7.0 / zoom
    ring = QGraphicsEllipseItem(
        point.x() - radius, point.y() - radius,
        radius * 2.0, radius * 2.0,
    )
    ring.setPen(pen)
    ring.setBrush(QColor(color.red(), color.green(), color.blue(), 45))
    ring.setZValue(SNAP_GUIDE_Z_VALUE)
    ring.setAcceptedMouseButtons(Qt.NoButton)
    ring.setFlag(QGraphicsItem.ItemIsSelectable, False)
    scene.addItem(ring)
    guides.append(ring)

    cross_size = 4.0 / zoom
    for x1, y1, x2, y2 in (
        (point.x() - cross_size, point.y(), point.x() + cross_size, point.y()),
        (point.x(), point.y() - cross_size, point.x(), point.y() + cross_size),
    ):
        line = QGraphicsLineItem(x1, y1, x2, y2)
        line.setPen(pen)
        line.setZValue(SNAP_GUIDE_Z_VALUE + 1)
        line.setAcceptedMouseButtons(Qt.NoButton)
        line.setFlag(QGraphicsItem.ItemIsSelectable, False)
        scene.addItem(line)
        guides.append(line)

    label = QGraphicsSimpleTextItem(target.label)
    label.setBrush(SNAP_LABEL_COLOR)
    label.setZValue(SNAP_GUIDE_Z_VALUE + 2)
    label.setAcceptedMouseButtons(Qt.NoButton)
    label.setFlag(QGraphicsItem.ItemIgnoresTransformations)
    font = QFont()
    font.setPointSize(9)
    font.setBold(True)
    label.setFont(font)
    offset = 9.0 / zoom
    label.setPos(point.x() + offset, point.y() - offset * 2.0)
    scene.addItem(label)
    labels.append(label)


class AnnotationSnapController:
    """Точечная привязка аннотаций к ранее нарисованным аннотациям."""

    SNAP_DISTANCE_PX = 8.0

    def __init__(self, view):
        self.view = view
        self._scene = view.scene()
        self._targets = []
        self._exclude = []
        self._guides = []
        self._labels = []
        self._active_target = None
        self._prepared = False

    @property
    def guides(self):
        return tuple(self._guides)

    @property
    def labels(self):
        return tuple(self._labels)

    @property
    def active_target(self):
        return self._active_target

    @property
    def prepared(self):
        return self._prepared

    @property
    def targets(self):
        return tuple(self._targets)

    def _zoom(self):
        try:
            zoom = abs(float(self.view.transform().m11()))
        except (RuntimeError, AttributeError):
            zoom = 1.0
        return zoom if zoom > 1e-6 else 1.0

    def begin(self, exclude=None):
        """Фиксирует цели привязки по текущим аннотациям сцены."""
        self.clear()
        self._scene = self.view.scene()
        excluded = [
            item for item in (exclude or [])
            if item is not None and not sip.isdeleted(item)
        ]
        temp_item = getattr(self.view, "temp_item", None)
        if (
            temp_item is not None
            and not sip.isdeleted(temp_item)
            and not any(temp_item is item for item in excluded)
        ):
            excluded.append(temp_item)
        self._exclude = excluded
        background = getattr(self.view, "image_editor", None)
        background = getattr(background, "background_item", None)
        self._targets = collect_annotation_snap_targets(
            self._scene,
            exclude=self._exclude,
            background_item=background,
        )
        self._prepared = True

    # Совместимое имя для внешних вызовов.
    begin_draw = begin

    def ensure_prepared(self, exclude=None):
        if not self._prepared:
            self.begin(exclude=exclude)

    def _clear_visual_guides(self):
        scene = self._scene
        for guide in self._guides:
            if not sip.isdeleted(guide) and guide.scene() is scene:
                scene.removeItem(guide)
        for label in self._labels:
            if not sip.isdeleted(label) and label.scene() is scene:
                scene.removeItem(label)
        self._guides.clear()
        self._labels.clear()

    def clear_guides(self):
        self._clear_visual_guides()
        self._active_target = None

    def clear(self):
        self.clear_guides()
        self._targets = []
        self._exclude = []
        self._prepared = False

    def snap_point(self, scene_pos, threshold_px=None):
        """Возвращает ближайшую точку привязки или исходную точку."""
        point = QPointF(scene_pos)
        self._clear_visual_guides()
        self._active_target = None
        if not self._targets:
            return point

        threshold = (
            float(threshold_px)
            if threshold_px is not None
            else self.SNAP_DISTANCE_PX
        ) / self._zoom()
        best = None
        best_distance = None
        for target in self._targets:
            dx = target.point.x() - point.x()
            dy = target.point.y() - point.y()
            distance = math.hypot(dx, dy)
            if distance > threshold:
                continue
            if best is None or distance < best_distance - 1e-9:
                best = target
                best_distance = distance

        if best is None:
            return point

        self._active_target = best
        add_point_snap_guide(
            self._scene, best, self._guides, self._labels, self._zoom()
        )
        return QPointF(best.point)


def split_rectangle_snap_points(rect):
    """Удобный помощник для тестов/клиентов: 8 точек периметра + центр."""
    rect = QRectF(rect).normalized()
    points = [rect.center()]
    points.extend(
        _rect_perimeter_point(rect, angle) for angle in ANNOTATION_SNAP_ANGLES
    )
    result = []
    seen = set()
    for point in points:
        key = (round(point.x(), 5), round(point.y(), 5))
        if key not in seen:
            seen.add(key)
            result.append(point)
    return result
