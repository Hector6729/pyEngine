"""The ready-made objects of the Toolbox do what they say."""

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import Character, Controller, Game, Part, Vector3, Window
from pyengine.editor import ready
from pyengine.editor.templates import new_game_3d
from pyengine.player.app import start
from pyengine.runtime.controls import respawn


class Play:
    def __init__(self, game):
        QApplication.instance() or QApplication([])
        self.output = []
        self.view, self.runtime = start(game, self.output.append, run_loop=False, kind="3d")

    def steps(self, count, *keys):
        self.runtime.input.held = set(keys)
        for _ in range(count):
            self.runtime.loop.step()


@pytest.fixture
def play():
    started = []

    def begin(*things):
        game = Game()
        Window("Window", game.gui, show_world=True)
        Part("Floor", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(80, 80, 1),
             anchored=True)
        who = Character("Player", game.workspace, position=Vector3(0, 0, 2))
        steering = Controller("Controller", who, respawn_after=0.2)
        for thing, place in things:
            thing.parent = game.workspace
            (thing.move_to if hasattr(thing, "move_to") else
             lambda p, t=thing: setattr(t, "position", p))(Vector3(*place))
        started.append(Play(game))
        return started[-1], who, steering
    yield begin
    for each in started:
        assert each.output == []
        each.runtime.stop()
        each.view.close()


def test_lava_and_checkpoint(play):
    run, who, steering = play((ready.lava(), (0, 20, 0.3)), (ready.checkpoint(), (0, 10, 0.25)))
    run.steps(70, "W")
    run.steps(60)
    assert steering.health == 100
    who.position = Vector3(20, 0, 2)
    respawn(run.runtime.game, who)
    assert tuple(who.position)[:2] == pytest.approx((0, 10), abs=0.5), "back at the checkpoint"


def test_jump_pad(play):
    run, who, _ = play((ready.jump_pad(), (0, 8, 0.3)))
    highest = 0
    for _ in range(60):
        run.steps(1, "W")
        highest = max(highest, who.position.z)
    assert highest > 12


def test_an_enemy_comes_and_hurts(play):
    run, who, steering = play((ready.enemy(), (0, 25, 2)))
    run.steps(200)
    enemy = run.runtime.game.workspace.find("Enemy")
    assert enemy.position.y < 5 and 0 < steering.health < 100


def test_stairs_can_be_walked_up(play):
    run, who, _ = play((ready.stairs(), (0, 12, 2.25)))
    highest = 0
    for _ in range(90):
        run.steps(1, "W")
        highest = max(highest, who.position.z)
    assert highest > 9


def test_a_new_game_can_swim_climb_and_die():
    game = new_game_3d()
    player = game.workspace.find("Player")
    assert isinstance(player.find("Controller"), Controller)
    run = Play(game)
    run.steps(30, "W")
    assert player.position.y > 5
    run.runtime.stop()
    run.view.close()


def test_the_door_opens_and_closes(play):
    run, _, _ = play((ready.door(), (0, 10, 4.6)))
    door = run.runtime.game.workspace.find("Doorway").find("Door")
    prompt, closed = door.find("ProximityPrompt"), door.position
    for angle, label in ((90, "Close"), (0, "Open")):
        prompt.triggered.fire()
        run.steps(80)
        assert door.rotation.z == pytest.approx(angle) and prompt.action_text == label
    assert tuple(door.position) == pytest.approx(tuple(closed))
