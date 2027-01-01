# PyEngine 0.1.0

A game and app engine in Python, with an editor organised like Roblox Studio.

- 3D games, 2D games and apps (calculator, spreadsheet, forms)
- Editor with Explorer, Properties, scripting, terrain, animation and Play Here
- Physics, joints, multiplayer, stereo sound, first person controls
- Builds a desktop app, a website, a website .zip (itch.io) or a multiplayer server
- Examples: calculator, spreadsheet, platformer, obstacle course and a first person shooter

## Install

Needs Python 3.12 or newer.

```
python3 -m pip install "PySide6>=6.10" "moderngl>=5.12" "pymunk>=7"
python3 -m pyengine.native.build    # optional: faster 3D physics, needs a C compiler
python3 -m pyengine.editor
```

Project scripts are ordinary Python and are not sandboxed: only open projects you trust.
