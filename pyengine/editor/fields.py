"""The small widgets that the Properties panel is made of."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QSizePolicy, QWidget)

from pyengine.core import UDim2, Vector2

from .gizmos import COLORS
from .theme import ACCENT, MUTED


def _painter(widget):
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.Antialiasing)
    return painter


class Check(QCheckBox):
    """A tick box that is easy to see on a dark panel."""

    def sizeHint(self):
        return QSize(20, 20)

    def hitButton(self, point):
        return QRectF(0, 0, 22, self.height()).contains(QPointF(point))

    def paintEvent(self, event):
        painter, on, top = _painter(self), self.isChecked(), (self.height() - 16) // 2
        painter.setPen(QColor(ACCENT if on or self.hasFocus() else "#5a6170"))
        painter.setBrush(QColor("#2f6fd0" if on else "#1b1d22"))
        painter.drawRoundedRect(QRectF(0.5, top + 0.5, 15, 15), 3, 3)
        if on:
            painter.setPen(QPen(QColor("white"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline(QPolygonF([QPointF(4.5, top + 8.3), QPointF(7, top + 11),
                                            QPointF(11.8, top + 5.2)]))


class Choice(QComboBox):
    """A drop-down as wide as its column. The wheel scrolls the panel, not the choice."""

    def __init__(self, names, index):
        super().__init__()
        self.addItems(names)
        self.setCurrentIndex(index)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        painter, middle = _painter(self), self.height() / 2
        painter.setPen(QColor(ACCENT if self.hasFocus() else "#3a3f49"))
        painter.setBrush(QColor("#2c3038" if self.underMouse() else "#1b1d22"))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        painter.setPen(QColor("#e3e6eb"))
        painter.drawText(self.rect().adjusted(8, 0, -20, 0), Qt.AlignVCenter,
                         self.fontMetrics().elidedText(self.currentText(), Qt.ElideRight,
                                                       self.width() - 28))
        painter.setPen(QPen(QColor(MUTED), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        right = self.width() - 9
        painter.drawPolyline(QPolygonF([QPointF(right - 7, middle - 1.5),
                                        QPointF(right - 3.5, middle + 2),
                                        QPointF(right, middle - 1.5)]))


class Drag(QLabel):
    """A name that changes its number when it is dragged sideways."""

    began, moved, ended = Signal(), Signal(float), Signal()  # moved: pixels since the start

    def __init__(self, text):
        super().__init__(text)
        self.setCursor(Qt.SizeHorCursor)
        self.start = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().x()
            self.began.emit()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.moved.emit(event.globalPosition().x() - self.start)

    def mouseReleaseEvent(self, event):
        if self.start is not None:
            self.start = None
            self.ended.emit()


class Share(QLineEdit):
    """A number from 0 to 1, with a line under it that shows how much that is."""

    def paintEvent(self, event):
        super().paintEvent(event)
        try:
            share = max(0.0, min(1.0, float(self.text())))
        except ValueError:
            return
        QPainter(self).fillRect(QRectF(2, self.height() - 3, (self.width() - 4) * share, 2),
                                QColor(ACCENT))


class Numbers(QWidget):
    """A box for each number of a position or size. Reads and writes them as one text."""

    editingFinished = Signal()

    def __init__(self, kind, name, text):
        super().__init__()
        first = "WH" if kind is UDim2 and name == "size" else "XYZ"
        names = [(first[i // 2], "%" if i % 2 == 0 else "px") for i in range(4)] \
            if kind is UDim2 else [(letter, "") for letter in first[:2 if kind is Vector2 else 3]]
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.boxes, self.letters = [], []
        for index, (letter, unit) in enumerate(names):
            pixels, box = unit == "px", QLineEdit()
            mark = Drag("px" if pixels else letter)
            mark.setObjectName("letter")
            mark.setFixedWidth(18 if pixels else 15)
            mark.setAlignment(Qt.AlignCenter)
            mark.setStyleSheet(f"color: {MUTED if pixels else COLORS['WXHYZ'.index(letter) // 2]};")
            mark.setToolTip("Drag sideways to change")
            box.setObjectName(f"{name}.{index}")
            box.setMinimumWidth(20)
            box.setProperty("joined", True)
            if unit:
                box.setToolTip("Pixels, added to the share" if pixels
                               else "Share of the space it is in (1 is all of it)")
            box.editingFinished.connect(self.editingFinished)
            pair = QHBoxLayout()
            pair.setSpacing(0)
            pair.addWidget(mark)
            pair.addWidget(box, 1)
            grid.addLayout(pair, index // 2 if unit else 0, index % 2 if unit else index)
            self.boxes.append(box)
            self.letters.append(mark)
        self.setText(text)

    def hasFocus(self):
        return any(box.hasFocus() for box in self.boxes)

    def text(self):
        return ", ".join(box.text() for box in self.boxes)

    def setText(self, text):
        parts = [part.strip() for part in text.split(",")]
        if len(parts) != len(self.boxes):
            parts = [text] + [""] * (len(self.boxes) - 1)
        for box, part in zip(self.boxes, parts):
            box.setText(part)
            box.setCursorPosition(0)
