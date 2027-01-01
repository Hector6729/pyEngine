"""Projects on disk: plain JSON plus one file per script. Loading runs no project code."""

import json
import os
import re
import shutil
from pathlib import Path

from .instance import SERVICES, Game, Instance, ModuleScript, Script
from .types import Color, UDim2, Vector2, Vector3

FORMAT_VERSION = 2
PROJECT_TYPES = ("app", "2d", "3d")
_VALUE_TYPES = (Vector2, Vector3, UDim2, Color)
_SCRIPT_FILE = re.compile(r"[A-Za-z0-9_-]+\.(py|c)")
_ID = re.compile(r"[0-9a-f]{32}")


class ProjectError(Exception):
    pass


def _z_up(meta, scene):
    """Version 2 made z the vertical axis in 3D. Old (x, y, z) is now (x, -z, y)."""
    def turn(v):
        return [v[0], -v[2], v[1]]

    def walk(entry):
        kind, props = entry.get("class"), entry.get("props", {})
        for name in ("position", "rotation", "velocity", "angular_velocity", "gravity_3d",
                     "sun_direction", "direction", "axis", "offset", "focus"):
            value = props.get(name)
            if isinstance(value, list) and len(value) == 3:
                props[name] = turn(value)
        size = props.get("size")
        if isinstance(size, list) and len(size) == 3:
            props["size"] = [size[0], size[2], size[1]]
        if kind == "Terrain" and props.get("heights"):
            side = max(1, min(128, props.get("cells", 32))) + 1
            values = props["heights"].split()
            values = (values + ["0"] * side ** 2)[:side ** 2]
            rows = [values[i:i + side] for i in range(0, side ** 2, side)]
            props["heights"] = " ".join(v for row in reversed(rows) for v in row)
        if kind == "Animation" and props.get("keyframes"):
            frames = json.loads(props["keyframes"])
            for frame in frames:
                frame["root"] = turn(frame["root"][:3]) + turn(frame["root"][3:])
                frame["pose"] = {n: turn(v[:3]) + turn(v[3:]) for n, v in frame["pose"].items()}
            props["keyframes"] = json.dumps(frames, separators=(",", ":"))
        for child in entry.get("children", ()):
            walk(child)

    walk(scene)
    return meta, scene


MIGRATIONS = {1: _z_up}  # old version -> function(project, scene) that upgrades one step


def write_atomically(path, text):
    """Replace a file in one step, keeping the previous version as .bak."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    backup = path.with_name(path.name + ".bak")
    # Remove first, so a link planted in a shared project is never written through.
    temp.unlink(missing_ok=True)
    with open(temp, "x", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    if path.exists():
        backup.unlink(missing_ok=True)
        shutil.copy2(path, backup)
    os.replace(temp, path)


def _read(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _script_file(node):
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", node.name)[:40] or "script"
    suffix = "c" if getattr(node, "language", "python") == "c" else "py"
    return f"{stem}_{node.id}.{suffix}"


def _listed_scripts(entry):
    if "source_file" in entry:
        yield entry["source_file"]
    for child in entry.get("children", ()):
        yield from _listed_scripts(child)


def save_project(game, folder, project_type="app"):
    if project_type not in PROJECT_TYPES:
        raise ValueError(f"project type must be one of {', '.join(PROJECT_TYPES)}")
    folder = Path(folder)
    if not (folder / "scripts").resolve().is_relative_to(folder.resolve()):
        raise ProjectError("the scripts folder points outside the project")
    inside = {game, *game.descendants()}
    scripts = {}

    def encode(node):
        entry = {"class": node.class_name, "id": node.id, "props": {}}
        for key, prop in node.properties().items():
            value = getattr(node, key)
            if key == "source" and isinstance(node, (Script, ModuleScript)):
                entry["source_file"] = _script_file(node)
                scripts[entry["source_file"]] = value
            elif prop.is_reference:
                entry["props"][key] = value.id if value in inside else None
            elif prop.kind is dict:
                entry["props"][key] = dict(value)
            elif isinstance(value, _VALUE_TYPES):
                entry["props"][key] = list(value)
            else:
                entry["props"][key] = value
        entry["children"] = [encode(child) for child in node.children]
        return entry

    scene = encode(game)
    try:
        previous = set(_listed_scripts(json.loads(_read(folder / "scene.json"))))
    except (OSError, ValueError):
        previous = set()

    for filename, source in scripts.items():
        write_atomically(folder / "scripts" / filename, source)
    meta = {"format_version": FORMAT_VERSION, "name": game.name, "type": project_type}
    write_atomically(folder / "project.json", json.dumps(meta, indent=2) + "\n")
    write_atomically(folder / "scene.json", json.dumps(scene, indent=2) + "\n")

    # Scripts that were deleted or renamed: set aside, never erased.
    for filename in previous - set(scripts):
        old = folder / "scripts" / filename
        if _SCRIPT_FILE.fullmatch(filename) and old.exists():
            os.replace(old, old.with_name(filename + ".bak"))


def load_project(folder):
    """Return (game, project_type)."""
    folder = Path(folder)
    try:
        meta = json.loads(_read(folder / "project.json"))
        version = meta["format_version"]
        if type(version) is not int or version < 1:
            raise ProjectError("the format version is not valid")
        if version > FORMAT_VERSION:
            raise ProjectError("this project was made by a newer version of PyEngine")
        scene = json.loads(_read(folder / "scene.json"))
        while version < FORMAT_VERSION:
            meta, scene = MIGRATIONS[version](meta, scene)
            version += 1
        if meta["type"] not in PROJECT_TYPES:
            raise ProjectError(f"unknown project type {meta['type']!r}")
        return _decode(scene, folder), meta["type"]
    except ProjectError:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError,
            RecursionError) as error:
        raise ProjectError(f"could not load {folder}: {error}") from error


def _decode(scene, folder):
    by_id, references = {}, []

    def build(entry, parent):
        kind = Instance.classes.get(entry["class"])
        if kind is None:
            raise ProjectError(f"unknown class {entry['class']!r}")
        if (parent is None) != (kind is Game):
            raise ProjectError("the scene must have exactly one Game, at the top")
        node = Game(services=False) if kind is Game else kind()
        if not _ID.fullmatch(entry["id"]):
            raise ProjectError("an object id is not valid")
        if entry["id"] in by_id:
            raise ProjectError("two objects have the same id")
        node.id = entry["id"]
        by_id[node.id] = node
        known = node.properties()
        for key, value in entry["props"].items():
            if key not in known:
                raise ProjectError(f"{kind.__name__} has no property {key!r}")
            if known[key].is_reference:
                references.append((node, key, value))
                continue
            if known[key].kind in _VALUE_TYPES:
                value = known[key].kind(*value)
            setattr(node, key, value)
        if "source_file" in entry:
            filename = entry["source_file"]
            if not _SCRIPT_FILE.fullmatch(filename):
                raise ProjectError(f"unsafe script file name {filename!r}")
            path = folder / "scripts" / filename
            if not path.resolve().is_relative_to(folder.resolve()):
                raise ProjectError(f"{filename} points outside the project")
            node.source = _read(path)
        if parent is not None:
            node.parent = parent
            node._locked = kind in SERVICES
        for child in entry["children"]:
            build(child, node)
        return node

    game = build(scene, None)
    found = [type(child) for child in game.children if type(child) in SERVICES]
    if sorted(found, key=SERVICES.index) != list(SERVICES):
        raise ProjectError("each service must appear exactly once")
    for node, key, target in references:
        setattr(node, key, None if target is None else by_id[target])
    return game
