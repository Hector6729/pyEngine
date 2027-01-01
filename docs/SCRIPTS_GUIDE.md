# Scripts, explained

A script is code that makes your game or app do something. Parts, windows and buttons only sit
there until a script tells them what to do. This guide starts from the basics;
[SCRIPTING.md](SCRIPTING.md) is the full list of what a script can use.

## Your first script

1. Open a 3D game and double-click `Main` under **Scripts** in Explorer.
2. Replace its text with this:

```python
print("Hello")
```

3. Press **Play**. `Hello` appears in Output.

## Where scripts go

A script can sit under **Scripts** or inside any object. Every enabled script starts when you
press Play. Two exceptions: scripts in **Storage** do not run, and a **ModuleScript** runs only
when another script asks for it.

`game` is the whole project. `script` is the script itself, so `script.parent` is the object
it sits in.

## Finding and changing objects

```python
player = game.workspace.find("Player")
player.color = Color(255, 0, 0)
player.position = Vector3(0, 0, 10)      # z is height in 3D
```

The names are the ones in Explorer, and the properties are the ones in the Properties panel.
`find` gives `None` if nothing has that name.

## Waiting

```python
print("Ready")
await wait(2)
print("Go")
```

`await wait` pauses only this script. Never loop forever without it, or the window freezes:

```python
player = game.workspace.find("Player")
while True:
    player.color = Color(255, 0, 0)
    await wait(0.5)
    player.color = Color(0, 0, 255)
    await wait(0.5)
```

## Events

An event calls your function when something happens.

```python
player = game.workspace.find("Player")

def on_touch(other):
    print("Touched", other.name)

player.touched.connect(on_touch)
input.key_down.connect(lambda key: print("Pressed", key))
```

To do something every frame, use `before_step`. `dt` is the seconds since the last frame, so
multiply speeds by it:

```python
player = game.workspace.find("Player")

def spin(dt):
    player.rotation = Vector3(0, 0, player.rotation.z + 90 * dt)

game.workspace.before_step.connect(spin)
```

## Sharing code

Put shared functions in a **ModuleScript** named `Tools`:

```python
def double(n):
    return n * 2
```

Then use it from any script:

```python
tools = require(game.scripts.find("Tools"))
print(tools.double(4))
```

## Compiled scripts

Normal Python is the right choice for almost everything. Compile a script only when it does
so many calculations that the game slows down.

| Kind | Turn on in Properties | Needs |
|---|---|---|
| Python | nothing | nothing extra |
| Compiled Python | `compiled` | mypy, setuptools and a C compiler |
| C | `language` = c | a C compiler |

Compiled scripts do not run from top to bottom. The engine calls `start()` once and, if you
write it, `step(dt)` 60 times a second. They run with **Play**, not Play Here.

To install what they need on a Mac:

```bash
xcode-select --install
python3 -m pip install mypy setuptools
```

### Compiled Python

```python
def start() -> None:
    total: float = 0.0
    for i in range(1_000_000):
        total += i * 0.5
    print(total)
```

The type hints (`: float`, `-> None`) are what make it fast. A value of the wrong type is an
error.

### C

```c
#include "engine.h"

void start(const Engine *engine) {
    engine->print("Hello from C");
}

void step(const Engine *engine, double dt) {
    Node player = engine->find("Workspace/Player");
    double turn[3];
    engine->get3(player, "rotation", turn);
    engine->set3(player, "rotation", turn[0], turn[1], turn[2] + 90 * dt);
}
```

`engine` is how C talks to the game; `pyengine/native/engine.h` lists everything in it.

## When something goes wrong

- Errors appear in Output with the script's name and line number.
- Nothing happens: check that the script is `enabled` and is not in Storage.
- `'NoneType' object has no attribute ...`: a `find` did not match any name.

## Safety

Scripts can do anything your user account can, including deleting files. Do not run a project
from someone you do not trust.
