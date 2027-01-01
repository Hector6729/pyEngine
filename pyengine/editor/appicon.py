"""The icon of an exported app: assets/icon.png if the project has one, else a drawn default."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF


def default_image(size=512):
    """A cube on a rounded square."""
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 100, size / 100)
    back = QLinearGradient(0, 0, 0, 100)
    back.setColorAt(0, QColor("#3d8bfd"))
    back.setColorAt(1, QColor("#1c3f7a"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(back)
    painter.drawRoundedRect(8, 8, 84, 84, 19, 19)
    for colour, corners in (("#ffffff", ((50, 24), (74, 37), (50, 50), (26, 37))),
                            ("#b9d4ff", ((26, 37), (50, 50), (50, 78), (26, 64))),
                            ("#7fb0ff", ((50, 50), (74, 37), (74, 64), (50, 78)))):
        painter.setBrush(QColor(colour))
        painter.drawPolygon(QPolygonF([QPointF(*c) for c in corners]))
    painter.end()
    return image


def _png(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def write_icns(path, image):
    """A Mac icon file: a short header, then the picture as PNG in three sizes."""
    chunks = b""
    for kind, size in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512)):
        data = _png(image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        chunks += kind + struct.pack(">I", len(data) + 8) + data
    Path(path).write_bytes(b"icns" + struct.pack(">I", len(chunks) + 8) + chunks)


def project_image(project):
    """The project's own icon if it has a readable one."""
    custom = Path(project) / "assets" / "icon.png"
    if custom.is_file():
        image = QImage(str(custom))
        if not image.isNull():
            return image
    return default_image()
