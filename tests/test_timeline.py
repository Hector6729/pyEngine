"""The Animation panel, and tracks of keyframes."""

import json

import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pyengine.core import (Animation, Game, Model, Part, Sprite, Vector2, Vector3, load_project)
from pyengine.editor.main_window import Editor


def settle():
    for _ in range(3):
        QApplication.processEvents()


@pytest.fixture
def editor(tmp_path):
    QApplication.instance() or QApplication([])
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_3d_project()
    editor.resize(1300, 850)
    editor.show()
    robot = Model("Robot", editor.game.workspace)
    editor.body = Part("Body", robot, position=Vector3(0, 0, 5), anchored=True)
    editor.arm = Part("Arm", robot, position=Vector3(3, 0, 5), anchored=True)
    editor.leg = Part("Leg", robot, position=Vector3(0, 0, 2), anchored=True)
    editor.select(robot)
    settle()
    editor.animation = editor.insert(Animation)
    settle()
    yield editor
    editor.saved_state = editor.history.state
    editor.close()


def move(editor, part, **places):
    """What dragging with the handles does."""
    before = {name: getattr(part, name) for name in places}
    for name, value in places.items():
        setattr(part, name, value)
    editor.commit_preview(part, before)
    settle()


def test_moving_a_part_makes_keyframes_and_done_puts_it_back(editor):
    line, animation, arm = editor.timeline, editor.animation, editor.arm
    assert line.animation is animation and line.currentIndex() == 1
    assert line.names() == ["", "Arm", "Leg"] and line.label("") == "Body"
    line.show_time(1.0)
    move(editor, arm, position=Vector3(3, 0, 9), rotation=Vector3(0, 90, 0))
    assert {n: sorted(t) for n, t in animation.tracks().items()} == {"Arm": [0.0, 1.0]}
    line.show_time(0.5)
    assert arm.position.z == pytest.approx(7) and arm.rotation.y == pytest.approx(45)
    line.show_time(0.0)
    assert arm.position == Vector3(3, 0, 5)
    line.show_time(1.0)
    line.finish()
    settle()
    assert arm.position == Vector3(3, 0, 5) and arm.rotation == Vector3()
    move(editor, arm, position=Vector3(4, 0, 5))
    assert arm.position == Vector3(4, 0, 5) and animation.length == 1.0, "a plain move again"


def test_the_properties_panel_makes_keyframes_too(editor):
    editor.timeline.show_time(0.5)
    editor.select(editor.leg)
    settle()
    editor.set_property(editor.leg, "position", Vector3(0, 2, 2))
    assert sorted(editor.animation.tracks()["Leg"]) == [0.0, 0.5]
    editor.set_property(editor.leg, "anchored", False)
    assert not editor.leg.anchored


def test_undo_save_and_play_see_the_real_places(editor, tmp_path):
    line, arm = editor.timeline, editor.arm
    move(editor, arm, position=Vector3(3, 1, 5))
    line.show_time(1.0)
    move(editor, arm, position=Vector3(3, 1, 9))
    assert editor.save_to(tmp_path / "game")
    saved = load_project(tmp_path / "game")[0].workspace.find("Robot")
    assert saved.find("Arm").position == Vector3(3, 1, 5)
    assert saved.find("Animation").length == 1.0
    assert arm.position == Vector3(3, 1, 9), "still showing the moment"
    editor.undo()
    settle()
    assert editor.animation.tracks() == {} and arm.position == Vector3(3, 1, 5)
    editor.undo()
    settle()
    assert arm.position == Vector3(3, 0, 5)
    line.finish()
    assert arm.position == Vector3(3, 0, 5)
    editor.redo()
    editor.redo()
    settle()
    assert arm.position == Vector3(3, 1, 5) and editor.animation.length == 1.0


def test_the_root_leads_and_the_others_go_along(editor):
    line, body, arm = editor.timeline, editor.body, editor.arm
    line.show_time(0.0)
    move(editor, body, position=Vector3(5, 0, 5))
    assert body.position == Vector3(0, 0, 5), "it starts where it stands"
    line.show_time(1.0)
    move(editor, body, position=Vector3(0, 8, 5))
    line.show_time(0.5)
    assert body.position == Vector3(0, 4, 5) and arm.position == Vector3(3, 4, 5)
    line.show_time(1.0)
    move(editor, body, rotation=Vector3(0, 0, 90))
    assert tuple(arm.position) == pytest.approx((0, 11, 5), abs=0.01)
    line.finish()
    assert body.position == Vector3(0, 0, 5) and arm.position == Vector3(3, 0, 5)


def test_keyframes_move_copy_and_delete(editor):
    line, animation = editor.timeline, editor.animation
    editor.select(animation)
    settle()
    line.add_key()
    assert sorted(animation.tracks()) == ["", "Arm", "Leg"]
    line.show_time(1.0)
    move(editor, editor.arm, position=Vector3(3, 0, 9))
    line.chosen = {("Arm", 1.0)}
    line.move_keys(0.5)
    assert sorted(animation.tracks()["Arm"]) == [0.0, 1.5] and line.chosen == {("Arm", 1.5)}
    line.move_keys(-9)
    assert sorted(animation.tracks()["Arm"]) == [0.0]
    editor.undo()
    settle()
    line.chosen = {("Arm", 1.5)}
    line.copy_keys()
    line.show_time(2.0)
    line.paste_keys()
    assert sorted(animation.tracks()["Arm"]) == [0.0, 1.5, 2.0]
    line.hop(-1)
    assert line.time == 1.5
    line.chosen = {("Arm", 1.5), ("Arm", 2.0)}
    line.delete_keys()
    assert animation.length == 0.0


def test_the_mouse_and_keys(editor):
    line, animation = editor.timeline, editor.animation
    ruler, lanes = line.ruler, line.lanes
    editor.grab()
    QTest.mouseClick(ruler, Qt.LeftButton, pos=QPoint(round(line.x(0.5)), 10))
    assert line.time == 0.5 and line.rest is not None
    QTest.mouseDClick(lanes, Qt.LeftButton, pos=QPoint(round(line.x(1.0)), 36))
    settle()
    assert sorted(animation.tracks()["Arm"]) == [0.0, 1.0]
    lanes.mouseReleaseEvent(None)
    start, end = (QPoint(round(line.x(t)), 36) for t in (1.0, 1.6))
    assert lanes.key_at(QPointF(start)) == ("Arm", 1.0)
    QTest.mousePress(lanes, Qt.LeftButton, pos=start)
    QTest.mouseMove(lanes, end)
    line.editor.grab()
    QTest.mouseRelease(lanes, Qt.LeftButton, pos=end)
    settle()
    assert sorted(animation.tracks()["Arm"]) == [0.0, 1.6]
    QTest.mouseClick(lanes, Qt.LeftButton, pos=QPoint(20, 60))
    settle()
    assert editor.selected is editor.leg and line.animation is animation
    line.chosen = {("Arm", 1.6)}
    lanes.setFocus()
    editor.activateWindow()
    settle()
    QTest.keyClick(lanes, Qt.Key_Delete)
    settle()
    assert sorted(animation.tracks()["Arm"]) == [0.0] and editor.leg.parent is not None
    editor.undo()
    settle()
    QTest.keyClick(lanes, Qt.Key_Space)
    assert line.timer.isActive()
    QTest.keyClick(lanes, Qt.Key_Space)
    assert not line.timer.isActive()


def test_leaving_puts_everything_back(editor):
    line, arm = editor.timeline, editor.arm
    line.show_time(1.0)
    move(editor, arm, position=Vector3(3, 0, 9))
    editor.select(editor.game.workspace.find("Baseplate"))
    settle()
    assert line.animation is None and arm.position == Vector3(3, 0, 5)
    editor.select(editor.animation)
    settle()
    line.show_time(1.0)
    editor.delete(editor.animation)
    settle()
    assert line.animation is None and arm.position == Vector3(3, 0, 5)
    editor.undo()
    editor.select(editor.animation)
    settle()
    line.show_time(1.0)
    editor.saved_state = editor.history.state
    editor.new_3d_project()
    assert line.rest is None


def test_old_projects_sprites_and_easing():
    game = Game()
    model = Model("M", game.workspace)
    body, arm = Part("Body", model), Part("Arm", model)
    old = [{"time": 0.0, "root": [0] * 6, "pose": {"Arm": [1, 0, 0, 0, 0, 0]}},
           {"time": 1.0, "root": [0] * 6, "pose": {"Arm": [3, 0, 0, 0, 0, 0]}}]
    animation = Animation("A", model, keyframes=json.dumps(old))
    animation.apply(0.5)
    assert arm.position == Vector3(2, 0, 0)
    assert json.loads(animation.written(animation.tracks())) == old
    for easing, where in (("smooth", 2), ("hold", 1), ("bounce", 1 + 2 * 0.765625)):
        animation.easing = easing
        animation.apply(0.5)
        assert arm.position.x == pytest.approx(where), easing
        animation.apply(1.0)
        assert arm.position.x == 3
    flat = Model("Flat", game.workspace)
    first, second = Sprite("S", flat), Sprite("T", flat, position=Vector2(10, 0))
    wave = Animation("W", flat)
    wave.add_keyframe()
    second.position, second.rotation = Vector2(10, 20), 90.0
    wave.add_keyframe(1.0)
    wave.apply(0.5)
    assert second.position == Vector2(10, 10) and second.rotation == pytest.approx(45)
    wave.remove_keyframe()
    assert wave.length == 0.0 and first.position == Vector2()
