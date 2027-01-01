"""The command bar: run a line of Python on the open project, as one undo step."""

import math
import random

from PySide6.QtWidgets import QLineEdit

from pyengine import core
from pyengine.core import Instance


def snapshot(root):
    """Everything needed to put the tree back: {object: (children, property values)}."""
    return {node: (node.children, {k: getattr(node, k) for k in node.properties()})
            for node in (root, *root.descendants())}


def restore(state):
    for node, (children, _) in state.items():  # parents come before their children
        for child in node.children:
            if child not in children:
                child._move(None)
        for index, child in enumerate(children):
            if child.parent is not node:
                child._move(node, index)
    for node, (_, values) in state.items():
        for name, value in values.items():
            if getattr(node, name) != value:
                setattr(node, name, value)


def run(game, history, code, names, output):
    """Run code; record whatever it changed. Errors are reported and undone."""
    before = snapshot(game)
    real = Instance._destroy_tree
    Instance._destroy_tree = lambda self: None  # only detach, so that undo can bring it back
    scope = {"game": game, "math": math, "random": random,
             "print": lambda *a: output(" ".join(map(str, a))),
             **{n: getattr(core, n) for n in core.__all__}, **names}
    try:
        try:
            value = eval(compile(code, "command", "eval"), scope)
            if value is not None:
                output(repr(value))
        except SyntaxError:
            exec(compile(code, "command", "exec"), scope)
    except Exception as error:
        restore(before)
        output(f"Error: {type(error).__name__}: {error}")
        return False
    finally:
        Instance._destroy_tree = real
    after = snapshot(game)
    if after != before:
        with history.group():
            history._record(lambda: restore(before), lambda: restore(after))
    return True


class CommandBar(QLineEdit):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.past, self.at = [], 0
        self.setPlaceholderText("Run Python on the project, e.g.  selected.color = Color(255,0,0)")
        self.returnPressed.connect(self.submit)

    def submit(self):
        code = self.text().strip()
        if not code:
            return
        editor = self.editor
        self.past.append(code)
        self.at = len(self.past)
        editor.log(f"--- > {code}")
        editor.commit_scripts()
        if run(editor.game, editor.history, code,
               {"selected": editor.selected, "selection": [editor.selected, *editor.others]},
               editor.log):
            self.clear()
        if editor.selected is not None and editor.selected is not editor.game \
                and editor.selected.parent is None:
            editor.selected, editor.others = None, []
        editor.refresh_later()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (0x01000013, 0x01000015) and self.past:  # up, down
            step = -1 if key == 0x01000013 else 1
            self.at = max(0, min(len(self.past), self.at + step))
            self.setText(self.past[self.at] if self.at < len(self.past) else "")
        else:
            super().keyPressEvent(event)
