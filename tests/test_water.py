"""Water, stairs, health and first-person view."""

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import (Camera3D, Character, Color, Controller, Game, Part, Vector3, Water,
                           load_project, save_project)
from pyengine.runtime.input import Input
from pyengine.runtime.render3d import Renderer3D
from pyengine.runtime.world_qt import GameLoop, World3DWidget


class Clock:  # stands in for the scripts
    external_clock = False

    def __init__(self):
        self.input = Input()

    def advance_tweens(self, _):
        pass


@pytest.fixture
def run():
    QApplication.instance() or QApplication([])
    game = Game()
    world = World3DWidget(game, Renderer3D())
    world.resize(160, 120)
    loop = GameLoop(game, world, Clock())

    def steps(count, *keys):
        loop.runtime.input.held = set(keys)
        for _ in range(count):
            loop.step()
    steps.game, steps.world, steps.loop = game, world, loop
    return steps


def block(game, at, size, **more):
    return Part("Block", game.workspace, position=Vector3(*at), size=Vector3(*size),
                **{"anchored": True, **more})


def hero(game, at=(0, 0, 2)):
    who = Character("Player", game.workspace, position=Vector3(*at))
    return who, Controller("Controller", who)


@pytest.mark.parametrize("tumbles", [False, True])
def test_light_things_float_and_heavy_ones_sink(run, tumbles):
    block(run.game, (0, 0, -0.5), (40, 40, 1))
    Water("Lake", run.game.workspace, position=Vector3(0, 0, 5), size=Vector3(40, 40, 10))
    cork = block(run.game, (-5, 0, 5), (2, 2, 2), anchored=False, tumbles=tumbles)
    stone = block(run.game, (5, 0, 5), (2, 2, 2), anchored=False, tumbles=tumbles, density=4.0)
    run(600)
    assert 9.2 < cork.position.z < 10.2 and abs(cork.velocity.z) < 0.5
    assert stone.position.z == pytest.approx(1, abs=0.1)
    assert cork.in_water == pytest.approx(2 / 3, abs=0.1) and stone.in_water > 0.98


def test_swimming_up_and_climbing_out(run):
    block(run.game, (0, 0, -0.5), (60, 60, 1))
    block(run.game, (0, 20, 5), (40, 20, 10))
    Water("Lake", run.game.workspace, position=Vector3(0, 0, 4.5), size=Vector3(20, 20, 9))
    who, _ = hero(run.game)
    run(20)
    assert who.in_water == 1
    run(110, "Space", "W")
    run(60)
    assert who.grounded and who.position.y > 10, "on the bank"


def test_walking_up_stairs_but_not_walls(run):
    block(run.game, (0, 0, -0.5), (40, 40, 1))
    for i in range(5):
        block(run.game, (0, 5 + i * 2, (i + 1) / 2), (8, 2, i + 1.0))
    who, steering = hero(run.game)
    run(45, "W")
    run(40)
    assert who.position.y > 9 and who.position.z > 4, "walked up"
    assert who.grounded and getattr(who, "_raised", 0) == 0
    who.position = Vector3(0, 0, 2)
    steering.step_height = 0.5
    run(60, "W")
    assert who.position.z == pytest.approx(2, abs=0.01) and who.position.y < 3.01


def test_a_low_ceiling_stops_a_climb(run):
    block(run.game, (0, 0, -0.5), (40, 40, 1))
    block(run.game, (0, 6, 0.5), (8, 4, 1))
    block(run.game, (0, 6, 5), (8, 4, 1))  # room for 3.5, and it is 4 tall
    who, _ = hero(run.game)
    run(60, "W")
    assert who.position.z == pytest.approx(2, abs=0.01)


def test_health_dying_and_coming_back(run):
    block(run.game, (0, 0, -0.5), (40, 40, 1))
    who, steering = hero(run.game)
    died, back = [], []
    steering.died.connect(lambda: died.append(1))
    steering.respawned.connect(lambda: back.append(1))
    steering.respawn_after = 0.5
    run(60, "W")
    place = who.position
    steering.take_damage(30)
    assert steering.health == 70 and steering.alive
    steering.take_damage(-500)
    assert steering.health == 100
    steering.take_damage(500)
    assert steering.health == 0 and not steering.alive
    run(20, "W")
    assert died == [1] and back == [] and who.position.y - place.y < 1.5, "it slid to a stop"
    run(15)
    assert back == [1] and steering.health == 100
    assert tuple(who.position) == pytest.approx((0, 0, 2), abs=0.1)
    steering.respawn_after = 0.0
    steering.take_damage(100)
    run(120)
    assert died == [1, 1] and back == [1], "stays down"


def test_looking_out_of_the_eyes(run):
    who, _ = hero(run.game)
    camera = Camera3D("Camera", run.game.workspace, target=who, first_person=True, pitch=0.0)
    view = run.world.view()
    assert view.eye == pytest.approx((0, 0, 3.6)) and view.hidden is who
    camera.yaw = 90.0
    camera.pitch = -60.0
    assert run.world.view().eye == pytest.approx((0, 0, 3.6)), "the head stays put"


def test_a_health_bar_and_water_are_drawn_and_saved(run, tmp_path):
    who, steering = hero(run.game)
    Camera3D("Camera", run.game.workspace, target=who, distance=12.0)
    plain = run.world.grab().toImage()
    steering.health = 50.0
    assert run.world.grab().toImage() != plain
    pool = Water("Pool", run.game.workspace, size=Vector3(60, 60, 60), transparency=0.1,
                 color=Color(0, 0, 255))
    image = run.world.grab().toImage()  # the camera is in it
    spot = image.pixelColor(5, 5)
    assert spot.blue() > 180 > spot.red()
    save_project(run.game, tmp_path / "g", "3d")
    again = load_project(tmp_path / "g")[0].workspace.find("Pool")
    assert type(again) is Water and again.material == "water" and again.anchored
    with pytest.raises(ValueError):
        pool.material = "grass"
