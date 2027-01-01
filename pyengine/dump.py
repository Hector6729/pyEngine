"""The whole project as dense text, one object a line. Made for programs and AI agents.

python3 -m pyengine.dump <project folder>
"""

import hashlib
import json
import sys

from pyengine.core import Color, Instance, UDim2, Vector2, Vector3, load_project

LEGEND = ("# ref<parent class path | prop=value (only those not at their default) | vectors x,y,z "
          "| 3D is z-up | @ref is another object | *selected")
TYPES = {float: "f", int: "i", bool: "b", str: "s", Vector2: "v2", Vector3: "v3", Color: "rgb",
         UDim2: "u2"}


def script_path(game, node):
    """game.workspace.find("Door"), as a script would write it."""
    if node is game:
        return "game"
    if node.parent is game:
        return f"game.{node.name.lower()}"
    above = script_path(game, node.parent)
    if next(c for c in node.parent.children if c.name == node.name) is node:
        return f"{above}.find({json.dumps(node.name, ensure_ascii=False)})"
    return f"{above}.children[{list(node.parent.children).index(node)}]"


def short(value, refs):
    if isinstance(value, Instance):
        return f"@{refs.get(value, '?')}"
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, Color):
        return "#%02x%02x%02x" % (value.r, value.g, value.b)
    if isinstance(value, (Vector2, Vector3, UDim2)):
        return ",".join(f"{c:g}" for c in value)
    if isinstance(value, float):
        return f"{value:g}"
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def refs_of(game):
    return {node: number for number, node in enumerate((game, *game.descendants()))}


def dump(game, selected=None):
    refs = refs_of(game)
    lines = []
    for node, number in refs.items():
        if node is game:
            continue
        values = [f"{name}={short(getattr(node, name), refs)}"
                  for name, prop in node.properties().items()
                  if name != "name" and getattr(node, name) != prop.default]
        lines.append(" ".join([f"{'*' if node is selected else ''}{number}<{refs[node.parent]}",
                               node.class_name, script_path(game, node), "|", *values]))
    body = "\n".join(lines)
    check = hashlib.sha1(body.encode()).hexdigest()[:12]
    return f"PYENGINE-DUMP objects={len(lines)} sha1={check}\n{LEGEND}\n{body}"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python3 -m pyengine.dump <project folder>")
        return 2
    game, kind = load_project(argv[0])
    print(f"kind={kind}\n{dump(game)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
