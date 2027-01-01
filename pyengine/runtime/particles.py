"""Moves particles. A particle is [x, y, z, vx, vy, vz, age, lifetime]."""

import math
import random

from pyengine.core import ParticleEmitter, Part, Sprite

from .math3d import add, cross, normalize, rotation_axes

LIMIT = 2000


def _where(emitter):
    body = emitter.parent
    if isinstance(body, Part):
        at = tuple(body.position)
        if any(emitter.offset):
            for axis, much in zip(rotation_axes(body.rotation), emitter.offset):
                at = add(at, axis, much)
        return at
    if isinstance(body, Sprite):
        return (body.position.x + emitter.offset.x, body.position.y + emitter.offset.y, 0.0)
    return None


def _new(emitter, origin, flat, rng):
    aim = tuple(emitter.direction)
    if flat:  # 2D's up is y; the default direction points up z
        aim = (aim[0], aim[1] + aim[2], 0.0)
    spread = math.radians(max(0.0, min(180.0, emitter.spread)))
    if flat:
        angle = math.atan2(aim[1], aim[0]) + rng.uniform(-spread, spread)
        unit = (math.cos(angle), math.sin(angle), 0.0)
    else:
        unit = normalize(aim)
        side = normalize(cross(unit, (0, 1, 0) if abs(unit[2]) > 0.9 else (0, 0, 1)))
        other = cross(unit, side)
        tilt = math.acos(rng.uniform(math.cos(spread), 1.0))
        turn = rng.uniform(0, math.tau)
        out = add((0, 0, 0), add(tuple(c * math.cos(turn) for c in side), other,
                                 math.sin(turn)), math.sin(tilt))
        unit = add(out, unit, math.cos(tilt))
    speed = emitter.speed * rng.uniform(0.8, 1.2)
    return [*origin, *(c * speed for c in unit), 0.0,
            max(0.05, emitter.lifetime) * rng.uniform(0.8, 1.0)]


def _advance(particles, pull, dt):
    alive = []
    for p in particles:
        p[6] += dt
        if p[6] < p[7]:
            for axis in range(3):
                p[3 + axis] += pull[axis] * dt
                p[axis] += p[3 + axis] * dt
            alive.append(p)
    return alive


def _pull(workspace, emitter, flat):
    if flat:
        gravity = (*workspace.gravity, 0.0)
    else:
        gravity = tuple(workspace.gravity_3d)
    return tuple(c * emitter.gravity for c in gravity)


def step(game, dt):
    """Called once a frame while the game runs."""
    workspace = game.workspace
    for emitter in workspace.descendants():
        if not isinstance(emitter, ParticleEmitter):
            continue
        origin = _where(emitter)
        if origin is None:
            continue
        flat = isinstance(emitter.parent, Sprite)
        particles = _advance(getattr(emitter, "_particles", []), _pull(workspace, emitter, flat),
                             dt)
        owed = getattr(emitter, "_owed", 0.0) + (max(0.0, emitter.rate) * dt
                                                 if emitter.enabled else 0.0)
        count = int(owed) + getattr(emitter, "_pending", 0)
        emitter._owed, emitter._pending = owed - int(owed), 0
        particles += [_new(emitter, origin, flat, random)
                      for _ in range(min(count, LIMIT - len(particles)))]
        emitter._particles = particles


def preview(workspace, emitter):
    """A still picture of a running emitter, for the editor. Always the same."""
    origin = _where(emitter)
    if origin is None or not emitter.enabled:
        return []
    flat, rng = isinstance(emitter.parent, Sprite), random.Random(1)
    pull = _pull(workspace, emitter, flat)
    found = []
    for index in range(min(300, int(max(0.0, emitter.rate * emitter.lifetime)))):
        p = _new(emitter, origin, flat, rng)
        age = p[7] * rng.random()
        for axis in range(3):
            p[axis] += p[3 + axis] * age + pull[axis] * age * age / 2
        p[6] = age
        found.append(p)
    return found


def live(workspace, still):
    """(emitter, particles) for everything that should be drawn now."""
    for emitter in workspace.descendants():
        if isinstance(emitter, ParticleEmitter):
            particles = (preview(workspace, emitter) if still
                         else getattr(emitter, "_particles", []))
            if particles:
                yield emitter, particles


def look(emitter, particle):
    """(size, (r, g, b) from 0 to 1, how solid) for one particle at its age."""
    share = min(1.0, particle[6] / particle[7])
    color = tuple((a + (b - a) * share) / 255 for a, b in zip(emitter.color, emitter.end_color))
    return emitter.size * max(0.0, 1 + (emitter.end_size - 1) * share), color, 1.0 - share
