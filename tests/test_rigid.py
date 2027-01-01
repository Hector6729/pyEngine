import math
import time

import pytest

from pyengine.core import (BallSocket, Game, Hinge, Part, Rod, Rope, Spring, Vector3, Weld)
from pyengine.runtime.math3d import rotation_axes
from pyengine.runtime.physics3d import Physics3D
from pyengine.runtime.rigid import RigidWorld, anchors, euler


def world(floor=True):
    game = Game()
    if floor:
        Part("floor", game.workspace, position=Vector3(0, 0, -1), size=Vector3(60, 60, 2),
             anchored=True)
    return game


def run(game, seconds, each=None):
    rigid, boxes = RigidWorld(game), Physics3D(game)
    for _ in range(int(seconds * 60)):
        rigid.step()
        boxes.step()
        if each:
            each()
    return rigid


def box(game, name="b", at=(0, 0, 5), size=(2, 2, 2), **more):
    more.setdefault("tumbles", True)
    return Part(name, game.workspace, position=Vector3(*at), size=Vector3(*size), **more)


def up(part):
    """How upright the nearest face is: 1 means flat."""
    return max(abs(a[2]) for a in rotation_axes(part.rotation))


@pytest.mark.parametrize("angles", [(0, 0, 0), (30, 40, 50), (-80, 170, -20), (90, 30, 0)])
def test_angles_survive_the_round_trip(angles):
    before = rotation_axes(angles)
    after = rotation_axes(tuple(euler(before)))
    assert all(math.dist(a, b) < 1e-6 for a, b in zip(before, after))


def test_a_tipped_box_topples_flat_and_comes_to_rest():
    game = world()
    part = box(game, rotation=Vector3(0, -35, 20))
    run(game, 5)
    assert up(part) > 0.999 and part.position.z == pytest.approx(1, abs=0.05)
    assert part.velocity.length < 0.1 and part.angular_velocity.length < 3


def test_a_stack_stays_standing():
    game = world()
    stack = [box(game, f"b{i}", at=(0, 0, 1 + i * 2.0)) for i in range(5)]
    run(game, 5)
    for i, part in enumerate(stack):
        assert math.dist(tuple(part.position), (0, 0, 1 + i * 2)) < 0.2, (i, part.position)


def test_a_box_over_an_edge_falls_off_and_one_well_on_stays():
    game = world()
    box(game, "table", at=(0, 0, 3), size=(6, 6, 1), tumbles=False, anchored=True)
    safe = box(game, "safe", at=(1, 0, 4.5))
    over = box(game, "over", at=(3.6, 0, 4.5))
    run(game, 4)
    assert safe.position.z == pytest.approx(4.5, abs=0.05) and over.position.z < 2


def test_spheres_roll_and_bounce():
    game = world()
    ball = box(game, "ball", at=(0, 0, 8), shape="sphere", bounce=0.8)
    heights = []
    run(game, 3, lambda: heights.append(ball.position.z))
    first = next(i for i, h in enumerate(heights) if h < 1.1)
    assert max(heights[first:]) > 3 and min(heights) > 0.7


def test_a_fast_character_shoves_a_crate_and_is_not_passed_through():
    game = world()
    crate = box(game, "crate", at=(4, 0, 1))
    walker = box(game, "walker", at=(0, 0, 1), tumbles=False)

    def walk():
        walker.velocity = Vector3(8, 0, walker.velocity.z)

    run(game, 1.5, walk)
    assert crate.position.x > 6 and walker.position.x < crate.position.x


def test_hinge_swings_and_its_motor_turns():
    game = world(floor=False)
    arm = box(game, "arm", at=(2, 0, 10), size=(4, 0.5, 0.5), tumbles=False)
    Hinge(parent=arm, offset=Vector3(-2, 0, 0), axis=Vector3(0, -1, 0))
    lows = []
    run(game, 1.5, lambda: lows.append(arm.position.z))
    held = anchors(arm.children[0])
    assert math.dist(*held) < 0.15 and min(lows) < 8.5 and abs(arm.position.y) < 0.05
    game = world(floor=False)
    game.workspace.gravity_3d = Vector3()
    wheel = box(game, "wheel", at=(0, 0, 5), size=(4, 4, 1), tumbles=False)
    Hinge(parent=wheel, motor_speed=90.0)
    run(game, 2)
    assert wheel.angular_velocity.z == pytest.approx(90, abs=2)
    assert math.dist(tuple(wheel.position), (0, 0, 5)) < 0.01


def test_rope_rod_spring_ball_and_weld():
    game = world(floor=False)
    hook = box(game, "hook", at=(0, 0, 10), size=(1, 1, 1), anchored=True)
    roped = box(game, "roped", at=(2, 0, 10), size=(1, 1, 1))
    Rope(parent=roped, other=hook, length=6.0)  # slack at first
    gaps = []
    run(game, 4, lambda: gaps.append(roped.position.distance(hook.position)))
    assert gaps[0] < 2.1 and max(gaps) == pytest.approx(6, abs=0.3) and gaps[-1] > 5.5

    game = world(floor=False)
    post = box(game, "post", at=(0, 0, 10), size=(1, 1, 1), anchored=True)
    bob = box(game, "bob", at=(5, 0, 10), size=(1, 1, 1))
    Rod(parent=bob, other=post)
    gaps = []
    run(game, 2, lambda: gaps.append(bob.position.distance(post.position)))
    assert max(abs(g - 5) for g in gaps) < 0.25 and bob.position.z < 10

    game = world(floor=False)
    hung = box(game, "hung", at=(0, 0, 0), size=(1, 1, 1), tumbles=False)
    Spring(parent=hung, length=4.0, stiffness=50.0, damping=8.0)
    run(game, 6)
    rest = hung.mass * game.workspace.gravity_3d.z / 50.0  # where the spring holds its weight
    assert hung.position.z == pytest.approx(rest, abs=0.1) and hung.velocity.length < 0.1

    game = world(floor=False)
    base = box(game, "base", at=(0, 0, 10), anchored=True)
    stuck = box(game, "stuck", at=(3, 0, 10))
    Weld(parent=stuck, other=base)
    run(game, 3)
    assert math.dist(tuple(stuck.position), (3, 0, 10)) < 0.15
    assert max(abs(c) for c in stuck.rotation) < 3

    game = world(floor=False)
    ball = box(game, "ball", at=(2, 0, 10), size=(1, 1, 1))
    BallSocket(parent=ball, offset=Vector3(-2, 0, 0))
    run(game, 1)
    assert math.dist(*anchors(ball.children[0])) < 0.15


def test_parts_that_do_not_tumble_behave_as_before():
    game = world()
    part = box(game, tumbles=False, rotation=Vector3(0, -30, 0))
    run(game, 2)
    assert tuple(part.rotation) == (0, -30, 0) and part.position.z == pytest.approx(1, abs=0.01)


def test_speed_with_many_boxes():
    game = world()
    for i in range(60):
        box(game, f"b{i}", at=((i % 6) * 2.5, 0, 1 + (i // 6) * 2.1))
    rigid = RigidWorld(game)
    start = time.perf_counter()
    for _ in range(60):
        rigid.step()
    print(f"\n60 stacked boxes: {(time.perf_counter() - start) / 60 * 1000:.1f} ms a step")


def test_joints_in_the_editor_saving_and_drawing(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QComboBox
    from pyengine.core import load_project, save_project
    from pyengine.editor.main_window import Editor
    from pyengine.runtime.math3d import View
    from pyengine.runtime.render3d import Renderer3D

    app = QApplication.instance() or QApplication([])
    editor = Editor()
    editor.new_3d_project()
    post, door = editor.insert(Part), editor.insert(Part)
    editor.selected = door
    rope = editor.insert(Rope)
    assert rope.parent is door
    editor.refresh()
    pickers = [w for w in editor.properties.findChildren(QComboBox)
               if post.name in [w.itemText(i) for i in range(w.count())]]
    assert pickers, "the other end can be picked from a list of Parts"
    pickers[-1].activated.emit([pickers[-1].itemText(i)
                                for i in range(pickers[-1].count())].index(post.name))
    assert rope.other is post
    post.position, door.position = Vector3(-4, 0, 30), Vector3(4, 0, 30)
    door.tumbles, door.friction = True, 0.9
    save_project(editor.game, tmp_path, "3d")
    loaded, _ = load_project(tmp_path)
    twin = loaded.workspace.find(door.name)
    assert twin.tumbles and twin.friction == 0.9
    assert twin.children[0].other is loaded.workspace.find(post.name)

    view = View((0, 0, 30), 16, 0, 0, 70, 200, 200)
    x, y = view.project((0, 0, 30))  # the empty middle, between the two parts
    renderer = Renderer3D()
    with_rope = renderer.render(editor.game, view).pixelColor(round(x), round(y))
    rope.visible = False
    assert renderer.render(editor.game, view).pixelColor(round(x), round(y)) != with_rope
    editor.saved_state = editor.history.state
    editor.close()


def test_hinge_limits_hold_against_gravity_and_a_motor():
    for drop in (False, True):
        game = world(floor=False)
        arm = box(game, "arm", at=(2, 0, 10), size=(4, 0.5, 0.5), tumbles=False)
        hinge = Hinge(parent=arm, offset=Vector3(-2, 0, 0), axis=Vector3(0, -1, 0),
                      lowest_angle=-30.0, highest_angle=45.0, motor_speed=0.0 if drop else 120.0)
        angles = []
        run(game, 2, lambda: angles.append(hinge.angle))
        assert min(angles) > -31 and max(angles) < 46
        assert angles[-1] == pytest.approx(-30 if drop else 45, abs=1)


def test_hinge_angle_counts_whole_turns():
    game = world(floor=False)
    game.workspace.gravity_3d = Vector3()
    wheel = box(game, "wheel", at=(0, 0, 5), size=(4, 4, 1), tumbles=False)
    hinge = Hinge(parent=wheel, motor_speed=360.0)
    run(game, 2)
    assert hinge.angle == pytest.approx(720, abs=15)
