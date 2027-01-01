"""Visual extras that go inside a Part or Sprite."""

from .instance import Instance
from .property import Property
from .types import Color, Vector3


class ParticleEmitter(Instance):
    """Throws out little squares: fire, smoke, sparks, snow. Sizes and speeds are in the
    world's units (studs in 3D, pixels in 2D)."""

    enabled = Property(bool, True)
    rate = Property(float, 30.0)  # new particles each second
    lifetime = Property(float, 1.5)  # seconds each one lasts
    speed = Property(float, 6.0)
    direction = Property(Vector3, Vector3(0, 0, 1))  # in 2D, z counts as up too
    spread = Property(float, 25.0)  # degrees either side of direction
    gravity = Property(float, 0.0)  # share of the world's gravity: 1 falls like a stone
    size = Property(float, 0.5)
    end_size = Property(float, 0.5)  # share of its size that is left at the end; 2 doubles
    offset = Property(Vector3, Vector3())  # from the middle of the Part, turning with it
    color = Property(Color, Color(255, 180, 60))
    end_color = Property(Color, Color(200, 40, 20))
    glow = Property(bool, True)  # adds light, for fire and sparks

    def emit(self, count=10):
        """A burst, on top of whatever rate gives."""
        self._pending = min(2000, getattr(self, "_pending", 0) + max(0, int(count)))


class NameTag(Instance):
    """Text that floats above its Part or Sprite."""

    text = Property(str, "")  # empty shows the parent's name
    color = Property(Color, Color(255, 255, 255))
    text_size = Property(int, 14)
    height = Property(float, 0.0)  # further up than just above it
    max_distance = Property(float, 0.0)  # out of sight further away; 0 is never (3D)
    visible = Property(bool, True)
