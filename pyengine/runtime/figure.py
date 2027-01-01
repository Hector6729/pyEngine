"""How a Character looks: boxes for its head, body, arms and legs, which swing as it walks."""

import math
import time

from pyengine.core import Color, Controller, Vector3

from .math3d import add, rotation_axes
from .rigid import euler, turn_axes

HAIR, EYES = Color(64, 42, 32), Color(30, 30, 36)
# Each box: its size, where it is (an arm or leg: where it hangs from), its colour, and which
# way it swings. Sizes and places are shares of the character's own size, from its middle.
BOXES = (
    ((0.56, 0.36, 0.37), (0, 0, 0.105), "color", 0),
    ((0.42, 0.42, 0.20), (0, 0, 0.395), "skin", 0),
    ((0.46, 0.46, 0.06), (0, -0.01, 0.47), HAIR, 0),
    ((0.46, 0.08, 0.15), (0, -0.20, 0.42), HAIR, 0),
    ((0.06, 0.02, 0.05), (-0.09, 0.21, 0.395), EYES, 0),
    ((0.06, 0.02, 0.05), (0.09, 0.21, 0.395), EYES, 0),
    ((0.18, 0.26, 0.36), (-0.38, 0, 0.28), "skin", 1),
    ((0.18, 0.26, 0.36), (0.38, 0, 0.28), "skin", -1),
    ((0.26, 0.32, 0.43), (-0.145, 0, -0.07), "trousers", -1),
    ((0.26, 0.32, 0.43), (0.145, 0, -0.07), "trousers", 1),
)
ARMS, SWING, RAISED = (6, 7), 0.75, 2.7  # radians


class Box:
    """One of them, with what drawing wants to know of a Part."""
    shape, texture, texture_size, parent = "box", "", 0.0, None


class _Pose:
    def __init__(self, character, now):
        self.boxes = [Box() for _ in BOXES]
        self.then, self.at = now, character.position
        self.told = self.heading = character.rotation.z
        # Where in a step, how wide, how far off the ground; swimming; lying dead.
        self.phase = self.stride = self.lift = self.lean = self.fallen = 0.0


def _walk(character, pose, now):
    """Move the pose on to this moment."""
    seconds, pose.then = min(0.1, max(0.0, now - pose.then)), now
    moved, pose.at = character.position - pose.at, character.position
    x, y, _ = moved / seconds if character.anchored and seconds else character.velocity
    speed, soon = math.hypot(x, y), min(1.0, seconds * 12)
    if character.rotation.z != pose.told:  # a script turned it
        pose.told = pose.heading = character.rotation.z
    if speed > 0.5:
        ahead = math.degrees(math.atan2(-x, y))
        pose.heading += ((ahead - pose.heading + 180) % 360 - 180) * soon
    height = max(0.1, abs(character.size.z))
    pose.phase += speed * seconds * math.tau / (1.5 * height)
    pose.stride += (min(1.0, speed / (1.5 * height)) - pose.stride) * soon
    swimming = character.in_water > 0.5 and not character.grounded
    flying = not character.grounded and not character.anchored and not swimming \
        and not character.tumbles
    pose.lift += (flying - pose.lift) * soon
    pose.lean += ((min(1.2, speed / height) if swimming else 0.0) - pose.lean) * soon * 0.5
    dead = any(isinstance(n, Controller) and not n.alive for n in character.children)
    pose.fallen += (dead - pose.fallen) * soon * 0.7


def limbs(character, still, now=None):
    """The boxes to draw for a Character. still: the game is not running, so it just stands."""
    now = time.perf_counter() if now is None else now
    pose = getattr(character, "_pose", None)
    if pose is None:
        pose = character._pose = _Pose(character, now)
    if not still:
        _walk(character, pose, now)
    turning = character.faces_movement and not character.tumbles and not still
    axes = rotation_axes(Vector3(0, 0, pose.heading) if turning else character.rotation)
    size, middle = tuple(character.size), tuple(character.position)
    if not still:
        down = pose.fallen * (size[2] - size[1]) / 2 + getattr(character, "_raised", 0.0)
        middle = add(middle, (0, 0, -1), down)
        angle = pose.fallen * math.pi / 2 - pose.lean
        if abs(angle) > 1e-3:
            axes = turn_axes(axes, tuple(c * angle for c in axes[0]), 1.0)
    swing = math.sin(pose.phase) * pose.stride * SWING * (1 - pose.lift)
    for index, (box, (part, place, colour, side)) in enumerate(zip(pose.boxes, BOXES)):
        turned = axes
        if side:
            angle = swing * side + pose.lift * (RAISED if index in ARMS else 0.3 * side)
            turned = turn_axes(axes, tuple(c * angle for c in axes[0]), 1.0) if angle else axes
        at = middle
        for axis, share, extent in zip(axes, place, size):
            at = add(at, axis, share * extent)
        box.size = Vector3(*(share * extent for share, extent in zip(part, size)))
        if side:  # it hangs down from there
            at = add(at, turned[2], -box.size.z / 2)
        box.position, box.rotation = Vector3(*at), euler(turned)
        box.color = getattr(character, colour) if isinstance(colour, str) else colour
        box.material, box.transparency = character.material, character.transparency
        box.casts_shadow = character.casts_shadow
    return pose.boxes
