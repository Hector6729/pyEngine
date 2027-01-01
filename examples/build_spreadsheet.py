"""Creates examples/spreadsheet. Run again after changing this file."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from pyengine.core import (Button, DataGrid, Frame, Game, Label, Layout, Script, TextBox,
                           UDim2, Window, save_project)

MAIN = '''window = game.gui.find("Sheet")
formula = window.find("Formula")
grid = window.find("Grid")
toolbar = window.find("Toolbar")
status = toolbar.find("Status")
current = "A1"

saved = load_data("cells")
if saved is not None:
    grid.cells = saved


def select(ref):
    global current
    current = ref
    formula.text = grid.get(ref)


def enter():
    grid.set(current, formula.text)


def edited(ref):
    if ref == current:
        formula.text = grid.get(ref)
    status.text = "Not saved"


def save():
    save_data("cells", dict(grid.cells))
    status.text = "Saved"


grid.cell_selected.connect(select)
grid.edited.connect(edited)
formula.submitted.connect(enter)
toolbar.find("Save").clicked.connect(save)
select("A1")
'''

CELLS = {"A1": "Item", "B1": "Cost", "A2": "Paint", "B2": "12.5", "A3": "Brushes", "B3": "7",
         "A4": "Canvas", "B4": "20", "A5": "Total", "B5": "=SUM(B2:B4)"}


def build():
    game = Game("Spreadsheet")
    window = Window("Sheet", game.gui, title="Spreadsheet", width=700, height=460)
    TextBox("Formula", window, placeholder="Value, or a formula like =SUM(B2:B4)",
            position=UDim2(0, 8, 0, 8), size=UDim2(1, -16, 0, 28))
    DataGrid("Grid", window, rows=100, columns=26, cells=CELLS,
             position=UDim2(0, 8, 0, 44), size=UDim2(1, -16, 1, -96))
    toolbar = Frame("Toolbar", window, position=UDim2(0, 8, 1, -44), size=UDim2(1, -16, 0, 36))
    Layout("Layout", toolbar, direction="horizontal", padding=4)
    Button("Save", toolbar, text="Save", size=UDim2(0, 100, 0, 28))
    Label("Status", toolbar, size=UDim2(0, 200, 0, 28))
    Script("Main", game.scripts, source=MAIN)
    return game


if __name__ == "__main__":
    save_project(build(), HERE / "spreadsheet")
    print("saved", HERE / "spreadsheet")
