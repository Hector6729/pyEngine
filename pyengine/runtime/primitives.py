"""The plain shapes, as triangles: six numbers a corner, its place and which way it faces."""

import math
from array import array

from .math3d import cross, normalize, sub


def _box():
    data = array("f")
    for axis in range(3):
        for side in (-1, 1):
            normal = [0, 0, 0]
            normal[axis] = side
            u, v = (axis + 1) % 3, (axis + 2) % 3
            corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            for index in (0, 1, 2, 0, 2, 3):
                point = [0, 0, 0]
                point[axis], point[u], point[v] = side / 2, corners[index][0] / 2, \
                    corners[index][1] / 2
                data.extend(point + normal)
    return data


def _sphere(rings=12, around=18):
    def point(ring, step):
        a, b = math.pi * ring / rings, 2 * math.pi * step / around
        n = (math.sin(a) * math.cos(b), -math.sin(a) * math.sin(b), math.cos(a))
        return [c / 2 for c in n] + list(n)

    data = array("f")
    for ring in range(rings):
        for step in range(around):
            for r, s in ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)):
                data.extend(point(ring + r, step + s))
    return data


def _triangles(faces):
    """Flat-shaded vertex data from a list of triangles."""
    data = array("f")
    for a, b, c in faces:
        normal = normalize(cross(sub(b, a), sub(c, a)))
        for point in (a, b, c):
            data.extend((*point, *normal))
    return data


def _upright(data):
    """Turn shapes drawn with y up (position and normal) so that z is up."""
    for i in range(0, len(data), 3):
        data[i + 1], data[i + 2] = -data[i + 2], data[i + 1]
    return data


def _wedge():
    """A ramp: full height at the back (+y), sloping down to the front edge."""
    a, b, c = (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5)
    d, e, f = (-0.5, -0.5, 0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5)
    return _upright(_triangles([(a, b, c), (a, c, d), (a, e, f), (a, f, b), (e, d, c),
                                (e, c, f), (a, d, e), (b, f, c)]))


def _cylinder(around=24):
    data = array("f")
    for step in range(around):
        angles = [2 * math.pi * (step + i) / around for i in range(2)]
        (x1, z1), (x2, z2) = [(math.cos(a) / 2, math.sin(a) / 2) for a in angles]
        for x, y, z in ((x1, -0.5, z1), (x2, 0.5, z2), (x2, -0.5, z2),
                        (x1, -0.5, z1), (x1, 0.5, z1), (x2, 0.5, z2)):
            data.extend((x, y, z, x * 2, 0, z * 2))
        data.extend(_triangles([((0, 0.5, 0), (x2, 0.5, z2), (x1, 0.5, z1)),
                                ((0, -0.5, 0), (x1, -0.5, z1), (x2, -0.5, z2))]))
    return _upright(data)
