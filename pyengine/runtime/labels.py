"""Draws name tags over a finished picture of the world."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter

from pyengine.core import Controller, NameTag, ProximityPrompt


def draw(image, workspace, place, ratio):
    """place(tag) gives the screen point above the tag's parent, or None."""
    tags, bars = [], []  # (object, text, colour, size)
    for n in workspace.descendants():
        owner = n.parent
        if owner is None or not getattr(owner, "visible", True):
            continue
        if isinstance(n, NameTag) and n.visible:
            tags.append((n, n.text or owner.name, tuple(n.color), n.text_size))
        elif isinstance(n, ProximityPrompt) and n.shown:
            tags.append((n, f"[{n.key.upper()}] {n.action_text}", (255, 230, 120), 16))
        elif isinstance(n, Controller) and 0 < n.health < n.max_health:
            bars.append(n)
    if not tags and not bars:
        return image
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.TextAntialiasing)
        for tag, text, color, size in tags:
            point = place(tag)
            if point is None:
                continue
            font = QFont()
            font.setBold(True)
            font.setPixelSize(max(1, round(size * ratio)))
            painter.setFont(font)
            x, y = point
            box = QRectF(x - 300, y - font.pixelSize() * 1.6, 600, font.pixelSize() * 1.5)
            painter.setPen(QColor(0, 0, 0, 180))  # a shadow keeps it readable on any background
            painter.drawText(box.translated(ratio, ratio), Qt.AlignCenter, text)
            painter.setPen(QColor(*color))
            painter.drawText(box, Qt.AlignCenter, text)
        painter.setPen(Qt.NoPen)
        for steering in bars:
            point = place(steering)
            if point is None:
                continue
            left = steering.health / steering.max_health
            box = QRectF(point[0] - 24 * ratio, point[1] - 5 * ratio, 48 * ratio, 5 * ratio)
            painter.fillRect(box.adjusted(-ratio, -ratio, ratio, ratio), QColor(0, 0, 0, 170))
            box.setWidth(box.width() * left)
            painter.fillRect(box, QColor.fromHsvF(left / 3, 0.75, 0.85))  # red to green
    return image
