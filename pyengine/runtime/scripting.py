"""Runs project scripts. Scripts are ordinary Python and are NOT sandboxed."""

import ast
import inspect
import math
import random
import tempfile
import traceback
import types
from pathlib import Path

from pyengine import core
from pyengine.core import (Instance, ModuleScript, Script, Signal, Sound, Storage, UDim2, Vector2,
                           Vector3)

from . import native_scripts
from .api import Timer, overlap, raycast, tagged
from .controls import respawn
from . import prompts
from .data import DataStore
from .files import Files
from .input import Input
from .network import Network
from .pathfinding import find_path
from .tweens import Tween
from .web import Http, Pending


# Every kind of object a script can make, plus the value types.
_SCRIPT_CLASSES = [kind for name, kind in sorted(Instance.classes.items())
                   if name not in ("Game", "Workspace", "Lighting", "Gui", "Scripts", "Storage",
                                   "Assets", "Instance", "LightingEffect")]
_SCRIPT_CLASSES += [UDim2, Vector2, Vector3, core.Color]
FRAME = 1 / 60


class _Wait:
    def __init__(self, seconds):
        self.seconds = seconds

    def __await__(self):
        yield self


def wait(seconds):
    """Use as: await wait(1). The window stays responsive meanwhile."""
    return _Wait(max(0.0, float(seconds)))


class Runtime:
    def __init__(self, game, call_later, output=print, data=None, input_state=None):
        """call_later(seconds, function) comes from whatever runs the event loop."""
        self.game = game
        self.output = output
        self.call_later = call_later
        self.input = input_state or Input()
        self._reported = set()
        self.data = DataStore(game.id) if data is None else data
        self.running = False
        self._modules = {}
        self._bridges = []  # what running C scripts hold on to
        self._tasks = set()
        self._owners = {}  # coroutine -> the script it came from
        self.tweens = []  # tweens and timers: anything that moves on with time
        self.elapsed = 0.0  # seconds the game has been running
        self.audio = None  # set by the player
        self.external_clock = False  # True when a game loop calls advance_tweens
        self._ticking = False
        self.role = "alone"  # "client" when it starts by joining, "dedicated" with no player
        self._started = set()  # scripts that have run
        self.files = Files(self.data.path.with_suffix("")) if hasattr(self.data, "path") else \
            Files(Path(tempfile.gettempdir()) / f"pyengine-files-{game.id}")
        self.http, self.network = Http(), Network(self)

    def tween(self, target, seconds, easing="smooth", **goals):
        """tween(part, 2, position=Vector3(0, 5, 0)). Can be awaited."""
        tween = Tween(target, seconds, easing, goals)
        self.tweens.append(tween)
        self._tick_later()
        return tween

    def after(self, seconds, function):
        """after(2, door.destroy) runs it once; returns something with cancel()."""
        return self._timer(seconds, function, False)

    def every(self, seconds, function):
        """every(1, spawn_enemy) runs it again and again until cancelled."""
        return self._timer(seconds, function, True)

    def _timer(self, seconds, function, repeat):
        if not callable(function):
            raise TypeError("give the function itself, such as after(1, door.destroy)")
        owner = getattr(function, "__globals__", {}).get("script")
        timer = Timer(seconds, function, repeat, owner)
        self.tweens.append(timer)
        self._tick_later()
        return timer

    def _tick_later(self):
        if self.running and not self.external_clock and not self._ticking and self.tweens:
            # Without a game loop, time only counts while something is waiting on it.
            self._ticking = True
            self.call_later(FRAME, self._tick)

    def _tick(self):
        self._ticking = False
        if self.running:
            self.advance_tweens(FRAME)
            self._tick_later()

    def advance_tweens(self, dt):
        self.elapsed += dt
        for tween in list(self.tweens):
            try:
                finished = tween.done or tween.advance(dt)
            except Exception as error:
                self.report(error)
                finished = tween.done = True
            if finished and tween in self.tweens:
                self.tweens.remove(tween)
                tween.completed.fire()

    def start(self):
        self.running = True
        self.input.key_down.connect(self._prompt_key)
        self._previous = Signal.error_handler, Signal.coroutine_handler
        Signal.error_handler = self.report
        Signal.coroutine_handler = self.spawn
        self._previous_arrival, Instance._arrival = Instance._arrival, self._arrived
        nodes = list(self.game.descendants())
        for kind in (Script, (Sound, core.Animation)):
            for node in nodes:
                if isinstance(node, kind):
                    self._begin(node)

    def _begin(self, node):
        """Start a script, sound or animation, if it is to start by itself."""
        if node._destroyed or node in self._started or self._stored(node):
            return
        self._started.add(node)
        if type(node) is Script:
            skipped = {"client": "server", "dedicated": "players"}.get(self.role)
            if node.enabled and node.runs_on != skipped:
                self._run(node)
        elif isinstance(node, (Sound, core.Animation)) and node.autoplay:
            node.play()

    def _arrived(self, node):
        """Something came into the game while it runs, such as a copy of an enemy."""
        if self._previous_arrival is not None:
            self._previous_arrival(node)
        found = [n for n in (node, *node.descendants())
                 if isinstance(n, (Script, Sound, core.Animation)) and n not in self._started]
        if found and self._inside(node):
            # At the next step: whoever made it may still be placing it.
            self.after(0, lambda: [self._begin(n) for n in found
                                   if not n._destroyed and self._inside(n)])

    def _inside(self, node):
        while node.parent is not None:
            node = node.parent
        return node is self.game

    def _prompt_key(self, key):
        prompts.press(self.game.workspace, key)

    def stop(self):
        if not self.running:
            return
        self.network.leave()
        self.http.close()
        Instance._arrival = self._previous_arrival
        self.input.key_down.disconnect(self._prompt_key)
        self.input.clear()
        self.tweens.clear()
        if self.audio is not None:
            self.audio.close()
            Sound.backend = None
            self.audio = None
        self.running = False
        Signal.error_handler, Signal.coroutine_handler = self._previous
        for task in self._tasks:
            task.close()
        self._tasks.clear()

    @staticmethod
    def _stored(node):
        while node is not None:
            if isinstance(node, Storage):
                return True
            node = node.parent
        return False

    def _print(self, *values, sep=" ", end="\n"):
        self.output(sep.join(map(str, values)) + ("" if end == "\n" else end))

    def report(self, error):
        frames = traceback.extract_tb(error.__traceback__)
        where = next((f"{f.filename}, line {f.lineno}: " for f in reversed(frames)
                      if f.filename.startswith("script ")), "")
        message = f"Error: {where}{type(error).__name__}: {error}"
        if message not in self._reported:  # a broken per-frame handler must not flood Output
            self._reported.add(message)
            self.output(message)

    def _globals(self, script):
        return {"__name__": script.name, "script": script, "game": self.game,
                "wait": wait, "print": self._print, "require": self.require,
                "save_data": self.data.save, "load_data": self.data.load, "input": self.input,
                "math": math, "tween": self.tween, "random": random, "mouse": self.input.mouse,
                "after": self.after, "every": self.every, "now": lambda: self.elapsed,
                "raycast": lambda origin, direction, distance=1000.0, ignore=(): raycast(
                    self.game.workspace, origin, direction, distance, ignore),
                "overlap": lambda position, size: overlap(self.game.workspace, position, size),
                "find_path": lambda start, goal, **options: find_path(
                    self.game.workspace, start, goal, **options),
                "respawn": lambda body: respawn(self.game, body),
                "files": self.files, "http": self.http, "network": self.network,
                "tagged": lambda tag: tagged(self.game, tag),
                **{kind.__name__: kind for kind in _SCRIPT_CLASSES}}

    def _compile(self, script, flags=0):
        return compile(script.source, f"script {script.name!r}", "exec", flags,
                       dont_inherit=True)

    def _run(self, script):
        if script.language != "python" or script.compiled:
            try:
                native_scripts.load(script, self)
            except native_scripts.CompileError as error:
                self.output(f"Error: script {script.name!r} was not started:\n{error}")
            except Exception as error:
                self.report(error)
            return
        try:
            code = self._compile(script, ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
            result = eval(code, self._globals(script))
        except Exception as error:
            self.report(error)
            return
        if inspect.iscoroutine(result):
            self.spawn(result, script)

    def require(self, module):
        """Run a ModuleScript once and return its names."""
        if not isinstance(module, ModuleScript):
            raise TypeError("require needs a ModuleScript")
        if module not in self._modules:
            names = self._globals(module)
            exec(self._compile(module), names)
            self._modules[module] = types.SimpleNamespace(**names)
        return self._modules[module]

    def spawn(self, coroutine, script=None):
        if script is None and coroutine.cr_frame is not None:
            script = coroutine.cr_frame.f_globals.get("script")
        self._owners[coroutine] = script
        self._tasks.add(coroutine)
        self._step(coroutine)

    def _step(self, task):
        if not self.running or task not in self._tasks:
            return
        if getattr(self._owners.get(task), "_destroyed", False):
            self._tasks.discard(task)
            task.close()
            return
        try:
            request = task.send(None)
            if isinstance(request, (Tween, Pending)):
                request.completed.connect(lambda: self._step(task))
                return
            if not isinstance(request, _Wait):
                raise RuntimeError("scripts can only await wait(...), tweens, http and network, or other script functions")
        except StopIteration:
            self._tasks.discard(task)
        except Exception as error:
            self._tasks.discard(task)
            task.close()
            self.report(error)
        else:
            resume = lambda: self._step(task)  # noqa: E731
            if self.external_clock:  # game time, so a stall does not eat the wait
                self.tweens.append(Timer(request.seconds, resume, False))
            else:
                self.call_later(request.seconds, resume)
