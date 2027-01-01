# PyEngine guide for AI agents

Everything needed to make a game or app with PyEngine without opening the editor. Use only the
names in this file: setting a property that does not exist raises an error.

## How a project works

A project is a tree of objects, like Roblox Studio. You build the tree in Python, save it as a
folder, and the engine runs the scripts inside it.

`Game` has six services that always exist: `game.workspace` (the 2D or 3D world),
`game.lighting`, `game.gui` (windows), `game.scripts`, `game.storage` (nothing in it runs) and
`game.assets` (sounds).

Rules that are easy to get wrong:

- **3D: z is up.** The ground is x and y. Yaw is `rotation.z`, in degrees. **2D: y is up.**
- 3D units are studs (a character is 2 x 2 x 4). 2D units are pixels.
- A game must have a `Window` in `game.gui` with `show_world=True`, or the world is not shown.
- `Part.anchored` is False by default. Anchor floors and walls, or they fall.
- A `Character` is a `Part` that looks like a person and walks by itself when it moves.
- A `Sprite` needs `physics="static"` or `"dynamic"` to collide.
- `position` of a Part or Sprite is its middle.
- Vectors cannot be changed in place: write `part.position = Vector3(1, 2, 3)`, not
  `part.position.x = 1`.
- Scripts are not sandboxed.

## Make a game

Write a builder like this one, run it from the folder that holds `pyengine/`, then play it.
It is a complete game: collect three coins.

```python
from pyengine.core import (Camera3D, Character, Color, Controller, Game, Label, Part, Script,
                           Sky, Sun, UDim2, Vector3, Window, save_project)

RULES = '''player = game.workspace.find("Player")
score = game.gui.find("Game").find("Score")
left = len(tagged("coin"))


def make(coin):
    def touched(other):
        global left
        if other is player:
            coin.destroy()
            left -= 1
            score.text = "You win!" if left == 0 else f"Coins left: {left}"

    coin.touched.connect(touched)


for coin in tagged("coin"):
    make(coin)
'''

game = Game("Coins")
window = Window("Game", game.gui, title="Coins", width=900, height=560, show_world=True)
Label("Score", window, text="Coins left: 3", position=UDim2(0, 10, 0, 10),
      size=UDim2(0, 200, 0, 30), text_size=20)
Part("Floor", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(60, 60, 1),
     color=Color(90, 160, 90), anchored=True)
player = Character("Player", game.workspace, position=Vector3(0, 0, 2))
Controller("Controller", player)
Camera3D("Camera", game.workspace, target=player)
for i in range(3):
    Part(f"Coin{i}", game.workspace, position=Vector3(0, 8 + i * 6, 2), size=Vector3(2, 2, 2),
         color=Color(255, 205, 40), anchored=True, can_collide=False, tags="coin")
Sky("Sky", game.lighting)
Sun("Sun", game.lighting)
Script("Rules", game.scripts, source=RULES)
save_project(game, "coins", "3d")  # the last word is "app", "2d" or "3d"
```

Commands (from the folder that holds `pyengine/`):

```bash
python3 build_coins.py
python3 -m pyengine.player coins
python3 -m pyengine.editor
python3 -m pyengine.export coins dist --name Coins
```

`Controller` gives WASD movement and Space to jump, relative to the camera in 3D. In the player,
dragging turns the camera and scrolling zooms. Exporting needs PyInstaller.

For a 2D game use `Sprite`, `Camera2D`, `Vector2` and type `"2d"`. For an app (calculator,
spreadsheet) use a `Window` with GUI objects and type `"app"`; no world is needed.

## Read a project

`python3 -m pyengine.dump coins` prints every object on one line: its number, its parent's, its
class, how a script finds it, and each property that is not at its default.

## Check your game without a screen

Run this after building. Script errors are printed with their line numbers. Always do it
before saying the game works, and move things to test the rules.

```python
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication
from pyengine.core import load_project
from pyengine.player.app import start

app = QApplication([])
game, kind = load_project("coins")
output = []
view, runtime = start(game, output.append, "coins", run_loop=False, kind=kind)
player = game.workspace.find("Player")
for i in range(3):
    player.position = game.workspace.find(f"Coin{i}").position
    for _ in range(3):
        runtime.loop.step()  # one sixtieth of a second
print(game.gui.find("Game").find("Score").text, output)
runtime.stop()
```

It should print `You win! []`.

## Scripts

Scripts are Python and run from top to bottom when the game starts. `await` works at the top
level. A `Script` may sit anywhere except `game.storage`. No imports are needed for anything
below; `import` also works.

| Name | What it is |
|---|---|
| `game`, `script` | the project; this script (`script.parent` is what it sits in) |
| every class below, `Vector2`, `Vector3`, `Color`, `UDim2` | make objects and values |
| `await wait(seconds)` | pause this script |
| `after(seconds, fn)`, `every(seconds, fn)` | timers; each returns something with `cancel()` |
| `now()` | seconds since the game started |
| `await tween(obj, seconds, easing="smooth", **goals)` | animate numbers, vectors, colours; easing: linear, smooth, in, out |
| `input.is_down(key)`, `input.key_down`, `input.key_up` | keys: "A".."Z", "0".."9", "Space", "Enter", "Escape", "Backspace", "Left", "Right", "Up", "Down", "Shift" |
| `mouse.position`, `mouse.is_down`, `mouse.clicked`, `mouse.target`, `mouse.hit` | mouse |
| `raycast(origin, direction, distance=1000, ignore=())` | `None` or a hit with `part`, `position`, `normal`, `distance` |
| `overlap(position, size)` | Parts (Vector3) or Sprites (Vector2) inside a box |
| `find_path(start, goal, radius=1.0, cell=1.0, margin=30.0)` | list of points across level 3D ground, or `[]` |
| `tagged(word)` | objects whose `tags` include the word |
| `respawn(part)` | put it back on a SpawnPoint or where it started |
| `require(module_script)` | run a ModuleScript once and get its names |
| `save_data(key, value)`, `load_data(key, default=None)` | kept between runs (JSON values) |
| `files` | `read(name)`, `write(name, text)`, `append`, `lines`, `read_json`, `write_json`, `read_csv`, `write_csv`, `read_bytes`, `write_bytes`, `exists`, `list(folder="")`, `size`, `make_folder`, `copy`, `rename`, `delete`, `open_dialog(title)`, `save_dialog(title)`, `folder_dialog(title)` (None if cancelled); plain names are in the game's data folder `files.folder` |
| `http` | `await http.get(url)`, `await http.post(url, data)`: a reply with `ok`, `status`, `text`, `json()`, `error` |
| `network` | multiplayer, see below |
| `print`, `math`, `random` | as usual; print goes to Output |

Events: `obj.event.connect(function)` and `disconnect(function)`. Handlers may be `async def`.
`Window.key_pressed` gives the typed character (`" "` for space); `input` uses `"Space"`.

Values: `Vector2`/`Vector3` support `+ - * /`, `length`, `normalized()`, `dot()`, `distance()`,
`lerp(to, share)`; `Vector3` also `cross()`. `Color(r, g, b)` is 0 to 255.
`UDim2(x_scale, x_offset, y_scale, y_offset)` is a share of the parent plus pixels.

`DataGrid` cells are named like a spreadsheet (`"A1"`). Text starting with `=` is a formula
with `+ - * / ^`, ranges such as `A1:A5`, and `SUM`, `AVERAGE`, `MIN`, `MAX`, `COUNT`, `IF`, `ROUND`, `ABS`.

Pictures (`Sprite.image`, `Part.texture`, `ImageLabel.image`), sounds (`Sound.file`) and models
(`MeshPart.mesh`, glTF) are file names inside the project's `assets/` folder.

### Multiplayer

`network.host(port=7777, password="", max_players=16, name="Host")` makes this computer the server;
`await network.join(address, port=7777, name="", password="")` joins one (True or False; `network.error` says
why). `await network.find_games()` lists those on the same Wi-Fi as dictionaries with `name`, `address`,
`port` and `players`. Also `leave()`, `players` (each with `id`,
`name`, `character`, `kick()`), `me`, `is_server` (also True when playing alone), `mode`, and the events
`player_joined(player)`, `player_left(player)`, `connected()`, `disconnected(reason)`.

- The server owns `game.workspace` and `game.lighting`; what it changes there shows everywhere. What a
  player's computer changes there stays on that computer. `game.gui` is each player's own.
- The Part with a player `Controller` is the host's character; every guest gets a copy of it, which only
  they move.
- `Script.runs_on`: `"everywhere"`, `"server"` (rules, scores, spawning) or `"players"` (screens, effects).
- Messages carry one value: a JSON value, vector, colour or object. `network.on(name, function)` calls
  `function(player, data)`, where player is who sent it (None for the server). Send with
  `network.to_server(name, data=None)`, and on the server `network.to_all(name, data=None)` and
  `network.to_player(player, name, data=None)`. On the server, check what players ask for.
- Run: `python3 -m pyengine.player coins --server --port 7777`, and
  `python3 -m pyengine.player coins --join 127.0.0.1 --name Ann`.

### Compiled scripts

Set `compiled=True` (needs mypy, setuptools and a C compiler) or `language="c"` (C compiler).
Both define `start()` and optionally `step(dt)` in place of top-level code. Compiled Python
uses the names above with strict type hints, and cannot use top-level `await`. C uses
`engine.h`, at the end of this file.

## Building

`python3 -m pyengine.website <project> <out> --serve` makes a website; `python3 -m pyengine.builds webzip|server <project> <out>` makes an itch.io zip or a multiplayer server; `python3 -m pyengine.export <project> <out>` makes a desktop app. Websites have no multiplayer and no compiled or C scripts.

## Limits

`hinge.angle` reads how many degrees a Hinge has turned. Rotated Parts, wedges, cylinders and
spheres are solid as drawn; characters walk up slopes to 50 degrees.

No gamepads, touch, skeletal animation or caves. Imported models collide as boxes. 16 lamps
show at once and the nearest 4 cast shadows. Keep tumbling parts under about 60.
