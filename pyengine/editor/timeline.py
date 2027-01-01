"""The Animation panel: keyframes on a timeline. While the playhead is in use the Parts stand as
they do at that moment, and moving one makes a keyframe; Done puts everything back."""

from contextlib import contextmanager

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMenu, QScrollArea, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from pyengine.core import Animation
from pyengine.core.animation import EASE, ROOT, place_of, put, seen_from

from .fields import Check, Choice
from .icons import action_icon
from .theme import ACCENT, MUTED

NAMES, RULER, ROW = 150, 26, 24  # sizes in pixels
STEP = 0.05  # seconds the playhead and keyframes catch on; Shift lets them go anywhere
PLACE = ("position", "rotation")


class Timeline(QStackedWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.animation = None
        self.time = 0.0
        self.rest = None  # {Part: where it really is}, while a moment is being shown
        self.chosen = set()  # {(track, time)}
        self.copied = {}  # {track: place}
        self.zoom, self.left = 1.0, 0.0  # and the time at the left edge
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self._advance)
        self.setMinimumSize(100, 90)  # a narrow window cuts off its end

        self.hint = QLabel("Select an Animation to edit it here. To make one, select a Model or a "
                           "Part and choose Animation in the Toolbox.")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        self.hint.setEnabled(False)
        self.addWidget(self.hint)
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 4, 8, 4)
        bar.setSpacing(4)
        self.title = QLabel()
        self.title.setFixedWidth(NAMES - 12)
        bar.addWidget(self.title)
        self.buttons = {}
        for name, icon, tip, action in (
                ("first", "to start", "Go to the start", lambda: self.show_time(0.0)),
                ("before", "key before", "Go to the keyframe before (,)", lambda: self.hop(-1)),
                ("play", "play", "Play or pause (Space)", self.toggle),
                ("after", "key after", "Go to the next keyframe (.)", lambda: self.hop(1)),
                ("add", "key add", "Add a keyframe here: for the selected Part, or for all (K)",
                 self.add_key),
                ("remove", "key remove", "Delete the chosen keyframes (Delete)", self.delete_keys)):
            button = QToolButton(toolTip=tip)
            button.setIcon(action_icon(icon))
            button.setIconSize(QSize(18, 18))
            button.setFixedSize(28, 26)
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(lambda _=False, a=action: a())
            self.buttons[name] = button
            bar.addWidget(button)
        self.clock = QLabel()
        self.clock.setMinimumWidth(110)
        self.clock.setAlignment(Qt.AlignCenter)
        bar.addWidget(self.clock)
        bar.addStretch(1)
        bar.addWidget(QLabel("Easing"))
        self.easing = Choice([name.capitalize() for name in EASE], 0)
        self.easing.setFixedWidth(96)
        self.easing.setToolTip("How the Parts move from one keyframe to the next")
        self.easing.activated.connect(lambda i: self._save("easing", list(EASE)[i]))
        bar.addWidget(self.easing)
        bar.addSpacing(10)
        bar.addWidget(QLabel("Loop"))
        self.loop = Check()
        self.loop.setToolTip("Start again at the end")
        self.loop.clicked.connect(lambda on: self._save("looped", on))
        bar.addWidget(self.loop)
        bar.addSpacing(10)
        self.done = QToolButton(text="Done", toolTip="Put the Parts back where they really are")
        self.done.setStyleSheet("QToolButton { background: #2f6fd0; color: white; padding: 3px 12px; "
                                "border-radius: 4px; } QToolButton:hover { background: #3d7fe3; }")
        self.done.clicked.connect(lambda _=False: self.finish())
        bar.addWidget(self.done)
        column.addLayout(bar)
        self.ruler, self.lanes = _Ruler(self), _Lanes(self)
        column.addWidget(self.ruler)
        self.scroller = QScrollArea(widgetResizable=True)
        self.scroller.setWidget(self.lanes)
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(self.scroller, 1)
        self.addWidget(page)

    # -- which animation --------------------------------------------------
    def rebuild(self):
        """Called after every change in the editor."""
        editor, node = self.editor, self.editor.selected
        alive = self.animation is not None and self.animation.parent is not None \
            and editor.game in (self.animation.parent, *_above(self.animation.parent)) \
            and not editor.live
        owner = self.animation.parent if alive else None
        if isinstance(node, Animation) and node is not self.animation and not editor.live:
            self.finish()
            self.animation, self.time, self.left, self.zoom = node, 0.0, 0.0, 1.0
            self.chosen.clear()
            dock = editor.docks["Animation"]
            dock.show()
            dock.raise_()
            if dock.height() < 220:
                editor.resizeDocks([dock], [240], Qt.Vertical)
        elif not alive or node is not None and node is not owner and node is not self.animation \
                and owner not in _above(node):
            self.finish()
            self.animation = None
        self.setCurrentIndex(self.animation is not None)
        if self.animation is None:
            return
        self.chosen = {(name, t) for name, t in self.chosen if t in self.tracks().get(name, ())}
        if self.rest is not None and not self.timer.isActive():
            self._pose()
        self.title.setText(f"<b>{self.animation.name}</b>")
        self.easing.setCurrentIndex(list(EASE).index(self.animation.easing))
        self.loop.setChecked(self.animation.looped)
        self.lanes.setMinimumHeight(ROW * len(self.names()) + 6)
        self._show()

    def names(self):
        """The rows: one for each Part, then tracks of Parts that are gone."""
        parts = list(self.animation.parts())
        rows = [ROOT, *parts[1:]] if parts else []
        return rows + [name for name in self.tracks() if name not in rows]

    def label(self, name):
        parts = list(self.animation.parts())
        if name == ROOT:
            return parts[0] if parts else ""
        return name if name in parts else f"{name} (gone)"

    def tracks(self):
        return self.animation.tracks()

    def _show(self):
        self.clock.setText(f"{self.time:.2f} / {self.animation.length:.2f} s")
        self.buttons["play"].setIcon(action_icon("pause" if self.timer.isActive() else "play"))
        self.buttons["remove"].setEnabled(bool(self.chosen))
        self.done.setVisible(self.rest is not None)
        self.ruler.update()
        self.lanes.update()

    # -- showing a moment -------------------------------------------------
    def begin(self):
        if self.rest is None:
            self.rest = {p: place_of(p) for p in self.animation.parts().values()}
            self.animation._base = None
            if self.rest:  # from here on, moving the root counts from where it really is
                self.animation._base = next(iter(self.rest.values()))
                self.animation._rest = self.animation.capture()

    def _put_back(self):
        for part, place in self.rest.items():
            put(part, place)
        self.animation._base = None

    def finish(self):
        """Stop, and put the Parts back where they really are."""
        self.timer.stop()
        if self.rest is not None:
            self._put_back()
            self.rest = None
            self.editor.refresh_later()

    @contextmanager
    def resting(self):
        """For saving, playing and undoing: meanwhile the Parts are where they really are."""
        busy = self.rest is not None
        if busy:
            self._put_back()
            self.rest = None
        try:
            yield
        finally:
            if busy and self.animation.parent is not None:
                self.begin()
                self._pose()

    def _pose(self):
        for part, place in self.rest.items():
            put(part, place)
        self.animation.apply(self.time)
        self.editor.world.update()

    def show_time(self, time):
        if self.animation is None or self.editor.live:
            return
        self.begin()
        self.time = max(0.0, round(time, 3))
        self._pose()
        self.editor.refresh_later()
        self._show()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.show_time(self.time)
        elif self.animation is not None and self.animation.length and not self.editor.live:
            self.begin()
            if self.time >= self.animation.length:
                self.time = 0.0
            self.timer.start()
            self._show()

    def _advance(self):
        length = self.animation.length
        self.time += 0.016 * self.animation.speed
        if self.time >= length:
            self.time = self.time % length if self.animation.looped and length else length
            if not self.animation.looped:
                self.timer.stop()
        self._pose()
        self._show()

    def hop(self, way):
        """To the next or previous keyframe."""
        times = sorted({t for track in self.tracks().values() for t in track})
        found = [t for t in times if (t - self.time) * way > 1e-6]
        if found:
            self.show_time(min(found) if way > 0 else max(found))

    # -- changing keyframes -----------------------------------------------
    def _save(self, name, value):
        self.editor.set_property(self.animation, name, value)

    def _write(self, tracks):
        self._save("keyframes", Animation.written({n: t for n, t in tracks.items() if t}))

    def _copy(self):
        return {name: dict(track) for name, track in self.tracks().items()}

    def takes(self, node, name):
        """Whether moving this object now makes a keyframe instead of moving it for good."""
        return self.rest is not None and node in self.rest and name in PLACE

    def record(self, moved):
        """Make keyframes for Parts that were just moved."""
        self.timer.stop()
        parts = self.animation.parts()
        first = next(iter(parts))
        names = [ROOT if name == first else name for name, p in parts.items() if p in moved]
        if len(names) < len(moved):
            self.editor.log("Some Parts have the same name. Rename them to animate each one.")
        self.key(names)

    def key(self, names):
        """Keyframes at the playhead for these tracks, of how the Parts stand now."""
        now, tracks, time = self.animation.capture(), self._copy(), self.time
        base = next(iter(self.rest.values()))
        for name in names:
            track = tracks.setdefault(name, {})
            if name == ROOT:
                track.setdefault(0.0, [round(v, 3) for v in base])
                start = track[min(track)]
                if time <= min(track):
                    if any(abs(a - b) > 0.01 for a, b in zip(now[ROOT], base)):
                        self.editor.log(f"{self.label(ROOT)} leads the others, so it starts where "
                                        "it stands. Go to a later time to move it.")
                    continue
                track[time] = [round(n - b + s, 3) for n, b, s in zip(now[ROOT], base, start)]
            else:
                if not track and time > 0:  # it sets out from how it stands at rest
                    part = self.animation.parts()[name]
                    track[0.0] = seen_from(base, self.rest[part])
                track[time] = now[name]
        self.chosen = {(name, time) for name in names if time in tracks[name]}
        self._write(tracks)

    def add_key(self):
        """For the selected Parts of this animation; without any, for all of them."""
        if self.animation is None or not self.animation.parts():
            return
        self.timer.stop()
        self.begin()
        parts = self.animation.parts()
        picked = [ROOT if i == 0 else name for i, (name, part) in enumerate(parts.items())
                  if part in (self.editor.selected, *self.editor.others)]
        self.key(picked or [ROOT, *list(parts)[1:]])

    def delete_keys(self):
        if self.chosen:
            tracks = self._copy()
            for name, time in self.chosen:
                tracks[name].pop(time, None)
            self.chosen = set()
            self._write(tracks)

    def move_keys(self, by):
        """Shift the chosen keyframes in time; they replace what they land on."""
        by = max(by, -min(t for _, t in self.chosen))
        tracks, landed = self._copy(), set()
        lifted = [(name, t, tracks[name].pop(t)) for name, t in self.chosen]
        for name, t, seen in lifted:
            tracks[name][round(t + by, 3)] = seen
            landed.add((name, round(t + by, 3)))
        self.chosen = landed
        self._write(tracks)

    def copy_keys(self):
        """Remember the chosen keyframes, or how the Parts stand at the playhead."""
        if not self.chosen:
            return
        start = min(t for _, t in self.chosen)
        self.copied = {(name, round(t - start, 3)): self.tracks()[name][t]
                       for name, t in self.chosen}

    def paste_keys(self):
        if self.copied:
            tracks = self._copy()
            self.chosen = set()
            for (name, after), seen in self.copied.items():
                time = round(self.time + after, 3)
                tracks.setdefault(name, {})[time] = seen
                self.chosen.add((name, time))
            self._write(tracks)

    # -- time and pixels --------------------------------------------------
    @property
    def scale(self):
        """Pixels a second."""
        room = max(50, self.width() - NAMES - 40)
        return room / max(2.0, self.animation.length * 1.15) * self.zoom

    def x(self, time):
        return NAMES + 12 + (time - self.left) * self.scale

    def time_at(self, x, free=False):
        time = max(0.0, (x - NAMES - 12) / self.scale + self.left)
        return round(time, 2) if free else round(round(time / STEP) * STEP, 3)

    def wheelEvent(self, event):
        """Scroll sideways to move along, up and down with Ctrl or over the ruler to zoom."""
        if self.animation is None:
            return
        turn = event.angleDelta()
        if event.modifiers() & Qt.ControlModifier or \
                self.ruler.rect().contains(self.ruler.mapFromGlobal(event.globalPosition().toPoint())):
            x = event.position().x()
            held = (x - NAMES - 12) / self.scale + self.left
            self.zoom = max(1.0, min(40.0, self.zoom * 1.0015 ** turn.y()))
            self.left = max(0.0, held - (x - NAMES - 12) / self.scale)
        else:
            self.left = max(0.0, self.left - (turn.x() or turn.y()) / 2 / self.scale)
        if self.zoom == 1.0:
            self.left = 0.0
        self._show()
        event.accept()

    def keyPressEvent(self, event):
        action = self._key_action(event)
        if action:
            action()
        else:
            super().keyPressEvent(event)

    def _key_action(self, event):
        if self.animation is None:
            return None
        if event.matches(QKeySequence.Copy):
            return self.copy_keys
        if event.matches(QKeySequence.Paste):
            return self.paste_keys
        return {Qt.Key_Space: self.toggle, Qt.Key_K: self.add_key,
                Qt.Key_Delete: self.delete_keys, Qt.Key_Backspace: self.delete_keys,
                Qt.Key_Comma: lambda: self.hop(-1),
                Qt.Key_Period: lambda: self.hop(1)}.get(event.key())


def _above(node):
    found = []
    while node is not None and node.parent is not None:
        node = node.parent
        found.append(node)
    return found


class _Strip(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)

    def event(self, event):
        """Here Delete, Copy and Paste are about keyframes, not about the selected object."""
        if event.type() == QEvent.ShortcutOverride and self.panel._key_action(event):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        self.panel.keyPressEvent(event)

    def _playhead(self, painter):
        x = self.panel.x(self.panel.time)
        if x >= NAMES:
            painter.setPen(QPen(QColor("#ff6b6b"), 1.5))
            painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        return x


class _Ruler(_Strip):
    def __init__(self, panel):
        super().__init__(panel)
        self.setFixedHeight(RULER)
        self.setToolTip("Drag to look at a moment. Scroll here to zoom.")

    def paintEvent(self, _):
        panel = self.panel
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor("#1f2228"))
            painter.setRenderHint(QPainter.Antialiasing)
            if panel.animation is None:
                return
            font = painter.font()
            font.setPixelSize(10)
            painter.setFont(font)
            # Labels far enough apart to read, with small lines between them.
            every = next((s for s in (0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60) if s * panel.scale >= 55),
                         120)
            small, index = every / 5, int(panel.left / every * 5)
            while panel.x(index * small) < self.width():
                x, big = panel.x(index * small), index % 5 == 0
                if x >= NAMES:
                    painter.setPen(QColor("#5a6170" if big else "#3a3f49"))
                    painter.drawLine(QPointF(x, RULER - (9 if big else 5)), QPointF(x, RULER))
                    if big:
                        painter.setPen(QColor(MUTED))
                        painter.drawText(QRectF(x - 30, 2, 60, 13), Qt.AlignCenter,
                                         f"{index * small:g}s")
                index += 1
            x = self._playhead(painter)
            if x >= NAMES:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#ff6b6b"))
                painter.drawPolygon(QPolygonF([QPointF(x - 5, 12), QPointF(x + 5, 12),
                                               QPointF(x + 5, 19), QPointF(x, 25),
                                               QPointF(x - 5, 19)]))

    def _look(self, event):
        if event.buttons() & Qt.LeftButton and self.panel.animation is not None:
            self.panel.timer.stop()
            self.panel.show_time(self.panel.time_at(
                event.position().x(), event.modifiers() & Qt.ShiftModifier))

    mousePressEvent = mouseMoveEvent = _look


class _Lanes(_Strip):
    def __init__(self, panel):
        super().__init__(panel)
        self.drag = None  # (track, time taken hold of, how far it has moved)
        self.over = None

    def row(self, y):
        names = self.panel.names() if self.panel.animation is not None else []
        index = int(y // ROW)
        return names[index] if 0 <= index < len(names) else None

    def key_at(self, point):
        name = self.row(point.y())
        near = [(abs(self.panel.x(t) - point.x()), t) for t in
                (self.panel.tracks().get(name, ()) if name is not None else ())]
        near = [n for n in near if n[0] <= 8]
        return (name, min(near)[1]) if near and point.x() > NAMES else None

    def paintEvent(self, _):
        panel = self.panel
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor("#1b1d22"))
            if panel.animation is None:
                return
            painter.setRenderHint(QPainter.Antialiasing)
            parts = panel.animation.parts()
            picked = (panel.editor.selected, *panel.editor.others)
            moved = self.drag[2] if self.drag else 0.0
            for index, name in enumerate(panel.names()):
                top = index * ROW
                part = parts.get(panel.label(name))
                chosen = part is not None and part in picked
                painter.fillRect(QRectF(0, top, self.width(), ROW - 1),
                                 QColor("#2a3446" if chosen else "#22252b"))
                times = sorted(panel.tracks().get(name, ()))
                middle = top + ROW / 2
                painter.setClipRect(QRectF(NAMES, 0, self.width(), self.height()))
                if len(times) > 1:
                    painter.setPen(QPen(QColor("#4a5160"), 3, Qt.SolidLine, Qt.RoundCap))
                    painter.drawLine(QPointF(panel.x(times[0]), middle),
                                     QPointF(panel.x(times[-1]), middle))
                for t in times:
                    held = (name, t) in panel.chosen
                    x, half = panel.x(t + (moved if held else 0.0)), 6.5 if (name, t) == self.over else 5.5
                    painter.setPen(QPen(QColor("#ffffff" if held else "#17181c"), 1.2))
                    painter.setBrush(QColor(ACCENT if held else "#ffd166"))
                    painter.drawPolygon(QPolygonF([QPointF(x - half, middle), QPointF(x, middle - half),
                                                   QPointF(x + half, middle), QPointF(x, middle + half)]))
                painter.setClipping(False)
                painter.setPen(QColor("#e3e6eb" if part is not None else MUTED))
                label = panel.label(name)
                painter.drawText(QRectF(12, top, NAMES - 20, ROW - 1), Qt.AlignVCenter,
                                 painter.fontMetrics().elidedText(label, Qt.ElideRight, NAMES - 22))
            painter.setPen(QColor("#3a3f49"))
            painter.drawLine(NAMES, 0, NAMES, self.height())
            self._playhead(painter)

    def mousePressEvent(self, event):
        panel, point = self.panel, event.position()
        if panel.animation is None:
            return
        key, name = self.key_at(point), self.row(point.y())
        more = event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier)
        if key:
            if more:
                panel.chosen ^= {key}
            elif key not in panel.chosen:
                panel.chosen = {key}
            if event.button() == Qt.LeftButton and key in panel.chosen:
                self.drag = (*key, 0.0)
        else:
            if not more:
                panel.chosen = set()
            part = panel.animation.parts().get(panel.label(name)) if name is not None else None
            if point.x() < NAMES and part is not None:
                panel.editor.select(part)
            elif point.x() >= NAMES and event.button() == Qt.LeftButton:
                panel.timer.stop()
                panel.show_time(panel.time_at(point.x(), event.modifiers() & Qt.ShiftModifier))
        panel._show()
        if event.button() == Qt.RightButton:
            self._menu(event.globalPosition().toPoint())

    def _menu(self, where):
        panel, menu = self.panel, QMenu(self)
        for text, action, on in (("Add keyframe here", panel.add_key, True),
                                 ("Copy", panel.copy_keys, panel.chosen),
                                 ("Paste at the playhead", panel.paste_keys, panel.copied),
                                 ("Delete", panel.delete_keys, panel.chosen)):
            made = menu.addAction(text)
            made.setEnabled(bool(on))
            made.triggered.connect(lambda _=False, a=action: a())
        menu.popup(where)

    def mouseDoubleClickEvent(self, event):
        name = self.row(event.position().y())
        if name is not None and event.position().x() > NAMES:
            key = self.key_at(event.position())
            if key:
                self.panel.show_time(key[1])
            elif self.panel.label(name) in self.panel.animation.parts():
                self.panel.show_time(self.panel.time_at(event.position().x()))
                self.panel.key([name])

    def mouseMoveEvent(self, event):
        panel = self.panel
        if panel.animation is None:
            return
        if self.drag:
            name, start, _ = self.drag
            to = panel.time_at(event.position().x(), event.modifiers() & Qt.ShiftModifier)
            least = -min(t for _, t in panel.chosen)
            self.drag = name, start, max(least, to - start)
        elif event.buttons() & Qt.LeftButton and event.position().x() >= NAMES:
            panel.show_time(panel.time_at(event.position().x(),
                                          event.modifiers() & Qt.ShiftModifier))
        else:
            self.over = self.key_at(event.position())
            self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, _):
        drag, self.drag = self.drag, None
        if drag and abs(drag[2]) > 1e-6:
            self.panel.move_keys(drag[2])
        elif drag:
            self.panel.show_time(drag[1])
        self.update()
