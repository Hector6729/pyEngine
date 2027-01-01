"""Where a sound is heard from: how loud, and how far to the left or right. No toolkit here."""

import math
from array import array

from pyengine.core import Part, Sprite

from .math3d import dot, sub

FAR_SIDE = 0.9  # how much quieter the other ear gets for a sound right beside you


def place(sound):
    """Where it comes from, or None for a sound that is not in a Part or Sprite."""
    body = sound.parent
    if isinstance(body, Part):
        return tuple(body.position)
    if isinstance(body, Sprite):
        return (body.position.x, body.position.y, 0.0)
    return None


def loudness(sound, ears):
    share = 1.0
    if sound.range > 0 and ears is not None and isinstance(sound.parent, Part):
        share = max(0.0, 1 - math.dist(ears, tuple(sound.parent.position)) / sound.range)
    return max(0.0, min(1.0, sound.volume * share))


def pan(sound, ears, right, wide=0.0):
    """-1 is fully left, 1 fully right. wide: in 2D, how far to the side counts as fully."""
    at = place(sound)
    if at is None or ears is None:
        return 0.0
    offset = sub(at, ears)
    # In 3D it is the direction that counts; very close by, it fades to the middle.
    far = wide or max(4.0, math.hypot(*offset))
    return max(-1.0, min(1.0, dot(offset, right) / far))


def gains(side):
    """(left, right) for a pan. In the middle both ears get the whole sound."""
    return 1.0 - FAR_SIDE * max(0.0, side), 1.0 - FAR_SIDE * max(0.0, -side)


def mix(samples, at, frames, left, right, speed=1.0, loop=False):
    """The next piece of 16-bit stereo `samples`, from frame `at`, with each side turned
    down as asked. Returns (the piece, where to go on from)."""
    total = len(samples) // 2
    if not total:
        return array("h"), at
    if not loop:
        frames = min(frames, max(0, math.ceil((total - at) / speed)))
    if speed == 1.0 and at == int(at) and at + frames <= total:
        start = int(at)
        lefts = samples[2 * start:2 * (start + frames):2]
        rights = samples[2 * start + 1:2 * (start + frames):2]
    else:
        picked = [int(at + i * speed) % total for i in range(frames)]
        lefts = array("h", [samples[2 * i] for i in picked])
        rights = array("h", [samples[2 * i + 1] for i in picked])
    out = array("h", bytes(4 * len(lefts)))
    out[0::2] = array("h", [int(v * left) for v in lefts])
    out[1::2] = array("h", [int(v * right) for v in rights])
    at += frames * speed
    return out, at % total if loop else at
