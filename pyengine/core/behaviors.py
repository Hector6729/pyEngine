"""Ready-made behaviour and simple data objects, in the spirit of Roblox's Humanoid,
ClickDetector and value objects."""

from .instance import Instance
from .property import Property
from .signal import Event


class Controller(Instance):
    """Put inside a Part or Sprite to steer it: WASD or arrows, and Space to jump."""

    walk_speed = Property(float, 14.0)  # units a second (a 2D game wants about 220)
    run_speed = Property(float, 0.0)  # while Shift is held; 0: it cannot run
    acceleration = Property(float, 8.0)  # how fast it gets up to speed and stops; 1 is like ice
    jump_power = Property(float, 20.0)  # upward speed of a jump (2D: about 430)
    extra_jumps = Property(int, 0)  # in the air: 1 is a double jump
    enabled = Property(bool, True)
    step_height = Property(float, 1.2)  # walks up stairs this high without jumping (3D)
    player = Property(bool, True)  # steered by the keyboard; turn off for other characters
    health = Property(float, 100.0)  # at 0 it dies; a bar shows above it once it is hurt
    max_health = Property(float, 100.0)
    heal_rate = Property(float, 0.0)  # health that comes back each second
    respawn_after = Property(float, 3.0)  # seconds from dying to starting again; 0 is never
    arrived = Event()
    respawned = Event()
    died = Event()

    @property
    def alive(self):
        return self.health > 0

    def restart_at(self, position):
        """Start again from here from now on: a checkpoint."""
        self._restart = position

    def take_damage(self, amount):
        """Lose some health; a negative amount heals."""
        if self.alive:
            self.health = max(0.0, min(self.max_health, self.health - amount))

    def move_to(self, point):
        """Walk to a point (the game must be running)."""
        self.follow([point])

    def follow(self, points):
        """Walk through a list of points, such as the one find_path gives."""
        self._path = list(points)

    def stop(self):
        self._path = []


class ClickDetector(Instance):
    """Put inside a Part or Sprite to hear when it is clicked."""

    enabled = Property(bool, True)
    max_distance = Property(float, 0.0)  # how far from the camera it still works; 0: any (3D)
    clicked = Event()


class NumberValue(Instance):
    value = Property(float, 0.0)


class TextValue(Instance):
    value = Property(str, "")


class BoolValue(Instance):
    value = Property(bool, False)
