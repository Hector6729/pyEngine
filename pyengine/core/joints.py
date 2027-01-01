"""Joints hold one Part to another, or to a fixed spot in the world. Put one inside a Part."""

from .instance import Instance
from .property import Property
from .scene3d import Part
from .types import Color, Vector3


class Joint(Instance):
    other = Property(Part)  # none: a fixed spot in the world
    offset = Property(Vector3, Vector3())  # where it holds this Part, measured from its middle
    enabled = Property(bool, True)


class BallSocket(Joint):
    """Holds one point; free to swing and twist."""


class Hinge(Joint):
    """Turns about one axis, like a door or a wheel."""

    axis = Property(Vector3, Vector3(0, 0, 1))  # in this Part's own directions
    motor_speed = Property(float, 0.0)  # degrees a second; 0 is no motor
    motor_strength = Property(float, 100000.0)
    lowest_angle = Property(float, 0.0)  # degrees from where it starts; both 0 is no limit
    highest_angle = Property(float, 0.0)

    @property
    def angle(self):
        """Degrees turned since the game started."""
        return getattr(self, "_angle", 0.0)


class Weld(Joint):
    """Holds the two completely still against each other."""


class Rope(Joint):
    """Stops the two getting further apart than length."""

    length = Property(float, 0.0)  # 0: however far apart they start
    other_offset = Property(Vector3, Vector3())  # where it holds the other Part, or how far the
    # fixed spot in the world is from just above this Part
    visible = Property(bool, True)
    color = Property(Color, Color(90, 64, 38))
    thickness = Property(float, 0.15)


class Rod(Rope):
    """Keeps the two exactly length apart."""

    thickness = Property(float, 0.3)


class Spring(Rope):
    """Pulls and pushes back toward length."""

    stiffness = Property(float, 100.0)
    damping = Property(float, 5.0)
    color = Property(Color, Color(190, 190, 205))
