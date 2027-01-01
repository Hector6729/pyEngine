"""A Character looks like a person and moves like one."""

import math

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import Character, Color, Controller, Game, Part, Vector3, load_project, save_project
from pyengine.editor.model import can_parent
from pyengine.runtime.figure import BOXES, limbs
from pyengine.runtime.math3d import View, rotation_axes
from pyengine.runtime.render3d import Renderer3D


def walk(character, seconds, start=0.0, **settings):
    """Let time pass for it, 60 times a second, and return the last pose."""
    for name, value in settings.items():
        setattr(character, name, value)
    for frame in range(round(seconds * 60) + 1):
        boxes = limbs(character, False, start + frame / 60)
    return boxes


def standing():
    character = Character(position=Vector3(1, 2, 2))
    character._grounded = True
    return character


def facing(box):
    return rotation_axes(box.rotation)[1]


def test_it_fills_its_box_when_standing():
    character = standing()
    boxes = limbs(character, True, 0)
    low, high = ([pick(at + side * size / 2 for at, size in zip(*axis)) for axis in zip(
        zip(*(b.position for b in boxes)), zip(*(b.size for b in boxes)))]
        for pick, side in ((min, -1), (max, 1)))
    assert low[2] == pytest.approx(0), "feet on the floor"
    assert high[2] == pytest.approx(4, abs=0.05)
    assert low[0] > -0.01 and high[0] < 2.01 and low[1] > 0.99 and high[1] < 3.01


def test_it_faces_where_it_walks_and_swings_opposite_limbs():
    character = standing()
    boxes = walk(character, 1.0, velocity=Vector3(14, 0, 0))
    assert facing(boxes[0]) == pytest.approx((1, 0, 0), abs=0.02)
    widest, start = 0.0, 1.0
    for frame in range(60):
        boxes = limbs(character, False, start + frame / 60)
        tilts = [rotation_axes(b.rotation)[2] for b in boxes]
        left_arm, right_arm, left_leg, right_leg = (tilts[i][0] for i in (6, 7, 8, 9))
        assert left_arm == pytest.approx(-right_arm, abs=1e-3) == pytest.approx(right_leg, abs=1e-3)
        widest = max(widest, abs(left_leg))
    assert 0.4 < widest < 0.8
    assert character.rotation == Vector3(), "only its look turns"


def test_it_stops_and_jumps():
    character = standing()
    walk(character, 1.0, velocity=Vector3(0, 14, 0))
    boxes = walk(character, 1.0, 1.0, velocity=Vector3())
    assert rotation_axes(boxes[6].rotation)[2] == pytest.approx((0, 0, 1), abs=0.02)
    character._grounded = False
    boxes = walk(character, 1.0, 2.0, velocity=Vector3(0, 0, 5))
    assert boxes[6].position.z > boxes[0].position.z + 1, "arms up"


def test_rotation_counts_when_it_does_not_turn_by_itself():
    character = standing()
    character.faces_movement = False
    boxes = walk(character, 0.5, velocity=Vector3(14, 0, 0), rotation=Vector3(0, 0, 180))
    assert facing(boxes[0]) == pytest.approx((0, -1, 0), abs=0.01)
    character = standing()
    boxes = walk(character, 0.1, rotation=Vector3(0, 0, 90))
    assert facing(boxes[0]) == pytest.approx((-1, 0, 0), abs=0.01), "a script can turn it"


def test_anchored_ones_moved_by_a_script_walk_too():
    character = standing()
    character.anchored = True
    for frame in range(30):
        character.position = character.position + Vector3(0, -0.2, 0)
        boxes = limbs(character, False, frame / 60)
    assert facing(boxes[0]) == pytest.approx((0, -1, 0), abs=0.1)
    assert character._pose.stride > 0.5


def test_drawing_outlining_and_saving(tmp_path):
    QApplication.instance() or QApplication([])
    game = Game()
    who = Character("Who", game.workspace, color=Color(0, 0, 255), skin=Color(255, 255, 0))
    Controller("Controller", who)
    view = View((0, 0, 0), 6, 0, 0, 50, 120, 120)
    plain = Renderer3D(still=True).render(game, view)
    assert plain.pixelColor(60, 62).blue() > 60 > plain.pixelColor(60, 62).red()
    assert Renderer3D(still=True).render(game, view, 1.0, [who]) != plain
    who.transparency = 1.0
    empty = Renderer3D(still=True).render(game, view, 1.0, [who])
    assert empty.pixelColor(60, 62) == empty.pixelColor(5, 62)
    save_project(game, tmp_path / "g", "3d")
    again = load_project(tmp_path / "g")[0].workspace.find("Who")
    assert type(again) is Character and again.skin == Color(255, 255, 0)
    assert can_parent(Part, again) and len(BOXES) == 10
    assert not math.isnan(sum(limbs(again, False, 0)[0].position))
