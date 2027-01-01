import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import Button, Color, Part, Vector3, Window  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402


def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(tmp_path):
    app()
    made = []

    def build():
        window = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
        window.show()
        app().processEvents()
        made.append(window)
        return window

    yield build
    for window in made:
        for tab in window._code_tabs():
            tab.document().setModified(False)
        window.commit_scripts()
        window.saved_state = window.history.state
        window.close()


def test_copy_cut_paste_and_duplicate(make):
    editor = make()
    editor.new_3d_project()
    player = editor.game.workspace.find("Player")
    editor.select(player)
    assert editor.copy()
    copy = editor.paste()
    assert copy.name != "Player" and copy.parent is editor.game.workspace
    assert copy.size == player.size and copy is not player
    editor.cut()
    assert copy.parent is None
    editor.undo()
    assert copy.parent is editor.game.workspace
    button = editor.insert(Button, editor.game.gui.find("Window") or editor.insert(Window))
    editor.copy()
    editor.select(button.parent)
    assert editor.paste().parent is button.parent


def test_shortcuts_work_in_the_tree_but_typing_stays_typing(make):
    editor = make()
    editor.new_3d_project()
    editor.activateWindow()
    player = editor.game.workspace.find("Player")
    editor.select(player)
    app().processEvents()
    editor.explorer.setFocus()
    before = len(editor.game.workspace.children)
    QTest.keyClick(editor.explorer, Qt.Key_D, Qt.ControlModifier)
    assert len(editor.game.workspace.children) == before + 1
    app().processEvents()
    field = editor.properties.fields["name"]
    field.setFocus()
    field.selectAll()
    QTest.keyClick(field, Qt.Key_C, Qt.ControlModifier)
    assert editor.clipboard is None, "copy in a text box copies text, not the object"


def test_toolbox_shows_what_fits_the_project_and_searches(make):
    editor = make()
    assert "Part" not in editor.toolbox.visible_names()
    editor.new_3d_project()
    names = editor.toolbox.visible_names()
    assert "Part" in names and "Sprite" not in names and "Collectible (2D)" not in names
    editor.toolbox.search.setText("lig")
    assert editor.toolbox.visible_names() == ["PointLight"]
    count = len(editor.game.workspace.children)
    QTest.keyClick(editor.toolbox.search, Qt.Key_Return)
    assert len(editor.game.workspace.children) == count + 1


def test_colour_field_and_dialog(make, monkeypatch):
    from PySide6.QtGui import QColor

    from pyengine.editor import properties
    editor = make()
    editor.new_3d_project()
    part = editor.insert(Part)
    app().processEvents()
    line = editor.properties.lines["color"]
    line.setText("1, 2, 3")
    line.editingFinished.emit()
    assert part.color == Color(1, 2, 3)
    place = part.position
    monkeypatch.setattr(properties.QColorDialog, "getColor", lambda *a: QColor(9, 8, 7))
    editor.properties.pick_color(part, "color")
    assert part.color == Color(9, 8, 7)
    assert part.position == place


def test_recent_projects_and_layout_are_remembered(make, tmp_path):
    first = make()
    assert first.save_to(tmp_path / "game")
    first.docks["Output"].close()
    first.close()
    second = make()
    assert second.recent() == [str((tmp_path / "game").resolve())]
    assert not second.docks["Output"].isVisible()


def test_errors_are_shown_and_readable(make):
    editor = make()
    editor.log("Error: <boom>  here\n  indented")
    assert editor.output.toPlainText().replace("\xa0", " ") == "Error: <boom>  here\n  indented"


def test_project_views_keep_the_light_palette(make):
    editor = make()
    for panel in (editor.explorer, editor.toolbox.tree, editor.output, editor.properties):
        assert panel.palette().base().color().lightness() < 80, panel
    editor.new_3d_project()
    editor.select(editor.game.workspace.find("Player"))
    app().processEvents()
    field = editor.properties.fields["name"]
    assert field.palette().base().color().lightness() < 80
    assert editor.properties.widget().palette().window().color().lightness() < 80
    button = editor.insert(Button, editor.game.gui.find("Window"))
    app().processEvents()
    widget = editor.viewport.view.widgets[button]
    assert widget.palette().button().color().lightness() > 180, "projects stay light"


def code(make, source):
    editor = make()
    script = editor.game.scripts.find("Main")
    script.source = source
    tab = editor.open_script(script)
    app().processEvents()
    return editor, tab


def select_all(tab):
    tab.selectAll()


def test_indent_and_comment_selected_lines(make):
    _, tab = code(make, "a = 1\n    b = 2\n")
    select_all(tab)
    QTest.keyClick(tab, Qt.Key_Tab)
    assert tab.toPlainText() == "    a = 1\n        b = 2\n"
    select_all(tab)
    QTest.keyClick(tab, Qt.Key_Backtab, Qt.ShiftModifier)
    assert tab.toPlainText() == "a = 1\n    b = 2\n"
    select_all(tab)
    QTest.keyClick(tab, Qt.Key_Slash, Qt.ControlModifier)
    assert tab.toPlainText() == "# a = 1\n#     b = 2\n"
    select_all(tab)
    QTest.keyClick(tab, Qt.Key_Slash, Qt.ControlModifier)
    assert tab.toPlainText() == "a = 1\n    b = 2\n"
    tab.undo()
    assert tab.toPlainText() == "# a = 1\n#     b = 2\n"


def test_completion_offers_engine_names_and_your_own(make):
    _, tab = code(make, "player_speed = 4\n")
    tab.moveCursor(tab.textCursor().MoveOperation.End)
    QTest.keyClicks(tab, "playe")
    assert tab.completer.popup().isVisible()
    assert "player_speed" in tab.completer.model().stringList()
    tab._complete("player_speed")
    assert tab.toPlainText().endswith("\nplayer_speed")
    tab.completer.popup().hide()
    tab.insertPlainText("\nVec")
    assert {"Vector2", "Vector3"} <= set(tab.suggest())


def test_syntax_errors_are_marked_as_you_type(make):
    _, tab = code(make, "await wait(1)\n")
    assert tab.error is None, "top-level await is allowed in scripts"
    tab.setPlainText("x = 1\nif x\n")
    tab.check()
    assert tab.error[0] == 2 and "Line 2" in tab.toolTip()


def test_double_clicking_an_error_opens_the_line(make):
    editor = make()
    editor.game.scripts.find("Main").source = "a\nb\nc\n"
    editor.log("Error: script 'Main', line 3: NameError: nope")
    tab = editor.open_error(editor.output.toPlainText())
    assert tab.textCursor().blockNumber() == 2
    assert editor.open_error("nothing here") is None


def test_find_wraps_around(make):
    _, tab = code(make, "alpha\nbeta\nalpha\n")
    tab.find_box.setText("alpha")
    for expected in (0, 2, 0):
        tab.find_next()
        assert tab.textCursor().blockNumber() == expected


def test_start_screen_choices(make, tmp_path):
    from pyengine.editor.welcome import EXAMPLES, Welcome
    editor = make()
    welcome = Welcome(editor)
    welcome.new_buttons["3d"].click()
    assert welcome.choice == ("new", "3d")
    editor.follow(*welcome.choice)
    assert editor.project_type == "3d"
    assert welcome.examples.count() >= 4
    assert editor.copy_example(EXAMPLES / "platformer", tmp_path / "mine")
    assert editor.folder == (tmp_path / "mine").resolve() and editor.trusted
    assert (tmp_path / "mine" / "assets" / "coin.wav").exists()
    assert not editor.copy_example(EXAMPLES / "obby", tmp_path / "mine")


def test_focus_centres_the_view(make):
    editor = make()
    editor.new_3d_project()
    part = editor.insert(Part)
    part.position = Vector3(50, 20, 3)
    editor.focus_selected()
    assert editor.view3d.focus == part.position
    editor.saved_state = editor.history.state  # no "save changes?" question
    editor.new_2d_project()
    assert editor.view2d.grid_step() == 40
    editor.view2d.zoom = 0.1
    assert editor.view2d.grid_step() * 0.1 >= 24


def test_dragging_in_the_explorer_moves_the_object(make):
    from PySide6.QtCore import QMimeData, QPoint
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent

    from pyengine.core import Folder
    editor = make()
    editor.new_3d_project()
    folder = editor.insert(Folder, editor.game.workspace)
    player = editor.game.workspace.find("Player")
    editor.select(player)
    app().processEvents()
    tree = editor.explorer
    point = tree.visualItemRect(tree.items[folder]).center()
    data = tree.model().mimeData([tree.indexFromItem(tree.items[player])])
    for kind, handler in ((QDragEnterEvent, tree.dragEnterEvent),
                          (QDragMoveEvent, tree.dragMoveEvent)):
        handler(kind(point, Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier))
    tree.dropEvent(QDropEvent(point, Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier))
    assert player.parent is folder
    editor.undo()
    assert player.parent is editor.game.workspace


def test_unsaved_work_can_be_recovered(make, tmp_path):
    first = make()
    assert first.save_to(tmp_path / "game")
    tab = first.open_script(first.game.scripts.find("Main"))
    tab.selectAll()
    tab.insertPlainText("print('typed but not saved')")
    tab.document().setModified(True)
    steps = first.history.state
    first.autosave()
    assert first.history.state is steps, "autosave must not touch undo"
    assert "typed" not in (first.game.scripts.find("Main").source)

    second = make()  # as if the first one had crashed
    assert second.recoverable()
    assert second.recover()
    assert "typed but not saved" in second.game.scripts.find("Main").source
    assert second.folder == (tmp_path / "game").resolve() and second.dirty
    assert second.save()
    assert not second.recoverable()


def test_exported_apps_show_script_errors():
    from pyengine.player.app import ErrorReporter
    shown, printed = [], []
    reporter = ErrorReporter(printed.append, shown.append)
    for line in ("hello", "Error: one", "Error: two"):
        reporter(line)
    assert printed == ["hello", "Error: one", "Error: two"] and shown == ["Error: one"]


def two_parts(make):
    editor = make()
    editor.new_3d_project()
    a = editor.insert(Part)
    a.position = Vector3(-6, 0, 2)
    editor.selected = None
    b = editor.insert(Part)
    b.position = Vector3(6, 0, 2)
    app().processEvents()
    return editor, a, b


def test_several_objects_are_copied_deleted_and_undone_together(make):
    from PySide6.QtCore import QItemSelectionModel
    editor, a, b = two_parts(make)
    editor.explorer.items[a].setSelected(True)
    app().processEvents()
    assert set(editor.selection()) == {a, b}
    assert len(editor.explorer.selectedItems()) == 2
    count = len(editor.game.workspace.children)
    editor.duplicate(editor.selected)
    assert len(editor.game.workspace.children) == count + 2 and len(editor.selection()) == 2
    editor.undo()
    assert len(editor.game.workspace.children) == count
    editor.toggle(a), editor.toggle(b)
    editor.delete(editor.selected)
    assert a.parent is None and b.parent is None
    editor.undo()
    assert a.parent is b.parent is editor.game.workspace


def test_dragging_moves_the_whole_selection_and_snaps(make):
    from PySide6.QtCore import QPoint, QPointF
    editor, a, b = two_parts(make)
    editor.toggle(a)
    app().processEvents()
    assert editor.selected is a and editor.others == [b]
    editor.set_snapping("Coarse")
    view = editor.world
    start, end = next(h for h in view.handles() if h[0] == 0)[2]
    grab = QPointF(*end).toPoint()
    further = grab + QPoint(int((end[0] - start[0]) * 2), int((end[1] - start[1]) * 2))
    QTest.mousePress(view, Qt.LeftButton, pos=grab)
    QTest.mouseMove(view, further)
    QTest.mouseRelease(view, Qt.LeftButton, pos=further)
    moved = a.position.x + 6
    assert moved > 0 and moved % 2 == 0 and b.position.x == 6 + moved
    editor.undo()
    assert (a.position.x, b.position.x) == (-6, 6)


def test_app_icon(make, tmp_path):
    from PySide6.QtGui import QImage

    from pyengine.editor.appicon import default_image, project_image, write_icns
    app()
    write_icns(tmp_path / "a.icns", default_image())
    data = (tmp_path / "a.icns").read_bytes()
    assert data[:4] == b"icns" and int.from_bytes(data[4:8], "big") == len(data)
    assert data[8:12] == b"ic07" and data[16:20] == b"\x89PNG"
    editor = make()
    assert editor.save_to(tmp_path / "game")
    picture = QImage(64, 64, QImage.Format_ARGB32)
    picture.fill(0xFFFF0000)
    picture.save(str(tmp_path / "mine.png"))
    assert editor.set_icon(tmp_path / "mine.png")
    assert project_image(tmp_path / "game").pixelColor(5, 5).red() == 255
    (tmp_path / "bad.png").write_text("no")
    assert not editor.set_icon(tmp_path / "bad.png")


def test_sky_sun_and_fog_go_in_lighting_and_change_the_picture(make, tmp_path):
    from pyengine.core import Fog, Game, Sky, Sun, load_project, save_project
    from pyengine.runtime.math3d import View
    from pyengine.runtime.render3d import Renderer3D
    editor = make()
    editor.new_3d_project()
    lighting = editor.game.lighting
    assert {n.class_name for n in lighting.children} == {"Sky", "Sun"}
    assert editor.insert(Fog).parent is lighting
    assert "Fog" in editor.toolbox.visible_names()
    save_project(editor.game, tmp_path / "p", "3d")
    loaded, _ = load_project(tmp_path / "p")
    assert {n.class_name for n in loaded.lighting.children} == {"Sky", "Sun", "Fog"}

    game = Game()
    Part(parent=game.workspace, size=Vector3(4, 4, 4), color=Color(200, 0, 0), anchored=True)
    renderer, view = Renderer3D(), View((0, 0, 0), 20, 0, 0, 70, 100, 100)

    def pixel(x, y):
        c = renderer.render(game, view).pixelColor(x, y)
        return c.red(), c.green(), c.blue()

    plain_part, plain_sky = pixel(50, 50), pixel(50, 2)
    assert plain_sky == pixel(50, 98), "without a Sky the background is one colour"
    sky = Sky(parent=game.lighting, top=Color(0, 0, 255), horizon=Color(0, 255, 0))
    above, level, below = pixel(50, 2), pixel(5, 48), pixel(50, 98)
    assert above[2] > 200 > above[1], "the top colour overhead"
    assert level[1] > 230 and level[2] < 100, "the horizon colour straight ahead"
    assert 100 < below[1] < level[1] and below[2] == 0, "a darker ground below the horizon"
    sun = Sun(parent=game.lighting, brightness=0.0, ambient=Color(0, 0, 0))
    assert pixel(50, 50) == (0, 0, 0)
    sun.enabled = False
    assert pixel(50, 50) == plain_part
    fog = Fog(parent=game.lighting, color=Color(10, 20, 30), start=1.0, end=2.0)
    assert pixel(50, 50) == (10, 20, 30)
    fog.enabled = sky.enabled = False
    assert (pixel(50, 50), pixel(50, 2)) == (plain_part, plain_sky)
