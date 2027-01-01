"""The script editor: line numbers, highlighting, completion, indenting, finding and live
syntax checking."""

import ast
import builtins
import keyword
import re

from PySide6.QtCore import QRect, QSize, QStringListModel, Qt, QTimer
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QTextCursor, QTextFormat
from PySide6.QtWidgets import QCompleter, QLineEdit, QPlainTextEdit, QTextEdit, QWidget

from pyengine.core import Instance
from pyengine.runtime.native_scripts import HEADER

from . import members
from .highlighter import C_WORDS, CHighlighter, PythonHighlighter
from .theme import SCROLL_STYLE

INDENT = "    "
ENGINE_WORDS = ("game", "script", "wait", "require", "save_data", "load_data", "input", "math",
                "tween", "print", "find", "workspace", "gui", "scripts", "assets", "storage",
                "lighting", "connect", "clicked", "touched", "heartbeat", "before_step",
                "is_down", "key_down", "destroy", "clone", "grounded", "Vector2", "Vector3",
                "UDim2", "Color", "raycast", "find_path", "respawn", "follow", "move_to", "overlap", "tagged", "after", "every", "now", "mouse",
                "random", "lerp", "normalized", "distance", "cross", "dot", "length", "Part", "Character", "Water", "StaticCamera", "MeshPart", "Sprite", "PointLight", "Sound", "play")


def _words():
    found = set(ENGINE_WORDS) | set(keyword.kwlist)
    found.update(name for name in dir(builtins) if name.islower() and not name.startswith("_"))
    for name, kind in Instance.classes.items():
        found |= {name, *kind.properties()}
    return found


def _c_words():
    """(every word, what can follow engine->)"""
    engine = set(re.findall(r"\(\*(\w+)\)\(", HEADER.read_text(encoding="utf-8"))) | {"script"}
    return set(C_WORDS) | engine | {"engine", "start", "step"}, engine


def syntax_error(source):
    """(line, message) for the first syntax error, or None."""
    try:
        compile(source, "script", "exec", ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True)
    except SyntaxError as error:
        return error.lineno or 1, error.msg
    except ValueError as error:
        return 1, str(error)
    return None


class _Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)

    def sizeHint(self):
        return QSize(self.parentWidget().gutter_width(), 0)

    def paintEvent(self, event):
        self.parentWidget().paint_gutter(self, event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, editor, script):
        super().__init__()
        self.editor = editor
        self.script = script
        self.error = None
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(max(12, font.pointSize()))
        self.setFont(font)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        for bar in (self.verticalScrollBar(), self.horizontalScrollBar()):
            bar.setStyleSheet(SCROLL_STYLE)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.highlighter = None
        self._set_language()

        self.completer = QCompleter(self)
        self.completer.setModel(QStringListModel(self.completer))
        self.completer.setWidget(self)
        self.completer.activated.connect(self._complete)

        self.find_box = QLineEdit(self, placeholderText="Find, then Enter. Esc closes.")
        self.find_box.hide()
        self.find_box.returnPressed.connect(self.find_next)

        self._check_timer = QTimer(self, singleShot=True, interval=400)
        self._check_timer.timeout.connect(self.check)

        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(lambda _: self._fit_gutter())
        self.updateRequest.connect(lambda *_: self.gutter.update())
        self.cursorPositionChanged.connect(self._mark_lines)
        self.textChanged.connect(self._check_timer.start)
        self.setPlainText(script.source)
        self._fit_gutter()
        self.check()

    def _set_language(self):
        self.python = getattr(self.script, "language", "python") == "python"
        if self.highlighter is not None:
            self.highlighter.setDocument(None)
        self.highlighter = (PythonHighlighter if self.python else CHighlighter)(self.document())
        self.words, self.engine_words = (_words(), set()) if self.python else _c_words()

    # -- gutter and line marks --------------------------------------------
    def gutter_width(self):
        digits = len(str(max(1, self.blockCount())))
        return 16 + digits * self.fontMetrics().horizontalAdvance("9")

    def _fit_gutter(self):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        area = self.contentsRect()
        self.gutter.setGeometry(QRect(area.left(), area.top(), self.gutter_width(),
                                      area.height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_gutter()
        self.find_box.setGeometry(max(0, self.width() - 280), 6, 260, 28)

    def paint_gutter(self, gutter, event):
        painter = QPainter(gutter)
        painter.fillRect(event.rect(), self.palette().alternateBase())
        block = self.firstVisibleBlock()
        while block.isValid():
            box = self.blockBoundingGeometry(block).translated(self.contentOffset())
            if box.top() > event.rect().bottom():
                break
            number = block.blockNumber() + 1
            bad = self.error and self.error[0] == number
            painter.setPen(QColor("#ff6b6b" if bad else "#808691"))
            painter.drawText(0, round(box.top()), gutter.width() - 8, round(box.height()),
                             Qt.AlignRight, str(number))
            block = block.next()

    def _mark_lines(self):
        marks = []

        def mark(block, color):
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(color)
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            selection.cursor = QTextCursor(block)
            marks.append(selection)

        mark(self.textCursor().block(), QColor(128, 140, 160, 30))
        if self.error:
            block = self.document().findBlockByNumber(self.error[0] - 1)
            if block.isValid():
                mark(block, QColor(255, 80, 80, 55))
        self.setExtraSelections(marks)

    def check(self):
        self.error = syntax_error(self.toPlainText()) if self.python else None
        self.setToolTip(f"Line {self.error[0]}: {self.error[1]}" if self.error else "")
        if self.error and self.isVisible():
            self.editor.statusBar().showMessage(f"{self.script.name}, {self.toolTip()}")
        elif self.isVisible():
            self.editor.statusBar().clearMessage()
        self._mark_lines()
        self.gutter.update()

    def go_to_line(self, number):
        block = self.document().findBlockByNumber(max(0, number - 1))
        if block.isValid():
            self.setTextCursor(QTextCursor(block))
            self.centerCursor()
            self.setFocus()

    # -- editing ----------------------------------------------------------
    def commit(self):
        """Put typed text into the project, as one undo step."""
        if self.document().isModified():
            self.document().setModified(False)
            self.editor.set_property(self.script, "source", self.toPlainText())

    def reload(self):
        if self.python != (getattr(self.script, "language", "python") == "python"):
            self._set_language()
            self.check()
        if self.toPlainText() != self.script.source:
            self.setPlainText(self.script.source)

    def focusOutEvent(self, event):
        self.commit()
        super().focusOutEvent(event)

    def _selected_blocks(self):
        cursor = self.textCursor()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        block = self.document().findBlock(start)
        last = self.document().findBlock(end)
        if end > start and last.position() == end:  # nothing of the last line is selected
            last = last.previous()
        blocks = [block]
        while block != last and block.next().isValid():
            block = block.next()
            blocks.append(block)
        return blocks

    def _change_lines(self, change):
        """Replace each selected line with change(line), as one undo step."""
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        for block in self._selected_blocks():
            old = block.text()
            new = change(old)
            if new != old:
                edit.setPosition(block.position())
                edit.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                edit.insertText(new)
        edit.endEditBlock()

    def indent(self, back=False):
        if back:
            self._change_lines(lambda line: line[min(4, len(line) - len(line.lstrip(" "))):])
        else:
            self._change_lines(lambda line: INDENT + line if line.strip() else line)

    def toggle_comment(self):
        lines = [b.text() for b in self._selected_blocks() if b.text().strip()]
        if not lines:
            return
        sign = "#" if self.python else "//"
        if all(line.lstrip().startswith(sign) for line in lines):
            self._change_lines(lambda line: re.sub(rf"^(\s*){sign} ?", r"\1", line))
        else:
            column = min(len(line) - len(line.lstrip()) for line in lines)
            self._change_lines(
                lambda line: line[:column] + f"{sign} " + line[column:] if line.strip() else line)

    def find_next(self):
        wanted = self.find_box.text()
        if wanted and not self.find(wanted):
            self.moveCursor(QTextCursor.Start)  # carry on from the top
            self.find(wanted)

    # -- completion -------------------------------------------------------
    def _typed(self):
        line = self.textCursor().block().text()[:self.textCursor().positionInBlock()]
        return re.search(r"[A-Za-z_]\w*$|$", line).group()

    def _known_here(self):
        """(names that fit here, what is typed of one), or (None, "") for any word."""
        line = self.textCursor().block().text()[:self.textCursor().positionInBlock()]
        typed = self._typed()
        before = line[:len(line) - len(typed)]
        if not self.python:
            return (self.engine_words, typed) if before.endswith("->") else (None, "")
        rest = self.editor.game, self.script, self.toPlainText()
        names = members.names_in_find(line, *rest)
        if names is not None:
            return names, re.search(r"[^\"']*$", line).group()
        if before.endswith("."):
            return members.after_dot(before, *rest), typed
        return None, ""

    def suggest(self, forced=False):
        words, typed = self._known_here()
        if words is None:
            typed = self._typed()
            if not forced and len(typed) < 2:
                self.completer.popup().hide()
                return []
            words = self.words | set(re.findall(r"[A-Za-z_]\w{2,}", self.toPlainText()))
        self._replaces = len(typed)
        found = sorted((w for w in words
                        if w.lower().startswith(typed.lower()) and w != typed), key=str.lower)
        if not found:
            self.completer.popup().hide()
            return []
        self.completer.model().setStringList(found)
        popup = self.completer.popup()
        popup.setCurrentIndex(self.completer.model().index(0, 0))
        area = self.cursorRect()
        area.translate(self.gutter_width(), 4)
        area.setWidth(220)
        self.completer.complete(area)
        return found

    def _complete(self, word):
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, self._replaces)
        cursor.insertText(word)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        popup = self.completer.popup()
        if popup.isVisible() and key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab,
                                         Qt.Key_Escape, Qt.Key_Backtab):
            event.ignore()  # the completion list handles these
            return
        control = mods & Qt.ControlModifier
        if control and key == Qt.Key_Slash:
            self.toggle_comment()
        elif control and key == Qt.Key_F:
            self.find_box.show()
            self.find_box.setFocus()
            self.find_box.selectAll()
        elif key == Qt.Key_Escape and self.find_box.isVisible():
            self.find_box.hide()
        elif mods & Qt.MetaModifier and key == Qt.Key_Space:
            self.suggest(forced=True)
        elif key == Qt.Key_Backtab:
            self.indent(back=True)
        elif key == Qt.Key_Tab:
            if self.textCursor().hasSelection():
                self.indent()
            else:
                self.insertPlainText(INDENT)
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            line = self.textCursor().block().text()[:self.textCursor().positionInBlock()]
            indent = line[:len(line) - len(line.lstrip(" "))]
            if line.rstrip().endswith(":" if self.python else "{"):
                indent += INDENT
            elif self.python and re.match(r"\s*(return|pass|break|continue|raise)\b", line):
                indent = indent[:-4]
            self.insertPlainText("\n" + indent)
        else:
            super().keyPressEvent(event)
            text = event.text()
            if text and (text.isalnum() or text in "_.\"'>"):
                self.suggest()
            elif key != Qt.Key_Shift:
                popup.hide()
