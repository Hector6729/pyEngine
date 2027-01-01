"""Runs a game inside a web page. The page calls frame() and draws what comes back.

The real engine runs here; only what needs a desktop (windows, sockets, sound) is replaced.
"""

import json
import math
import sys
import types
from pathlib import Path

from pyengine.core import Signal, load_project


class Pending:
    """Something a script can await, such as an answer from the network."""

    def __init__(self, result=None):
        self.result, self.done, self.completed = result, False, Signal()

    def finish(self, result=None):
        if not self.done:
            self.result, self.done = result, True
            self.completed.fire()

    def __await__(self):
        if not self.done:
            yield self
        return self.result


class Reply:
    def __init__(self, status=0, data=b"", error=""):
        self.status, self.data, self.error = status, data, error
        self.ok = 200 <= status < 300 and not error

    @property
    def text(self):
        return self.data.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.text)


class Http:
    """The browser's own fetch. Other sites must allow it (CORS)."""

    def get(self, url, headers=None, timeout=15):
        return self.request("GET", url, None, headers)

    def post(self, url, data=None, headers=None, timeout=15):
        return self.request("POST", url, data, headers)

    def request(self, method, url, data=None, headers=None, timeout=15):
        import asyncio

        from pyodide.http import pyfetch

        pending, headers = Pending(), dict(headers or {})
        if data is not None and not isinstance(data, (str, bytes)):
            data, headers = json.dumps(data), {"Content-Type": "application/json", **headers}

        async def ask():
            try:
                options = {"method": method, "headers": headers}
                if data is not None:
                    options["body"] = data
                found = await pyfetch(url, **options)
                pending.finish(Reply(found.status, await found.bytes()))
            except Exception as error:
                pending.finish(Reply(error=str(error)))

        asyncio.ensure_future(ask())
        return pending

    def close(self):
        pass


class Network:
    """A web page cannot be a server or open the engine's connections: every game plays alone."""

    def __init__(self, runtime):
        self.mode, self.error, self.players, self.is_server = "alone", "", [], True
        self.me, self.sender, self.port, self.addresses = None, None, 0, []
        self.player_joined, self.player_left = Signal(), Signal()
        self.connected, self.disconnected = Signal(), Signal()
        self._handlers = {}

    def host(self, *_, **__):
        raise OSError("multiplayer does not work on websites")

    def join(self, *_, **__):
        self.error = "Multiplayer does not work on websites"
        pending = Pending(False)
        pending.finish(False)
        return pending

    def find_games(self, *_, **__):
        pending = Pending([])
        pending.finish([])
        return pending

    def on(self, name, function):
        return self._handlers.setdefault(name, Signal()).connect(function)

    def to_server(self, name, data=None):
        if name in self._handlers:
            self._handlers[name].fire(self.me, data)

    to_all = to_server

    def to_player(self, player, name, data=None):
        self.to_server(name, data)

    def step(self, seconds):
        pass

    def leave(self):
        pass


# Before the script runtime is imported: these two would need Qt.
for _name, _names in (("web", (Http, Pending)), ("network", (Network,))):
    _module = types.ModuleType(f"pyengine.runtime.{_name}")
    _module.__dict__.update({kind.__name__: kind for kind in _names})
    sys.modules[_module.__name__] = _module

from pyengine.website import scene  # noqa: E402
from pyengine.runtime import hearing  # noqa: E402
from pyengine.runtime.input import Input  # noqa: E402
from pyengine.runtime.mouse import click  # noqa: E402
from pyengine.runtime.cameras import DRAG, LOCKED, turn  # noqa: E402
from pyengine.runtime.scripting import Runtime  # noqa: E402
from pyengine.runtime.simulation import Simulation  # noqa: E402
from pyengine.runtime.physics2d import STEP  # noqa: E402
from pyengine.core import Camera3D, Sound, Window  # noqa: E402


class Store:
    """save_data and load_data, kept by the browser."""

    def __init__(self, keep):
        self.keep = keep  # like a dict

    def load(self, key, default=None):
        found = self.keep.get(key)
        return default if found is None else json.loads(found)

    def save(self, key, value):
        self.keep[key] = json.dumps(value, allow_nan=False)


class Audio:
    """Sound objects become orders for the page."""

    def __init__(self):
        self.orders, self.playing = [], set()
        self.ears, self.right, self.wide, self.mixed = None, (1.0, 0.0, 0.0), 0.0, {}

    def _heard(self, sound):
        """[volume, pan or None for a sound without a place]."""
        side = None if hearing.place(sound) is None else \
            round(hearing.pan(sound, self.ears, self.right, self.wide), 2)
        return [round(hearing.loudness(sound, self.ears), 2), side]

    def hear(self, ears, right=(1.0, 0.0, 0.0), wide=0.0):
        self.ears, self.right, self.wide = ears, right, wide

    def changes(self):
        """The orders since the last frame, with new volumes and sides."""
        for sound in self.playing:
            heard = self._heard(sound)
            if self.mixed.get(sound) != heard:
                self.mixed[sound] = heard
                self.orders.append(["mix", sound.id, *heard])
        orders, self.orders = self.orders, []
        return orders

    def play(self, sound):
        self.playing.add(sound)
        self.mixed[sound] = heard = self._heard(sound)
        self.orders.append(["play", sound.id, sound.file, *heard, bool(sound.looped),
                            max(0.25, min(4.0, sound.speed))])

    def stop(self, sound):
        self.playing.discard(sound)
        self.orders.append(["stop", sound.id])

    def is_playing(self, sound):
        return sound in self.playing

    def close(self):
        self.playing.clear()


class _Point:
    def __init__(self, x, y):
        self.x, self.y = (lambda: x), (lambda: y)


class _World:
    """What mouse.click wants to know of the window showing the world."""

    def __init__(self, player, window):
        self.game, self.kind = player.game, player.kind
        self.renderer = types.SimpleNamespace(**({"sky_mesh": 1} if self.kind == "3d" else {}))
        self.size = player.size(window)

    def devicePixelRatioF(self):
        return 1

    def width(self):
        return self.size[0]

    def height(self):
        return self.size[1]

    def view(self):
        return scene.view(self.game, self.kind, *self.size)


class Player:
    def __init__(self, folder, output=print, keep=None):
        self.game, self.kind = load_project(Path(folder))
        self.input, self.output = Input(), []
        self._say = output
        self.runtime = Runtime(self.game, self._later, self._print,
                               Store({} if keep is None else keep), self.input)
        self.audio = self.runtime.audio = Sound.backend = Audio()
        self.loop = Simulation(self.game, self.runtime)
        self.runtime.loop = self.loop
        self.timers, self.time, self.owed = [], 0.0, 0.0
        self.sent, self.painter = {}, scene.Painter(Path(folder))
        self.sizes, self.drag, self.pressed = {}, None, None
        self.runtime.start()

    def _print(self, line):
        self.output.append(line)
        self._say(line)

    def _later(self, seconds, function):
        self.timers.append((self.time + seconds, function))

    def size(self, window):
        """A window's size in the page's pixels."""
        return self.sizes.get(window.id, (window.width, window.height))

    def _advance(self, seconds):
        self.owed = min(self.owed + seconds, 5 * STEP)
        while self.owed >= STEP:
            self.owed -= STEP
            self.time += STEP
            due = [t for t in self.timers if t[0] <= self.time]
            self.timers = [t for t in self.timers if t[0] > self.time]
            for _, function in due:
                self._safely(function)
            self._safely(self.loop.step)

    def _safely(self, function, *values):
        try:
            function(*values)
        except Exception as error:
            self.runtime.report(error)

    def frame(self, events, seconds):
        """events: JSON from the page. Returns JSON of what to show."""
        for event in json.loads(events):
            self._safely(self._event, event)
        self._advance(seconds)
        shown = self.painter.frame(self)
        shown["sounds"] = self.audio.changes()
        shown["log"], self.output = self.output, []
        return json.dumps(shown, separators=(",", ":"))

    def _event(self, event):
        kind = event["t"]
        if kind == "blur":
            self.input.clear()
            return
        if kind in ("keydown", "keyup"):
            (self.input.press if kind == "keydown" else self.input.release)(event["k"])
            if kind == "keydown":
                for window in self.game.gui.children:
                    if isinstance(window, Window):
                        window.key_pressed.fire(" " if event["typed"] == "Space" else event["typed"])
            return
        if kind == "lock":
            self.input.mouse.locked, self.input.mouse.is_down = event["on"], False
            return
        node = next((n for n in self.game.gui.descendants() if n.id == event.get("id")), None)
        if node is None:
            return
        if kind == "size":
            self.sizes[node.id] = (max(1, event["w"]), max(1, event["h"]))
        elif kind == "click":
            node.clicked.fire()
        elif kind == "text" and not node.read_only:
            node.text = event["v"][:node.max_length] if node.max_length > 0 else event["v"]
        elif kind == "submit":
            node.submitted.fire()
        elif kind == "check":
            node.checked = event["v"]
            node.toggled.fire(node.checked)
        elif kind == "slide":
            value = event["v"]
            if node.step > 0:
                value = min(node.maximum, round(node.minimum + round(
                    (value - node.minimum) / node.step) * node.step, 9))
            if value != node.value:
                node.value = value
                node.moved.fire(value)
        elif kind == "cell":
            node.set(event["ref"], event["v"])
        elif kind == "choose":
            node.cell_selected.fire(event["ref"])
        elif kind in ("down", "move", "up", "wheel", "look"):
            self._pointer(kind, node, event)

    def _pointer(self, kind, window, event):
        """The mouse over the world: looking around in 3D, and clicking on things."""
        camera = scene.current(self.game.workspace) if self.kind == "3d" else None
        camera = camera if isinstance(camera, Camera3D) else None
        if kind == "wheel":
            if camera is not None and camera.can_zoom:
                camera.distance = max(camera.closest, min(camera.farthest,
                                      camera.distance * 0.9 ** -math.copysign(1, event["d"])))
            return
        if kind == "look":
            if camera is not None:
                turn(camera, event["dx"], event["dy"], LOCKED)
            return
        x, y = event["x"], event["y"]
        if self.input.mouse.locked:  # the crosshair is in the middle
            width, height = self.size(window)
            x, y = width / 2, height / 2
            if kind == "down":
                self.input.mouse.is_down = True
            elif kind == "up":
                self.input.mouse.is_down = False
                click(self.input.mouse, _World(self, window), _Point(x, y))
            return
        self.input.mouse.move(_Point(x, y))
        if kind == "down":
            self.drag = self.pressed = (x, y)
            self.input.mouse.is_down = True
        elif kind == "move" and self.drag is not None and camera is not None and camera.can_turn:
            (dx, dy), self.drag = (x - self.drag[0], y - self.drag[1]), (x, y)
            turn(camera, dx, dy, DRAG)
        elif kind == "up":
            self.drag, self.input.mouse.is_down = None, False
            if self.pressed and abs(x - self.pressed[0]) + abs(y - self.pressed[1]) < 5:
                if window.show_world:
                    click(self.input.mouse, _World(self, window), _Point(x, y))
            self.pressed = None
