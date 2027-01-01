"""The handles drawn over the 3D view, and the compass in its corner."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainterPath, QPen, QPolygonF

from pyengine.runtime.math3d import dot

AXES = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
COLORS = ("#f2545b", "#6cc04a", "#4a90ff")
ACTIVE = "#ffd43b"
OUTLINE = "#ff991a"  # around what is selected
NAMES = "XYZ"


def _round(color, middle, side):
    """Light on one side and dark on the other, so that a flat shape looks solid."""
    fill = QLinearGradient(middle + side, middle - side)
    fill.setColorAt(0, color.lighter(125))
    fill.setColorAt(1, color.darker(150))
    return fill


def _along(start, end):
    way = end - start
    unit = way / (math.hypot(way.x(), way.y()) or 1)
    return unit, QPointF(-unit.y(), unit.x())


def letter(painter, at, text, color):
    font = QFont(painter.font())
    font.setPixelSize(12)
    font.setBold(True)
    painter.setFont(font)
    for shift, ink in (((1, 1), QColor(0, 0, 0, 150)), ((0, 0), QColor(color))):
        painter.setPen(ink)
        painter.drawText(QRectF(at.x() - 9 + shift[0], at.y() - 9 + shift[1], 18, 18),
                         Qt.AlignCenter, text)


def arrow(painter, start, end, color):
    color, (unit, side) = QColor(color), _along(start, end)
    painter.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(start + unit * 7, end)
    base = end - unit * 3
    cone = QPainterPath(base + side * 6.5)
    cone.quadTo(base - unit * 4, base - side * 6.5)
    cone.lineTo(end + unit * 14)
    cone.closeSubpath()
    painter.fillPath(cone, _round(color, base, side * 6.5))


def cube(painter, start, end, color):
    color = QColor(color)
    painter.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(start, end)
    painter.setPen(QPen(color.darker(190), 1))
    painter.setBrush(_round(color, end, QPointF(-6, -6)))
    painter.drawRoundedRect(QRectF(end.x() - 5.5, end.y() - 5.5, 11, 11), 2, 2)
    painter.setBrush(Qt.NoBrush)


def square(painter, box):
    """A small white square to resize by, on an edge or corner."""
    painter.setPen(QPen(QColor(OUTLINE).darker(160), 1))
    painter.setBrush(QColor("white"))
    painter.drawRect(box)
    painter.setBrush(Qt.NoBrush)


def ring(painter, points, front, color):
    """The half that faces away is drawn faint. front says which points are on the near side."""
    for near in (False, True):
        ink = QColor(color)
        ink.setAlpha(255 if near else 70)
        painter.setPen(QPen(ink, 3 if near else 1.5, Qt.SolidLine, Qt.RoundCap))
        run = []
        for point, here in zip((*points, None), (*front, None)):
            if here is near:
                run.append(QPointF(*point))
            elif run:
                painter.drawPolyline(QPolygonF([*run, QPointF(*point)] if point else run))
                run = []


def hub(painter, at):
    """The middle that the handles share."""
    painter.setPen(QPen(QColor(30, 32, 36, 200), 1))
    painter.setBrush(QColor("#eef0f4"))
    painter.drawEllipse(at, 4, 4)
    painter.setBrush(Qt.NoBrush)


class Compass:
    """Shows which way the view is turned. Clicking an end looks at the world from there."""

    # (axis, side) -> (yaw, pitch)
    LOOK = {(0, 1): (90, 0), (0, -1): (-90, 0), (1, 1): (180, 0), (1, -1): (0, 0),
            (2, 1): (0, 89), (2, -1): (0, -89)}
    REACH, EDGE = 30, 52  # pixels: middle to ends, and middle to the corner's sides

    def __init__(self):
        self.over = None

    def ends(self, view, width):
        """[(how far away, (axis, side), where on screen)], the farthest first."""
        found = []
        for index, axis in enumerate(AXES):
            for side in (1, -1):
                found.append((side * dot(axis, view.forward), (index, side), QPointF(
                    width - self.EDGE + side * dot(axis, view.right) * self.REACH,
                    self.EDGE - side * dot(axis, view.up) * self.REACH)))
        return sorted(found, key=lambda end: -end[0])

    def at(self, view, width, point):
        """The (axis, side) under the mouse, or None."""
        for _, name, at in reversed(self.ends(view, width)):
            if math.hypot(point.x() - at.x(), point.y() - at.y()) <= 10:
                return name
        return None

    def draw(self, painter, view, width):
        middle = QPointF(width - self.EDGE, self.EDGE)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(20, 22, 26, 110 if self.over else 60))
        painter.drawEllipse(middle, self.REACH + 13, self.REACH + 13)
        for _, (index, side), at in self.ends(view, width):
            color = QColor(ACTIVE if self.over == (index, side) else COLORS[index])
            if side > 0:
                painter.setPen(QPen(color, 2.5, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(middle, at)
                painter.setPen(Qt.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(at, 9, 9)
                font = QFont(painter.font())
                font.setPixelSize(11)
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(QColor("#15171b"))
                painter.drawText(QRectF(at.x() - 9, at.y() - 9, 18, 18), Qt.AlignCenter,
                                 NAMES[index])
            else:
                painter.setPen(QPen(color, 1.5))
                painter.setBrush(QColor(20, 22, 26, 170))
                painter.drawEllipse(at, 6.5, 6.5)
        painter.setBrush(Qt.NoBrush)
