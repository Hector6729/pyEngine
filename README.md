# PyEngine

Make 2D games, 3D games and small apps in Python.

## Start

    python3 -m pip install PySide6 moderngl pymunk
    python3 -m pyengine.editor

## Optional

| What | Command |
|---|---|
| Faster 3D physics (needs a C compiler) | `python3 -m pyengine.native.build` |
| Build a desktop app | `python3 -m pip install pyinstaller`, then File > Build |
| Build a website or a server | File > Build (see [Build](#build)) |
| Run a project without the editor | `python3 -m pyengine.player <folder>` |
| Run the tests | `python3 -m pip install pytest`, then `python3 -m pytest` |

Everything scripts can do: [docs/SCRIPTING.md](docs/SCRIPTING.md).

## Examples

Pick one on the start screen. **Shooter** ("Scrapyard") is a first person shooter: click to aim,
WASD to move, Space to jump, click to shoot, R to reload, Esc to free the mouse.

## Build

File > Build (Ctrl+E) makes the project into:

| Choice | You get | Command line |
|---|---|---|
| Desktop app | runs without Python, on the kind of computer that built it | `python3 -m pyengine.export <project> <out>` |
| Website | a folder for any web host | `python3 -m pyengine.website <project> <out> --serve` |
| Website .zip | the same, ready to upload to itch.io as an HTML game | `python3 -m pyengine.builds webzip <project> <out>` |
| Multiplayer server | a zip with `start.py`, for a computer that stays on | `python3 -m pyengine.builds server <project> <out>` |

A website runs your real scripts in the visitor's browser. Opening its `index.html` from the
folder does not work; it has to come from a web server (`--serve` starts one on your computer).
The page downloads Python from cdn.jsdelivr.net and the 2D physics from files.pythonhosted.org,
so visitors need to be online, and the first visit takes a while.

Websites differ from the app:

- no multiplayer
- no compiled or C scripts (the build refuses)
- 3D: lamps cast no shadows (the sun does), and parts and models have no picture textures
- `files` only lasts until the page is closed; `save_data` is kept by the browser
- `http` only reaches sites that allow it (CORS)
- anyone can read the project and its scripts, so put no passwords in them

## Handles in the World tab

Drag a named axis arrow to move along one axis only. **1**, **2**, **3** pick move, resize
and rotate in 3D, and **L** switches to the part's own axes. Hold **Shift** while resizing
to keep the middle where it is. In 2D the orange knob rotates. **G** hides the ground grid.
Click an end of the compass (top right) to look at the world from that side.

A selected joint (spring, rope, hinge...) can be moved and turned the same way. Drag the ring at the far
end of a rope, rod or spring to hold the other Part somewhere else.

Cameras and PointLights have no shape, so the World tab draws a marker for each. Click it to
select it: a light shows how far it reaches, and a camera shows what it looks at.

## In the editor

| Do | How |
|---|---|
| Add an object | Double-click it in the Toolbox, or use the Insert menu |
| Add a house, tree, door, enemy, checkpoint... | Double-click it under Ready-made in the Toolbox |
| Make a lake | Add Water from the Toolbox and resize it over a dip in the ground |
| Add a model, picture or sound | Drop the file on the window (`.glb` and `.gltf` models keep their pictures) |
| Move a selected object in 3D | Drag it: it stands on, or sticks to, what is under the mouse |
| Select several in 3D | Hold **Shift** and drag a box, or Shift-click each |
| Select what is inside a Model | Click it once for the Model, again for the object |
| Move, turn or resize a whole Model | Select it and use its handles |
| Run your project | Cmd+R; Cmd+. stops it |
| 3D: move, resize, rotate | Keys 1, 2, 3, then drag the handles |
| Look at the selected object | F |
| Change a number | Type it, type a sum (`90/4`), or drag its name or X, Y, Z letter sideways |
| Put a property back to its usual value | The small arrow beside it |
| Change several objects at once | Select them, then change a property |
| Hide or show an object | The eye beside it in Explorer |
| Select several objects | Cmd+click or Shift+click |
| Change snapping | View > Snapping |
| Change the sky, sunlight or fog (3D) | Add Sky, Sun or Fog; they go inside Lighting |
| Give an exported app its own icon | File > Set App Icon |
| In scripts: complete, comment, find | Type two letters, Cmd+/, Cmd+F |
| Jump to a script error | Double-click it in Output |

A project's scripts can do anything your account can. Only run projects you trust.

## Play Here

**Run > Play Here** (Cmd+Shift+R) runs the game in a tab inside the editor. Explorer and
Properties follow it live, and you can change values or use the command bar while it runs.
Stop puts the project back as it was, so nothing changed during play is kept. A script stuck
in an endless loop freezes the editor here; **Play** runs it in a separate window instead.

## Multiplayer

**Play Together** in the Test tab opens two windows of the game, already connected. To let others join a
game, add **Multiplayer menu** from the Toolbox. To run a server without a window:

    python3 -m pyengine.player <folder> --server --port 7777
    python3 -m pyengine.player <folder> --join <address> --port 7777 --name Ann

More in [docs/SCRIPTING.md](docs/SCRIPTING.md).

## Animations

Select a Model and add an Animation: a timeline opens at the bottom. Click a time, then move or turn a
Part, and that is a keyframe. Space plays it, **Done** puts the Parts back.

## Expert mode

**File > Settings** (Cmd+,) has an **Expert mode** switch, made for AI agents rather than people:
buttons become codes, every name and value is shown raw, and a **Machine** panel lists the whole
project as dense text. Untick it in the same place to get back. Without the editor:

    python3 -m pyengine.dump <folder>

## Moving around the 3D World tab

Hold **W A S D** to fly, **E** and **Q** to go up and down, drag empty space to look, scroll to
zoom, and press **F** to jump to the selected object.

## Joint dots

Drag a joint's dot in the World tab to move where it holds its Part. The dot slides across the
screen and catches on the Part's middle, faces, edges and corners. Turn the view to set depth.

## Toolbar

The tabs across the top (Home, Model, Terrain, Test, View) hold the common actions; buttons
marked ▾ open a menu. **Terrain > Sculpt**: hold the mouse to raise the ground, Shift to lower it.
Adding Terrain removes the Baseplate, and Undo brings it back.

New to scripts? Start with [docs/SCRIPTS_GUIDE.md](docs/SCRIPTS_GUIDE.md).

Building with an AI agent? Give it [docs/AI_GUIDE.md](docs/AI_GUIDE.md).

## Making the app

On a Mac: `python3 packaging/build_release.py`. The result is `dist/PyEngine.app`, and
`dist/PyEngine-mac.zip` to share. It runs on Macs with the same kind of processor as yours. It is
not notarised, so on another Mac open it once, then allow it under System Settings > Privacy &
Security. Exporting games and compiled Python need the same Python version installed
(export also needs `pip install pyinstaller PySide6 moderngl pymunk`); C scripts need
`xcode-select --install`.
