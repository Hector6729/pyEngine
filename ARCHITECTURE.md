# PyEngine architecture (draft 1, for review)

"PyEngine" is a placeholder name. Built so far: steps 1 to 8 (without 4b) (`core`, GUI, scripting, player, editor, spreadsheet parts, 2D, 3D, models, audio, tile maps, tweens, templates). Step 4b was skipped for now.

> As built in step 5: ModernGL draws to an image that Qt displays (not into a Qt OpenGL widget). Physics is a property on `Sprite` (`none`, `static`, `dynamic`, `kinematic`) instead of separate `RigidBody` and `Collider` classes. 2D units are pixels with y pointing up. In 3D, z points up.
>
> As built in step 6: PyBullet has no Mac build for Python 3.14, so 3D physics is our own box physics (`runtime/physics3d.py`). Every part collides as an unrotated box, and parts do not push each other like a full physics engine.
>
> As built in step 7: the glTF reader loads shapes, base colours and their pictures (no other maps, no animation). Sounds use Qt Multimedia and are switched off when there is no audio device.
>
> As built in step 8: `python3 -m pyengine.export <project> <folder>` (or File > Export App) uses PyInstaller. An app only runs on the kind of computer that built it.
>
> Web export, added later: the website (`pyengine/website`) runs `core` and `runtime` in the browser with Pyodide, and draws with HTML, canvas and WebGL. Runtime code that it shares must not import Qt at module level; `simulation.py` holds the game step for both.
>
> C parts: Python stays the engine and scripting language; hot loops may be written in C. So far that is the 3D physics (`pyengine/native`), built with `python3 -m pyengine.native.build`, with an identical Python version as the fallback. Measure before moving anything else.

## 1. Goal

A Python editor and runtime, organised like Roblox Studio, that can build:

- 3D games
- 2D games
- productivity apps (calculator, spreadsheet, forms, tools)

All three use the same object tree, scripting and editor. They differ only in the starting template.

**Not in the first version:** mobile export, built-in 3D modelling, visual scripting, an asset store.

## 2. Technology

| Area | Choice | Status |
| --- | --- | --- |
| Engine language | Python 3.12+ | proposed |
| User scripts | Python or C, chosen per script (section 5) | decided |
| Compiling typed Python | mypyc | about 7x faster than CPython on one test loop, Linux |
| Compiling C scripts | the computer's C compiler (`cc`) | built; scripts load through ctypes |
| Editor and app UI | PySide6 (Qt) | proposed; opens a window headlessly on Linux, Python 3.13 |
| 2D and 3D rendering | ModernGL (OpenGL) in a Qt OpenGL widget | proposed; standalone context works in software (OpenGL 4.5). Drawing inside Qt not yet tried |
| 2D physics | Pymunk | not yet tried |
| 3D physics | PyBullet | not yet tried; check that it installs before relying on it |
| Model import | glTF 2.0 | not yet tried |
| Audio | Qt Multimedia | not yet tried |
| Export to standalone program | PyInstaller | not yet tried |

## 3. Layers

```
  editor/      Explorer, Properties, Viewport, Script editor, Output
     |
  player/      runs a finished project without the editor
     |
  runtime/     rendering, physics, input, audio, GUI, script scheduler
     |
  core/        object tree, properties, signals, save/load, undo
```

A layer may only import the layers below it (`editor` may use `player`). `core` imports neither Qt nor OpenGL, so it can be tested on its own.

## 4. Object model (the heart of the engine)

Everything in a project is an `Instance` in one tree, as in Roblox.

Every Instance has:

- a `name`, a `class_name`, a unique `id`
- one `parent` and any number of `children`
- typed **properties** (number, string, bool, Vector2, Vector3, Color, asset path, reference to another Instance)
- **signals** such as `changed`, `child_added`, `clicked`, `touched`

Each property is declared once, on its class. That one declaration drives the Properties panel, saving and loading, undo, and type checking.

```python
class Part(Instance):
    position = Property(Vector3, default=Vector3(0, 0, 0))
    size     = Property(Vector3, default=Vector3(4, 2, 1))
    color    = Property(Color,   default=Color(163, 162, 165))
    anchored = Property(bool,    default=False)
```

### Services (top level of the tree)

```
Game
├── Workspace        world objects: 2D and 3D
├── Lighting         sun, ambient light, sky
├── Gui              on-screen interface; for apps, this is the whole program
├── Scripts          scripts that run on start
├── Storage          templates to clone at run time
└── Assets           images, models, sounds, fonts
```

### Built-in classes, first set

| Group | Classes |
| --- | --- |
| General | `Folder`, `Script`, `ModuleScript`, `Timer`, `Tween` |
| 3D | `Model`, `Part`, `MeshPart`, `Camera3D`, `Light` |
| 2D | `Node2D`, `Sprite`, `TileMap`, `Camera2D` |
| Physics | `RigidBody`, `Collider`, `Joint` |
| GUI | `Window`, `Frame`, `Label`, `Button`, `TextBox`, `List`, `DataGrid`, `Chart`, `Layout` |
| Data | `ValueStore`, `Table`, `FileAccess` |

## 5. Scripting

Each script attached to an object is written in one of three ways:

| Script type | File | Runs as | Use it for |
| --- | --- | --- | --- |
| Python | `.py` | interpreted | the default: interface and game logic |
| Compiled Python | `.py` with type hints | compiled by mypyc | heavier logic |
| C | `.c` | compiled by `cc` | the heaviest number work |

All three appear in Explorer and are started by the same scheduler. Python scripts look like this:

```python
button = script.parent
display = game.gui.find("Display")

@button.clicked.connect
def on_click():
    display.text = str(int(display.text) + 1)
```

- `script` is the Script object; `game` is the root of the tree.
- One scheduler runs all scripts on the main thread. Waiting uses `await wait(seconds)`, so it never freezes the window.
- An error in one script is shown in Output with file and line, and the other scripts keep running.
- A script stuck in an endless loop freezes the running project, but not the editor; press Stop.

### Compiled Python

- Turned on with a `compiled` property on the Script.
- The code is still Python, but mypyc is stricter: type hints are checked at run time and some dynamic tricks stop working. Errors show in Output.
- Without type hints it gains much less.
- mypyc needs a C compiler. On Windows that normally means Microsoft's Build Tools (**not checked**).

### C scripts

- Include `engine.h`, which lets C read and set properties and connect to signals.
- The engine loads the compiled library and calls its `start` and `step` functions.
- Every call back into the engine costs time, so C pays off for long calculations, not for many small property changes. Large sets of numbers are passed as whole arrays.
- A mistake in C can crash the process it runs in. That is why Play mode runs separately (section 6).

### Both compiled types

> As built: compiled scripts define `start()` and `step(dt)`, and run only in a separate Play window, not in Play Here.

Compiling happens when you press Play. Exported programs ship the compiled result, so the end user needs no compiler.

**Security:** project scripts, Python or C, are not sandboxed. A project from someone else can do anything your user account can. The editor must ask for trust before running a project it did not create. Do not treat restricted `exec` as protection.

## 6. Running

**Play mode** copies the tree and runs the copy in a separate process, so a crashing or stuck script cannot take down the editor. Stop throws the copy away, so playing never alters the saved project.

Game frame order:

1. read input
2. run `before_step` handlers
3. step physics at a fixed 60 Hz
4. run `heartbeat` handlers, timers and tweens
5. render the world, then the GUI on top

App projects skip the loop and react to events only, so an idle calculator uses no CPU.

## 7. Rendering and GUI

- **3D:** perspective camera, meshes, one sun plus point lights, textures. Shadows later.
- **2D:** orthographic camera in the same renderer, sprites drawn in batches, tile maps.
- **GUI:** each GUI object is backed by a real Qt widget, placed over the viewport in games. Positions use scale plus offset, like Roblox `UDim2`, so layouts resize.
- **Spreadsheets:** `DataGrid` only draws visible cells. Formulas (`=SUM(A1:A5)`) use their own parser, never Python `eval`.

## 8. Project format

A project is a folder of text files, so it works with Git.

```
MyProject/
  project.json        name, type (3d / 2d / app), format version
  scene.json          the object tree and its properties
  scripts/*.py, *.c   one file per Script
  assets/             images, models, sounds
```

Loading a project never runs its code.

Save rules, from the first release:

- `project.json` carries an integer format version. A newer version is refused with a message; older ones are upgraded one step at a time.
- Each file is written to a temporary file and then renamed into place, keeping the previous one as `.bak`.
- Files hold plain data only. Loading never builds arbitrary Python objects (no `pickle`).

## 9. Editor

| Panel | Job |
| --- | --- |
| Explorer | the object tree: add, delete, rename, drag to re-parent |
| Properties | edit the selected object |
| Viewport | 3D or 2D scene with move, rotate and scale handles; a design surface for apps |
| Toolbox | insert built-in objects and templates |
| Script editor | Python with highlighting and line numbers |
| Output | prints and errors |
| Toolbar | New, Open, Save, Undo, Redo, Play, Stop, Export |

Every change the editor makes goes through one command stack, so everything can be undone.

## 10. Source layout

```
pyengine/
  core/       instance.py  property.py  signal.py  types.py  serialize.py  history.py
  runtime/    scheduler.py  scripting.py  render/  physics/  gui/  input.py  audio.py
  player/     app.py
  editor/     main_window.py  explorer.py  properties.py  viewport.py  code_editor.py  output.py
  templates/  app/  game2d/  game3d/
tests/
examples/     calculator/  spreadsheet/  platformer/  obby/
```

## 11. Build order

Each step ends with something you can run, and tests that pass, before the next starts. Apps come before games because they exercise the object model, scripting and editor without rendering or physics.

| Step | Build | Done when |
| --- | --- | --- |
| 1 | `core`: tree, properties, signals, save/load | tests pass; a tree survives save then load unchanged |
| 2 | GUI objects, scripting, player | a calculator project runs from its folder |
| 3 | Editor: Explorer, Properties, Output, Play/Stop, undo | you rebuild the calculator in the editor without editing JSON |
| 4 | Script editor, layouts, `DataGrid`, formulas | a small spreadsheet with `SUM` works and saves |
| 5 | 2D: sprites, camera, input, physics | a platformer level is playable |
| 6 | 3D: parts, camera, lights, physics, viewport handles | an obstacle course is playable |
| 7 | Models, audio, tile maps, tweens, templates | the examples use them |
| 8 | Export to a standalone program | the calculator runs on a PC without Python |

Compiled Python and C scripts are added after step 4, before games need the speed: **step 4b**, done when the same script gives the same result in all three types.

## 12. Known limits

- Python is slow next to C++ engines. Expect small and medium games, not thousands of moving objects with per-object scripts.
- Export must be built on each target operating system.
- Probed on Linux without a screen. Target is macOS; Windows is untested.

## 13. Open decisions

| # | Question | Proposed answer |
| --- | --- | --- |
| 1 | Which computer must it run on first? | macOS (decided). macOS stops at OpenGL 4.1, so rendering targets 3.3 |
| 2 | Is multiplayer needed later? | Yes, asked for later. The server owns Workspace and Lighting, each player owns their character. JSON messages over TCP, 20 updates a second (`runtime/network.py`, `runtime/wire.py`) |
| 3 | Build order: apps first, or 3D first? | Apps first, as in section 11 |
