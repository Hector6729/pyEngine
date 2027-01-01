import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Color, Game, NameTag, ParticleEmitter, Part, Sprite, Sun,  # noqa: E402
                           Vector2, Vector3)
from pyengine.runtime import particles  # noqa: E402
from pyengine.runtime.math3d import View  # noqa: E402
from pyengine.runtime.render2d import Renderer2D  # noqa: E402
from pyengine.runtime.render3d import Renderer3D  # noqa: E402


def app():
    return QApplication.instance() or QApplication([])


def test_the_sun_casts_shadows():
    app()
    game = Game()
    Part("floor", game.workspace, size=Vector3(40, 40, 1), color=Color(200, 200, 200))
    roof = Part("roof", game.workspace, position=Vector3(0, 0, 8), size=Vector3(8, 8, 1))
    sun = Sun(parent=game.lighting, direction=Vector3(1, 0, 1))
    view, renderer = View((0, 0, 0), 30, 0, 45, 70, 200, 200), Renderer3D()

    def at(point):
        x, y = view.project(point)
        return renderer.render(game, view).pixelColor(round(x), round(y)).red()

    under, open_floor = (-8, 0, 0.5), (8, -6, 0.5)
    shaded = at(under)
    assert shaded < at(open_floor) - 40, "the roof's shadow falls away from the sun"
    sun.shadows = False
    assert at(under) == pytest.approx(at(open_floor), abs=3)
    sun.shadows = True
    roof.destroy()
    assert at(under) == pytest.approx(at(open_floor), abs=3), "no false shadows on the floor"


def test_textures_tile_and_stretch(tmp_path):
    app()
    picture = QImage(2, 2, QImage.Format_RGBA8888)
    picture.fill(0xFF000000)
    for x, y in ((0, 0), (0, 1)):
        picture.setPixel(x, y, 0xFFFFFFFF)  # left half white
    picture.save(str(tmp_path / "half.png"))
    game, errors = Game(), []
    game.lighting.shadows = False
    part = Part("p", game.workspace, size=Vector3(8, 1, 8), color=Color(255, 255, 255),
                material="neon", texture="half.png", texture_size=0.0)
    view, renderer = View((0, 0, 0), 12, 0, 0, 70, 200, 200), Renderer3D(tmp_path, errors.append)

    def at(x):
        sx, sy = view.project((x, -0.5, 0))
        return renderer.render(game, view).pixelColor(round(sx), round(sy)).red()

    assert at(-2) > 200 and at(2) < 60  # the middle of each half
    part.texture_size = 2.0
    assert at(-3.5) != at(-2.5), "repeats every two units"
    part.texture = "missing.png"
    at(0)
    assert len(errors) == 1


@pytest.mark.parametrize("flat", [False, True])
def test_particles_are_born_move_fade_and_die(flat):
    app()
    game = Game()
    kind = Sprite if flat else Part
    body = kind("b", game.workspace)
    emitter = ParticleEmitter(parent=body, rate=60.0, lifetime=0.5, speed=10.0, spread=0.0)
    for _ in range(20):
        particles.step(game, 1 / 60)
    alive, up = emitter._particles, 1 if flat else 2
    assert 15 <= len(alive) <= 21
    assert all(p[up] >= 0 and abs(p[0]) < 1e-6 for p in alive) and max(p[up] for p in alive) > 2
    emitter.enabled = False
    for _ in range(40):
        particles.step(game, 1 / 60)
    assert emitter._particles == []
    emitter.emit(7)
    particles.step(game, 1 / 60)
    assert len(emitter._particles) == 7


def test_particles_and_name_tags_are_drawn():
    app()
    game = Game()
    game.lighting.sky = Color(0, 0, 0)
    body = Part("Bob", game.workspace, size=Vector3(1, 1, 1), color=Color(0, 0, 0))
    view = View((0, 0, 0), 15, 0, 0, 70, 200, 200)
    running, editing = Renderer3D(), Renderer3D(still=True)

    def lit(image):
        return sum(image.pixelColor(x, y).red() > 100 for x in range(0, 200, 2)
                   for y in range(0, 200, 2))

    empty = lit(running.render(game, view))
    ParticleEmitter(parent=body, speed=3.0, size=1.0, color=Color(255, 0, 0))
    assert lit(running.render(game, view)) == empty, "nothing until the game runs"
    assert lit(editing.render(game, view)) > empty + 20, "the editor shows a still preview"
    body.find("ParticleEmitter").destroy()
    NameTag(parent=body, text="HELLO", text_size=20)
    assert lit(running.render(game, view)) > empty + 10

    flat = Game()
    flat.workspace.background = Color(0, 0, 0)
    sprite = Sprite("s", flat.workspace, color=Color(0, 0, 0))
    NameTag(parent=sprite)
    ParticleEmitter(parent=sprite, speed=40.0, size=10.0, color=Color(255, 0, 0))
    assert lit(Renderer2D(still=True).render(flat.workspace, 200, 200, Vector2(), 1.0)) > 30
