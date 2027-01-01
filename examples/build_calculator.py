"""Creates examples/calculator. Run again after changing this file."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from pyengine.core import (Button, Game, Label, ModuleScript, Script, UDim2, Window,
                           save_project)

LOGIC = '''"""Calculator logic. No eval: each key is handled explicitly."""

OPERATORS = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: a / b,
}
MAX_DIGITS = 15


class Calculator:
    def __init__(self):
        self.clear()

    def clear(self):
        self.display = "0"
        self.total = None
        self.operator = None
        self.fresh = True  # the next digit starts a new number

    def press(self, key):
        if key == "C":
            self.clear()
        elif self.display == "Error":
            if key.isdigit() or key == ".":
                self.clear()
                self.press(key)
        elif key.isdigit():
            if self.fresh or self.display == "0":
                self.display = key
            elif len(self.display) < MAX_DIGITS:
                self.display += key
            self.fresh = False
        elif key == ".":
            if self.fresh:
                self.display = "0."
            elif "." not in self.display:
                self.display += "."
            self.fresh = False
        elif key in OPERATORS:
            if not self.fresh:
                self._finish()
            elif self.operator is None:
                self.total = float(self.display)
            if self.display != "Error":
                self.operator = key
                self.fresh = True
        elif key == "=":
            self._finish()
            self.operator = None
            self.fresh = True
        return self.display

    def _finish(self):
        value = float(self.display)
        if self.operator is not None:
            try:
                value = OPERATORS[self.operator](self.total, value)
                if abs(value) == float("inf"):
                    raise OverflowError
            except (ZeroDivisionError, OverflowError):
                self.clear()
                self.display = "Error"
                return
        self.total = value
        self.display = format(value + 0.0, ".12g")
'''

MAIN = '''window = game.gui.find("Calculator")
display = window.find("Display")
calculator = require(game.scripts.find("Logic")).Calculator()


def press(key):
    display.text = calculator.press(key)


for item in window.children:
    if item.class_name == "Button":
        item.clicked.connect(lambda key=item.name: press(key))

KEYS = {"Enter": "=", "Escape": "C", "c": "C"}
window.key_pressed.connect(lambda key: press(KEYS.get(key, key)))
'''

ROWS = [["C"], ["7", "8", "9", "/"], ["4", "5", "6", "*"], ["1", "2", "3", "-"],
        ["0", ".", "=", "+"]]


def build():
    game = Game("Calculator")
    window = Window("Calculator", game.gui, title="Calculator", width=320, height=440)
    Label("Display", window, text="0", align="right", text_size=36,
          position=UDim2(0, 8, 0, 8), size=UDim2(1, -16, 0.2, -8))
    for row, keys in enumerate(ROWS):
        share = 1 / len(keys)
        for column, key in enumerate(keys):
            Button(key, window, text=key, text_size=22,
                   position=UDim2(column * share, 4, 0.2 + row * 0.16, 4),
                   size=UDim2(share, -8, 0.16, -8))
    ModuleScript("Logic", game.scripts, source=LOGIC)
    Script("Main", game.scripts, source=MAIN)
    return game


if __name__ == "__main__":
    save_project(build(), HERE / "calculator")
    print("saved", HERE / "calculator")
