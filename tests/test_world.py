import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Controller, Game, Model, Part, Script, SpawnPoint, Vector3,  # noqa: E402
                           Window, load_project, save_project)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.pathfinding import find_path  # noqa: E402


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


def ground(game, size=80):
    Part("floor", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(size, size, 1),
         anchored=True)


def test_a_model_moves_as_one_and_survives_saving(tmp_path):
    game = Game()
    house = Model("house", game.workspace)
    Part("a", house, position=Vector3(0, 0, 0))
    Part("b", house, position=Vector3(4, 0, 2))
    assert house.position == Vector3(2, 0, 1)
    house.move_to(Vector3(10, 0, 1))
    assert house.find("a").position == Vector3(8, 0, 0)
    save_project(game, tmp_path, "3d")
    loaded, _ = load_project(tmp_path)
    assert isinstance(loaded.workspace.find("house"), Model)


def test_path_goes_round_a_wall_and_a_character_walks_it():
    game = Game()
    ground(game)
    Part("wall", game.workspace, position=Vector3(5, 0, 2), size=Vector3(1, 10, 4), anchored=True)
    npc = Part("npc", game.workspace, position=Vector3(0, 0, 1), size=Vector3(1, 1, 2))
    Controller(parent=npc, player=False, walk_speed=10.0)
    path = find_path(game.workspace, npc.position, Vector3(10, 0, 1))
    assert path[-1] == Vector3(10, 0, 1) and max(abs(p.y) for p in path) > 5.5
    view, runtime, output = play(game, '''
npc = game.workspace.find("npc")
legs = npc.find("Controller")
legs.arrived.connect(lambda: print("arrived"))
legs.follow(find_path(npc.position, Vector3(10, 0, 1)))
''')
    runtime.input.press("A")  # the keyboard does not steer a non-player
    for _ in range(300):
        runtime.loop.step()
    assert output == ["arrived"], output
    assert abs(npc.position.x - 10) < 0.6 and abs(npc.position.y) < 0.6
    runtime.stop()
    view.close()


def test_no_way_in_gives_an_empty_path():
    game = Game()
    for x, z, w, d in ((0, 4, 9, 1), (0, -4, 9, 1), (4, 0, 1, 9), (-4, 0, 1, 9)):
        Part(parent=game.workspace, position=Vector3(x, -z, 1), size=Vector3(w, d, 4))
    assert find_path(game.workspace, Vector3(0, 0, 1), Vector3(10, 0, 1), margin=10) == []


def test_falling_off_brings_a_character_back():
    game = Game()
    game.workspace.fall_height = -20.0
    body = Part("p", game.workspace, position=Vector3(50, 0, 5), size=Vector3(2, 2, 4))
    Controller(parent=body)
    SpawnPoint(parent=game.workspace, position=Vector3(0, 0, 0))
    view, runtime, output = play(game, '''
game.workspace.find("p").find("Controller").respawned.connect(lambda: print("back"))
''')
    for _ in range(240):
        runtime.loop.step()
    assert output == ["back"]
    assert abs(body.position.x) < 0.01 and abs(body.position.z - 2.5) < 0.2, body.position
    runtime.stop()
    view.close()


def test_group_and_ungroup_in_the_editor():
    app()
    editor = Editor()
    editor.new_3d_project()
    a, b = editor.insert(Part), editor.insert(Part)
    editor.select_many([a, b], b)
    model = editor.group(editor.selected)
    assert a.parent is model and b.parent is model
    editor.undo()
    assert a.parent is editor.game.workspace and model.parent is None
    editor.redo()
    editor.ungroup(model)
    assert a.parent is editor.game.workspace and model.parent is None
    editor.saved_state = editor.history.state
    editor.close()
