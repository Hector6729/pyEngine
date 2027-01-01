import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Animation, Controller, Game, Model, Part, Script,  # noqa: E402
                           Terrain, Vector3, Window, load_project, save_project)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.api import raycast  # noqa: E402
from pyengine.runtime.math3d import View  # noqa: E402
from pyengine.runtime.render3d import Renderer3D  # noqa: E402


def app():
    return QApplication.instance() or QApplication([])


def play(game, source=""):
    app()
    output = []
    Window("w", game.gui, show_world=True)
    if source:
        Script("s", game.scripts, source=source)
    view, runtime = start(game, output.append, run_loop=False, kind="3d")
    return view, runtime, output


def frames(runtime, count, each=None):
    for _ in range(count):
        runtime.loop.step()
        if each:
            each()


def test_sculpting_heights_rays_and_saving(tmp_path):
    game = Game()
    land = Terrain("land", game.workspace, cells=16, cell_size=4.0)
    assert land.height_at(0, 0) == 0 and land.height_at(100, 0) is None
    land.sculpt(0, 0, radius=10, amount=5)
    assert land.height_at(0, 0) == pytest.approx(5) and land.height_at(20, 20) == 0
    hit = raycast(game.workspace, (0, 0, 30), (0, 0, -1))
    assert hit.part is land and hit.position.z == pytest.approx(5, abs=0.01)
    land.generate(height=12, seed=3)
    first = land.heights
    land.generate(height=12, seed=4)
    assert land.heights != first
    land.generate(height=12, seed=3)
    assert land.heights == first and 0 < max(land.grid()) <= 12
    save_project(game, tmp_path, "3d")
    assert load_project(tmp_path)[0].workspace.find("land").heights == first


def test_walking_over_hills_stays_on_the_ground_and_can_jump():
    game = Game()
    land = Terrain("land", game.workspace, cells=30, cell_size=3.0)
    land.sculpt(10, 0, radius=12, amount=6)
    body = Part("p", game.workspace, position=Vector3(-6, 0, 8), size=Vector3(2, 2, 4))
    Controller(parent=body, walk_speed=10.0)
    view, runtime, _ = play(game)
    frames(runtime, 90)
    assert body.position.z == pytest.approx(2, abs=0.05) and body.grounded
    runtime.input.press("D")
    off, peak = [], []

    def check():
        off.append(abs(body.position.z - 2 - land.height_at(body.position.x, 0)))
        peak.append(body.position.z)

    frames(runtime, 180, check)
    assert body.position.x > 20 and max(peak) > 7, "went up and over the hill"
    assert max(off) < 0.1, "never floated or sank"
    runtime.input.press("Space")
    frames(runtime, 10)
    assert body.position.z > 4
    runtime.stop()
    view.close()


def test_tumbling_parts_land_on_a_slope_and_roll_downhill():
    game = Game()
    land = Terrain("land", game.workspace, cells=30, cell_size=3.0)
    land.sculpt(0, 0, radius=30, amount=12)
    ball = Part("ball", game.workspace, position=Vector3(5, 0, 20), size=Vector3(2, 2, 2),
                shape="sphere", tumbles=True)
    crate = Part("crate", game.workspace, position=Vector3(0, -30, 20), size=Vector3(2, 2, 2),
                 tumbles=True)
    view, runtime, _ = play(game)
    frames(runtime, 240)
    assert ball.position.x > 9
    for part in (ball, crate):
        ground = land.height_at(part.position.x, part.position.y)
        assert ground is None or part.position.z > ground + 0.7, part.position
    runtime.stop()
    view.close()


def character():
    game = Game()
    hero = Model("hero", game.workspace)
    Part("body", hero, position=Vector3(0, 0, 3), anchored=True)
    arm = Part("arm", hero, position=Vector3(3, 0, 3), anchored=True)
    animation = Animation(parent=hero, looped=False)
    animation.add_keyframe()
    arm.position, arm.rotation = Vector3(3, 0, 6), Vector3(0, -90, 0)
    animation.add_keyframe(gap=1.0)
    arm.position, arm.rotation = Vector3(3, 0, 3), Vector3()
    return game, hero, animation, arm


def test_animation_blends_follows_the_root_and_finishes():
    game, hero, animation, arm = character()
    body = hero.find("body")
    assert animation.length == 1.0
    animation.apply(0.5)
    assert arm.position == Vector3(3, 0, 4.5) and arm.rotation.y == pytest.approx(-45)
    body.position, body.rotation = Vector3(10, 0, 3), Vector3(0, 0, 90)
    animation.apply(1.0)  # the arm goes with the body, turned with it
    assert math.dist(tuple(arm.position), (10, 3, 6)) < 1e-6 and body.position.x == 10
    animation.name = "wave"
    view, runtime, output = play(game, '''
wave = game.workspace.find("hero").find("wave")
wave.finished.connect(lambda: print("done", wave.playing))
''')
    frames(runtime, 90)
    assert output == ["done False"] and arm.position.z == pytest.approx(6)
    runtime.stop()
    view.close()


def test_editor_sculpts_records_keyframes_and_draws():
    app()
    editor = Editor()
    editor.new_3d_project()
    land = editor.insert(Terrain)
    editor.resize(1200, 800)
    editor.show()
    app().processEvents()
    editor.refresh()
    world = editor.view3d
    world.set_mode("sculpt")
    point = QPoint(world.width() // 2, world.height() // 2 + 40)
    assert world._ground(point) is not None
    QTest.mousePress(world, Qt.LeftButton, Qt.NoModifier, point)
    QTest.mouseRelease(world, Qt.LeftButton, Qt.NoModifier, point)
    assert max(land.grid()) > 0.3
    editor.undo()
    assert land.heights == ""
    editor.generate_terrain(land)
    assert max(land.grid()) > 3

    a, b = editor.insert(Part), editor.insert(Part)
    editor.select_many([a, b], b)
    model = editor.group(b)
    animation = editor.insert(Animation)
    assert animation.parent is model
    editor.timeline.rebuild()
    editor.timeline.add_key()
    assert len(animation.frames()) == 1
    editor.timeline.finish()

    view = View((0, 0, 0), 120, 0, 40, 70, 300, 300)
    renderer = Renderer3D()
    with_land = renderer.render(editor.game, view)
    land.sculpt(0, 0, 20, 8)
    assert renderer.render(editor.game, view) != with_land, "the mesh is rebuilt"
    editor.saved_state = editor.history.state
    editor.close()
