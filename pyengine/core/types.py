"""Small immutable value types."""

import math
from dataclasses import dataclass


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"expected a number, got {type(value).__name__}")
    if not math.isfinite(value):
        raise ValueError("numbers must be finite")
    return float(value)


class _Vector:
    __slots__ = ()

    def __post_init__(self):
        for name in self.__slots__:
            value = getattr(self, name)
            if type(value) is not float or not math.isfinite(value):
                object.__setattr__(self, name, _finite(value))

    def __add__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return type(self)(*(a + b for a, b in zip(self, other)))

    def __sub__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return type(self)(*(a - b for a, b in zip(self, other)))

    def __mul__(self, factor):
        if isinstance(factor, bool) or not isinstance(factor, (int, float)):
            return NotImplemented
        return type(self)(*(a * factor for a in self))

    __rmul__ = __mul__

    def __truediv__(self, factor):
        if isinstance(factor, bool) or not isinstance(factor, (int, float)):
            return NotImplemented
        return type(self)(*(a / factor for a in self))

    def __neg__(self):
        return self * -1


class _Direction(_Vector):
    """Vector2 and Vector3: things with a length."""

    __slots__ = ()

    @property
    def length(self):
        return math.hypot(*self)

    def normalized(self):
        """The same direction with length 1 (zero stays zero)."""
        length = self.length
        return self / length if length else self

    def dot(self, other):
        return sum(a * b for a, b in zip(self, other))

    def distance(self, other):
        return (self - other).length

    def lerp(self, other, share):
        """The point this share (0 to 1) of the way to other."""
        return self + (other - self) * share


@dataclass(frozen=True, slots=True)
class Vector2(_Direction):
    x: float = 0.0
    y: float = 0.0

    def __iter__(self):  # written out in each class, because games do this constantly
        return iter((self.x, self.y))


@dataclass(frozen=True, slots=True)
class Vector3(_Direction):
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def cross(self, other):
        return Vector3(self.y * other.z - self.z * other.y, self.z * other.x - self.x * other.z,
                       self.x * other.y - self.y * other.x)


@dataclass(frozen=True, slots=True)
class UDim2(_Vector):
    """A position or size: a share of the parent plus a number of pixels, per axis."""

    x_scale: float = 0.0
    x_offset: float = 0.0
    y_scale: float = 0.0
    y_offset: float = 0.0

    def __iter__(self):
        return iter((self.x_scale, self.x_offset, self.y_scale, self.y_offset))

    def resolve(self, width, height):
        return (round(self.x_scale * width + self.x_offset),
                round(self.y_scale * height + self.y_offset))


@dataclass(frozen=True, slots=True)
class Color:
    r: int = 0
    g: int = 0
    b: int = 0

    def __post_init__(self):
        for value in self:
            if type(value) is not int or not 0 <= value <= 255:
                raise ValueError("colour channels are whole numbers from 0 to 255")

    def __iter__(self):
        return iter((self.r, self.g, self.b))
