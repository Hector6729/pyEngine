from pyengine.core import Color, Instance, Property, Vector3


class Gadget(Instance):
    """A test-only class with a few property types."""

    position = Property(Vector3, Vector3())
    color = Property(Color, Color(163, 162, 165))
    size = Property(float, 1.0)
    target = Property(Instance)
