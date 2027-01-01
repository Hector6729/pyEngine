"""Odd values in Properties must never end the program."""

import subprocess
import sys
from pathlib import Path

import pytest

from pyengine.core import Part, Terrain

CHECK = """
from pyengine.core import Game, Sprite, Vector2
from pyengine.runtime.physics2d import Physics2D
game = Game()
Sprite("ground", game.workspace, size=Vector2(400, 20), physics="static", friction=-1.0)
box = Sprite("box", game.workspace, position=Vector2(0, 40), physics="dynamic", bounce=-2.0)
physics = Physics2D(game)
for _ in range(90):
    physics.step()
assert 0 < box.position.y < 40, box.position
print("fine")
"""


def test_negative_friction_in_2d_does_not_end_the_program():
    # In its own program, because the physics library would take this one down with it.
    done = subprocess.run([sys.executable, "-c", CHECK], capture_output=True, text=True,
                          cwd=Path(__file__).resolve().parents[1], timeout=60)
    assert done.returncode == 0 and "fine" in done.stdout, done.stderr[-500:]


@pytest.mark.parametrize("text", ["hello", "1 2 x", "nan", "1 inf"])
def test_terrain_heights_must_be_numbers(text):
    land = Terrain("land")
    with pytest.raises(ValueError, match="numbers"):
        land.heights = text
    land.heights = "1 2 -3.5"
    assert land.grid()[:4] == [1.0, 2.0, -3.5, 0.0]


@pytest.mark.parametrize("text", ["hello", "[1]", "{", "5"])
def test_attributes_say_what_they_look_like(text):
    with pytest.raises(ValueError, match="health"):
        Part("p").attributes = text
