"""What both design views share for showing things that cannot be seen."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from pyengine.core import ParticleEmitter, ProximityPrompt

HIDDEN = QColor(255, 255, 255, 150)
NEAR = 7  # pixels from an outline that still count as a click on it


def unseen(node):
    """A Part or Sprite that would draw nothing."""
    return not node.visible or node.transparency >= 1


def silent(node):
    """An effect or prompt that shows nothing of its own while editing."""
    return isinstance(node, ProximityPrompt) or (
        isinstance(node, ParticleEmitter) and not node.enabled)


def distance_to(point, segments):
    """Pixels from a QPointF to the nearest of [(a, b)] screen segments."""
    best = math.inf
    for (ax, ay), (bx, by) in segments:
        dx, dy = bx - ax, by - ay
        along = ((point.x() - ax) * dx + (point.y() - ay) * dy) / (dx * dx + dy * dy or 1)
        along = max(0.0, min(1.0, along))
        best = min(best, math.hypot(point.x() - ax - dx * along, point.y() - ay - dy * along))
    return best


def dashed(painter, segments, colour=HIDDEN, width=1.5):
    painter.setPen(QPen(colour, width, Qt.DashLine))
    for a, b in segments:
        painter.drawLine(QPointF(*a), QPointF(*b))


def badge(painter: QPainter, node, at, highlighted):
    """A round marker saying what kind of thing is here."""
    centre = QPointF(*at)
    painter.setPen(QPen(QColor("#ffb000" if highlighted else "white"), 2))
    painter.setBrush(QColor(30, 32, 36, 210))
    painter.drawEllipse(centre, 12, 12)
    kind = node.class_name
    painter.setPen(QColor("white"))
    if kind.startswith("Camera"):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawRect(QRectF(at[0] - 7, at[1] - 4, 9, 8))
        painter.drawPolygon(QPolygonF([centre + QPointF(*d) for d in ((2, 0), (7, -4), (7, 4))]))
    elif kind == "PointLight":  # a little sun in the light's own colour
        colour = QColor(node.color.r, node.color.g, node.color.b)
        painter.setPen(QPen(colour, 1.5))
        for step in range(8):
            d = QPointF(math.cos(math.tau * step / 8), math.sin(math.tau * step / 8))
            painter.drawLine(centre + d * 6, centre + d * 9)
        painter.setPen(Qt.NoPen)
        painter.setBrush(colour)
        painter.drawEllipse(centre, 4, 4)
    else:
        letter = "E" if kind == "ProximityPrompt" else "✦"
        painter.drawText(QRectF(at[0] - 10, at[1] - 10, 20, 20), Qt.AlignCenter, letter)
    if highlighted:
        painter.setPen(QColor("white"))
        painter.drawText(centre + QPointF(-20, 30), node.name)
    painter.setBrush(Qt.NoBrush)
