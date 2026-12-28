"""
Модуль: items/arrow_items.py
Описание: Элементы стрелок.
          ArrowItem — прямая стрелка с наконечником.
          CurvedArrowItem — изогнутая стрелка (квадратичная кривая Безье).
          DimensionItem — размерная линия с засечками и стрелками (без текста).
"""

import math
from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import QPen, QColor, QPolygonF, QPainterPath, QPainterPathStroker
from PyQt5.QtWidgets import QGraphicsItem, QGraphicsPathItem, QStyle
from ..constants import HIT_AREA_PADDING


ARROW_HEAD_ANGLE = math.radians(20.0)
# Пропорции классического наконечника с зацепами (dart/swallowtail):
# два загнутых назад острых крыла и глубокая V-образная выемка под стержень.
# Все размеры кратны arrow_size, поэтому форма не меняется при любом масштабе.
BARBED_BACK_FACTOR = 1.25
BARBED_HALF_FACTOR = 0.80
BARBED_NOTCH_FACTOR = 1.13
BARBED_TRIM_FACTOR = 0.92


def _barbed_notch_back(arrow_size):
    return arrow_size * math.cos(ARROW_HEAD_ANGLE) * BARBED_NOTCH_FACTOR


def _arrow_head_trim_back(arrow_size, head_type, triangle_trim_factor=0.65):
    """Расстояние от острия до точки обрезки стержня внутри наконечника."""
    if head_type == "barbed":
        return _barbed_notch_back(arrow_size) * BARBED_TRIM_FACTOR
    return arrow_size * math.cos(ARROW_HEAD_ANGLE) * triangle_trim_factor


def _arrow_head_polygon(end, angle, arrow_size, head_type):
    """Возвращает контур наконечника в локальном направлении стрелки."""
    ar = ARROW_HEAD_ANGLE
    ux, uy = math.cos(angle), math.sin(angle)
    px, py = -uy, ux
    back = arrow_size * math.cos(ar)
    half = arrow_size * math.sin(ar)
    tip = end
    if head_type == "barbed":
        barb_back = back * BARBED_BACK_FACTOR
        barb_half = half * BARBED_HALF_FACTOR
        notch_back = back * BARBED_NOTCH_FACTOR
        left_barb = (
            end - QPointF(ux * barb_back, uy * barb_back)
            + QPointF(px * barb_half, py * barb_half)
        )
        right_barb = (
            end - QPointF(ux * barb_back, uy * barb_back)
            - QPointF(px * barb_half, py * barb_half)
        )
        notch = end - QPointF(ux * notch_back, uy * notch_back)
        return QPolygonF([left_barb, tip, right_barb, notch])

    left_shoulder = end - QPointF(ux * back, uy * back) + QPointF(px * half, py * half)
    right_shoulder = end - QPointF(ux * back, uy * back) - QPointF(px * half, py * half)
    return QPolygonF([left_shoulder, tip, right_shoulder])


def _arrow_shaft_width(width):
    """Сдерживает рост визуальной толщины штриха на больших значениях."""
    width = max(1.0, float(width))
    if width <= 5.0:
        return width
    return 5.0 + 5.0 * math.log(width / 5.0)


def _arrow_head_size(pen_width, visual_scale):
    """Единый размер наконечника для отрисовки, границ и hit-test."""
    return 8.0 * max(0.01, float(visual_scale)) + float(pen_width) * 3.0


def _dot_head_radius(pen_width, visual_scale):
    """Единый радиус точечного наконечника."""
    return max(3.0 * max(0.01, float(visual_scale)),
               _arrow_head_size(pen_width, visual_scale) * 0.30)


# ==================== ArrowItem ====================
class ArrowItem(QGraphicsItem):
    """Прямая стрелка с наконечником."""

    def __init__(self, start, end, pen, head_type='triangle', visual_scale=1.0):
        super().__init__()
        self._visual_scale = max(0.01, float(visual_scale))
        self._head_type = head_type
        self._start = start
        self._end = end
        self._line_end = start
        self._p1 = end
        self._p2 = end
        self._p3 = end
        self._head_path = QPainterPath()
        self._pen = QPen(pen)
        self._pen.setCapStyle(Qt.FlatCap)
        self._pen.setJoinStyle(Qt.MiterJoin)
        self._brush = QColor(pen.color())
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setCacheMode(QGraphicsItem.NoCache)
        self.set_line(start, end)

    def set_head_type(self, head_type):
        if head_type not in ('triangle','barbed','dot') or self._head_type == head_type: return
        self.prepareGeometryChange()
        self._head_type = head_type
        self._update_geometry()
        self.update()

    def head_type(self):
        """Возвращает текущий тип наконечника."""
        return self._head_type

    def set_line(self, start, end):
        self.prepareGeometryChange()
        self._start = start
        self._end = end
        self._update_geometry()
        self.update()

    def setPen(self, pen):
        self.prepareGeometryChange()
        self._pen = QPen(pen)
        self._pen.setCapStyle(Qt.FlatCap)
        self._pen.setJoinStyle(Qt.MiterJoin)
        self._brush = QColor(pen.color())
        self._update_geometry()
        self.update()

    def pen(self):
        """Возвращает текущее перо."""
        return self._pen

    def _update_geometry(self):
        start, end = self._start, self._end
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)
        if length == 0:
            self._line_end = start
            self._p1 = end
            self._p2 = end
            self._p3 = end
            self._shape_path = QPainterPath()
            return

        pw = self._pen.widthF()
        shaft_width = _arrow_shaft_width(pw)
        arrow_size = _arrow_head_size(pw, self._visual_scale)
        angle = math.atan2(dy, dx)
        ar = math.radians(20)

        self._p1 = end
        self._p2 = end - QPointF(arrow_size * math.cos(angle - ar),
                                 arrow_size * math.sin(angle - ar))
        self._p3 = end - QPointF(arrow_size * math.cos(angle + ar),
                                 arrow_size * math.sin(angle + ar))
        if self._head_type == 'dot':
            radius = _dot_head_radius(pw, self._visual_scale)
            self._line_end = end - QPointF(math.cos(angle)*radius, math.sin(angle)*radius)
        else:
            # У наконечника с зацепами стержень заканчивается в выемке,
            # а не заходит за неё и не заливает её.
            if self._head_type == 'barbed':
                head_back = _arrow_head_trim_back(arrow_size, 'barbed')
            else:
                head_back = arrow_size * math.cos(ar)
            t = (length - head_back) / length
            self._line_end = QPointF(start.x()+dx*t, start.y()+dy*t)

        shape = QPainterPath()
        self._head_path = QPainterPath()
        if self._head_type == 'dot':
            radius = _dot_head_radius(pw, self._visual_scale)
            self._head_path.addEllipse(end, radius, radius)
        elif self._head_type == 'triangle':
            self._head_path.moveTo(self._p2); self._head_path.lineTo(self._p1); self._head_path.lineTo(self._p3); self._head_path.closeSubpath()
        else:
            self._head_path.addPolygon(_arrow_head_polygon(end,angle,arrow_size,self._head_type)); self._head_path.closeSubpath()

        # Обводка линии с теми же Cap/Join, что в paint()
        line_path = QPainterPath(start)
        line_path.lineTo(self._line_end)
        line_stroker = QPainterPathStroker()
        line_stroker.setWidth(shaft_width)
        line_stroker.setCapStyle(Qt.RoundCap)
        line_stroker.setJoinStyle(Qt.RoundJoin)
        shape.addPath(line_stroker.createStroke(line_path))

        # Обводка наконечника (как в paint: FlatCap/MiterJoin)
        head_stroker = QPainterPathStroker()
        head_stroker.setWidth(shaft_width)
        head_stroker.setCapStyle(Qt.FlatCap)
        head_stroker.setJoinStyle(Qt.MiterJoin)
        head_stroker.setMiterLimit(20.0)
        shape.addPath(head_stroker.createStroke(self._head_path))
        shape.addPath(self._head_path)

        self._shape_path = shape

    def boundingRect(self):
        if not hasattr(self, '_shape_path'):
            return QRectF()
        margin = _arrow_shaft_width(self._pen.widthF()) / 2 + 1
        return self._shape_path.boundingRect().adjusted(
            -margin, -margin, margin, margin)

    def shape(self):
        if not hasattr(self, '_shape_path'):
            return QPainterPath()
        stroker = QPainterPathStroker()
        stroker.setWidth(HIT_AREA_PADDING * 2)
        ep = stroker.createStroke(self._shape_path)
        ep.addPath(self._shape_path)
        return ep

    def paint(self, painter, option, widget):
        if not hasattr(self, '_line_end'):
            return

        # Линия
        lp = QPen(self._pen)
        lp.setWidthF(_arrow_shaft_width(self._pen.widthF()))
        lp.setCapStyle(Qt.RoundCap)
        lp.setJoinStyle(Qt.RoundJoin)
        painter.setPen(lp)
        painter.drawLine(self._start, self._line_end)

        # Наконечник
        hp = QPen(self._pen)
        hp.setWidthF(_arrow_shaft_width(self._pen.widthF()))
        hp.setCapStyle(Qt.FlatCap)
        hp.setJoinStyle(Qt.MiterJoin)
        # У острых засечек стандартного miter limit Qt недостаточно:
        # соединение обводки срезает вершины. Увеличиваем лимит, чтобы
        # сохранять острые концы даже при толстой линии.
        hp.setMiterLimit(20.0)
        painter.setPen(hp)
        painter.setBrush(self._brush)
        if self._head_type == 'dot':
            r = _dot_head_radius(self._pen.widthF(), self._visual_scale)
            painter.setPen(Qt.NoPen); painter.drawEllipse(self._end, r, r)
        elif self._head_type == 'triangle': painter.drawPolygon(QPolygonF([self._p2,self._p1,self._p3]))
        else:
            a=math.atan2(self._end.y()-self._start.y(),self._end.x()-self._start.x())
            painter.drawPolygon(_arrow_head_polygon(
                self._end, a,
                _arrow_head_size(self._pen.widthF(), self._visual_scale),
                self._head_type))

        # Рамка выделения
        if option.state & QStyle.State_Selected:
            pen = QPen(QColor(0, 120, 215), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect().adjusted(2, 2, -2, -2))


# ==================== CurvedArrowItem ====================
class CurvedArrowItem(QGraphicsPathItem):
    """Изогнутая стрелка (квадратичная кривая Безье).
    Кривая обрезается внутри тела наконечника, чтобы обводка
    не выходила за его пределы при любой толщине пера."""

    # Коэффициент притапливания: 1.0 = по основанию, <1.0 = глубже
    TRIM_FACTOR = 0.65

    def __init__(self, start, end, ctrl, pen, head_type='triangle', visual_scale=1.0):
        super().__init__()
        self._visual_scale = max(0.01, float(visual_scale))
        self._head_type = head_type
        self._start = start
        self._end = end
        self._ctrl = ctrl
        self._pen = QPen(pen)
        self.setFlags(QGraphicsPathItem.ItemIsMovable | QGraphicsPathItem.ItemIsSelectable)
        self.setCacheMode(QGraphicsItem.NoCache)
        self.setPen(pen)
        self.build_path(start, end, ctrl)

    def set_head_type(self, head_type):
        if head_type not in ('triangle','barbed','dot') or self._head_type == head_type: return
        self.prepareGeometryChange(); self._head_type=head_type; self.build_path(self._start,self._end,self._ctrl); self.update()

    def head_type(self):
        """Возвращает текущий тип наконечника."""
        return self._head_type

    def set_curve(self, start, end, ctrl):
        self.prepareGeometryChange()
        self._start = start
        self._end = end
        self._ctrl = ctrl
        self.build_path(start, end, ctrl)

    def _trim_parameter(self, back_offset):
        """Возвращает t обрезки кривой или None для полной кривой."""
        start, end, ctrl = self._start, self._end, self._ctrl
        dx = end.x() - ctrl.x()
        dy = end.y() - ctrl.y()
        if math.hypot(dx, dy) < 1 or back_offset < 1:
            return None
        total_len = math.hypot(end.x() - start.x(), end.y() - start.y())
        if back_offset >= total_len * 0.8:
            return None
        t_cut = self._find_t_for_distance(start, ctrl, end, back_offset)
        if t_cut <= 0.05:
            return None
        return t_cut

    def _curve_tangent_angle(self, t):
        """Направление касательной квадратичной кривой в параметре t."""
        start, end, ctrl = self._start, self._end, self._ctrl
        tx = (2.0 * (1.0 - t) * (ctrl.x() - start.x())
              + 2.0 * t * (end.x() - ctrl.x()))
        ty = (2.0 * (1.0 - t) * (ctrl.y() - start.y())
              + 2.0 * t * (end.y() - ctrl.y()))
        if math.hypot(tx, ty) == 0:
            tx = end.x() - ctrl.x()
            ty = end.y() - ctrl.y()
        if math.hypot(tx, ty) == 0:
            return None
        return math.atan2(ty, tx)

    def _head_geometry(self):
        """Возвращает (end, angle, arrow_size) в единой системе расчёта."""
        end_point = self._end
        asz = _arrow_head_size(self._pen.widthF(), self._visual_scale)
        back_offset = _arrow_head_trim_back(
            asz, self._head_type, self.TRIM_FACTOR)
        t_cut = self._trim_parameter(back_offset)
        if t_cut is None:
            angle = self._curve_tangent_angle(1.0)
        else:
            # На больших масштабах участок кривой внутри наконечника
            # заметно изгибается. Касательная в t_cut сильнее «заваливает»
            # наконечник к стержню, а секущая от точки обрезки к острию —
            # к концу кривой. Берём среднее направление, чтобы стержень
            # входил в выемку без заметного перекоса на всех масштабах.
            tangent_angle = self._curve_tangent_angle(t_cut)
            cut_point = self._quad_bezier_point(
                self._start, self._ctrl, self._end, t_cut)
            dx = end_point.x() - cut_point.x()
            dy = end_point.y() - cut_point.y()
            if tangent_angle is None:
                angle = None
            elif math.hypot(dx, dy) == 0:
                angle = tangent_angle
            else:
                secant_angle = math.atan2(dy, dx)
                diff = math.atan2(
                    math.sin(secant_angle - tangent_angle),
                    math.cos(secant_angle - tangent_angle),
                )
                # На умеренном изгибе (×1–×5) достаточно половины
                # поправки. При сильном изгибе внутри крупного
                # наконечника (×10) доворачиваем почти до секущей,
                # чтобы ориентация соответствовала ~19°.
                correction = diff * 0.5
                excess = abs(diff) - math.radians(5.0)
                if excess > 0:
                    correction += math.copysign(excess * 0.9, diff)
                correction = max(-abs(diff), min(abs(diff), correction))
                angle = tangent_angle + correction
        if angle is None:
            return None
        return end_point, angle, asz

    def _head_path(self):
        """Строит контур наконечника для отрисовки и hit-test."""
        geometry = self._head_geometry()
        if geometry is None:
            return QPainterPath()
        end_point, angle, asz = geometry
        ar = math.radians(20)
        head = QPainterPath()
        if self._head_type == 'dot':
            radius = _dot_head_radius(self._pen.widthF(), self._visual_scale)
            head.addEllipse(end_point, radius, radius)
        elif self._head_type == 'triangle':
            p2 = end_point - QPointF(asz * math.cos(angle - ar),
                                     asz * math.sin(angle - ar))
            p3 = end_point - QPointF(asz * math.cos(angle + ar),
                                     asz * math.sin(angle + ar))
            head.moveTo(p2); head.lineTo(end_point); head.lineTo(p3)
            head.closeSubpath()
        else:
            head.addPolygon(_arrow_head_polygon(
                end_point, angle, asz, self._head_type))
            head.closeSubpath()
        return head

    def build_path(self, start, end, ctrl):
        """Строит обрезанную кривую, заканчивающуюся внутри наконечника."""
        pw = self._pen.widthF()
        asz = _arrow_head_size(pw, self._visual_scale)
        ar = math.radians(20)

        # Расстояние от острия до точки обрезки вдоль касательной
        back_offset = _arrow_head_trim_back(
            asz, self._head_type, self.TRIM_FACTOR)

        t_cut = self._trim_parameter(back_offset)
        if t_cut is None:
            path = QPainterPath()
            path.moveTo(start)
            path.quadTo(ctrl, end)
            self.setPath(path)
            return

        # Обрезаем кривую декомпозицией де Кастельжо
        p01 = self._lerp(start, ctrl, t_cut)
        p12 = self._lerp(ctrl, end, t_cut)
        p012 = self._lerp(p01, p12, t_cut)

        path = QPainterPath()
        path.moveTo(start)
        path.quadTo(p01, p012)
        self.setPath(path)

    @staticmethod
    def _lerp(a, b, t):
        """Линейная интерполяция между QPointF."""
        return QPointF(a.x() + t * (b.x() - a.x()),
                       a.y() + t * (b.y() - a.y()))

    @staticmethod
    def _quad_bezier_point(start, ctrl, end, t):
        """Точка на квадратичной кривой Безье при параметре t."""
        mt = 1.0 - t
        x = mt * mt * start.x() + 2 * mt * t * ctrl.x() + t * t * end.x()
        y = mt * mt * start.y() + 2 * mt * t * ctrl.y() + t * t * end.y()
        return QPointF(x, y)

    def _find_t_for_distance(self, start, ctrl, end, target_distance):
        """Бинарный поиск параметра t, при котором точка на кривой
        находится на расстоянии target_distance от end."""
        lo, hi = 0.0, 1.0
        for _ in range(30):
            mid = (lo + hi) / 2.0
            point = self._quad_bezier_point(start, ctrl, end, mid)
            dist = math.hypot(point.x() - end.x(), point.y() - end.y())
            if dist > target_distance:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    def setPen(self, pen):
        self.prepareGeometryChange()
        self._pen = QPen(pen)
        super().setPen(pen)
        self.build_path(self._start, self._end, self._ctrl)

    def pen(self):
        """Возвращает текущее перо."""
        return self._pen

    def paint(self, painter, option, widget):
        pw = self._pen.widthF()
        shaft_width = _arrow_shaft_width(pw)

        # Кривая — рисуем напрямую с RoundCap (как у прямой стрелки)
        lp = QPen(self._pen)
        lp.setWidthF(shaft_width)
        lp.setCapStyle(Qt.RoundCap)
        lp.setJoinStyle(Qt.RoundJoin)
        painter.setPen(lp)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self.path())

        # Наконечник — рисуется по оригинальным _end и _ctrl
        geometry = self._head_geometry()
        if geometry is not None:
            end_point, angle, asz = geometry
            ar = math.radians(20)
            p1 = end_point
            p2 = end_point - QPointF(asz * math.cos(angle - ar),
                                     asz * math.sin(angle - ar))
            p3 = end_point - QPointF(asz * math.cos(angle + ar),
                                     asz * math.sin(angle + ar))

            hp = QPen(self._pen)
            hp.setWidthF(shaft_width)
            hp.setCapStyle(Qt.FlatCap)
            hp.setJoinStyle(Qt.MiterJoin)
            # У острых засечек стандартного miter limit Qt недостаточно:
            # соединение обводки срезает вершины. Увеличиваем лимит, чтобы
            # сохранять острые концы даже при толстой линии.
            hp.setMiterLimit(20.0)
            painter.setPen(hp)
            painter.setBrush(QColor(self._pen.color()))
            if self._head_type == 'dot':
                radius = _dot_head_radius(pw, self._visual_scale)
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(end_point, radius, radius)
            elif self._head_type == 'triangle':
                painter.drawPolygon(QPolygonF([p2, p1, p3]))
            else:
                painter.drawPolygon(_arrow_head_polygon(
                    end_point, angle, asz, self._head_type))

        # Рамка выделения
        if option.state & QStyle.State_Selected:
            pen = QPen(QColor(0, 120, 215), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect().adjusted(2, 2, -2, -2))

    def boundingRect(self):
        pw = self._pen.widthF()
        arrow_size = _arrow_head_size(pw, self._visual_scale)
        shaft_width = _arrow_shaft_width(pw)
        margin = arrow_size * 1.25 + shaft_width / 2.0 + 2.0
        return self.path().boundingRect().adjusted(-margin, -margin, margin, margin)

    def shape(self):
        stroker = QPainterPathStroker()
        stroker.setWidth(HIT_AREA_PADDING * 2)
        path = stroker.createStroke(self.path())
        # Добавляем область наконечника для корректного клика
        head = self._head_path()
        if not head.isEmpty():
            head_stroker = QPainterPathStroker()
            head_stroker.setWidth(_arrow_shaft_width(self._pen.widthF()))
            head_stroker.setCapStyle(Qt.FlatCap)
            head_stroker.setJoinStyle(Qt.MiterJoin)
            head_stroker.setMiterLimit(20.0)
            path.addPath(head_stroker.createStroke(head))
            path.addPath(head)
        return path

    def isEmpty(self):
        return math.hypot(self._end.x() - self._start.x(),
                          self._end.y() - self._start.y()) < 1


# ==================== DimensionItem ====================
class DimensionItem(QGraphicsItem):
    """
    Размерная линия с засечками и стрелками.
    Текст создаётся отдельно и не входит в состав.
    """

    # ------ НАСТРАИВАЕМЫЕ ПАРАМЕТРЫ ЗАСЕЧЕК ------
    TICK_LENGTH_FACTOR = 1.2
    TICK_GAP_FACTOR = -0.5
    # ----------------------------------------------

    def __init__(self, start, end, pen, text_color=None, visual_scale=1.0):
        super().__init__()
        self._visual_scale = max(0.01, float(visual_scale))
        self._start = start
        self._end = end
        self._pen = QPen(pen)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setCacheMode(QGraphicsItem.NoCache)
        self.setZValue(10)

    def setRect(self, start, end):
        self.prepareGeometryChange()
        self._start = start
        self._end = end
        self.update()

    def setPen(self, pen):
        self._pen = QPen(pen)
        self.update()

    def pen(self):
        """Возвращает текущее перо."""
        return self._pen

    def boundingRect(self):
        start = self._start
        end = self._end
        if start == end:
            return QRectF(start, QPointF(1, 1))
        margin = max(30 * self._visual_scale,
                     self._pen.widthF() * 5 + 20 * self._visual_scale)
        return QRectF(start, end).normalized().adjusted(-margin, -margin, margin, margin)

    def shape(self):
        path = QPainterPath()
        path.addRect(self.boundingRect().adjusted(-HIT_AREA_PADDING, -HIT_AREA_PADDING,
                                                  HIT_AREA_PADDING, HIT_AREA_PADDING))
        return path

    def paint(self, painter, option, widget):
        start = self._start
        end = self._end
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)
        if length == 0:
            return

        angle = math.atan2(dy, dx)
        pen_color = self._pen.color()
        pen_width = self._pen.widthF()
        arrow_size = 8 * self._visual_scale + pen_width * 3
        ar = math.radians(20)

        # Единичные векторы
        e = QPointF(math.cos(angle), math.sin(angle))
        perp = QPointF(-math.sin(angle), math.cos(angle))

        # Точки стрелок
        back_offset = arrow_size * math.cos(ar)
        base_end = end - e * back_offset
        p2_end = end - QPointF(arrow_size * math.cos(angle - ar),
                               arrow_size * math.sin(angle - ar))
        p3_end = end - QPointF(arrow_size * math.cos(angle + ar),
                               arrow_size * math.sin(angle + ar))

        base_start = start + e * back_offset
        p2_start = start + QPointF(arrow_size * math.cos(angle - ar),
                                   arrow_size * math.sin(angle - ar))
        p3_start = start + QPointF(arrow_size * math.cos(angle + ar),
                                   arrow_size * math.sin(angle + ar))

        # Основная линия
        pen = QPen(pen_color, pen_width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(base_start, base_end)

        # Засечки
        tick_length = arrow_size * self.TICK_LENGTH_FACTOR
        half_tick = tick_length / 2.0
        tick_gap = pen_width * self.TICK_GAP_FACTOR

        tick_center_start = start + e * tick_gap
        tick_start1 = tick_center_start - perp * half_tick
        tick_end1 = tick_center_start + perp * half_tick
        painter.setPen(QPen(pen_color, pen_width))
        painter.drawLine(tick_start1, tick_end1)

        tick_center_end = end - e * tick_gap
        tick_start2 = tick_center_end - perp * half_tick
        tick_end2 = tick_center_end + perp * half_tick
        painter.drawLine(tick_start2, tick_end2)

        # Стрелки
        painter.setBrush(pen_color)
        painter.setPen(QPen(pen_color, max(1.0, self._visual_scale)))
        painter.drawPolygon(QPolygonF([p2_end, end, p3_end]))
        painter.drawPolygon(QPolygonF([p2_start, start, p3_start]))

        # Рамка выделения
        if option.state & QStyle.State_Selected:
            pen = QPen(QColor(0, 120, 215), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect().adjusted(2, 2, -2, -2))