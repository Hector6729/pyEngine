"""Draws the Gui service with Qt widgets and keeps the two in step."""

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt, Signal as QtSignal
from PySide6.QtGui import QColor, QCursor, QPalette, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsOpacityEffect, QLabel, QLineEdit,
                               QPlainTextEdit, QProgressBar, QPushButton, QSlider, QWidget)

from pyengine.core import (Button, Camera3D, CheckBox, DataGrid, Frame, GuiObject, ImageLabel,
                           Label, Layout, ProgressBar, Slider, TextBox, Window)

from .cameras import DRAG, LOCKED, current, turn
from .grid_qt import GridWidget
from .mouse import click
from .render2d import Renderer2D
from .render3d import Renderer3D
from .world_qt import World3DWidget, WorldWidget

_ALIGN = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight}
_UP = {"top": Qt.AlignTop, "center": Qt.AlignVCenter, "bottom": Qt.AlignBottom}
_KEYS = {Qt.Key_Return: "Enter", Qt.Key_Enter: "Enter", Qt.Key_Escape: "Escape",
         Qt.Key_Backspace: "Backspace", Qt.Key_Space: "Space", Qt.Key_Left: "Left",
         Qt.Key_Right: "Right", Qt.Key_Up: "Up", Qt.Key_Down: "Down", Qt.Key_Shift: "Shift"}


def _held_name(event):
    """A key name that does not depend on Shift: "A", "7", "Left", "Space"."""
    if event.key() in _KEYS:
        return _KEYS[event.key()]
    return chr(event.key()) if 32 < event.key() < 127 else ""


class _Lines(QPlainTextEdit):
    """A text box of several lines, with the names a QLineEdit uses."""

    def __init__(self, node, parent):
        super().__init__(parent)
        self.node = node
        self.textChanged.connect(self._typed)

    text, setText = QPlainTextEdit.toPlainText, QPlainTextEdit.setPlainText

    def _typed(self):
        most = self.node.max_length
        if 0 < most < len(self.text()):
            self.setText(self.text()[:most])
            self.moveCursor(self.textCursor().MoveOperation.End)
            return
        self.node.text = self.text()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
            self.node.submitted.fire()
        else:
            super().keyPressEvent(event)


class _Picture(QLabel):
    """Shows its picture stretched, whole, or filling the space with the edges cut off."""

    picture, fit = None, "stretch"

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.draw()

    def draw(self):
        if self.picture is None or self.picture.isNull() or not self.width() or not self.height():
            self.clear()
            return
        ratio = self.devicePixelRatioF()
        size = self.size() * ratio
        made = self.picture.scaled(size, {
            "stretch": Qt.IgnoreAspectRatio, "fit": Qt.KeepAspectRatio,
            "fill": Qt.KeepAspectRatioByExpanding}[self.fit], Qt.SmoothTransformation)
        made = made.copy(max(0, (made.width() - size.width()) // 2),
                         max(0, (made.height() - size.height()) // 2),
                         min(made.width(), size.width()), min(made.height(), size.height()))
        made.setDevicePixelRatio(ratio)
        self.setPixmap(made)


def _move_cursor(point):
    """Put the pointer back. A Mac only lets Qt's way do it with extra permission."""
    if sys.platform == "darwin":
        import ctypes

        class Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

        graphics = ctypes.CDLL(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        graphics.CGWarpMouseCursorPosition.argtypes = [Point]
        graphics.CGWarpMouseCursorPosition(Point(point.x(), point.y()))
        graphics.CGAssociateMouseAndMouseCursorPosition(1)  # no pause after the jump
    else:
        QCursor.setPos(point)


class _WindowWidget(QWidget):
    resized = QtSignal()

    def __init__(self, node, parent=None, input_state=None):
        super().__init__(parent)
        self.node = node
        self.input = input_state
        self.world = None
        self._drag = None
        self._pressed = None
        self._locked = False
        self.setMouseTracking(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.world is not None:
            self.world.resize(self.size())
        self.resized.emit()

    def _middle(self):
        return self.mapToGlobal(self.rect().center())

    def lock(self, on):
        """Take hold of the mouse for looking around, or let go."""
        if on == self._locked:
            return
        self._locked = on
        if self.input is not None:
            self.input.mouse.locked = on
            self.input.mouse.is_down = False
        if on:
            self.grabMouse(QCursor(Qt.BlankCursor))
            _move_cursor(self._middle())
        else:
            self.releaseMouse()

    def hideEvent(self, event):
        self.lock(False)
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.lock(False)
        if self.input is not None and not event.isAutoRepeat() and _held_name(event):
            self.input.press(_held_name(event))
        key = _KEYS.get(event.key(), event.text())
        if key == "Space":
            key = " "
        if key:
            self.node.key_pressed.fire(key)

    def keyReleaseEvent(self, event):
        if self.input is not None and not event.isAutoRepeat() and _held_name(event):
            self.input.release(_held_name(event))

    def _camera(self):
        """In a 3D game, dragging turns the camera and scrolling zooms."""
        if not isinstance(self.world, World3DWidget):
            return None
        camera = current(self.world.game.workspace)
        return camera if isinstance(camera, Camera3D) else None  # a static one stays put

    def mousePressEvent(self, event):
        camera = self._camera()
        if self._locked:
            if self.input is not None:
                self.input.mouse.is_down = True
            return
        if camera is not None and camera.lock_mouse:
            self.setFocus()
            self.lock(True)  # this click only takes hold of the mouse
            return
        self._drag = self._pressed = event.position()
        if self.input is not None:
            self.input.mouse.move(event.position())
            self.input.mouse.is_down = True

    def mouseMoveEvent(self, event):
        if self._locked:
            camera, middle = self._camera(), self._middle()
            moved = event.globalPosition().toPoint() - middle
            if camera is None or not camera.lock_mouse:
                self.lock(False)
            elif not moved.isNull():
                turn(camera, moved.x(), moved.y(), LOCKED)
                _move_cursor(middle)
            return
        if self.input is not None:
            self.input.mouse.move(event.position())
        camera = self._camera()
        if camera is not None and camera.can_turn and self._drag is not None:
            moved, self._drag = event.position() - self._drag, event.position()
            turn(camera, moved.x(), moved.y(), DRAG)

    def mouseReleaseEvent(self, event):
        if self._locked:
            if self.input is not None:
                self.input.mouse.is_down = False
                middle = self.rect().center()  # what is under the crosshair
                click(self.input.mouse, self.world, QPointF(middle))
            return
        self._drag = None
        if self.input is None or self._pressed is None:
            return
        self.input.mouse.is_down = False
        if (event.position() - self._pressed).manhattanLength() < 5:  # not a look-around drag
            click(self.input.mouse, self.world, event.position())
        self._pressed = None

    def wheelEvent(self, event):
        camera = self._camera()
        if camera is not None and camera.can_zoom:
            steps = event.angleDelta().y() / 120
            camera.distance = max(camera.closest, min(camera.farthest,
                                                         camera.distance * 0.9 ** steps))

    def changeEvent(self, event):
        super().changeEvent(event)
        # Otherwise a key stays "held" after switching to another program.
        if self.input is not None and not self.isActiveWindow():
            self.lock(False)
            self.input.clear()


class GuiView(QObject):
    def __init__(self, game, container=None, input_state=None, assets=None, log=print,
                 kind="2d", renderer=None):
        """With a container, windows are drawn inside it (the editor's preview)."""
        super().__init__()
        self.container = container
        self.input, self.assets, self.log = input_state, assets, log
        self._renderer = renderer  # one made before, to use again
        self.kind = kind
        self.game = game
        self.shown = False
        self.widgets = {}  # Instance -> QWidget
        self._links = {}  # Instance -> [(signal, handler)]
        self._listen(game.gui, "child_added", self._add_window)
        self._listen(game.gui, "child_removed", self._remove)
        for child in game.gui.children:
            self._add_window(child)

    def show(self):
        self.shown = True
        for node, widget in self.widgets.items():
            if isinstance(node, Window):
                self._frame(node, widget)
                widget.setFocus()

    def close(self):
        for node in list(self.widgets):
            self._remove(node)
        for node in list(self._links):
            self._unlisten(node)

    def _listen(self, node, event, handler):
        signal = getattr(node, event)
        signal.connect(handler)
        self._links.setdefault(node, []).append((signal, handler))

    def _unlisten(self, node):
        for signal, handler in self._links.pop(node, ()):
            signal.disconnect(handler)

    def _add_window(self, node):
        if isinstance(node, Window):
            widget = _WindowWidget(node, self.container, self.input)
            widget.setFocusPolicy(Qt.StrongFocus)
            widget.resize(node.width, node.height)
            widget.resized.connect(lambda: self._layout_children(node))
            self._set_world(node, widget)
            self._track(node, widget)
            if self.shown:
                self._frame(node, widget)

    def _frame(self, node, widget):
        """Show a window; its size and frame only count outside the editor's preview."""
        if self.container is None:
            most = 16777215  # Qt's word for no limit
            fixed = not node.resizable and not node.fullscreen
            widget.setMinimumSize(*((node.width, node.height) if fixed else (0, 0)))
            widget.setMaximumSize(*((node.width, node.height) if fixed else (most, most)))
            if node.fullscreen != widget.isFullScreen() or not widget.isVisible():
                (widget.showFullScreen if node.fullscreen else widget.showNormal)()
        else:
            widget.show()

    def _set_world(self, node, widget):
        if self.kind is None:  # a server without a screen draws nothing
            return
        if node.show_world and widget.world is None:
            if self.kind == "3d":
                self._renderer = self._renderer or Renderer3D(self.assets, self.log)
                widget.world = World3DWidget(self.game, self._renderer, widget)
            else:
                self._renderer = self._renderer or Renderer2D(self.assets, self.log)
                widget.world = WorldWidget(self.game, self._renderer, widget)
            widget.world.resize(widget.size())
            widget.world.lower()
            widget.world.show()
        elif not node.show_world and widget.world is not None:
            widget.world.deleteLater()
            widget.world = None

    def redraw(self):
        for widget in self.widgets.values():
            if isinstance(widget, _WindowWidget) and widget.world is not None:
                widget.world.update()

    def _add(self, node, parent):
        if isinstance(node, Layout):
            container = node.parent
            self._listen(node, "changed", lambda _: self._layout_children(container))
            self._layout_children(container)
            return
        if not isinstance(node, GuiObject):
            return
        if isinstance(node, Button):
            widget = QPushButton(parent)
            widget.setFocusPolicy(Qt.NoFocus)  # keys stay with the window
            widget.clicked.connect(lambda _=False: node.clicked.fire())
        elif isinstance(node, TextBox) and node.multiline:
            widget = _Lines(node, parent)
        elif isinstance(node, TextBox):
            widget = QLineEdit(parent)
            widget.textChanged.connect(lambda text: setattr(node, "text", text))
            widget.returnPressed.connect(node.submitted.fire)
        elif isinstance(node, Label):
            widget = QLabel(parent)
        elif isinstance(node, DataGrid):
            widget = GridWidget(node, parent)
        elif isinstance(node, CheckBox):
            widget = QCheckBox(parent)
            widget.setFocusPolicy(Qt.NoFocus)
            widget.clicked.connect(lambda on: self._checked(node, on))
        elif isinstance(node, Slider):
            widget = QSlider(Qt.Horizontal, parent)
            widget.setFocusPolicy(Qt.NoFocus)
            widget.setRange(0, 1000)
            widget.valueChanged.connect(lambda step: self._slid(node, step))
        elif isinstance(node, ProgressBar):
            widget = QProgressBar(parent)
            widget.setRange(0, 1000)
        elif isinstance(node, ImageLabel):
            widget = _Picture(parent)
            widget.setMinimumSize(1, 1)
        elif isinstance(node, Frame):
            widget = QFrame(parent)
            widget.setFrameShape(QFrame.StyledPanel)
        else:
            widget = QWidget(parent)
        self._track(node, widget)
        widget.setVisible(node.visible)
        self._place(node)
        self._stack(node.parent)

    def _stack(self, container):
        """Put the higher z_index on top."""
        nodes = [c for c in container.children if c in self.widgets]
        if any(c.z_index for c in nodes):
            for child in sorted(nodes, key=lambda c: c.z_index):
                self.widgets[child].raise_()

    def _track(self, node, widget):
        self.widgets[node] = widget
        self._listen(node, "changed", lambda name: self._update(node, name))
        self._listen(node, "child_added", lambda child: self._add(child, widget))
        self._listen(node, "child_removed", lambda child: self._child_removed(node, child))
        self._apply(node, widget)
        for child in node.children:
            self._add(child, widget)

    def _child_removed(self, container, child):
        self._remove(child)
        self._layout_children(container)

    def _remove(self, node):
        if node not in self.widgets:
            self._unlisten(node)
            return
        for child in node.descendants():
            self._unlisten(child)
            self.widgets.pop(child, None)
        self._unlisten(node)
        widget = self.widgets.pop(node)
        widget.hide()
        widget.deleteLater()

    @staticmethod
    def _checked(node, on):
        node.checked = on
        node.toggled.fire(on)

    def _slid(self, node, step):
        value = node.minimum + (node.maximum - node.minimum) * step / 1000
        if node.step > 0:
            value = round(node.minimum + round((value - node.minimum) / node.step) * node.step, 9)
            value = min(value, node.maximum)
            if value == node.value:
                self._apply(node, self.widgets[node])  # the knob goes back to its stop
                return
        node.value = value
        node.moved.fire(value)

    def _picture(self, name):
        if self.assets is None or not name:
            return QPixmap()
        folder = Path(self.assets).resolve()
        path = (folder / name).resolve()
        picture = QPixmap(str(path)) if path.is_relative_to(folder) else QPixmap()
        if picture.isNull():
            self.log(f"Error: cannot load image {name!r} from the assets folder")
        return picture

    def _apply(self, node, widget):
        if isinstance(node, Window):
            widget.setWindowTitle(node.title)
            self._set_world(node, widget)
            widget.setAutoFillBackground(bool(node.background))
            colours = QPalette()
            if node.background:
                colours.setColor(QPalette.Window, QColor(node.background))
            widget.setPalette(colours)
            return
        font = widget.font()
        font.setPixelSize(max(1, node.text_size))
        font.setBold(node.bold)
        widget.setFont(font)
        widget.setEnabled(node.enabled)
        widget.setToolTip(node.tooltip)
        solid = 1.0 - max(0.0, min(1.0, node.transparency))
        if solid < 1:
            effect = widget.graphicsEffect() or QGraphicsOpacityEffect(widget)
            effect.setOpacity(solid)
            widget.setGraphicsEffect(effect)
        elif widget.graphicsEffect():
            widget.setGraphicsEffect(None)
        if isinstance(node, (Label, Button, CheckBox)):
            widget.setText(node.text)
        if isinstance(node, CheckBox):
            widget.setChecked(node.checked)
        if isinstance(node, (Slider, ProgressBar)):
            low = node.minimum
            span = node.maximum - low
            share = (node.value - low) / span if span > 0 else 0.0
            widget.blockSignals(True)  # setting it from a script is not the user moving it
            widget.setValue(round(max(0.0, min(1.0, share)) * 1000))
            widget.blockSignals(False)
        if isinstance(node, Slider):
            widget.setOrientation(Qt.Vertical if node.vertical else Qt.Horizontal)
        if isinstance(node, ProgressBar):
            widget.setTextVisible(node.show_text)
        if isinstance(node, Button):
            picture = self._picture(node.image)
            widget.setIcon(picture)
            widget.setIconSize(picture.size().scaled(
                max(1, widget.width() - 8), max(1, widget.height() - 8), Qt.KeepAspectRatio))
        if isinstance(node, ImageLabel):
            widget.picture, widget.fit = self._picture(node.image), node.fit
            widget.draw()
        self._style(node, widget)
        if isinstance(node, Label):
            widget.setAlignment(_ALIGN[node.align] | _UP[node.vertical_align])
            widget.setWordWrap(node.wrap)
        if isinstance(node, DataGrid):
            widget.reload()
        if isinstance(node, TextBox):
            widget.setPlaceholderText(node.placeholder)
            widget.setReadOnly(node.read_only)
            if isinstance(widget, QLineEdit):
                widget.setAlignment(_ALIGN[node.align] | Qt.AlignVCenter)
                widget.setMaxLength(node.max_length if node.max_length > 0 else 32767)
                widget.setEchoMode(QLineEdit.Password if node.password else QLineEdit.Normal)
            if widget.text() != node.text:
                widget.setText(node.text)

    def _style(self, node, widget):
        rules = []
        color = node.text_color or ("white" if isinstance(node, Label)
                                    and self._over_world(node) else "")
        if color:
            rules.append(f"color: {color}")
        if node.background:
            rules.append(f"background-color: {node.background}")
        if node.background or node.corner_radius > 0 or node.border_color:
            rules += [f"border-radius: {max(0, node.corner_radius)}px",
                      f"border: {max(0, node.border_width)}px solid "
                      + (node.border_color or "rgba(0, 0, 0, 60)")]
        parts = [("", rules)]
        if isinstance(node, Button) and (node.hover_color or node.background):
            plain = QColor(node.background or node.hover_color)
            parts += [(":hover", [f"background-color: {node.hover_color or plain.lighter(112).name()}"]),
                      (":pressed", [f"background-color: "
                                    f"{QColor(node.hover_color or plain).darker(112).name()}"])]
        if isinstance(node, ProgressBar) and node.bar_color:
            rules += [] if node.background else ["background-color: rgba(0, 0, 0, 50)",
                                                 "border: 0", "text-align: center"]
            parts += [("::chunk", [f"background-color: {node.bar_color}",
                                   f"border-radius: {max(0, node.corner_radius - 1)}px"])]
        if color and not node.enabled:
            parts += [(":disabled", ["color: gray"])]
        if any(each for _, each in parts):  # named, so that the objects inside do not inherit it
            widget.setObjectName("n" + node.id)
            widget.setStyleSheet("\n".join(f"#{widget.objectName()}{where} {{ {'; '.join(each)} }}"
                                           for where, each in parts if each))
        elif widget.styleSheet():
            widget.setStyleSheet("")

    @staticmethod
    def _over_world(node):
        while node is not None and not isinstance(node, Window):
            node = node.parent
        return node is not None and node.show_world

    def _place(self, node):
        widget = self.widgets.get(node)
        if widget is None or not isinstance(node, GuiObject) or node.parent is None:
            return
        if self._layout_of(node.parent) is not None:
            self._layout_children(node.parent)
            return
        area = widget.parentWidget().size()
        x, y = node.position.resolve(area.width(), area.height())
        width, height = node.size.resolve(area.width(), area.height())
        widget.setGeometry(x, y, max(0, width), max(0, height))
        self._layout_children(node)

    @staticmethod
    def _layout_of(container):
        return next((c for c in container.children if isinstance(c, Layout)), None)

    def _layout_children(self, container):
        layout = self._layout_of(container)
        if layout is None:
            for child in container.children:
                self._place(child)
            return
        outer = self.widgets.get(container)
        if outer is None:
            return
        items = [c for c in container.children if c in self.widgets and c.visible]
        if not items:
            return
        vertical, gap = layout.direction == "vertical", layout.padding
        width, height = outer.width() - 2 * gap, outer.height() - 2 * gap
        if layout.direction == "grid":
            self._grid(layout, items, gap, width, height)
            return
        share = ((height if vertical else width) - gap * (len(items) - 1)) // len(items)
        lengths = [max(0, share if layout.fill else c.size.resolve(width, height)[int(vertical)])
                   for c in items]
        spare = (height if vertical else width) - sum(lengths) - gap * (len(items) - 1)
        offset = gap + {"start": 0, "center": max(0, spare) // 2, "end": max(0, spare)}[layout.align]
        for child, length in zip(items, lengths):
            box = (gap, offset, width, length) if vertical else (offset, gap, length, height)
            self.widgets[child].setGeometry(*(max(0, v) for v in box))
            offset += length + gap
            self._layout_children(child)

    def _grid(self, layout, items, gap, width, height):
        across = max(1, layout.columns)
        wide = max(0, (width - gap * (across - 1)) // across)
        rows = [items[i:i + across] for i in range(0, len(items), across)]
        talls = [max(0, (height - gap * (len(rows) - 1)) // len(rows) if layout.fill else
                     max(c.size.resolve(width, height)[1] for c in row)) for row in rows]
        spare = max(0, height - sum(talls) - gap * (len(rows) - 1))
        top = gap + {"start": 0, "center": spare // 2, "end": spare}[layout.align]
        for row, tall in zip(rows, talls):
            for column, child in enumerate(row):
                self.widgets[child].setGeometry(gap + column * (wide + gap), top, wide, tall)
                self._layout_children(child)
            top += tall + gap

    def _update(self, node, name):
        widget = self.widgets.get(node)
        if widget is None or name == "parent":
            return
        if name in ("position", "size"):
            self._place(node)
            if isinstance(node, Button) and node.image:
                self._apply(node, widget)
        elif name == "visible":
            widget.setVisible(node.visible)
            self._layout_children(node.parent)
        elif name == "z_index":
            self._stack(node.parent)
        elif name == "multiline":  # another kind of widget
            place = widget.parentWidget()
            self._remove(node)
            self._add(node, place)
        elif name in ("width", "height", "resizable", "fullscreen") and isinstance(node, Window):
            if self.shown:
                self._frame(node, widget)
            widget.resize(node.width, node.height)
        else:
            self._apply(node, widget)
