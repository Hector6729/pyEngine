"""Moving things about in the 3D view: sliding, Models, several objects, box selection."""

import math
import sys

import pytest
from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pyengine.core import Hinge, Model, Part, Terrain, Vector3
from pyengine.editor.main_window import Editor
from test_handles import drag, pull


@pytest.fixture
def editor(tmp_path):
    QApplication.instance() or QApplication([])
    window = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    window.may_discard = lambda: True
    window.new_3d_project()
    window.game.workspace.find("Player").destroy()
    window.set_snapping("Off")
    window.resize(1200, 800)
    window.show()
    window.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    yield window
    window.close()


def block(editor, name, at, size=(2, 2, 2), parent=None):
    return Part(name, parent or editor.game.workspace, position=Vector3(*at),
                size=Vector3(*size), anchored=True)


def spot(editor, *point):
    return QPointF(*editor.view3d.camera().project(point))


def choose(editor, *nodes):
    editor.select_many(list(nodes), nodes[-1])
    editor.view3d.selected = nodes[-1]


def floor_of(editor):
    base = editor.game.workspace.find("Baseplate")
    return base.position.z + base.size.z / 2


def test_new_parts_stand_on_what_is_there(editor):
    floor = floor_of(editor)
    part = editor.insert(Part)
    assert part.position.z - part.size.z / 2 == pytest.approx(floor, abs=0.01)
    again = editor.insert(Part)
    assert again.position != part.position, "not one inside the other"
    gap = [abs(a - b) - (c + d) / 2 for a, b, c, d in
           zip(again.position, part.position, again.size, part.size)]
    assert max(gap) > -0.01


def test_sliding_a_part_along_the_floor_onto_things_and_against_walls(editor):
    floor = floor_of(editor)
    part = block(editor, "Box", (0, 0, floor + 1))
    block(editor, "Table", (12, 0, floor + 2), (6, 6, 4))
    choose(editor, part)
    drag(editor.view3d, spot(editor, 0, 0, floor + 1), spot(editor, -8, 3, floor))
    assert part.position.z == pytest.approx(floor + 1, abs=0.01)
    assert math.dist(tuple(part.position)[:2], (-8, 3)) < 2.5
    editor.undo()
    assert tuple(part.position) == pytest.approx((0, 0, floor + 1)), "one step"
    drag(editor.view3d, spot(editor, 0, 0, floor + 1), spot(editor, 12, 0, floor + 4))
    assert part.position.z == pytest.approx(floor + 5, abs=0.01), "on top of the table"
    editor.undo()
    editor.view3d.yaw = 30.0
    view = editor.view3d.camera()
    face = next(at for at in ((12, -3, floor + 2), (12, 3, floor + 2), (9, 0, floor + 2))
                if editor.view3d._cast(view.eye, view.ray(*view.project(at)))[1].name == "Table")
    drag(editor.view3d, spot(editor, 0, 0, floor + 1), spot(editor, *face))
    x, y, _ = part.position
    assert abs(max(abs(x - 12), abs(y)) - 4) < 0.02, "its side touches the table's side"


def test_a_click_does_not_move_anything(editor):
    part = block(editor, "Box", (0, 0, 5))
    choose(editor, part)
    at = spot(editor, 0.4, 0.2, 5)
    before = editor.history.state
    drag(editor.view3d, at, at + QPointF(1, 1))
    assert part.position == Vector3(0, 0, 5) and editor.selected is part
    assert editor.history.state == before


def test_sliding_snaps_to_the_grid(editor):
    floor = floor_of(editor)
    editor.set_snapping("Normal")
    step = editor.snap[0]
    part = block(editor, "Box", (0, 0, floor + 1))
    choose(editor, part)
    drag(editor.view3d, spot(editor, 0, 0, floor + 1), spot(editor, 5.3, -7.1, floor))
    assert part.position != Vector3(0, 0, floor + 1)
    for value in tuple(part.position)[:2]:
        assert value / step == pytest.approx(round(value / step))


def test_escape_puts_a_slide_back(editor):
    from PySide6.QtTest import QTest
    part = block(editor, "Box", (0, 0, 5))
    choose(editor, part)
    world, at = editor.view3d, spot(editor, 0, 0, 5).toPoint()
    QTest.mousePress(world, Qt.LeftButton, pos=at)
    QTest.mouseMove(world, at + QPointF(90, 40).toPoint())
    assert part.position != Vector3(0, 0, 5)
    QTest.keyClick(world, Qt.Key_Escape)
    assert part.position == Vector3(0, 0, 5)


def test_a_model_is_picked_moved_and_turned_as_one(editor):
    model = Model("Car", editor.game.workspace)
    a, b = block(editor, "A", (-3, 0, 6), parent=model), block(editor, "B", (3, 0, 6), parent=model)
    world = editor.view3d
    at = spot(editor, -3, 0, 6)
    drag(world, at, at)
    assert editor.selected is model, "the first click takes the whole thing"
    QApplication.processEvents()
    drag(world, at, at)
    assert editor.selected is a, "the next one what is inside"
    choose(editor, model)
    pull(world, 2)
    lift = a.position.z - 6
    assert lift > 0.5 and a.position.x == -3 and b.position == Vector3(3, 0, 6 + lift)
    editor.undo()
    assert a.position == Vector3(-3, 0, 6) and b.position == Vector3(3, 0, 6)
    world.set_mode("rotation")
    ring = next(points for index, _, points in world.handles() if index == 2)
    drag(world, QPointF(*ring[18]), QPointF(*ring[24]))
    assert abs(a.rotation.z) > 20 and a.rotation == b.rotation
    assert math.dist(tuple(a.position), tuple(b.position)) == pytest.approx(6, abs=0.01)
    assert tuple(a.position + b.position) == pytest.approx((0, 0, 12), abs=0.01)
    editor.undo()
    assert a.position == Vector3(-3, 0, 6) and a.rotation == Vector3()


def test_a_model_is_resized_as_one(editor):
    model = Model("Car", editor.game.workspace)
    a, b = block(editor, "A", (-3, 0, 6), parent=model), block(editor, "B", (3, 0, 6), parent=model)
    hinge = Hinge("Hinge", a, other=b, offset=Vector3(1, 0, 0))
    choose(editor, model)
    world = editor.view3d
    world.set_mode("size")
    assert len(world.handles()) == 3
    pull(world, 2, pixels=70)
    assert a.position == Vector3(-6, 0, 6) and b.position == Vector3(6, 0, 6)
    assert a.size == b.size == Vector3(4, 4, 4) and hinge.offset == Vector3(2, 0, 0)
    editor.undo()
    assert a.position == Vector3(-3, 0, 6) and a.size == Vector3(2, 2, 2)
    assert hinge.offset == Vector3(1, 0, 0), "one step"
    model.scale(0.5)
    assert b.position == Vector3(1.5, 0, 6) and b.size == Vector3(1, 1, 1)
    with pytest.raises(ValueError):
        model.scale(0)


def test_pressing_a_handle_draws_before_anything_moved(editor, monkeypatch):
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, problem, _: errors.append(problem))
    model = Model("Car", editor.game.workspace)
    block(editor, "A", (0, 0, 6), parent=model)
    choose(editor, model)
    world = editor.view3d
    for mode in ("position", "size", "rotation"):
        world.set_mode(mode)
        world.drag = None
        at = QPointF(*world.handles()[0][2][-1 if mode != "rotation" else 3])
        QTest.mousePress(world, Qt.LeftButton, Qt.NoModifier, at.toPoint())
        assert world.drag[0] == "handle"
        world.grab()
        QTest.mouseRelease(world, Qt.LeftButton, Qt.NoModifier, at.toPoint())
    assert errors == []


def test_an_error_while_drawing_does_not_end_the_program(editor, monkeypatch):
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, problem, _: errors.append(kind))
    monkeypatch.setattr(editor.view3d, "_markers", lambda painter: 1 / 0)
    editor.view3d.grab()
    assert errors and set(errors) == {ZeroDivisionError}
    errors.clear()
    editor.new_2d_project()
    editor.tabs.setCurrentIndex(1)
    monkeypatch.setattr(editor.view2d, "_grid", lambda painter: 1 / 0)
    editor.view2d.grab()
    assert errors and set(errors) == {ZeroDivisionError}


def test_several_parts_turn_about_one_middle(editor):
    a, b = block(editor, "A", (0, 0, 6)), block(editor, "B", (4, 0, 6))
    choose(editor, b, a)
    world = editor.view3d
    world.set_mode("rotation")
    ring = next(points for index, _, points in world.handles() if index == 2)
    drag(world, QPointF(*ring[18]), QPointF(*ring[24]))
    assert a.position == Vector3(0, 0, 6) and a.rotation == b.rotation != Vector3()
    turned = math.radians(a.rotation.z)
    assert tuple(b.position) == pytest.approx((4 * math.cos(turned), 4 * math.sin(turned), 6),
                                              abs=0.01)


def test_shift_drag_selects_everything_in_a_box(editor):
    a, b = block(editor, "A", (-3, 0, 5)), block(editor, "B", (3, 0, 5))
    far = block(editor, "Far", (20, 10, 5))
    world = editor.view3d
    corners = [world.camera().project(tuple(n.position)) for n in (a, b)]
    left, right = sorted(x for x, _ in corners)
    top, bottom = sorted(y for _, y in corners)
    drag(world, QPointF(left - 60, top - 60), QPointF(right + 60, bottom + 60), Qt.ShiftModifier)
    assert {editor.selected, *editor.others} == {a, b}, "the Baseplate sticks out of it"
    at = spot(editor, 20, 10, 5)
    drag(world, at, at, Qt.ShiftModifier)
    assert {editor.selected, *editor.others} == {a, b, far}, "a Shift click still adds"


def test_pinching_zooms(editor):
    world, before = editor.view3d, editor.view3d.distance
    at = QPointF(100, 100)
    QApplication.sendEvent(world, QNativeGestureEvent(
        Qt.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2, at, at, at, 0.25,
        QPointF()))
    assert world.distance == pytest.approx(before / 1.25)


def test_sliding_over_terrain(editor):
    editor.game.workspace.find("Baseplate").destroy()
    land = Terrain("Land", editor.game.workspace)
    land.sculpt(10, 0, 12, 6)
    part = block(editor, "Box", (0, 0, 8))
    choose(editor, part)
    hill = land.height_at(10, 0)
    assert hill > 3
    drag(editor.view3d, spot(editor, 0, 0, 8), spot(editor, 10, 0, hill))
    x, y, z = part.position
    assert math.dist((x, y), (10, 0)) < 4 and z > 2, "it stays under the mouse"
    assert z - 1 == pytest.approx(land.height_at(x, y), abs=1.5)


def test_a_push_moves_the_player():
    """It used to be forgotten at once: walking set the speed instead of working toward it."""
    from pyengine.core import Controller, Game, Window
    from pyengine.player.app import start
    QApplication.instance() or QApplication([])
    game = Game()
    Window("Window", game.gui, show_world=True)
    Part("Floor", game.workspace, position=Vector3(0, 0, -1), size=Vector3(200, 200, 2), anchored=True)
    who = Part("Player", game.workspace, position=Vector3(0, 0, 2), size=Vector3(2, 2, 4))
    Controller("Controller", who)
    view, runtime = start(game, print, run_loop=False, kind="3d")

    def steps(count, *keys):
        runtime.input.held = set(keys)
        for _ in range(count):
            runtime.loop.step()

    steps(10)
    who.apply_impulse(Vector3(40, 0, 0) * who.mass)
    steps(60)
    assert 4 < who.position.x < 12 and who.velocity.x == 0, "shoved, then found their feet"
    begin = who.position.x
    steps(40, "D")
    assert who.velocity.x == pytest.approx(14) and who.position.x > begin + 6
    steps(1, "A")
    assert 0 < who.velocity.x < 14, "turning round takes a moment"
    steps(40)
    for size, least, most in ((2.0, 0.2, 2.5), (6.0, 3.0, 30.0)):  # a heavier thing hits harder
        who.position, who.velocity = Vector3(0, 0, 2), Vector3()
        ball = Part("Ball", game.workspace, shape="sphere", size=Vector3(size, size, size),
                    position=Vector3(-10, 0, size / 2 + 0.05), tumbles=True, density=1.0,
                    velocity=Vector3(40, 0, 0))
        steps(70)
        assert least < who.position.x < most, (size, who.position)
        ball.destroy()
    runtime.stop()
    view.close()
