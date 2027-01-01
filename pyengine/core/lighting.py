"""Things that go inside Lighting and change how the 3D world looks. Without one, the matching
settings on Lighting itself are used (or there is no fog)."""

from .instance import Instance
from .property import Property
from .types import Color, Vector3


class LightingEffect(Instance):
    enabled = Property(bool, True)


class Sky(LightingEffect):
    """A sky that fades from the horizon colour up to the top colour."""

    top = Property(Color, Color(80, 140, 220))
    horizon = Property(Color, Color(190, 220, 245))


class Sun(LightingEffect):
    direction = Property(Vector3, Vector3(0.4, -0.3, 1))  # points towards the sun
    color = Property(Color, Color(255, 250, 235))
    brightness = Property(float, 1.0)
    shadows = Property(bool, True)
    ambient = Property(Color, Color(100, 105, 120))  # light that reaches everywhere


class Fog(LightingEffect):
    color = Property(Color, Color(190, 210, 230))
    start = Property(float, 40.0)  # distance from the camera where the fog begins
    end = Property(float, 200.0)  # and where nothing else can be seen
