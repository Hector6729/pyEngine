import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Button, Folder, Label, ModuleScript, Script, UDim2,  # noqa: E402
                           Window, load_project, save_project)
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.editor.model import from_text  # noqa: E402
from pyengine.player.app import start  # noqa: E402


@pytest.fixture
def editor(tmp_path):
    QApplication.instance() or QApplication([])
    window = Editor(QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat))
    window.show()
    pump()
    yield window
    window.stop()
    window.saved_state = window.history.state
    for tab in window._code_tabs():
        tab.document().setModified(False)
    window.close()


def pump():
    QApplication.processEvents()
    QApplication.processEvents()


def wait_for(editor, text, seconds=20):
    end = time.time() + seconds
    while text not in editor.output.toPlainText():
        assert time.time() < end, editor.output.toPlainText()
        pump()
        time.sleep(0.02)


def commit_field(editor, name, text):
    field = editor.properties.fields[name]
    field.setText(text)
    field.editingFinished.emit()
    pump()


def test_insert_edit_delete_and_undo(editor):
    window = editor.game.gui.find("Window")
    button = editor.insert(Button)
    pump()
    assert button.parent is window and button in editor.explorer.items
    commit_field(editor, "text", "Go")
    commit_field(editor, "size", "0, 50, 0, 40")
    assert button.text == "Go" and button.size == UDim2(0, 50, 0, 40)
    commit_field(editor, "size", "nonsense")
    assert button.size == UDim2(0, 50, 0, 40) and "Error: size" in editor.output.toPlainText()
    editor.delete(button)
    editor.undo()
    pump()
    assert button.parent is window and editor.dirty
    for _ in range(3):
        editor.undo()
    pump()
    assert window.children == () and not editor.dirty


def test_rules_keep_the_tree_sensible(editor):
    window = editor.game.gui.find("Window")
    editor.reparent(window, editor.game.workspace)
    editor.delete(editor.game.gui)
    editor.set_property(editor.game.gui, "name", "x")
    assert window.parent is editor.game.gui and editor.game.gui.name == "Gui"
    folder = editor.insert(Folder, editor.game.workspace)
    editor.reparent(folder, window)
    assert folder.parent is editor.game.workspace
    second = editor.insert(Label)
    third = editor.insert(Label)
    assert second.name != third.name
    with pytest.raises(ValueError):
        from_text(UDim2, "1, 2")


def test_rename_in_explorer(editor):
    script = editor.game.scripts.find("Main")
    editor.explorer.items[script].setText(0, "Start")
    pump()
    assert script.name == "Start"


def test_drag_moves_and_resizes(editor):
    button = editor.insert(Button)
    pump()
    for resize in (False, True):
        rect = editor.viewport.rect_of(button)
        overlay = editor.viewport.overlay
        start_point = rect.bottomRight() if resize else rect.center()
        QTest.mousePress(overlay, Qt.LeftButton, pos=start_point)
        QTest.mouseMove(overlay, start_point + QPoint(40, 25))
        QTest.mouseRelease(overlay, Qt.LeftButton, pos=start_point + QPoint(40, 25))
        pump()
    assert button.position == UDim2(0, 40, 0, 25)
    assert button.size == UDim2(0, 140, 0, 55)
    assert editor.selected is button


def test_typed_script_is_saved_and_tabs_follow_deletion(editor, tmp_path):
    script = editor.game.scripts.find("Main")
    tab = editor.open_script(script)
    QTest.keyClicks(tab, "if True:")
    QTest.keyClick(tab, Qt.Key_Return)
    QTest.keyClicks(tab, "pass")
    assert editor.dirty and editor.save_to(tmp_path / "p") and not editor.dirty
    assert load_project(tmp_path / "p")[0].scripts.find("Main").source == "if True:\n    pass"
    editor.delete(script)
    pump()
    assert editor.tabs.count() == 2  # only Design and World are left


def test_will_not_save_over_other_files(editor, tmp_path):
    (tmp_path / "mine.txt").write_text("keep")
    assert not editor.save_to(tmp_path)


def test_opened_project_must_be_trusted_before_play(editor, tmp_path):
    from pyengine.editor.main_window import new_game
    save_project(new_game(), tmp_path / "other")
    editor.open_project(tmp_path / "other")
    asked = []
    editor.ask_trust = lambda: asked.append(1) and False
    editor.play()
    assert asked == [1] and editor.process is None


def test_build_a_calculator_in_the_editor_and_play_it(editor, tmp_path):
    window = editor.game.gui.find("Window")
    display = editor.insert(Label, window)
    editor.set_property(display, "name", "Display")
    for name in ("seven", "plus"):
        editor.set_property(editor.insert(Button, window), "name", name)
    pump()
    module = editor.insert(ModuleScript)
    editor.set_property(module, "name", "Logic")
    editor.open_script(module).insertPlainText("def add(a, b):\n    return a + b\n")
    editor.game.scripts.find("Main")
    main = editor.open_script(editor.game.scripts.find("Main"))
    main.selectAll()
    main.insertPlainText(
        "math = require(game.scripts.find('Logic'))\n"
        "print('sum', math.add(7, 5))\n"
        "raise ValueError('shown in output')\n")
    main.document().setModified(True)
    for tab in editor._code_tabs():
        tab.document().setModified(True)
    editor.play()
    wait_for(editor, "shown in output")
    assert "sum 12" in editor.output.toPlainText() and editor.process is not None
    editor.stop()
    assert editor.process is None

    assert editor.save_to(tmp_path / "calc")
    game, _ = load_project(tmp_path / "calc")
    assert [c.name for c in game.gui.find("Window").children] == ["Display", "seven", "plus"]
    view, runtime = start(game, lambda text: None)
    assert len(view.widgets) == 4
    runtime.stop()
    view.close()


def test_stop_ends_a_stuck_script(editor):
    editor.game.scripts.find("Main").source = "print('in')\nwhile True:\n    pass"
    editor.play()
    wait_for(editor, "in")
    editor.stop()
    assert editor.process is None
