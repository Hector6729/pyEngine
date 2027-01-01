"""Scripts that are compiled before they run: C with the computer's C compiler, and Python with
mypyc. Both define start() and, if wanted, step(dt).

Built files are kept in a private cache, named after their source. A built app carries its
own and needs no compiler."""

import ctypes
import hashlib
import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import traceback
from pathlib import Path

from pyengine import core, frozen

HEADER = Path(__file__).resolve().parents[1] / "native" / "engine.h"
TIMEOUT = 120  # seconds a compiler may take
# Names a compiled Python script may use. Kept to one line, so line numbers are off by one.
NAMES = ("game", "script", "wait", "print", "require", "save_data", "load_data", "input",
         "tween", "mouse", "after", "every", "now", "raycast", "overlap", "find_path",
         "respawn", "tagged")


class CompileError(Exception):
    pass


def cache_folder():
    return Path(os.environ.get("PYENGINE_CACHE") or Path.home() / ".cache" / "pyengine")


def prelude():
    classes = [n for n in dir(core) if isinstance(getattr(core, n), type)
               and not issubclass(getattr(core, n), BaseException)]
    names = [f"{n}: Any" for n in (*NAMES, *classes)]
    return "; ".join(["from typing import Any", "import math", "import random", *names]) + "\n"


def _text(script):
    return script.source if script.language == "c" else prelude() + script.source


def module_name(script):
    inputs = _text(script) + sys.version + script.language
    if script.language == "c":
        inputs += HEADER.read_text(encoding="utf-8")
    return "pe_" + hashlib.sha256(inputs.encode()).hexdigest()[:20]


def _suffix(script):
    return ".so" if script.language == "c" else sysconfig.get_config_var("EXT_SUFFIX")


def _run(command, folder, script):
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True,
                              timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise CompileError("the compiler took too long") from None
    if done.returncode:
        found = []
        for line in (done.stdout + done.stderr).splitlines():
            match = re.search(r"\.(c|py):(\d+):(?:\d+:)? (?:fatal )?error: (.*)", line)
            if match:
                number = int(match[2]) - (match[1] == "py")
                found.append(f"script {script.name!r}, line {number}: {match[3]}")
        raise CompileError("\n".join(found[:5]) or (done.stderr or done.stdout).strip()[-600:])


def build(script, folder=None, tell=lambda line: None):
    """Compile if needed, and return the built file. tell() hears when that takes a while."""
    folder = Path(folder or cache_folder())
    name = module_name(script)
    built = folder / (name + _suffix(script))
    if built.is_file():
        return built
    if getattr(sys, "frozen", False) and not os.environ.get("PYENGINE_MAY_COMPILE"):
        raise CompileError("this app was built without this script")
    compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if compiler is None:
        raise CompileError("no C compiler found. On a Mac run: xcode-select --install")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    tell(f"--- Compiling {script.name} ---")
    if script.language == "c":
        source = folder / (name + ".c")
        source.write_text(script.source, encoding="utf-8")
        shutil.copyfile(HEADER, folder / "engine.h")
        _run([compiler, "-O2", "-shared", "-fPIC", "-I", ".", "-o", built.name, source.name,
              "-lm"], folder, script)
    else:
        python = frozen.python_with("mypyc", "setuptools")
        if python is None or (python == sys.executable and not (
                importlib.util.find_spec("mypyc") and importlib.util.find_spec("setuptools"))):
            raise CompileError("compiled Python needs mypy. In Terminal run:\n"
                               "python3 -m pip install mypy setuptools")
        (folder / (name + ".py")).write_text(_text(script), encoding="utf-8")
        _run([python, "-m", "mypyc", name + ".py"], folder, script)
    if not built.is_file():
        raise CompileError("the compiler made no file")
    return built


def _find_built(script, tell):
    shipped = getattr(sys, "_MEIPASS", None)
    if shipped and not os.environ.get("PYENGINE_MAY_COMPILE"):  # only an exported app uses files that came with the project
        return build(script, Path(shipped) / "project" / "compiled")
    return build(script, tell=tell)


def load(script, runtime):
    """Build, load and start one compiled script."""
    built = _find_built(script, runtime.output)
    if script.language == "c":
        _start_c(script, runtime, built)
    else:
        _start_python(script, runtime, built)


def _guarded(runtime, script, function):
    def call(*args):
        try:
            return function(*args)
        except Exception as error:
            where = next((f"script {script.name!r}, line {f.lineno - 1}: " for f in
                          reversed(traceback.extract_tb(error.__traceback__))
                          if Path(f.filename).stem.startswith("pe_")), "")
            message = f"Error: {where}{type(error).__name__}: {error}"
            if message not in runtime._reported:
                runtime._reported.add(message)
                runtime.output(message)
    return call


def _on_step(runtime, script, step):
    signal = runtime.game.workspace.before_step

    def run(dt):
        if not script._destroyed:
            step(dt)

    signal.connect(_guarded(runtime, script, run))


def _start_python(script, runtime, built):
    name = built.name.split(".")[0]
    module = sys.modules.get(name)
    if module is None:
        loader = importlib.machinery.ExtensionFileLoader(name, str(built))
        spec = importlib.util.spec_from_file_location(name, built, loader=loader)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        loader.exec_module(module)
    given = runtime._globals(script)
    given.pop("__name__")
    module.__dict__.update(given)
    if not hasattr(module, "start") and not hasattr(module, "step"):
        raise CompileError("a compiled script needs def start() or def step(dt)")
    if hasattr(module, "start"):
        _guarded(runtime, script, module.start)()
    if hasattr(module, "step"):
        _on_step(runtime, script, module.step)


# -- C -----------------------------------------------------------------------------------
_HANDLER = ctypes.CFUNCTYPE(None, ctypes.c_int)
_DOUBLES = ctypes.POINTER(ctypes.c_double)
_TEXT, _INT, _NUMBER = ctypes.c_char_p, ctypes.c_int, ctypes.c_double
_FUNCTIONS = (  # in the order of engine.h: name, result, arguments
    ("parent", _INT, _INT), ("find", _INT, _TEXT), ("create", _INT, _TEXT, _INT),
    ("destroy", None, _INT), ("get", _NUMBER, _INT, _TEXT), ("set", None, _INT, _TEXT, _NUMBER),
    ("get3", None, _INT, _TEXT, _DOUBLES),
    ("set3", None, _INT, _TEXT, _NUMBER, _NUMBER, _NUMBER),
    ("set_text", None, _INT, _TEXT, _TEXT),
    ("get_text", _INT, _INT, _TEXT, ctypes.c_void_p, _INT), ("key", _INT, _TEXT),
    ("connect", None, _INT, _TEXT, _HANDLER), ("print", None, _TEXT))
_TYPES = {name: ctypes.CFUNCTYPE(result, *arguments)
          for name, result, *arguments in _FUNCTIONS}


class _Engine(ctypes.Structure):
    _fields_ = [("script", ctypes.c_int)] + [(name, _TYPES[name]) for name, *_ in _FUNCTIONS]


class _Bridge:
    """The engine as one C script sees it."""

    def __init__(self, script, runtime):
        self.script, self.runtime = script, runtime
        self.nodes, self.numbers = [None], {}
        self.keep = []  # C holds pointers to these
        table = _Engine(self.number(script))
        for name, *_ in _FUNCTIONS:
            function = _TYPES[name](self.safe(getattr(self, "c_" + name)))
            self.keep.append(function)
            setattr(table, name, function)
        self.table = table

    def safe(self, function):
        guarded = _guarded(self.runtime, self.script, function)

        def call(*args):
            result = guarded(*args)
            return 0 if result is None else result
        return call

    def number(self, node):
        if node is None:
            return 0
        if node not in self.numbers:
            self.numbers[node] = len(self.nodes)
            self.nodes.append(node)
        return self.numbers[node]

    def node(self, number):
        node = self.nodes[number] if 0 < number < len(self.nodes) else None
        if node is None or node._destroyed:
            raise ValueError("there is no such object")
        return node

    def read(self, number, name):
        node, name = self.node(number), name.decode()
        if name not in node.properties() and name != "grounded":
            raise AttributeError(f"{node.class_name} has no property {name!r}")
        return node, name, getattr(node, name)

    def c_parent(self, number):
        return self.number(self.node(number).parent)

    def c_find(self, path):
        node = self.runtime.game
        for name in path.decode().split("/"):
            node = node.find(name) if node is not None else None
        return self.number(node)

    def c_create(self, class_name, parent):
        kind = core.Instance.classes.get(class_name.decode())
        if kind is None:
            raise ValueError(f"there is no class {class_name.decode()!r}")
        return self.number(kind(parent=self.node(parent)))

    def c_destroy(self, number):
        self.node(number).destroy()

    def c_get(self, number, name):
        return float(self.read(number, name)[2])

    def c_set(self, number, name, value):
        node, name, old = self.read(number, name)
        setattr(node, name, bool(value) if isinstance(old, bool) else
                round(value) if isinstance(old, int) else value)

    def c_get3(self, number, name, out):
        for i, value in enumerate(list(self.read(number, name)[2])[:3]):
            out[i] = value

    def c_set3(self, number, name, x, y, z):
        node, name, old = self.read(number, name)
        if isinstance(old, core.Color):
            value = core.Color(*(max(0, min(255, round(c))) for c in (x, y, z)))
        elif isinstance(old, core.Vector2):
            value = core.Vector2(x, y)
        else:
            value = core.Vector3(x, y, z)
        setattr(node, name, value)

    def c_set_text(self, number, name, text):
        node, name, _ = self.read(number, name)
        setattr(node, name, text.decode("utf-8", "replace"))

    def c_get_text(self, number, name, out, room):
        data = str(self.read(number, name)[2]).encode()
        if out and room > 0:
            ctypes.memmove(out, data[:room - 1] + b"\0", min(len(data), room - 1) + 1)
        return len(data)

    def c_key(self, name):
        return int(self.runtime.input.is_down(name.decode()))

    def c_connect(self, number, event, handler):
        node, name = self.node(number), event.decode()
        signal = getattr(node, name, None)
        if not hasattr(signal, "connect"):
            raise AttributeError(f"{node.class_name} has no event {name!r}")
        function = _HANDLER(ctypes.cast(handler, ctypes.c_void_p).value)
        self.keep.append(function)

        def fired(*args):
            other = args[0] if args and isinstance(args[0], core.Instance) else None
            function(self.number(other))

        signal.connect(fired)

    def c_print(self, text):
        self.runtime.output(text.decode("utf-8", "replace"))


def _start_c(script, runtime, built):
    library = ctypes.CDLL(str(built))
    bridge = _Bridge(script, runtime)
    runtime._bridges.append(bridge)
    pointer = ctypes.byref(bridge.table)
    start, step = getattr(library, "start", None), getattr(library, "step", None)
    if start is None and step is None:
        raise CompileError("a C script needs void start(const Engine *engine)")
    if start is not None:
        start.argtypes, start.restype = [ctypes.c_void_p], None
        start(pointer)
    if step is not None:
        step.argtypes, step.restype = [ctypes.c_void_p, ctypes.c_double], None
        _on_step(runtime, script, lambda dt: step(pointer, dt))
