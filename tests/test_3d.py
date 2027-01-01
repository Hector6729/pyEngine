import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Camera3D, Color, Game, Part, Script, Vector3,  # noqa: E402
                           load_project, save_project)
from pyengine.editor.icons import icon_for  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.editor.model import INSERTABLE  # noqa: E402
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.hull import ray_part  # noqa: E402
from pyengine.runtime.math3d import View  # noqa: E402
from pyengine.runtime.physics3d import Physics3D  # noqa: E402
from pyengine.runtime.render3d import Renderer3D  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1] / "examples" / "obby"


def app():
    return QApplication.instance() or QApplication([])


def world():
    game = Game()
    floor = Part("floor", game.workspace, size=Vector3(20, 20, 1), anchored=True)
    box = Part("box", game.workspace, position=Vector3(0, 0, 5), size=Vector3(2, 2, 2))
    return game, floor, box


def run(physics, steps):
    for _ in range(steps):
        physics.step()


def test_a_box_falls_lands_and_touches_once():
    game, floor, box = world()
    physics, hits = Physics3D(game), []
    box.touched.connect(hits.append)
    run(physics, 90)
    assert box.position.z == pytest.approx(1.5) and box.grounded and hits == [floor]
    assert floor.position == Vector3()


def test_walls_stop_and_fast_bodies_do_not_tunnel():
    game, floor, box = world()
    Part("wall", game.workspace, position=Vector3(5, 0, 3), size=Vector3(1, 6, 6), anchored=True)
    physics = Physics3D(game)
    box.velocity = Vector3(0, 0, -200)
    run(physics, 5)
    assert box.position.z == pytest.approx(1.5)
    for _ in range(60):
        box.velocity = Vector3(20, 0, box.velocity.z)
        physics.step()
    assert box.position.x == pytest.approx(3.5)


def test_riders_follow_a_moving_platform_and_pushes_resolve():
    game, floor, box = world()
    physics = Physics3D(game)
    run(physics, 90)
    for _ in range(30):
        floor.position = floor.position + Vector3(0.1, 0, 0)
        physics.step()
    assert box.position.x == pytest.approx(3.0, abs=0.15)
    floor.position = floor.position + Vector3(0, 0, 0.6)
    physics.step()
    assert box.position.z == pytest.approx(2.1, abs=0.01)


def test_camera_maths_agrees_with_itself():
    view = View((0, 0, 0), 20, 35, 20, 70, 800, 600)
    x, y = view.project((2, 3, 1))
    assert ray_part(view.eye, view.ray(x, y), Part("p", position=Vector3(2, 3, 1),
                                                     size=Vector3(1, 1, 1),
                                                     rotation=Vector3(0, 0, 45)))
    assert view.project((0, 0, 0)) == pytest.approx((400, 300))


def test_renderer_shows_nearer_parts_in_front():
    app()
    game = Game()
    game.lighting.sky = Color(0, 0, 0)
    game.lighting.ambient = Color(255, 255, 255)
    game.lighting.sun_color = Color(0, 0, 0)
    view = View((0, 0, 0), 10, 0, 0, 70, 100, 100)
    Part(parent=game.workspace, position=Vector3(0, -2, 0), size=Vector3(2, 2, 2),
         color=Color(255, 0, 0))
    Part(parent=game.workspace, size=Vector3(20, 1, 20), color=Color(0, 0, 255),
         position=Vector3(0, 2, 0))
    image = Renderer3D().render(game, view)
    near, far = image.pixelColor(50, 50), image.pixelColor(20, 50)
    assert near.red() > 220 and near.green() == near.blue() == 0
    assert far.blue() > 220 and far.red() == far.green() == 0
    Part(parent=game.workspace, shape="sphere", position=Vector3(0, -4, 3), size=Vector3(2, 2, 2),
         color=Color(0, 255, 0))
    assert Renderer3D().render(game, view).pixelColor(50, 10).green() > 220


@pytest.fixture
def obby(tmp_path, monkeypatch):
    app()
    monkeypatch.setenv("PYENGINE_DATA", str(tmp_path))
    game, kind = load_project(PROJECT)
    output = []
    view, runtime = start(game, output.append, PROJECT, run_loop=False, kind=kind)
    app().processEvents()
    yield game, view, runtime
    runtime.stop()
    view.close()
    output = [line for line in output if not line.startswith("No audio device")]
    assert output == [] and kind == "3d"


def test_the_course_can_be_finished_from_the_keyboard(obby):
    game, view, runtime = obby
    player, platform = game.workspace.find("Player"), game.workspace.find("Moving")
    window = view.widgets[game.gui.find("Game")]
    message = game.gui.find("Game").find("Message")
    jumps = [7.5, 18.5, 29.5, 40, 51.5]
    walking = False
    for _ in range(1500):
        along = player.position.y
        waiting = len(jumps) == 2 and along >= 39.5 and abs(platform.position.x) > 1.0 \
            and player.grounded
        if walking == waiting:
            walking = not waiting
            (QTest.keyPress if walking else QTest.keyRelease)(window, Qt.Key_W)
        if jumps and not waiting and player.grounded and along >= jumps[0]:
            jumps.pop(0)
            QTest.keyPress(window, Qt.Key_Space)
            runtime.loop.step()
            QTest.keyRelease(window, Qt.Key_Space)
        runtime.loop.step()
        assert message.text != "Try again!", (player.position, platform.position, jumps)
        if message.text == "You made it!":
            break
    assert message.text == "You made it!", (player.position, jumps)


def test_lava_returns_to_the_start(obby):
    game, view, runtime = obby
    player = game.workspace.find("Player")
    player.position = Vector3(20, 32, -13)
    for _ in range(3):
        runtime.loop.step()
    assert player.position.y == pytest.approx(0, abs=0.5)


def test_dragging_in_the_game_turns_the_camera(obby):
    game, view, _ = obby
    window = view.widgets[game.gui.find("Game")]
    camera = game.workspace.find("Camera")
    QTest.mousePress(window, Qt.LeftButton, pos=QPoint(100, 100))
    QTest.mouseMove(window, QPoint(150, 100))
    QTest.mouseRelease(window, Qt.LeftButton, pos=QPoint(150, 100))
    assert camera.yaw == pytest.approx(-20)


def test_editor_3d_pick_move_resize_rotate_and_play(tmp_path):
    app()
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_3d_project()
    editor.show()
    app().processEvents()
    view = editor.world
    assert view is editor.view3d and editor.tabs.isTabVisible(1)
    part = editor.insert(Part)
    editor.set_property(part, "position", Vector3(0, 0, 8))
    app().processEvents()
    point = QPointF(*view.camera().project((0, 0, 8))).toPoint()
    editor.select(None)
    QTest.mouseClick(view, Qt.LeftButton, pos=point)
    assert editor.selected is part
    app().processEvents()
    for key, name in ((Qt.Key_1, "position"), (Qt.Key_2, "size"), (Qt.Key_3, "rotation")):
        QTest.keyClick(view, key)
        before = getattr(part, name)
        handle = next(h for h in view.handles() if h[0] == 0 and h[1] == 1)
        if name == "rotation":
            grab, further = (QPointF(*handle[2][i]).toPoint() for i in (18, 22))  # near side
            centre = view.camera().project(tuple(part.position))
        else:
            start_at, end = handle[2]
            grab = QPointF(*end).toPoint()
            further = grab + QPoint(int(end[0] - start_at[0]), int(end[1] - start_at[1]))
        QTest.mousePress(view, Qt.LeftButton, pos=grab)
        QTest.mouseMove(view, further)
        assert getattr(part, name) != before, "the object must change while dragging"
        QTest.mouseRelease(view, Qt.LeftButton, pos=further)
        app().processEvents()
        after = getattr(part, name)
        if name == "position":
            moved_to = after.x
        assert after.x != before.x and (after.y, after.z) == (before.y, before.z), name
        assert name == "rotation" or after.x > before.x
    editor.undo()
    assert part.rotation == Vector3()
    editor.undo()  # resize changed size and position together
    assert part.size == Vector3(4, 2, 1) and part.position.x == pytest.approx(moved_to)
    editor.play()
    QTest.qWait(1500)
    assert editor.process is not None and "Error" not in editor.output.toPlainText()
    editor.stop()
    editor.saved_state = editor.history.state
    editor.close()


def test_every_class_has_its_own_explorer_icon(tmp_path):
    app()
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))

    def picture(icon):
        return bytes(icon.pixmap(16, 16).toImage().constBits())

    fallback = picture(icon_for(Camera3D.__mro__[1]))
    assert all(picture(icon_for(kind)) != fallback for kind in INSERTABLE)
    script = editor.game.scripts.find("Main")
    assert not editor.explorer.items[script].icon(0).isNull()
    assert all(not item.icon(0).isNull() for item in editor.explorer.items.values())
    assert picture(icon_for(Script(language="c"))) != picture(icon_for(script))
    editor.close()


def test_new_3d_game_round_trips(tmp_path):
    from pyengine.editor.templates import new_game_3d
    save_project(new_game_3d(), tmp_path, "3d")
    game, kind = load_project(tmp_path)
    assert kind == "3d"
    assert game.workspace.find("Camera").target is game.workspace.find("Player")
