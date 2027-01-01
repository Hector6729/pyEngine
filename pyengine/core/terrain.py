"""A landscape: a square grid of heights, sculpted in the editor or generated."""

import math
import random

from .property import Property
from .scene3d import Node3D
from .types import Color


class _Heights(Property):
    def check(self, value):
        value = super().check(value)
        try:
            fine = all(map(math.isfinite, map(float, value.split())))
        except ValueError:
            fine = False
        if not fine:
            raise ValueError("heights are numbers with spaces between them")
        return value


class Terrain(Node3D):
    """position is the middle of the ground at height zero. rotation is not used."""

    cells = Property(int, 32)  # squares along each side
    cell_size = Property(float, 3.0)
    heights = _Heights(str, "")  # (cells+1)^2 numbers, row by row; empty is flat
    color = Property(Color, Color(96, 160, 80))
    cliff_color = Property(Color, Color(130, 120, 105))  # steep slopes
    high_color = Property(Color, Color(240, 240, 245))
    high_at = Property(float, 14.0)  # high_color starts at this height

    @property
    def side(self):
        """Grid points along each side."""
        return max(1, min(128, self.cells)) + 1

    def grid(self):
        """The heights as a list, side * side long."""
        key = (self.heights, self.side)
        cached = getattr(self, "_grid", None)
        if cached is None or cached[0] != key:
            count = self.side ** 2
            values = [float(v) for v in self.heights.split()] if self.heights else []
            cached = self._grid = (key, (values + [0.0] * count)[:count])
        return cached[1]

    def _store(self, values):
        self.heights = " ".join(f"{round(v, 2):g}" for v in values)

    def local(self, row, column):
        """(x, y) of a grid point, relative to the middle."""
        half = (self.side - 1) * self.cell_size / 2
        return column * self.cell_size - half, row * self.cell_size - half

    def height_at(self, x, y):
        """World height (z) of the ground at world x, y, or None beyond the edge."""
        side, size = self.side, self.cell_size or 1.0
        column = (x - self.position.x) / size + (side - 1) / 2
        row = (y - self.position.y) / size + (side - 1) / 2
        if not (0 <= column <= side - 1 and 0 <= row <= side - 1):
            return None
        c, r = min(int(column), side - 2), min(int(row), side - 2)
        u, v = column - c, row - r
        grid = self.grid()
        a, b = grid[r * side + c], grid[r * side + c + 1]
        d, e = grid[(r + 1) * side + c], grid[(r + 1) * side + c + 1]
        # Each square is two triangles, split the same way as it is drawn.
        if u >= v:
            height = a + (b - a) * u + (e - b) * v
        else:
            height = a + (e - d) * u + (d - a) * v
        return self.position.z + height

    def sculpt(self, x, y, radius=8.0, amount=1.0):
        """Raise (or with a negative amount, lower) the ground around world x, y."""
        side, values = self.side, list(self.grid())
        for index in range(side * side):
            px, py = self.local(*divmod(index, side))
            away = math.hypot(px + self.position.x - x, py + self.position.y - y)
            if away < radius:
                values[index] += amount * (math.cos(math.pi * away / radius) + 1) / 2
        self._store(values)

    def generate(self, height=10.0, seed=1, hill_size=8):
        """Rolling hills. The same seed always gives the same land."""
        hill_size = max(2, int(hill_size))

        def noise(x, y, spacing):
            gx, gy = x // spacing, y // spacing
            u, v = (x % spacing) / spacing, (y % spacing) / spacing
            u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
            a, b, c, d = (random.Random(f"{seed},{spacing},{gx + i},{gy + j}").random()
                          for j in (0, 1) for i in (0, 1))
            return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v

        fine = max(2, hill_size // 2)
        self._store(height * (noise(c, r, hill_size) * 0.8 + noise(c, r, fine) * 0.2)
                    for r in range(self.side) for c in range(self.side))

    def raycast(self, origin, direction, distance=1000.0):
        """How far along a unit ray the ground is, or None."""
        step = max(0.25, self.cell_size / 4)
        previous = None  # the last travelled distance that was above ground
        travelled = 0.0

        def at(length):
            return (o + d * length for o, d in zip(origin, direction))

        while travelled <= distance:
            x, y, z = at(travelled)
            ground = self.height_at(x, y)
            if ground is None:
                previous = None
            elif z > ground:
                previous = travelled
            elif previous is not None:
                low, high = previous, travelled
                for _ in range(20):
                    middle = (low + high) / 2
                    x, y, z = at(middle)
                    below = self.height_at(x, y)
                    low, high = (low, middle) if below is not None and z <= below else (middle, high)
                return high
            travelled += step
        return None
