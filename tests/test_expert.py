"""Expert mode: the switch in File > Settings."""

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QLabel

from pyengine.core import Part, Vector3
from pyengine.dump import script_path
from pyengine.editor.cipher import code
from pyengine.editor.main_window import Editor


def settle():
    for _ in range(3):
        QApplication.processEvents()


def make(path):
    QApplication.instance() or QApplication([])
    editor = Editor(QSettings(str(path), QSettings.IniFormat))
    editor.new_3d_project()
    editor.resize(1600, 900)
    editor.show()
    editor.box = editor.insert(Part)
    settle()
    return editor


def close(editor):
    editor.saved_state = editor.history.state
    editor.close()


@pytest.fixture
def editor(tmp_path):
    made = make(tmp_path / "s.ini")
    yield made
    close(made)


def names(editor):
    """What the Properties panel calls its rows, and which of them are dimmed."""
    shown = {}
    for _, _, rows in editor.properties.groups:
        for name, row in rows:
            label = row.findChild(QLabel)
            shown[name] = (label.text(), label.isEnabled())
    return shown


def coded(editor):
    return {b.toolButtonStyle() for b in editor.ribbon.tabs.buttons} == {Qt.ToolButtonTextOnly}


def test_off_it_looks_as_before(editor):
    shown = names(editor)
    assert shown["can_collide"] == ("Can Collide", True)
    assert "texture_size" not in shown, "no texture, so nothing to size"
    assert not coded(editor) and not editor.path.isVisible()


def test_on_it_shows_script_names_everything_codes_and_the_path(editor):
    editor.set_expert(True)
    settle()
    shown = names(editor)
    assert shown["can_collide"] == (code("can_collide") + ":b", True)
    assert shown["texture_size"] == (code("texture_size") + ":f", False), "shown, and dimmed"
    assert coded(editor)
    assert editor.path.isVisible() and editor.path.text().endswith('game.workspace.find("Part")')
    editor.set_expert(False)
    settle()
    assert names(editor)["can_collide"] == ("Can Collide", True)
    assert not coded(editor) and not editor.path.isVisible()


def test_the_path_finds_the_object_even_among_namesakes(editor):
    twin = editor.insert(Part)
    twin.name = editor.box.name
    odd = editor.insert(Part)
    odd.name = 'say "hi"'
    game = editor.game
    for node in (editor.box, twin, odd, game.workspace):
        editor.select(node)
        settle()
        assert eval(script_path(game, node), {"game": game}) is node
    editor.select(odd)
    settle()
    editor.copy_path()
    assert QApplication.clipboard().text() == script_path(game, odd)


def test_the_switch_is_in_settings_and_is_remembered(tmp_path, monkeypatch):
    editor = make(tmp_path / "s.ini")

    def tick(dialog):
        dialog.findChild(QCheckBox).setChecked(True)
        return QDialog.Accepted

    monkeypatch.setattr(QDialog, "exec", tick)
    editor.actions_by_name["Settings"].trigger()
    assert editor.expert
    close(editor)
    again = make(tmp_path / "s.ini")
    assert again.expert and coded(again) and names(again)["anchored"][0] == code("anchored") + ":b"
    again.saved_state = again.history.state
    again.new_project()
    settle()
    assert coded(again), "stays on with another project"
    close(again)


def test_the_dump_says_everything_in_text(editor, tmp_path, capsys):
    from pyengine import dump
    editor.box.position = Vector3(1.5, 2, 3)
    editor.box.anchored = True
    text = dump.dump(editor.game, editor.box)
    line = next(x for x in text.splitlines() if x.startswith("*"))
    assert 'Part game.workspace.find("Part") |' in line
    assert "position=1.5,2,3" in line and "anchored=1" in line and "transparency" not in line
    assert editor.save_to(tmp_path / "game")
    assert dump.main([str(tmp_path / "game")]) == 0
    assert "position=1.5,2,3" in capsys.readouterr().out
    assert dump.main([]) == 2


def test_on_it_is_cryptic_and_off_it_is_plain_again(editor):
    editor.select(editor.box)
    settle()
    words = [b.text() for b in editor.ribbon.tabs.buttons]
    plain = editor.explorer.shown(editor.box)
    assert plain == "Part" and not editor.docks["Machine"].isVisible()
    editor.set_expert(True)
    settle()
    assert all(b.text()[:2] == "x" + f"{i:02X}"[:1] for i, b in enumerate(editor.ribbon.tabs.buttons))
    assert editor.docks["Machine"].isVisible()
    assert "PYENGINE-DUMP" in editor.machine.toPlainText()
    assert editor.explorer.shown(editor.box).startswith("⟨")
    assert editor.explorer.items[editor.box].text(0) == "Part", "renaming still edits the name"
    editor.box.name = "Wall"
    editor.refresh()
    assert 'find("Wall")' in editor.machine.toPlainText()
    editor.set_expert(False)
    settle()
    assert [b.text() for b in editor.ribbon.tabs.buttons] == words
    assert editor.explorer.shown(editor.box) == "Wall" and not editor.docks["Machine"].isVisible()


def test_every_word_is_coded_but_the_way_out(editor):
    from pyengine.editor.cipher import code
    menus = [a.text() for a in editor.menuBar().actions()]
    docks = [d.windowTitle() for d in editor.docks.values()]
    tabs = [editor.ribbon.tabs.tabText(i) for i in range(editor.ribbon.tabs.count())]
    editor.select(editor.box)
    editor.set_expert(True)
    settle()
    coded_menus = [a.text() for a in editor.menuBar().actions()]
    assert coded_menus[0] == "File" and all(t.startswith("§") for t in coded_menus[1:])
    assert editor.actions_by_name["Settings"].text() == "Settings"
    assert editor.actions_by_name["Save"].text().startswith("§")
    assert all(d.windowTitle().startswith("§") for d in editor.docks.values())
    assert editor.ribbon.tabs.tabText(0).startswith("§") and editor.tabs.tabText(0).startswith("§")
    assert names(editor)["position"][0] == code("position") + ":v3"
    assert "Part" not in editor.explorer.shown(editor.box)
    text = editor.machine.toPlainText()
    assert f"{code('position')}=position" in text and f"{code('Save')}=Save" in text
    editor.set_snapping("Fine")
    assert [a.isChecked() for a in editor.snap_actions.actions()].count(True) == 1
    editor.set_expert(False)
    settle()
    assert [a.text() for a in editor.menuBar().actions()] == menus
    assert [d.windowTitle() for d in editor.docks.values()] == docks
    assert [editor.ribbon.tabs.tabText(i) for i in range(editor.ribbon.tabs.count())] == tabs
    assert editor.tabs.tabText(0) == "Design" and editor.actions_by_name["Save"].text() == "Save"
