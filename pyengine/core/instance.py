"""The object tree. Everything in a project is an Instance."""

import json
import uuid

from .property import Property
from .signal import Event
from .types import Color, Vector2, Vector3

class _Attributes(Property):
    """Your own named values, kept as a JSON object such as {"health": 100}."""

    def check(self, value):
        value = super().check(value)
        try:
            fine = not value or isinstance(json.loads(value), dict)
        except ValueError:
            fine = False
        if not fine:
            raise ValueError('attributes look like {"health": 100}')
        return value


class Instance:
    classes = {}  # class name -> class, used when loading
    _remote = False  # in multiplayer: another computer moves it
    _arrival = None  # set while a game runs: told of each object that gets a parent
    name = Property(str, "Instance")
    attributes = _Attributes(str, "")
    attribute_changed = Event()
    tags = Property(str, "")  # words for tagged(), separated by commas
    changed = Event()
    child_added = Event()
    child_removed = Event()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if Instance.classes.get(cls.__name__, cls).__module__ != cls.__module__:
            raise TypeError(f"a class named {cls.__name__} already exists")
        Instance.classes[cls.__name__] = cls

    def __init__(self, name=None, parent=None, **values):
        self._values = {}
        self._parent = None
        self._children = []
        self._destroyed = False
        self._locked = False
        self._signals = {}
        self.id = uuid.uuid4().hex
        self.name = type(self).__name__ if name is None else name
        for key, value in values.items():
            if key not in self.properties():
                raise AttributeError(f"{self.class_name} has no property {key!r}")
            setattr(self, key, value)
        if parent is not None:
            self.parent = parent

    def __setattr__(self, key, value):
        # A typo such as part.colour = ... must fail instead of being silently ignored.
        if not key.startswith("_") and key != "id" and not hasattr(type(self), key):
            raise AttributeError(f"{type(self).__name__} has no property {key!r}")
        super().__setattr__(key, value)

    def get_attribute(self, name, default=None):
        return json.loads(self.attributes or "{}").get(name, default)

    def set_attribute(self, name, value):
        """Numbers, text, True/False and lists; None removes it."""
        found = json.loads(self.attributes or "{}")
        if found.get(name) == value and type(found.get(name)) is type(value):
            return
        if value is None:
            found.pop(name, None)
        else:
            found[name] = value
        self.attributes = json.dumps(found, allow_nan=False) if found else ""
        self.attribute_changed.fire(name)

    def __repr__(self):
        return f"<{self.class_name} {self.name!r}>"

    @property
    def class_name(self):
        return type(self).__name__

    @classmethod
    def properties(cls):
        found = {}
        for klass in reversed(cls.__mro__):
            found.update({k: v for k, v in vars(klass).items() if isinstance(v, Property)})
        return found

    # -- tree -------------------------------------------------------------
    @property
    def parent(self):
        return self._parent

    @parent.setter
    def parent(self, new_parent):
        self._move(new_parent)

    @property
    def children(self):
        return tuple(self._children)

    def descendants(self):
        waiting = self._children[::-1]
        while waiting:
            node = waiting.pop()
            yield node
            if node._children:
                waiting += node._children[::-1]

    def find(self, name, recursive=False):
        """First child (or descendant) with this name, or None."""
        items = self.descendants() if recursive else self._children
        return next((item for item in items if item.name == name), None)

    def _move(self, new_parent, index=None):
        self._check_alive()
        if new_parent is self._parent:
            return
        if self._locked:
            raise ValueError(f"{self.name} is a service and cannot be moved")
        if new_parent is not None:
            if not isinstance(new_parent, Instance):
                raise TypeError("parent must be an Instance or None")
            new_parent._check_alive()
            node = new_parent
            while node is not None:
                if node is self:
                    raise ValueError("an object cannot be inside itself")
                node = node._parent
        old = self._parent
        if old is not None:
            old._children.remove(self)
        self._parent = new_parent
        if new_parent is not None:
            position = len(new_parent._children) if index is None else index
            new_parent._children.insert(position, self)
        if old is not None:
            old.child_removed.fire(self)
        if new_parent is not None:
            new_parent.child_added.fire(self)
        self.changed.fire("parent")
        if new_parent is not None and Instance._arrival is not None:
            Instance._arrival(self)

    # -- lifetime ---------------------------------------------------------
    def _check_alive(self):
        if self._destroyed:
            raise RuntimeError("this object has been destroyed")

    def destroy(self):
        if self._destroyed:
            return
        if self._locked:
            raise ValueError(f"{self.name} is a service and cannot be destroyed")
        self.parent = None
        self._destroy_tree()

    def _destroy_tree(self):
        for child in self.children:
            child._locked = False
            child._destroy_tree()
        self._children.clear()
        self._parent = None
        self._destroyed = True
        for signal in self._signals.values():
            signal.disconnect_all()

    def clone(self):
        """Deep copy with new ids. References inside the copy point at the copy."""
        self._check_alive()
        copies = {}

        def copy(node):
            twin = type(node).__new__(type(node))
            Instance.__init__(twin, node.name)
            copies[node] = twin
            for child in node.children:
                copy(child)._move(twin)
            return twin

        root = copy(self)
        for original, twin in copies.items():
            for key, prop in original.properties().items():
                value = getattr(original, key)
                if prop.is_reference:
                    value = copies.get(value, value)
                setattr(twin, key, value)
            twin._locked = original._locked and original is not self
        return root


class Folder(Instance):
    pass


class Script(Instance):
    source = Property(str, "")
    language = Property(str, "python", choices=("python", "c"))
    compiled = Property(bool, False)
    enabled = Property(bool, True)
    # In multiplayer: on every computer, only the server, or only where somebody plays.
    runs_on = Property(str, "everywhere", choices=("everywhere", "server", "players"))


class ModuleScript(Instance):
    source = Property(str, "")


class Workspace(Instance):
    gravity = Property(Vector2, Vector2(0, -900))
    background = Property(Color, Color(40, 44, 52))
    gravity_3d = Property(Vector3, Vector3(0, 0, -60))
    # Characters that fall below this height start again.
    fall_height = Property(float, -100.0)
    fall_height_2d = Property(float, -2000.0)
    camera = Property(Instance)  # the one to look through; none: the first there is
    before_step = Event()  # fired with the step length, before physics
    heartbeat = Event()  # fired with the step length, after physics


class Lighting(Instance):
    sun_direction = Property(Vector3, Vector3(0.4, -0.3, 1))  # points towards the sun
    sun_color = Property(Color, Color(255, 250, 235))
    ambient = Property(Color, Color(100, 105, 120))
    sky = Property(Color, Color(135, 190, 235))
    shadows = Property(bool, True)  # used when there is no Sun object


class Gui(Instance):
    pass


class Scripts(Instance):
    pass


class Storage(Instance):
    pass


class Assets(Instance):
    pass


SERVICES = (Workspace, Lighting, Gui, Scripts, Storage, Assets)


class Game(Instance):
    """The root of a project. Its services always exist."""

    def __init__(self, name="Game", *, services=True):
        super().__init__(name)
        if services:
            for service in SERVICES:
                service(parent=self)._locked = True

    def _service(self, kind):
        return next(child for child in self._children if type(child) is kind)

    workspace = property(lambda self: self._service(Workspace))
    lighting = property(lambda self: self._service(Lighting))
    gui = property(lambda self: self._service(Gui))
    scripts = property(lambda self: self._service(Scripts))
    storage = property(lambda self: self._service(Storage))
    assets = property(lambda self: self._service(Assets))
