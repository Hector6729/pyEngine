import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (BindableEvent, Button, Controller, Frame, Game, Label, Part,  # noqa: E402
                           ProximityPrompt, Script, Vector3, Window, load_project,
                           save_project, Color)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.player.app import start  # noqa: E402


def app():
    return QApplication.instance() or QApplication([])


def test_attributes_events_and_prompts(tmp_path):
    app()
    game = Game()
    Window("w", game.gui, show_world=True)
    body = Part("hero", game.workspace, position=Vector3(0, 0, 1), anchored=True)
    Controller(parent=body)
    door = Part("door", game.workspace, position=Vector3(30, 0, 1), anchored=True)
    prompt = ProximityPrompt(parent=door, action_text="Open")
    BindableEvent("rang", game.scripts)
    door.set_attribute("uses", 0)
    with pytest.raises(ValueError):
        door.attributes = "[1]"
    save_project(game, tmp_path, "3d")
    assert load_project(tmp_path)[0].workspace.find("door").get_attribute("uses") == 0
    Script("s", game.scripts, source='''
door = game.workspace.find("door")
rang = game.scripts.find("rang")
rang.fired.connect(lambda n: print("rang", n))
door.attribute_changed.connect(lambda name: rang.fire(door.get_attribute(name)))
door.find("ProximityPrompt").triggered.connect(
    lambda: door.set_attribute("uses", door.get_attribute("uses") + 1))
''')
    output = []
    view, runtime = start(game, output.append, run_loop=False, kind="3d")

    def tap():
        runtime.loop.step()
        runtime.input.press("E")
        runtime.input.release("E")

    tap()
    assert not prompt.shown and output == []
    body.position = Vector3(26, 0, 1)
    tap()
    tap()
    assert prompt.shown and output == ["rang 1", "rang 2"], output
    runtime.stop()
    view.close()


def test_interface_colours_reach_only_their_own_widget():
    app()
    game = Game()
    window = Window("w", game.gui)
    frame = Frame("f", window, background="#ff0000", corner_radius=8)
    frame.size = frame.size.__class__(0, 200, 0, 100)
    label = Label("l", frame, text="hi", bold=True)
    button = Button("b", window, background=Color(0, 0, 255))
    assert button.background == "#0000ff"
    with pytest.raises(ValueError):
        button.text_color = "red; }"
    view, runtime = start(game, print, run_loop=False, kind="app")
    widgets = view.widgets
    assert widgets[frame].grab().toImage().pixelColor(100, 80).name() == "#ff0000"
    assert widgets[label].styleSheet() == "" and widgets[label].font().bold()
    frame.background, frame.corner_radius = "", 0
    assert widgets[frame].styleSheet() == ""
    runtime.stop()
    view.close()


def test_command_bar_changes_undo_and_errors_change_nothing():
    app()
    editor = Editor()
    editor.new_3d_project()
    workspace = editor.game.workspace
    start_names = [c.name for c in workspace.children]

    def run(code):
        editor.command.setText(code)
        QTest.keyClick(editor.command, Qt.Key_Return)

    run('for i in range(3): Part(f"s{i}", game.workspace)')
    assert workspace.find("s2") is not None
    run('game.workspace.find("Player").destroy(); game.workspace.find("s0").color = Color(1,2,3)')
    assert workspace.find("Player") is None
    editor.undo()
    player = workspace.find("Player")
    assert player is not None and player.size == Vector3(2, 2, 4)
    assert workspace.find("s0").color != Color(1, 2, 3)
    editor.redo()
    assert workspace.find("Player") is None
    editor.undo()
    editor.undo()
    assert [c.name for c in workspace.children] == start_names
    run('Part("x", game.workspace); 1/0')
    assert workspace.find("x") is None and "ZeroDivisionError" in editor.output.toPlainText()
    assert editor.command.text(), "kept, so it can be corrected"
    run('len(game.workspace.children)')
    assert editor.output.toPlainText().rstrip().endswith(str(len(start_names)))
    editor.saved_state = editor.history.state
    editor.close()
