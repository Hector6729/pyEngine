"""The 3D design surface. Each mode has its own handle shape:
move = arrows, resize = squares on the faces, rotate = rings.
L switches move and rotate between the world's axes and the part's own.
Shift while resizing keeps the middle where it is."""

import math
import sys

from PySide6.QtCore import (QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QToolButton, QWidget

from pyengine.core import (Camera3D, Hinge, Joint, Model, Node3D, Part, PointLight, ProximityPrompt,
                           Rope, StaticCamera, Terrain, Vector3)
from pyengine.runtime.cameras import KINDS, plain_view, view_of
from pyengine.runtime.hull import ray_part
from pyengine.runtime.math3d import View, add, dot, rotation_axes, sub
from pyengine.runtime.render3d import Renderer3D
from pyengine.runtime.rigid import anchors, euler, joints_in, to_local, to_world, turn_axes

from .gizmos import ACTIVE, AXES, COLORS, NAMES, Compass, arrow, cube, hub, letter, ring
from .icons import button_icon
from .indicators import NEAR, badge, dashed, distance_to, silent, unseen
from .model import is_service, snap, to_text
from .theme import ACCENT, OVERLAY_STYLE

MODES = {Qt.Key_1: "position", Qt.Key_2: "size", Qt.Key_3: "rotation", Qt.Key_4: "sculpt"}
LABELS = {"position": ("Move", 1), "size": ("Resize", 2), "rotation": ("Rotate", 3),
          "sculpt": ("Sculpt", 4)}
LENGTH, GRAB = 70, 10  # pixels
# Held keys that fly the view: (forward, right, up).
FLY = {Qt.Key_W: (1, 0, 0), Qt.Key_S: (-1, 0, 0), Qt.Key_D: (0, 1, 0), Qt.Key_A: (0, -1, 0),
       Qt.Key_E: (0, 0, 1), Qt.Key_Q: (0, 0, -1)}
FRAME = 16  # milliseconds
SCULPT_SPEED = 8.0  # how fast the middle of the brush rises, in units a second


def bodies(node):
    """The objects with a place of their own that node stands for: a Model is its contents."""
    return [n for n in ((node, *node.descendants()) if isinstance(node, Model) else (node,))
            if isinstance(n, Node3D)]


def depth(things, middle, way):
    """How far things reach from their middle, against a direction."""
    return max(dot(sub(middle, tuple(n.position)), way)
               + sum(abs(dot(axis, way)) * size / 2 for axis, size in
                     zip(rotation_axes(n.rotation), getattr(n, "size", (0, 0, 0))))
               for n in things)


class WorldView3D(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.renderer = self.small = None  # the second draws what a camera sees
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        panel = QFrame(self)
        panel.setObjectName("overlay")
        panel.setStyleSheet(OVERLAY_STYLE)
        panel.setCursor(Qt.ArrowCursor)
        panel.move(10, 10)
        self.bar = QHBoxLayout(panel)
        self.bar.setContentsMargins(3, 3, 3, 3)
        self.bar.setSpacing(2)
        self.bar.setSizeConstraint(QHBoxLayout.SetFixedSize)
        self.buttons = {mode: self._tool(name, f"{name}  ({key})", lambda _=False, m=mode:
                                         self.set_mode(m))
                        for mode, (name, key) in LABELS.items()}
        self.local = False  # move and rotate along the part's own axes
        self.centred = False  # Shift: resize about the middle
        self.space_button = self._tool("World", "", lambda on: self.set_local(on))
        self.grid_button = self._tool("Grid", "Show the ground grid  (G)", self.set_grid)
        self.grid_button.setChecked(editor.settings.value("grid", "on") == "on")
        self.compass = Compass()
        self.hover = None  # the handle under the mouse: (axis index, side)
        self.turning = None  # the animation while the view turns by itself
        self.brush = 8.0  # sculpting radius; [ and ] change it
        self.held = set()  # flying keys that are down
        self.flying = QTimer(self, interval=FRAME)
        self.flying.timeout.connect(lambda: self.fly(FRAME / 1000))
        self.lower = False  # sculpting downwards (Shift)
        self.level = 0.0  # the height the current stroke's brush slides along
        self.sculpting = QTimer(self, interval=30)
        self.sculpting.timeout.connect(lambda: self.sculpt_for(0.03))
        self.reset()

    def _tool(self, name, tip, action):
        button = QToolButton(text=name, toolTip=tip, checkable=True)
        button.setFocusPolicy(Qt.NoFocus)
        button.setIconSize(QSize(18, 18))
        icon = button_icon(name)
        if icon is not None:
            button.setIcon(icon)
        button.clicked.connect(action)
        self.bar.addWidget(button)
        return button

    def reset(self):
        self.focus, self.distance, self.yaw, self.pitch = Vector3(), 45.0, 30.0, 30.0
        self.selected = None
        self.drag = None
        self.set_mode("position")
        self.set_local(self.local)

    def set_mode(self, mode):
        self.cancel()
        self.mode = mode
        for name, button in self.buttons.items():
            button.setChecked(name == mode)
        if hasattr(self.editor, "ribbon"):
            self.editor.ribbon.show_mode(mode)
        self.update()

    def set_local(self, local):
        self.cancel()
        self.local = local
        self.space_button.setChecked(local)
        self.space_button.setText("Local" if local else "World")
        self.space_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.space_button.setToolTip(f"Handles follow the {'part' if local else 'world'}'s axes."
                                     "  Switch  (L)")
        self.update()

    def set_grid(self, on):
        self.grid_button.setChecked(on)
        self.editor.settings.setValue("grid", "on" if on else "off")
        self.update()

    def look_from(self, yaw, pitch):
        """Turn the view there smoothly, the short way round."""
        begin = self.yaw, self.pitch
        way = (yaw - begin[0] + 180) % 360 - 180, pitch - begin[1]

        def step(share):
            self.yaw, self.pitch = begin[0] + way[0] * share, begin[1] + way[1] * share
            self.update()

        self.turning = QVariantAnimation(self, duration=220, startValue=0.0, endValue=1.0)
        self.turning.setEasingCurve(QEasingCurve.OutCubic)
        self.turning.valueChanged.connect(step)
        self.turning.start(QVariantAnimation.DeleteWhenStopped)

    def axes(self, rotation):
        """The three directions the handles of the current mode work along."""
        return rotation_axes(rotation) if self.mode == "size" or self.local else AXES

    def rebuild(self, selected):
        self.selected = selected
        self.buttons["sculpt"].setVisible(isinstance(selected, Terrain))
        if self.mode == "sculpt" and not isinstance(selected, Terrain):
            self.set_mode("position")
        self.update()

    def camera(self, scale=1.0):
        return View(self.focus, self.distance, self.yaw, self.pitch, 70,
                    round(self.width() * scale), round(self.height() * scale))

    # -- handles ----------------------------------------------------------
    def origin(self, node):
        """(the point its handles are at, its rotation): a joint's is the spot it holds."""
        if isinstance(node, Joint):
            return anchors(node)[0], node.parent.rotation
        return tuple(node.position), getattr(node, "rotation", Vector3())

    def handles(self):
        """What can be grabbed: (axis index, side, screen points). Arrows and resize squares
        are [start, end]; a ring is the list of points around it."""
        node = self.selected
        held = isinstance(node, Joint) and isinstance(node.parent, Part)
        if (not held and not (isinstance(node, (Node3D, Model)) and bodies(node))
                or self.mode == "sculpt" or (self.mode == "size" and not isinstance(node, (Part, Model)))
                or (self.mode == "rotation" and isinstance(node, Terrain))):
            return []
        # While turning, the rings keep the middle and axes they had when the drag began.
        dragging = self.drag and self.drag[0] == "handle"
        turning = dragging and self.mode == "rotation"
        view, origin = self.camera(), self.start[0] if turning else self.origin(node)[0]
        start = view.project(origin)
        if start is None:
            return []
        found = []
        axes = self.axes(self.start[1] if dragging else self.origin(node)[1])
        if self.mode == "rotation":
            radius, self.front = self.distance * 0.1, {}  # which points are on the near side
            for index in range(3):
                u, v = axes[(index + 1) % 3], axes[(index + 2) % 3]
                spots = [add(add(origin, u, radius * math.cos(a)), v, radius * math.sin(a))
                         for a in (math.tau * step / 48 for step in range(49))]
                shown = [view.project(spot) for spot in spots]
                if all(shown):
                    found.append((index, 1, shown))
                    self.front[index] = [dot(sub(spot, origin), sub(view.eye, origin))
                                         > -0.02 * radius * view.distance for spot in spots]
            return found
        sizing = self.mode == "size" and isinstance(node, Part)  # a Model grows from its middle
        for index, axis in enumerate(axes):
            for side in ((1, -1) if sizing else (1,)):
                reach = tuple(node.size)[index] / 2 if sizing else 0
                face = view.project(add(origin, axis, side * reach))
                tip = view.project(add(origin, axis, side * (reach + self.distance / 100)))
                if face is None or tip is None:
                    continue
                dx, dy = tip[0] - face[0], tip[1] - face[1]
                length = math.hypot(dx, dy)
                if length <= 0.5:  # an axis pointing at the camera cannot be dragged
                    continue
                stick = 16 if sizing else LENGTH
                end = (face[0] + dx / length * stick, face[1] + dy / length * stick)
                found.append((index, side, [face if sizing else start, end]))
        return found

    def handle_at(self, point):
        """The handle under the mouse: anywhere on an arrow or ring."""
        best = None
        for handle in self.handles():
            index, _, points = handle
            if self.mode == "rotation":
                # Where rings cross, the half that faces the camera wins over a faint one.
                near, far = (distance_to(point, [pair for *pair, front in zip(
                    points, points[1:], self.front[index]) if front is side])
                    for side in (True, False))
                distance = min(near, far + 4)
            else:
                (x, y), (dx, dy) = points[0], (b - a for a, b in zip(*points))
                length = math.hypot(dx, dy) or 1.0
                # From just outside the middle, which the handles share, to past the tip.
                distance = distance_to(point, [[
                    (x + dx * along / length, y + dy * along / length)
                    for along in (min(16.0, length), length + 10)]])
            if distance <= GRAB and (best is None or distance < best[0]):
                best = (distance, handle)
        return best[1] if best else None

    # -- drawing ----------------------------------------------------------
    def paintEvent(self, _):
        if self.editor.project_type != "3d":
            return
        self.renderer = self.renderer or Renderer3D(self.editor.assets, self.editor.log, still=True)
        self.renderer.set_assets(self.editor.assets)
        ratio = self.devicePixelRatioF()
        picked = [n for chosen in (self.selected, *self.editor.others)
                  if chosen is not None and not is_service(chosen)
                  for n in (chosen, *chosen.descendants()) if isinstance(n, (Part, Terrain))]
        # Lines further apart as the view moves away: 1, 4, 16...
        every = 4.0 ** max(0, round(math.log(self.distance / 45, 4)))
        image = self.renderer.render(self.editor.game, self.camera(ratio), ratio, picked,
                                     every if self.grid_button.isChecked() else 0.0)
        image.setDevicePixelRatio(ratio)
        with QPainter(self) as painter:  # an error must not get out: Qt would crash
            painter.drawImage(0, 0, image)
            painter.setRenderHint(QPainter.Antialiasing)
            try:
                self._overlay(painter)
                self._peek(painter, ratio)
            except Exception:
                sys.excepthook(*sys.exc_info())

    def _telemetry(self, painter):
        """Expert mode: numbers on everything, and the camera's."""
        view = self.camera()
        font = painter.font()
        font.setFamily("Menlo")
        font.setPixelSize(9)
        painter.save()
        painter.setFont(font)
        painter.setPen(QColor("#7ee787"))
        painter.setBackgroundMode(Qt.OpaqueMode)  # legible over sky and ground alike
        painter.setBackground(QColor(11, 13, 16, 210))
        refs = self.editor.refs
        solid = [n for n in self.editor.game.workspace.descendants() if isinstance(n, Part)]
        for node in solid[:300]:
            at = view.project(tuple(node.position))
            if at:
                for row, numbers in enumerate((node.position, node.size, node.rotation)):
                    text = ("p ", "s ", "r ")[row] + ",".join(f"{c:g}" for c in numbers)
                    if row == 0:
                        text = f"[{refs.get(node, '?')}] {text}"
                    painter.drawText(QPointF(at[0] + 6, at[1] + 10 * row), text)
        for row, (name, value) in enumerate((("eye", view.eye), ("fwd", view.forward),
                                             ("rgt", view.right), ("up ", view.up))):
            painter.drawText(QPointF(10, 60 + 11 * row),
                             f"{name} " + " ".join(f"{c:+.4f}" for c in value))
        painter.restore()

    def _peek(self, painter, ratio):
        """What the selected camera sees, in the corner."""
        if not isinstance(self.selected, KINDS) or self.width() < 420:
            return
        wide = min(320, self.width() // 3)
        tall = wide * 9 // 16
        self.small = self.small or Renderer3D(self.editor.assets, self.editor.log, still=True)
        self.small.set_assets(self.editor.assets)
        image = self.small.render(self.editor.game, view_of(
            self.selected, self.editor.game.workspace, round(wide * ratio), round(tall * ratio)),
            ratio)
        frame = QRectF(self.width() - wide - 14, self.height() - tall - 14, wide, tall)
        painter.fillRect(frame.adjusted(-1, -21, 1, 1), QColor("#17181c"))
        painter.drawImage(frame, image)
        painter.setPen(QColor("#d5d8de"))
        painter.drawText(QRectF(frame.x() + 7, frame.y() - 21, wide - 14, 21),
                         Qt.AlignVCenter | Qt.AlignLeft, self.selected.name)

    def _overlay(self, painter):
        for _, edges in self.outlines():
            dashed(painter, edges)
        self._joints(painter)
        self._markers(painter)
        if self.editor.expert:
            self._telemetry(painter)
        self._brush(painter)
        active = self.drag[1][:2] if self.drag and self.drag[0] == "handle" else None
        if active:
            self._guide(painter, active[0])
        handles = self.handles()
        for index, side, points in handles:
            color = ACTIVE if (index, side) == (active or self.hover) else COLORS[index]
            if self.mode == "rotation":
                ring(painter, points, self.front[index], color)
                continue
            start, end = (QPointF(*p) for p in points)
            (cube if self.mode == "size" else arrow)(painter, start, end, color)
            if side > 0:  # name the axis just past its handle
                way = end - start
                letter(painter, end + way / (math.hypot(way.x(), way.y()) or 1) * 24,
                       NAMES[index], color)
        if handles and self.mode == "position":
            if not isinstance(self.selected, Joint):  # it has its own dot
                hub(painter, QPointF(*handles[0][2][0]))
        self.compass.draw(painter, self.camera(), self.width())
        if self.drag and self.drag[0] == "box":
            painter.setPen(QPen(QColor(ACCENT), 1))
            painter.setBrush(QColor(61, 139, 253, 40))
            painter.drawRect(QRectF(self.drag[1], self.drag[2]).normalized())
        if self.drag and self.drag[0] in ("handle", "slide"):
            shown = "position" if self.drag[0] == "slide" else self.mode
            text = (f"{shown}: {to_text(getattr(self.selected, shown))}"
                    if hasattr(self.selected, shown) else self.told)
            if not text:
                return
            box = QRectF(10, self.height() - 34, 12 + painter.fontMetrics().horizontalAdvance(text),
                         24)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(20, 22, 26, 210))
            painter.drawRoundedRect(box, 5, 5)
            painter.setPen(QColor("white"))
            painter.drawText(box, Qt.AlignCenter, text)

    def _ground(self, point):
        """Where on the selected terrain the mouse is, or None."""
        view = self.camera()
        ray = view.ray(point.x(), point.y())
        found = self.selected.raycast(view.eye, ray)
        return None if found is None else add(view.eye, ray, found)

    def _under(self, point):
        """During a stroke the brush slides on a level plane, so that the ground rising
        towards the camera does not pull it along."""
        view = self.camera()
        ray = view.ray(point.x(), point.y())
        away = (self.level - view.eye[2]) / ray[2] if ray[2] else -1
        return add(view.eye, ray, away) if away > 0 else None

    def sculpt_for(self, seconds):
        """Raise or lower the ground under the mouse for this long."""
        at = self._under(self.pointer)
        if at is not None:
            land = self.selected
            amount = SCULPT_SPEED * seconds
            land.sculpt(at[0], at[1], self.brush, -amount if self.lower else amount)
            self.editor.preview(land, "heights", land.heights)
            self.update()

    def _brush(self, painter):
        if self.mode != "sculpt" or getattr(self, "pointer", None) is None:
            return
        stroke = self.drag and self.drag[0] == "sculpt"
        at = (self._under if stroke else self._ground)(self.pointer)
        if at is None:
            return
        view, ring = self.camera(), []
        for step in range(33):
            x = at[0] + math.cos(math.tau * step / 32) * self.brush
            y = at[1] + math.sin(math.tau * step / 32) * self.brush
            z = self.selected.height_at(x, y)
            ring.append(view.project((x, y, at[2] if z is None else z)))
        if all(ring):
            painter.setPen(QPen(QColor("#ffb000"), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawPolyline(QPolygonF([QPointF(*p) for p in ring]))

    def joint_dots(self):
        """[(joint, screen point, highlighted)] for every joint, seen even through parts."""
        view, found = self.camera(), []
        chosen = (self.selected, *self.editor.others)
        for joint in joints_in(self.editor.game.workspace):
            at = view.project(anchors(joint)[0])
            if at is not None:
                found.append((joint, at, joint in chosen or joint.parent in chosen))
        return found

    def far_dot(self):
        """(joint, screen point) for the far end of the selected rope, rod or spring."""
        joint = self.selected
        if isinstance(joint, Rope) and isinstance(joint.parent, Part):
            at = self.camera().project(anchors(joint)[1])
            return at and (joint, at)
        return None

    def _far_at(self, point):
        far = self.far_dot()
        if far and math.hypot(point.x() - far[1][0], point.y() - far[1][1]) <= GRAB:
            return far[0]
        return None

    def dot_at(self, point):
        """The joint whose dot is under the mouse; a highlighted one wins."""
        near = [(not highlighted, math.hypot(point.x() - x, point.y() - y), index, joint)
                for index, (joint, (x, y), highlighted) in enumerate(self.joint_dots())]
        near = [entry for entry in near if entry[1] <= GRAB]
        return min(near)[3] if near else None

    def _drag_dot(self, point):
        """Slide a joint's dot across the screen: it keeps its distance from the camera.
        It catches on the middle, faces, edges and corners of its Part."""
        _, joint, before, begin, start = self.drag
        if (point - begin).manhattanLength() < 4 and (joint.offset if "offset" in before
                                                            else joint.other_offset) in before.values():
            return  # a click, to select it
        far = "other_offset" in before
        view, part = self.camera(), joint.other if far else joint.parent
        ray = view.ray(point.x() - begin.x() + view.project(start)[0],
                       point.y() - begin.y() + view.project(start)[1])
        away = dot(sub(start, view.eye), view.forward) / dot(ray, view.forward)
        if part is None:  # a spot in the world
            self._far_to(joint, tuple(snap(c, self.editor.snap[0])
                                      for c in add(view.eye, ray, away)))
            return
        axes = rotation_axes(part.rotation)
        local = list(to_local(axes, sub(add(view.eye, ray, away), tuple(part.position))))
        close = away * view.tan * 2 / view.height * GRAB  # GRAB pixels, in world units
        for i, size in enumerate(part.size):
            catch = min((-size / 2, 0.0, size / 2), key=lambda c: abs(c - local[i]))
            local[i] = (catch if abs(catch - local[i]) <= min(close, size / 5)
                        else snap(local[i], self.editor.snap[0]))
        self.editor.preview(joint, "other_offset" if far else "offset",
                            Vector3(*(round(c, 4) + 0.0 for c in local)))

    def _far_to(self, joint, place):
        """Put the far end of a rope, rod or spring at a point in the world."""
        by = sub(place, anchors(joint)[1])
        if joint.other is not None:
            by = to_local(rotation_axes(joint.other.rotation), by)
        self.editor.preview(joint, "other_offset", Vector3(*(
            round(a + b, 4) + 0.0 for a, b in zip(joint.other_offset, by))))

    def _turn_joint(self, joint, spin, before, others):
        """Turn a joint about the spot it holds: a hinge's axis, the far end of a rope, rod or
        spring, or, for the kinds without a direction, the Part that hangs on it."""
        middle = self.start[0]

        def turned(way):
            return tuple(sum(a * f[i] for a, f in zip(way, turn_axes(AXES, spin, 1.0)))
                         for i in range(3))

        axes = rotation_axes(joint.parent.rotation)
        if isinstance(joint, Hinge):
            way = to_local(axes, turned(to_world(axes, tuple(before["axis"]))))
            self.editor.preview(joint, "axis", Vector3(*(round(c, 4) + 0.0 for c in way)))
        elif isinstance(joint, Rope):
            self._far_to(joint, add(middle, turned(sub(self.far, middle))))
        for part, old in others.items():
            self.editor.preview(part, "rotation", Vector3(*(round(c, 3) + 0.0 for c in euler(
                turn_axes(rotation_axes(old["rotation"]), spin, 1.0)))))
            self.editor.preview(part, "position", Vector3(*(round(c, 4) + 0.0 for c in add(
                middle, turned(sub(tuple(old["position"]), middle))))))

    def _joints(self, painter):
        view = self.camera()
        for joint, at, highlighted in self.joint_dots():
            centre = QPointF(*at)
            colour = QColor("#ff3df2" if highlighted else "#9c36b5")
            if isinstance(joint, Hinge):  # a line along the axis it turns about
                part = joint.parent
                axes = rotation_axes(part.rotation)
                axis = tuple(sum(a[i] * c for a, c in zip(axes, joint.axis)) for i in range(3))
                length = math.hypot(*axis)
                if length:
                    reach = max(part.size) * 0.6 / length
                    start = anchors(joint)[0]
                    ends = [view.project(add(start, axis, side * reach)) for side in (-1, 1)]
                    if all(ends):
                        painter.setPen(QPen(colour, 2, Qt.DashLine))
                        painter.drawLine(*(QPointF(*end) for end in ends))
            painter.setPen(QPen(QColor("white"), 2))
            painter.setBrush(colour)
            radius = 7 if highlighted else 5
            painter.drawEllipse(centre, radius, radius)
            if highlighted:
                painter.drawText(centre + QPointF(11, -9), joint.name)
        painter.setBrush(Qt.NoBrush)
        far = self.far_dot()
        if far:  # a ring, to tell it from the end that is on its own Part
            for colour, wide in (("#17181c", 5), ("#ff3df2", 3)):
                painter.setPen(QPen(QColor(colour), wide))
                painter.drawEllipse(QPointF(*far[1]), 7, 7)

    def markers(self):
        """[(object, screen point, highlighted)] for things with nothing to see."""
        view, found = self.camera(), []
        chosen = (self.selected, *self.editor.others)
        used = {}  # Part -> markers already above it
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, KINDS):
                place = plain_view(node, 1, 1).eye
            elif isinstance(node, PointLight):
                place = tuple(node.position)
            elif silent(node) and isinstance(node.parent, Part):
                part = node.parent
                stack = used[part] = used.get(part, 0) + 1
                place = add(tuple(part.position), (0, 0, 1), part.size.z / 2 + 1.2 * stack)
            else:
                continue
            at = view.project(place)
            if at is not None:
                found.append((node, at, node in chosen))
        return found

    def marker_at(self, point):
        near = [(math.hypot(point.x() - x, point.y() - y), node)
                for node, (x, y), _ in self.markers()]
        near = [pair for pair in near if pair[0] <= GRAB + 2]
        return min(near, key=lambda pair: pair[0])[1] if near else None

    def _line(self, painter, view, start, end):
        a, b = view.project(start), view.project(end)
        if a and b:
            painter.drawLine(QPointF(*a), QPointF(*b))

    def _reach(self, painter, view, centre, radius, colour):
        """How far a selected light or prompt reaches, as three circles."""
        painter.setPen(QPen(colour, 1.5, Qt.DashLine))
        for index in range(3):
            u, v = AXES[(index + 1) % 3], AXES[(index + 2) % 3]
            ring = [add(add(centre, u, radius * math.cos(a)), v, radius * math.sin(a))
                    for a in (math.tau * step / 48 for step in range(49))]
            for start, end in zip(ring, ring[1:]):
                self._line(painter, view, start, end)

    def _beam(self, painter, view, lamp, colour):
        """Where a selected light with a beam shines, as a cone."""
        painter.setPen(QPen(colour, 1.5, Qt.DashLine))
        u, v, up = rotation_axes(lamp.rotation)
        tip, half = tuple(lamp.position), math.radians(min(lamp.angle, 358) / 2)
        middle = add(tip, up, -lamp.range * math.cos(half))
        ring = [add(add(middle, u, lamp.range * math.sin(half) * math.cos(a)), v,
                    lamp.range * math.sin(half) * math.sin(a))
                for a in (math.tau * step / 48 for step in range(49))]
        for start, end in [*zip(ring, ring[1:]), *((tip, ring[i]) for i in (0, 12, 24, 36))]:
            self._line(painter, view, start, end)

    def _sight(self, painter, view, camera):
        """A selected camera: what it looks at, and how wide."""
        seen = plain_view(camera, 16, 9)
        far = min(6.0, seen.distance)
        corners = [add(seen.eye, seen.ray(x, y), far)
                   for x, y in ((0, 0), (16, 0), (16, 9), (0, 9))]
        painter.setPen(QPen(QColor("white"), 1.5))
        for corner, following in zip(corners, corners[1:] + corners[:1]):
            self._line(painter, view, seen.eye, corner)
            self._line(painter, view, corner, following)
        painter.setPen(QPen(QColor("white"), 1, Qt.DashLine))
        self._line(painter, view, seen.eye, seen.centre)

    def _markers(self, painter):
        view = self.camera()
        chosen = (self.selected, *self.editor.others)
        for node in self.editor.game.workspace.descendants():
            if (isinstance(node, ProximityPrompt) and isinstance(node.parent, Part)
                    and (node in chosen or node.parent in chosen)):
                self._reach(painter, view, tuple(node.parent.position), node.distance,
                            QColor("#4cc9f0"))
        for node, at, highlighted in self.markers():
            painter.setBrush(Qt.NoBrush)
            if highlighted and isinstance(node, KINDS):
                self._sight(painter, view, node)
            elif highlighted and isinstance(node, PointLight):
                colour = QColor(node.color.r, node.color.g, node.color.b)
                if 0 < node.angle < 360:
                    self._beam(painter, view, node, colour)
                else:
                    self._reach(painter, view, tuple(node.position), node.range, colour)
            badge(painter, node, at, highlighted)

    def outlines(self):
        """[(Part or Terrain that draws nothing, screen segments of its outline)]."""
        view, found = self.camera(), []
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, Part) and unseen(node):
                edges = self._edges(view, node)
            elif isinstance(node, Terrain) and not node.visible:
                edges = self._rim(view, node)
            else:
                continue
            found.append((node, edges))
        return found

    def outline_at(self, point):
        near = [(distance_to(point, edges), index, node)
                for index, (node, edges) in enumerate(self.outlines())]
        near = [entry for entry in near if entry[0] <= NEAR]
        return min(near)[2] if near else None

    def _rim(self, view, land):
        """The edge of a terrain, following its heights."""
        half = (land.side - 1) * land.cell_size / 2
        x0, y0 = land.position.x - half, land.position.y - half
        steps = [i * land.cell_size for i in range(land.side)]
        end = 2 * half
        loop = ([(x0 + d, y0) for d in steps] + [(x0 + end, y0 + d) for d in steps]
                + [(x0 + end - d, y0 + end) for d in steps] + [(x0, y0 + end - d) for d in steps])
        points = []
        for x, y in loop:
            z = land.height_at(x, y)
            points.append(view.project((x, y, land.position.z if z is None else z)))
        return [(a, b) for a, b in zip(points, points[1:]) if a and b]

    def _guide(self, painter, index):
        """A long line along the axis being dragged, through the part's middle."""
        node = self.selected
        axis = self.axes(self.start[1])[index]
        view, origin = self.camera(), self.start[0]
        middle = view.project(origin)
        for side in (1, -1):
            # As far as is still in front of the camera.
            reach = self.distance
            while reach > 0.5 and view.project(add(origin, axis, side * reach)) is None:
                reach /= 2
            end = view.project(add(origin, axis, side * reach))
            if middle and end:
                painter.setPen(QPen(QColor(COLORS[index]), 1.5, Qt.DashLine))
                painter.drawLine(QPointF(*middle), QPointF(*end))
        centre = view.project(tuple(node.position))
        if self.mode == "size" and self.centred and centre:
            painter.setPen(QPen(QColor("white"), 2))
            painter.setBrush(QColor("#ffb000"))
            painter.drawEllipse(QPointF(*centre), 5, 5)

    def _edges(self, view, node):
        """The twelve edges of a part's box, as screen segments."""
        axes, corners = rotation_axes(node.rotation), []
        for signs in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)):
            point = tuple(node.position)
            for sign, axis, extent in zip(signs, axes, node.size):
                point = add(point, axis, sign * extent / 2)
            corners.append(view.project(point))
        return [(corners[a], corners[a ^ bit]) for a in range(8) for bit in (1, 2, 4)
                if a < a ^ bit and corners[a] and corners[a ^ bit]]

    # -- mouse ------------------------------------------------------------
    def _cast(self, origin, ray, skip=()):
        """(distance, object, which way its surface faces) of the nearest thing along a ray."""
        best = None
        for node in self.editor.game.workspace.descendants():
            if node in skip:
                continue
            if isinstance(node, Part) and not unseen(node):
                found = ray_part(origin, ray, node)
                if found and (best is None or found[0] < best[0]):
                    best = found[0], node, found[1]
            elif isinstance(node, Terrain) and node.visible:
                distance = node.raycast(origin, ray)
                if distance is not None and (best is None or distance < best[0]):
                    best = distance, node, (0.0, 0.0, 1.0)
        return best

    def _rest(self, things, middle, point):
        """Where the middle of things goes for them to stand on what is under a point of the
        view, and which way that faces. None where there is only sky."""
        view = self.camera()
        ray = view.ray(point.x(), point.y())
        hit = self._cast(view.eye, ray, things)
        if hit is None and view.eye[2] * ray[2] < 0:  # only the ground plane
            hit = -view.eye[2] / ray[2], None, (0.0, 0.0, math.copysign(1.0, view.eye[2]))
        if hit is None or hit[0] > self.distance * 5:
            return None
        away, _, facing = hit
        return add(add(view.eye, ray, away), facing, depth(things, middle, facing)), facing

    def _hold(self, things, middle, point):
        """How far the middle of things is from where the mouse holds them."""
        found = self._rest(things, middle, point)
        if found and abs(dot(sub(middle, found[0]), found[1])) < 0.05:
            return sub(middle, found[0])
        view, down = self.camera(), depth(things, middle, (0.0, 0.0, 1.0))
        ray = view.ray(point.x(), point.y())  # it floats: as if it stood on a floor right there
        away = (middle[2] - down - view.eye[2]) / ray[2] if ray[2] else -1
        return sub(middle, add(add(view.eye, ray, away), (0.0, 0.0, 1.0), down)) \
            if away > 0 else (0.0, 0.0, 0.0)

    def _tidy(self, at, facing):
        """at on the snapping grid, but still touching a surface that faces this way."""
        if max(abs(c) for c in facing) < 0.999:
            return at
        return tuple(c if abs(f) > 0.5 else snap(c, self.editor.snap[0])
                     for c, f in zip(at, facing))

    def landing(self, node):
        """Where a new object goes: the middle of the view, standing on what is there."""
        things = bodies(node) if isinstance(node, (Part, Model)) else []
        found = things and self._rest(
            things, tuple(node.position), QPointF(self.width() / 2, self.height() / 2))
        if not found:
            return self.focus
        at, facing = self._tidy(*found), found[1]
        if abs(facing[2]) < 0.5:  # beside a wall: on the floor in front of it
            floor = self._cast(at, (0.0, 0.0, -1.0), things)
            at = (*at[:2], (at[2] - floor[0] if floor else 0.0)
                  + depth(things, tuple(node.position), (0.0, 0.0, 1.0)))
        return Vector3(*(round(c, 3) + 0.0 for c in at))

    def _whole(self, node, deeper=True):
        """The Model that a clicked object is in. Once that is selected, another click gets
        the object itself."""
        top, holder = node, node
        while holder is not None:
            top, holder = holder if isinstance(holder, Model) else top, holder.parent
        inside = self.selected is top or self.selected in (top.descendants() if top else ())
        return node if deeper and inside else top

    def pick(self, point):
        """The Part or Terrain under a point of the view."""
        view = self.camera()
        hit = self._cast(view.eye, view.ray(point.x(), point.y()))
        return hit[1] if hit else None

    def mousePressEvent(self, event):
        point = event.position()
        end = self.compass.at(self.camera(), self.width(), point)
        if end and event.button() == Qt.LeftButton:
            self.look_from(*Compass.LOOK[end])
            return
        if event.button() == Qt.LeftButton:
            if self.mode == "sculpt" and self._ground(point) is not None:
                self.drag = ("sculpt", self.selected.heights)
                self.pointer, self.level = point, self._ground(point)[2]
                self.lower = bool(event.modifiers() & Qt.ShiftModifier)
                self.sculpt_for(0.05)  # a single click leaves a mark
                self.sculpting.start()
                self.update()
                return
            handle = self.handle_at(point)
            far = not handle and self._far_at(point)
            if far:
                self.drag = ("dot", far, {"other_offset": far.other_offset}, point, anchors(far)[1])
                self.update()
                return
            joint = None if handle else self.dot_at(point)
            if joint:
                self.selected = joint
                self.editor.select(joint)
                self.drag = ("dot", joint, {"offset": joint.offset}, point, anchors(joint)[0])
                self.update()
                return
            shift = bool(event.modifiers() & Qt.ShiftModifier)
            node, self.pointer = self.selected, point
            # Everything that moves with the selection, and where it was.
            others = {n: {"position": n.position, "rotation": n.rotation}
                      for chosen in self.editor.selection(node) for n in bodies(chosen)} \
                if isinstance(node, (Node3D, Model)) else {}
            if others or isinstance(node, Joint) and handle:
                self.start = self.origin(node)
            if handle:
                before = others.pop(node, {})
                if isinstance(node, Joint):
                    self.far, part = anchors(node)[1], node.parent
                    name = "offset" if self.mode == "position" else "axis" if isinstance(node, Hinge) \
                        else "other_offset" if isinstance(node, Rope) else None
                    before = {name: getattr(node, name)} if name else {}
                    others = {} if name else {part: {"position": part.position,
                                                     "rotation": part.rotation}}
                if self.mode == "size" and isinstance(node, Model):
                    others = {n: {name: getattr(n, name) for name in ("position", "size", "offset")
                                  if name in n.properties()}
                              for n in node.descendants() if isinstance(n, (Node3D, Joint))}
                elif self.mode == "size":
                    before["size"], others = node.size, {}
                self.centred, self.told = shift, ""
                self.drag = ("handle", handle, point, before, others)
                self.update()
                return
            if shift:
                self.drag = ("box", point, point)
                return
            view = self.camera()
            hit = others and self._cast(view.eye, view.ray(point.x(), point.y()))
            if hit and hit[1] in others and not isinstance(hit[1], Terrain):
                offset = self._hold(others, self.start[0], point)
                self.slid = False  # until the mouse has moved a little, it is a click
                self.drag = ("slide", offset, point, others.pop(node, {}), others)
                return
        self.drag = ("look", point, point)

    def _apply_drag(self, point):
        """Change the object to match the mouse, starting from where the drag began."""
        kind, handle, begin, before, others = self.drag
        node, view = self.selected, self.camera()
        (middle, rotation), moving = self.start, {**({node: before} if before else {}), **others}
        if kind == "slide":
            self.slid = self.slid or (point - begin).manhattanLength() >= 4
            found = self.slid and self._rest(moving, tuple(node.position), point)
            if found:
                at, facing = found  # keep hold of it where it was grabbed
                along = add(handle, facing, -dot(handle, facing))
                shift = sub(self._tidy(add(at, along), facing), middle)
                self._shift_all(moving, shift)
            return
        index, side, points = handle
        if self.mode == "rotation":
            centre = view.project(middle)

            def angle(p):
                return math.degrees(math.atan2(centre[1] - p.y(), p.x() - centre[0]))

            turn = (angle(point) - angle(begin) + 180) % 360 - 180
            axis = self.axes(rotation)[index]
            if dot(axis, sub(view.eye, middle)) < 0:
                turn = -turn
            turn = snap(turn, self.editor.snap[1])
            self.told = f"turned {turn:g}°"
            spin = tuple(c * math.radians(turn) for c in axis)
            if isinstance(node, Joint):
                self._turn_joint(node, spin, before, others)
                return
            frame = turn_axes(AXES, spin, 1.0)
            for each, old in moving.items():  # several objects turn about one middle
                if isinstance(each, Terrain):
                    continue
                turned = euler(turn_axes(rotation_axes(old["rotation"]), spin, 1.0))
                self.editor.preview(each, "rotation",
                                    Vector3(*(round(c, 3) + 0.0 for c in turned)))
                if each is not node:
                    away = sub(tuple(old["position"]), middle)
                    self.editor.preview(each, "position", Vector3(*(
                        round(middle[i] + sum(a * f[i] for a, f in zip(away, frame)), 4)
                        for i in range(3))))
            return
        start, end = points
        length = math.hypot(end[0] - start[0], end[1] - start[1]) or 1
        along = ((point.x() - begin.x()) * (end[0] - start[0])
                 + (point.y() - begin.y()) * (end[1] - start[1])) / length
        if self.mode == "size" and isinstance(node, Model):
            times = max(0.1, snap(1 + along / LENGTH, 0.05 if self.editor.snap[0] else 0))
            self.told = f"{times:g} times the size"
            for each, old in moving.items():
                for name, value in old.items():
                    self.editor.preview(each, name, Vector3(*(
                        round(m + (c - m) * times, 4) for c, m in
                        zip(value, middle if name == "position" else (0, 0, 0)))))
            return
        studs = snap(along * math.dist(view.eye, middle) * view.tan * 2 / view.height,
                     self.editor.snap[0])
        axis = self.axes(rotation)[index]
        if isinstance(node, Joint):
            by = to_local(rotation_axes(node.parent.rotation), tuple(c * studs for c in axis))
            self.editor.preview(node, "offset", Vector3(*(
                round(c, 4) + 0.0 for c in add(tuple(before["offset"]), by))))
        elif self.mode == "position":
            self._shift_all(moving, tuple(c * studs for c in axis))
        else:
            # Normally only the dragged face moves. With Shift both do, about the middle.
            size = list(before["size"])
            size[index] = max(0.5, size[index] + studs * (2 if self.centred else 1))
            grown = size[index] - tuple(before["size"])[index]
            shift = 0 if self.centred else side * grown / 2
            self.editor.preview(node, "size", Vector3(*size))
            self.editor.preview(node, "position",
                                Vector3(*add(tuple(before["position"]), axis, shift)))

    def _shift_all(self, moving, by):
        for each, old in moving.items():
            self.editor.preview(each, "position", Vector3(*(
                round(c, 4) + 0.0 for c in add(tuple(old["position"]), by))))

    def mouseMoveEvent(self, event):
        point = self.pointer = event.position()
        self.centred = bool(event.modifiers() & Qt.ShiftModifier)
        if not self.drag:
            self.compass.over = self.compass.at(self.camera(), self.width(), point)
            handle = None if self.compass.over else self.handle_at(point)
            self.hover = handle and handle[:2]
            self.setCursor(Qt.PointingHandCursor if self.compass.over else Qt.OpenHandCursor
                           if handle or self._far_at(point) or self.dot_at(point) else Qt.ArrowCursor)
        elif self.drag[0] in ("handle", "slide"):
            self._apply_drag(point)
        elif self.drag[0] == "box":
            self.drag = ("box", self.drag[1], point)
        elif self.drag[0] == "dot":
            self._drag_dot(point)
        elif self.drag[0] == "sculpt":
            self.lower = bool(event.modifiers() & Qt.ShiftModifier)
        else:
            moved = point - self.drag[2]
            self.yaw -= moved.x() * 0.4
            self.pitch = max(-85.0, min(85.0, self.pitch + moved.y() * 0.3))
            self.drag = ("look", self.drag[1], point)
        self.update()

    def mouseReleaseEvent(self, event):
        drag, point = self.drag, event.position()
        self.centred = bool(event.modifiers() & Qt.ShiftModifier)
        if not drag:
            return
        if drag[0] == "dot":
            self._drag_dot(point)
            self.drag = None
            self.editor.commit_preview(drag[1], drag[2])
        elif drag[0] == "sculpt":
            self.sculpting.stop()
            self.drag = None
            self.editor.commit_preview(self.selected, {"heights": drag[1]})
        elif drag[0] == "slide" and not self.slid or drag[0] == "box" \
                and (point - drag[1]).manhattanLength() < 4:
            self.drag = None
            self._click(event, point)
        elif drag[0] == "box":
            self.drag = None
            self._select_inside(QRectF(drag[1], point).normalized())
        elif drag[0] in ("handle", "slide"):
            clicked = (point - drag[2]).manhattanLength() < 4 and self.marker_at(point)
            if clicked:  # a badge that the handle lies over
                self.cancel()
                self.selected = clicked
                self.editor.select(clicked)
            else:
                self._apply_drag(point)
                self.drag = None
                self.editor.commit_preview(self.selected, drag[3], drag[4])
        else:
            self.drag = None
            if (point - drag[1]).manhattanLength() < 4:  # a click, not a look-around
                self._click(event, point)
        self.update()

    def _click(self, event, point):
        """Select what was clicked. Cmd or Shift adds it to the selection or takes it out."""
        picked = self.marker_at(point) or self.outline_at(point) or self.pick(point)
        if event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            self.editor.toggle(self._whole(picked, deeper=False))
        else:
            self.selected = self._whole(picked)
            self.editor.select(self.selected)

    def _select_inside(self, area):
        """Select every Part that lies wholly inside an area of the view."""
        view, found = self.camera(), {}
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, Part) and not unseen(node):
                edges = self._edges(view, node)
                if len(edges) == 12 and all(area.contains(QPointF(*p)) for e in edges for p in e):
                    found[self._whole(node, deeper=False)] = True
        chosen = list(found)
        self.selected = chosen[-1] if chosen else None
        self.editor.select_many(chosen, self.selected)

    def event(self, event):
        """Pinching the trackpad zooms."""
        if event.type() == QEvent.NativeGesture and event.gestureType() == Qt.ZoomNativeGesture:
            self.zoom_by(1 + event.value())
            return True
        return super().event(event)

    def zoom_by(self, factor):
        self.distance = min(300.0, max(5.0, self.distance / max(0.1, factor)))
        self.update()

    def cancel(self):
        """Put back an unfinished drag."""
        if getattr(self, "drag", None) and self.drag[0] == "dot":
            for name, value in self.drag[2].items():
                self.editor.preview(self.drag[1], name, value)
        if getattr(self, "drag", None) and self.drag[0] == "sculpt":
            self.sculpting.stop()
            self.editor.preview(self.selected, "heights", self.drag[1])
        if self.drag and self.drag[0] in ("handle", "slide"):
            for node, old in {self.selected: self.drag[3], **self.drag[4]}.items():
                for name, value in old.items():
                    self.editor.preview(node, name, value)
        self.drag = None

    def _shift(self, down):
        """Shift pressed or let go without moving the mouse."""
        self.centred = down
        if self.drag and self.drag[0] == "handle":
            self._apply_drag(self.pointer)

    def keyReleaseEvent(self, event):
        if event.key() in FLY:
            if not event.isAutoRepeat():
                self.held.discard(event.key())
                if not self.held:
                    self.flying.stop()
        elif event.key() == Qt.Key_Shift:
            self._shift(False)
            self.update()
        else:
            super().keyReleaseEvent(event)

    def fly(self, seconds):
        """Move the view the way the held keys point: W goes where you are looking."""
        view = self.camera()
        ahead, side, up = (sum(FLY[key][i] for key in self.held) for i in range(3))
        step = max(12.0, self.distance * 0.8) * seconds
        for direction, amount in ((view.forward, ahead), (view.right, side), ((0, 0, 1), up)):
            self.focus = Vector3(*add(tuple(self.focus), direction, amount * step))
        self.update()

    def focusOutEvent(self, event):
        self.held.clear()  # the key may be let go somewhere else
        self.flying.stop()
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        self.zoom_by(0.9 ** (-event.angleDelta().y() / 120))

    def keyPressEvent(self, event):
        view = self.camera()
        flat = (view.forward[0], view.forward[1], 0)
        length = math.hypot(flat[0], flat[1]) or 1
        moves = {Qt.Key_Left: (view.right, -1), Qt.Key_Right: (view.right, 1),
                 Qt.Key_Up: (flat, 1 / length), Qt.Key_Down: (flat, -1 / length)}
        if event.key() in FLY and not event.modifiers() & (Qt.ControlModifier |
                                                          Qt.MetaModifier):
            if not event.isAutoRepeat():
                self.held.add(event.key())
                self.fly(FRAME / 1000)  # so that a quick tap moves too
                self.flying.start()
        elif event.key() == Qt.Key_Shift:
            self._shift(True)
        elif event.key() == Qt.Key_L:
            self.set_local(not self.local)
        elif event.key() == Qt.Key_G and not event.modifiers():
            self.set_grid(not self.grid_button.isChecked())
        elif event.key() in MODES:
            self.set_mode(MODES[event.key()])
        elif event.key() in (Qt.Key_BracketLeft, Qt.Key_BracketRight):
            step = 1.25 if event.key() == Qt.Key_BracketRight else 0.8
            self.brush = max(2.0, min(60.0, self.brush * step))
        elif event.key() == Qt.Key_Escape:
            self.cancel()
        elif event.key() in moves:
            direction, sign = moves[event.key()]
            self.focus = Vector3(*add(tuple(self.focus), direction, sign * self.distance / 20))
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self.drag:
            self.editor.delete(self.selected)
        else:
            return super().keyPressEvent(event)
        self.update()
