window = game.gui.find("Sheet")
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
