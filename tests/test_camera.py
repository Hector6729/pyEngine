"""The game camera comes closer instead of going behind walls."""

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import Camera3D, Character, Game, Part, Terrain, Vector3
from pyengine.runtime.render3d import Renderer3D
from pyengine.runtime.world_qt import World3DWidget


@pytest.fixture
def scene():
    QApplication.instance() or QApplication([])
    game = Game()
    who = Character("Player", game.workspace, position=Vector3(0, 0, 2))
    camera = Camera3D("Camera", game.workspace, target=who, distance=20.0, pitch=0.0)
    world = World3DWidget(game, Renderer3D())
    world.resize(200, 120)
    return game, who, camera, world


def wall(game, y, **settings):
    return Part("Wall", game.workspace, **{"position": Vector3(0, y, 5), "size": Vector3(30, 1, 30),
                                           "anchored": True, **settings})


def test_it_stays_in_front_of_a_wall(scene):
    game, who, camera, world = scene
    assert world.view().distance == 20
    made = wall(game, -8)
    assert world.view().distance == pytest.approx(7)  # its face is at 7.5
    assert world.view().hidden is None and camera.distance == 20, "the setting is left alone"
    camera.avoid_walls = False
    assert world.view().distance == 20
    camera.avoid_walls = True
    made.position = Vector3(0, 8, 5)
    assert world.view().distance == 20, "walls on the far side do not matter"


@pytest.mark.parametrize("settings", [{"anchored": False}, {"can_collide": False},
                                      {"visible": False}, {"transparency": 0.5}])
def test_loose_and_see_through_things_do_not_count(scene, settings):
    game, _, _, world = scene
    wall(game, -8, **settings)
    assert world.view().distance == 20


def test_very_close_the_player_is_not_drawn(scene):
    game, who, _, world = scene
    wall(game, -2.6, size=Vector3(30, 1, 30))
    view = world.view()
    assert view.distance == pytest.approx(1.6) and view.hidden is who
    shown = world.renderer.render(game, view).copy()
    who.visible = False
    assert world.renderer.render(game, view) == shown


def test_it_stays_above_the_ground(scene):
    game, _, camera, world = scene
    camera.pitch = -10.0
    land = Terrain("Land", game.workspace)
    assert world.view().distance < 13
    assert world.view().eye[2] > land.position.z


def test_a_static_camera_stays_where_it_is_put(scene):
    from pyengine.core import StaticCamera
    game, who, follow, world = scene
    still = StaticCamera("Corner", game.workspace, position=Vector3(0, -30, 10))
    assert world.view().distance == 20, "the first camera is used until one is chosen"
    game.workspace.camera = still
    who.position = Vector3(50, 50, 2)
    view = world.view()
    assert view.eye == (0, -30, 10) and view.forward == pytest.approx((0, 1, 0))
    still.rotation = Vector3(0, 0, 90)  # as a Part turns: to the left
    assert world.view().forward == pytest.approx((-1, 0, 0))
    still.rotation = Vector3(0, 90, 0)  # rolled on its side
    assert world.view().up == pytest.approx((1, 0, 0))
    still.look_at(who)
    view = world.view()
    assert view.project(tuple(who.position)) == pytest.approx((100, 60))
    still.look_at(Vector3(0, -30, 0))  # straight down
    assert world.view().forward == pytest.approx((0, 0, -1))
    still.destroy()
    assert world.view().distance == 20, "back to the other one"


def test_walking_goes_away_from_a_static_camera():
    from pyengine.core import StaticCamera
    from pyengine.runtime.cameras import heading
    camera = StaticCamera(position=Vector3(0, 0, 9), rotation=Vector3(-30, 0, 40))
    assert heading(camera) == pytest.approx(40) and heading(None) == 0
    assert heading(Camera3D(yaw=15.0)) == 15


def test_the_editor_puts_and_uses_a_static_camera(tmp_path):
    from PySide6.QtCore import QSettings
    from pyengine.core import StaticCamera
    from pyengine.editor.main_window import Editor
    app = QApplication.instance() or QApplication([])
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_3d_project()
    world, workspace = editor.view3d, editor.game.workspace
    camera = editor.insert(StaticCamera)
    app.processEvents()
    assert workspace.camera is camera
    eye = world.camera()
    assert tuple(camera.position) == pytest.approx(eye.eye, abs=0.01)
    world.yaw, world.pitch = 200.0, 10.0
    editor.look_through(camera)
    assert world.camera().eye == pytest.approx(eye.eye, abs=0.1)
    assert world.camera().forward == pytest.approx(eye.forward, abs=0.01)
    world.yaw += 90
    world.set_mode("rotation")
    assert len(world.handles()) == 3, "it turns like a Part"
    editor.undo()
    assert workspace.camera is None and camera not in workspace.children
    editor.close()
