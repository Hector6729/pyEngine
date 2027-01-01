"""Objects for talking between scripts and for interacting with the world."""

from .instance import Instance
from .property import Property
from .signal import Event


class BindableEvent(Instance):
    """One script calls fire(...), others connect to fired."""

    fired = Event()

    def fire(self, *args):
        self.fired.fire(*args)


class ProximityPrompt(Instance):
    """Put inside a Part or Sprite: "[E] Open" appears when the player is near."""

    action_text = Property(str, "Interact")
    key = Property(str, "E")
    distance = Property(float, 8.0)  # units (2D: pixels)
    enabled = Property(bool, True)
    triggered = Event()

    @property
    def shown(self):
        return getattr(self, "_shown", False)
