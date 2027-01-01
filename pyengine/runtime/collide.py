"""Where two parts touch: turned boxes and balls here, other shapes in hull.py. Vectors are plain
tuples."""

import math

from .hull import Hull, clip, meet, meet_ball
from .math3d import add, cross, dot, normalize, sub

SKIN = 0.02  # surfaces this close count as touching


def neg(a):
    return (-a[0], -a[1], -a[2])


def contacts(a, b):
    """[(point, normal from a to b, depth)] for two bodies with pos, axes, half, ball and
    shape."""
    if a.ball and b.ball:
        return _balls(a, b)
    if a.shape in ("wedge", "cylinder") or b.shape in ("wedge", "cylinder"):
        if a.ball:
            return [(p, neg(n), d) for p, n, d in meet_ball(Hull(b), a.pos, a.radius)]
        return meet_ball(Hull(a), b.pos, b.radius) if b.ball else meet(Hull(a), Hull(b))
    if a.ball:
        return [(p, neg(n), d) for p, n, d in _box_ball(b, a)]
    if b.ball:
        return _box_ball(a, b)
    return _boxes(a, b)


def _balls(a, b):
    offset = sub(b.pos, a.pos)
    away = math.hypot(*offset)
    depth = a.radius + b.radius - away
    if depth < -SKIN:
        return []
    n = normalize(offset) if away else (0.0, 0.0, 1.0)
    return [(add(a.pos, n, a.radius - depth / 2), n, depth)]


def _box_ball(box, ball):
    offset = sub(ball.pos, box.pos)
    local = [dot(offset, axis) for axis in box.axes]
    near = [max(-h, min(h, c)) for c, h in zip(local, box.half)]
    inside = near == local
    if inside:  # leave through the closest face
        face = min(range(3), key=lambda i: box.half[i] - abs(local[i]))
        near[face] = math.copysign(box.half[face], local[face])
    point = box.pos
    for axis, c in zip(box.axes, near):
        point = add(point, axis, c)
    gap = sub(ball.pos, point)
    away = math.hypot(*gap)
    depth = ball.radius + away if inside else ball.radius - away
    if depth < -SKIN or not away:
        return []
    n = normalize(gap)
    return [(point, neg(n) if inside else n, depth)]


def _reach(box, direction):
    return sum(h * abs(dot(axis, direction)) for axis, h in zip(box.axes, box.half))


def _boxes(a, b):
    """Separating axis test, then the incident face clipped to the reference face."""
    between = sub(b.pos, a.pos)
    best = None  # (score, depth, normal, kind, i, j)
    candidates = [(axis, "a", i, None) for i, axis in enumerate(a.axes)]
    candidates += [(axis, "b", i, None) for i, axis in enumerate(b.axes)]
    for i, first in enumerate(a.axes):
        for j, second in enumerate(b.axes):
            both = cross(first, second)
            if dot(both, both) > 1e-6:
                candidates.append((normalize(both), "edge", i, j))
    for axis, kind, i, j in candidates:
        apart = dot(between, axis)
        depth = _reach(a, axis) + _reach(b, axis) - abs(apart)
        if depth < -SKIN:
            return []
        # Faces give steadier contact than edges, so an edge must be clearly better.
        score = depth * 1.05 + 0.01 if kind == "edge" else depth
        if best is None or score < best[0]:
            best = (score, depth, axis if apart >= 0 else neg(axis), kind, i, j)
    _, depth, normal, kind, i, j = best
    if kind == "edge":
        return [(_edge_point(a, b, normal, i, j), normal, depth)]
    reference, incident = (a, b) if kind == "a" else (b, a)
    out = normal if kind == "a" else neg(normal)  # from reference toward incident
    # The face of the other box that looks most directly back at us.
    face = max(range(3), key=lambda k: abs(dot(incident.axes[k], out)))
    sign = -1.0 if dot(incident.axes[face], out) > 0 else 1.0
    centre = add(incident.pos, incident.axes[face], sign * incident.half[face])
    u, v = [k for k in range(3) if k != face]
    polygon = [add(add(centre, incident.axes[u], s * incident.half[u]),
                   incident.axes[v], t * incident.half[v])
               for s, t in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    for k in range(3):
        if k == i:
            continue
        for side in (1.0, -1.0):
            direction = reference.axes[k] if side > 0 else neg(reference.axes[k])
            limit = dot(reference.pos, direction) + reference.half[k]
            polygon = clip(polygon, direction, limit)
    surface = dot(reference.pos, out) + reference.half[i]
    found = []
    for point in polygon:
        below = surface - dot(point, out)
        if below >= -SKIN:
            found.append((add(point, out, below / 2), normal, below))
    return found


def _edge_point(a, b, normal, i, j):
    """Halfway between the closest points of the two edges that meet."""
    def edge(box, skip, toward):
        point = box.pos
        for k, (axis, h) in enumerate(zip(box.axes, box.half)):
            if k != skip:
                point = add(point, axis, h if dot(axis, toward) > 0 else -h)
        return point

    p, q = edge(a, i, normal), edge(b, j, neg(normal))
    d, e, r = a.axes[i], b.axes[j], sub(p, q)
    across = dot(d, e)
    under = 1 - across * across
    s = (across * dot(e, r) - dot(d, r)) / under if under > 1e-9 else 0.0
    s = max(-a.half[i], min(a.half[i], s))
    t = max(-b.half[j], min(b.half[j], dot(e, r) + across * s))
    one, two = add(p, d, s), add(q, e, t)
    return tuple((x + y) / 2 for x, y in zip(one, two))
