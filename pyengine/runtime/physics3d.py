"""Simple box physics for parts that do not tumble: moving parts do not push each other around
like a full physics engine would. Upright boxes are solved here; what is not one (a ramp, a wedge)
stays out of solve() and is handled by shapes.py afterwards.

Each step copies the parts into flat lists and moves them with solve(). The same solver exists
in C (pyengine/native/physics3d.c); it is used when it has been built. Keep the two alike."""

import math
from array import array
from bisect import bisect_left, bisect_right

from pyengine import native
from pyengine.core import Controller, Part, Vector3

from .math3d import add, rotation_axes, sub
from .rigid import joints_in, jointed_parts, moves
from .shapes import awkward, slide, touching

MAX_SPEED = 200.0
TOUCH = 0.05  # parts closer than this count as touching
MARGIN = -1e-6  # for collisions: faces that only meet do not overlap
WIDE = 16.0  # anchored parts wider than this are always checked
ANCHORED, SOLID = 1, 2


class _Nearby:
    """Finds overlapping parts without comparing against every one: anchored parts are sorted
    along x, and only that slice, the very wide ones and the moving ones are checked."""

    def __init__(self, pos, size, flags):
        self.pos, self.size, self.flags = pos, size, flags
        narrow, self.always = [], []
        for i, kind in enumerate(flags):
            if kind & ANCHORED and size[i * 3] <= WIDE:
                narrow.append((pos[i * 3], i))
            else:
                self.always.append(i)
        narrow.sort()
        self.xs = [x for x, _ in narrow]
        self.narrow = [i for _, i in narrow]

    def first(self, at, extent, margin, start, skip, need):
        """The lowest index from start on that overlaps the box at/extent, or -1."""
        reach = (extent[0] + WIDE) / 2 + margin
        low = bisect_left(self.xs, at[0] - reach)
        high = bisect_right(self.xs, at[0] + reach)
        pos, size, flags = self.pos, self.size, self.flags
        x, y, z = at
        w, h, d = extent
        best = -1
        for group in (self.always, self.narrow[low:high]):
            for i in group:
                if i < start or i == skip or (best >= 0 and i >= best) or flags[i] & need != need:
                    continue
                k = i * 3
                if (abs(x - pos[k]) < (w + size[k]) / 2 + margin
                        and abs(y - pos[k + 1]) < (h + size[k + 1]) / 2 + margin
                        and abs(z - pos[k + 2]) < (d + size[k + 2]) / 2 + margin):
                    best = i
        return best


def solve(pos, size, velocity, flags, ground, ground_at, gravity, dt):
    """Move every part that is not anchored, updating the lists in place. ground[i] is the part
    that i stands on (or -1). Returns (grounded, touching pairs of indices)."""
    nearby = _Nearby(pos, size, flags)
    count = len(flags)
    grounded = [False] * count
    for i in range(count):
        if flags[i] & ANCHORED:
            continue
        k = i * 3
        at, extent = pos[k:k + 3], size[k:k + 3]
        stood = ground[i]
        if stood >= 0:  # ride along with a moving platform
            for axis in range(3):
                at[axis] += pos[stood * 3 + axis] - ground_at[k + axis]
            ground[i] = -1
        speed = [max(-MAX_SPEED, min(MAX_SPEED, velocity[k + a] + gravity[a] * dt))
                 for a in range(3)]
        steps = 1
        if flags[i] & SOLID:
            # A script may have moved a part into this one: leave by the shortest way.
            j = nearby.first(at, extent, MARGIN, 0, i, SOLID)
            while j >= 0:
                centre = pos[j * 3:j * 3 + 3]
                depth = [(extent[a] + size[j * 3 + a]) / 2 - abs(at[a] - centre[a])
                         for a in range(3)]
                axis = depth.index(min(depth))
                direction = 1 if at[axis] >= centre[axis] else -1
                at[axis] += direction * depth[axis]
                if speed[axis] * direction < 0:
                    speed[axis] = 0.0
                if axis == 2 and direction > 0:
                    grounded[i], ground[i] = True, j
                    ground_at[k:k + 3] = array("d", centre)
                j = nearby.first(at, extent, MARGIN, j + 1, i, SOLID)
            # Small sub-steps, so a fast body cannot jump through a thin floor.
            travel = max(abs(v) * dt for v in speed)
            steps = min(40, max(1, math.ceil(travel / max(0.05, min(extent) / 2.5))))
        for _ in range(steps):
            for axis in (2, 0, 1):
                at[axis] += speed[axis] * dt / steps
                if not flags[i] & SOLID or speed[axis] == 0:
                    continue
                j = nearby.first(at, extent, MARGIN, 0, i, SOLID)
                if j >= 0:
                    reach = (extent[axis] + size[j * 3 + axis]) / 2
                    direction = 1 if speed[axis] > 0 else -1
                    at[axis] = pos[j * 3 + axis] - direction * reach
                    if axis == 2 and direction < 0:
                        grounded[i], ground[i] = True, j
                        ground_at[k:k + 3] = pos[j * 3:j * 3 + 3]
                    speed[axis] = 0.0
        pos[k:k + 3] = array("d", at)
        velocity[k:k + 3] = array("d", speed)
    pairs = set()
    for i in range(count):
        if not flags[i] & ANCHORED:
            at, extent = pos[i * 3:i * 3 + 3], size[i * 3:i * 3 + 3]
            j = nearby.first(at, extent, TOUCH, 0, i, 0)
            while j >= 0:
                pairs.add((min(i, j), max(i, j)))
                j = nearby.first(at, extent, TOUCH, j + 1, i, 0)
    return grounded, pairs


def climb(body, start, planned, pos, size, flags, me):
    """Was a walker stopped by a step low enough for it? Then put it on top."""
    steering = next((n for n in body.children if isinstance(n, Controller)), None)
    far = math.hypot(*planned)
    if steering is None or far < 1e-4:
        return
    went = body.position - start
    if went.x * planned[0] + went.y * planned[1] > 0.6 * far * far:
        return
    reach = 0.15 / far + 1  # a little further, so that it stands on the step and not at its edge
    goal = [start.x + planned[0] * reach, start.y + planned[1] * reach, body.position.z]
    extent = tuple(body.size)
    feet = goal[2] - extent[2] / 2

    def blocking(at):
        return [j for j, kind in enumerate(flags) if kind & SOLID and j != me and all(
            abs(at[a] - pos[j * 3 + a]) < (extent[a] + size[j * 3 + a]) / 2 - 1e-3
            for a in range(3))]

    steps = blocking(goal)
    top = max((pos[j * 3 + 2] + size[j * 3 + 2] / 2 for j in steps), default=feet)
    if not 1e-3 < top - feet <= steering.step_height:
        return
    goal[2] = top + extent[2] / 2 + 1e-3
    if not blocking(goal):
        body._raised = getattr(body, "_raised", 0.0) + top - feet  # eased out of sight
        body.position = Vector3(*goal)
        body.velocity = Vector3(planned[0] * 60, planned[1] * 60, 0)


class Physics3D:
    def __init__(self, game):
        self.workspace = game.workspace
        self.ground = {}  # body -> (part it stands on, that part's last position)
        self.touching = set()
        self.solve = native.solve3d() or solve

    def step(self, dt=1 / 60):
        parts = [n for n in self.workspace.descendants() if isinstance(n, Part)]
        if not parts:
            return
        index = {part: i for i, part in enumerate(parts)}
        jointed = jointed_parts(joints_in(self.workspace))
        pos, size, velocity, ground_at = (array("d", [0.0]) * (len(parts) * 3) for _ in range(4))
        flags = array("i", [0]) * len(parts)
        ground = array("i", [-1]) * len(parts)
        obstacles = []
        for i, part in enumerate(parts):
            k = i * 3
            pos[k:k + 3] = array("d", part.position)
            size[k:k + 3] = array("d", part.size)
            fixed = part._fixed
            if moves(part, jointed):  # rigid.py moves it; to everything else it is an obstacle
                fixed = True
            solid = awkward(part) if fixed else None
            if solid is not None:
                obstacles.append((part, solid))
                size[k:k + 3] = array("d", sub(solid.high, solid.low))
            elif fixed and any(part.rotation):  # a quarter turn
                axes = rotation_axes(part.rotation)
                size[k:k + 3] = array("d", (sum(abs(a[n]) * s for a, s in zip(axes, part.size))
                                            for n in range(3)))
            flags[i] = (ANCHORED if fixed else 0) | \
                (SOLID if part.can_collide and solid is None else 0)
            if not fixed:
                velocity[k:k + 3] = array("d", part.velocity if part.gravity == 1 else add(
                    tuple(part.velocity), tuple(self.workspace.gravity_3d),
                    (part.gravity - 1) * dt))
        for body, (under, before) in self.ground.items():
            i = index.get(body)
            if i is None or under._destroyed:
                continue
            if under in index:
                ground[i] = index[under]
                ground_at[i * 3:i * 3 + 3] = array("d", before)
            else:  # the platform left the workspace but still carries its rider
                for axis, (now, then) in enumerate(zip(under.position, before)):
                    pos[i * 3 + axis] += now - then

        before = {part: (part.grounded, part.position, part.velocity) for part in parts
                  if not part._fixed}
        grounded, pairs = self.solve(pos, size, velocity, flags, ground, ground_at,
                                     tuple(self.workspace.gravity_3d), dt)

        standing = {}
        for body in before:
            if getattr(body, "_raised", 0.0):
                body._raised = body._raised * 0.8 if body._raised > 0.01 else 0.0
        for i, body in enumerate(parts):
            if flags[i] & ANCHORED:
                continue
            k = i * 3
            start = tuple(body.position)
            if ground[i] < 0 and body in self.ground and self.ground[body][0] in index:
                under, then = self.ground[body]  # a ramp it rode may have moved
                start = add(start, sub(tuple(under.position), then))
            body.position = Vector3(*pos[k:k + 3])
            body.velocity = Vector3(*velocity[k:k + 3])
            body._grounded = bool(grounded[i])
            stood = slide(body, start, obstacles) if obstacles and body.can_collide else None
            if stood is not None:
                standing[body] = (stood, tuple(stood.position))
            elif ground[i] >= 0:
                standing[body] = (parts[ground[i]], tuple(ground_at[k:k + 3]))
            stood, was, speed = before[body]
            if stood and body.can_collide:
                climb(body, was, (speed.x * dt, speed.y * dt), pos, size, flags, i)
        # A player at another computer does not move here, but what they touch counts here.
        for i, body in enumerate(parts):
            if body._remote == "player":
                at, extent = tuple(body.position), tuple(body.size)
                pairs |= {(min(i, j), max(i, j)) for j in range(len(parts)) if j != i and all(
                    abs(at[a] - pos[j * 3 + a]) < (extent[a] + size[j * 3 + a]) / 2 + TOUCH
                    for a in range(3))}
        self.ground = standing
        now = {(parts[a], parts[b]) if parts[a].id < parts[b].id else (parts[b], parts[a])
               for a, b in pairs if touching(parts[a], parts[b])}
        started, self.touching = now - self.touching, now
        for a, b in started:
            for first, second in ((a, b), (b, a)):
                if not first._destroyed and not second._destroyed:
                    first.touched.fire(second)
