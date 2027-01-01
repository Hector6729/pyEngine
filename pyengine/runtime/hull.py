"""Contacts for solid shapes with flat faces that are not boxes: wedges and cylinders."""

import math
from functools import lru_cache

from .math3d import add, cross, dot, normalize, rotation_axes, sub

SKIN = 0.02
SIDES = 16  # a cylinder is this many flat faces

_BOX = ([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)],
        [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
# Full height at the back (+y), sloping down to the front edge.
_WEDGE = ([(-1, -1, -1), (1, -1, -1), (-1, 1, -1), (1, 1, -1), (-1, 1, 1), (1, 1, 1)],
          [(0, 2, 3, 1), (2, 4, 5, 3), (0, 1, 5, 4), (0, 4, 2), (1, 3, 5)])
_ROUND = ([(math.cos(a), math.sin(a), z) for z in (-1, 1)
           for a in (math.tau * (i + 0.5) / SIDES for i in range(SIDES))],
          [tuple(range(SIDES)), tuple(range(SIDES, 2 * SIDES))]
          + [(i, (i + 1) % SIDES, (i + 1) % SIDES + SIDES, i + SIDES) for i in range(SIDES)])
SHAPES = {"box": _BOX, "wedge": _WEDGE, "cylinder": _ROUND}


@lru_cache(maxsize=512)
def _local(shape, half):
    """(points, [(outward normal, point numbers)], edge directions) before turning."""
    points, faces = SHAPES[shape]
    points = [tuple(c * h for c, h in zip(p, half)) for p in points]
    middle = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    found, edges = [], []
    for face in faces:
        a, b, c = (points[i] for i in face[:3])
        normal = normalize(cross(sub(b, a), sub(c, a)))
        if dot(normal, sub(a, middle)) < 0:
            normal = tuple(-n for n in normal)
        found.append((normal, face))
        for one, two in zip(face, face[1:] + face[:1]):
            edge = normalize(sub(points[two], points[one]))
            if all(abs(dot(edge, e)) < 0.9999 for e in edges):
                edges.append(edge)
    return points, found, edges


class Hull:
    """A body's shape where it is now."""

    def __init__(self, body):
        points, faces, edges = _local(body.shape, body.half)
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = body.axes
        px, py, pz = self.pos = body.pos

        def turn(v):
            x, y, z = v
            return (ax * x + bx * y + cx * z, ay * x + by * y + cy * z, az * x + bz * y + cz * z)

        self.points = [(px + x, py + y, pz + z) for x, y, z in map(turn, points)]
        self.faces = [(turn(normal), face) for normal, face in faces]
        self.edges = [turn(e) for e in edges]

    def span(self, axis):
        x, y, z = axis
        along = [p[0] * x + p[1] * y + p[2] * z for p in self.points]
        return min(along), max(along)

    def polygon(self, face):
        return [self.points[i] for i in face]


def meet(a, b):
    """[(point, normal from a to b, depth)] where two hulls touch."""
    best = None  # (score, depth, normal, kind, face)
    for kind, one, other in (("a", a, b), ("b", b, a)):
        for normal, face in one.faces:
            depth = one.span(normal)[1] - other.span(normal)[0]
            if depth < -SKIN:
                return []
            if best is None or depth < best[0]:
                best = (depth, depth, normal, kind, face)
    for first in a.edges:
        for second in b.edges:
            axis = cross(first, second)
            if dot(axis, axis) < 1e-6:
                continue
            axis = normalize(axis)
            (low_a, high_a), (low_b, high_b) = a.span(axis), b.span(axis)
            depth = high_a - low_b
            if high_b - low_a < depth:
                depth, axis = high_b - low_a, tuple(-c for c in axis)
            if depth < -SKIN:
                return []
            # Faces give steadier contact than edges, so an edge must be clearly better.
            if depth * 1.05 + 0.01 < best[0]:
                best = (depth * 1.05 + 0.01, depth, axis, "edge", None)
    _, depth, normal, kind, face = best
    if kind == "edge":
        return [(_crossing(a, b, normal), normal, depth)]
    one, other = (a, b) if kind == "a" else (b, a)
    toward = normal if kind == "a" else tuple(-c for c in normal)
    facing = min(other.faces, key=lambda item: dot(item[0], normal))[1]
    polygon, rim = other.polygon(facing), one.polygon(face)
    middle = tuple(sum(p[i] for p in rim) / len(rim) for i in range(3))
    for here, there in zip(rim, rim[1:] + rim[:1]):
        side = normalize(cross(sub(there, here), normal))
        if dot(side, sub(here, middle)) < 0:
            side = tuple(-c for c in side)
        polygon = clip(polygon, side, dot(here, side))
    surface = dot(rim[0], normal)
    found = []
    for point in polygon:
        below = surface - dot(point, normal)
        if below >= -SKIN:
            found.append((add(point, normal, below / 2), toward, below))
    if len(found) > 4:  # two round ends: four points spread around hold just as well
        found = [found[i * len(found) // 4] for i in range(4)]
    return found


def meet_ball(hull, pos, radius):
    """[(point, normal from the hull to the ball, depth)]."""
    out = [(dot(sub(pos, hull.points[face[0]]), normal), normal, face)
           for normal, face in hull.faces]
    gap, normal, _ = max(out, key=lambda item: item[0])
    if gap > radius + SKIN:
        return []
    if gap <= 0:  # its centre is inside: leave through the closest face
        return [(add(pos, normal, -gap), normal, radius - gap)]
    near = min((_closest(hull.polygon(face), normal, pos, gap) for gap, normal, face in out
                if gap > 0), key=lambda p: math.dist(p, pos))
    away = math.dist(near, pos)
    if away > radius + SKIN or not away:
        return []
    return [(near, normalize(sub(pos, near)), radius - away)]


def _closest(polygon, normal, pos, gap):
    """The point of a flat polygon nearest to pos."""
    flat = add(pos, normal, -gap)
    middle = tuple(sum(p[i] for p in polygon) / len(polygon) for i in range(3))
    edge_points, inside = [], True
    for here, there in zip(polygon, polygon[1:] + polygon[:1]):
        along = sub(there, here)
        side = cross(along, normal)
        if dot(side, sub(here, middle)) < 0:
            side = tuple(-c for c in side)
        if dot(side, sub(flat, here)) > 0:
            inside = False
        share = max(0.0, min(1.0, dot(sub(flat, here), along) / (dot(along, along) or 1.0)))
        edge_points.append(add(here, along, share))
    return flat if inside else min(edge_points, key=lambda p: math.dist(p, flat))


def _crossing(a, b, normal):
    """Halfway between the two edges that meet."""
    def edge(hull, sign):
        along = [sign * dot(p, normal) for p in hull.points]
        top = max(along)
        ends = [p for p, v in zip(hull.points, along) if top - v < 1e-4]
        return ends[0], sub(ends[-1], ends[0])

    (p, d), (q, e) = edge(a, 1), edge(b, -1)
    r, dd, ee, de = sub(p, q), dot(d, d), dot(e, e), dot(d, e)
    under = dd * ee - de * de
    s = (de * dot(e, r) - ee * dot(d, r)) / under if under > 1e-9 else 0.5
    s = max(0.0, min(1.0, s))
    t = max(0.0, min(1.0, (dot(e, r) + de * s) / ee)) if ee else 0.0
    one, two = add(p, d, s), add(q, e, t)
    return tuple((x + y) / 2 for x, y in zip(one, two))


def clip(polygon, direction, limit):
    kept = []
    for n, here in enumerate(polygon):
        there = polygon[(n + 1) % len(polygon)]
        d1, d2 = dot(here, direction) - limit, dot(there, direction) - limit
        if d1 <= 0:
            kept.append(here)
        if (d1 < 0 < d2) or (d2 < 0 < d1):
            kept.append(add(here, sub(there, here), d1 / (d1 - d2)))
    return kept


def ray_part(origin, direction, part):
    """(distance, normal) where a ray first meets a part's real shape, or None."""
    axes = rotation_axes(part.rotation)
    half = tuple(abs(s) / 2 or 1e-6 for s in part.size)
    offset = sub(origin, tuple(part.position))
    start, along = ([dot(v, axis) for axis in axes] for v in (offset, direction))

    def world(local):
        return normalize(tuple(sum(axes[k][i] * local[k] for k in range(3)) for i in range(3)))

    if part.shape == "sphere":  # squeeze it into a ball of radius 1
        p, d = ([c / h for c, h in zip(v, half)] for v in (start, along))
        a, b, c = dot(d, d), dot(p, d), dot(p, p) - 1
        under = b * b - a * c
        if under < 0 or (c > 0 and b > 0):
            return None
        found = max(0.0, (-b - math.sqrt(under)) / a)
        return found, world([(x + y * found) / h for x, y, h in zip(p, d, half)])
    near, far, facing = 0.0, math.inf, None
    points, faces, _ = _local(part.shape, half)
    for normal, face in faces:
        gap, speed = dot(sub(start, points[face[0]]), normal), dot(along, normal)
        if abs(speed) < 1e-9:
            if gap > 0:
                return None
        elif speed < 0:
            if facing is None or -gap / speed > near:
                near, facing = max(near, -gap / speed), normal
        else:
            far = min(far, -gap / speed)
    return (near, world(facing)) if near <= far else None
