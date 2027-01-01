"""Writes docs/AI_GUIDE.md. The class reference comes from the code, so it cannot drift.

    python3 tools/make_ai_guide.py"""

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pyengine.core import Instance, UDim2, Vector2, Vector3, Color  # noqa: E402

HIDDEN = {"Instance", "Game"}
INTERNAL = {"LightingEffect", "advance", "apply"}
# What each event hands to its function.
EVENTS = {
    "changed": "property_name", "child_added": "child", "child_removed": "child",
    "attribute_changed": "name", "before_step": "dt", "heartbeat": "dt", "key_pressed": "key",
    "clicked": "", "submitted": "", "toggled": "checked", "moved": "value",
    "cell_selected": "ref", "edited": "ref", "touched": "other", "arrived": "",
    "respawned": "", "died": "", "triggered": "", "fired": "whatever fire() was given", "finished": "",
}
READ_ONLY = {"grounded": "bool, standing on something", "in_water": "0 to 1, how much of it is under Water",
             "alive": "bool", "mass": "float",
             "centre": "where the camera looks", "shown": "bool, the prompt is on screen",
             "playing": "bool", "time": "seconds since it started", "length": "seconds", "side": "points along one edge",
             "position": "Vector, the middle of everything inside",
             "workspace": "", "backend": None}


def plain(value):
    if isinstance(value, (Vector2, Vector3, Color, UDim2)):
        return f"{type(value).__name__}({', '.join(f'{c:g}' for c in value)})"
    if isinstance(value, str) or isinstance(value, (bool, int, float)) or value is None:
        return repr(value)
    return "{}"


def reference():
    out = []
    for name, kind in [("Instance", Instance), *Instance.classes.items()]:
        if name in INTERNAL or name == "Game":
            continue
        base = kind.__bases__[0].__name__
        out.append(f"### {name}" + (f" (also everything in {base})"
                                    if kind is not Instance and base != "object" else ""))
        if kind.__doc__ and name != "Instance":
            out.append(" ".join(kind.__doc__.split()))
        properties, events, extra = [], [], []
        for key, value in vars(kind).items():
            if key.startswith("_") or key in INTERNAL or key == "classes":
                continue
            if key in kind.properties():
                prop = kind.properties()[key]
                choices = f", one of {', '.join(map(repr, prop.choices))}" if prop.choices else ""
                what = "object" if prop.is_reference else prop.kind.__name__
                properties.append(f"`{key}` ({what}{choices}) = `{plain(prop.default)}`")
            elif type(value).__name__ == "Event":
                events.append(f"`{key}({EVENTS[key]})`")
            elif isinstance(value, property):
                if READ_ONLY.get(key) is not None:
                    extra.append(f"`{key}` (read only: {READ_ONLY[key]})")
            elif inspect.isfunction(value):
                signature = str(inspect.signature(value)).replace("(self, ", "(")
                signature = signature.replace("(self)", "()")
                extra.append(f"`{key}{signature}`")
            elif isinstance(value, classmethod):
                extra.append(f"`{key}()`")
        for title, items in (("Properties", properties), ("Events", events), ("Also", extra)):
            if items:
                out.append(f"- {title}: " + "; ".join(items))
        out.append("")
    return "\n".join(out)


def main():
    head = (ROOT / "tools" / "ai_guide_head.md").read_text(encoding="utf-8")
    engine = (ROOT / "pyengine" / "native" / "engine.h").read_text(encoding="utf-8")
    text = (head + "\n## Every class\n\n" + reference()
            + "\n## The C interface (engine.h)\n\n```c\n" + engine + "```\n")
    (ROOT / "docs" / "AI_GUIDE.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
