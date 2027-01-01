"""Works out what stands before a dot in a script, to suggest what can come after it.

It reads the project but never runs script code: only plain names, properties, find("...") and
making an object are understood."""

import ast
import re

from pyengine.core import Color, Instance, Signal, UDim2, Vector2, Vector3
from pyengine.runtime.input import Input

VALUES = {kind.__name__: kind for kind in (Color, UDim2, Vector2, Vector3)}
SERVICES = ("workspace", "lighting", "gui", "scripts", "storage", "assets")


def _before_dot(text):
    """The expression that ends at this dot, such as game.workspace.find("Door")."""
    for start in range(len(text)):
        if start and (text[start - 1].isalnum() or text[start - 1] in "_.\"'"):
            continue
        try:
            return ast.parse(text[start:].strip(), mode="eval").body
        except (SyntaxError, ValueError):
            continue
    return None


def _assigned(name, source):
    """What the script last set this name to."""
    found = re.findall(rf"^[ \t]*{re.escape(name)}[ \t]*=[ \t]*([^=\n].*)$", source, re.M)
    try:
        return ast.parse(found[-1].strip(), mode="eval").body if found else None
    except (SyntaxError, ValueError):
        return None


def resolve(node, game, script, source, depth=0):
    """The object, or the class, that an expression stands for. None if it is not clear."""
    if node is None or depth > 8:
        return None

    def go(inner):
        return resolve(inner, game, script, source, depth + 1)

    if isinstance(node, ast.Await):
        return go(node.value)
    if isinstance(node, ast.Name):
        known = {"game": game, "script": script, "input": Input, "mouse": Input().mouse}
        return known[node.id] if node.id in known else go(_assigned(node.id, source))
    if isinstance(node, ast.Attribute):
        owner = go(node.value)
        kind = owner if isinstance(owner, type) else type(owner)
        if not issubclass(kind, Instance):
            return Input().mouse if kind is Input and node.attr == "mouse" else None
        if kind is not owner and node.attr in (*SERVICES, "parent"):
            return getattr(owner, node.attr, None)
        prop = kind.properties().get(node.attr)
        if prop is not None:
            value = getattr(owner, node.attr) if kind is not owner else None
            return value if isinstance(value, Instance) else prop.kind
        return Signal if type(getattr(kind, node.attr, None)).__name__ == "Event" else None
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name):
            return Instance.classes.get(node.func.id) or VALUES.get(node.func.id)
        if isinstance(node.func, ast.Attribute):
            owner = go(node.func.value)
            if node.func.attr == "clone":
                return owner
            if (node.func.attr == "find" and isinstance(owner, Instance) and node.args
                    and isinstance(node.args[0], ast.Constant)):
                return owner.find(node.args[0].value, recursive=len(node.args) > 1)
    return None


def after_dot(line, game, script, source):
    """Names that can follow the last dot of this line, or None if that is not known."""
    target = resolve(_before_dot(line.rstrip(".")), game, script, source)
    if target is None:
        return None
    kind = target if isinstance(target, type) else type(target)
    names = {n for n in dir(kind) if not n.startswith("_")}
    if kind is Input:
        names |= {"key_down", "key_up", "held"}
    elif not isinstance(target, type) and not isinstance(target, Instance):
        names |= {n for n in vars(target) if not n.startswith("_")}
    if issubclass(kind, Instance):
        names = (names - {"classes", "properties"}) | {"id"}
    return names


def names_in_find(line, game, script, source):
    """Inside find(" the names that are there to be found, else None."""
    match = re.search(r"""^(.*)\.find\(["']([^"']*)$""", line)
    if not match:
        return None
    owner = resolve(_before_dot(match[1]), game, script, source)
    return {c.name for c in owner.children} if isinstance(owner, Instance) else None
