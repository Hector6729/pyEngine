"""Run with: python examples/core_demo.py"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pyengine.core import Folder, Game, History, load_project, save_project


def show(node, depth=0):
    print("  " * depth + f"{node.name} ({node.class_name})")
    for child in node.children:
        show(child, depth + 1)


game = Game("Demo")
history = History()
history.move(Folder("Levels"), game.workspace)
with tempfile.TemporaryDirectory() as folder:
    save_project(game, folder)
    show(load_project(folder)[0])
history.undo()
print("after undo:", len(game.workspace.children), "objects in Workspace")
