"""Each setting does what it says: lights, gravity, joints, controllers, screens, storage."""

import math

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit

from pyengine.core import (Button, Camera2D, Camera3D, Color, Controller, Frame, Game, Hinge, Label,
                           Layout, Part, PointLight, ProgressBar, Slider, Spring, Sprite, TextBox,
                           UDim2, Vector2, Vector3, Weld, Window)
from pyengine.editor import model
from pyengine.editor.main_window import Editor
from pyengine.editor.properties import idle
from pyengine.runtime.gui_qt import GuiView
from pyengine.runtime.math3d import View
from pyengine.runtime.physics2d import Physics2D
from pyengine.runtime.physics3d import Physics3D
from pyengine.runtime.render3d import Renderer3D
from pyengine.runtime.rigid import RigidWorld, anchors


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dark(app):
    """A floor in the dark, seen from above: brightness at a spot."""
    game = Game()
    game.lighting.sun_color = game.lighting.ambient = Color(0, 0, 0)
    Part("Floor", game.workspace, size=Vector3(60, 60, 1), position=Vector3(0, 0, -0.5),
         anchored=True, color=Color(255, 255, 255))
    lamp = PointLight("Lamp", game.workspace, position=Vector3(0, 0, 6), range=30.0)
    renderer, view = Renderer3D(), View((0, 0, 0), 40, 0, 89.9, 60, 300, 300)

    def bright(x, y):
        image = renderer.render(game, view)
        return QColor(image.pixel(*(round(c) for c in view.project((x, y, 0))))).lightness()
    return game, lamp, bright


def test_light_brightness_and_switch(dark):
    _, lamp, bright = dark
    usual = bright(3, 0)
    lamp.brightness = 0.3
    assert 0 < bright(3, 0) < usual
    lamp.enabled = False
    assert bright(3, 0) < 5


def test_light_shadow(dark):
    game, lamp, bright = dark
    free = bright(6, 0)
    wall = Part("Wall", game.workspace, size=Vector3(0.5, 6, 5), position=Vector3(3, 0, 2.5),
                anchored=True)
    assert bright(6, 0) < free / 3 and bright(-6, 0) == pytest.approx(free, abs=12)
    wall.position = Vector3(-3, 0, 2.5)
    assert bright(-6, 0) < free / 3 and bright(6, 0) == pytest.approx(free, abs=12), "it follows"
    wall.position = Vector3(3, 0, 2.5)
    lamp.shadows = False
    assert bright(6, 0) == pytest.approx(free, abs=12)
    lamp.shadows, wall.casts_shadow = True, False
    assert bright(6, 0) == pytest.approx(free, abs=12)


def test_light_beam_follows_rotation(dark):
    _, lamp, bright = dark
    lamp.angle = 50.0
    assert bright(0, 0) > 80 and bright(8, 0) < 5
    lamp.rotation = Vector3(0, -50, 0)  # tipped to one side
    sides = bright(7, 0), bright(-7, 0)
    assert max(sides) > 40 and min(sides) < 5


def test_many_lights(dark):
    game, lamp, bright = dark
    lamp.enabled = False
    for i in range(20):
        PointLight(f"L{i}", game.workspace, position=Vector3(i * 2 - 19, 8, 3), range=6.0)
    assert sum(bright(i * 2 - 19, 8) > 40 for i in range(2, 18)) >= 14


def test_gravity_share():
    game = Game()
    parts = [Part(f"P{i}", game.workspace, position=Vector3(i * 9, 0, 50), gravity=g, tumbles=t)
             for i, (g, t) in enumerate(((1.0, False), (0.0, False), (0.5, False), (1.0, True),
                                         (0.0, True)))]
    plain, rigid = Physics3D(game), RigidWorld(game)
    for _ in range(30):
        rigid.step(1 / 60)
        plain.step(1 / 60)
    fell = [50 - p.position.z for p in parts]
    assert fell[1] == fell[4] == 0 and fell[2] == pytest.approx(fell[0] / 2, rel=0.1)
    assert fell[3] == pytest.approx(fell[0], rel=0.1)
    flat = Game()
    light, heavy = (Sprite("S", flat.workspace, physics="dynamic", position=Vector2(x, 0), gravity=g)
                    for x, g in ((0, 0.0), (200, 1.0)))
    world = Physics2D(flat)
    for _ in range(20):
        world.step()
    assert light.position.y == 0 and heavy.position.y < -10
    light.gravity = 1.0
    world.step()
    world.step()
    assert light.position.y < 0


def test_cameras_offset():
    camera = Camera3D("C", offset=Vector3(2, 0, 1), yaw=90.0)
    assert tuple(camera.centre) == pytest.approx((0, 2, 1))
    assert Camera2D("C", offset=Vector2(5, 6)).centre == Vector2(5, 6)


# -- screens ---------------------------------------------------------------
@pytest.fixture
def screen(app):
    game = Game()
    window = Window("W", game.gui, width=300, height=200)
    return window, GuiView(game)


def test_gui_settings(screen):
    window, view = screen
    box = TextBox("T", window, password=True, max_length=4, align="right")
    line = view.widgets[box]
    line.setText("abcdef")
    assert box.text == "abcd" and line.echoMode() == QLineEdit.Password
    heard = []
    box.submitted.connect(lambda: heard.append(1))
    box.multiline = True
    lines = view.widgets[box]
    assert isinstance(lines, QPlainTextEdit) and lines.text() == "abcd"
    lines.setText("a\nbcdef")
    assert box.text == "a\nbc"
    box.read_only = True
    assert lines.isReadOnly()
    button = Button("B", window, enabled=False, tooltip="hi", hover_color="#ff0000")
    assert not view.widgets[button].isEnabled() and view.widgets[button].toolTip() == "hi"
    assert ":hover" in view.widgets[button].styleSheet()
    label = Label("L", window, wrap=True, vertical_align="top", transparency=0.5)
    assert view.widgets[label].wordWrap() and view.widgets[label].graphicsEffect().opacity() == 0.5
    label.transparency = 0.0
    assert view.widgets[label].graphicsEffect() is None


def test_slider_steps_and_bars(screen):
    window, view = screen
    slider = Slider("S", window, minimum=0.0, maximum=10.0, step=2.5, value=0.0)
    heard = []
    slider.moved.connect(heard.append)
    knob = view.widgets[slider]
    knob.setValue(300)
    assert slider.value == 2.5 and knob.value() == 250 and heard == [2.5]
    knob.setValue(260)
    assert heard == [2.5] and knob.value() == 250
    slider.vertical = True
    assert knob.orientation() == Qt.Vertical
    bar = ProgressBar("P", window, minimum=50.0, maximum=100.0, value=75.0, show_text=False)
    assert view.widgets[bar].value() == 500 and not view.widgets[bar].isTextVisible()


def test_grid_layout_and_order(screen):
    window, view = screen
    frame = Frame("F", window, size=UDim2(0, 220, 0, 200))
    items = [Button(f"B{i}", frame, size=UDim2(0, 50, 0, 40)) for i in range(5)]
    layout = Layout("L", frame, direction="grid", columns=2, padding=10)
    places = [view.widgets[i].geometry().getRect() for i in items]
    assert places[:3] == [(10, 10, 95, 40), (115, 10, 95, 40), (10, 60, 95, 40)]
    layout.direction, layout.align = "vertical", "end"
    for extra in items[3:]:
        extra.destroy()
    assert view.widgets[items[2]].geometry().bottom() == 189
    low, high = Frame("Low", window, z_index=2), Frame("High", window, z_index=1)
    order = view.widgets[window].children()
    assert order.index(view.widgets[low]) > order.index(view.widgets[high])


def test_window_settings(app):
    game = Game()
    window = Window("W", game.gui, width=300, height=200, resizable=False, background="#102030")
    view = GuiView(game)
    view.show()
    shown = view.widgets[window]
    assert shown.minimumWidth() == shown.maximumWidth() == 300
    window.width = 350
    assert shown.width() == 350
    window.resizable = True
    assert shown.maximumWidth() > 5000
    assert shown.grab().toImage().pixelColor(5, 5) == QColor("#102030")
    window.fullscreen = True
    assert shown.isFullScreen()
    view.close()


# -- the editor ------------------------------------------------------------
@pytest.fixture
def editor(app, tmp_path):
    from PySide6.QtCore import QSettings
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_3d_project()
    editor.resize(1300, 850)
    editor.show()
    QApplication.processEvents()
    yield editor
    editor.saved_state = editor.history.state
    editor.close()


def drag(view, start, end):
    for kind, point, held in ((QEvent.MouseButtonPress, start, Qt.LeftButton),
                              (QEvent.MouseMove, end, Qt.LeftButton),
                              (QEvent.MouseButtonRelease, end, Qt.NoButton)):
        QApplication.sendEvent(view, QMouseEvent(kind, QPointF(*point), view.mapToGlobal(
            QPointF(*point)), Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton, held,
            Qt.NoModifier))


def turn(editor, joint):
    """Turn a joint with the ring about Y."""
    view = editor.view3d
    editor.select(joint)
    QApplication.processEvents()
    view.set_mode("rotation")
    _, _, ring = handle = next(h for h in view.handles() if h[0] == 1)
    nearest = [p for p in ring if (view.handle_at(QPointF(*p)) or [0])[0] == handle[0]][0]
    drag(view, nearest, ring[(ring.index(nearest) + 12) % 48])


def test_everything_goes_in_storage(editor):
    storage = editor.game.storage
    for kind in model.INSERTABLE:
        editor.select(storage)
        made = editor.insert(kind)
        assert made is not None and made.parent is storage, kind
        assert model.can_parent(kind, storage)
    for shown in storage.children:
        editor.select(shown)
        QApplication.processEvents()


@pytest.mark.parametrize("kind", (Spring, Hinge, Weld))
def test_joints_turn_and_move(editor, kind):
    world = editor.game.workspace
    part = Part("P", world, position=Vector3(0, 0, 8), size=Vector3(2, 2, 2))
    other = Part("O", world, position=Vector3(5, 0, 8), size=Vector3(2, 2, 2))
    joint = kind("J", part, other=other, offset=Vector3(1, 0, 0))
    editor.view3d.focus = Vector3(0, 0, 8)
    here, there = anchors(joint)
    turn(editor, joint)
    assert anchors(joint)[0] == pytest.approx(here, abs=0.01), "it turns about the spot it holds"
    if kind is Spring:
        after = anchors(joint)[1]
        assert math.dist(after, there) > 0.5
        assert math.dist(after, here) == pytest.approx(math.dist(there, here), abs=0.01)
        far = editor.view3d.far_dot()[1]
        drag(editor.view3d, far, (far[0] + 40, far[1] - 30))
        assert math.dist(anchors(joint)[1], after) > 0.5
        editor.history.undo()
        assert anchors(joint)[1] == pytest.approx(after, abs=0.01)
    elif kind is Hinge:
        assert abs(joint.axis.z) < 0.99
        assert math.hypot(*joint.axis) == pytest.approx(1, abs=0.01)
    else:
        assert part.rotation != Vector3()
    editor.history.undo()
    assert part.rotation == Vector3() and anchors(joint)[1] == pytest.approx(there, abs=0.01)
    editor.view3d.set_mode("position")
    _, _, (start, end) = editor.view3d.handles()[-1]
    drag(editor.view3d, end, (end[0] + (end[0] - start[0]), end[1] + (end[1] - start[1])))
    assert joint.offset != Vector3(1, 0, 0) and part.position == Vector3(0, 0, 8)


def test_edits_do_not_pile_up_renderers(editor):
    editor.refresh()
    first = editor.viewport.view._renderer
    for _ in range(3):
        editor.insert(Part)
        editor.refresh()
    assert first is not None and editor.viewport.view._renderer is first


def test_settings_that_do_nothing_are_hidden(editor):
    lamp = PointLight("L", editor.game.workspace)
    editor.select(lamp)
    QApplication.processEvents()
    fields = editor.properties.fields
    assert {"brightness", "range", "angle", "shadows", "enabled", "rotation"} <= set(fields)
    assert "visible" not in fields
    for kind in model.INSERTABLE:
        node = kind("X")
        assert idle(node, "3d") <= set(node.properties()) | {"gravity"}, kind


def test_controller_extras():
    from pyengine.runtime.controls import drive
    from pyengine.runtime.input import Input
    game, keys = Game(), Input()
    body = Part("P", game.workspace, position=Vector3(0, 0, 50))
    steering = Controller("C", body, extra_jumps=1, run_speed=40.0, heal_rate=60.0, health=50.0,
                          acceleration=1000.0)
    drive(game, keys)
    assert steering.health == pytest.approx(51)
    body._grounded = True
    drive(game, keys)
    body._grounded = False
    keys.press("Space")
    drive(game, keys)
    assert body.velocity.z == steering.jump_power, "a jump in the air"
    keys.release("Space")
    drive(game, keys)
    body.velocity = Vector3()
    keys.press("Space")
    drive(game, keys)
    assert body.velocity.z == 0, "only one"
    keys.press("Shift")
    keys.press("W")
    for _ in range(10):
        drive(game, keys)
    assert math.hypot(body.velocity.x, body.velocity.y) == pytest.approx(40)
