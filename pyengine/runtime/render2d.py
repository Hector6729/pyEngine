"""Draws the 2D world with ModernGL into an image that Qt then displays."""

import math
from array import array
from pathlib import Path

import moderngl
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from pyengine.core import Sprite, TileMap, Vector2

from . import labels, particles

VERTEX = """#version 330
in vec2 position; in vec2 uv; in vec4 color;
uniform vec2 centre; uniform vec2 extent;
out vec2 v_uv; out vec4 v_color;
void main() {
    gl_Position = vec4((position - centre) / extent, 0.0, 1.0);
    v_uv = uv; v_color = color;
}"""
FRAGMENT = """#version 330
in vec2 v_uv; in vec4 v_color;
uniform sampler2D image;
out vec4 result;
void main() { result = texture(image, v_uv) * v_color; }"""

_context = None


def context():
    """One OpenGL context for the whole program."""
    global _context
    if _context is None:
        try:
            _context = moderngl.create_standalone_context(require=330)
        except Exception:  # Linux without a display
            _context = moderngl.create_standalone_context(require=330, backend="egl")
        # Pictures and shapes nobody uses any more wait for free_unused(), called between frames.
        _context.gc_mode = "context_gc"
    return _context


def free_unused(ctx):
    """Like ctx.gc(), which fails on things that were already released by hand."""
    while ctx.objects:
        unused = ctx.objects.popleft()
        if hasattr(unused, "release"):
            unused.release()


class _Tile:
    """A run of tiles, shaped like a sprite so that it can be drawn like one."""

    rotation, flip_x = 0.0, False

    def __init__(self, tiles, kind, column, row, length):
        size = tiles.tile_size
        self.transparency = tiles.transparency
        self.z_index, self.color, self.image = tiles.z_index, kind.color, kind.image
        self.size = Vector2(length * size, size)
        self.position = Vector2(tiles.position.x + (column + length / 2) * size,
                                tiles.position.y - (row + 0.5) * size)


def drawables(root):
    found = []
    for node in root.descendants():
        if isinstance(node, Sprite) and node.visible:
            found.append(node)
        elif isinstance(node, TileMap) and node.visible:
            for kind, column, row, length in node.runs():
                if kind.image:  # each tile gets the whole picture
                    found += [_Tile(node, kind, column + i, row, 1) for i in range(length)]
                else:
                    found.append(_Tile(node, kind, column, row, length))
    return sorted(found, key=lambda s: s.z_index)


def sprites_in_order(root):
    found = [n for n in root.descendants() if isinstance(n, Sprite) and n.visible]
    return sorted(found, key=lambda s: s.z_index)


class Renderer2D:
    def __init__(self, assets=None, log=print, still=False):
        self.still = still  # the editor shows particles without the game running
        self.ctx = context()
        self.assets = Path(assets).resolve() if assets else None
        self.log = log
        self.program = self.ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.white = self.ctx.texture((1, 1), 4, bytes([255] * 4))
        self.textures = {}
        self.buffer = self.ctx.buffer(reserve=4096, dynamic=True)
        self.array = self.ctx.vertex_array(
            self.program, [(self.buffer, "2f 2f 4f", "position", "uv", "color")])
        self.target = None

    def _texture(self, name):
        if not name:
            return self.white
        if name not in self.textures:
            image = QImage()
            if self.assets is not None:
                path = (self.assets / name).resolve()
                if path.is_relative_to(self.assets):
                    image.load(str(path))
            if image.isNull():
                self.log(f"Error: cannot load image {name!r} from the assets folder")
                self.textures[name] = self.ctx.texture((1, 1), 4, bytes([255, 0, 255, 255]))
            else:
                image = image.convertToFormat(QImage.Format_RGBA8888).flipped(Qt.Orientation.Vertical)
                texture = self.ctx.texture((image.width(), image.height()), 4,
                                           bytes(image.constBits()))
                texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
                self.textures[name] = texture
        return self.textures[name]

    @staticmethod
    def _quad(data, sprite):
        x, y = sprite.position
        half_w, half_h = sprite.size.x / 2, sprite.size.y / 2
        cos, sin = math.cos(math.radians(sprite.rotation)), math.sin(math.radians(sprite.rotation))
        alpha = 1.0 - max(0.0, min(1.0, getattr(sprite, "transparency", 0.0)))
        # An image keeps its own colours; a plain sprite is filled with its colour.
        r, g, b = (1, 1, 1) if sprite.image and not getattr(sprite, "tint", False) else (c / 255 for c in sprite.color)
        left, right = (1, 0) if sprite.flip_x else (0, 1)
        low, high = (1, 0) if getattr(sprite, "flip_y", False) else (0, 1)
        corners = [(-half_w, -half_h, left, low), (half_w, -half_h, right, low),
                   (half_w, half_h, right, high), (-half_w, half_h, left, high)]
        for index in (0, 1, 2, 0, 2, 3):
            dx, dy, u, v = corners[index]
            data.extend((x + dx * cos - dy * sin, y + dx * sin + dy * cos, u, v, r, g, b, alpha))

    def render(self, workspace, width, height, centre, zoom, ratio=1.0):
        """Return a QImage of the world as seen from `centre`."""
        width, height = max(1, width), max(1, height)
        if self.target is None or self.target.size != (width, height):
            if self.target is not None:
                for attachment in self.target.color_attachments:
                    attachment.release()
                self.target.release()
            free_unused(self.ctx)
            self.target = self.ctx.simple_framebuffer((width, height), components=4)
        self.target.use()
        self.ctx.enable(moderngl.BLEND)
        # Keep the picture itself opaque where see-through sprites are drawn.
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
                               moderngl.ONE, moderngl.ONE)
        r, g, b = (c / 255 for c in workspace.background)
        self.target.clear(r, g, b, 1)
        zoom = max(0.01, zoom)
        self.program["centre"].value = tuple(centre)
        self.program["extent"].value = (width / 2 / zoom, height / 2 / zoom)
        batches = []  # neighbouring sprites with the same image are drawn together
        for sprite in drawables(workspace):
            texture = self._texture(sprite.image)
            if not batches or batches[-1][0] is not texture:
                batches.append((texture, array("f")))
            self._quad(batches[-1][1], sprite)
        for texture, data in batches:
            self.buffer.orphan(len(data) * 4)
            self.buffer.write(data)
            texture.use()
            self.array.render(moderngl.TRIANGLES, vertices=len(data) // 8)
        self._particles(workspace)
        pixels = self.target.read(components=4)
        image = QImage(pixels, width, height, width * 4, QImage.Format_RGBA8888).flipped(
            Qt.Orientation.Vertical)

        def above(tag):
            body = tag.parent
            if not isinstance(body, Sprite):
                return None
            return (width / 2 + (body.position.x - centre.x) * zoom,
                    height / 2 - (body.position.y + body.size.y / 2 + getattr(tag, "height", 0.0) - centre.y) * zoom)

        return labels.draw(image, workspace, above, ratio)

    def _particles(self, workspace):
        for emitter, sparks in particles.live(workspace, self.still):
            data = array("f")
            for spark in sparks:
                size, (r, g, b), alpha = particles.look(emitter, spark)
                half, x, y = size / 2, spark[0], spark[1]
                for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)):
                    data.extend((x + dx * half, y + dy * half, 0, 0, r, g, b, alpha))
            self.ctx.blend_func = (moderngl.SRC_ALPHA,
                                   moderngl.ONE if emitter.glow else moderngl.ONE_MINUS_SRC_ALPHA,
                                   moderngl.ONE, moderngl.ONE)
            self.white.use()
            self.buffer.orphan(len(data) * 4)
            self.buffer.write(data)
            self.array.render(moderngl.TRIANGLES, vertices=len(data) // 8)
