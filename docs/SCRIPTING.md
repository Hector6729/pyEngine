# Scripting reference

Scripts are Python. `game` is the whole project and `script` is the script itself.

In 3D, **z is up**: `x` and `y` run across the ground, so height is `position.z` and `size.z`,
and turning on the spot is `rotation.z`. In 2D, `y` is up.

## Objects

| Do | Code |
|---|---|
| Find | `game.workspace.find("Door")`, `script.parent` |
| Make | `Part("box", game.workspace, position=Vector3(0, 0, 5))` |
| Copy | `twin = door.clone()` then `twin.parent = game.workspace` |
| Remove | `door.destroy()` |
| Find by tag | `tagged("enemy")` |
| Hear a change | `value.changed.connect(function)` |

## Time

| Do | Code |
|---|---|
| Pause this script | `await wait(1)` |
| Run once later | `after(2, door.destroy)` |
| Run repeatedly | `timer = every(1, spawn)`, later `timer.cancel()` |
| Seconds since start | `now()` |
| Every frame | `game.workspace.before_step.connect(f)` (before physics), `heartbeat` (after) |
| Animate | `await tween(part, 2, position=Vector3(0, 0, 9))` |

## Keyboard and mouse

    if input.is_down("W"): ...
    input.key_down.connect(lambda key: print(key))
    mouse.clicked.connect(lambda: print(mouse.target, mouse.hit))
    part.find("ClickDetector").clicked.connect(open_door)

## The world

    hit = raycast(origin, direction, distance=100, ignore=[player])
    if hit: print(hit.part, hit.position, hit.normal, hit.distance)
    nearby = overlap(player.position, Vector3(10, 10, 10))   # Vector2 finds Sprites
    player.touched.connect(lambda other: ...)

## Models, characters and respawning

    base = game.workspace.find("House")        # a Model (select Parts, then Cmd+G)
    base.move_to(Vector3(10, 0, 0))

    zombie = game.workspace.find("Zombie")     # a Part with a Controller, player = False
    legs = zombie.find("Controller")
    legs.follow(find_path(zombie.position, player.position))
    legs.arrived.connect(lambda: print("there"))

Anything with a Controller that falls below `game.workspace.fall_height` reappears
on a SpawnPoint, or where it started. `respawn(part)` does it on demand.
`find_path` works across level ground; it does not plan jumps.

## Tumbling parts and joints

Turn on a Part's `tumbles` to let it topple, roll and be knocked about (leave `anchored`
off). `density`, `friction` and `bounce` change how it behaves, and
`part.apply_impulse(Vector3(0, 0, 40))` kicks it.

To join parts, select one, add a joint from the Toolbox and pick `other` in Properties.
With no `other`, the joint holds it to a fixed spot in the world. A jointed part tumbles
automatically unless it is anchored.

| Joint | Does |
|---|---|
| Hinge | Turns about `axis`; `motor_speed` drives it, `lowest_angle`/`highest_angle` stop it (a door: `0` and `90`), `angle` reads it |
| BallSocket | Holds one point, free to swing |
| Weld | Holds completely still together |
| Rope | No further apart than `length` |
| Rod | Exactly `length` apart |
| Spring | Springs toward `length` (`stiffness`, `damping`) |

In the World tab, select a joint to move it (1) or turn it (3): a Hinge turns its axis, a Rope, Rod or
Spring swings its far end, and the others turn the Part. Drag the ring at the far end of a Rope, Rod
or Spring to hold the other Part somewhere else (`other_offset`).

`offset` is where the joint holds the Part, measured from its middle: for a door 4 wide,
use `(-2, 0, 0)`.

This runs in Python: keep to roughly 60 tumbling parts in contact at once. Things that run
into a character knock it along.

## Terrain

Add Terrain from the Toolbox (delete the Baseplate first), press **Generate hills**, or
press **4** in the World tab and drag to raise the ground (Shift-drag lowers).

    land = game.workspace.find("Terrain")
    land.generate(height=12, seed=7)
    land.sculpt(x, y, radius=8, amount=-3)     # a crater
    z = land.height_at(x, y)

## Animation

1. Put the Parts (or Sprites) in a Model (Cmd+G), keep them anchored, and give each its own name.
2. Select the Model and add an Animation. The Animation panel opens at the bottom.
3. Click a time on the ruler, then move or turn a Part. That makes a keyframe.
4. Press Space to watch it, and **Done** to put the Parts back where they really are.

| Do | How |
|---|---|
| Keyframe without moving anything | K, or double-click a row |
| Move one in time | Drag it (Shift: to any time) |
| Delete, copy, paste | Choose it, then Delete, Cmd+C, Cmd+V |
| Go from one to the next | `,` and `.` |
| Zoom | Scroll over the ruler, or Cmd and scroll |

`easing` is how it goes from one keyframe to the next: `"linear"`, `"smooth"`, `"bounce"` or
`"hold"`. The first Part leads: the others are recorded relative to it, so it can only move after
the start.

    wave = game.workspace.find("Model").find("Animation")
    wave.play()      # also stop(), speed, looped, autoplay
    wave.finished.connect(done)
    print(wave.playing, wave.time, wave.length)

## Talking between scripts

    door.set_attribute("locked", True)          # also get_attribute, attribute_changed
    opened = game.scripts.find("BindableEvent")
    opened.fired.connect(lambda who: print(who))
    opened.fire("player")

    prompt = door.find("ProximityPrompt")       # shows "[E] Interact" when near
    prompt.triggered.connect(open_door)

A ProximityPrompt measures from a Part with a Controller, or one named Player.

A `Character` is a Part that looks like a person: it turns to face the way it walks, swings its
arms and legs, and raises its arms in the air. `color` is its shirt; it also has `skin` and
`trousers`. Steer it with a Controller inside, or by setting its `velocity`.

A Controller has `health`: `controller.take_damage(30)`, `controller.died.connect(f)`. A bar shows
once it is hurt. After dying it starts again in `respawn_after` seconds (0 is never). It walks up
steps as high as `step_height` by itself.

`Water` is a Part that things float in and characters swim in (Space goes up). Parts with a
`density` below 1.5 float; `part.in_water` tells how much of it is under water, 0 to 1.

Set `first_person` on a Camera3D to look out of its target's eyes. A Camera3D comes closer when an anchored wall or the ground is behind it; set `avoid_walls` to
False to stop that. `model.move_to(position)` and `model.scale(2)` move or resize everything in a
Model.

It walks at `walk_speed`, or `run_speed` while Shift is held. `acceleration` is how fast it gets
there and stops, so a push is felt: add to its velocity, for example
`player.velocity = player.velocity + Vector3(40, 0, 10)`. `extra_jumps` are jumps in the air, and
`heal_rate` is health that comes back each second.

Every Part and Sprite has `gravity`, its share of the world's: 0 floats.

## Cameras

A **Camera3D** follows its `target`. A **StaticCamera** stays at its `position` (x, y, z) and looks
along its `rotation`, tied to nothing. Switch between them, even while the game runs:

    game.workspace.camera = game.workspace.find("StaticCamera")
    game.workspace.camera.look_at(player)        # an object or a Vector3

## First person

Set `first_person` and `lock_mouse` on a Camera3D for shooter controls: a click takes hold of the
mouse, moving it turns the view, and Esc lets go. The click that takes hold does not count.

    camera = game.workspace.camera
    if input.mouse.is_down and input.mouse.locked:
        hit = raycast(camera.eye, camera.look, 200, ignore=[player])

`camera.eye` is where it sees from and `camera.look` the way it is looking (one unit long).
`examples/shooter` is a whole game built on this.

## Sounds

A Sound inside a Part (or a 2D Sprite) is in stereo: it is louder in the ear on the side the thing
is on, as seen by the camera. With a `range` above 0 it also fades with distance (3D). A Sound
anywhere else plays the same in both ears.

## Lights

A PointLight has `enabled`, `color`, `brightness`, `range` and `shadows`. With an `angle` below 360 it
is a beam, such as 50 for a torch, that points down until you rotate it. 16 lights show at once, the
nearest first, and the nearest 4 that want shadows cast them.

## Interface look

Every on-screen object has `background`, `text_color` and `border_color` (`"#ff8800"`), `bold`,
`corner_radius`, `transparency`, `enabled`, `tooltip` and `z_index`. A Button can have an `image` and a
`hover_color`, a TextBox can be `multiline`, `read_only` or a `password`, a Slider can have a `step`, and
a Layout can be a `"grid"`. A Window can be `fullscreen`, or not `resizable`.

## Command bar

The box under Output runs Python on the open project; `selected` is the selected object.
Cmd+Z undoes it.

    for i in range(10): Part(f"step{i}", game.workspace, position=Vector3(i*3, 0, i), anchored=True)

## Effects

Put a ParticleEmitter or NameTag inside a Part or Sprite; `emitter.emit(50)` makes a
burst. A Part's `texture` is a picture in the project's `assets` folder, and the Sun
casts shadows unless its `shadows` is off. A Part's `material` is one of `"plastic"`, `"metal"`,
`"neon"`, `"glass"`, `"wood"`, `"brick"`, `"concrete"`, `"grass"`, `"sand"`, `"grid"`; its `color`
tints all of them.

## Maths

`Vector2` and `Vector3` add, subtract, multiply and divide, and have `length`,
`normalized()`, `dot()`, `distance()`, `lerp(to, share)`; `Vector3` has `cross()`.
`math` and `random` are ready to use.

## Saving and files

    save_data("best", 120)
    best = load_data("best", 0)

`files` reads and writes files. A plain name is a file in the game's own data folder (`files.folder`);
a full path is any file on the computer.

    files.write("notes.txt", "hello")
    print(files.read("notes.txt"), files.exists("notes.txt"), files.list())
    files.write_json("level.json", {"coins": 3})
    rows = files.read_csv("scores.csv")
    path = files.open_dialog("Choose a picture")     # None if they cancel; also save_dialog

## Web

    reply = await http.get("https://example.com/data.json")
    if reply.ok: print(reply.status, reply.json())
    else: print(reply.error)
    await http.post(address, {"name": "Ann"})

## Multiplayer

One computer is the server and the others join it. To try it, press **Play Together** in the Test tab:
it opens two windows that are connected already. For a game with a way to connect, add **Multiplayer
menu** from the Toolbox.

    network.host(port=7777, name="Ann")              # become the server; password= and max_players= too
    ok = await network.join("192.168.1.20")          # or join one; network.error says what went wrong
    for found in await network.find_games(): print(found["name"], found["address"])   # same Wi-Fi

The server decides what happens in the Workspace and everyone sees it: a script that changes, adds or
removes something there only needs to run on the server. Each player moves their own character. Set
a Script's `runs_on` to `"server"` for rules and scores, `"players"` for screens and effects, or leave it
at `"everywhere"`.

    network.player_joined.connect(lambda player: print(player.name, player.character))

    # Messages: a name and one value (a number, text, list, dictionary, vector, colour or object).
    def buy(player, item):                            # in a script on the server
        if item == "sword": network.to_player(player, "bought", item)
    network.on("buy", buy)
    network.to_all("say", "Hello")

    network.on("bought", lambda _, item: print("got", item))   # in a script for the players
    network.to_server("buy", "sword")

Never trust what a player sends: check it on the server.

To run a server of your own without a window:

    python3 -m pyengine.player MyGame --server --port 7777
    python3 -m pyengine.player MyGame --join 192.168.1.20 --port 7777 --name Ann

On the same network that is all. For players elsewhere, forward TCP port 7777 to the server in your
router, and give them your public address. What is sent is not encrypted, so send nothing secret.

## Not available yet (Unity and Unreal have these)

| Missing | Note |
|---|---|
| Shiny or bumpy maps on models | Models show their colours and pictures |
| Skeletal (bone) animation | Keyframes move whole Parts |
| Sliding joints, ragdolls | The six joints above only |
| Exact collision for models and moving characters | A model collides as its box; so does a Part that moves without tumbling |
| Caves, overhangs, your own pictures on terrain | Terrain is a height map |
| Pathfinding with jumps or stairs | Level ground only |
| Hosted servers, accounts, encryption in multiplayer | You run the server yourself |
| Gamepads, touch | Keyboard and mouse only |
| Phone, web and console export | Desktop apps only |

## Compiled scripts

For heavy calculations, a Script can be compiled. Both kinds define `start()` and, if wanted,
`step(dt)` (60 times a second in games) instead of running from the top.

| Kind | Set in Properties | Needs |
|---|---|---|
| Compiled Python | `compiled` on | `python3 -m pip install mypy setuptools` and a C compiler |
| C | `language` = c | a C compiler (on a Mac: `xcode-select --install`) |

An empty script gets a starting example when you switch. Compiling happens when the game
starts. Use **Play**, not Play Here: a mistake in compiled code can crash the window it runs in.

Compiled Python is stricter: type hints are checked while it runs, and it gains little
without them.

```python
def start() -> None:
    total: float = 0.0
    for i in range(10_000_000):
        total += i * 0.5
    print(total)
```

C talks to the game through `engine.h` (`pyengine/native/engine.h` lists every function):

```c
#include "engine.h"

void step(const Engine *engine, double dt) {
    Node door = engine->find("Workspace/Door");
    double at[3];
    engine->get3(door, "position", at);
    engine->set3(door, "position", at[0] + 2 * dt, at[1], at[2]);
}
```

Exported apps contain the compiled result, so their users need no compiler.

