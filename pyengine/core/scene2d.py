"""The 2D world: data only. Units are pixels and y points up. Positions are world positions."""

from .instance import Instance
from .property import Property
from .signal import Event
from .types import Color, Vector2


class Node2D(Instance):
    position = Property(Vector2, Vector2())
    rotation = Property(float, 0.0)  # degrees, anticlockwise
    visible = Property(bool, True)
    z_index = Property(int, 0)


class Sprite(Node2D):
    size = Property(Vector2, Vector2(40, 40))
    color = Property(Color, Color(163, 162, 165))
    image = Property(str, "")  # a file name inside the project's assets folder
    flip_x = Property(bool, False)
    flip_y = Property(bool, False)
    tint = Property(bool, False)  # colours its image, too
    transparency = Property(float, 0.0)  # 0 solid to 1 invisible
    physics = Property(str, "none", choices=("none", "static", "dynamic", "kinematic"))
    can_collide = Property(bool, True)  # False: passes through, but still reports touches
    velocity = Property(Vector2, Vector2())
    friction = Property(float, 0.7)
    bounce = Property(float, 0.0)
    gravity = Property(float, 1.0)  # share of the world's: 0 floats, 0.5 falls slowly
    fixed_rotation = Property(bool, True)
    touched = Event()

    @property
    def grounded(self):
        """True when standing on something. Set by the physics step."""
        if self._remote:
            return abs(self.velocity.y) < 1
        return getattr(self, "_grounded", False)


class TileType(Instance):
    """One kind of tile. Put these inside a TileMap."""

    symbol = Property(str, "#")  # the character used for it in TileMap.tiles
    color = Property(Color, Color(90, 160, 90))
    image = Property(str, "")
    solid = Property(bool, True)


class TileMap(Node2D):
    """A grid of tiles. position is its top-left corner; each line of tiles is one row."""

    tile_size = Property(int, 32)
    tiles = Property(str, "")
    transparency = Property(float, 0.0)  # 0 solid to 1 invisible
    touched = Event()

    def tile_types(self):
        return [c for c in self.children if isinstance(c, TileType)]

    def runs(self):
        """(tile type, first column, row, length) for each unbroken stretch of one tile."""
        types = {t.symbol: t for t in self.tile_types() if len(t.symbol) == 1}
        for row, line in enumerate(self.tiles.split("\n")):
            column = 0
            while column < len(line):
                end = column + 1
                while end < len(line) and line[end] == line[column]:
                    end += 1
                if line[column] in types:
                    yield types[line[column]], column, row, end - column
                column = end

    def with_tile(self, column, row, symbol):
        """The tiles text with one cell changed."""
        lines = self.tiles.split("\n")
        lines += [""] * (row + 1 - len(lines))
        line = lines[row].ljust(column + 1, ".")
        lines[row] = line[:column] + symbol + line[column + 1:]
        return "\n".join(lines)


class Camera2D(Node2D):
    target = Property(Instance)  # follow this object; otherwise stay at position
    zoom = Property(float, 1.0)
    offset = Property(Vector2, Vector2())  # looks this far beside the target
    smoothing = Property(float, 0.0)  # seconds it takes to catch up; 0 never lags

    @property
    def centre(self):
        return (self.target.position if isinstance(self.target, Node2D) else self.position) \
            + self.offset
