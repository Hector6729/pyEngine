"""Moves whatever has a Controller inside it, and brings back what fell off the world."""

import math
import random

from pyengine.core import Controller, Part, SpawnPoint, Sprite, Vector2, Vector3

from .cameras import current, heading
from .physics2d import STEP
from .water import swim


def respawn(game, body):
    """Put a Part or Sprite back where it started, on a SpawnPoint or at its checkpoint."""
    spawns = [n for n in game.workspace.descendants() if isinstance(n, SpawnPoint) and n.enabled]
    spawn = random.choice(spawns) if spawns else None
    node = next((n for n in body.children if isinstance(n, Controller)), None)
    if getattr(node, "_restart", None) is not None:
        body.position = node._restart
    elif isinstance(body, Part) and spawn is not None:
        lift = (spawn.size.z + body.size.z) / 2 + 0.1
        body.position = spawn.position + Vector3(0, 0, lift)
    else:
        body.position = getattr(body, "_home", type(body.position)())
    body.velocity = type(body.position)()


def _dead(game, node, body):
    """Count the time since it died; True while it lies there."""
    if node.alive:
        node._since = None
        return False
    if getattr(node, "_since", None) is None:
        node._since = 0.0
        node.stop()
        node.died.fire()
        return not node.alive  # a script may have saved it
    node._since += STEP
    if not node.respawn_after or node._since < node.respawn_after:
        return True
    node.health = node.max_health
    respawn(game, body)
    node.respawned.fire()
    return False


def _steer(node, body, now, goal):
    """Change speed toward a goal as legs do: a little each step. So a push is felt, and wears
    off as the character finds its feet again."""
    most = max(0.1, node.walk_speed * node.acceleration) * STEP * (1.0 if body.grounded else 0.35)
    missing = tuple(g - n for g, n in zip(goal, now))
    length = math.hypot(*missing)
    return goal if length <= most else tuple(
        n + m * most / length for n, m in zip(now, missing))


def _toward(node, body, flat):
    """Velocity across the ground, (x, y) in 3D, toward the next point, dropping the points reached."""
    path = node._path
    while path:
        x = path[0].x - body.position.x
        y = 0.0 if flat else path[0].y - body.position.y
        away = math.hypot(x, y)
        if away > (4.0 if flat else 0.4):
            speed = min(node.walk_speed, away / STEP)
            if len(path) == 1:  # in time to stop there
                speed = min(speed, math.sqrt(1.6 * away * node.walk_speed * node.acceleration))
            return x / away * speed, y / away * speed
        path.pop(0)
        if not path:
            node.arrived.fire()
    return 0.0, 0.0


def drive(game, keys):
    workspace = game.workspace
    nodes = list(workspace.descendants())
    ahead = math.radians(heading(current(workspace)))
    for node in nodes:
        if not isinstance(node, Controller) or not node.enabled:
            continue
        body = node.parent
        if not isinstance(body, (Part, Sprite)):
            continue
        if body._remote:  # steered at another computer; here it only dies and comes back
            if node.alive != getattr(node, "_alive", True):
                node._alive = node.alive
                (node.respawned if node.alive else node.died).fire()
            continue
        flat = isinstance(body, Sprite)
        if not hasattr(body, "_home"):
            body._home = body.position
        below = (body.position.y < workspace.fall_height_2d if flat
                 else body.position.z < workspace.fall_height)
        if below:
            respawn(game, body)
            node.stop()
            node.respawned.fire()
        if _dead(game, node, body):
            still = body.velocity
            across = _steer(node, body, tuple(still)[:1 if flat else 2], (0.0, 0.0)[flat:])
            body.velocity = type(still)(*across, tuple(still)[-1])
            continue
        side = forward = 0
        if node.player:
            side = ((keys.is_down("D") or keys.is_down("Right"))
                    - (keys.is_down("A") or keys.is_down("Left")))
            forward = ((keys.is_down("W") or keys.is_down("Up"))
                       - (keys.is_down("S") or keys.is_down("Down")))
        walking = bool(getattr(node, "_path", None)) and not (side or forward)
        rise = body.velocity.y if flat else body.velocity.z
        jump = ("Space", "W", "Up") if flat else ("Space",)
        jumping = node.player and any(map(keys.is_down, jump))
        pressed, node._held = jumping and not getattr(node, "_held", False), jumping
        if body.grounded:
            node._jumps = node.extra_jumps
        if jumping and body.grounded:
            rise = node.jump_power
        elif pressed and getattr(node, "_jumps", 0) > 0 and (flat or body.in_water < 0.3):
            node._jumps -= 1
            rise = node.jump_power
        if node.heal_rate and node.health < node.max_health:
            node.take_damage(-node.heal_rate * STEP)
        running = node.player and node.run_speed > 0 and keys.is_down("Shift")
        speed = node.run_speed if running else node.walk_speed
        if not flat:
            speed, rise = swim(speed, rise, body.in_water, jumping, node.jump_power)
        if walking:
            x, y = _toward(node, body, flat)
        elif not node.player:
            x = y = 0.0
        elif flat:
            x, y = side * speed, 0.0
        else:
            yaw = ahead
            x = side * math.cos(yaw) - forward * math.sin(yaw)
            y = side * math.sin(yaw) + forward * math.cos(yaw)
            length = math.hypot(x, y) or 1
            x, y = x / length * speed, y / length * speed
        now = tuple(body.velocity)
        body.velocity = (Vector2(*_steer(node, body, now[:1], (x,)), rise) if flat
                         else Vector3(*_steer(node, body, now[:2], (x, y)), rise))
