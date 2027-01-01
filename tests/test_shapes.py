"""Turned boxes, wedges, cylinders and balls are as solid as they look."""

import math

import pytest

from pyengine.core import Game, Part, Vector3
from pyengine.runtime.api import raycast
from pyengine.runtime.physics3d import Physics3D
from pyengine.runtime.rigid import RigidWorld


def scene(**shape):
    game = Game()
    Part("floor", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(200, 200, 1),
         anchored=True)
    return game, Part("shape", game.workspace, anchored=True, **shape)


def walk(game, start, way, steps=180, each=lambda part: None):
    part = Part("walker", game.workspace, position=Vector3(*start), size=Vector3(2, 2, 4))
    physics = Physics3D(game)
    for _ in range(steps):
        part.velocity = Vector3(*way, part.velocity.z)
        physics.step()
        each(part)
    return part


@pytest.mark.parametrize("turn, stop", [(90, -1.5), (0, None)])
def test_a_wall_blocks_where_it_is_drawn(turn, stop):
    game, _ = scene(position=Vector3(0, 0, 3), size=Vector3(1, 12, 6),
                    rotation=Vector3(0, 0, turn))
    end = walk(game, (4, -10, 2), (0, 10)).position
    assert end.y == pytest.approx(stop) if stop else end.y > 15


def test_a_slanted_wall_is_never_entered():
    game, _ = scene(position=Vector3(0, 0, 3), size=Vector3(1, 80, 6), rotation=Vector3(0, 0, 30))
    normal = (math.cos(math.radians(30)), math.sin(math.radians(30)))
    reach = 0.5 + normal[0] + normal[1]  # half the wall, and the walker's corner

    def each(part):
        assert abs(part.position.x * normal[0] + part.position.y * normal[1]) > reach - 0.02

    walk(game, (4, -10, 2), (0, 16), each=each)


@pytest.mark.parametrize("shape", [
    dict(position=Vector3(0, 0, 3), size=Vector3(8, 16, 6), shape="wedge"),
    dict(position=Vector3(0, 0, 2.4), size=Vector3(8, 20, 1), rotation=Vector3(25, 0, 0))])
def test_ramps_can_be_climbed_and_walked_down_without_hopping(shape):
    game, _ = scene(**shape)
    up = walk(game, (0, -14, 2), (0, 8), steps=150)
    assert up.position.z > 5 and up.grounded
    grounded = []
    down = walk(game, (3, 3, 9), (0, 0), steps=60)
    down._home = None
    physics, high = Physics3D(game), down.position.z
    for _ in range(45):
        down.velocity = Vector3(0, -8, down.velocity.z)
        physics.step()
        grounded.append(down.grounded)
        assert down.position.z <= high + 0.01
        high = down.position.z
    assert sum(grounded) >= len(grounded) - 1


def test_standing_still_on_a_ramp_does_not_creep():
    game, _ = scene(position=Vector3(0, 0, 3), size=Vector3(8, 16, 6), shape="wedge")
    places = []
    walk(game, (0, 0, 8), (0, 0), steps=300, each=lambda p: places.append(p.position))
    assert places[-1].distance(places[120]) < 1e-6


def test_a_steep_slope_cannot_be_climbed():
    game, _ = scene(position=Vector3(0, 0, 6), size=Vector3(8, 6, 12), shape="wedge")
    assert walk(game, (0, -10, 2), (0, 16)).position.z < 2.5


def test_a_fast_fall_does_not_go_through_a_thin_tilted_plate():
    game, _ = scene(position=Vector3(0, 0, 10), size=Vector3(30, 30, 0.3),
                    rotation=Vector3(20, 10, 0))
    part = Part("rock", game.workspace, position=Vector3(0, 0, 60), size=Vector3(1, 1, 1),
                velocity=Vector3(0, 0, -200))
    physics = Physics3D(game)
    for _ in range(120):
        physics.step()
    assert part.position.z > 9


def test_a_moving_ramp_carries_its_rider():
    game, ramp = scene(position=Vector3(0, 0, 3), size=Vector3(8, 16, 6), shape="wedge")

    lag = []

    def each(part):
        lag.append(ramp.position.x - part.position.x)
        ramp.position = ramp.position + Vector3(0.05, 0, 0.02)

    part = walk(game, (0, 0, 7), (0, 0), steps=200, each=each)
    assert lag[-1] == pytest.approx(lag[40], abs=0.01) and part.grounded


def test_touched_waits_for_the_real_shape():
    game, wall = scene(position=Vector3(0, 0, 3), size=Vector3(1, 30, 6),
                       rotation=Vector3(0, 0, 45), can_collide=False)
    hits = []
    wall.touched.connect(hits.append)
    part = Part("p", game.workspace, position=Vector3(8, 8, 2), size=Vector3(2, 2, 4))
    physics = Physics3D(game)
    physics.step()
    assert part not in hits  # inside the surrounding box only
    part.position = Vector3(0, 0, 2)
    physics.step()
    assert part in hits


@pytest.mark.parametrize("shape", ["sphere", "cylinder"])
def test_round_things_roll_down_a_wedge(shape):
    game, _ = scene(position=Vector3(0, 0, 3), size=Vector3(10, 16, 6), shape="wedge")
    ball = Part("ball", game.workspace, position=Vector3(0, 4, 6.3), size=Vector3(2, 2, 2),
                shape=shape, tumbles=True, rotation=Vector3(0, 90 * (shape == "cylinder"), 0))
    world = RigidWorld(game)
    for _ in range(150):
        world.step()
    assert ball.position.y < -8 and 0.8 < ball.position.z < 3


def test_a_crate_rests_on_a_wedge_and_a_wedge_rests_on_the_floor():
    game, _ = scene(position=Vector3(0, 0, 1), size=Vector3(10, 16, 2), shape="wedge")
    crate = Part("crate", game.workspace, position=Vector3(0, 0, 3), size=Vector3(2, 2, 2),
                 tumbles=True, friction=1.0)
    loose = Part("loose", game.workspace, position=Vector3(20, 0, 2), size=Vector3(4, 4, 2),
                 shape="wedge", tumbles=True)
    world = RigidWorld(game)
    for _ in range(240):
        world.step()
    assert abs(crate.position.y) < 0.5 and 1.9 < crate.position.z < 2.1
    assert loose.position.z == pytest.approx(1, abs=0.06) and abs(loose.rotation.x) < 2


def test_rays_hit_the_visible_surface():
    game, _ = scene(position=Vector3(0, 0, 3), size=Vector3(8, 16, 6), shape="wedge")
    hit = raycast(game.workspace, Vector3(0, -4, 20), Vector3(0, 0, -1))
    assert hit.position.z == pytest.approx(1.5) and hit.normal.y < -0.3 and hit.normal.z > 0.9
    ball = Part("ball", game.workspace, shape="sphere", position=Vector3(30, 0, 5),
                size=Vector3(4, 4, 4), anchored=True)
    assert raycast(game.workspace, Vector3(31.9, 1.9, 20), Vector3(0, 0, -1)).part is not ball
    hit = raycast(game.workspace, Vector3(30, 0, 20), Vector3(0, 0, -1))
    assert hit.part is ball and tuple(hit.normal) == pytest.approx((0, 0, 1))
