"""What scripts can ask the engine to do: timers, finding things, rays and overlaps."""

import math

from pyengine.core import Part, Signal, Sprite, Terrain, Vector2, Vector3

from .ground import slope_normal
from .hull import ray_part
from .math3d import add


class Timer:
    """Made by after() and every(). cancel() stops it."""

    def __init__(self, seconds, function, repeat, owner=None):
        self.seconds = max(1 / 60, float(seconds))
        self.function, self.repeat, self.owner = function, repeat, owner
        self.left, self.done = self.seconds, False
        self.completed = Signal()

    def advance(self, dt):
        if getattr(self.owner, "_destroyed", False):  # its script's object is gone
            self.done = True
            return True
        self.left -= dt
        if self.left <= 1e-9 and not self.done:
            self.done = not self.repeat
            self.left += self.seconds
            self.function()
        return self.done

    def cancel(self):
        self.done = True


class Hit:
    def __init__(self, part, position, normal, distance):
        self.part, self.position = part, position
        self.normal, self.distance = normal, distance

    def __repr__(self):
        return f"<Hit {self.part.name!r} at {self.distance:.2f}>"


def raycast(root, origin, direction, distance=1000.0, ignore=()):
    """The first Part along the ray, or None."""
    length = math.hypot(*direction)
    if not length:
        return None
    unit = tuple(c / length for c in direction)
    origin = tuple(origin)
    skip = set()
    for node in ignore:
        skip |= {node, *node.descendants()}
    best = None
    for node in root.descendants():
        if isinstance(node, Part) and node not in skip:
            found = ray_part(origin, unit, node)
            if found and found[0] <= distance and (best is None or found[0] < best[0]):
                best = (found[0], node, found[1])
        elif isinstance(node, Terrain) and node not in skip:
            found = node.raycast(origin, unit, distance)
            if found is not None and (best is None or found < best[0]):
                best = (found, node)
    if best is None:
        return None
    point = add(origin, unit, best[0])
    if isinstance(best[1], Terrain):
        normal = Vector3(*slope_normal(best[1], point[0], point[1]))
    else:
        normal = Vector3(*best[2])
    return Hit(best[1], Vector3(*point), normal, best[0])


def overlap(root, position, size):
    """Everything inside a box: Parts for Vector3, Sprites for Vector2 (ignoring rotation)."""
    kind = Sprite if isinstance(position, Vector2) else Part
    if type(position) not in (Vector2, Vector3) or type(size) is not type(position):
        raise TypeError("overlap needs two Vector2 or two Vector3 values")
    return [n for n in root.descendants() if isinstance(n, kind) and all(
        abs(a - b) < (c + d) / 2 for a, b, c, d in zip(n.position, position, n.size, size))]


def tagged(root, tag):
    """Every object whose tags (separated by commas or spaces) include this one."""
    return [n for n in root.descendants() if tag in n.tags.replace(",", " ").split()]
