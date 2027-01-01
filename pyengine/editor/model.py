"""Editing rules that need no window: what goes where, names, and text <-> values."""

import re

from pyengine.core import (BindableEvent, ProximityPrompt, Animation, Terrain, BallSocket, Hinge, Joint, Rod, Rope, Spring, Weld, Model, SpawnPoint, NameTag, ParticleEmitter, BoolValue, CheckBox, Character, Water, ClickDetector, Controller, ImageLabel,
                           NumberValue, ProgressBar, Slider, TextValue, Fog, Lighting, LightingEffect, Sky, Sun, Button, Camera2D, Camera3D, StaticCamera, Color, DataGrid, Folder, Frame, Gui,
                           GuiObject, Label, Layout, MeshPart, ModuleScript, Node2D, Node3D,
                           Part, PointLight, Script, Sound, Sprite, Storage, TextBox, TileMap, TileType,
                           UDim2, Vector2, Vector3, Window, Workspace)

INSERTABLE = (Window, Frame, Label, Button, TextBox, DataGrid, Layout, Sprite, TileMap, TileType,
              Camera2D, Part, Character, Water, MeshPart, PointLight, Camera3D, StaticCamera, CheckBox, Slider, ProgressBar, ImageLabel, Controller,
              ClickDetector, ParticleEmitter, NameTag, Model, SpawnPoint, BallSocket, Hinge, Weld, Rope, Rod, Spring, Terrain, Animation, ProximityPrompt, BindableEvent, NumberValue, TextValue, BoolValue, Sky, Sun, Fog, Sound, Folder, Script, ModuleScript)
TUPLES = (UDim2, Vector2, Vector3, Color)


def is_service(node):
    return node.parent is not None and node.parent.parent is None


def in_storage(node):
    while node is not None and not isinstance(node, Storage):
        node = node.parent
    return node is not None


def can_parent(kind, parent):
    """May an object of class `kind` be placed inside `parent`?"""
    if parent is None or parent.parent is None:
        return False  # the Game root holds only services
    if isinstance(parent, (Storage, Folder)) and in_storage(parent):
        return True  # it keeps anything, ready to be copied into the game
    if issubclass(kind, LightingEffect):
        return isinstance(parent, Lighting)
    if issubclass(kind, (Controller, ClickDetector, ParticleEmitter, NameTag, ProximityPrompt)):
        return isinstance(parent, (Part, Sprite))
    if issubclass(kind, Animation):
        return isinstance(parent, (Model, Part, Sprite))
    if issubclass(kind, Joint):
        return isinstance(parent, Part)
    if issubclass(kind, Window):
        return isinstance(parent, Gui)
    if issubclass(kind, Layout):
        return isinstance(parent, (Window, Frame))
    if issubclass(kind, GuiObject):
        return isinstance(parent, (Window, GuiObject))
    if issubclass(kind, (Node2D, Node3D, Camera3D)):
        return isinstance(parent, (Workspace, Folder, Node2D, Node3D))
    if issubclass(kind, TileType):
        return isinstance(parent, TileMap)
    if issubclass(kind, Folder):
        return not isinstance(parent, (Gui, Window, GuiObject))
    return True


def insert_target(kind, selected, game):
    """Where the Toolbox puts a new object. Only containers take it; right-click for others."""
    if isinstance(selected, (Storage, Folder)) and in_storage(selected):
        return selected
    if issubclass(kind, LightingEffect):
        return game.lighting
    if issubclass(kind, (Controller, ClickDetector, ParticleEmitter, NameTag, ProximityPrompt)):
        node = selected
        while node is not None and not isinstance(node, (Part, Sprite)):
            node = node.parent
        return node
    if issubclass(kind, Animation):
        node = selected
        while node is not None and not isinstance(node, (Model, Part, Sprite)):
            node = node.parent
        return node.parent if isinstance(node, (Part, Sprite)) and isinstance(node.parent, Model) else node
    if issubclass(kind, Joint):
        node = selected
        while node is not None and not isinstance(node, Part):
            node = node.parent
        return node
    if issubclass(kind, Window):
        return game.gui
    if issubclass(kind, (GuiObject, Layout)):
        containers = (Window, Frame)
    elif issubclass(kind, TileType):
        containers = (TileMap,)
    elif issubclass(kind, (Node2D, Node3D, Camera3D)):
        containers = (Folder, type(game.workspace), type(game.storage))
    elif issubclass(kind, (Script, ModuleScript)):
        containers = (Folder, type(game.scripts))
    else:
        containers = (Folder, type(game.workspace), type(game.storage), type(game.scripts),
                      type(game.assets), type(game.lighting))
    node = selected
    while node is not None:
        if isinstance(node, containers) and can_parent(kind, node):
            return node
        node = node.parent
    if issubclass(kind, (GuiObject, Layout)):
        return next((c for c in game.gui.children if isinstance(c, Window)), None)
    if issubclass(kind, (Script, ModuleScript)):
        return game.scripts
    if issubclass(kind, TileType):
        return None
    return game.workspace


def free_name(base, parent):
    taken = {child.name for child in parent.children}
    name, number = base, 2
    while name in taken:
        name, number = f"{base}{number}", number + 1
    return name


def snap(number, step):
    """number rounded to the nearest step; a step of 0 leaves it (almost) alone."""
    return round(number / step) * step if step else round(number, 3)


def to_text(value):
    if isinstance(value, TUPLES):
        return ", ".join(f"{part:g}" for part in value)
    return str(value)


def number(text):
    """A number, or a sum such as 90/4 + 1."""
    try:
        if re.fullmatch(r"(?!.*\*\*)(?!.*\)\s*\()[\d.+\-*/() ]+", text):
            return eval(text, {"__builtins__": {}})
        return float(text)
    except (ArithmeticError, SyntaxError, TypeError, ValueError):
        raise ValueError(f"{text.strip()!r} is not a number") from None


def from_text(kind, text):
    if kind in TUPLES:
        parts = [p.strip() for p in text.split(",")]
        expected = len(kind.__dataclass_fields__)
        if len(parts) != expected:
            raise ValueError(f"expected {expected} numbers separated by commas")
        return kind(*(round(number(p)) if kind is Color else float(number(p)) for p in parts))
    if kind in (int, float):
        return round(number(text)) if kind is int else float(number(text))
    return text
