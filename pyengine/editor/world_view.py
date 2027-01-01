"""The 2D design surface. Drag an object to move it; drag a square on its edge or corner to
resize. With a TileMap selected, paint with keys 1-9 choosing the tile (0 erases)."""

import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF, QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from pyengine.core import (Camera2D, ProximityPrompt, Sprite, TileMap, TileType, Vector2,
                           Window)
from pyengine.runtime.render2d import Renderer2D, sprites_in_order

from .gizmos import ACTIVE, COLORS, NAMES, OUTLINE, arrow, letter, square
from .indicators import NEAR, badge, dashed, distance_to, silent, unseen
from .model import snap, to_text

HANDLE, SMALLEST = 10, 5
# Which sides each resize square moves: (x, y), with +y meaning the top.
SIDES = ((-1, 1), (0, 1), (1, 1), (-1, 0), (1, 0), (-1, -1), (0, -1), (1, -1))


class WorldView(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.selected = None
        self.renderer = None
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)
        self.reset()

    def reset(self):
        self.centre, self.zoom = Vector2(), 1.0
        self.drag = None  # (mouse start, mode, values before, resize side)
        self.others = {}  # other selected objects being moved: {node: values before}
        self.brush = 1
        self.renderer = None
        self.pointer, self.centred = None, False

    def rebuild(self, selected):
        self.selected = selected
        self.update()

    def to_screen(self, point):
        return QPointF(self.width() / 2 + (point.x - self.centre.x) * self.zoom,
                       self.height() / 2 - (point.y - self.centre.y) * self.zoom)

    def to_world(self, point):
        return Vector2(self.centre.x + (point.x() - self.width() / 2) / self.zoom,
                       self.centre.y - (point.y() - self.height() / 2) / self.zoom)

    def rect_of(self, sprite):
        middle = self.to_screen(sprite.position)
        width, height = sprite.size.x * self.zoom, sprite.size.y * self.zoom
        return QRectF(middle.x() - width / 2, middle.y() - height / 2, width, height)

    def turned(self, sprite, x, y):
        """Screen point at (x right, y up) pixels from the middle, turned with the sprite."""
        middle = self.to_screen(sprite.position)
        a = math.radians(sprite.rotation)
        return QPointF(middle.x() + x * math.cos(a) - y * math.sin(a),
                       middle.y() - x * math.sin(a) - y * math.cos(a))

    def gizmo(self):
        """{"x": square, "y": square, "turn": square}: axis arrows and the rotate knob."""
        if not isinstance(self.selected, Sprite):
            return {}
        sprite = self.selected
        middle = self.to_screen(sprite.position)
        rect = self.rect_of(sprite)
        reach = max(rect.width(), rect.height()) / 2
        spots = {"x": QPointF(middle.x() + rect.width() / 2 + 40, middle.y()),
                 "y": QPointF(middle.x(), middle.y() - rect.height() / 2 - 40),
                 "turn": self.turned(sprite, (reach + 24) * 0.71, (reach + 24) * 0.71)}
        return {name: QRectF(p.x() - 7, p.y() - 7, 14, 14) for name, p in spots.items()}

    def handles(self):
        """[(side, square)] for the selected sprite."""
        if not isinstance(self.selected, Sprite):
            return []
        rect = self.rect_of(self.selected)
        found = []
        for sx, sy in SIDES:
            at = self.turned(self.selected, sx * rect.width() / 2, sy * rect.height() / 2)
            found.append(((sx, sy), QRectF(at.x() - HANDLE / 2, at.y() - HANDLE / 2,
                                           HANDLE, HANDLE)))
        return found

    def _frame(self, camera):
        """The part of the world a Camera2D shows, going by the game window's size."""
        window = next((n for n in self.editor.game.gui.descendants()
                       if isinstance(n, Window) and n.show_world), None)
        width, height = (window.width, window.height) if window else (800, 500)
        zoom = camera.zoom or 1.0
        middle = self.to_screen(camera.centre)
        half_w, half_h = width / zoom * self.zoom / 2, height / zoom * self.zoom / 2
        return QRectF(middle.x() - half_w, middle.y() - half_h, 2 * half_w, 2 * half_h)

    def markers(self):
        """[(object, screen point, highlighted)] for things with nothing to see."""
        found, used = [], {}
        chosen = (self.selected, *self.editor.others)
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, Camera2D):  # on a corner, so it does not cover its target
                corner = self._frame(node).topLeft()
                at = (corner.x(), corner.y())
            elif silent(node) and isinstance(node.parent, Sprite):
                corner = self.rect_of(node.parent).topLeft()
                stack = used[node.parent] = used.get(node.parent, -1) + 1
                at = (corner.x() - 14, corner.y() - 14 - 26 * stack)
            else:
                continue
            found.append((node, at, node in chosen))
        return found

    def marker_at(self, point):
        return next((node for node, (x, y), _ in self.markers()
                     if math.hypot(point.x() - x, point.y() - y) <= NEAR + 6), None)

    def outlines(self):
        """[(Sprite that draws nothing, screen segments of its outline)]."""
        found = []
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, Sprite) and unseen(node):
                w, h = node.size.x * self.zoom / 2, node.size.y * self.zoom / 2
                corners = [self.turned(node, x * w, y * h).toTuple()
                           for x, y in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
                found.append((node, list(zip(corners, corners[1:] + corners[:1]))))
        return found

    def _hits(self, point):
        """Sprites under the mouse, the topmost last. Unseen ones are taken by their outline."""
        hits = [s for s in sprites_in_order(self.editor.game.workspace)
                if not unseen(s) and self.rect_of(s).contains(point)]
        return hits + [node for node, edges in self.outlines()
                       if distance_to(point, edges) <= NEAR]

    def _indicators(self, painter):
        chosen = (self.selected, *self.editor.others)
        painter.setBrush(Qt.NoBrush)
        for _, edges in self.outlines():
            dashed(painter, edges, QColor(128, 128, 128, 200))
        for node in self.editor.game.workspace.descendants():
            if isinstance(node, Camera2D):
                colour = QColor("#ffb000") if node in chosen else QColor(128, 128, 128, 160)
                painter.setPen(QPen(colour, 1.5, Qt.DashLine))
                painter.drawRect(self._frame(node))
            elif (isinstance(node, ProximityPrompt) and isinstance(node.parent, Sprite)
                    and (node in chosen or node.parent in chosen)):
                painter.setPen(QPen(QColor("#4cc9f0"), 1.5, Qt.DashLine))
                radius = node.distance * self.zoom
                painter.drawEllipse(self.to_screen(node.parent.position), radius, radius)
        for node, at, highlighted in self.markers():
            badge(painter, node, at, highlighted)

    def paintEvent(self, _):
        if self.editor.project_type != "2d":
            return
        assets = self.editor.assets
        if self.renderer is None or self.renderer.assets != (assets and assets.resolve()):
            self.renderer = Renderer2D(assets, self.editor.log, still=True)
        ratio = self.devicePixelRatioF()
        image = self.renderer.render(self.editor.game.workspace, round(self.width() * ratio),
                                     round(self.height() * ratio), self.centre,
                                     self.zoom * ratio, ratio)
        image.setDevicePixelRatio(ratio)
        with QPainter(self) as painter:  # an error must not get out: Qt would crash
            painter.drawImage(0, 0, image)
            try:
                self._overlay(painter)
            except Exception:
                sys.excepthook(*sys.exc_info())

    def _overlay(self, painter):
        self._grid(painter)
        self._indicators(painter)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(OUTLINE), 2))
        for node in self.editor.others:
            if isinstance(node, Sprite):
                painter.drawRect(self.rect_of(node))
        if isinstance(self.selected, Sprite):
            rect = self.rect_of(self.selected)
            painter.drawPolygon(QPolygonF([
                self.turned(self.selected, sx * rect.width() / 2, sy * rect.height() / 2)
                for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]))
            self._gizmo(painter)
            for _, box in self.handles():
                square(painter, box.adjusted(1.5, 1.5, -1.5, -1.5))
        text = ""
        if isinstance(self.selected, TileMap):
            types = self.selected.tile_types()
            name = "eraser" if self.brush == 0 else (
                types[self.brush - 1].name if self.brush <= len(types) else "none")
            text = f"Painting: {name}   (keys 1-{max(1, len(types))} choose, 0 erases)"
        elif self.drag and self.drag[1] in ("move", "x", "y", "resize", "turn"):
            text = (f"position: {to_text(self.selected.position)}   "
                    f"size: {to_text(self.selected.size)}")
            if self.drag[1] == "turn":
                text = f"rotation: {to_text(self.selected.rotation)}"
        if text:
            painter.setFont(self.font())
            box = QRectF(10, 10, 16 + painter.fontMetrics().horizontalAdvance(text), 24)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(20, 22, 26, 210))
            painter.drawRoundedRect(box, 5, 5)
            painter.setPen(QColor("white"))
            painter.drawText(box, Qt.AlignCenter, text)

    def _gizmo(self, painter):
        parts = self.gizmo()
        middle = self.to_screen(self.selected.position)
        mode = self.drag[1] if self.drag else None
        for index, name in enumerate("xy"):
            tip = parts[name].center()
            if mode == name:  # a line across the whole view shows what it is locked to
                painter.setPen(QPen(QColor(COLORS[index]), 1, Qt.DashLine))
                if name == "x":
                    painter.drawLine(QPointF(0, middle.y()), QPointF(self.width(), middle.y()))
                else:
                    painter.drawLine(QPointF(middle.x(), 0), QPointF(middle.x(), self.height()))
            color = ACTIVE if mode == name else COLORS[index]
            arrow(painter, middle, tip, color)
            letter(painter, tip + (QPointF(24, 0) if name == "x" else QPointF(0, -24)),
                   NAMES[index], color)
        painter.setPen(QPen(QColor("#ffb000"), 2))
        painter.setBrush(QColor("#ffb000"))
        painter.drawEllipse(parts["turn"])
        painter.setBrush(Qt.NoBrush)
        if self.drag and self.drag[1] == "resize" and self.centred:
            painter.setBrush(QColor("#ffb000"))
            painter.drawEllipse(middle, 5, 5)
        painter.setBrush(Qt.NoBrush)

    def grid_step(self):
        """World units between grid lines: kept readable at any zoom."""
        step = 40
        while step * self.zoom < 24:
            step *= 2
        return step

    def _grid(self, painter):
        step = self.grid_step()
        low, high = self.to_world(QPointF(0, self.height())), self.to_world(QPointF(self.width(), 0))
        faint, axis = QColor(128, 128, 128, 38), QColor(128, 128, 128, 110)
        for n in range(int(low.x // step), int(high.x // step) + 2):
            x = self.to_screen(Vector2(n * step, 0)).x()
            painter.setPen(axis if n == 0 else faint)
            painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        for n in range(int(low.y // step), int(high.y // step) + 2):
            y = self.to_screen(Vector2(0, n * step)).y()
            painter.setPen(axis if n == 0 else faint)
            painter.drawLine(QPointF(0, y), QPointF(self.width(), y))

    def _side_at(self, point):
        return next((side for side, square in self.handles()
                     if square.adjusted(-2, -2, 2, 2).contains(point)), None)

    def _paint_tile(self, point):
        tiles = self.selected
        types = tiles.tile_types()
        if self.brush > len(types):
            self.editor.log("Add a TileType to this TileMap first.")
            return
        symbol = "." if self.brush == 0 else types[self.brush - 1].symbol
        at = self.to_world(point)
        column = int((at.x - tiles.position.x) // tiles.tile_size)
        row = int((tiles.position.y - at.y) // tiles.tile_size)
        if column >= 0 and row >= 0 and column < 2000 and row < 200:
            self.editor.preview(tiles, "tiles", tiles.with_tile(column, row, symbol))

    def mousePressEvent(self, event):
        point = self.pointer = event.position()
        self.centred = bool(event.modifiers() & Qt.ShiftModifier)
        self.others = {}
        if event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier) \
                and event.button() == Qt.LeftButton and not self._side_at(point):
            hits = self._hits(point)
            self.editor.toggle(self.marker_at(point) or (hits[-1] if hits else None))
            return
        if isinstance(self.selected, TileMap) and event.button() == Qt.LeftButton:
            self.drag = (point, "paint", {"tiles": self.selected.tiles}, None)
            self._paint_tile(point)
            self.update()
            return
        side = self._side_at(point)
        if side:
            sprite = self.selected
            self.drag = (point, "resize",
                         {"position": sprite.position, "size": sprite.size}, side)
            return
        part = next((name for name, square in self.gizmo().items()
                     if square.adjusted(-3, -3, 3, 3).contains(point)), None)
        if part == "turn":
            self.drag = (point, "turn", {"rotation": self.selected.rotation}, None)
            return
        if part:  # an axis arrow: move along that axis only
            self.others = {n: {"position": n.position}
                           for n in self.editor.selection(self.selected)
                           if n is not self.selected and isinstance(n, Sprite)}
            self.drag = (point, part, {"position": self.selected.position}, None)
            return
        marker = self.marker_at(point) if event.button() == Qt.LeftButton else None
        if marker:
            self.selected = marker
            self.editor.select(marker)
            if isinstance(marker, Camera2D) and marker.target is None:  # it can be dragged
                self.drag = (point, "move", {"position": marker.position}, None)
            self.update()
            return
        hits = self._hits(point)
        if hits:
            # A selected object stays grabbed even when something overlaps it.
            chosen = [self.editor.selected, *self.editor.others]
            grabbed = [n for n in hits if n in chosen]
            self.selected = self.selected if self.selected in hits else (grabbed or hits)[-1]
            if self.selected in chosen:  # keep the group, with this one leading
                self.editor.select_many(chosen, self.selected)
                self.others = {n: {"position": n.position}
                               for n in self.editor.selection(self.selected)
                               if n is not self.selected and isinstance(n, Sprite)}
            else:
                self.editor.select(self.selected)
            self.drag = (point, "move", {"position": self.selected.position}, None)
        else:
            self.editor.select(None)
            self.selected = None
            self.drag = (point, "pan", {"centre": self.centre}, None)
        self.update()

    def _apply_drag(self, point):
        start, mode, before, side = self.drag
        dx = (point.x() - start.x()) / self.zoom
        dy = -(point.y() - start.y()) / self.zoom

        if mode == "paint":
            self._paint_tile(point)
        elif mode == "pan":
            self.centre = Vector2(before["centre"].x - dx, before["centre"].y - dy)
        elif mode == "turn":
            middle = self.to_screen(self.selected.position)

            def angle(p):
                return math.degrees(math.atan2(middle.y() - p.y(), p.x() - middle.x()))

            turn = (angle(point) - angle(start) + 180) % 360 - 180
            value = before["rotation"] + snap(turn, self.editor.snap[1])
            self.editor.preview(self.selected, "rotation", round((value + 180) % 360 - 180, 3))
        elif mode in ("move", "x", "y"):
            at = before["position"]
            step = self.editor.snap[2]
            new = Vector2(at.x if mode == "y" else snap(at.x + dx, step),
                          at.y if mode == "x" else snap(at.y + dy, step))
            self.editor.preview(self.selected, "position", new)
            for other, old in self.others.items():
                self.editor.preview(other, "position", old["position"] + (new - at))
        else:  # the opposite edge stays where it is; with Shift the middle does
            at, size = before["position"], before["size"]
            step = self.editor.snap[2]
            a = math.radians(self.selected.rotation)
            along = dx * math.cos(a) + dy * math.sin(a)  # in the sprite's own directions
            up = -dx * math.sin(a) + dy * math.cos(a)
            grow = 2 if self.centred else 1
            width = max(SMALLEST, snap(size.x + side[0] * along * grow, step)) \
                if side[0] else size.x
            height = max(SMALLEST, snap(size.y + side[1] * up * grow, step)) \
                if side[1] else size.y
            self.editor.preview(self.selected, "size", Vector2(width, height))
            x = 0 if self.centred else side[0] * (width - size.x) / 2
            y = 0 if self.centred else side[1] * (height - size.y) / 2
            self.editor.preview(self.selected, "position", Vector2(
                round(at.x + x * math.cos(a) - y * math.sin(a), 4),
                round(at.y + x * math.sin(a) + y * math.cos(a), 4)))

    def mouseMoveEvent(self, event):
        self.pointer = event.position()
        self.centred = bool(event.modifiers() & Qt.ShiftModifier)
        if self.drag:
            self._apply_drag(event.position())
            self.update()
            return
        if any(square.contains(event.position()) for square in self.gizmo().values()):
            self.setCursor(Qt.OpenHandCursor)
            return
        side = self._side_at(event.position())
        cursors = {(1, 0): Qt.SizeHorCursor, (0, 1): Qt.SizeVerCursor,
                   (1, 1): Qt.SizeBDiagCursor, (-1, 1): Qt.SizeFDiagCursor}
        if side:
            flipped = (-side[0], -side[1])
            self.setCursor(cursors.get(side, cursors.get(flipped)))
        else:
            over = isinstance(self.selected, Sprite) and \
                self.rect_of(self.selected).contains(event.position())
            self.setCursor(Qt.SizeAllCursor if over else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if not self.drag:
            return
        self.centred = bool(event.modifiers() & Qt.ShiftModifier)
        self._apply_drag(event.position())
        _, mode, before, _ = self.drag
        self.drag = None
        if mode != "pan":
            self.editor.commit_preview(self.selected, before, self.others)
        self.update()

    def cancel(self):
        if self.drag and self.drag[1] != "pan":
            for node, old in {self.selected: self.drag[2], **self.others}.items():
                for name, value in old.items():
                    self.editor.preview(node, name, value)
        self.drag = None

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        self.zoom = min(8.0, max(0.1, self.zoom * 1.15 ** steps))
        self.update()

    def _shift(self, down):
        self.centred = down
        if self.drag and self.drag[1] == "resize":
            self._apply_drag(self.pointer)
            self.update()

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Shift:
            self._shift(False)
        else:
            super().keyReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Shift:
            self._shift(True)
        elif event.key() == Qt.Key_Escape:
            self.cancel()
        elif isinstance(self.selected, TileMap) and Qt.Key_0 <= event.key() <= Qt.Key_9:
            self.brush = event.key() - Qt.Key_0
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self.drag:
            self.editor.delete(self.selected)
        else:
            return super().keyPressEvent(event)
        self.update()
