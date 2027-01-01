import shutil

import pytest

from pyengine.core import Game, Part, Script, Vector3
from pyengine.runtime import native_scripts
from pyengine.runtime.scripting import Runtime

pytestmark = pytest.mark.skipif(shutil.which("cc") is None, reason="no C compiler")

PYTHON = """count = 0.0
door = game.workspace.find("door")

def step(dt):
    global count
    count += 1.0
    door.position = Vector3(count, 0, 0)

def hit(other):
    print("hit " + other.name)

door.touched.connect(hit)
game.workspace.before_step.connect(step)
print("ready")
"""
COMPILED = """count: float = 0.0

def start() -> None:
    def hit(other) -> None:
        print("hit " + other.name)
    game.workspace.find("door").touched.connect(hit)
    print("ready")

def step(dt: float) -> None:
    global count
    count += 1.0
    game.workspace.find("door").position = Vector3(count, 0, 0)
"""
C = """#include <stdio.h>
#include "engine.h"
static const Engine *api;
static double count = 0;

static void hit(Node other) {
    char name[64], text[80];
    api->get_text(other, "name", name, sizeof name);
    snprintf(text, sizeof text, "hit %s", name);
    api->print(text);
}

void start(const Engine *engine) {
    api = engine;
    engine->connect(engine->find("Workspace/door"), "touched", hit);
    engine->print("ready");
}

void step(const Engine *engine, double dt) {
    count += 1;
    engine->set3(engine->find("Workspace/door"), "position", count, 0, 0);
}
"""


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PYENGINE_CACHE", str(tmp_path / "cache"))


def play(source, **properties):
    game, output = Game(), []
    door = Part("door", game.workspace, anchored=True)
    ball = Part("ball", game.workspace, anchored=True)
    Script("s", game.scripts, source=source, **properties)
    runtime = Runtime(game, lambda seconds, fn: None, output.append)
    runtime.start()
    for _ in range(3):
        game.workspace.before_step.fire(1 / 60)
    door.touched.fire(ball)
    runtime.stop()
    return door, [line for line in output if not line.startswith("---")]


@pytest.mark.parametrize("source, properties", [
    (PYTHON, {}), (COMPILED, {"compiled": True}), (C, {"language": "c"})],
    ids=["python", "compiled", "c"])
def test_the_same_script_does_the_same_in_all_three_kinds(source, properties):
    door, output = play(source, **properties)
    assert output == ["ready", "hit ball"]
    assert door.position == Vector3(3, 0, 0)


@pytest.mark.parametrize("source, properties, expected", [
    ('#include "engine.h"\nvoid start(const Engine *e) {\n  oops;\n}\n', {"language": "c"},
     "line 3"),
    ('def start() -> None:\n    x: int = "no"\n', {"compiled": True}, "line 2"),
    ("def start() -> None:\n    print(1 // 0)\n", {"compiled": True}, "ZeroDivisionError"),
    ('#include "engine.h"\nvoid start(const Engine *e) {\n  e->set(0, "x", 1);\n}\n',
     {"language": "c"}, "no such object"),
    ("x = 1\n", {"compiled": True}, "needs def start()"),
])
def test_mistakes_are_reported(source, properties, expected):
    _, output = play(source, **properties)
    assert output and output[0].startswith("Error") and expected in "\n".join(output), output


def test_built_files_are_reused(monkeypatch):
    script = Script("s", language="c", source='#include "engine.h"\nvoid start(const Engine *e) {}\n')
    first = native_scripts.build(script)
    monkeypatch.setattr(native_scripts.subprocess, "run", None)  # must not compile again
    assert native_scripts.build(script) == first
