"""The little vector and matrix maths the 3D view needs. Matrices are column-major."""

import math


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b, scale=1.0):
    return (a[0] + b[0] * scale, a[1] + b[1] * scale, a[2] + b[2] * scale)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normalize(a):
    length = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / length, a[1] / length, a[2] / length)


def multiply(a, b):
    return [sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
            for col in range(4) for row in range(4)]


def rotation_axes(degrees):
    """Where a part's own x, y and z axes point. Z is up. Order: y, then x, then z (the
    turn about the vertical comes last)."""
    x, y, z = (math.radians(d) for d in degrees)

    def turn(v):
        vx, vy, vz = v
        vx, vz = vx * math.cos(y) + vz * math.sin(y), -vx * math.sin(y) + vz * math.cos(y)
        vy, vz = vy * math.cos(x) - vz * math.sin(x), vy * math.sin(x) + vz * math.cos(x)
        vx, vy = vx * math.cos(z) - vy * math.sin(z), vx * math.sin(z) + vy * math.cos(z)
        return (vx, vy, vz)

    return turn((1, 0, 0)), turn((0, 1, 0)), turn((0, 0, 1))


class View:
    """A camera: projects world points to the screen and screen points back to rays."""

    def __init__(self, centre, distance, yaw, pitch, fov, width, height):
        yaw, pitch = math.radians(yaw), math.radians(max(-89, min(89, pitch)))
        away = (math.cos(pitch) * math.sin(yaw), -math.cos(pitch) * math.cos(yaw),
                math.sin(pitch))
        self.centre, self.distance = tuple(centre), max(0.5, distance)
        self.hidden = None  # a Part not to draw, because the camera is inside it
        self.eye = add(self.centre, away, max(0.5, distance))
        self.forward = (-away[0], -away[1], -away[2])
        self.right = normalize(cross(self.forward, (0, 0, 1)))
        self.up = cross(self.right, self.forward)
        self.width, self.height = max(1, width), max(1, height)
        self.tan = math.tan(math.radians(max(10, min(120, fov))) / 2)

    @classmethod
    def placed(cls, eye, axes, fov, width, height, ahead=24.0):
        """From a place and the directions of its right, forward and up."""
        view = cls(eye, 1, 0, 0, fov, width, height)
        view.right, view.forward, view.up = axes
        view.eye, view.distance = tuple(eye), ahead
        view.centre = add(view.eye, view.forward, ahead)
        return view

    def matrix(self, near=0.5, far=2000.0):
        r, u, f, eye = self.right, self.up, self.forward, self.eye
        look = [r[0], u[0], -f[0], 0, r[1], u[1], -f[1], 0, r[2], u[2], -f[2], 0,
                -dot(r, eye), -dot(u, eye), dot(f, eye), 1]
        aspect = self.width / self.height
        lens = [1 / (self.tan * aspect), 0, 0, 0, 0, 1 / self.tan, 0, 0,
                0, 0, (far + near) / (near - far), -1,
                0, 0, 2 * far * near / (near - far), 0]
        return multiply(lens, look)

    def project(self, point):
        """Screen position of a world point, or None if it is behind the camera."""
        offset = sub(point, self.eye)
        depth = dot(offset, self.forward)
        if depth <= 0.1:
            return None
        scale = self.height / 2 / (depth * self.tan)
        return (self.width / 2 + dot(offset, self.right) * scale,
                self.height / 2 - dot(offset, self.up) * scale)

    def ray(self, x, y):
        sx = (x - self.width / 2) / (self.height / 2) * self.tan
        sy = (self.height / 2 - y) / (self.height / 2) * self.tan
        return normalize(add(add(self.forward, self.right, sx), self.up, sy))
