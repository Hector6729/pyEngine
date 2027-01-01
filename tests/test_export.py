import pytest

from pyengine.core import Game, ModuleScript, Script
from pyengine.export import ExportError, export, safe_name, script_imports


def test_finds_what_scripts_import():
    game = Game()
    Script("a", game.scripts, source="import random, os.path\nfrom statistics import mean\n"
                                     "await wait(1)")
    ModuleScript("b", game.scripts, source="def f():\n    import csv")
    assert script_imports(game) == ["csv", "os.path", "random", "statistics"]
    Script("broken", game.scripts, source="def (")
    with pytest.raises(ExportError, match="broken"):
        script_imports(game)


def test_app_names_cannot_leave_the_output_folder():
    assert safe_name("../../My Game!") == "My Game"
    assert safe_name("...") == "Game"


def test_will_not_replace_a_folder_it_did_not_make(tmp_path):
    pytest.importorskip("PyInstaller")
    from pathlib import Path
    import sys
    mine = tmp_path / ("calculator.app" if sys.platform == "darwin" else "calculator")
    mine.mkdir()
    (mine / "keep.txt").write_text("x")
    with pytest.raises(ExportError, match="not made by PyEngine"):
        export(Path(__file__).parents[1] / "examples" / "calculator", tmp_path)
    assert (mine / "keep.txt").read_text() == "x"
