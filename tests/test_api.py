import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Camera3D, CheckBox, ClickDetector, Color, Controller, Game,  # noqa: E402
                           NumberValue, Part, ProgressBar, Script, Slider, Sprite, Vector2,
                           Vector3, Window, load_project, save_project)
from pyengine.player.app import start  # noqa: E402
from pyengine.runtime.math3d import View  # noqa: E402
from pyengine.runtime.render3d import Renderer3D  # noqa: E402


def app():
    return QApplication.instance() or QApplication([])


def play(game, source="", kind="3d"):
    app()
    output = []
    if source:
        Script("s", game.scripts, source=source)
    view, runtime = start(game, output.append, run_loop=False, kind=kind)
    return view, runtime, output


def frames(runtime, count):
    for _ in range(count):
        runtime.loop.step()


def world_game():
    game = Game()
    window = Window("w", game.gui, width=400, height=300, show_world=True)
    return game, window


def test_vector_maths():
    a, b = Vector3(1, 0, 0), Vector3(0, 0, 1)
    assert a.cross(b) == Vector3(0, -1, 0) and a.dot(b) == 0
    assert Vector3(3, 0, 4).length == 5 and Vector3(3, 0, 4).normalized() == Vector3(0.6, 0, 0.8)
    assert Vector2().normalized() == Vector2() and a.lerp(b, 0.5) == Vector3(0.5, 0, 0.5)
    assert -a == Vector3(-1, 0, 0) and a.distance(b) == pytest.approx(2 ** 0.5)


def test_timers_rays_overlaps_tags_and_making_objects():
    game, _ = world_game()
    Part("wall", game.workspace, position=Vector3(10, 0, 0), size=Vector3(1, 4, 4),
         anchored=True, tags="solid, red")
    view, runtime, output = play(game, '''
hit = raycast(Vector3(), Vector3(5, 0, 0))
print(hit.part.name, hit.distance, hit.normal.x, hit.position.x)
print(raycast(Vector3(), Vector3(0, 0, 1)), raycast(Vector3(), Vector3(1, 0, 0), 2))
print(raycast(Vector3(), Vector3(1, 0, 0), ignore=[hit.part]))
print([p.name for p in overlap(Vector3(10, 0, 0), Vector3(1, 1, 1))], len(tagged("red")))
count = NumberValue("count", game.storage)
count.changed.connect(lambda name: print("count", int(count.value)))
def add():
    count.value += 1
    if count.value == 3:
        ticking.cancel()
ticking = every(0.5, add)
after(1.2, lambda: print("later", round(now(), 1)))
Folder("made", game.workspace)
''')
    frames(runtime, 200)
    assert output == ["wall 9.5 -1.0 9.5", "None None", "None", "['wall'] 1",
                      "count 1", "count 2", "later 1.2", "count 3"]
    assert game.workspace.find("made") is not None
    runtime.stop()
    view.close()


@pytest.mark.parametrize("kind", ["2d", "3d"])
def test_controller_walks_and_jumps(kind):
    game, _ = world_game()
    if kind == "2d":
        Sprite("floor", game.workspace, position=Vector2(0, -50), size=Vector2(2000, 40),
               physics="static")
        body = Sprite("p", game.workspace, physics="dynamic", size=Vector2(20, 40))
        Controller(parent=body, walk_speed=200.0, jump_power=400.0)
    else:
        Part("floor", game.workspace, position=Vector3(0, 0, -0.5), size=Vector3(200, 200, 1),
             anchored=True)
        body = Part("p", game.workspace, position=Vector3(0, 0, 2), size=Vector3(2, 2, 4))
        Controller(parent=body)
    view, runtime, output = play(game, kind=kind)
    frames(runtime, 60)
    start_x, floor_y = body.position.x, body.position.y if kind == "2d" else body.position.z
    runtime.input.press("D")
    runtime.input.press("Space")
    frames(runtime, 10)
    assert body.position.x > start_x and (body.position.y if kind == "2d" else body.position.z) > floor_y and output == []
    runtime.stop()
    view.close()


def test_clicking_a_part_tells_its_detector_and_the_mouse():
    game, window = world_game()
    block = Part("block", game.workspace, size=Vector3(6, 6, 6), anchored=True)
    Camera3D("cam", game.workspace, distance=20.0, pitch=0.0, yaw=0.0)
    ClickDetector(parent=block)
    view, runtime, output = play(game, '''
block = game.workspace.find("block")
block.find("ClickDetector").clicked.connect(lambda: print("detector"))
mouse.clicked.connect(lambda: print(mouse.target.name if mouse.target else None,
                                    mouse.hit.y if mouse.hit else None))
''')
    widget = view.widgets[window]
    QTest.mouseClick(widget, Qt.LeftButton, pos=widget.rect().center())
    QTest.mouseClick(widget, Qt.LeftButton, pos=QPoint(3, 3))
    assert output[0] in ("block -3.0", "block -3.000000000000001") or output[0].startswith("block")
    assert output[1:] == ["detector", "None None"]
    runtime.stop()
    view.close()


def test_new_controls_work_both_ways(tmp_path):
    game, window = world_game()
    CheckBox("check", window)
    Slider("slide", window, minimum=10.0, maximum=20.0, value=15.0)
    ProgressBar("bar", window, value=25.0)
    save_project(game, tmp_path, "2d")
    game, _ = load_project(tmp_path)
    window = game.gui.find("w")
    check, slide, bar = (window.find(n) for n in ("check", "slide", "bar"))
    view, runtime, output = play(game, '''
w = game.gui.find("w")
w.find("check").toggled.connect(lambda on: print("check", on))
w.find("slide").moved.connect(lambda v: print("slide", v))
''', kind="2d")
    widgets = view.widgets
    assert widgets[slide].value() == 500 and widgets[bar].value() == 250
    bar.value = 500.0
    assert widgets[bar].value() == 1000, "clamped to the maximum"
    widgets[check].click()
    widgets[slide].setValue(1000)
    check.checked = False
    slide.value = 10.0
    assert output == ["check True", "slide 20.0"] and not widgets[check].isChecked()
    assert widgets[slide].value() == 0
    runtime.stop()
    view.close()


def test_materials_shapes_and_transparency():
    app()
    game = Game()
    renderer, view = Renderer3D(), View((0, 0, 0), 20, 0, 0, 70, 100, 100)
    part = Part(parent=game.workspace, size=Vector3(6, 6, 6), color=Color(200, 0, 0))

    def pixel():
        c = renderer.render(game, view).pixelColor(50, 50)
        return c.red(), c.green(), c.blue(), c.alpha()

    plain = pixel()
    part.material = "neon"
    assert pixel() == (200, 0, 0, 255) and plain != pixel()
    part.transparency = 0.5
    mixed = pixel()
    assert mixed[2] > 80 and mixed[3] == 255, "the sky shows through, picture stays solid"
    part.transparency = 1.0
    assert pixel()[0] < 150
    part.transparency = 0.0
    for shape in ("cylinder", "wedge", "sphere"):
        part.shape = shape
        assert pixel()[0] > 100, shape
