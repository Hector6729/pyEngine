import json
import os
import struct
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Button, Color, Game, MeshPart, Script, Sound, Sprite,  # noqa: E402
                           TileMap, TileType, UDim2, Vector2, Vector3, load_project,
                           save_project)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.editor.ready import TEMPLATES  # noqa: E402
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.gltf import load_mesh  # noqa: E402
from pyengine.runtime.math3d import View  # noqa: E402
from pyengine.runtime.physics2d import Physics2D  # noqa: E402
from pyengine.runtime.render2d import Renderer2D  # noqa: E402
from pyengine.runtime.render3d import Renderer3D  # noqa: E402
from pyengine.runtime.scripting import Runtime  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def editor(tmp_path):
    app()
    window = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    window.show()
    app().processEvents()
    yield window
    window.stop()
    window.saved_state = window.history.state
    window.close()


def tile_world():
    game = Game()
    tiles = TileMap("map", game.workspace, position=Vector2(-50, 0), tile_size=20,
                    tiles="ggggg\nddddd")
    TileType("Grass", tiles, symbol="g", color=Color(0, 255, 0))
    TileType("Water", tiles, symbol="d", color=Color(0, 0, 255), solid=False)
    return game, tiles


def test_tiles_collide_draw_and_edit():
    app()
    game, tiles = tile_world()
    box = Sprite("box", game.workspace, position=Vector2(0, 40), size=Vector2(10, 10),
                 physics="dynamic")
    physics, hits = Physics2D(game), []
    tiles.touched.connect(hits.append)
    for _ in range(60):
        physics.step()
    assert box.position.y == pytest.approx(5, abs=1) and box.grounded and hits == [box]
    box.visible = False
    image = Renderer2D().render(game.workspace, 200, 200, Vector2(), 1.0)
    assert image.pixelColor(100, 110).name() == "#00ff00"
    assert image.pixelColor(100, 130).name() == "#0000ff"
    tiles.tiles = tiles.with_tile(2, 0, ".")
    tiles.tiles = tiles.with_tile(3, 3, "g")
    assert tiles.tiles.split("\n") == ["gg.gg", "ddddd", "", "...g"]
    for _ in range(60):
        physics.step()
    assert box.position.y < 0


def test_painting_tiles_in_the_editor_is_one_undo_step(editor):
    editor.new_2d_project()
    tiles = editor.insert(TileMap)
    app().processEvents()
    view = editor.world
    assert tiles.tiles == "####" and len(tiles.tile_types()) == 1

    def cell(column):
        return view.to_screen(Vector2(tiles.position.x + (column + 0.5) * 32,
                                      tiles.position.y - 48)).toPoint()

    QTest.mousePress(view, Qt.LeftButton, pos=cell(0))
    QTest.mouseMove(view, cell(1))
    assert tiles.tiles == "####\n##", "painted while the mouse is still down"
    QTest.mouseRelease(view, Qt.LeftButton, pos=cell(1))
    editor.undo()
    assert tiles.tiles == "####"


def test_gui_drag_shows_the_new_size_before_release(editor):
    button = editor.insert(Button)
    app().processEvents()
    overlay = editor.viewport.overlay
    corner = editor.viewport.rect_of(button).bottomRight()
    QTest.mousePress(overlay, Qt.LeftButton, pos=corner)
    QTest.mouseMove(overlay, corner + QPoint(60, 20))
    widget = editor.viewport.view.widgets[button]
    assert (widget.width(), widget.height()) == (160, 50)
    assert editor.properties.fields["size"].text() == "0, 160, 0, 50"
    QTest.mouseRelease(overlay, Qt.LeftButton, pos=corner + QPoint(60, 20))
    editor.undo()
    assert button.size == UDim2(0, 100, 0, 30)


def test_3d_modes_have_different_handles_and_escape_cancels(editor):
    editor.new_3d_project()
    player = editor.game.workspace.find("Player")
    editor.select(player)
    app().processEvents()
    view = editor.world
    shapes = {}
    for mode in ("position", "size", "rotation"):
        view.set_mode(mode)
        shapes[mode] = view.handles()
        assert view.buttons[mode].isChecked()
    assert [len(h[2]) for h in shapes["position"]] == [2] * len(shapes["position"])
    assert {h[1] for h in shapes["size"]} == {1, -1}
    assert all(len(h[2]) == 49 for h in shapes["rotation"])
    view.set_mode("size")
    grab = QPointF(*next(h for h in view.handles() if h[:2] == (2, 1))[2][1]).toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=grab)
    QTest.mouseMove(view, grab + QPoint(0, -80))
    assert player.size.z > 4 and player.position.z > 2
    assert player.position.z - player.size.z / 2 == pytest.approx(0), "bottom face stays"
    QTest.keyClick(view, Qt.Key_Escape)
    assert player.size == Vector3(2, 2, 4) and player.position == Vector3(0, 0, 2)
    assert not editor.dirty


def triangle_glb(path):
    points = struct.pack("<9f", 0, 0, 0, 4, 0, 0, 0, 2, 0)
    document = json.dumps({
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteLength": len(points)}],
        "buffers": [{"byteLength": len(points)}]}).encode()
    document += b" " * (-len(document) % 4)
    body = (struct.pack("<II", len(document), 0x4E4F534A) + document
            + struct.pack("<II", len(points), 0x004E4942) + points)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body)


def test_models_load_and_bad_ones_show_a_box(tmp_path):
    app()
    assets = tmp_path / "assets"
    assets.mkdir()
    triangle_glb(assets / "t.glb")
    ((data, colour, picture),), size = load_mesh(assets, "t.glb")
    assert len(data) == 24 and min(data[0::8]) == -0.5 and max(data[0::8]) == 0.5
    assert size == (4, 1, 2) and picture is None
    triangle_glb(tmp_path / "outside.glb")
    with pytest.raises(ValueError):
        load_mesh(assets, "../outside.glb")
    game, errors = Game(), []
    game.lighting.sky = Color(0, 0, 0)
    MeshPart(parent=game.workspace, mesh="missing.glb", size=Vector3(2, 2, 2))
    renderer = Renderer3D(assets, errors.append)
    view = View((0, 0, 0), 6, 0, 0, 70, 60, 60)
    for _ in range(2):
        image = renderer.render(game, view)
    assert image.pixelColor(30, 30).name() != "#000000" and len(errors) == 1


def timed(source):
    game, timers, output = Game(), [], []
    Script("s", game.scripts, source=source)
    runtime = Runtime(game, lambda seconds, fn: timers.append(fn), output.append)
    runtime.start()

    def frames(count):
        for _ in range(count):
            if timers:
                timers.pop(0)()

    return game, runtime, output, frames


def test_tween_moves_smoothly_and_can_be_awaited():
    game, runtime, output, frames = timed(
        "await tween(game.lighting, 0.5, 'linear', ambient=Color(200, 0, 0))\nprint('done')")
    game.lighting.ambient = Color(100, 105, 120)
    frames(15)
    assert 100 < game.lighting.ambient.r < 200 and output == []
    frames(20)
    assert game.lighting.ambient == Color(200, 0, 0) and output == ["done"]
    assert runtime.tweens == []
    with pytest.raises(ValueError):
        runtime.tween(game.lighting, 1, nothing=1)
    runtime.stop()


def test_sound_without_a_file_reports_and_stop_releases_audio():
    app()
    game, output = Game(), []
    Sound("s", game.assets, file="nope.wav", autoplay=True)
    view, runtime = start(game, output.append)
    assert len(output) == 1 and "nope.wav" in output[0]
    runtime.stop()
    assert Sound.backend is None
    view.close()


@pytest.mark.parametrize("project", ["platformer", "obby"])
def test_example_sounds_and_models_load(project):
    app()
    game, kind = load_project(EXAMPLES / project)
    output = []
    view, runtime = start(game, output.append, EXAMPLES / project, run_loop=False, kind=kind)
    sounds = [n for n in game.assets.children if isinstance(n, Sound)]
    assert sounds
    for sound in sounds:
        sound.play()
    QTest.qWait(300)
    assert all(not player.error().value for player, _ in runtime.audio.players.values())
    output[:] = [line for line in output if not line.startswith("No audio device")]
    for _ in range(90):
        runtime.loop.step()
    view.widgets[game.gui.children[0]].grab()
    assert output == []
    runtime.stop()
    view.close()


@pytest.mark.parametrize("name", list(TEMPLATES))
def test_templates_insert_and_run(editor, name, tmp_path):
    kind = TEMPLATES[name][1]
    (editor.new_3d_project if kind == "3d" else editor.new_2d_project)()
    node = editor.insert_template(name)
    kind = "2d" if kind == "game" else kind
    save_project(editor.game, tmp_path / "p", kind)
    game, _ = load_project(tmp_path / "p")
    output = []
    view, runtime = start(game, output.append, tmp_path / "p", run_loop=False, kind=kind)
    copy = game.workspace.find(node.name) or game.gui.children[0].find(node.name)
    def place():
        return copy.position, getattr(copy, "rotation", None)

    before = place()
    for _ in range(30):
        runtime.loop.step()
    assert output == (["Ouch!"] if "Lava" in name else []), "it lands on the player"
    if name in ("Spinning coin (3D)", "Moving platform (3D)", "Enemy (2D)"):
        assert place() != before
    runtime.stop()
    view.close()


def test_scripts_stop_when_their_object_is_destroyed():
    game, timers, output = Game(), [], []
    holder = Sprite("s", game.workspace)
    Script("run", holder, source=(
        "game.workspace.heartbeat.connect(lambda dt: print('beat'))\n"
        "while True:\n    await wait(1)\n    print('tick')\n"))
    runtime = Runtime(game, lambda seconds, fn: timers.append(fn), output.append)
    runtime.start()
    holder.destroy()
    game.workspace.heartbeat.fire(0.1)
    timers.pop()()
    assert output == [] and timers == [] and not runtime._tasks
    runtime.stop()
