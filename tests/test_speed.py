"""Shortcuts that make big games faster must not change what happens."""

import random

from pyengine.core import (Color, Folder, Game, Part, Sun, Vector2, Vector3,
                           UDim2)
from pyengine.runtime.math3d import View
from pyengine.runtime.render3d import Renderer3D
from pyengine.runtime.rigid import RigidWorld


def test_skipping_what_is_off_screen_changes_no_pixel(monkeypatch):
    rng, game = random.Random(4), Game()
    Sun("Sun", game.lighting)
    for i in range(150):
        Part(f"p{i}", game.workspace, anchored=True,
             position=Vector3(*(rng.uniform(-40, 40) for _ in range(3))),
             size=Vector3(*(rng.uniform(0.5, 25) for _ in range(3))),
             rotation=Vector3(*(rng.uniform(0, 360) for _ in range(3))),
             transparency=rng.choice((0, 0, 0, 0.5)),
             shape=rng.choice(("box", "sphere", "cylinder", "wedge")),
             color=Color(rng.randrange(256), 90, 160))
    renderer = Renderer3D(None, print)
    real = Renderer3D._in_view
    for yaw in (0, 75, 200):
        view = View(Vector3(3, 2, 1), 18, yaw, 20, 70, 320, 200)
        quick = renderer.render(game, view)
        skipped = len(list(game.workspace.children)) - len(
            real(list(game.workspace.children), view.matrix()))
        assert skipped > 10
        monkeypatch.setattr(Renderer3D, "_in_view", staticmethod(lambda parts, m: set(parts)))
        assert renderer.render(game, view) == quick
        monkeypatch.setattr(Renderer3D, "_in_view", staticmethod(real))


def test_a_moved_part_is_drawn_where_it_is_now():
    game = Game()
    part = Part("p", game.workspace, anchored=True)
    renderer, view = Renderer3D(None, print), View(Vector3(), 18, 0, 20, 70, 160, 100)
    first = renderer.render(game, view)
    part.position = Vector3(3, 0, 0)
    assert renderer.render(game, view) != first
    part.position = Vector3()
    assert renderer.render(game, view) == first


def test_descendants_keep_their_order_and_survive_changes():
    root = Folder("root")
    a, b = Folder("a", root), Folder("b", root)
    Folder("a1", a), Folder("a2", a), Folder("b1", b)
    assert [n.name for n in root.descendants()] == ["a", "a1", "a2", "b", "b1"]
    for node in root.descendants():
        node.destroy()
    assert root.children == ()


def test_values_still_check_and_unpack():
    assert tuple(Vector3(1, 2, 3)) == (1.0, 2.0, 3.0) and type(Vector2(1, 2).x) is float
    assert list(UDim2(0, 1, 0.5, 2)) == [0.0, 1.0, 0.5, 2.0] and tuple(Color(1, 2, 3)) == (1, 2, 3)
    for bad in (float("nan"), float("inf"), True, "1"):
        try:
            Vector3(0, bad, 0)
        except (TypeError, ValueError):
            continue
        raise AssertionError(bad)


def test_tumbling_part_still_lands_on_an_anchored_one():
    game = Game()
    Part("floor", game.workspace, size=Vector3(20, 20, 1), anchored=True)
    box = Part("box", game.workspace, size=Vector3(2, 2, 2), position=Vector3(0, 0, 4),
               tumbles=True)
    world = RigidWorld(game)
    for _ in range(180):
        world.step()
    assert abs(box.position.z - 1.5) < 0.1
