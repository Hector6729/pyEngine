"""Parts that tumble, and the joints between them: sequential impulses on turned shapes.

Parts that do not tumble are immovable here, though their own velocity still pushes."""

import math

from pyengine.core import Controller, Hinge, Joint, Part, Rod, Rope, Spring, Vector3, Weld

from .collide import contacts
from .ground import slope_normal, terrains
from .math3d import add, cross, dot, normalize, rotation_axes, sub

SUBSTEPS = 1  # raise for steadier joints, at twice the cost
ITERATIONS = 12
MAX_SPEED = 200.0
ZERO = (0.0, 0.0, 0.0)
BASIS = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def to_world(axes, local):
    return tuple(sum(axes[k][i] * local[k] for k in range(3)) for i in range(3))


def to_local(axes, world):
    return tuple(dot(world, axis) for axis in axes)


def euler(axes):
    """Degrees that give these axes (the reverse of rotation_axes)."""
    lift = max(-1.0, min(1.0, axes[1][2]))
    x = math.asin(lift)
    if abs(lift) < 0.9999:
        y = math.atan2(-axes[0][2], axes[2][2])
        z = math.atan2(-axes[1][0], axes[1][1])
    else:
        y, z = 0.0, math.atan2(axes[0][1], axes[0][0])
    return Vector3(math.degrees(x), math.degrees(y), math.degrees(z))


def turn_axes(axes, spin, dt):
    """The axes after spinning at `spin` (radians a second) for dt."""
    speed = math.hypot(*spin)
    if speed * dt < 1e-9:
        return axes
    k = tuple(c / speed for c in spin)
    cos, sin = math.cos(speed * dt), math.sin(speed * dt)
    x, y, _ = [add(add(tuple(c * cos for c in v), cross(k, v), sin), k, dot(k, v) * (1 - cos))
               for v in axes]
    x = normalize(x)
    y = normalize(add(y, x, -dot(x, y)))
    return x, y, cross(x, y)


def moves(part, jointed):
    """Is this part simulated here?"""
    return not part._fixed and (part.tumbles or part in jointed)


def joints_in(workspace):
    return [j for j in workspace.descendants()
            if isinstance(j, Joint) and j.enabled and isinstance(j.parent, Part)]


def jointed_parts(joints):
    return {p for j in joints for p in (j.parent, j.other) if p is not None}


class Body:
    def __init__(self, part, dynamic):
        self.part, self.dynamic = part, dynamic
        self.pos = tuple(part.position)
        cached = getattr(part, "_axes", None)
        self.axes = cached[1] if cached and cached[0] == part.rotation else \
            rotation_axes(part.rotation)
        self.half = tuple(abs(s) / 2 for s in part.size)
        self.shape = part.shape
        self.ball = part.shape == "sphere"
        self.radius = min(self.half)
        self.v = ZERO if part.anchored else tuple(part.velocity)
        self.w = ZERO if part.anchored else tuple(math.radians(c) for c in part.angular_velocity)
        self.inverse_mass, self.still = 0.0, None
        if not dynamic:
            return
        mass = part.mass
        self.inverse_mass = 1 / mass
        if self.ball:
            each = 0.4 * mass * self.radius ** 2
            self.inertia = (each,) * 3
        else:
            x, y, z = (2 * h for h in self.half)
            self.inertia = tuple(mass * s / 12 for s in
                                 (y * y + z * z, x * x + z * z, x * x + y * y))

    def turn_from(self, torque):
        """Inverse inertia times a world vector."""
        if not self.dynamic:
            return ZERO
        out = ZERO
        for axis, inertia in zip(self.axes, self.inertia):
            out = add(out, axis, dot(axis, torque) / (inertia or 1e-9))
        return out

    def velocity_at(self, r):
        return add(self.v, cross(self.w, r))

    def push(self, impulse, r, sign):
        if self.dynamic:
            self.v = add(self.v, impulse, sign * self.inverse_mass)
            self.w = add(self.w, self.turn_from(cross(r, impulse)), sign)

    def bounds(self):
        if self.still is not None:
            return self.still
        if self.ball:
            reach = (self.radius,) * 3
        else:
            reach = tuple(sum(abs(a[i]) * h for a, h in zip(self.axes, self.half))
                          for i in range(3))
        found = sub(self.pos, reach), add(self.pos, reach)
        if not self.dynamic:  # it stays put for the whole step
            self.still = found
        return found


def _relative(a, b, ra, rb):
    return sub(b.velocity_at(rb), a.velocity_at(ra))


def _share(a, b, ra, rb, n):
    """How much the speed along n changes for a unit push."""
    return (a.inverse_mass + b.inverse_mass
            + dot(n, cross(a.turn_from(cross(ra, n)), ra))
            + dot(n, cross(b.turn_from(cross(rb, n)), rb)))


def _apply(a, b, ra, rb, impulse):
    a.push(impulse, ra, -1.0)
    b.push(impulse, rb, 1.0)


def _solve3(columns, target):
    """x such that columns @ x = target."""
    a, b, c = columns
    det = dot(a, cross(b, c))
    if abs(det) < 1e-12:
        return ZERO
    return (dot(target, cross(b, c)) / det, dot(a, cross(target, c)) / det,
            dot(a, cross(b, target)) / det)


class Contact:
    """One touching point. Everything that stays the same during the iterations is worked out
    once, so solve() is plain arithmetic: it is where the time goes."""

    def __init__(self, a, b, point, normal, depth, h):
        self.a, self.b = a, b
        ra, rb = sub(point, a.pos), sub(point, b.pos)
        self.local = to_local(a.axes, ra)
        side = (1.0, 0.0, 0.0) if abs(normal[0]) < 0.6 else (0.0, 1.0, 0.0)
        first = normalize(cross(normal, side))
        self.rows = []  # for the normal, then both directions across it
        for d in (normal, first, cross(normal, first)):
            ca, cb = cross(ra, d), cross(rb, d)
            ia, ib = a.turn_from(ca), b.turn_from(cb)
            share = a.inverse_mass + b.inverse_mass + dot(ca, ia) + dot(cb, ib)
            self.rows.append((*d, *ca, *cb, *ia, *ib, 1 / (share or 1.0)))
        self.friction = math.sqrt(max(0.0, a.part.friction) * max(0.0, b.part.friction))
        closing = dot(sub(b.velocity_at(rb), a.velocity_at(ra)), normal)
        bounce = max(a.part.bounce, b.part.bounce)
        # Push overlapping bodies apart gently; a gap may close but not be crossed.
        self.bias = min(3.0, 0.2 / h * max(0.0, depth - 0.01)) if depth > 0 else depth / h
        if closing < -2.0:
            self.bias = max(self.bias, -bounce * closing)
        self.push = [0.0, 0.0, 0.0]  # total impulse along each row

    def warm(self, push):
        self.push = list(push)
        for row, amount in zip(self.rows, push):
            self._apply(row, amount)

    def _apply(self, row, j):
        dx, dy, dz, _, _, _, _, _, _, ax, ay, az, bx, by, bz, _ = row
        for body, sign, tx, ty, tz in ((self.a, -j, ax, ay, az), (self.b, j, bx, by, bz)):
            m = body.inverse_mass
            if m:
                x, y, z = body.v
                body.v = (x + dx * sign * m, y + dy * sign * m, z + dz * sign * m)
                x, y, z = body.w
                body.w = (x + tx * sign, y + ty * sign, z + tz * sign)

    def solve(self):
        a, b, push = self.a, self.b, self.push
        vax, vay, vaz = a.v
        wax, way, waz = a.w
        vbx, vby, vbz = b.v
        wbx, wby, wbz = b.w
        ma, mb = a.inverse_mass, b.inverse_mass
        limit = self.friction * push[0]
        for k in (1, 2, 0):  # friction first, then the push apart
            (dx, dy, dz, cax, cay, caz, cbx, cby, cbz, ax, ay, az, bx, by, bz,
             mass) = self.rows[k]
            speed = (dx * (vbx - vax) + dy * (vby - vay) + dz * (vbz - vaz)
                     + cbx * wbx + cby * wby + cbz * wbz - cax * wax - cay * way - caz * waz)
            total = push[k] + ((self.bias if k == 0 else 0.0) - speed) * mass
            if k == 0:
                total = total if total > 0.0 else 0.0
            elif total > limit:
                total = limit
            elif total < -limit:
                total = -limit
            j = total - push[k]
            if not j:
                continue
            push[k] = total
            vax -= dx * j * ma
            vay -= dy * j * ma
            vaz -= dz * j * ma
            wax -= ax * j
            way -= ay * j
            waz -= az * j
            vbx += dx * j * mb
            vby += dy * j * mb
            vbz += dz * j * mb
            wbx += bx * j
            wby += by * j
            wbz += bz * j
        if ma:
            a.v, a.w = (vax, vay, vaz), (wax, way, waz)
        if mb:
            b.v, b.w = (vbx, vby, vbz), (wbx, wby, wbz)


class _Material:
    """Terrain's surface, for contacts."""

    friction, bounce = 0.6, 0.0


def _on_land(body, lands):
    """[(point, normal from the ground up into the body, depth)]."""
    if body.ball:  # a ball touches along the slope's normal, not straight below
        found = []
        x, y, z = body.pos
        for land in lands:
            ground = land.height_at(x, y)
            if ground is None:
                continue
            normal = slope_normal(land, x, y)
            depth = body.radius - (z - ground) * normal[2]
            if depth > -0.02:
                found.append((add(body.pos, normal, -body.radius), normal, depth))
        return found
    else:
        points = []
        for signs in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)):
            point = body.pos
            for sign, axis, half in zip(signs, body.axes, body.half):
                point = add(point, axis, sign * half)
            points.append(point)
    found = []
    for point in points:
        for land in lands:
            ground = land.height_at(point[0], point[1])
            if ground is not None and ground - point[2] > -0.02:
                normal = slope_normal(land, point[0], point[1])
                found.append((point, normal, (ground - point[2]) * normal[2]))
    return found


class _World:
    """Stands in for the other end of a joint that is fixed to the world."""

    dynamic, part, inverse_mass = False, None, 0.0
    pos, v, w, axes = ZERO, ZERO, ZERO, BASIS

    def turn_from(self, torque):
        return ZERO

    def velocity_at(self, r):
        return ZERO

    def push(self, impulse, r, sign):
        pass


def rest_state(joint, keep=True):
    """How the joint was when first seen, in each side's own directions."""
    state = getattr(joint, "_state", None)
    if state is not None and state["other"] is joint.other:
        return state
    part, other = joint.parent, joint.other
    mine = rotation_axes(part.rotation)
    theirs = rotation_axes(other.rotation) if other is not None else BASIS
    centre = tuple(other.position) if other is not None else ZERO
    held = add(tuple(part.position), to_world(mine, tuple(joint.offset)))
    end = held
    beyond = tuple(joint.other_offset) if isinstance(joint, Rope) else ZERO
    length = 0.0
    if isinstance(joint, Rope):  # joins this Part to the other one's middle
        end = add(centre, to_world(theirs, beyond)) if other is not None else \
            add(add(held, (0, 0, joint.length or 4.0)), beyond)
        length = joint.length or math.dist(held, end)
    state = {"other": joint.other, "here": tuple(joint.offset),
             "there": to_local(theirs, sub(end, centre)), "length": length,
             "turn": [to_local(theirs, axis) for axis in mine]}
    if isinstance(joint, Hinge):
        axis = normalize(to_world(mine, tuple(joint.axis)))
        state["axis"] = to_local(mine, axis)
        state["other_axis"] = to_local(theirs, axis)
        side = normalize(cross(axis, (1, 0, 0) if abs(axis[0]) < 0.6 else (0, 1, 0)))
        state["side"], state["other_side"] = to_local(mine, side), to_local(theirs, side)
    if keep:  # not in the editor, where the parts are still being moved about
        joint._state = state
    return state


def anchors(joint):
    """The two world points a joint holds: (on its Part, on the other side)."""
    state = rest_state(joint, keep=False)
    ends = []
    for part, local in ((joint.parent, state["here"]), (joint.other, state["there"])):
        if part is None:
            ends.append(local)
        else:
            ends.append(add(tuple(part.position), to_world(rotation_axes(part.rotation), local)))
    return tuple(ends)


class Link:
    """One joint during one sub-step. a is the other side, b is the Part holding the joint."""

    def __init__(self, joint, a, b, h):
        self.joint, self.a, self.b, self.h = joint, a, b, h
        self.state = rest_state(joint)
        self.ra = to_world(a.axes, self.state["there"])
        self.rb = to_world(b.axes, self.state["here"])
        self.gap = sub(add(b.pos, self.rb), add(a.pos, self.ra))
        self.total = 0.0
        self.motor = self.stop = 0.0
        if isinstance(joint, Hinge):
            along = to_world(a.axes, self.state["other_axis"])
            rest = to_world(a.axes, self.state["other_side"])
            now = to_world(b.axes, self.state["side"])
            angle = math.degrees(math.atan2(dot(cross(rest, now), along), dot(rest, now)))
            # Count on past half a turn instead of jumping back.
            joint._angle = angle + 360 * round((joint.angle - angle) / 360)

    def pull(self):
        """A spring's force over this sub-step (before gravity, so rest is truly at rest)."""
        away = math.hypot(*self.gap)
        if not away:
            return
        a, b, n = self.a, self.b, normalize(self.gap)
        stretch = away - self.state["length"]
        speed = dot(_relative(a, b, self.ra, self.rb), n)
        force = self.joint.stiffness * stretch + self.joint.damping * speed
        # Never more than would stop the motion within this sub-step.
        most = (abs(speed) + abs(stretch) / self.h) / (_share(a, b, self.ra, self.rb, n) or 1.0)
        push = max(-most, min(most, force * self.h))
        _apply(a, b, self.ra, self.rb, tuple(-c * push for c in n))

    def solve(self):
        joint = self.joint
        if isinstance(joint, Spring):
            return
        if isinstance(joint, Rope):
            self._distance(rigid=isinstance(joint, Rod))
            return
        if isinstance(joint, Weld):
            self._lock()
        elif isinstance(joint, Hinge):
            self._hinge()
        self._point()

    def _point(self):
        a, b, ra, rb = self.a, self.b, self.ra, self.rb
        columns = []
        for e in BASIS:
            change = tuple(c * (a.inverse_mass + b.inverse_mass) for c in e)
            change = add(change, cross(a.turn_from(cross(ra, e)), ra))
            columns.append(add(change, cross(b.turn_from(cross(rb, e)), rb)))
        target = add(tuple(-c for c in _relative(a, b, ra, rb)), self.gap, -0.2 / self.h)
        _apply(a, b, ra, rb, _solve3(columns, target))

    def _distance(self, rigid):
        away = math.hypot(*self.gap)
        slack = away - self.state["length"]
        if not away or (not rigid and slack < 0):
            return
        a, b, n = self.a, self.b, normalize(self.gap)
        wanted = -(dot(_relative(a, b, self.ra, self.rb), n) + 0.2 * slack / self.h)
        wanted /= _share(a, b, self.ra, self.rb, n) or 1.0
        total = self.total + wanted
        if not rigid:
            total = min(0.0, total)  # a rope only pulls
        _apply(a, b, self.ra, self.rb, tuple(c * (total - self.total) for c in n))
        self.total = total

    def _spin(self, change):
        self.a.w = add(self.a.w, self.a.turn_from(change), -1.0)
        self.b.w = add(self.b.w, self.b.turn_from(change), 1.0)

    def _turns(self, direction):
        return (dot(direction, self.a.turn_from(direction))
                + dot(direction, self.b.turn_from(direction)))

    def _lock(self):
        error = ZERO
        for current, rest in zip(self.b.axes, self.state["turn"]):
            error = add(error, cross(to_world(self.a.axes, rest), current), 0.5)
        columns = [add(self.a.turn_from(e), self.b.turn_from(e)) for e in BASIS]
        target = add(sub(self.a.w, self.b.w), error, -0.2 / self.h)
        self._spin(_solve3(columns, target))

    def _hinge(self):
        along = to_world(self.a.axes, self.state["other_axis"])
        mine = to_world(self.b.axes, self.state["axis"])
        error = cross(along, mine)
        first = normalize(cross(along, (1, 0, 0) if abs(along[0]) < 0.6 else (0, 1, 0)))
        for t in (first, cross(along, first)):
            speed = dot(sub(self.b.w, self.a.w), t) + 0.2 * dot(error, t) / self.h
            self._spin(tuple(-c * speed / (self._turns(t) or 1.0) for c in t))
        if self.joint.motor_speed:
            short = math.radians(self.joint.motor_speed) - dot(sub(self.b.w, self.a.w), along)
            most = max(0.0, self.joint.motor_strength) * self.h
            total = max(-most, min(most, self.motor + short / (self._turns(along) or 1.0)))
            self._spin(tuple(c * (total - self.motor) for c in along))
            self.motor = total
        low, high = self.joint.lowest_angle, self.joint.highest_angle
        if low < high:
            # The speed that would just reach each end; one already past it is eased back.
            least, most = ((left if left * past > 0 else left * 0.2) / self.h for left, past in
                           ((math.radians(low - self.joint.angle), -1),
                            (math.radians(high - self.joint.angle), 1)))
            speed = dot(sub(self.b.w, self.a.w), along) - self.stop * self._turns(along)
            wanted = max(least, min(most, speed))
            total = (wanted - speed) / (self._turns(along) or 1.0)
            self._spin(tuple(c * (total - self.stop) for c in along))
            self.stop = total


def _shove(a, b, normal):
    """A thing that runs into a walker knocks them along, more so the heavier it is. To the
    thing itself the walker is a wall, which is what keeps them from being flattened."""
    for thing, walker, way in ((a, b, normal), (b, a, tuple(-c for c in normal))):
        part = walker.part
        if not thing.dynamic or walker.dynamic or part._fixed or not any(
                isinstance(c, Controller) for c in part.children):
            continue
        flat = math.hypot(way[0], way[1])
        if flat < 0.3:
            continue  # it is above or below them
        way = way[0] / flat, way[1] / flat, 0.0
        coming, going = dot(thing.v, way), dot(tuple(part.velocity), way)
        if coming > max(1.0, going):
            share = thing.part.mass / (thing.part.mass + part.mass)
            part.velocity = Vector3(*add(tuple(part.velocity), way, (coming - going) * share))
            walker.v = tuple(part.velocity)


class RigidWorld:
    def __init__(self, game):
        self.workspace = game.workspace
        self.cache = {}  # (part, part) -> [(point on a, impulses)]
        self.touching = set()

    def step(self, dt=1 / 60):
        joints = joints_in(self.workspace)
        jointed = jointed_parts(joints)
        parts = [n for n in self.workspace.descendants() if isinstance(n, Part)]
        if not any(moves(p, jointed) for p in parts):
            return
        bodies = {p: Body(p, moves(p, jointed)) for p in parts}
        together = {frozenset((j.parent, j.other)) for j in joints if j.other is not None}
        gravity = tuple(self.workspace.gravity_3d)
        solid = [b for b in bodies.values() if b.part.can_collide]
        h = dt / SUBSTEPS
        lands = terrains(self.workspace)
        ground = _World()
        ground.part = _Material
        touched = set()
        for _ in range(SUBSTEPS):
            links = []
            for joint in joints:
                b = bodies[joint.parent]
                a = bodies.get(joint.other) if joint.other is not None else _World()
                if a is not None and (a.dynamic or b.dynamic):
                    links.append(Link(joint, a, b, h))
            for link in links:
                if isinstance(link.joint, Spring):
                    link.pull()
            for body in bodies.values():
                if body.dynamic:
                    body.v = add(body.v, gravity, h * body.part.gravity)
            found = []
            for body in solid:
                if body.dynamic and lands:
                    points = _on_land(body, lands)
                    if points:
                        found.append(((None, body.part),
                                      [Contact(ground, body, *p, h) for p in points]))
            for a, b in self._near(solid):
                if frozenset((a.part, b.part)) in together:
                    continue
                points = contacts(a, b)
                if points:
                    _shove(a, b, points[0][1])
                    touched.add((a.part, b.part) if a.part.id < b.part.id else (b.part, a.part))
                    found.append(((a.part, b.part), [Contact(a, b, *p, h) for p in points]))
            for key, group in found:
                for contact in group:
                    for local, push in self.cache.get(key, ()):
                        if math.dist(local, contact.local) < 0.3:
                            contact.warm(push)
                            break
            everything = links + [c for _, group in found for c in group]
            for _ in range(ITERATIONS):
                for constraint in everything:
                    constraint.solve()
            self.cache = {key: [(c.local, c.push) for c in group] for key, group in found}
            for body in bodies.values():
                if body.dynamic:
                    speed = math.hypot(*body.v)
                    if speed > MAX_SPEED:
                        body.v = tuple(c * MAX_SPEED / speed for c in body.v)
                    body.w = tuple(c * 0.998 for c in body.w)
                    body.pos = add(body.pos, body.v, h)
                    body.axes = turn_axes(body.axes, body.w, h)
        for body in bodies.values():
            if body.dynamic and not body.part._destroyed:
                part = body.part
                part.position = Vector3(*body.pos)
                part.velocity = Vector3(*body.v)
                part.angular_velocity = Vector3(*(math.degrees(c) for c in body.w))
                part.rotation = euler(body.axes)
                part._axes = (part.rotation, body.axes)
        started, self.touching = touched - self.touching, touched
        for a, b in started:
            for first, second in ((a, b), (b, a)):
                if not first._destroyed and not second._destroyed:
                    first.touched.fire(second)

    @staticmethod
    def _near(bodies):
        """Pairs whose boundaries overlap and where at least one can move."""
        boxes = sorted(((b.bounds(), n, b) for n, b in enumerate(bodies)),
                       key=lambda item: item[0][0][0])
        for i, ((low, high), _, a) in enumerate(boxes):
            for (other_low, other_high), _, b in boxes[i + 1:]:
                if other_low[0] > high[0] + 0.02:
                    break
                if (a.dynamic or b.dynamic) \
                        and low[1] <= other_high[1] + 0.02 and other_low[1] <= high[1] + 0.02 \
                        and low[2] <= other_high[2] + 0.02 and other_low[2] <= high[2] + 0.02:
                    yield a, b
