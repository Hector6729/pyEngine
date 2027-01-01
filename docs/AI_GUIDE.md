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

## Every class

### Instance
- Properties: `name` (str) = `'Instance'`; `attributes` (str) = `''`; `tags` (str) = `''`
- Events: `attribute_changed(name)`; `changed(property_name)`; `child_added(child)`; `child_removed(child)`
- Also: `get_attribute(name, default=None)`; `set_attribute(name, value)`; `properties()`; `descendants()`; `find(name, recursive=False)`; `destroy()`; `clone()`

### Folder (also everything in Instance)

### Script (also everything in Instance)
- Properties: `source` (str) = `''`; `language` (str, one of 'python', 'c') = `'python'`; `compiled` (bool) = `False`; `enabled` (bool) = `True`; `runs_on` (str, one of 'everywhere', 'server', 'players') = `'everywhere'`

### ModuleScript (also everything in Instance)
- Properties: `source` (str) = `''`

### Workspace (also everything in Instance)
- Properties: `gravity` (Vector2) = `Vector2(0, -900)`; `background` (Color) = `Color(40, 44, 52)`; `gravity_3d` (Vector3) = `Vector3(0, 0, -60)`; `fall_height` (float) = `-100.0`; `fall_height_2d` (float) = `-2000.0`; `camera` (object) = `None`
- Events: `before_step(dt)`; `heartbeat(dt)`

### Lighting (also everything in Instance)
- Properties: `sun_direction` (Vector3) = `Vector3(0.4, -0.3, 1)`; `sun_color` (Color) = `Color(255, 250, 235)`; `ambient` (Color) = `Color(100, 105, 120)`; `sky` (Color) = `Color(135, 190, 235)`; `shadows` (bool) = `True`

### Gui (also everything in Instance)

### Scripts (also everything in Instance)

### Storage (also everything in Instance)

### Assets (also everything in Instance)

### GuiObject (also everything in Instance)
- Properties: `position` (UDim2) = `UDim2(0, 0, 0, 0)`; `size` (UDim2) = `UDim2(0, 100, 0, 30)`; `visible` (bool) = `True`; `enabled` (bool) = `True`; `tooltip` (str) = `''`; `z_index` (int) = `0`; `transparency` (float) = `0.0`; `text_size` (int) = `14`; `bold` (bool) = `False`; `background` (str) = `''`; `text_color` (str) = `''`; `corner_radius` (int) = `0`; `border_color` (str) = `''`; `border_width` (int) = `1`

### Window (also everything in Instance)
- Properties: `title` (str) = `'PyEngine'`; `width` (int) = `400`; `height` (int) = `300`; `background` (str) = `''`; `resizable` (bool) = `True`; `fullscreen` (bool) = `False`; `show_world` (bool) = `False`
- Events: `key_pressed(key)`

### Frame (also everything in GuiObject)

### Label (also everything in GuiObject)
- Properties: `text` (str) = `''`; `align` (str, one of 'left', 'center', 'right') = `'left'`; `vertical_align` (str, one of 'top', 'center', 'bottom') = `'center'`; `wrap` (bool) = `False`

### Button (also everything in GuiObject)
- Properties: `text` (str) = `'Button'`; `image` (str) = `''`; `hover_color` (str) = `''`
- Events: `clicked()`

### TextBox (also everything in GuiObject)
- Properties: `text` (str) = `''`; `placeholder` (str) = `''`; `align` (str, one of 'left', 'center', 'right') = `'left'`; `multiline` (bool) = `False`; `read_only` (bool) = `False`; `password` (bool) = `False`; `max_length` (int) = `0`
- Events: `submitted()`

### CheckBox (also everything in GuiObject)
- Properties: `text` (str) = `'Option'`; `checked` (bool) = `False`
- Events: `toggled(checked)`

### Slider (also everything in GuiObject)
- Properties: `size` (UDim2) = `UDim2(0, 160, 0, 24)`; `value` (float) = `50.0`; `minimum` (float) = `0.0`; `maximum` (float) = `100.0`; `step` (float) = `0.0`; `vertical` (bool) = `False`
- Events: `moved(value)`

### ProgressBar (also everything in GuiObject)
- Properties: `size` (UDim2) = `UDim2(0, 160, 0, 20)`; `value` (float) = `50.0`; `minimum` (float) = `0.0`; `maximum` (float) = `100.0`; `show_text` (bool) = `True`; `bar_color` (str) = `''`

### ImageLabel (also everything in GuiObject)
- Properties: `size` (UDim2) = `UDim2(0, 100, 0, 100)`; `image` (str) = `''`; `fit` (str, one of 'stretch', 'fit', 'fill') = `'stretch'`

### DataGrid (also everything in GuiObject)
A spreadsheet-style table. Text starting with = is a formula.
- Properties: `size` (UDim2) = `UDim2(0, 320, 0, 200)`; `rows` (int) = `20`; `columns` (int) = `8`; `cells` (dict) = `{}`
- Events: `cell_selected(ref)`; `edited(ref)`
- Also: `get(ref)`; `set(ref, text)`; `value(ref)`; `text_at(ref)`

### Layout (also everything in Instance)
Arranges its parent's other GUI objects in a row, a column or a grid.
- Properties: `direction` (str, one of 'vertical', 'horizontal', 'grid') = `'vertical'`; `columns` (int) = `3`; `align` (str, one of 'start', 'center', 'end') = `'start'`; `padding` (int) = `4`; `fill` (bool) = `False`

### Node2D (also everything in Instance)
- Properties: `position` (Vector2) = `Vector2(0, 0)`; `rotation` (float) = `0.0`; `visible` (bool) = `True`; `z_index` (int) = `0`

### Sprite (also everything in Node2D)
- Properties: `size` (Vector2) = `Vector2(40, 40)`; `color` (Color) = `Color(163, 162, 165)`; `image` (str) = `''`; `flip_x` (bool) = `False`; `flip_y` (bool) = `False`; `tint` (bool) = `False`; `transparency` (float) = `0.0`; `physics` (str, one of 'none', 'static', 'dynamic', 'kinematic') = `'none'`; `can_collide` (bool) = `True`; `velocity` (Vector2) = `Vector2(0, 0)`; `friction` (float) = `0.7`; `bounce` (float) = `0.0`; `gravity` (float) = `1.0`; `fixed_rotation` (bool) = `True`
- Events: `touched(other)`
- Also: `grounded` (read only: bool, standing on something)

### TileType (also everything in Instance)
One kind of tile. Put these inside a TileMap.
- Properties: `symbol` (str) = `'#'`; `color` (Color) = `Color(90, 160, 90)`; `image` (str) = `''`; `solid` (bool) = `True`

### TileMap (also everything in Node2D)
A grid of tiles. position is its top-left corner; each line of tiles is one row.
- Properties: `tile_size` (int) = `32`; `tiles` (str) = `''`; `transparency` (float) = `0.0`
- Events: `touched(other)`
- Also: `tile_types()`; `runs()`; `with_tile(column, row, symbol)`

### Camera2D (also everything in Node2D)
- Properties: `target` (object) = `None`; `zoom` (float) = `1.0`; `offset` (Vector2) = `Vector2(0, 0)`; `smoothing` (float) = `0.0`
- Also: `centre` (read only: where the camera looks)

### Node3D (also everything in Instance)
- Properties: `position` (Vector3) = `Vector3(0, 0, 0)`; `rotation` (Vector3) = `Vector3(0, 0, 0)`; `visible` (bool) = `True`

### Part (also everything in Node3D)
- Properties: `size` (Vector3) = `Vector3(4, 2, 1)`; `color` (Color) = `Color(163, 162, 165)`; `shape` (str, one of 'box', 'sphere', 'cylinder', 'wedge') = `'box'`; `material` (str, one of 'plastic', 'metal', 'neon', 'glass', 'wood', 'brick', 'concrete', 'grass', 'sand', 'grid') = `'plastic'`; `transparency` (float) = `0.0`; `texture` (str) = `''`; `texture_size` (float) = `4.0`; `anchored` (bool) = `False`; `can_collide` (bool) = `True`; `velocity` (Vector3) = `Vector3(0, 0, 0)`; `tumbles` (bool) = `False`; `angular_velocity` (Vector3) = `Vector3(0, 0, 0)`; `casts_shadow` (bool) = `True`; `density` (float) = `1.0`; `friction` (float) = `0.5`; `bounce` (float) = `0.0`; `gravity` (float) = `1.0`
- Events: `touched(other)`
- Also: `mass` (read only: float); `apply_impulse(impulse)`; `grounded` (read only: bool, standing on something); `in_water` (read only: 0 to 1, how much of it is under Water)

### MeshPart (also everything in Part)
A part that looks like an imported glTF model. It still collides as a box.
- Properties: `color` (Color) = `Color(255, 255, 255)`; `mesh` (str) = `''`

### Character (also everything in Part)
A part that looks like a person, with arms and legs that swing as it walks. It still collides as a box. Put a Controller inside to steer it.
- Properties: `size` (Vector3) = `Vector3(2, 2, 4)`; `color` (Color) = `Color(64, 132, 214)`; `skin` (Color) = `Color(238, 190, 150)`; `trousers` (Color) = `Color(56, 64, 92)`; `faces_movement` (bool) = `True`

### Water (also everything in Part)
A pool, lake or sea. Parts with a density below 1.5 float in it, and characters swim (Space goes up). Its surface is always level.
- Properties: `size` (Vector3) = `Vector3(24, 24, 6)`; `color` (Color) = `Color(40, 130, 170)`; `material` (str, one of 'water') = `'water'`; `transparency` (float) = `0.25`; `anchored` (bool) = `True`; `can_collide` (bool) = `False`

### PointLight (also everything in Node3D)
Shines in every direction, or with a smaller angle only one way: along its rotation, which starts out pointing down.
- Properties: `enabled` (bool) = `True`; `color` (Color) = `Color(255, 244, 214)`; `brightness` (float) = `1.0`; `range` (float) = `20.0`; `shadows` (bool) = `True`; `angle` (float) = `360.0`

### Camera3D (also everything in Instance)
Orbits its target: yaw turns around it, pitch looks down on it.
- Properties: `target` (object) = `None`; `focus` (Vector3) = `Vector3(0, 0, 0)`; `offset` (Vector3) = `Vector3(0, 0, 0)`; `distance` (float) = `24.0`; `yaw` (float) = `0.0`; `pitch` (float) = `25.0`; `fov` (float) = `70.0`; `first_person` (bool) = `False`; `can_turn` (bool) = `True`; `lock_mouse` (bool) = `False`; `can_zoom` (bool) = `True`; `closest` (float) = `6.0`; `farthest` (float) = `120.0`; `avoid_walls` (bool) = `True`
- Also: `centre` (read only: where the camera looks)

### StaticCamera (also everything in Node3D)
Stays where it is put, tied to no object: position and rotation work as they do for a Part. It looks along its Y axis, with Z up. To show it, set it as Workspace's camera.
- Properties: `position` (Vector3) = `Vector3(0, -24, 12)`; `fov` (float) = `70.0`
- Also: `look_at(point)`

### Controller (also everything in Instance)
Put inside a Part or Sprite to steer it: WASD or arrows, and Space to jump.
- Properties: `walk_speed` (float) = `14.0`; `run_speed` (float) = `0.0`; `acceleration` (float) = `8.0`; `jump_power` (float) = `20.0`; `extra_jumps` (int) = `0`; `enabled` (bool) = `True`; `step_height` (float) = `1.2`; `player` (bool) = `True`; `health` (float) = `100.0`; `max_health` (float) = `100.0`; `heal_rate` (float) = `0.0`; `respawn_after` (float) = `3.0`
- Events: `arrived()`; `respawned()`; `died()`
- Also: `alive` (read only: bool); `restart_at(position)`; `take_damage(amount)`; `move_to(point)`; `follow(points)`; `stop()`

### ClickDetector (also everything in Instance)
Put inside a Part or Sprite to hear when it is clicked.
- Properties: `enabled` (bool) = `True`; `max_distance` (float) = `0.0`
- Events: `clicked()`

### NumberValue (also everything in Instance)
- Properties: `value` (float) = `0.0`

### TextValue (also everything in Instance)
- Properties: `value` (str) = `''`

### BoolValue (also everything in Instance)
- Properties: `value` (bool) = `False`

### ParticleEmitter (also everything in Instance)
Throws out little squares: fire, smoke, sparks, snow. Sizes and speeds are in the world's units (studs in 3D, pixels in 2D).
- Properties: `enabled` (bool) = `True`; `rate` (float) = `30.0`; `lifetime` (float) = `1.5`; `speed` (float) = `6.0`; `direction` (Vector3) = `Vector3(0, 0, 1)`; `spread` (float) = `25.0`; `gravity` (float) = `0.0`; `size` (float) = `0.5`; `end_size` (float) = `0.5`; `offset` (Vector3) = `Vector3(0, 0, 0)`; `color` (Color) = `Color(255, 180, 60)`; `end_color` (Color) = `Color(200, 40, 20)`; `glow` (bool) = `True`
- Also: `emit(count=10)`

### NameTag (also everything in Instance)
Text that floats above its Part or Sprite.
- Properties: `text` (str) = `''`; `color` (Color) = `Color(255, 255, 255)`; `text_size` (int) = `14`; `height` (float) = `0.0`; `max_distance` (float) = `0.0`; `visible` (bool) = `True`

### Joint (also everything in Instance)
- Properties: `other` (object) = `None`; `offset` (Vector3) = `Vector3(0, 0, 0)`; `enabled` (bool) = `True`

### BallSocket (also everything in Joint)
Holds one point; free to swing and twist.

### Hinge (also everything in Joint)
Turns about one axis, like a door or a wheel.
- Properties: `axis` (Vector3) = `Vector3(0, 0, 1)`; `motor_speed` (float) = `0.0`; `motor_strength` (float) = `100000.0`; `lowest_angle` (float) = `0.0`; `highest_angle` (float) = `0.0`

### Weld (also everything in Joint)
Holds the two completely still against each other.

### Rope (also everything in Joint)
Stops the two getting further apart than length.
- Properties: `length` (float) = `0.0`; `other_offset` (Vector3) = `Vector3(0, 0, 0)`; `visible` (bool) = `True`; `color` (Color) = `Color(90, 64, 38)`; `thickness` (float) = `0.15`

### Rod (also everything in Rope)
Keeps the two exactly length apart.
- Properties: `thickness` (float) = `0.3`

### Spring (also everything in Rope)
Pulls and pushes back toward length.
- Properties: `stiffness` (float) = `100.0`; `damping` (float) = `5.0`; `color` (Color) = `Color(190, 190, 205)`

### Model (also everything in Folder)
A group of Parts or Sprites handled as one thing.
- Also: `position` (read only: Vector, the middle of everything inside); `move(offset)`; `move_to(position)`; `scale(factor, middle=None)`

### SpawnPoint (also everything in Part)
Where anything with a Controller reappears after falling off the world.
- Properties: `size` (Vector3) = `Vector3(6, 6, 1)`; `color` (Color) = `Color(90, 200, 120)`; `anchored` (bool) = `True`; `enabled` (bool) = `True`

### Animation (also everything in Instance)
Put inside a Model (or a Part). Keyframes hold where each Part is, measured from the first Part, so a character can walk about while its arms move.
- Properties: `keyframes` (str) = `''`; `looped` (bool) = `True`; `autoplay` (bool) = `True`; `speed` (float) = `1.0`; `easing` (str, one of 'linear', 'smooth', 'bounce', 'hold') = `'linear'`
- Events: `finished()`
- Also: `parts()`; `frames()`; `tracks()`; `length` (read only: seconds); `time` (read only: seconds since it started); `capture()`; `add_keyframe(gap=0.5)`; `remove_keyframe()`; `play()`; `stop()`; `playing` (read only: bool)

### Terrain (also everything in Node3D)
position is the middle of the ground at height zero. rotation is not used.
- Properties: `cells` (int) = `32`; `cell_size` (float) = `3.0`; `heights` (str) = `''`; `color` (Color) = `Color(96, 160, 80)`; `cliff_color` (Color) = `Color(130, 120, 105)`; `high_color` (Color) = `Color(240, 240, 245)`; `high_at` (float) = `14.0`
- Also: `side` (read only: points along one edge); `grid()`; `local(row, column)`; `height_at(x, y)`; `sculpt(x, y, radius=8.0, amount=1.0)`; `generate(height=10.0, seed=1, hill_size=8)`; `raycast(origin, direction, distance=1000.0)`

### BindableEvent (also everything in Instance)
One script calls fire(...), others connect to fired.
- Events: `fired(whatever fire() was given)`
- Also: `fire(*args)`

### ProximityPrompt (also everything in Instance)
Put inside a Part or Sprite: "[E] Open" appears when the player is near.
- Properties: `action_text` (str) = `'Interact'`; `key` (str) = `'E'`; `distance` (float) = `8.0`; `enabled` (bool) = `True`
- Events: `triggered()`
- Also: `shown` (read only: bool, the prompt is on screen)

### Sky (also everything in LightingEffect)
A sky that fades from the horizon colour up to the top colour.
- Properties: `top` (Color) = `Color(80, 140, 220)`; `horizon` (Color) = `Color(190, 220, 245)`

### Sun (also everything in LightingEffect)
- Properties: `direction` (Vector3) = `Vector3(0.4, -0.3, 1)`; `color` (Color) = `Color(255, 250, 235)`; `brightness` (float) = `1.0`; `shadows` (bool) = `True`; `ambient` (Color) = `Color(100, 105, 120)`

### Fog (also everything in LightingEffect)
- Properties: `color` (Color) = `Color(190, 210, 230)`; `start` (float) = `40.0`; `end` (float) = `200.0`

### Sound (also everything in Instance)
Inside a Part or Sprite, it is heard from the side that is on, in stereo.
- Properties: `file` (str) = `''`; `volume` (float) = `0.8`; `speed` (float) = `1.0`; `range` (float) = `0.0`; `looped` (bool) = `False`; `autoplay` (bool) = `False`
- Also: `play()`; `playing` (read only: bool); `stop()`

## The C interface (engine.h)

```c
/* What a C script can do. A script defines
 *
 *     void start(const Engine *engine);                  runs once when the game starts
 *     void step(const Engine *engine, double dt);        optional: 60 times a second in games
 *
 * Objects are numbers (Node); 0 means none. Keeping `engine` in a static variable is fine. */
#ifndef PYENGINE_ENGINE_H
#define PYENGINE_ENGINE_H

typedef int Node;
typedef struct Engine Engine;

struct Engine {
    Node script;                                 /* this script */
    Node (*parent)(Node node);
    Node (*find)(const char *path);              /* "Workspace/Door" or "Gui/Window/Score" */
    Node (*create)(const char *class_name, Node parent);
    void (*destroy)(Node node);

    double (*get)(Node node, const char *property);              /* numbers and true/false */
    void (*set)(Node node, const char *property, double value);
    void (*get3)(Node node, const char *property, double out[3]); /* position, size, color... */
    void (*set3)(Node node, const char *property, double x, double y, double z);
    void (*set_text)(Node node, const char *property, const char *text);
    int (*get_text)(Node node, const char *property, char *out, int room); /* its length */

    int (*key)(const char *name);                /* 1 while held: "W", "Space", "Left" */
    void (*connect)(Node node, const char *event, void (*handler)(Node other));
    void (*print)(const char *text);
};

#endif
```
