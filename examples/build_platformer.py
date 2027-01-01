"""Creates examples/platformer. Run again after changing this file."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from make_assets import sounds

from pyengine.core import (Camera2D, Color, Folder, Game, Label, Script, Sound, Sprite, TileMap,
                           TileType, UDim2, Vector2, Window, save_project)

MAIN = '''player = game.workspace.find("Player")
coins = game.workspace.find("Coins")
hazards = game.workspace.find("Hazards")
goal = game.workspace.find("Goal")
hud = game.gui.find("Game")
score = hud.find("Score")
message = hud.find("Message")
coin_sound = game.assets.find("Coin")
jump_sound = game.assets.find("Jump")
win_sound = game.assets.find("Win")
fail_sound = game.assets.find("Fail")

start = player.position
total = len(coins.children)
collected = 0
finished = False


def show_score():
    score.text = f"Coins {collected}/{total}"


def respawn():
    fail_sound.play()
    player.position = start
    player.velocity = Vector2(0, 0)


def move(dt):
    if player.position.y < -300:
        respawn()
    direction = 0 if finished else input.is_down("Right") - input.is_down("Left")
    rise = player.velocity.y
    jump = input.is_down("Space") or input.is_down("Up")
    if jump and player.grounded and not finished:
        rise = 430
        jump_sound.play()
    player.velocity = Vector2(direction * 220, rise)


def float_away(coin):
    rising = tween(coin, 0.3, "out", position=coin.position + Vector2(0, 40),
                   size=Vector2(2, 2))
    rising.completed.connect(coin.destroy)


def touched(other):
    global collected, finished
    if other.parent is coins:
        other.physics = "none"
        coin_sound.play()
        float_away(other)
        collected += 1
        show_score()
    elif other.parent is hazards:
        respawn()
    elif other is goal:
        finished = True
        message.text = "You made it!"
        win_sound.play()


game.workspace.before_step.connect(move)
player.touched.connect(touched)
show_score()
'''

GRASS, STONE = Color(90, 160, 90), Color(120, 120, 140)


def build():
    game = Game("Platformer")
    window = Window("Game", game.gui, title="Platformer", width=800, height=500,
                    show_world=True)
    Label("Score", window, position=UDim2(0, 12, 0, 8), size=UDim2(0, 200, 0, 30), text_size=20)
    Label("Message", window, align="center", text_size=32,
          position=UDim2(0, 0, 0.2, 0), size=UDim2(1, 0, 0, 50))
    world = game.workspace

    def block(name, parent, x, y, width, height, color, **more):
        more.setdefault("physics", "static")
        return Sprite(name, parent, position=Vector2(x, y), size=Vector2(width, height),
                      color=color, **more)

    # Floors are one tile map: 25 tiles, a gap, 20 tiles, a gap, 16 tiles.
    top = "g" * 25 + "." * 5 + "g" * 20 + "." * 17 + "g" * 16
    ground = TileMap("Ground", world, position=Vector2(-150, 20), tile_size=20,
                     tiles=top + "\n" + top.replace("g", "d"))
    TileType("Grass", ground, symbol="g", color=GRASS)
    TileType("Dirt", ground, symbol="d", color=Color(130, 95, 60))
    for name, file in (("Coin", "coin.wav"), ("Jump", "jump.wav"), ("Win", "win.wav"),
                       ("Fail", "fail.wav")):
        Sound(name, game.assets, file=file, volume=0.5)
    block("Step1", world, 925, 80, 130, 20, STONE)
    block("Step2", world, 1080, 140, 130, 20, STONE)
    hazards = Folder("Hazards", world)
    block("Spikes", hazards, 650, 28, 40, 16, Color(220, 70, 70), can_collide=False)
    coins = Folder("Coins", world)
    for number, (x, y) in enumerate([(200, 45), (400, 125), (920, 120), (1070, 180)], 1):
        block(f"Coin{number}", coins, x, y, 18, 18, Color(255, 215, 0), can_collide=False)
    block("Goal", world, 1440, 60, 24, 80, Color(80, 180, 255), can_collide=False)
    player = block("Player", world, 0, 45, 28, 40, Color(240, 180, 40), physics="dynamic",
                   friction=0.0, z_index=1)
    Camera2D("Camera", world, target=player)
    Script("Main", game.scripts, source=MAIN)
    return game


if __name__ == "__main__":
    save_project(build(), HERE / "platformer", "2d")
    sounds(HERE / "platformer" / "assets")
    print("saved", HERE / "platformer")
