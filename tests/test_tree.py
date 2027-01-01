import subprocess
import sys

import pytest
from conftest import Gadget

from pyengine.core import Color, Folder, Game, Signal, Vector3


def test_properties_check_types():
    part = Gadget()
    part.size = 2
    assert part.size == 2.0 and type(part.size) is float
    for bad in ("big", True, None):
        with pytest.raises(TypeError):
            part.size = bad
    with pytest.raises(ValueError):
        part.size = float("nan")
    with pytest.raises(AttributeError):
        part.colour = Color(1, 2, 3)
    with pytest.raises(ValueError):
        Color(256, 0, 0)


def test_changed_fires_only_on_real_change():
    part, seen = Gadget(), []
    part.changed.connect(seen.append)
    part.size = 1.0
    part.size = 3.0
    assert seen == ["size"]


def test_broken_handler_does_not_stop_others(monkeypatch):
    errors, seen, signal = [], [], Signal()
    monkeypatch.setattr(Signal, "error_handler", errors.append)

    @signal.connect
    def broken():
        raise KeyError("x")

    signal.connect(lambda: seen.append(1))
    signal.fire()
    assert seen == [1] and len(errors) == 1


def test_tree_move_and_find():
    a, b = Folder("a"), Folder("b")
    child = Folder("c", parent=a)
    child.parent = b
    assert a.children == () and b.children == (child,)
    assert b.find("c") is child
    with pytest.raises(ValueError):
        b.parent = child


def test_services_are_fixed():
    game = Game()
    assert [c.name for c in game.children] == [
        "Workspace", "Lighting", "Gui", "Scripts", "Storage", "Assets"]
    with pytest.raises(ValueError):
        game.gui.parent = game.workspace
    with pytest.raises(ValueError):
        game.gui.destroy()


def test_destroy_removes_whole_branch():
    game = Game()
    folder = Folder(parent=game.workspace)
    part = Gadget(parent=folder)
    folder.destroy()
    assert game.workspace.children == ()
    with pytest.raises(RuntimeError):
        part.size = 5


def test_clone_is_independent_and_remaps_references():
    game = Game()
    a = Gadget("a", parent=game.workspace, position=Vector3(1, -3, 2))
    Gadget("b", parent=game.workspace, target=a)
    copy = game.clone()
    copy_a, copy_b = copy.workspace.children
    assert copy_b.target is copy_a and copy_a.id != a.id
    copy_a.position = Vector3()
    assert a.position == Vector3(1, -3, 2)
    with pytest.raises(ValueError):
        copy.gui.destroy()


def test_core_needs_no_qt_or_opengl():
    code = ("import sys, pyengine.core;"
            "print([m for m in sys.modules if m.split('.')[0] in ('PySide6','moderngl')])")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"
