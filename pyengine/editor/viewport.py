"""The design surface: shows the windows; click to select, drag to move or resize."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QWidget

from pyengine.core import GuiObject, UDim2, Window
from pyengine.runtime.gui_qt import GuiView

MARGIN, TITLE, HANDLE = 20, 26, 10


class _Table(QWidget):
    """What the windows lie on. Painted, so that they keep the colours they have when played."""

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor("#17181c"))


class _Overlay(QWidget):
    """Sits above the preview so clicks design the interface instead of using it."""

    def __init__(self, viewport, parent):
        super().__init__(parent)
        self.viewport_ = viewport
        self.press = None  # (start point, node, property, value before)
        self.setFocusPolicy(Qt.ClickFocus)

    def paintEvent(self, _):
        rect = self.viewport_.rect_of(self.viewport_.selected)
        if rect is None:
            return
        painter = QPainter(self)
        painter.setPen(QPen(QColor("#3d8bff"), 2))
        painter.drawRect(rect)
        if isinstance(self.viewport_.selected, GuiObject):
            painter.setPen(QPen(QColor("#3d8bff"), 1.5))
            painter.setBrush(Qt.white)
            painter.drawRect(self._handle(rect))

    @staticmethod
    def _handle(rect):
        return QRect(rect.right() - HANDLE // 2, rect.bottom() - HANDLE // 2, HANDLE, HANDLE)

    def mousePressEvent(self, event):
        view, point = self.viewport_, event.position().toPoint()
        rect = view.rect_of(view.selected)
        resizing = (isinstance(view.selected, GuiObject) and rect is not None
                    and self._handle(rect).contains(point))
        node = view.selected if resizing else view.node_at(point)
        if not resizing:
            view.editor.select(node)
        self.press = None
        if isinstance(node, GuiObject):
            name = "size" if resizing else "position"
            self.press = (point, node, name, getattr(node, name))
        self.update()

    def _apply_drag(self, point):
        start, node, name, old = self.press
        moved = point - start
        if moved.manhattanLength() > 2 or getattr(node, name) != old:
            self.viewport_.editor.preview(node, name, UDim2(
                old.x_scale, old.x_offset + moved.x(), old.y_scale, old.y_offset + moved.y()))

    def mouseMoveEvent(self, event):
        if self.press is not None:
            self._apply_drag(event.position().toPoint())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.press is None:
            return
        self._apply_drag(event.position().toPoint())
        _, node, name, old = self.press
        self.press = None
        self.viewport_.editor.commit_preview(node, {name: old})
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.viewport_.editor.delete(self.viewport_.selected)
        else:
            super().keyPressEvent(event)


class Viewport(QScrollArea):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.renderer = self.drawn_for = None
        self.view = None
        self.overlay = None
        self.selected = None
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)

    def rebuild(self, game, selected, assets=None):
        if self.view is not None:
            self.view.close()
        self.selected = selected
        canvas = _Table()
        if self.drawn_for != (assets, self.editor.project_type):
            self.renderer = None
        self.view = GuiView(game, canvas, assets=assets, log=self.editor.log,
                            kind=self.editor.project_type, renderer=self.renderer)
        # The next view uses the same renderer: each holds tens of megabytes of pictures.
        self.renderer, self.drawn_for = self.view._renderer, (assets, self.editor.project_type)
        x, height = MARGIN, 0
        for window in game.gui.children:
            if not isinstance(window, Window):
                continue
            widget = self.view.widgets[window]
            title = QLabel(window.title, canvas)
            title.setStyleSheet("background: #2c3038; color: #e3e6eb; padding-left: 8px;"
                                "border-top-left-radius: 6px; border-top-right-radius: 6px;")
            title.setGeometry(x, MARGIN, max(1, window.width), TITLE)
            widget.move(x, MARGIN + TITLE)
            widget.setAutoFillBackground(True)
            x += max(1, window.width) + MARGIN
            height = max(height, window.height)
        canvas.setMinimumSize(x, height + 2 * MARGIN + TITLE)
        self.view.show()
        self.overlay = _Overlay(self, canvas)
        self.overlay.resize(4000, 4000)
        self.overlay.raise_()
        self.setWidget(canvas)

    def rect_of(self, node):
        widget = self.view.widgets.get(node) if self.view else None
        if widget is None:
            return None
        return QRect(widget.mapTo(self.widget(), QPoint(0, 0)), widget.size())

    def node_at(self, point):
        """The topmost object at a point; children are drawn over their parents."""
        found = None
        for node in self.editor.game.gui.descendants():
            rect = self.rect_of(node)
            if rect is not None and rect.contains(point) and getattr(node, "visible", True):
                found = node
        return found
