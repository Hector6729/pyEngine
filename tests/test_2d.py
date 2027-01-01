import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Color, Game, Sprite, Vector2, load_project,  # noqa: E402
                           save_project)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.physics2d import Physics2D  # noqa: E402
from pyengine.runtime.render2d import Renderer2D  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1] / "examples" / "platformer"


def app():
    return QApplication.instance() or QApplication([])


def world():
    game = Game()
    floor = Sprite("floor", game.workspace, position=Vector2(0, -50), size=Vector2(200, 20),
                   physics="static")
    box = Sprite("box", game.workspace, position=Vector2(0, 50), size=Vector2(20, 20),
                 physics="dynamic")
    return game, floor, box


def run(physics, steps):
    for _ in range(steps):
        physics.step()


def test_a_box_falls_lands_and_reports_the_touch():
    game, floor, box = world()
    physics, touches = Physics2D(game), []
    box.touched.connect(touches.append)
    run(physics, 3)
    assert not box.grounded and box.position.y < 50
    run(physics, 90)
    assert box.position.y == pytest.approx(-30, abs=1) and box.grounded
    assert touches == [floor]


def test_scripts_can_move_change_and_destroy_bodies():
    game, floor, box = world()
    physics = Physics2D(game)
    run(physics, 90)
    box.position = Vector2(0, 100)
    run(physics, 3)
    assert 98 < box.position.y < 100
    floor.destroy()
    run(physics, 60)
    assert box.position.y < 0 and list(physics.bodies) == [box]
    box.physics = "none"
    physics.step()
    assert not physics.bodies


def test_sensor_reports_but_does_not_block_and_may_be_destroyed():
    game, floor, box = world()
    coin = Sprite(parent=game.workspace, position=Vector2(0, 0), size=Vector2(20, 20),
                  physics="static", can_collide=False)
    hits = []

    def collect(other):
        hits.append(other)
        coin.destroy()

    coin.touched.connect(collect)
    physics = Physics2D(game)
    run(physics, 90)
    assert hits == [box] and box.position.y < -20


def test_renderer_draws_sprites_where_they_are(tmp_path):
    app()
    game = Game()
    game.workspace.background = Color(0, 0, 0)
    Sprite(parent=game.workspace, position=Vector2(0, 25), size=Vector2(20, 20),
           color=Color(255, 0, 0))
    picture = QImage(2, 2, QImage.Format_RGBA8888)
    picture.fill(0xFF00FF00)
    picture.save(str(tmp_path / "green.png"))
    Sprite(parent=game.workspace, position=Vector2(25, 0), size=Vector2(20, 20),
           image="green.png")
    errors = []
    image = Renderer2D(tmp_path, errors.append).render(game.workspace, 100, 100, Vector2(), 1.0)
    assert image.pixelColor(50, 25).name() == "#ff0000"  # y points up
    assert image.pixelColor(75, 50).name() == "#00ff00"
    assert image.pixelColor(50, 50).name() == "#000000" and errors == []


def test_images_outside_assets_are_refused(tmp_path):
    app()
    (tmp_path / "assets").mkdir()
    QImage(2, 2, QImage.Format_RGBA8888).save(str(tmp_path / "secret.png"))
    game, errors = Game(), []
    Sprite(parent=game.workspace, image="../secret.png")
    renderer = Renderer2D(tmp_path / "assets", errors.append)
    renderer.render(game.workspace, 50, 50, Vector2(), 1.0)
    assert len(errors) == 1


@pytest.fixture
def platformer(tmp_path, monkeypatch):
    app()
    monkeypatch.setenv("PYENGINE_DATA", str(tmp_path))
    game, kind = load_project(PROJECT)
    output = []
    view, runtime = start(game, output.append, PROJECT, run_loop=False)
    app().processEvents()
    yield game, view, runtime
    runtime.stop()
    view.close()
    output = [line for line in output if not line.startswith("No audio device")]
    assert output == [] and kind == "2d"


def test_the_level_can_be_finished_from_the_keyboard(platformer):
    game, view, runtime = platformer
    player = game.workspace.find("Player")
    widget = view.widgets[game.gui.find("Game")]
    message = game.gui.find("Game").find("Message")
    jumps = [300, 590, 750, 930]  # where a player would press Space
    QTest.keyPress(widget, Qt.Key_Right)
    deaths, last = 0, 0
    for _ in range(900):
        if jumps and player.grounded and player.position.x >= jumps[0]:
            jumps.pop(0)
            QTest.keyPress(widget, Qt.Key_Space)
            runtime.loop.step()
            QTest.keyRelease(widget, Qt.Key_Space)
        runtime.loop.step()
        deaths += player.position.x < last - 50
        last = player.position.x
        if message.text:
            break
    assert message.text == "You made it!", (player.position, jumps, deaths)
    assert deaths == 0
    assert game.gui.find("Game").find("Score").text == "Coins 4/4"


def test_falling_in_a_gap_returns_to_the_start(platformer):
    game, view, runtime = platformer
    player = game.workspace.find("Player")
    player.position = Vector2(400, -310)
    runtime.loop.step()
    assert player.position.x == pytest.approx(0, abs=1)


def test_editor_2d_insert_drag_resize_image_and_play(tmp_path):
    app()
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_2d_project()
    editor.show()
    app().processEvents()
    assert editor.tabs.isTabVisible(1) and editor.tabs.currentIndex() == 1
    sprite = editor.insert(Sprite)
    app().processEvents()
    for mode in ("move", "resize"):
        rect = editor.world.rect_of(sprite)
        at = (rect.center() if mode == "move" else rect.bottomRight()).toPoint()
        QTest.mousePress(editor.world, Qt.LeftButton, pos=at)
        QTest.mouseMove(editor.world, at + QPoint(5, 5))
        QTest.mouseRelease(editor.world, Qt.LeftButton, pos=at + QPoint(50, -30) if mode == "move"
                           else at + QPoint(10, 10))
        app().processEvents()
    assert sprite.size == Vector2(50, 50) and sprite.position == Vector2(55, 25)
    editor.undo()
    assert sprite.size == Vector2(40, 40)

    picture = QImage(2, 2, QImage.Format_RGBA8888)
    picture.fill(0xFF00FF00)
    picture.save(str(tmp_path / "green.png"))
    assert editor.save_to(tmp_path / "one")
    editor.import_asset(sprite, "image", tmp_path / "green.png")
    assert editor.save_to(tmp_path / "two")
    assert (tmp_path / "two" / "assets" / "green.png").exists()
    editor.play()
    end = 200
    while end and editor.process is not None:
        QTest.qWait(10)
        end -= 1
    assert editor.process is not None, editor.output.toPlainText()
    assert "Error" not in editor.output.toPlainText()
    editor.stop()
    editor.saved_state = editor.history.state
    editor.close()


def test_new_2d_game_round_trips(tmp_path):
    from pyengine.editor.templates import new_game_2d
    save_project(new_game_2d(), tmp_path, "2d")
    game, kind = load_project(tmp_path)
    camera = game.workspace.find("Camera")
    assert kind == "2d" and camera.target is game.workspace.find("Player")
