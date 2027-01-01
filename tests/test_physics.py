import random
import shutil

import pytest

from pyengine import native
from pyengine.core import Game, Part, Vector3
from pyengine.runtime import physics3d
from pyengine.runtime.physics3d import Physics3D


def scene(seed, count=150):
    rng = random.Random(seed)
    game = Game()
    parts = [Part("floor", game.workspace, size=Vector3(80, 80, 1), anchored=True)]
    for n in range(count):
        parts.append(Part(
            f"p{n}", game.workspace, anchored=rng.random() < 0.6, can_collide=rng.random() < 0.9,
            position=Vector3(rng.uniform(-20, 20), -(rng.uniform(-20, 20)), rng.uniform(0, 12)),
            size=Vector3(rng.choice((1, 2, 5, 20)), rng.uniform(0.5, 4), rng.uniform(0.5, 3)),
            velocity=Vector3(rng.uniform(-30, 30), -(rng.uniform(-30, 30)), rng.uniform(-60, 20))))
    return game, parts


def play(solver, seed):
    game, parts = scene(seed)
    physics, hits = Physics3D(game), []
    physics.solve = solver
    for part in parts:
        part.touched.connect(lambda other, me=part.name: hits.append((me, other.name)))
    for frame in range(90):
        parts[1 + frame % 20].position += Vector3(0.2, 0, 0)  # scripts move platforms
        physics.step()
    return [(tuple(p.position), tuple(p.velocity), p.grounded) for p in parts], sorted(hits)


@pytest.fixture(scope="module")
def c_solver():
    if shutil.which("cc") is None:
        pytest.skip("no C compiler")
    from pyengine.native.build import main
    assert main() == 0
    solver = native.solve3d()
    assert solver is not None
    return solver


@pytest.mark.parametrize("seed", range(6))
def test_c_and_python_give_identical_results(c_solver, seed):
    assert play(c_solver, seed) == play(physics3d.solve, seed)


def test_more_touches_than_the_first_buffer_holds(c_solver):
    game = Game()
    for n in range(60):
        Part(f"p{n}", game.workspace, can_collide=False, size=Vector3(3, 3, 3))
    physics = Physics3D(game)
    physics.solve = c_solver
    physics.step()
    assert len(physics.touching) == 60 * 59 // 2
