"""Upright bodies, such as characters, against shapes the fast solver does not know: turned boxes,
wedges, cylinders and balls."""

import math

from pyengine.core import Vector3

from .collide import contacts
from .math3d import add, dot, rotation_axes, sub

UPRIGHT = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
WALKABLE = 0.64  # slopes up to 50 degrees carry a body; steeper ones let it slide off
TOUCH = 0.05


class Solid:
    """Where a part is and what shape it has."""

    def __init__(self, pos, size, shape="box", axes=UPRIGHT):
        self.pos, self.axes, self.shape = tuple(pos), axes, shape
        self.half = tuple(abs(s) / 2 for s in size)
        self.ball, self.radius = shape == "sphere", min(self.half)
        reach = (self.radius,) * 3 if self.ball else \
            tuple(sum(abs(a[i]) * h for a, h in zip(axes, self.half)) for i in range(3))
        self.low, self.high = sub(self.pos, reach), add(self.pos, reach)

    def near(self, low, high):
        return all(a <= d and c <= b for a, b, c, d in zip(self.low, self.high, low, high))


def awkward(part):
    """Is this something else than an upright box? Then its Solid, otherwise None. The answer is
    kept until the part changes."""
    key = part.position, part.rotation, part.size, part.shape
    kept = getattr(part, "_solid", None)
    if kept is None or kept[0] != key:
        axes = UPRIGHT if not any(part.rotation) else rotation_axes(part.rotation)
        # Quarter turns still line up with the world, so the fast solver can have them.
        straight = all(max(map(abs, axis)) > 0.999999 for axis in axes)
        solid = None if straight and part.shape == "box" else \
            Solid(part.position, part.size, part.shape, axes)
        kept = part._solid = key, solid
    return kept[1]


def slide(body, start, obstacles):
    """Redo this step's move from start, staying out of the obstacles. Returns the part it ends
    up standing on, if any."""
    end, size, velocity = tuple(body.position), tuple(body.size), tuple(body.velocity)
    reach = add(size, (1, 1, 1), 1.0)
    low = tuple(min(a, b) - r / 2 for a, b, r in zip(start, end, reach))
    high = tuple(max(a, b) + r / 2 for a, b, r in zip(start, end, reach))
    close = [(part, solid) for part, solid in obstacles
             if part.can_collide and solid.near(low, high)]
    if not close:
        body._ramp = None
        return None
    move = sub(end, start)
    steps = min(40, max(1, math.ceil(math.hypot(*move) / max(0.05, min(size) / 2.5))))
    at, stood, moved = tuple(start), None, False
    for _ in range(steps):
        at = add(at, move, 1 / steps)
        for part, solid in close:
            found = contacts(solid, Solid(at, size))
            if not found:
                continue
            _, normal, depth = max(found, key=lambda c: c[2])
            if depth <= 0:
                continue
            moved = True
            if normal[2] >= WALKABLE:  # straight up, so that nobody creeps down a ramp
                at = (at[0], at[1], at[2] + depth / normal[2])
                velocity = (velocity[0], velocity[1], max(0.0, velocity[2]))
                move = (move[0], move[1], max(0.0, move[2]))
                stood = part
                continue
            if normal[2] > 0.05:  # too steep: pushed back, not up
                flat = math.hypot(normal[0], normal[1])
                normal, depth = (normal[0] / flat, normal[1] / flat, 0.0), depth / flat
            at = add(at, normal, depth)
            velocity = add(velocity, normal, -min(0.0, dot(velocity, normal)))
            move = add(move, normal, -min(0.0, dot(move, normal)))
    if stood is None and getattr(body, "_ramp", None) and velocity[2] <= 0.01 \
            and not body.grounded:
        # Walking down a ramp: stay on it rather than hopping.
        drop = math.hypot(move[0], move[1]) * 1.2 + 0.05
        for part, solid in close:
            under = Solid((at[0], at[1], at[2] - drop), size)
            hits = [c for c in contacts(solid, under) if c[2] > 0 and c[1][2] >= WALKABLE]
            if hits:
                _, normal, depth = max(hits, key=lambda c: c[2])
                at = (at[0], at[1], at[2] - drop + min(drop, depth / normal[2]))
                velocity, stood, moved = (velocity[0], velocity[1], 0.0), part, True
                break
    if moved:
        body.position, body.velocity = Vector3(*at), Vector3(*velocity)
    if stood is not None:
        body._grounded = True
    body._ramp = stood
    return stood


def touching(one, other):
    """Do two parts really touch? (Their surrounding boxes are already known to.)"""
    a, b = awkward(one), awkward(other)
    if a is None and b is None:
        return True
    a = a or Solid(one.position, one.size)
    grown = tuple(s + 2 * TOUCH for s in other.size)
    b = Solid(other.position, grown, other.shape, b.axes if b else UPRIGHT)
    return bool(contacts(a, b))
