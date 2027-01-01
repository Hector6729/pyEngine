import pytest

from pyengine.core import Folder, History


def test_undo_redo_property():
    history, item = History(), Folder("old")
    history.set(item, "name", "new")
    history.undo()
    assert item.name == "old"
    history.redo()
    assert item.name == "new"


def test_undo_remove_restores_position():
    history, root = History(), Folder()
    a, b, c = (Folder(n, parent=root) for n in "abc")
    history.remove(b)
    history.undo()
    assert root.children == (a, b, c)


def test_group_undoes_as_one_and_rolls_back_on_error():
    history, root, item = History(), Folder(), Folder("x")
    with history.group():
        history.move(item, root)
        history.set(item, "name", "y")
    history.undo()
    assert root.children == () and item.name == "x" and not history.can_undo
    with pytest.raises(TypeError):
        with history.group():
            history.set(item, "name", "z")
            history.set(item, "name", 5)
    assert item.name == "x" and not history.can_undo


def test_new_change_clears_redo():
    history, item = History(), Folder("a")
    history.set(item, "name", "b")
    history.undo()
    history.set(item, "name", "c")
    assert not history.can_redo
