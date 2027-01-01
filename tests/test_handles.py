import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import Part, Sprite, Vector2, Vector3  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.runtime.math3d import rotation_axes  # noqa: E402


@pytest.fixture
def make():
    app = QApplication.instance() or QApplication([])
    made = []

    def build(kind):
        editor = Editor()
        made.append(editor)
        getattr(editor, f"new_{kind}_project")()
        editor.set_snapping("Off")
        editor.resize(1200, 800)
        editor.show()
        app.processEvents()
        return editor

    yield build
    for editor in made:
        editor.saved_state = editor.history.state
        editor.close()


def drag(view, start, end, held=Qt.NoModifier):
    for kind, at, button, buttons in (
            (QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton),
            (QEvent.MouseMove, end, Qt.NoButton, Qt.LeftButton),
            (QEvent.MouseButtonRelease, end, Qt.LeftButton, Qt.NoButton)):
        QApplication.sendEvent(view, QMouseEvent(kind, at, view.mapToGlobal(at), button,
                                                 buttons, held))


def part_in_view(editor):
    part = editor.insert(Part)
    part.position, part.size = Vector3(0, 0, 6), Vector3(4, 4, 4)
    editor.view3d.selected = part
    return part


def pull(view, index, side=1, pixels=60, held=Qt.NoModifier):
    """Drag one straight handle outward along itself."""
    _, _, (start, end) = next(h for h in view.handles() if h[:2] == (index, side))
    length = math.dist(start, end)
    step = [(end[i] - start[i]) / length * pixels for i in range(2)]
    drag(view, QPointF(*end), QPointF(end[0] + step[0], end[1] + step[1]), held)


def test_shift_resizes_about_the_middle_and_one_undo_puts_it_back(make):
    editor = make("3d")
    view, part = editor.view3d, part_in_view(editor)
    view.set_mode("size")
    pull(view, 0)
    grown = part.size.x - 4
    assert grown > 0 and part.position.x == pytest.approx(grown / 2), "other face stays"
    editor.undo()
    pull(view, 0, held=Qt.ShiftModifier)
    assert part.position == Vector3(0, 0, 6) and part.size.x - 4 > grown * 1.5
    editor.undo()
    assert part.size == Vector3(4, 4, 4)


def test_local_axes_move_and_turn_the_part_its_own_way(make):
    editor = make("3d")
    view, part = editor.view3d, part_in_view(editor)
    part.rotation = Vector3(0, 0, 45)
    view.set_local(True)
    own_x = rotation_axes(part.rotation)[0]
    pull(view, 0)
    moved = tuple(a - b for a, b in zip(part.position, (0, 0, 6)))
    length = math.hypot(*moved)
    assert length > 0.5 and [c / length for c in moved] == pytest.approx(own_x, abs=1e-3)
    editor.undo()
    view.set_mode("rotation")
    ring = next(h for h in view.handles() if h[0] == 0)[2]
    drag(view, QPointF(*ring[17]), QPointF(*ring[23]))
    after = rotation_axes(part.rotation)
    assert math.dist(after[0], own_x) < 1e-3, "turned about its own x, so x did not move"
    assert math.dist(after[1], rotation_axes((0, 0, 45))[1]) > 0.1
    editor.undo()
    view.set_local(False)
    drag_ring = next(h for h in view.handles() if h[0] == 0)[2]
    drag(view, QPointF(*drag_ring[17]), QPointF(*drag_ring[23]))
    turned = rotation_axes(part.rotation)
    assert math.dist(turned[0], own_x) > 0.1 and turned[0][0] == pytest.approx(own_x[0], abs=1e-3)


def test_2d_axis_arrows_rotate_knob_and_shift(make):
    editor = make("2d")
    sprite = editor.insert(Sprite)
    sprite.position, sprite.size = Vector2(0, 0), Vector2(80, 40)
    view = editor.world
    view.selected, view.centre, view.zoom = sprite, Vector2(), 1.0

    start = view.gizmo()["x"].center()
    drag(view, start, start + QPointF(50, -30))
    assert sprite.position == Vector2(50, 0), "locked to X"
    start = view.gizmo()["y"].center()
    drag(view, start, start + QPointF(50, -30))
    assert sprite.position == Vector2(50, 30), "locked to Y"

    right = next(square for side, square in view.handles() if side == (1, 0)).center()
    drag(view, right, right + QPointF(20, 0), Qt.ShiftModifier)
    assert sprite.size == Vector2(120, 40) and sprite.position == Vector2(50, 30)

    middle = view.to_screen(sprite.position)
    knob = view.gizmo()["turn"].center()
    offset = knob - middle
    drag(view, knob, middle + QPointF(offset.y(), -offset.x()))  # a quarter turn left
    assert sprite.rotation == pytest.approx(90, abs=0.01)

    top = next(square for side, square in view.handles() if side == (1, 0)).center()
    assert top.y() < middle.y() - 50, "handles turn with the sprite"
    drag(view, top, top + QPointF(0, -10))
    assert sprite.size.x == pytest.approx(130) and sprite.position.y == pytest.approx(35)


def test_hinge_dot_follows_offset_and_part(make):
    from PySide6.QtGui import QColor
    from pyengine.core import Hinge

    editor = make("3d")
    view, part = editor.view3d, part_in_view(editor)
    assert view.joint_dots() == []
    editor.selected = part
    hinge = editor.insert(Hinge)
    view.selected = hinge
    editor.others = []

    def dot():
        ((joint, at, highlighted),) = view.joint_dots()
        assert joint is hinge and highlighted
        return at

    assert dot() == pytest.approx(view.camera().project(tuple(part.position)))
    editor.set_property(hinge, "offset", Vector3(-2, 0, 0))
    assert dot() == pytest.approx(view.camera().project((-2, 0, 6)))
    part.rotation = Vector3(0, 0, 180)
    assert dot() == pytest.approx(view.camera().project((2, 0, 6)))
    # Drawn on top, although the point is inside the part.
    part.rotation = Vector3()
    hinge.offset = Vector3()
    QApplication.processEvents()
    at = dot()
    image = view.grab().toImage()
    ratio = image.devicePixelRatio()
    assert image.pixelColor(round(at[0] * ratio), round(at[1] * ratio)) == QColor("#ff3df2")


def test_cameras_and_lights_have_markers_you_can_click(make):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from pyengine.core import Camera3D, PointLight
    from pyengine.runtime.math3d import View

    editor = make("3d")
    view = editor.view3d
    light = editor.insert(PointLight)
    light.position = Vector3(8, 0, 6)
    camera = editor.game.workspace.find("Camera")
    camera.target, camera.focus, camera.distance = None, Vector3(-6, 0, 2), 10.0
    editor.select(None)
    view.selected = None
    at = {node: point for node, point, _ in view.markers()}
    assert set(at) == {light, camera}
    eye = View(camera.focus, 10.0, camera.yaw, camera.pitch, camera.fov, 1, 1).eye
    assert at[camera] == pytest.approx(view.camera().project(eye))
    plain = view.grab().toImage()
    for node in (light, camera):
        QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(*(round(c) for c in at[node])))
        assert editor.selected is node
    assert view.grab().toImage() != plain


def click(view, at):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(round(at[0]), round(at[1])))


def test_3d_hidden_parts_terrain_prompts_and_idle_emitters_can_be_found(make):
    from pyengine.core import ParticleEmitter, ProximityPrompt, Terrain

    editor = make("3d")
    view, part = editor.view3d, part_in_view(editor)
    part.visible = False
    emitter = ParticleEmitter(parent=part, enabled=False)
    prompt = ProximityPrompt(parent=part)
    land = Terrain("land", editor.game.workspace, cells=8, cell_size=3.0, visible=False)
    editor.select(None)
    view.selected = None
    edges = dict(view.outlines())
    assert set(edges) == {part, land} and len(edges[part]) == 12
    a, b = edges[part][0]
    click(view, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    assert editor.selected is part
    for node in (emitter, prompt):
        at = next(p for n, p, _ in view.markers() if n is node)
        click(view, at)
        assert editor.selected is node
    assert not view.grab().isNull()
    emitter.enabled = True
    assert emitter not in [n for n, _, _ in view.markers()], "its particles show instead"


def test_2d_camera_hidden_sprites_and_prompts_can_be_found(make):
    from pyengine.core import Camera2D, ProximityPrompt

    editor = make("2d")
    view = editor.world
    view.resize(900, 700)
    for node in list(editor.game.workspace.children):
        node.destroy()
    camera = Camera2D("cam", editor.game.workspace, zoom=2.0)
    ghost = Sprite("ghost", editor.game.workspace, position=Vector2(60, 40),
                   size=Vector2(50, 50), transparency=1.0)
    prompt = ProximityPrompt(parent=ghost, distance=80.0)
    view.centre, view.zoom = Vector2(), 1.0
    editor.select(None)
    view.selected = None
    at = {node: point for node, point, _ in view.markers()}
    assert set(at) == {camera, prompt}
    click(view, view.to_screen(Vector2(60, 40)).toTuple())
    assert editor.selected is None, "the middle of a hidden sprite stays free"
    click(view, view.to_screen(Vector2(85, 40)).toTuple())
    assert editor.selected is ghost
    for node in (prompt, camera):
        click(view, at[node])
        assert editor.selected is node
    drag(view, QPointF(*at[camera]), QPointF(*at[camera]) + QPointF(30, -20))
    assert camera.position == Vector2(30, 20)
    editor.undo()
    assert camera.position == Vector2() and not view.grab().isNull()


def test_wasd_qe_fly_the_3d_view(make):
    from PySide6.QtTest import QTest

    view = make("3d").view3d
    view.yaw, view.pitch, view.focus = 0.0, 0.0, Vector3()  # looking along +y
    for key, axis, sign in ((Qt.Key_W, 1, 1), (Qt.Key_S, 1, -1), (Qt.Key_D, 0, 1),
                            (Qt.Key_A, 0, -1), (Qt.Key_E, 2, 1), (Qt.Key_Q, 2, -1)):
        view.focus = Vector3()
        QTest.keyPress(view, key)
        QTest.qWait(80)
        QTest.keyRelease(view, key)
        moved = tuple(view.focus)
        assert moved[axis] * sign > 0.5 and sum(map(abs, moved)) == pytest.approx(abs(moved[axis]))
        QTest.qWait(50)
        assert tuple(view.focus) == moved, "stops when the key is let go"


def test_hinge_dot_can_be_dragged_catches_on_edges_and_undoes(make):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from pyengine.core import Hinge

    editor = make("3d")
    view, part = editor.view3d, part_in_view(editor)  # 4 wide, at height 6
    view.yaw, view.pitch, view.focus = 0.0, 0.0, Vector3(0, 0, 6)  # facing the XZ side
    hinge = editor.insert(Hinge, part)
    editor.select(None)
    view.selected = None

    def pixel(x, z):
        return QPointF(*view.camera().project((x, 0, z)))

    QTest.mouseClick(view, Qt.LeftButton, pos=pixel(0, 6).toPoint())
    assert editor.selected is hinge and hinge.offset == Vector3(), "a click only selects"
    drag(view, pixel(0, 6), pixel(-1.9, 6))  # near the left face
    assert hinge.offset == Vector3(-2, 0, 0)
    editor.undo()
    assert hinge.offset == Vector3()
    drag(view, pixel(0, 6), pixel(1, 9))  # free, snapped to the grid, above the part
    assert hinge.offset.y == 0 and hinge.offset.x == 1 and hinge.offset.z == 3
    editor.undo()
    part.rotation = Vector3(0, 0, 180)  # offsets are in the part's own directions
    drag(view, pixel(0, 6), pixel(-2, 6))
    assert hinge.offset == Vector3(2, 0, 0)
    editor.undo()
    QTest.mousePress(view, Qt.LeftButton, pos=pixel(0, 6).toPoint())
    QTest.mouseMove(view, pixel(-2, 6).toPoint())
    QTest.keyClick(view, Qt.Key_Escape)
    assert hinge.offset == Vector3()
