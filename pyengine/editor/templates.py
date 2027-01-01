"""Starting points for new projects."""

from pyengine.core import (Camera2D, Camera3D, Character, Color, Controller, Game, Part, Script,
                           Sky, Sprite, Sun, Vector2, Vector3, Window)

MOVEMENT = '''player = game.workspace.find("Player")


def move(dt):
    direction = input.is_down("Right") - input.is_down("Left")
    rise = player.velocity.y
    if player.grounded and (input.is_down("Space") or input.is_down("Up")):
        rise = 430
    player.velocity = Vector2(direction * 220, rise)


game.workspace.before_step.connect(move)
'''


def new_game_2d():
    game = Game("Untitled")
    Window("Window", game.gui, title="Game", width=800, height=500, show_world=True)
    Sprite("Floor", game.workspace, position=Vector2(0, -150), size=Vector2(600, 40),
           color=Color(90, 160, 90), physics="static")
    player = Sprite("Player", game.workspace, position=Vector2(0, 0), size=Vector2(30, 42),
                    color=Color(240, 180, 40), physics="dynamic", friction=0.0, z_index=1)
    Camera2D("Camera", game.workspace, target=player)
    Script("Main", game.scripts, source=MOVEMENT)
    return game


MAIN_3D = '''player = game.workspace.find("Player")
controller = player.find("Controller")  # WASD and Space; see its settings in Properties


def died():
    print("Ouch!")


controller.died.connect(died)
'''


def new_game_3d():
    game = Game("Untitled")
    Window("Window", game.gui, title="Game", width=900, height=560, show_world=True)
    Part("Baseplate", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(64, 64, 1),
         color=Color(104, 110, 122), material="grid", anchored=True)
    player = Character("Player", game.workspace, position=Vector3(0, 0, 2))
    Camera3D("Camera", game.workspace, target=player)
    Controller("Controller", player)
    Script("Main", game.scripts, source=MAIN_3D)
    Sky("Sky", game.lighting)
    Sun("Sun", game.lighting)
    return game


C_STARTER = '''#include <stdio.h>
#include "engine.h"

/* Runs once when the game starts. */
void start(const Engine *engine) {
    engine->print("Hello from C");
}

/* 60 times a second in games. Delete it if you do not need it. */
void step(const Engine *engine, double dt) {
}
'''

COMPILED_STARTER = '''# Compiled by mypyc: type hints make it faster.
def start() -> None:
    print("Hello from compiled Python")


def step(dt: float) -> None:
    pass
'''

STARTERS = (C_STARTER, COMPILED_STARTER)


def starter_for(script):
    """The text an empty script of this kind begins with."""
    if script.language == "c":
        return C_STARTER
    return COMPILED_STARTER if script.compiled else ""
