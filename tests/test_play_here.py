import gc
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import Script, Vector3, Window  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402


@pytest.fixture
def editor(tmp_path):
    app = QApplication.instance() or QApplication([])
    made = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    made.new_3d_project()
    made.show()
    app.processEvents()
    yield made
    made.stop()
    made.saved_state = made.history.state
    made.close()


def wait(ms=400):
    QTest.qWait(ms)


def test_properties_and_explorer_follow_the_running_game_and_stop_restores(editor):
    game = editor.game
    player = game.workspace.find("Player")
    Script("grow", game.scripts, source=(
        "made = False\n"
        "def step(dt):\n"
        "    global made\n"
        "    if not made:\n"
        "        made = True\n"
        "        Part('Spawned', game.workspace, anchored=True, position=Vector3(9, 9, 9))\n"
        "game.workspace.heartbeat.connect(step)\n"))
    player.position = Vector3(0, 0, 20)
    editor.select(player)
    wait(50)
    editor.play_here()
    assert editor.live and editor.tabs.tabText(editor.tabs.currentIndex()) == "Play"
    assert editor.game is not game and editor.selected.name == "Player"
    first = editor.properties.fields["position"].text()
    wait()
    assert editor.properties.fields["position"].text() != first, "falling shows live"
    names = [item.text(0) for item in editor.explorer.items.values()]
    assert "Spawned" in names
    assert not editor.actions_by_name["Save"].isEnabled()
    assert editor.actions_by_name["Stop"].isEnabled()
    editor.set_property(editor.selected, "position", Vector3(0, 0, 30))
    assert editor.selected.position.z == 30
    editor.stop()
    assert editor.game is game and editor.selected is player and not editor.live
    assert player.position == Vector3(0, 0, 20) and game.workspace.find("Spawned") is None
    assert editor.actions_by_name["Save"].isEnabled() and not editor.dirty
    assert all(editor.tabs.tabText(i) != "Play" for i in range(editor.tabs.count()))


def test_keys_reach_the_game_and_unsaved_work_stays_unsaved(editor):
    editor.set_property(editor.game.workspace.find("Baseplate"), "name", "Ground")
    tab = editor.open_script(editor.game.scripts.find("Main"))
    editor.play_here()
    assert editor.dirty is False and not tab.isEnabled()
    wait(700)
    player = editor.game.workspace.find("Player")
    window = next(w for n, w in editor.live.view.widgets.items() if isinstance(n, Window))
    y = player.position.y
    QTest.keyPress(window, Qt.Key_W)
    wait()
    QTest.keyRelease(window, Qt.Key_W)
    assert player.position.y > y + 1
    editor.play_here()  # pressing it again starts afresh
    assert editor.game.workspace.find("Player").position.y == 0
    editor.stop()
    assert editor.dirty and tab.isEnabled() and editor.game.workspace.find("Ground")
    editor.play_here()
    editor.close_tab(editor.tabs.indexOf(editor.live.page))  # closing the tab stops it
    assert editor.live is None and editor.tabs.count() == 3


def test_compiled_scripts_get_a_starter_and_need_their_own_window(editor):
    script = editor.game.scripts.find("Main")
    editor.set_property(script, "source", "")
    editor.set_property(script, "language", "c")
    assert "void start(const Engine *engine)" in script.source
    editor.play_here()
    assert editor.live is None and "Use Play" in editor.output.toPlainText()
    editor.undo()
    assert script.language == "python" and script.source == ""
    editor.set_property(script, "compiled", True)
    assert "def start()" in script.source


def test_resizing_and_replaying_does_not_pile_up_graphics_memory(editor):
    from pyengine.runtime.render2d import context, free_unused

    for size in ((900, 600), (1100, 700), (1000, 650)):
        editor.resize(*size)
        editor.grab()
    editor.play_here()
    editor.grab()
    editor.stop()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # as the running app does
    gc.collect()
    assert context().objects, "the finished game's pictures are waiting to be freed"
    free_unused(context())
    editor.resize(1050, 700)
    editor.grab()
