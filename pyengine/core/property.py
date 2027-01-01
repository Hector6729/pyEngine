"""Typed properties: one declaration drives type checks, events, saving and undo."""

from .types import _finite


class Property:
    def __init__(self, kind, default=None, choices=None):
        self.kind = kind
        self.default = default
        self.choices = choices

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance._values.get(self.name, self.default)

    def __set__(self, instance, value):
        instance._check_alive()
        value = self.check(value)
        if value == self.__get__(instance):
            return
        instance._values[self.name] = value
        instance.changed.fire(self.name)

    @property
    def is_reference(self):
        from .instance import Instance
        return issubclass(self.kind, Instance)

    def check(self, value):
        if self.kind is float:
            value = _finite(value)
        elif value is None and self.is_reference:
            return None
        elif self.kind in (int, str, bool):
            if type(value) is not self.kind:
                raise TypeError(self._wrong_type(value))
        elif not isinstance(value, self.kind):
            raise TypeError(self._wrong_type(value))
        if self.choices and value not in self.choices:
            raise ValueError(f"{self.name} must be one of {', '.join(self.choices)}")
        return value

    def _wrong_type(self, value):
        return f"{self.name} expects {self.kind.__name__}, got {type(value).__name__}"
