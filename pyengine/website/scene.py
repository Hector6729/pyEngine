"""Turns the game into what the page draws: boxes for the interface, and shapes for the world."""

import json
import math
import random
import time

from pyengine.core import (Button, Camera2D, CheckBox, Character, Controller, DataGrid, Fog, Frame,
                           GuiObject, ImageLabel, Label, Layout, MeshPart, NameTag, Part,
                           PointLight, ProgressBar, ProximityPrompt, Rope, Slider, Sky, Sprite,
                           Spring, Sun, TextBox, TileMap, Vector2, Window)
from pyengine.core.formulas import Error, cell_name

from pyengine.runtime import particles
from pyengine.runtime.cameras import current, view_of
from pyengine.runtime.figure import limbs
from pyengine.runtime.gltf import load_mesh
from pyengine.runtime.ground import terrains
from pyengine.runtime.math3d import add, cross, normalize, rotation_axes, sub
from pyengine.runtime.primitives import _box, _cylinder, _sphere, _wedge
from pyengine.runtime.rigid import anchors, joints_in
from pyengine.runtime.shaders import MATERIALS, light, sun_view

LIGHTS = 16  # as many as the shader takes
UPRIGHT = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
KINDS = ((Button, "button"), (Label, "label"), (TextBox, "text"), (CheckBox, "check"),
         (Slider, "slider"), (ProgressBar, "progress"), (ImageLabel, "image"), (DataGrid, "grid"),
         (Frame, "frame"))
STYLE = ("text_color", "background", "border_color", "border_width", "corner_radius", "text_size",
         "bold", "enabled", "tooltip", "transparency", "z_index")
EXTRA = {"button": ("text", "image", "hover_color"), "label": ("text", "align", "vertical_align",
         "wrap"), "text": ("text", "placeholder", "align", "multiline", "read_only", "password"),
         "check": ("text", "checked"), "slider": ("value", "minimum", "maximum", "step",
         "vertical"), "progress": ("value", "minimum", "maximum", "show_text", "bar_color"),
         "image": ("image", "fit")}


def view(game, kind, width, height):
    """What mouse.click needs: a 3D View, or a 2D centre and zoom."""
    if kind == "3d":
        return view_of(current(game.workspace), game.workspace, width, height)
    camera = current(game.workspace, (Camera2D,))
    if camera is None:
        return Vector2(), 1.0
    return getattr(camera, "_seen", None) or camera.centre, camera.zoom


def _colour(color):
    return [round(c / 255, 3) for c in color]


# -- the interface ---------------------------------------------------------
def boxes(node, width, height):
    """(child, x, y, width, height) for what is inside a container, layouts included."""
    children = [c for c in node.children if isinstance(c, GuiObject)]
    layout = next((c for c in node.children if isinstance(c, Layout)), None)
    if layout is None:
        return [(c, *c.position.resolve(width, height), *(max(0, v) for v in
                 c.size.resolve(width, height))) for c in children]
    items = [c for c in children if c.visible]
    gap, found = layout.padding, []
    wide_inside, tall_inside = width - 2 * gap, height - 2 * gap
    if not items:
        return []
    if layout.direction == "grid":
        across = max(1, layout.columns)
        wide = max(0, (wide_inside - gap * (across - 1)) // across)
        rows = [items[i:i + across] for i in range(0, len(items), across)]
        talls = [max(0, (tall_inside - gap * (len(rows) - 1)) // len(rows) if layout.fill else
                     max(c.size.resolve(wide_inside, tall_inside)[1] for c in row))
                 for row in rows]
        spare = max(0, tall_inside - sum(talls) - gap * (len(rows) - 1))
        top = gap + {"start": 0, "center": spare // 2, "end": spare}[layout.align]
        for row, tall in zip(rows, talls):
            found += [(c, gap + i * (wide + gap), top, wide, tall) for i, c in enumerate(row)]
            top += tall + gap
        return found
    down = layout.direction == "vertical"
    total = tall_inside if down else wide_inside
    share = (total - gap * (len(items) - 1)) // len(items)
    lengths = [max(0, share if layout.fill else
                   c.size.resolve(wide_inside, tall_inside)[int(down)]) for c in items]
    spare = total - sum(lengths) - gap * (len(items) - 1)
    at = gap + {"start": 0, "center": max(0, spare) // 2, "end": max(0, spare)}[layout.align]
    for child, length in zip(items, lengths):
        box = (gap, at, wide_inside, length) if down else (at, gap, length, tall_inside)
        found.append((child, *(max(0, v) for v in box)))
        at += length + gap
    return found


def widgets(node, width, height):
    out = []
    for child, x, y, w, h in boxes(node, width, height):
        if not child.visible:
            continue
        kind = next((name for cls, name in KINDS if isinstance(child, cls)), "frame")
        item = {"id": child.id, "kind": kind, "box": [x, y, w, h],
                **{n: getattr(child, n) for n in (*STYLE, *EXTRA.get(kind, ()))}}
        if kind == "grid":
            item["size"] = [min(child.rows, 200), min(child.columns, 52)]
            item["cells"] = {ref: [child.text_at(ref), text,
                                   int(isinstance(child.value(ref), float)
                                       and not isinstance(child.value(ref), Error))]
                             for ref, text in child.cells.items()}
        item["inside"] = widgets(child, w, h)
        out.append(item)
    return out


class Painter:
    def __init__(self, folder):
        self.folder = folder
        self.meshes, self.sent = {}, set()

    def frame(self, player):
        game, kind = player.game, player.kind
        windows = []
        for window in game.gui.children:
            if not isinstance(window, Window):
                continue
            width, height = player.size(window)
            shown = {"id": window.id, "title": window.title, "width": window.width,
                     "height": window.height, "fill": window.fullscreen or window.resizable,
                     "background": window.background, "world": window.show_world,
                     "lock": bool(kind == "3d" and getattr(current(game.workspace), "lock_mouse",
                                                           False)),
                     "inside": widgets(window, width, height)}
            if window.show_world and kind != "app":
                draw = self.world3d if kind == "3d" else self.world2d
                shown["scene"] = draw(game, width, height)
            windows.append(shown)
        return {"kind": kind, "windows": windows}

    # -- two dimensions ----------------------------------------------------
    def world2d(self, game, width, height):
        centre, zoom = view(game, "2d", width, height)
        quads = []
        for node in game.workspace.descendants():
            if isinstance(node, Sprite) and node.visible:
                plain = not node.image or node.tint
                quads.append((node.z_index, [
                    node.position.x, node.position.y, node.size.x, node.size.y, node.rotation,
                    *_colour(node.color), round(1 - node.transparency, 3), node.image,
                    int(node.flip_x), int(node.flip_y), int(plain)]))
            elif isinstance(node, TileMap) and node.visible:
                size = node.tile_size
                for tile, column, row, length in node.runs():
                    runs = [(column + i, 1) for i in range(length)] if tile.image else \
                        [(column, length)]
                    for first, many in runs:
                        quads.append((node.z_index, [
                            node.position.x + (first + many / 2) * size,
                            node.position.y - (row + 0.5) * size, many * size, size, 0,
                            *_colour(tile.color), round(1 - node.transparency, 3), tile.image,
                            0, 0, int(not tile.image)]))
        quads.sort(key=lambda q: q[0])
        sparks = []
        for emitter, living in particles.live(game.workspace, False):
            for spark in living:
                size, colour, alpha = particles.look(emitter, spark)
                sparks.append([spark[0], spark[1], size, *(round(c, 3) for c in colour),
                               round(alpha, 3), int(emitter.glow)])
        tags = self.tags(game, lambda body, lift: isinstance(body, Sprite) and (
            width / 2 + (body.position.x - centre.x) * zoom,
            height / 2 - (body.position.y + body.size.y / 2 + lift - centre.y) * zoom))
        return {"background": _colour(game.workspace.background), "centre": [centre.x, centre.y],
                "zoom": zoom, "quads": [q for _, q in quads], "sparks": sparks, "tags": tags}

    @staticmethod
    def tags(game, place):
        found = []
        for node in game.workspace.descendants():
            body = node.parent
            if body is None or not getattr(body, "visible", True):
                continue
            if isinstance(node, NameTag) and node.visible:
                what = (node.text or body.name, list(node.color), node.text_size, None)
            elif isinstance(node, ProximityPrompt) and node.shown:
                what = (f"[{node.key.upper()}] {node.action_text}", [255, 230, 120], 16, None)
            elif isinstance(node, Controller) and 0 < node.health < node.max_health:
                what = ("", [0, 0, 0], 0, node.health / node.max_health)
            else:
                continue
            point = place(body, getattr(node, "height", 0.0))
            if point:
                found.append([round(point[0]), round(point[1]), *what])
        return found

    # -- three dimensions --------------------------------------------------
    def mesh(self, name, make):
        """The name of a shape; its triangles are sent the first time only."""
        if name not in self.meshes:
            self.meshes[name] = make()
        return name

    def shapes(self, part):
        """[(mesh name, colour)] for a Part."""
        if isinstance(part, MeshPart) and part.mesh:
            key = f"file:{part.mesh}"
            if key not in self.meshes:
                try:
                    pieces, _ = load_mesh(self.folder / "assets", part.mesh)
                    for number, (data, colour, _) in enumerate(pieces):
                        self.meshes[f"{key}:{number}"] = [round(v, 4) for i in
                                                          range(0, len(data), 8)
                                                          for v in data[i:i + 6]]
                    self.meshes[key] = [(f"{key}:{n}", colour) for n, (_, colour, _)
                                        in enumerate(pieces)]
                except Exception as error:
                    print(f"Error: model {part.mesh!r}: {error}")
                    self.meshes[key] = []
            if self.meshes[key]:
                return self.meshes[key]
        make = {"box": _box, "sphere": _sphere, "cylinder": _cylinder, "wedge": _wedge}
        return [(self.mesh(part.shape, lambda: list(make[part.shape]())), (1, 1, 1))]

    @staticmethod
    def placed(position, axes, size):
        model = []
        for axis, extent in zip(axes, size):
            model += [round(c * extent, 4) for c in axis] + [0]
        return model + [*(round(c, 4) for c in position), 1]

    def world3d(self, game, width, height):
        seen = view(game, "3d", width, height)
        lighting = game.lighting

        def effect(kind):
            return next((n for n in lighting.children if type(n) is kind and n.enabled), None)

        sky, sun, fog = effect(Sky), effect(Sun), effect(Fog)
        draws, used = [], set()

        def draw(mesh, model, colour, alpha=1.0, material="plastic", axes=UPRIGHT,
                 size=(1, 1, 1), shadow=True):
            """colour: amounts of light, as the shader wants them."""
            used.add(mesh)
            draws.append([mesh, model, [round(c, 4) for c in colour], round(alpha, 3),
                          MATERIALS[material], [round(c, 4) for axis in axes for c in axis],
                          [round(c, 4) for c in size],
                          int(shadow and material not in ("neon", "glass", "water")
                              and alpha > 0.5)])

        parts = [p for p in game.workspace.descendants() if isinstance(p, Part) and p.visible
                 and p.transparency < 1 and p is not seen.hidden]
        parts = [box for p in parts
                 for box in (limbs(p, False) if isinstance(p, Character) else (p,))]
        for part in parts:
            axes = rotation_axes(part.rotation)
            model = self.placed(tuple(part.position), axes, tuple(part.size))
            alpha = 1 - max(0.0, part.transparency)
            meshes = self.shapes(part) if isinstance(part, Part) else \
                [(self.mesh("box", lambda: list(_box())), (1, 1, 1))]
            for mesh, tint in meshes:
                draw(mesh, model, [a * b for a, b in zip(light(part.color), tint)], alpha,
                     part.material, axes, tuple(part.size), part.casts_shadow)
        for land in terrains(game.workspace):
            name = f"land:{land.id}:{hash((land.heights, land.side, land.cell_size))}"
            draw(self.mesh(name, lambda: self.land(land)),
                 self.placed(tuple(land.position), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (1, 1, 1)),
                 light(land.color), material="land")
            draws[-1].append([land.high_at, light(land.cliff_color), light(land.high_color)])
        box = None
        for joint in joints_in(game.workspace):
            if not (isinstance(joint, Rope) and joint.visible):
                continue
            start, end = anchors(joint)
            along = sub(end, start)
            if not math.hypot(*along):
                continue
            unit = normalize(along)
            side = normalize(cross(unit, (1, 0, 0) if abs(unit[0]) < 0.6 else (0, 0, 1)))
            other = cross(side, unit)
            thick = max(0.01, joint.thickness)
            points, width_of = [start, end], thick
            if isinstance(joint, Spring):
                points = [add(add(start, along, i / 48), tuple(
                    s * math.cos(i * math.pi / 4) + o * math.sin(i * math.pi / 4)
                    for s, o in zip(side, other)), thick * 2.2 * min(1, i / 3, (48 - i) / 3))
                    for i in range(49)]
                width_of = thick * 0.6
            box = self.mesh("box", lambda: list(_box()))
            for a, b in zip(points, points[1:]):
                piece = sub(b, a)
                length = math.hypot(*piece)
                if not length:
                    continue
                way = normalize(piece)
                across = normalize(cross(way, (1, 0, 0) if abs(way[0]) < 0.6 else (0, 0, 1)))
                turned = (across, way, cross(across, way))
                draw(box, self.placed(add(a, piece, 0.5), turned, (width_of, length, width_of)),
                     light(joint.color), axes=turned, size=(width_of, length, width_of))
        sparks = []
        for emitter, living in particles.live(game.workspace, False):
            for spark in living:
                size, colour, alpha = particles.look(emitter, spark)
                sparks.append([*(round(c, 3) for c in spark[:3]), size,
                               *(round(c, 3) for c in colour), round(alpha, 3),
                               int(emitter.glow)])
        lamps = sorted((n for n in game.workspace.descendants() if isinstance(n, PointLight)
                        and n.visible and n.enabled and n.brightness > 0 and n.angle > 0),
                       key=lambda n: math.dist(tuple(n.position), seen.centre) - n.range)[:LIGHTS]
        lights = [[*n.position, max(0.1, n.range),
                   *light(n.color, n.brightness),
                   -2.0 if n.angle >= 360 else math.cos(math.radians(n.angle / 2)),
                   *(-c for c in rotation_axes(n.rotation)[2])] for n in lamps]

        def above(body, lift):
            if not isinstance(body, Part):
                return None
            return seen.project(add(tuple(body.position), (0, 0, 1),
                                    body.size.z / 2 + 0.3 + lift))

        direction = normalize(tuple(sun.direction if sun else lighting.sun_direction))
        horizon = sky.horizon if sky else lighting.sky
        shadowed = sun.shadows if sun else lighting.shadows
        new = {name: self.meshes[name] for name in used - self.sent}
        self.sent |= used
        return {"camera": seen.matrix(), "eye": list(seen.eye), "forward": list(seen.forward),
                "right": list(seen.right), "up": list(seen.up), "tan": seen.tan,
                "sky": [light(sky.top if sky else lighting.sky), light(horizon)],
                "draw_sky": bool(sky), "clear": _colour(lighting.sky),
                "sun_view": sun_view(tuple(seen.centre), direction,
                                     max(30.0, seen.distance * 1.5)) if shadowed else None,
                "sun": list(direction),
                "sun_color": light(sun.color, max(0.0, sun.brightness)) if sun
                else light(lighting.sun_color),
                "ambient": light(sun.ambient if sun else lighting.ambient),
                "fog": [*light(fog.color), fog.start, max(0.1, fog.end - fog.start)] if fog
                else None,
                "lights": lights, "meshes": new, "draws": draws, "sparks": sparks,
                "tags": self.tags(game, above)}

    @staticmethod
    def land(land):
        """A terrain as triangles."""
        side, grid, size = land.side, land.grid(), land.cell_size or 1.0
        points = []
        for index, height in enumerate(grid):
            row, column = divmod(index, side)
            x, y = land.local(row, column)
            west, east = index - (column > 0), index + (column < side - 1)
            south, north = index - side * (row > 0), index + side * (row < side - 1)
            normal = normalize(((grid[west] - grid[east]) / (max(1, east - west) * size),
                                (grid[south] - grid[north])
                                / (max(1, (north - south) / side) * size), 1.0))
            points.append([round(v, 3) for v in (x, y, height, *normal)])
        out = []
        for row in range(side - 1):
            for a in range(row * side, row * side + side - 1):
                for corner in (a, a + 1, a + side + 1, a, a + side + 1, a + side):
                    out += points[corner]
        return out
