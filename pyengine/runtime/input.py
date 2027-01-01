"""The keyboard, as scripts see it."""

from pyengine.core import Signal

from .mouse import Mouse


class Input:
    def __init__(self):
        self.held = set()
        self.mouse = Mouse()
        self.key_down = Signal()
        self.key_up = Signal()

    def is_down(self, key):
        return key in self.held

    def press(self, key):
        if key not in self.held:
            self.held.add(key)
            self.key_down.fire(key)

    def release(self, key):
        if key in self.held:
            self.held.discard(key)
            self.key_up.fire(key)

    def clear(self):
        for key in list(self.held):
            self.release(key)
