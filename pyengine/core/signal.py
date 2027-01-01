"""Events that scripts and the editor can listen to."""

import inspect
import traceback


def _print_error(error):
    traceback.print_exception(error)


class Signal:
    # Replaced by the editor so that handler errors show in its Output panel.
    error_handler = staticmethod(_print_error)
    # Set by the runtime so that handlers written with "async def" get run.
    coroutine_handler = None

    def __init__(self):
        self._handlers = []

    def connect(self, handler):
        """Add a handler. Returns it, so this also works as a decorator."""
        if not callable(handler):
            raise TypeError("a signal handler must be callable")
        self._handlers.append(handler)
        return handler

    def disconnect(self, handler):
        if handler in self._handlers:
            self._handlers.remove(handler)

    def disconnect_all(self):
        self._handlers.clear()

    def fire(self, *args):
        for handler in tuple(self._handlers):
            # A function from a script whose object was destroyed stops being called.
            owner = getattr(handler, "__globals__", {}).get("script")
            if getattr(owner, "_destroyed", False):
                self.disconnect(handler)
                continue
            try:
                result = handler(*args)
                if inspect.iscoroutine(result):
                    if Signal.coroutine_handler is None:
                        result.close()
                        raise RuntimeError("async handlers only work while a project is running")
                    Signal.coroutine_handler(result)
            except Exception as error:  # one broken script must not stop the others
                Signal.error_handler(error)


class Event:
    """Declares a signal on a class. Each object gets its own, created on first use."""

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        signal = instance._signals.get(self.name)
        if signal is None:
            signal = instance._signals[self.name] = Signal()
        return signal

    def __set__(self, instance, value):
        raise AttributeError(f"{self.name} is an event; use {self.name}.connect(...)")
