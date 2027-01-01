"""Bringing in models with pictures, and files dropped on the window."""

import base64
import json
import struct

import pytest
from PySide6.QtCore import QBuffer, QMimeData, QPoint, QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage
from PySide6.QtWidgets import QApplication

from pyengine.core import Color, Game, MeshPart, Part, Sound, Vector3
from pyengine.editor.main_window import Editor
from pyengine.runtime.gltf import companions, load_mesh
from pyengine.runtime.math3d import View
from pyengine.runtime.render3d import Renderer3D


def png(left="#ff0000", right="#0000ff"):
    image = QImage(8, 8, QImage.Format_RGBA8888)
    for x in range(8):
        for y in range(8):
            image.setPixelColor(x, y, QColor(left if x < 4 else right))
    store = QBuffer()
    store.open(QBuffer.WriteOnly)
    image.save(store, "PNG")
    return bytes(store.data())


def sheet(folder, name="sheet.gltf", picture=None, separate=False, normals=None, **material):
    """A 4 by 2 upright sheet facing the viewer, with the left half of a picture on its left."""
    points = struct.pack("<12f", -2, -1, 0, 2, -1, 0, 2, 1, 0, -2, 1, 0)
    spots = struct.pack("<8f", 0, 1, 1, 1, 1, 0, 0, 0)
    order = struct.pack("<6H", 0, 1, 2, 0, 2, 3)
    facing = struct.pack("<12f", *(normals or (0, 0, 1)) * 4)
    data = points + spots + order + facing
    wrap = "data:;base64,"
    document = {
        "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1, "NORMAL": 3},
                                    "indices": 2, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}, **material}],
        "textures": [{"source": 0}], "images": [{}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
            {"bufferView": 0, "byteOffset": 48, "componentType": 5126, "count": 4, "type": "VEC2"},
            {"bufferView": 0, "byteOffset": 80, "componentType": 5123, "count": 6,
             "type": "SCALAR"},
            {"bufferView": 0, "byteOffset": 92, "componentType": 5126, "count": 4,
             "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteLength": len(data)}],
        "buffers": [{"byteLength": len(data)}]}
    picture = picture or png()
    folder.mkdir(parents=True, exist_ok=True)
    if separate:
        (folder / "textures").mkdir(exist_ok=True)
        (folder / "my data.bin").write_bytes(data)
        (folder / "textures" / "skin.png").write_bytes(picture)
        document["buffers"][0]["uri"] = "my%20data.bin"
        document["images"][0]["uri"] = "textures/skin.png"
    else:
        document["buffers"][0]["uri"] = wrap + base64.b64encode(data).decode()
        document["images"][0]["uri"] = wrap + base64.b64encode(picture).decode()
    (folder / name).write_text(json.dumps(document))
    return folder / name


def look(assets, **settings):
    """The left, middle-right and background colours of a model seen from the front."""
    QApplication.instance() or QApplication([])
    game = Game()
    game.lighting.sky = Color(0, 255, 0)
    MeshPart(parent=game.workspace, size=Vector3(4, 0.1, 2), anchored=True, **settings)
    errors = []
    image = Renderer3D(assets, errors.append).render(game, View((0, 0, 0), 4, 0, 0, 70, 100, 100))
    assert errors == []
    return [image.pixelColor(x, 50) for x in (30, 70)] + [image.pixelColor(50, 5)]


@pytest.mark.parametrize("separate", [False, True])
def test_a_model_shows_its_own_picture(tmp_path, separate):
    sheet(tmp_path / "in a folder", separate=separate)
    left, right, _ = look(tmp_path, mesh="in a folder/sheet.gltf")
    assert left.red() > 120 > 60 > left.blue() and right.blue() > 120 > 60 > right.red()


def test_a_texture_replaces_the_models_picture(tmp_path):
    sheet(tmp_path)
    (tmp_path / "other.png").write_bytes(png("#ffff00", "#ffffff"))
    left, right, _ = look(tmp_path, mesh="sheet.gltf", texture="other.png")
    assert left.red() > 120 and left.green() > 120 and left.blue() < 60
    assert min(right.red(), right.green(), right.blue()) > 120


def test_see_through_parts_of_a_picture_are_cut_out_only_when_the_model_says_so(tmp_path):
    hole = png("#ff0000", "#000000ff")
    sheet(tmp_path, "whole.gltf", hole)
    sheet(tmp_path, "cut.gltf", hole, alphaMode="MASK")
    left, right, sky = look(tmp_path, mesh="cut.gltf")
    assert left.red() > 120 and right == sky and right.alpha() == 255
    left, right, sky = look(tmp_path, mesh="whole.gltf")
    assert right.blue() > 120 and right != sky and right.alpha() == 255


def test_normals_size_and_mirrored_nodes(tmp_path):
    path = sheet(tmp_path, normals=(0, 1, 0))
    ((data, _, picture),), size = load_mesh(tmp_path, "sheet.gltf")
    assert size == (4, 1, 2) and picture[1] is False
    assert len(data) == 6 * 8 and tuple(data[3:6]) == (0, 0, 1), "y up became z up"
    document = json.loads(path.read_text())
    del document["meshes"][0]["primitives"][0]["attributes"]["NORMAL"]
    for scale in ([1, 1, 1], [-1, 1, 1], [3, 1, 1]):
        document["nodes"][0]["scale"] = scale
        path.write_text(json.dumps(document))
        ((data, _, _),), _ = load_mesh(tmp_path, "sheet.gltf")
        assert tuple(data[3:6]) == pytest.approx((0, -1, 0)), "still faces the viewer"


def test_models_that_cannot_be_read_say_why(tmp_path):
    path = sheet(tmp_path)
    document = json.loads(path.read_text())
    document["extensionsRequired"] = ["KHR_draco_mesh_compression"]
    path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="KHR_draco_mesh_compression"):
        load_mesh(tmp_path, "sheet.gltf")


@pytest.fixture
def editor(tmp_path):
    QApplication.instance() or QApplication([])
    window = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    window.may_discard = lambda: True
    window.new_3d_project()
    assert window.save_to(tmp_path / "game")
    window.resize(1200, 800)
    window.show()
    window.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    yield window
    window.close()


def drop(editor, *files, at=QPoint(5, 5)):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(f)) for f in files])
    enter = QDragEnterEvent(at, Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    editor.dragEnterEvent(enter)
    if enter.isAccepted():
        editor.dropEvent(QDropEvent(at, Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    return enter.isAccepted()


def test_dropping_a_model_brings_its_files_and_keeps_its_proportions(editor, tmp_path):
    path = sheet(tmp_path / "download", separate=True)
    assert companions(path) == ["my data.bin", "textures/skin.png"]
    before = len(editor.game.workspace.children)
    assert drop(editor, path)
    part = editor.selected
    assert isinstance(part, MeshPart) and part.name == "sheet" and part.mesh == "sheet/sheet.gltf"
    assert (editor.assets / "sheet" / "textures" / "skin.png").exists()
    assert part.size.x == pytest.approx(2 * part.size.z) and part.size.y == part.size.x / 4
    base = editor.game.workspace.find("Baseplate")
    assert part.position.z - part.size.z / 2 == pytest.approx(
        base.position.z + base.size.z / 2, abs=0.01)
    editor.undo()
    assert len(editor.game.workspace.children) == before, "one step"
    other = sheet(tmp_path / "another", separate=True, normals=(1, 0, 0), alphaMode="BLEND")
    assert drop(editor, other)
    assert editor.selected.mesh == "sheet2/sheet.gltf", "the first model keeps its files"


def test_dropping_pictures_and_sounds(editor, tmp_path):
    (tmp_path / "wall.png").write_bytes(png())
    (tmp_path / "ding.wav").write_bytes(b"RIFF")
    (tmp_path / "notes.txt").write_text("no")
    assert not drop(editor, tmp_path / "notes.txt")
    box = Part("Box", editor.game.workspace, position=Vector3(0, 0, 8), size=Vector3(6, 6, 6),
               anchored=True)
    spot = editor.view3d.mapTo(editor, QPoint(*map(round, editor.view3d.camera().project(
        (0, 0, 8)))))
    assert drop(editor, tmp_path / "wall.png", at=spot)
    assert box.texture == "wall.png"
    assert drop(editor, tmp_path / "wall.png", tmp_path / "ding.wav")
    made = [n for n in editor.game.descendants() if n.name in ("wall", "ding")]
    assert {type(n) for n in made} == {Part, Sound}
    assert next(n for n in made if n.name == "ding").file == "ding.wav"
