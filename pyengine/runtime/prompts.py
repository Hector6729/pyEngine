"""Which ProximityPrompt is showing, and pressing its key."""

import math

from pyengine.core import Controller, Part, ProximityPrompt, Sprite


def players(workspace):
    return [c.parent for c in workspace.descendants()
            if isinstance(c, Controller) and c.player and isinstance(c.parent, (Part, Sprite))
            and not c.parent._remote]


def update(workspace):
    """Show only the nearest prompt in reach of a player."""
    nodes = list(workspace.descendants())
    bodies = players(workspace) or [n for n in nodes if n.name == "Player"
                                    and isinstance(n, (Part, Sprite))]
    best = None
    for prompt in nodes:
        if not isinstance(prompt, ProximityPrompt):
            continue
        prompt._shown = False
        owner = prompt.parent
        if not prompt.enabled or not isinstance(owner, (Part, Sprite)):
            continue
        for body in bodies:
            if type(body.position) is type(owner.position):
                away = math.dist(tuple(body.position), tuple(owner.position))
                if away <= prompt.distance and (best is None or away < best[0]):
                    best = (away, prompt)
    if best:
        best[1]._shown = True


def press(workspace, key):
    for prompt in workspace.descendants():
        if isinstance(prompt, ProximityPrompt) and prompt.shown \
                and key.upper() == prompt.key.upper():
            prompt.triggered.fire()
