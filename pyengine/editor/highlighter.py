import keyword
import re

from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat

# One pass, so a # inside a string is not a comment and vice versa.
_TOKEN = re.compile(
    r"""(?P<comment>\#.*)
      | (?P<triple>\"\"\"|''')
      | (?P<string>"(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'?)
      | (?P<number>\b\d+(?:\.\d+)?\b)
      | (?P<keyword>\b(?:""" + "|".join(keyword.kwlist) + r""")\b)
      | (?P<word>\w+)""", re.VERBOSE)
COLORS = {"comment": "#7d8590", "string": "#a5d6a7", "number": "#79c0ff", "keyword": "#ff7b72"}
_STATES = {'"""': 1, "\'\'\'": 2}


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.formats = {}
        for name, color in COLORS.items():
            self.formats[name] = QTextCharFormat()
            self.formats[name].setForeground(QColor(color))

    def highlightBlock(self, text):
        position = 0
        self.setCurrentBlockState(0)
        opened = {state: quote for quote, state in _STATES.items()}.get(self.previousBlockState())
        if opened:
            position = self._string(text, 0, 0, opened)
        while position is not None:
            match = _TOKEN.search(text, position)
            if not match:
                return
            kind = match.lastgroup
            if kind == "triple":
                position = self._string(text, match.start(), match.end(), match[0])
                continue
            if kind in self.formats:
                self.setFormat(match.start(), len(match[0]), self.formats[kind])
            position = match.end()

    def _string(self, text, start, search_from, quote):
        """Colour a triple-quoted string. None means it continues on the next line."""
        end = text.find(quote, search_from)
        if end < 0:
            self.setFormat(start, len(text) - start, self.formats["string"])
            self.setCurrentBlockState(_STATES[quote])
            return None
        self.setFormat(start, end + 3 - start, self.formats["string"])
        return end + 3


C_WORDS = ("auto break case char const continue default do double else enum extern float for goto "
           "if int long register return short signed sizeof static struct switch typedef union "
           "unsigned void volatile while bool true false NULL Node Engine").split()
_C_TOKEN = re.compile(
    r"""(?P<comment>//.*|/\*)
      | (?P<string>"(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'?)
      | (?P<number>\b\d+(?:\.\d+)?\w*)
      | (?P<keyword>^\s*\#\s*\w+|\b(?:""" + "|".join(C_WORDS) + r""")\b)
      | (?P<word>\w+)""", re.VERBOSE)


class CHighlighter(PythonHighlighter):
    def highlightBlock(self, text):
        position = 0
        self.setCurrentBlockState(0)
        if self.previousBlockState() == 1:  # inside /* ... */
            position = self._comment(text, 0, 0)
        while position is not None:
            match = _C_TOKEN.search(text, position)
            if not match:
                return
            if match[0] == "/*":
                position = self._comment(text, match.start(), match.end())
                continue
            if match.lastgroup in self.formats:
                self.setFormat(match.start(), len(match[0]), self.formats[match.lastgroup])
            position = match.end()

    def _comment(self, text, start, search_from):
        end = text.find("*/", search_from)
        stop = len(text) if end < 0 else end + 2
        self.setFormat(start, stop - start, self.formats["comment"])
        if end < 0:
            self.setCurrentBlockState(1)
            return None
        return stop
