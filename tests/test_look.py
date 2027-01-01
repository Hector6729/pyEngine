"""The editor's look and feel: materials, outlines, the compass, and the panels."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pyengine.core import Color, Game, Part, Terrain, Vector3
from pyengine.editor.fields import Check, Drag, Numbers
from pyengine.editor.main_window import Editor
from pyengine.editor.model import from_text
from pyengine.runtime.math3d import View
from pyengine.runtime.render3d import Renderer3D


@pytest.fixture
def editor(tmp_path):
    QApplication.instance() or QApplication([])
    window = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    window.may_discard = lambda: True
    window.new_3d_project()
    window.resize(1200, 800)
    window.show()
    window.tabs.setCurrentIndex(1)
    QApplication.processEvents()
    yield window
    window.close()


def drag(label, pixels):
    """Hold the mouse on the middle of a label and move it sideways."""
    at = label.rect().center()
    QTest.mousePress(label, Qt.LeftButton, pos=at)
    QTest.mouseMove(label, at + QPoint(pixels, 0))
    QTest.mouseRelease(label, Qt.LeftButton, pos=at + QPoint(pixels, 0))
    QApplication.processEvents()


def label_of(editor, name):
    return editor.properties.fields[name].parentWidget().findChild(Drag)


# -- drawing ------------------------------------------------------------------
def scene(**settings):
    QApplication.instance() or QApplication([])
    game = Game()
    part = Part(parent=game.workspace, size=Vector3(8, 8, 8), **settings)
    return game, part, View((0, 0, 0), 24, 30, 30, 50, 160, 160)


def test_every_material_looks_different():
    game, part, view = scene(color=Color(150, 110, 80))
    renderer, seen = Renderer3D(), {}
    for material in Part.material.choices:
        part.material = material
        seen[material] = renderer.render(game, view).copy()
    names = list(seen)
    assert len(names) == 10
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert seen[a] != seen[b], f"{a} looks just like {b}"
    shades = {seen["brick"].pixel(x, 80) for x in range(60, 100)}
    flat = {seen["neon"].pixel(x, 80) for x in range(60, 100)}
    assert len(shades) > 10 and len(flat) == 1, "a pattern, and one even colour"


def test_edges_are_smooth():
    game, part, view = scene(material="neon", color=Color(255, 0, 0))
    game.lighting.sky = Color(0, 0, 255)
    picture = Renderer3D().render(game, view)
    mixed = [1 for x in range(160) for y in range(160)
             if 20 < picture.pixelColor(x, y).red() < 235]
    assert len(mixed) > 40


def test_outline_goes_around_what_is_selected_and_the_grid_can_be_hidden():
    game, part, view = scene(material="neon", color=Color(0, 0, 200))
    renderer = Renderer3D()

    def orange(picture):
        return [(x, y) for x in range(160) for y in range(160)
                if (c := picture.pixelColor(x, y)).red() > 200 and 100 < c.green() < 190
                and c.blue() < 90]

    plain = renderer.render(game, view)
    assert not orange(plain)
    ring = orange(renderer.render(game, view, 1.0, [part]))
    assert len(ring) > 60 and (80, 80) not in ring, "around it, not over it"
    assert renderer.render(game, view) == plain, "nothing is left behind"
    assert renderer.render(game, view, 1.0, [], 1.0) != plain


def test_terrain_mesh_follows_its_heights():
    QApplication.instance() or QApplication([])
    game, view = Game(), View((0, 0, 0), 120, 0, 50, 60, 160, 120)
    land = Terrain(parent=game.workspace)
    renderer = Renderer3D()
    flat = renderer.render(game, view).copy()
    meshes = len(renderer.buffers)
    for _ in range(3):
        land.generate(12)
        hills = renderer.render(game, view).copy()
    assert hills != flat and len(renderer.buffers) == meshes, "old meshes are let go"


# -- the World view -----------------------------------------------------------
def test_compass_turns_the_view_and_the_grid_button_remembers(editor):
    view = editor.view3d
    width = view.width()
    ends = {name: at for _, name, at in view.compass.ends(view.camera(), width)}
    selected = editor.selected
    QTest.mouseClick(view, Qt.LeftButton, pos=ends[(2, 1)].toPoint())
    QTest.qWait(400)
    assert view.pitch == pytest.approx(85, abs=5) and view.yaw == pytest.approx(0, abs=1)
    assert editor.selected is selected, "a click on the compass selects nothing"
    assert view.camera().forward[2] < -0.99, "looking down from above"
    view.look_from(90, 0)
    QTest.qWait(400)
    assert view.camera().forward[0] < -0.99, "looking from +X towards the middle"

    assert view.grid_button.isChecked()
    QTest.keyClick(view, Qt.Key_G)
    assert not view.grid_button.isChecked() and editor.settings.value("grid") == "off"


def test_handle_under_the_mouse_lights_up(editor):
    view = editor.view3d
    part = editor.insert(Part)
    editor.refresh()
    QApplication.processEvents()

    def move(x, y):
        at = QPointF(x, y)
        QApplication.sendEvent(view, QMouseEvent(QEvent.MouseMove, at, view.mapToGlobal(at),
                                                 Qt.NoButton, Qt.NoButton, Qt.NoModifier))

    index, side, (start, end) = view.handles()[0]
    move((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    assert view.hover == (index, side), "anywhere along the arrow"
    move(5, view.height() - 5)
    assert view.hover is None
    assert part is editor.selected

    view.set_mode("rotation")
    for index, _, ring in view.handles():
        near = next(i for i in range(6, 49, 12) if view.front[index][i])  # between crossings
        assert view.handle_at(QPointF(*ring[near]))[0] == index


# -- Properties ---------------------------------------------------------------
def test_drag_a_name_or_letter_to_change_a_number(editor):
    part = editor.insert(Part)
    QApplication.processEvents()
    start = part.position
    drag(editor.properties.fields["position"].letters[2], 40)
    assert part.position.z > start.z
    assert (part.position.x, part.position.y) == (start.x, start.y)
    editor.undo()
    QApplication.processEvents()
    assert part.position == start, "one undo step"
    drag(label_of(editor, "transparency"), 60)
    assert part.transparency == pytest.approx(0.3)
    drag(label_of(editor, "transparency"), 900)
    assert part.transparency == 1.0, "stays between 0 and 1"


def test_reset_arrow_and_sums(editor):
    part = editor.insert(Part)
    usual = part.density
    editor.set_property(part, "density", 7.5)
    QApplication.processEvents()
    from PySide6.QtWidgets import QToolButton
    row = editor.properties.fields["density"].parentWidget()
    row.findChild(QToolButton).click()
    assert part.density == usual
    QApplication.processEvents()
    field = editor.properties.fields["density"]
    field.setText("(1 + 2) * 2")
    field.editingFinished.emit()
    assert part.density == 6.0
    assert from_text(int, "7/2") == 4 and from_text(Vector3, "1, 2*3, -4") == Vector3(1, 6, -4)
    for wrong in ("", "abc", "2**9", "1/0", "(1)(2)", "__import__('os')"):
        with pytest.raises(ValueError):
            from_text(float, wrong)


def test_editing_several_objects_at_once(editor):
    a, b = editor.insert(Part), editor.insert(Part)
    editor.set_property(a, "position", Vector3(1, 2, 3))
    editor.set_property(b, "position", Vector3(7, 8, 9))
    editor.select_many([a, b], a)
    editor.refresh()
    QApplication.processEvents()
    box = editor.properties.fields["position"].boxes[2]
    box.setText("20")
    box.editingFinished.emit()
    assert (a.position, b.position) == (Vector3(1, 2, 20), Vector3(7, 8, 20)), "only Z changed"
    editor.undo()
    assert (a.position.z, b.position.z) == (3, 9), "both in one undo step"
    editor.refresh()
    name = editor.properties.fields["name"]
    name.setText("Leader")
    name.editingFinished.emit()
    assert a.name == "Leader" and b.name != "Leader", "a name is for one object"
    QApplication.processEvents()
    drag(editor.properties.fields["size"].letters[0], 30)
    assert a.size.x == b.size.x > 2


def test_search_and_folding_in_properties(editor):
    editor.select(editor.game.workspace.find("Player"))
    QApplication.processEvents()
    panel = editor.properties

    def shown():
        return {name for name, field in panel.fields.items()
                if name != "name" and field.parentWidget().isVisibleTo(panel)}

    everything = shown()
    panel.search.setText("can col")
    assert shown() == {"can_collide"}
    panel.search.clear()
    assert shown() == everything
    panel.fold("Look")
    assert "color" not in shown() and "position" in shown()
    panel.search.setText("color")
    assert shown() == {"color"}, "a search looks in closed sections too"
    panel.search.clear()
    editor.refresh()
    assert "color" not in shown(), "stays closed"
    assert editor.settings.value("folded") == "Look"


def test_typing_goes_on_after_the_panel_is_rebuilt(editor):
    editor.activateWindow()
    editor.select(editor.game.workspace.find("Player"))
    QApplication.processEvents()
    first, second, _ = editor.properties.fields["size"].boxes
    first.setFocus()
    first.selectAll()
    QTest.keyClicks(first, "5")
    QTest.keyClick(first, Qt.Key_Tab)
    QApplication.processEvents()
    assert editor.selected.size.x == 5
    assert QApplication.focusWidget() is editor.properties.fields["size"].boxes[1]
    assert QApplication.focusWidget() is not second, "a new box took over the focus"


def test_tick_box_and_terrain_cells(editor):
    part = editor.insert(Part)
    QApplication.processEvents()
    box = editor.properties.fields["anchored"]
    assert isinstance(box, Check)
    QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(8, box.height() // 2))
    assert part.anchored
    land = editor.insert(Terrain)
    editor.select(land)
    QApplication.processEvents()
    field = editor.properties.fields["cells"]
    assert field.text() == str(land.cells), "a number, not the button for a table"


def test_numbers_field_keeps_text_it_cannot_split(editor):
    field = Numbers(Vector3, "position", "1, 2, 3")
    assert field.text() == "1, 2, 3"
    field.setText("nonsense")
    with pytest.raises(ValueError):
        from_text(Vector3, field.text())


# -- Explorer -----------------------------------------------------------------
def test_explorer_search_and_eyes(editor):
    tree, player = editor.explorer, editor.game.workspace.find("Player")
    tree.search.setText("play")
    visible = {node.name for node, item in tree.items.items() if not item.isHidden()}
    assert visible == {"Workspace", "Player"}
    tree.search.clear()
    assert not any(item.isHidden() for item in tree.items.values())
    editor.select(editor.game.workspace.find("Camera"))
    QApplication.processEvents()
    spot = tree.visualItemRect(tree.items[player])
    QTest.mouseClick(tree.viewport(), Qt.LeftButton,
                     pos=QPoint(tree.viewport().width() - 10, spot.center().y()))
    assert not player.visible and editor.selected.name == "Camera"
    QApplication.processEvents()
    spot = tree.visualItemRect(tree.items[player])
    QTest.mouseClick(tree.viewport(), Qt.LeftButton,
                     pos=QPoint(tree.viewport().width() - 10, spot.center().y()))
    assert player.visible


def test_undo_redo_and_stop_are_grey_when_they_would_do_nothing(editor):
    def usable():
        QApplication.processEvents()
        return [editor.actions_by_name[name].isEnabled() for name in ("Undo", "Redo", "Stop")]

    assert usable() == [False, False, False]
    editor.insert(Part)
    assert usable() == [True, False, False]
    editor.undo()
    assert usable() == [False, True, False]
    editor.play_here()
    assert usable() == [False, False, True]
    editor.stop()
    assert usable() == [False, True, False]


def test_play_and_stop_are_on_every_toolbar_tab(editor):
    from PySide6.QtWidgets import QToolButton
    corner = editor.ribbon.tabs.cornerWidget()
    for index in range(editor.ribbon.tabs.count()):
        editor.ribbon.tabs.setCurrentIndex(index)
        QApplication.processEvents()
        assert corner.isVisible()
    assert [b.text() for b in corner.findChildren(QToolButton)] == ["Play", "Play Here", "Stop"]
