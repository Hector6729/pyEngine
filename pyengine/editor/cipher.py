"""Expert mode's codes for words. The Machine panel lists what each one stands for."""

import zlib

from PySide6.QtWidgets import QStyledItemDelegate

SEEN = {}  # code -> word


def code(word):
    found = f"§{zlib.crc32(word.encode()) & 0xffffff:06X}"
    SEEN[found] = word
    return found


def key():
    return "KEY " + " ".join(f"{c}={w.replace(' ', '_')}" for c, w in sorted(SEEN.items()))


class Coded(QStyledItemDelegate):
    """Paints a tree's rows in code; the items themselves keep their words."""

    def __init__(self, editor, show, parent):
        super().__init__(parent)
        self.editor, self.show = editor, show

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if self.editor.expert and index.column() == 0:
            option.text = self.show(index)
