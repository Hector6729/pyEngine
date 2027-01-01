"""Keyframe animation for a Model's Parts or Sprites (or a single one). The Animation panel in
the editor writes the keyframes; scripts play them."""

import json
import math

from .instance import Instance
from .property import Property
from .scene2d import Sprite
from .scene3d import Part
from .signal import Event
from .types import Vector2, Vector3

ROOT = ""  # the track of the first Part, which the others are measured from


def _bounce(x):
    """Falls into place and hops a few times."""
    for end, shift, height in ((1, 0, 0), (2, 1.5, 0.75), (2.5, 2.25, 0.9375), (9, 2.625, 0.984375)):
        if x * 2.75 <= end:
            return (x * 2.75 - shift) ** 2 + height


EASE = {"linear": lambda x: x, "smooth": lambda x: x * x * (3 - 2 * x),
        "bounce": _bounce, "hold": lambda x: float(x >= 1)}


def _spin(x, y, degrees):
    """Turn a flat offset the way a part's z rotation turns it."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return x * c - y * s, x * s + y * c


def place_of(body):
    """(x, y, z, turn x, turn y, turn z) of a Part or Sprite."""
    if isinstance(body, Sprite):
        return (*body.position, 0.0, 0.0, 0.0, body.rotation)
    return (*body.position, *body.rotation)


def put(body, place):
    x, y, z, rx, ry, rz = place
    if isinstance(body, Sprite):
        body.position, body.rotation = Vector2(x, y), rz
    else:
        body.position, body.rotation = Vector3(x, y, z), Vector3(rx, ry, rz)


def seen_from(root, place):
    """A place measured from the root's, as tracks hold it."""
    x, y = _spin(place[0] - root[0], place[1] - root[1], -root[5])
    return [round(v, 3) + 0.0 for v in (x, y, place[2] - root[2], place[3], place[4],
                                        place[5] - root[5])]


def _out_from(root, seen):
    x, y = _spin(seen[0], seen[1], root[5])
    return (root[0] + x, root[1] + y, root[2] + seen[2], seen[3], seen[4], seen[5] + root[5])


class Animation(Instance):
    """Put inside a Model (or a Part). Keyframes hold where each Part is, measured from the
    first Part, so a character can walk about while its arms move."""

    keyframes = Property(str, "")  # written by the Animation panel, or by add_keyframe
    looped = Property(bool, True)
    autoplay = Property(bool, True)
    speed = Property(float, 1.0)
    easing = Property(str, "linear", choices=tuple(EASE))
    finished = Event()

    def parts(self):
        """{name: Part} this animation moves, the first one being the root."""
        owner = self.parent
        found = [owner] if isinstance(owner, (Part, Sprite)) else []
        found += [n for n in owner.descendants() if isinstance(n, (Part, Sprite))] if owner else []
        named = {}
        for part in found:
            named.setdefault(part.name, part)
        return named

    def frames(self):
        return json.loads(self.keyframes) if self.keyframes else []

    def tracks(self):
        """{name of a Part, or "" for the first one: {time: where it is then}}"""
        cached = getattr(self, "_tracks", None)
        if cached is None or cached[0] != self.keyframes:
            found = {}
            for frame in self.frames():
                if "root" in frame:
                    found.setdefault(ROOT, {})[frame["time"]] = frame["root"]
                for name, seen in frame.get("pose", {}).items():
                    found.setdefault(name, {})[frame["time"]] = seen
            self._tracks = cached = self.keyframes, found
        return cached[1]

    @staticmethod
    def written(tracks):
        """The keyframes text for these tracks."""
        frames = {}
        for name, track in tracks.items():
            for time, seen in track.items():
                time = round(max(0.0, time), 3)
                frame = frames.setdefault(time, {"time": time})
                if name == ROOT:
                    frame["root"] = seen
                else:
                    frame.setdefault("pose", {})[name] = seen
        return json.dumps([frames[t] for t in sorted(frames)], separators=(",", ":")) \
            if frames else ""

    @property
    def length(self):
        return max((time for track in self.tracks().values() for time in track), default=0.0)

    @property
    def time(self):
        """Seconds since it started playing."""
        return getattr(self, "_time", 0.0)

    def capture(self):
        """Where every Part is now: {name: place}, as tracks hold it."""
        parts = self.parts()
        if not parts:
            return {}
        first = next(iter(parts))
        root = place_of(parts[first])
        pose = {ROOT: [round(v, 3) + 0.0 for v in root]}
        pose.update((name, seen_from(root, place_of(part)))
                    for name, part in parts.items() if name != first)
        return pose

    def add_keyframe(self, gap=0.5):
        """Remember how the Parts stand now, `gap` seconds after the last keyframe."""
        pose = self.capture()
        if not pose:
            raise ValueError("put the Animation inside a Model or a Part first")
        tracks = {name: dict(track) for name, track in self.tracks().items()}
        time = round(self.length + max(0.05, gap), 3) if tracks else 0.0
        for name, seen in pose.items():
            tracks.setdefault(name, {})[time] = seen
        self.keyframes = self.written(tracks)

    def remove_keyframe(self):
        """Forget the last keyframe."""
        last = self.length
        self.keyframes = self.written({name: {t: seen for t, seen in track.items() if t != last}
                                       for name, track in self.tracks().items()})

    def play(self):
        self._time, self._playing, self._base = 0.0, True, None

    def stop(self):
        self._playing = False

    @property
    def playing(self):
        return getattr(self, "_playing", False)

    def _at(self, track, time):
        times = sorted(track)
        after = next((t for t in times if t >= time), times[-1])
        before = max((t for t in times if t <= time), default=times[0])
        share = (time - before) / (after - before) if after > before else 1.0
        share = EASE[self.easing](max(0.0, min(1.0, share)))
        return [a + ((b - a + 180) % 360 - 180 if i > 2 else b - a) * share
                for i, (a, b) in enumerate(zip(track[before], track[after]))]

    def apply(self, time):
        """Stand the Parts as they are at this time."""
        tracks, parts = self.tracks(), self.parts()
        if not tracks or not parts:
            return
        first = next(iter(parts))
        root, track = parts[first], tracks.get(ROOT, {})
        # The root only moves if the keyframes move it, starting from where it is now.
        moves = len({tuple(seen) for seen in track.values()}) > 1
        if moves:
            if getattr(self, "_base", None) is None:
                self._base = place_of(root)
                self._rest = self.capture()
            start = track[min(track)]
            put(root, [b + n - s for b, n, s in zip(self._base, self._at(track, time), start)])
        now = place_of(root)
        for name, part in parts.items():
            if name == first:
                continue
            if name in tracks:
                seen = self._at(tracks[name], time)
            elif moves and name in self._rest:  # it has no keyframes, but goes along
                seen = self._rest[name]
            else:
                continue
            put(part, _out_from(now, seen))
            part.velocity = type(part.velocity)()

    def advance(self, dt):
        if not self.playing:
            return
        length = self.length
        self._time += dt * self.speed
        done = self._time >= length
        if done and self.looped and length > 0:
            self._time %= length
            done = False
        self.apply(min(self._time, length))
        if done:
            self._playing = False
            self.finished.fire()
