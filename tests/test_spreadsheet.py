import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import (Button, DataGrid, Frame, Game, Layout, UDim2, Window,  # noqa: E402
                           load_project, save_project)
from pyengine.editor.code_editor import CodeEditor  # noqa: E402
from pyengine.editor.main_window import Editor  # noqa: E402
from pyengine.player.app import start  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1] / "examples" / "spreadsheet"


def app():
    return QApplication.instance() or QApplication([])


def open_sheet():
    app()
    game, _ = load_project(PROJECT)
    output = []
    view, runtime = start(game, output.append)
    app().processEvents()
    window = game.gui.find("Sheet")
    return (game, view, runtime, output,
            {n: view.widgets[window.find(n)] for n in ("Grid", "Formula", "Toolbar")})


def shown(grid, row, column):
    return grid.model().index(row, column).data()


def test_sum_updates_as_you_type_and_is_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("PYENGINE_DATA", str(tmp_path))
    game, view, runtime, output, w = open_sheet()
    assert shown(w["Grid"], 4, 1) == "39.5"
    w["Grid"].setCurrentIndex(w["Grid"].model().index(1, 1))
    assert w["Formula"].text() == "12.5"
    w["Formula"].selectAll()
    QTest.keyClicks(w["Formula"], "100")
    QTest.keyClick(w["Formula"], Qt.Key_Return)
    assert shown(w["Grid"], 4, 1) == "127"
    save = view.widgets[game.gui.find("Sheet").find("Toolbar").find("Save")]
    save.click()
    runtime.stop()
    view.close()
    assert output == []

    _, view, runtime, output, w = open_sheet()
    assert shown(w["Grid"], 4, 1) == "127" and output == []
    runtime.stop()
    view.close()


def test_only_visible_cells_are_computed():
    app()
    game = Game()
    window = Window("W", game.gui)
    grid = DataGrid("G", window, rows=10000, columns=26)
    view, runtime = start(game, print)
    app().processEvents()
    view.widgets[grid].grab()
    assert len(grid._sheet()._values) < 500
    runtime.stop()
    view.close()


def test_layout_arranges_and_follows_changes():
    app()
    game = Game()
    window = Window("W", game.gui, width=200, height=200)
    frame = Frame("F", window, size=UDim2(0, 100, 0, 100))
    a = Button("a", frame, size=UDim2(0, 10, 0, 20))
    b = Button("b", frame, size=UDim2(0, 10, 0, 30))
    view, runtime = start(game, print)
    layout = Layout("L", frame, padding=5)

    def box(node):
        return view.widgets[node].geometry().getRect()

    assert box(a) == (5, 5, 90, 20) and box(b) == (5, 30, 90, 30)
    a.visible = False
    assert box(b) == (5, 5, 90, 30)
    a.visible = True
    layout.direction, layout.fill = "horizontal", True
    assert box(a) == (5, 5, 42, 90) and box(b) == (52, 5, 42, 90)
    layout.destroy()
    assert box(a) == (0, 0, 10, 20)
    runtime.stop()
    view.close()


def test_editor_edits_cells_with_undo(tmp_path):
    app()
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    grid = editor.insert(DataGrid)
    dialog, table = editor.cell_dialog(grid)
    table.model().setData(table.model().index(0, 0), "=1+1")
    assert grid.text_at("A1") == "2"
    save_project(editor.game, tmp_path / "p")
    loaded = load_project(tmp_path / "p")[0]
    assert loaded.gui.find("Window").find("DataGrid").cells == {"A1": "=1+1"}
    editor.undo()
    assert grid.cells == {}
    editor.saved_state = editor.history.state
    dialog.close()
    editor.close()


def test_highlighting_and_line_numbers(tmp_path):
    app()
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    script = editor.game.scripts.find("Main")
    script.source = 'x = "#"  # note\ns = """\ndef\n"""\nif x: pass\n'
    tab = editor.open_script(script)
    assert isinstance(tab, CodeEditor) and tab.gutter_width() > 0 and not editor.dirty

    def colours(line):
        block = tab.document().findBlockByNumber(line)
        return [(r.start, r.length, r.format.foreground().color().name())
                for r in block.layout().formats()]

    app().processEvents()
    assert colours(0) == [(4, 3, "#a5d6a7"), (9, 6, "#7d8590")]
    assert colours(2) == [(0, 3, "#a5d6a7")]
    assert colours(4)[0] == (0, 2, "#ff7b72")
    editor.close()
