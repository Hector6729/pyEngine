import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import Color, Part, Terrain  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402


@pytest.fixture
def editor(tmp_path):
    app = QApplication.instance() or QApplication([])
    made = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    made.new_3d_project()
    made.resize(1300, 800)
    made.show()
    app.processEvents()
    yield made
    made.stop()
    made.saved_state = made.history.state
    made.may_discard = lambda: True  # no "save first?" box
    made.close()


def choose(editor, menu, label):
    next(a for a in editor.ribbon.menus[menu].actions() if a.text() == label).trigger()


def test_ribbon_menus_insert_and_change_parts(editor):
    assert [editor.ribbon.tabs.tabText(i) for i in range(5)] == \
        ["Home", "Model", "Terrain", "Test", "View"]
    choose(editor, "Part", "Ball")
    ball = editor.selected
    assert isinstance(ball, Part) and ball.shape == "sphere"
    base = editor.game.workspace.find("Baseplate")
    editor.select_many([ball, base], ball)
    choose(editor, "Color", "Red")
    assert ball.color == base.color == Color(196, 40, 28)
    editor.undo()
    assert ball.color != Color(196, 40, 28) and base.color != Color(196, 40, 28)
    choose(editor, "Material", "Neon")
    assert ball.material == "neon"
    before = ball.anchored
    editor.ribbon.buttons["Anchor"].click()
    assert ball.anchored is not before
    editor.saved_state = editor.history.state  # no "save first?" box
    editor.new_project()
    assert not editor.ribbon.tabs.isTabVisible(2)


def test_terrain_replaces_the_baseplate_and_lifts_the_player(editor):
    choose(editor, "Generate", "Mountains")
    QApplication.processEvents()
    land = editor.game.workspace.find("Terrain")
    player = editor.game.workspace.find("Player")
    assert land and editor.game.workspace.find("Baseplate") is None
    assert player.position.z - player.size.z / 2 >= land.height_at(0, 0) - 0.01
    editor.undo()
    editor.undo()
    assert editor.game.workspace.find("Baseplate") and not editor.game.workspace.find("Terrain")


def test_sculpting_keeps_going_while_the_mouse_is_held_still(editor):
    editor.ribbon.buttons["Sculpt"].click()
    QApplication.processEvents()
    view = editor.view3d
    land = editor.selected
    assert isinstance(land, Terrain) and view.mode == "sculpt"
    at = QPointF(view.width() * 0.5, view.height() * 0.6).toPoint()
    QTest.mousePress(view, Qt.LeftButton, pos=at)
    first = max(land.grid())
    QTest.qWait(400)
    later = max(land.grid())
    QTest.mouseRelease(view, Qt.LeftButton, pos=at)
    assert 0 < first < 1 and first + 1 < later < 6
    top = max(land.grid())
    QTest.qWait(100)
    assert max(land.grid()) == top, "stops when let go"
    peaks = [i for i, h in enumerate(land.grid()) if h > top * 0.9]
    assert len(peaks) < 6, "one hill, not a ridge creeping towards the camera"
    editor.undo()
    assert max(land.grid()) == 0
    view.set_mode("rotation")
    assert view.handles() == [], "terrain cannot be turned"


def test_every_toolbar_button_has_an_icon(editor):
    from PySide6.QtWidgets import QToolButton

    buttons = [b for b in editor.ribbon.tabs.findChildren(QToolButton) if b.text()]
    assert len(buttons) > 30
    assert [b.text() for b in buttons if b.icon().isNull()
            or b.toolButtonStyle() == Qt.ToolButtonTextOnly] == []


def test_toolbar_fits_the_kind_of_project(editor):
    shown = lambda text: editor.ribbon.buttons[text].isVisibleTo(  # noqa: E731
        editor.ribbon.buttons[text].parentWidget())
    assert shown("Material ▾") and shown("Joints ▾") and shown("Anchor")
    editor.saved_state = editor.history.state
    editor.new_2d_project()
    assert shown("Color ▾") and not (shown("Material ▾") or shown("Joints ▾") or shown("Anchor"))
    player = editor.game.workspace.find("Player")
    editor.select(player)
    choose(editor, "Color", "Red")
    assert player.color == Color(196, 40, 28)
    insert = {a.text() for a in editor.ribbon.menus["Insert"].actions() if a.isVisible()}
    assert "2D" in insert and "3D" not in insert
    editor.saved_state = editor.history.state
    editor.new_project()
    assert not shown("Color ▾") and not shown("Behaviour ▾")


def test_toolbar_marks_the_tool_and_stops_editing_during_play(editor):
    buttons = editor.ribbon.buttons
    assert buttons["Move"].isChecked()
    buttons["Rotate"].click()
    assert editor.view3d.mode == "rotation"
    assert buttons["Rotate"].isChecked() and not buttons["Move"].isChecked()
    buttons["Rotate"].click()
    assert buttons["Rotate"].isChecked(), "clicking it again keeps it on"
    editor.play_here()
    assert not buttons["Part ▾"].isEnabled() and not buttons["Sculpt"].isEnabled()
    assert buttons["Stop"].isEnabled() and buttons["Explorer"].isEnabled()
    editor.stop()
    assert buttons["Part ▾"].isEnabled()


def test_narrow_window_shows_only_icons(editor):
    editor.resize(800, 600)
    QApplication.processEvents()
    assert editor.width() == 800
    assert editor.ribbon.buttons["Move"].toolButtonStyle() == Qt.ToolButtonIconOnly
    editor.resize(1300, 800)
    QApplication.processEvents()
    assert editor.ribbon.buttons["Move"].toolButtonStyle() == Qt.ToolButtonTextUnderIcon


def test_properties_are_grouped_and_keep_their_scroll(editor):
    from pyengine.editor.properties import sections

    player = editor.game.workspace.find("Player")
    shown = [name for _, names in sections(player) for name in names]
    # The name is at the top of the panel, above the sections.
    assert sorted([*shown, "name"]) == sorted(player.properties()), "nothing lost or doubled"
    editor.select(player)
    editor.refresh()
    bar = editor.properties.verticalScrollBar()
    QApplication.processEvents()
    bar.setValue(bar.maximum())
    at = bar.value()
    assert at > 0
    editor.set_property(player, "bounce", 0.5)
    editor.refresh()
    QApplication.processEvents()
    assert abs(bar.value() - at) < 5
