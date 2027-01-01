"""Water: what is in it floats or sinks by its density, slows down, and can swim."""

from pyengine.core import Part, Water

DENSITY = 1.5  # an ordinary Part (density 1) floats with a third of it above the surface
DRAG = 2.0


def pools(workspace):
    return [n for n in workspace.descendants() if isinstance(n, Water)]


def holds(pool, point):
    """Is this point in the water? The surface stays level however the Water is turned."""
    return all(abs(a - b) < abs(s) / 2 for a, b, s in zip(point, pool.position, pool.size))


def depth(part, waters):
    """How much of a part is under water, from 0 to 1."""
    x, y, z = part.position
    tall = max(0.01, abs(part.size.z))
    most = 0.0
    for pool in waters:
        at, size = pool.position, pool.size
        if abs(x - at.x) < abs(size.x) / 2 and abs(y - at.y) < abs(size.y) / 2:
            top, bottom = at.z + abs(size.z) / 2, at.z - abs(size.z) / 2
            most = max(most, (min(top, z + tall / 2) - max(bottom, z - tall / 2)) / tall)
    return max(0.0, min(1.0, most))


def flow(game, dt):
    """Before each physics step: lift and slow what is in the water."""
    waters = pools(game.workspace)
    gravity = game.workspace.gravity_3d
    for part in game.workspace.descendants():
        if not isinstance(part, Part) or isinstance(part, Water):
            continue
        part._in_water = share = depth(part, waters) if waters else 0.0
        if not share or part._fixed:
            continue
        lift = min(3.0, DENSITY * share / max(0.05, part.density))
        slow = max(0.0, 1.0 - DRAG * share * dt)
        part.velocity = (part.velocity - gravity * (lift * part.gravity * dt)) * slow
        if part.tumbles:
            part.angular_velocity = part.angular_velocity * slow


def swim(speed, rise, share, jump, leap):
    """(walking speed, upward speed) of a character this far under water; jump: Space is held."""
    if share < 0.3:
        return speed, rise
    if jump:  # up to the surface, then out of it
        rise = max(rise, leap * 0.8 if share < 0.75 else leap * 0.5)
    return speed * 0.65, rise
