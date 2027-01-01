"""Undo and redo. The editor makes every change through this."""

from contextlib import contextmanager


class History:
    def __init__(self):
        self._undo = []
        self._redo = []
        self._group = None

    @property
    def state(self):
        """Changes whenever the project differs; used to spot unsaved work."""
        return self._undo[-1] if self._undo else None

    can_undo = property(lambda self: bool(self._undo))
    can_redo = property(lambda self: bool(self._redo))

    def set(self, target, name, value):
        if name not in target.properties():
            raise AttributeError(f"{target.class_name} has no property {name!r}")
        old = getattr(target, name)
        setattr(target, name, value)
        new = getattr(target, name)
        if new != old:
            self._record(lambda: setattr(target, name, old),
                         lambda: setattr(target, name, new))

    def move(self, target, parent):
        """Add, re-parent or (with parent=None) remove an object."""
        old = target.parent
        index = old.children.index(target) if old is not None else None
        target._move(parent)
        if parent is not old:
            self._record(lambda: target._move(old, index), lambda: target._move(parent))

    def remove(self, target):
        self.move(target, None)

    @contextmanager
    def group(self):
        """Make several changes undo as one. An error rolls all of them back."""
        if self._group is not None:
            yield
            return
        self._group = steps = []
        try:
            yield
        except BaseException:
            for undo, _ in reversed(steps):
                undo()
            raise
        else:
            if steps:
                self._undo.append(steps)
                self._redo.clear()
        finally:
            self._group = None

    def _record(self, undo, redo):
        if self._group is not None:
            self._group.append((undo, redo))
        else:
            self._undo.append([(undo, redo)])
            self._redo.clear()

    def undo(self):
        if self._undo:
            steps = self._undo.pop()
            for undo, _ in reversed(steps):
                undo()
            self._redo.append(steps)

    def redo(self):
        if self._redo:
            steps = self._redo.pop()
            for _, redo in steps:
                redo()
            self._undo.append(steps)
