"""Draws the 3D world: parts lit by the sun and up to four point lights."""

import math
import time
from array import array
from pathlib import Path

import moderngl
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from pyengine.core import (Character, Fog, MeshPart, Part, PointLight, Rod, Rope, Sky, Spring, Sun,
                           Water)

from . import labels, particles
from .figure import limbs
from .gltf import load_mesh
from .shaders import (DEPTH_FRAGMENT, DEPTH_VERTEX, FRAGMENT, MATERIALS, SKY_FRAGMENT, SKY_VERTEX,
                      VERTEX, SHADOW_PIXELS, light, sun_view)
from .primitives import _box, _cylinder, _sphere, _wedge
from .ground import terrains
from .rigid import anchors, joints_in
from .math3d import View, add, cross, dot, normalize, rotation_axes, sub
from .render2d import free_unused, context
from .water import holds, pools

LIGHTS = 16  # lamps drawn at once, the nearest first
LAMP_SHADOWS, LAMP_PIXELS = 4, 384  # how many of them cast shadows, and how sharp
SAMPLES = 4  # smooths edges
PICTURE = 2048  # pixels; larger ones are made smaller
# OpenGL's "alpha to coverage" and "alpha to one": leaves and fences cut out of a picture.
CUT = 0x809E, 0x809F
# In the order of Part.material's choices; "land" is the ground of a Terrain.
# The editor's ground grid, and the outline around what is selected.
GRID_VERTEX = """#version 330
in vec2 position; uniform mat4 camera; uniform vec3 middle; uniform float span; out vec2 at;
void main() {
    at = position * span + middle.xy;
    gl_Position = camera * vec4(at, 0.0, 1.0);
}"""
GRID_FRAGMENT = """#version 330
in vec2 at; uniform vec3 middle; uniform float span; uniform float every; out vec4 result;
float lines(vec2 p, float wide) {
    vec2 near = (0.5 - abs(fract(p - 0.5) - 0.5)) / max(fwidth(p), 1e-5);
    return 1.0 - clamp(min(near.x, near.y) - wide, 0.0, 1.0);
}
void main() {
    vec2 axis = 1.0 - clamp(abs(at) / max(fwidth(at), 1e-5) - 0.6, 0.0, 1.0);
    vec2 cell = fwidth(at / every);  // fine lines stop where they would run together
    float fine = 0.10 * clamp(1.4 - 5.0 * max(cell.x, cell.y), 0.0, 1.0);
    float line = max(lines(at / every + 0.5, 0.0) * fine, lines(at / every / 4.0 + 0.5, 0.0) * 0.2 * clamp(1.5 - 2.0 * max(cell.x, cell.y), 0.0, 1.0));
    result = vec4(vec3(1.0), line);
    if (axis.y > 0.0) result = vec4(0.95, 0.30, 0.32, max(line, axis.y * 0.9));
    if (axis.x > 0.0) result = vec4(0.45, 0.78, 0.30, max(line, axis.x * 0.9));
    result.a *= 1.0 - smoothstep(0.15, 1.0, length(at - middle.xy) / span);
}"""
OUTLINE_VERTEX = """#version 330
in vec2 position; out vec2 at;
void main() { at = position * 0.5 + 0.5; gl_Position = vec4(position, 0.0, 1.0); }"""
OUTLINE_FRAGMENT = """#version 330
in vec2 at; uniform sampler2D mask; uniform vec2 pixel; out vec4 result;
void main() {
    float near = 0.0, far = 0.0;
    for (int i = 0; i < 16; i++) {
        vec2 way = vec2(cos(float(i) * 0.3927), sin(float(i) * 0.3927)) * pixel;
        near = max(near, texture(mask, at + way).r);
        far = max(far, texture(mask, at + way * 1.6).r);
    }
    result = vec4(1.0, 0.60, 0.10, max(near, far * 0.45) * (1.0 - texture(mask, at).r));
}"""


SPARK_VERTEX = """#version 330
in vec3 position; in vec4 color; uniform mat4 camera; out vec4 v_color;
void main() { gl_Position = camera * vec4(position, 1.0); v_color = color; }"""
SPARK_FRAGMENT = """#version 330
in vec4 v_color; out vec4 result;
void main() { result = v_color; }"""
def _lamp_view(eye, axis, sign, far):
    """What a lamp sees through one side of a cube around it."""
    near, wide = 0.1, 1.01  # a hair over a quarter turn, so that the sides overlap
    rows = [[0.0] * 3 for _ in range(4)]
    across, up = (a for a in range(3) if a != axis)
    rows[0][across] = rows[1][up] = 1 / wide
    deep = (far + near) / (far - near)
    rows[2][axis], rows[3][axis] = sign * deep, float(sign)
    last = [-sum(r * e for r, e in zip(row, eye)) for row in rows]
    last[2] -= 2 * far * near / (far - near)
    return [rows[r][c] for c in range(3) for r in range(4)] + last


class Renderer3D:
    def __init__(self, assets=None, log=print, still=False):
        self.still = still  # the editor shows particles without the game running
        self.textures = {}
        self.ctx = context()
        self.log = log
        self.assets = None
        self.models = {}  # file name -> [(vertex array, colour)]
        self.pictures = {}  # a model's vertex array -> (its own picture or None, cut out?)
        self.set_assets(assets)
        self.program = self.ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.sent = {}  # the last value of each setting of that program
        self.depth_program = self.ctx.program(vertex_shader=DEPTH_VERTEX,
                                              fragment_shader=DEPTH_FRAGMENT)
        self.meshes, self.casters = {}, {}  # casters: the same shapes, for the shadow pass
        self.buffers, self.lands = {}, {}
        for name, data in (("box", _box), ("sphere", _sphere), ("cylinder", _cylinder),
                           ("wedge", _wedge)):
            self.meshes[name] = self._mesh(data())
        self.shadow_map = self.ctx.depth_texture((SHADOW_PIXELS, SHADOW_PIXELS))
        self.shadow_map.compare_func = "<="
        self.shadow_map.filter = moderngl.LINEAR, moderngl.LINEAR
        self.shadow_map.repeat_x = self.shadow_map.repeat_y = False
        self.shadow_target = self.ctx.framebuffer(depth_attachment=self.shadow_map)
        # Six views for each lamp with shadows, side by side.
        self.lamp_map = self.ctx.depth_texture((LAMP_PIXELS * 6, LAMP_PIXELS * LAMP_SHADOWS))
        self.lamp_map.compare_func = "<="
        self.lamp_map.filter = moderngl.LINEAR, moderngl.LINEAR
        self.lamp_target = self.ctx.framebuffer(depth_attachment=self.lamp_map)
        self.lamp_rows, self.lamp_seen = {}, {}  # lamp -> its row; row -> what is drawn there
        self.spark_program = self.ctx.program(vertex_shader=SPARK_VERTEX,
                                              fragment_shader=SPARK_FRAGMENT)
        self.spark_buffer = self.ctx.buffer(reserve=4096, dynamic=True)
        self.sparks = self.ctx.vertex_array(
            self.spark_program, [(self.spark_buffer, "3f 4f", "position", "color")])
        self.sky_program = self.ctx.program(vertex_shader=SKY_VERTEX,
                                            fragment_shader=SKY_FRAGMENT)
        # One triangle that covers the screen, and a square for the ground.
        self.screen = self.ctx.buffer(array("f", [-1, -1, 3, -1, -1, 3]))
        self.square = self.ctx.buffer(array("f", [-1, -1, 1, -1, -1, 1, 1, 1]))
        self.sky_mesh = self._cover(self.sky_program, self.screen)
        self.extras = {}  # what only the editor draws: name -> (program, vertex array)
        self.indices = {}  # grid points along a terrain's side -> which ones make triangles
        self.drawn = self.target = self.mask = None

    def _cover(self, program, buffer):
        return self.ctx.vertex_array(program, [(buffer, "2f", "position")])

    def _extra(self, name, vertex, fragment, buffer):
        if name not in self.extras:
            program = self.ctx.program(vertex_shader=vertex, fragment_shader=fragment)
            self.extras[name] = program, self._cover(program, buffer)
        return self.extras[name]

    def set_assets(self, assets):
        assets = Path(assets).resolve() if assets else None
        if assets != self.assets:
            self.assets = assets
            for mesh in [mesh for parts in self.models.values() for mesh, _ in parts]:
                for held in (self.buffers, self.casters, self.pictures):
                    held.pop(mesh, None)
            self.models.clear()
            self.textures.clear()

    def _mesh(self, data, order=None, mapped=False):
        """order: a buffer of which points make the triangles; without it, they just follow.
        mapped: each point also says which spot of a picture it shows."""
        buffer = self.ctx.buffer(data)
        layout = (buffer, "3f 3f 2f", "position", "normal", "spot") if mapped else \
            (buffer, "3f 3f", "position", "normal")
        mesh = self.ctx.vertex_array(self.program, [layout], order)
        self.buffers[mesh] = buffer
        self.casters[mesh] = self.ctx.vertex_array(
            self.depth_program, [(buffer, "3f 20x" if mapped else "3f 12x", "position")], order)
        return mesh

    def _image(self, name):
        if name not in self.textures:
            image = QImage()
            if self.assets is not None:
                path = (self.assets / name).resolve()
                if path.is_relative_to(self.assets):
                    image.load(str(path))
            if image.isNull():
                self.log(f"Error: cannot load texture {name!r} from the assets folder")
                self.textures[name] = self.ctx.texture((1, 1), 4, bytes([255, 0, 255, 255]))
            else:
                self.textures[name] = self._texture(image)
        return self.textures[name]

    def _texture(self, image, clear=True):
        """clear: keep what is see-through."""
        if max(image.width(), image.height()) > PICTURE:  # a few of those would fill the memory
            image = image.scaled(PICTURE, PICTURE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        image = image.convertToFormat(QImage.Format_RGBA8888 if clear else QImage.Format_RGBX8888)
        image = image.flipped(Qt.Orientation.Vertical)
        texture = self.ctx.texture(image.size().toTuple(), 4, bytes(image.constBits()))
        texture.build_mipmaps()
        texture.anisotropy = min(8.0, self.ctx.max_anisotropy)  # sharp at low angles
        return texture

    def _model(self, name):
        if name not in self.models:
            parts = []
            try:
                if self.assets is None:
                    raise ValueError("save the project first")
                made = {}  # pieces often share a picture
                for data, colour, looks in load_mesh(self.assets, name)[0]:
                    mesh, picture = self._mesh(data, mapped=True), None
                    if looks:
                        key = id(looks[0]), looks[1]
                        if key not in made:
                            image = QImage.fromData(looks[0])
                            made[key] = None if image.isNull() else self._texture(image, looks[1])
                        picture = made[key]
                    self.pictures[mesh] = picture, bool(looks and looks[1])
                    parts.append((mesh, colour))
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                self.log(f"Error: cannot load model {name!r}: {error}")
            self.models[name] = parts
        return self.models[name]

    def _resize(self, width, height):
        if self.target is not None and self.target.size == (width, height):
            return
        for old in filter(None, (self.drawn, self.target, self.mask)):
            for attachment in (*old.color_attachments, old.depth_attachment):
                if attachment is not None:
                    attachment.release()
            old.release()
        free_unused(self.ctx)
        size, samples = (width, height), min(SAMPLES, self.ctx.max_samples)
        self.drawn = self.ctx.framebuffer(self.ctx.renderbuffer(size, 4, samples=samples),
                                          self.ctx.depth_renderbuffer(size, samples=samples))
        self.target = self.ctx.framebuffer(self.ctx.renderbuffer(size, 4))
        self.mask = None

    def _set(self, name, value):
        if self.sent.get(name) == value and type(self.sent.get(name)) is type(value):
            return  # telling the graphics card again costs more than checking
        self.sent[name] = value
        member = self.program.get(name, None)
        if member is not None:
            member.value = value

    def render(self, game, view, ratio=1.0, picked=(), grid=0.0):
        """Draw the world as a QImage. For the editor: picked things get an outline, and the
        ground shows a grid with lines this far apart."""
        self._resize(view.width, view.height)
        self.drawn.use()
        lighting = game.lighting

        def effect(kind):
            return next((n for n in lighting.children if type(n) is kind and n.enabled), None)

        sky, sun, fog = effect(Sky), effect(Sun), effect(Fog)
        sunlight = light(sun.color, max(0.0, sun.brightness)) if sun else light(lighting.sun_color)
        direction = tuple(sun.direction if sun else lighting.sun_direction)
        length = math.hypot(*direction) or 1.0
        shining = tuple(d / length for d in direction)
        waters = pools(game.workspace)
        under = next((w for w in waters if holds(w, view.eye)), None)
        if waters:
            self._set("moment", 0.0 if self.still else time.perf_counter() % 3600)
        back = lighting.sky if under is None else under.color
        self.drawn.clear(*(c / 255 for c in back), 1.0, depth=1.0)
        if sky and under is None:
            self.ctx.enable_only(moderngl.NOTHING)
            wide = view.tan * view.width / view.height
            for name, value in (("sky_top", light(sky.top)), ("sky_horizon", light(sky.horizon)),
                                ("right", tuple(c * wide for c in view.right)),
                                ("up", tuple(c * view.tan for c in view.up)),
                                ("forward", tuple(view.forward)), ("sun", shining),
                                ("sun_color", sunlight if sun else (0, 0, 0))):
                self.sky_program[name].value = value
            self.sky_mesh.render()
        self.ctx.enable_only(moderngl.DEPTH_TEST)
        self._set("eye", tuple(view.eye))
        self._set("sky_top", light(sky.top if sky else lighting.sky))
        self._set("sky_horizon", light(sky.horizon if sky else lighting.sky))
        haze = under or fog
        self._set("fog_color", light(haze.color) if haze else (0, 0, 0))
        self._set("fog", (-4.0, 44.0) if under else
                  (fog.start, max(0.1, fog.end - fog.start)) if fog else (0.0, 0.0))
        self.program["camera"].write(array("f", view.matrix()).tobytes())
        self._set("ambient", light(sun.ambient if sun else lighting.ambient))
        self._set("sun_color", sunlight)
        self._set("sun", shining)

        nodes = list(game.workspace.descendants())
        lamps = sorted((n for n in nodes if isinstance(n, PointLight) and n.visible and n.enabled
                        and n.brightness > 0 and n.angle > 0), key=lambda n: math.dist(
                            tuple(n.position), view.centre) - n.range)[:LIGHTS]
        casting = [n for n in lamps if n.shadows][:LAMP_SHADOWS]
        self.lamp_rows = {n: row for n, row in self.lamp_rows.items() if n in casting}
        for lamp in casting:  # one that had a row keeps it
            if lamp not in self.lamp_rows:
                self.lamp_rows[lamp] = min(set(range(LAMP_SHADOWS)) - {*self.lamp_rows.values()})
        spare = [(0.0, 0.0, 0.0, 0.0)] * (LIGHTS - len(lamps))
        self._set("lights", len(lamps))
        self._set("light_place", [(*n.position, max(0.1, n.range)) for n in lamps] + spare)
        self._set("light_color", [(*light(n.color, n.brightness), -2.0 if n.angle >= 360 else
                                   math.cos(math.radians(n.angle / 2))) for n in lamps] + spare)
        self._set("light_aim", [(*(-c for c in rotation_axes(n.rotation)[2]), float(
            self.lamp_rows.get(n, -1))) for n in lamps] + spare)

        parts = [p for p in nodes
                 if isinstance(p, Part) and p.visible and p.transparency < 1
                 and p is not view.hidden]
        figures = {p: limbs(p, self.still) for p in parts if isinstance(p, Character)}
        if figures:  # each is drawn as several boxes
            parts = [box for p in parts for box in figures.get(p, (p,))]
        solid = [p for p in parts if p.transparency <= 0 and p.material not in ("glass", "water")]
        # See-through parts go last, farthest first, so the ones behind show through.
        glass = sorted((p for p in parts if p.transparency > 0 or p.material in ("glass", "water")),
                       key=lambda p: -math.dist(view.eye, tuple(p.position)))

        def place(part):
            key = part.position, part.rotation, part.size
            cached = getattr(part, "_placed", None)
            if cached is not None and cached[0] == key:
                return cached[1]
            axes = rotation_axes(part.rotation)
            model = []
            for axis, extent in zip(axes, part.size):
                model += [axis[0] * extent, axis[1] * extent, axis[2] * extent, 0]
            part._placed = key, (axes, array("f", model + [*part.position, 1]).tobytes())
            return part._placed[1]

        lands = [(land, self._land(land)) for land in terrains(game.workspace)]

        def shape(part):
            found = self._model(part.mesh) if isinstance(part, MeshPart) and part.mesh else None
            return found or [(self.meshes[part.shape], (1, 1, 1))]  # no model: the plain shape

        clear = set(glass)
        placed = {part: place(part) for part in parts}
        seen = self._in_view(parts, view.matrix())
        shadowed = (sun.shadows if sun else lighting.shadows) and bool(parts or lands)
        if shadowed:
            matrix = sun_view(tuple(view.centre), direction, max(30.0, view.distance * 1.5))
            lit = self._in_view(parts, matrix)
            matrix = array("f", matrix).tobytes()
            self.shadow_target.use()
            self.ctx.clear(depth=1.0)
            self.depth_program["camera"].write(matrix)
            for part in parts:
                if part in lit and part.casts_shadow and part.material not in ("neon", "glass", "water") and part.transparency < 0.5:
                    self.depth_program["model"].write(placed[part][1])
                    for mesh, _ in shape(part):
                        self.casters[mesh].render()
            for land, mesh in lands:
                self.depth_program["model"].write(self._at(land))
                self.casters[mesh].render()
            self.drawn.use()
            self.program["sun_view"].write(matrix)
        if casting:
            self._lamp_shadows(casting, [p for p in parts if p.transparency < 0.5 and p.casts_shadow
                                         and p.material not in ("neon", "glass", "water")],
                               lands, placed, shape)
            self.drawn.use()
        self.lamp_map.use(2)
        self._set("lamp_map", 2)
        self.shadow_map.use(1)
        self._set("shadowed", shadowed)
        self._set("shadow_map", 1)
        self._set("picture", 0)

        for land, mesh in lands:
            self.program["model"].write(self._at(land))
            self.program["turn"].write(array("f", [1, 0, 0, 0, 1, 0, 0, 0, 1]).tobytes())
            for name, value in (("textured", False), ("material", MATERIALS["land"]),
                                ("alpha", 1.0), ("extent", (1.0, 1.0, 1.0)),
                                ("color", light(land.color)), ("high_at", land.high_at),
                                ("cliff_color", light(land.cliff_color)),
                                ("high_color", light(land.high_color))):
                self._set(name, value)
            mesh.render()

        lined = not grid
        for part in solid + glass + [None]:
            if not lined and (part is None or glass and part is glass[0]):
                self._grid(view, grid)
                lined = True
            if part is None:
                break
            if part not in seen and not (glass and part is glass[0]):
                continue
            if glass and part is glass[0]:
                self.ctx.enable(moderngl.BLEND)
                self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                                       moderngl.ONE, moderngl.ONE)
                self.ctx.depth_func = "<="
            self._set("alpha", 1.0 - max(0.0, part.transparency))
            self._set("material", MATERIALS[part.material])
            axes, model = placed[part]
            self.program["model"].write(model)
            self._set("extent", tuple(part.size))
            chosen = self._image(part.texture) if part.texture else None
            self._set("tile", max(0.0, part.texture_size))
            self.program["turn"].write(array("f", [c for axis in axes for c in axis]).tobytes())
            tint = light(part.color)
            meshes = shape(part)
            if glass and part in clear:
                # Note its nearest surface first (leaving colours alone), so its own far side
                # is not blended too.
                self.ctx.blend_func = moderngl.ZERO, moderngl.ONE
                for mesh, _ in meshes:
                    mesh.render()
                self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                                       moderngl.ONE, moderngl.ONE)
            for mesh, colour in meshes:
                picture, cut = self.pictures.get(mesh, (None, False))
                picture = chosen or picture
                if picture:
                    picture.use(0)
                self._set("textured", picture is not None)
                self._set("mapped", mesh in self.pictures)
                self._set("color", tuple(a * b for a, b in zip(tint, colour)))
                for flag in CUT if cut else ():
                    self.ctx.enable_direct(flag)
                mesh.render()
                for flag in CUT if cut else ():
                    self.ctx.disable_direct(flag)
        self.ctx.depth_func = "<"
        self._ropes(game.workspace)
        self._particles(game.workspace, view)
        self.ctx.copy_framebuffer(self.target, self.drawn)
        if picked:
            self._outline(view, [(placed[p][1], [m for m, _ in shape(p)]) if p in placed
                                 else (place(p)[1], [m for m, _ in shape(p)])
                                 for whole in picked if isinstance(whole, Part)
                                 for p in figures.get(whole, (whole,))]
                          + [(self._at(land), [mesh]) for land, mesh in lands if land in picked],
                          ratio)
        pixels = self.target.read(components=4)
        image = QImage(pixels, view.width, view.height, view.width * 4, QImage.Format_RGBA8888)
        image = image.flipped(Qt.Orientation.Vertical)

        def above(tag):
            body = tag.parent
            if not isinstance(body, Part):
                return None
            far = getattr(tag, "max_distance", 0.0)
            if far > 0 and math.dist(view.eye, tuple(body.position)) > far:
                return None
            return view.project(add(tuple(body.position), (0, 0, 1), body.size.z / 2 + 0.3 + getattr(tag, "height", 0.0)))

        return labels.draw(image, game.workspace, above, ratio)

    @staticmethod
    def _in_view(parts, m):
        """The parts that may be on screen: each one's surrounding ball against the edges."""
        rows = [[m[column * 4 + row] for column in range(4)] for row in range(4)]
        edges = []
        for row in rows[:2]:  # left and right, then bottom and top
            for sign in (1, -1):
                a, b, c, d = (w + sign * v for w, v in zip(rows[3], row))
                size = math.sqrt(a * a + b * b + c * c) or 1.0
                edges.append((a / size, b / size, c / size, d / size))
        found = set()
        for part in parts:
            (x, y, z), (w, h, t) = part.position, part.size
            reach = -0.5 * math.sqrt(w * w + h * h + t * t) - 0.01
            for a, b, c, d in edges:
                if a * x + b * y + c * z + d < reach:
                    break
            else:
                found.add(part)
        return found

    @staticmethod
    def _at(node):
        x, y, z = node.position
        return array("f", [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]).tobytes()

    def _land(self, land):
        """A terrain's mesh, rebuilt only when its heights change."""
        key = land.heights, land.side, land.cell_size
        cached = self.lands.get(land)
        if cached and cached[0] == key:
            return cached[1]
        if cached:
            mesh = cached[1]
            for old in (self.casters.pop(mesh), self.buffers.pop(mesh), mesh):
                old.release()
        side, grid = land.side, land.grid()
        data, last = array("f"), side - 1
        for index, height in enumerate(grid):
            row, column = divmod(index, side)
            x, y = land.local(row, column)
            # Which way the ground slopes, from the points on either side of this one.
            west, east = index - (column > 0), index + (column < last)
            south, north = index - side * (row > 0), index + side * (row < last)
            size = land.cell_size or 1.0
            data.extend((x, y, height, *normalize((
                (grid[west] - grid[east]) / ((east - west) * size),
                (grid[south] - grid[north]) / ((north - south) / side * size), 1.0))))
        if side not in self.indices:
            order = array("i")
            for row in range(last):
                for a in range(row * side, row * side + last):
                    order.extend((a, a + 1, a + side + 1, a, a + side + 1, a + side))
            self.indices[side] = self.ctx.buffer(order)
        mesh = self._mesh(data, self.indices[side])
        self.lands[land] = (key, mesh)
        return mesh

    def _lamp_shadows(self, lamps, parts, lands, placed, shape):
        """Six pictures around each lamp of how far away things are. Most lamps and most things
        stand still, so a lamp is only drawn again when something near it has changed."""
        self.lamp_target.use()
        for lamp in lamps:
            row = self.lamp_rows[lamp]
            eye, far = tuple(lamp.position), max(0.2, lamp.range)
            # What the lamp is inside of, such as its bulb, does not hold its light back.
            near = [p for p in parts if math.dist(eye, tuple(p.position))
                    < far + math.hypot(*p.size) / 2 and not all(
                        abs(dot(sub(eye, tuple(p.position)), axis)) < extent / 2
                        for axis, extent in zip(placed[p][0], p.size))]
            now = (eye, far, [(placed[p], p.shape, getattr(p, "mesh", "")) for p in near],
                   [(tuple(land.position), mesh) for land, mesh in lands])
            if self.lamp_seen.get(row) == now:
                continue
            self.lamp_seen[row] = now
            self.lamp_target.clear(depth=1.0, viewport=(0, row * LAMP_PIXELS, LAMP_PIXELS * 6,
                                                        LAMP_PIXELS))
            for side in range(6):
                matrix = _lamp_view(eye, side // 2, 1 - side % 2 * 2, far)
                self.lamp_target.viewport = (side * LAMP_PIXELS, row * LAMP_PIXELS,
                                             LAMP_PIXELS, LAMP_PIXELS)
                self.depth_program["camera"].write(array("f", matrix).tobytes())
                for part in self._in_view(near, matrix):
                    self.depth_program["model"].write(placed[part][1])
                    for mesh, _ in shape(part):
                        self.casters[mesh].render()
                for land, mesh in lands:
                    self.depth_program["model"].write(self._at(land))
                    self.casters[mesh].render()

    def _grid(self, view, every):
        """Lines on the ground, fading into the distance."""
        program, square = self._extra("grid", GRID_VERTEX, GRID_FRAGMENT, self.square)
        program["camera"].write(array("f", view.matrix()).tobytes())
        program["middle"].value = tuple(view.centre)
        program["span"].value = max(60.0, view.distance * 6)
        program["every"].value = every
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                               moderngl.ONE, moderngl.ONE)
        self.ctx.depth_func = "<="
        self.ctx.polygon_offset = -2.0, -2.0  # win from a floor at the same height
        self.drawn.depth_mask = False
        square.render(moderngl.TRIANGLE_STRIP)
        self.drawn.depth_mask = True
        self.ctx.polygon_offset = 0.0, 0.0
        self.ctx.depth_func = "<"
        self.ctx.disable(moderngl.BLEND)

    def _outline(self, view, things, ratio):
        """A line around things: [(model matrix, meshes)]."""
        size = self.target.size
        if self.mask is None:
            texture = self.ctx.texture(size, 1)
            texture.repeat_x = texture.repeat_y = False
            self.mask = self.ctx.framebuffer(texture)
        self.mask.use()
        self.mask.clear()
        self.ctx.enable_only(moderngl.NOTHING)
        self.depth_program["camera"].write(array("f", view.matrix()).tobytes())
        for model, meshes in things:
            self.depth_program["model"].write(model)
            for mesh in meshes:
                self.casters[mesh].render()
        self.target.use()
        program, screen = self._extra("outline", OUTLINE_VERTEX, OUTLINE_FRAGMENT, self.screen)
        program["pixel"].value = tuple(1.6 * ratio / side for side in size)
        self.mask.color_attachments[0].use(0)
        self.ctx.enable_only(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                               moderngl.ONE, moderngl.ONE)
        screen.render()

    def _ropes(self, workspace):
        """Ropes, rods and springs as thin bars between what they hold."""
        ropes = [j for j in joints_in(workspace) if isinstance(j, Rope) and j.visible]
        for joint in ropes:
            start, end = anchors(joint)
            along = sub(end, start)
            length = math.hypot(*along)
            if not length:
                continue
            unit = normalize(along)
            side = normalize(cross(unit, (1, 0, 0) if abs(unit[0]) < 0.6 else (0, 0, 1)))
            other = cross(side, unit)
            thick = max(0.01, joint.thickness)
            if isinstance(joint, Spring):
                around = [add(add(start, along, i / 48), tuple(
                    s * math.cos(i * math.pi / 4) + o * math.sin(i * math.pi / 4)
                    for s, o in zip(side, other)), thick * 2.2 * min(1, i / 3, (48 - i) / 3))
                    for i in range(49)]
                for a, b in zip(around, around[1:]):
                    self._bar(a, b, thick * 0.6, joint.color)
            else:
                self._bar(start, end, thick, joint.color)

    def _bar(self, start, end, thick, color):
        along = sub(end, start)
        length = math.hypot(*along)
        if length:
            unit = normalize(along)
            side = normalize(cross(unit, (1, 0, 0) if abs(unit[0]) < 0.6 else (0, 0, 1)))
            other = cross(side, unit)
            model = []
            for axis, scale in ((side, thick), (unit, length), (other, thick)):
                model += [c * scale for c in axis] + [0]
            middle = add(start, along, 0.5)
            self.program["model"].write(array("f", model + [*middle, 1]).tobytes())
            self.program["turn"].write(array("f", [*side, *unit, *other]).tobytes())
            self._set("extent", (thick, length, thick))
            self._set("textured", False)
            self._set("material", 0)
            self._set("alpha", 1.0)
            self._set("color", light(color))
            self.meshes["box"].render()

    def _particles(self, workspace, view):
        groups = list(particles.live(workspace, self.still))
        if not groups:
            return
        self.spark_program["camera"].write(array("f", view.matrix()).tobytes())
        self.ctx.enable(moderngl.BLEND)
        self.target.depth_mask = False  # behind walls they hide; they do not hide each other
        for emitter, sparks in groups:
            data = array("f")
            for spark in sorted(sparks, key=lambda p: -dot(sub(p[:3], view.eye), view.forward)):
                size, color, alpha = particles.look(emitter, spark)
                right = tuple(c * size / 2 for c in view.right)
                up = tuple(c * size / 2 for c in view.up)
                corners = [add(add(tuple(spark[:3]), right, x), up, y)
                           for x, y in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))]
                for corner in corners:
                    data.extend((*corner, *color, alpha))
            self.ctx.blend_func = (moderngl.SRC_ALPHA,
                                   moderngl.ONE if emitter.glow else moderngl.ONE_MINUS_SRC_ALPHA,
                                   moderngl.ONE, moderngl.ONE)
            self.spark_buffer.orphan(len(data) * 4)
            self.spark_buffer.write(data)
            self.sparks.render(moderngl.TRIANGLES, vertices=len(data) // 7)
        self.target.depth_mask = True
