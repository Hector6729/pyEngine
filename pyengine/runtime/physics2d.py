"""Keeps a Pymunk space in step with the sprites in Workspace."""

import math
from operator import attrgetter

import pymunk

from pyengine.core import Sprite, TileMap, Vector2

STEP = 1 / 60
MAX_SPEED = 2000
WATCHED = ("position", "rotation", "velocity", "size", "physics", "can_collide", "friction",
           "bounce", "fixed_rotation", "gravity")


class Physics2D:
    def __init__(self, game):
        self.workspace = game.workspace
        self.space = pymunk.Space()
        self.space.on_collision(begin=self._begin)
        self.bodies = {}  # Sprite -> [body, shape, last values seen]
        self._touches = []
        self.maps = {}  # TileMap -> (what it was built from, body, shapes)

    def _sync_maps(self):
        wanted = {n for n in self.workspace.descendants() if isinstance(n, TileMap)}
        keys = {m: (m.tiles, m.tile_size, m.position,
                    tuple((t.symbol, t.solid) for t in m.tile_types())) for m in wanted}
        for tiles in list(self.maps):
            if keys.get(tiles) != self.maps[tiles][0]:
                _, body, shapes = self.maps.pop(tiles)
                self.space.remove(body, *shapes)
        for tiles in wanted - set(self.maps):
            body, shapes, size = pymunk.Body(body_type=pymunk.Body.STATIC), [], tiles.tile_size
            for kind, column, row, length in tiles.runs():
                if not kind.solid:
                    continue
                left = tiles.position.x + column * size
                top = tiles.position.y - row * size
                right, bottom = left + length * size, top - size
                # One box per run, so bodies do not snag on the joins between tiles.
                shape = pymunk.Poly(body, [(left, bottom), (right, bottom), (right, top),
                                           (left, top)])
                shape.friction, shape.sprite = 0.7, tiles
                shapes.append(shape)
            self.space.add(body, *shapes)
            self.maps[tiles] = (keys[tiles], body, shapes)

    def _begin(self, arbiter, space, data):
        a, b = arbiter.shapes
        self._touches.append((a.sprite, b.sprite))

    _state = staticmethod(attrgetter(*WATCHED))

    def _add(self, sprite):
        width, height = max(1.0, sprite.size.x), max(1.0, sprite.size.y)
        kind = {"dynamic": pymunk.Body.DYNAMIC, "static": pymunk.Body.STATIC,
                "kinematic": pymunk.Body.KINEMATIC}[sprite.physics]
        body = pymunk.Body(body_type=kind)
        if sprite.physics == "dynamic":
            body.mass = 1
            body.moment = (float("inf") if sprite.fixed_rotation
                           else pymunk.moment_for_box(1, (width, height)))
        body.position = tuple(sprite.position)
        if sprite.physics == "dynamic" and sprite.gravity != 1:
            body.velocity_func = lambda b, pull, damping, dt: pymunk.Body.update_velocity(
                b, pull * sprite.gravity, damping, dt)
        body.angle = math.radians(sprite.rotation)
        if sprite.physics != "static":
            body.velocity = tuple(sprite.velocity)
        shape = pymunk.Poly.create_box(body, (width, height))
        # Below zero, the physics library would end the whole program.
        shape.friction, shape.elasticity = max(0.0, sprite.friction), max(0.0, sprite.bounce)
        shape.sensor = not sprite.can_collide
        shape.sprite = sprite
        self.space.add(body, shape)
        self.bodies[sprite] = [body, shape, self._state(sprite)]

    def _remove(self, sprite):
        body, shape, _ = self.bodies.pop(sprite)
        self.space.remove(body, shape)

    def _sync_from_tree(self):
        """Apply what scripts changed since the last step."""
        wanted = [n for n in self.workspace.descendants()
                  if isinstance(n, Sprite) and n.physics != "none"]
        present = set(wanted)
        for sprite in [s for s in self.bodies if s not in present]:
            self._remove(sprite)
        for sprite in wanted:
            if sprite not in self.bodies:
                self._add(sprite)
                continue
            body, _, seen = self.bodies[sprite]
            now = self._state(sprite)
            if now == seen:
                continue
            changed = {name for name, a, b in zip(WATCHED, now, seen) if a != b}
            if changed - {"position", "rotation", "velocity"}:
                self._remove(sprite)
                self._add(sprite)
                continue
            if "position" in changed:
                body.position = tuple(sprite.position)
            if "rotation" in changed:
                body.angle = math.radians(sprite.rotation)
            if "velocity" in changed and sprite.physics != "static":
                body.velocity = tuple(sprite.velocity)
            self.space.reindex_shapes_for_body(body)
            self.bodies[sprite][2] = now

    def step(self):
        self._sync_from_tree()
        self._sync_maps()
        self.space.gravity = tuple(self.workspace.gravity)
        self.space.step(STEP)
        for sprite, (body, shape, _) in self.bodies.items():
            if sprite.physics == "static":
                continue
            if sprite._remote:  # another computer says where it is
                body.position, body.velocity = tuple(sprite.position), tuple(sprite.velocity)
                body.angle = math.radians(sprite.rotation)
                continue
            if body.velocity.length > MAX_SPEED:
                body.velocity = body.velocity.normalized() * MAX_SPEED
            sprite.position = Vector2(*body.position)
            sprite.velocity = Vector2(*body.velocity)
            sprite.rotation = math.degrees(body.angle)
            sprite._grounded = self._on_floor(body)
            self.bodies[sprite][2] = self._state(sprite)
        touches, self._touches = self._touches, []
        for a, b in touches:
            if a._remote is True and b._remote is True:
                continue  # the server sees to those
            # Fired after the step, so handlers may destroy or move things.
            for first, second in ((a, b), (b, a)):
                if not first._destroyed and not second._destroyed:
                    first.touched.fire(second)

    @staticmethod
    def _on_floor(body):
        floor = []

        def check(arbiter):
            other = arbiter.shapes[1]
            # The normal points from this body towards the other shape.
            if not other.sensor and arbiter.contact_point_set.normal.y < -0.7:
                floor.append(True)

        body.each_arbiter(check)
        return bool(floor)
