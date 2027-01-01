"""Creates examples/obby, a 3D obstacle course. Run again after changing this file."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from make_assets import gem, sounds

from pyengine.core import (Camera3D, Character, Color, Controller, Fog, Folder, Game, Label,
                           MeshPart, Part, PointLight, Script, Sky, Sound, Sun, UDim2, Vector3,
                           Window, save_project)

RULES = '''player = game.workspace.find("Player")
lava = game.workspace.find("Lava")
goal = game.workspace.find("Goal")
platform = game.workspace.find("Moving")
message = game.gui.find("Game").find("Message")

start = player.position
clock = 0.0
won = False
win_sound = game.assets.find("Win")
fail_sound = game.assets.find("Fail")
gem = game.workspace.find("Gem")


async def bob():
    while True:
        await tween(gem, 1, position=gem.position + Vector3(0, 0, 1))
        await tween(gem, 1, position=gem.position - Vector3(0, 0, 1))


def step(dt):
    global clock
    clock += dt
    at = platform.position
    platform.position = Vector3(6 * math.sin(clock * 0.8), at.y, at.z)
    gem.rotation = Vector3(0, 0, clock * 90 % 360)


def touched(other):
    global won
    if other is lava:
        fail_sound.play()
        player.position = start
        player.velocity = Vector3(0, 0, 0)
        message.text = "Try again!"
    elif other is goal and not won:
        won = True
        win_sound.play()
        message.text = "You made it!"


game.workspace.before_step.connect(step)
player.touched.connect(touched)
await bob()
'''


def build():
    game = Game("Obby")
    window = Window("Game", game.gui, title="Obstacle course", width=900, height=560,
                    show_world=True)
    Label("Message", window, text="WASD to move, Space to jump, drag to look",
          align="center", text_size=22, position=UDim2(0, 0, 0, 10), size=UDim2(1, 0, 0, 40))
    world = game.workspace
    Sky("Sky", game.lighting)
    Sun("Sun", game.lighting)
    Fog("Fog", game.lighting, start=90.0, end=260.0)

    def block(name, position, size, color, parent=world, **more):
        more.setdefault("anchored", True)
        return Part(name, parent, position=Vector3(*position), size=Vector3(*size),
                    color=Color(*color), **more)

    pads = Folder("Pads", world)
    block("Start", (0, 0, -0.5), (12, 16, 1), (90, 160, 90), pads, material="grass")
    block("Stone1", (0, 15, -0.5), (6, 8, 1), (150, 150, 165), pads, material="concrete")
    block("Stone2", (0, 26, 1.0), (6, 8, 1), (150, 150, 165), pads, material="concrete")
    block("Stone3", (0, 37, 2.5), (6, 8, 1), (150, 150, 165), pads, material="concrete")
    block("Finish", (0, 64, 2.5), (12, 16, 1), (90, 160, 90), pads, material="grass")
    block("Moving", (0, 49, 2.5), (6, 8, 1), (200, 130, 60), material="wood")
    block("Lava", (0, 32, -14), (60, 100, 1), (235, 75, 30), can_collide=False, material="concrete")
    block("Goal", (0, 68, 6), (3, 1, 6), (80, 180, 255), can_collide=False, material="neon")
    MeshPart("Gem", world, position=Vector3(0, 68, 9), size=Vector3(2, 2, 3), mesh="gem.gltf",
             anchored=True, can_collide=False)
    for name, file in (("Win", "win.wav"), ("Fail", "fail.wav")):
        Sound(name, game.assets, file=file, volume=0.5)
    PointLight("GoalLight", world, position=Vector3(0, 65, 8), range=18.0)
    player = Character("Player", world, position=Vector3(0, 0, 2), color=Color(240, 180, 40))
    Camera3D("Camera", world, target=player)
    Controller("Controller", player)
    Script("Rules", game.scripts, source=RULES)
    return game


if __name__ == "__main__":
    save_project(build(), HERE / "obby", "3d")
    sounds(HERE / "obby" / "assets")
    gem(HERE / "obby" / "assets" / "gem.gltf")
    print("saved", HERE / "obby")
