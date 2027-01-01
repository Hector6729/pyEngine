"""Groups that move together, and where players start again."""

from .instance import Folder
from .joints import Joint
from .property import Property
from .scene2d import Node2D
from .scene3d import Node3D, Part
from .types import Color, Vector2, Vector3


class Model(Folder):
    """A group of Parts or Sprites handled as one thing."""

    def _bodies(self):
        return [n for n in self.descendants() if isinstance(n, (Node2D, Node3D))]

    @property
    def position(self):
        """The middle of everything inside."""
        bodies = self._bodies()
        if not bodies:
            return Vector3()
        ends = [(min(axis), max(axis)) for axis in zip(*(tuple(n.position) for n in bodies))]
        return type(bodies[0].position)(*((low + high) / 2 for low, high in ends))

    def move(self, offset):
        """Shift everything inside by a Vector3 (Vector2 in a 2D game)."""
        for node in self._bodies():
            if type(node.position) is type(offset):
                node.position = node.position + offset

    def move_to(self, position):
        self.move(position - self.position)


    def scale(self, factor, middle=None):
        """Make everything inside larger (2 is twice the size) or smaller, about the middle."""
        if not factor > 0:
            raise ValueError("scale needs a number above 0")
        middle = self.position if middle is None else middle
        for node in self.descendants():
            if isinstance(node, (Node2D, Node3D)) and type(node.position) is type(middle):
                node.position = middle + (node.position - middle) * factor
                if "size" in node.properties():
                    node.size = node.size * factor
            elif isinstance(node, Joint):
                for name in ("offset", "other_offset", "length"):
                    if name in node.properties():
                        setattr(node, name, getattr(node, name) * factor)


class SpawnPoint(Part):
    """Where anything with a Controller reappears after falling off the world."""

    size = Property(Vector3, Vector3(6, 6, 1))
    color = Property(Color, Color(90, 200, 120))
    anchored = Property(bool, True)
    enabled = Property(bool, True)  # with several, one of them is picked at random
