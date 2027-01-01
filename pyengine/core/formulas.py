"""Spreadsheet formulas with their own parser. Cell text is never run as Python."""

import math
import re

MAX_ROWS, MAX_COLUMNS, MAX_LENGTH, MAX_DEPTH = 10_000, 702, 1000, 50

_REF = re.compile(r"([A-Z]{1,2})([1-9][0-9]{0,4})")
_TOKEN = re.compile(r"""\s*(?:
      (?P<number>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)
    | (?P<string>"[^"]*")
    | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
    | (?P<op><=|>=|<>|[-+*/^(),:=<>])
    )""", re.VERBOSE)


class Error(str):
    """A spreadsheet error value such as #DIV/0!"""


def column_name(index):
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def split_ref(ref):
    """'B3' -> (row 2, column 1). Raises ValueError for anything else."""
    match = _REF.fullmatch(ref)
    if not match:
        raise ValueError(f"{ref!r} is not a cell name like A1")
    column = 0
    for letter in match[1]:
        column = column * 26 + ord(letter) - 64
    row = int(match[2])
    if row > MAX_ROWS:
        raise ValueError(f"{ref!r} is beyond the last row")
    return row - 1, column - 1


def cell_name(row, column):
    return f"{column_name(column)}{row + 1}"


# -- parsing: produces nested tuples ------------------------------------------
class _Parser:
    def __init__(self, text):
        self.tokens, position, text = [], 0, text.rstrip()
        while position < len(text):
            match = _TOKEN.match(text, position)
            if not match:
                raise SyntaxError("unexpected character")
            self.tokens.append((match.lastgroup, match[match.lastgroup]))
            position = match.end()
        self.index = self.depth = 0

    def peek(self):
        return self.tokens[self.index][1] if self.index < len(self.tokens) else None

    def take(self, expected=None):
        if self.index >= len(self.tokens) or (expected and self.peek() != expected):
            raise SyntaxError("unexpected end or symbol")
        self.index += 1
        return self.tokens[self.index - 1]

    def expression(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise SyntaxError("too deeply nested")
        node = self.sum()
        while self.peek() in ("=", "<>", "<", ">", "<=", ">="):
            node = ("op", self.take()[1], node, self.sum())
        self.depth -= 1
        return node

    def sum(self):
        node = self.term()
        while self.peek() in ("+", "-"):
            node = ("op", self.take()[1], node, self.term())
        return node

    def term(self):
        node = self.power()
        while self.peek() in ("*", "/"):
            node = ("op", self.take()[1], node, self.power())
        return node

    def power(self):
        node = self.unary()
        while self.peek() == "^":
            self.take()
            node = ("op", "^", node, self.unary())
        return node

    def unary(self):
        sign = 1
        while self.peek() in ("+", "-"):
            if self.take()[1] == "-":
                sign = -sign
        node = self.atom()
        return node if sign == 1 else ("op", "-", ("value", 0.0), node)

    def atom(self):
        kind, text = self.take()
        if kind == "number":
            return ("value", float(text))
        if kind == "string":
            return ("value", text[1:-1])
        if text == "(":
            node = self.expression()
            self.take(")")
            return node
        if kind != "name":
            raise SyntaxError("unexpected symbol")
        name = text.upper()
        if self.peek() == "(":
            self.take()
            arguments = []
            while self.peek() != ")":
                arguments.append(self.expression())
                if self.peek() != ")":
                    self.take(",")
            self.take(")")
            return ("call", name, arguments)
        if not _REF.fullmatch(name):
            return ("value", Error("#NAME?"))
        if self.peek() == ":":
            self.take()
            return ("range", name, self.take()[1].upper())
        return ("ref", name)


def parse(text):
    """Parse the part after '='."""
    if len(text) > MAX_LENGTH:
        return ("value", Error("#ERROR!"))
    try:
        parser = _Parser(text)
        node = parser.expression()
        if parser.index != len(parser.tokens):
            raise SyntaxError("extra symbols")
    except (SyntaxError, RecursionError):
        return ("value", Error("#ERROR!"))
    return node


# -- evaluating ---------------------------------------------------------------
class _Failed(Exception):
    def __init__(self, code):
        self.code = Error(code)


def _number(value):
    if isinstance(value, Error):
        raise _Failed(value)
    if value is None:
        return 0.0
    if isinstance(value, str):
        raise _Failed("#VALUE!")
    return float(value)


def _numbers(values):
    for value in values:
        if isinstance(value, Error):
            raise _Failed(value)
    return [v for v in values if type(v) is float]


def _average(numbers):
    if not numbers:
        raise _Failed("#DIV/0!")
    return math.fsum(numbers) / len(numbers)


AGGREGATES = {
    "SUM": math.fsum,
    "AVERAGE": _average,
    "MIN": lambda n: min(n, default=0.0),
    "MAX": lambda n: max(n, default=0.0),
    "COUNT": lambda n: float(len(n)),
}


class Sheet:
    """Computes the values of a {cell name: text} mapping, caching as it goes."""

    def __init__(self, cells, rows=MAX_ROWS, columns=MAX_COLUMNS):
        self.cells, self.rows, self.columns = cells, rows, columns
        self._trees, self._values = {}, {}

    def _tree(self, ref):
        if ref not in self._trees:
            text = self.cells.get(ref, "")
            self._trees[ref] = parse(text[1:]) if text.startswith("=") else None
        return self._trees[ref]

    def _range(self, start, end):
        try:
            (r1, c1), (r2, c2) = split_ref(start), split_ref(end)
        except ValueError:
            raise _Failed("#REF!") from None
        if max(r1, r2) >= self.rows or max(c1, c2) >= self.columns:
            raise _Failed("#REF!")
        return [cell_name(r, c) for r in range(min(r1, r2), max(r1, r2) + 1)
                for c in range(min(c1, c2), max(c1, c2) + 1)]

    def _dependencies(self, ref):
        found, pending = set(), [self._tree(ref)]
        while pending:
            node = pending.pop()
            if node is None:
                continue
            if node[0] in ("ref", "range"):
                try:
                    found.update(self._range(node[1], node[-1]))
                except _Failed:
                    pass  # reported when evaluated
            elif node[0] == "op":
                pending += node[2:]
            elif node[0] == "call":
                pending += node[2]
        return found

    def value(self, ref):
        """None for empty, else float, str, bool or Error. Long chains do not recurse."""
        stack, active, needs = [ref], set(), {}
        while stack:
            current = stack[-1]
            if current in self._values:
                stack.pop()
                active.discard(current)
                continue
            if current not in active:
                active.add(current)
                needs[current] = self._dependencies(current)
                pending = [d for d in needs[current] if d not in self._values]
                if any(d in active for d in pending):
                    self._values[current] = Error("#CIRC!")
                    continue
                if pending:
                    stack += pending
                    continue
            if any(d not in self._values for d in needs[current]):
                self._values[current] = Error("#CIRC!")
            else:
                self._values[current] = self._compute(current)
        return self._values[ref]

    def _compute(self, ref):
        tree = self._tree(ref)
        if tree is None:
            text = self.cells.get(ref, "")
            try:
                number = float(text)
            except ValueError:
                return text or None
            return number if math.isfinite(number) else text
        try:
            result = self._eval(tree)
        except _Failed as failed:
            return failed.code
        except (OverflowError, ValueError):
            return Error("#NUM!")
        if type(result) is float and not math.isfinite(result):
            return Error("#NUM!")
        return 0.0 if result is None else result

    def _eval(self, node):
        kind = node[0]
        if kind == "value":
            if isinstance(node[1], Error):
                raise _Failed(node[1])
            return node[1]
        if kind == "ref":
            self._range(node[1], node[1])
            value = self._values[node[1]]
            if isinstance(value, Error):
                raise _Failed(value)
            return value
        if kind == "range":
            raise _Failed("#VALUE!")  # a range only makes sense inside a function
        if kind == "call":
            return self._call(node[1], node[2])
        op, left, right = node[1], self._eval(node[2]), self._eval(node[3])
        if op in ("=", "<>"):
            return (left == right) == (op == "=")
        a, b = _number(left), _number(right)
        if op == "/" and b == 0:
            raise _Failed("#DIV/0!")
        if op == "^":
            result = a ** b
            if isinstance(result, complex):
                raise _Failed("#NUM!")
            return result
        return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
                "/": lambda: a / b, "<": lambda: a < b, ">": lambda: a > b,
                "<=": lambda: a <= b, ">=": lambda: a >= b}[op]()

    def _call(self, name, arguments):
        if name in AGGREGATES:
            values = []
            for argument in arguments:
                if argument[0] == "range":
                    values += [self._values[r] for r in self._range(*argument[1:])]
                else:
                    values.append(self._eval(argument))
            return AGGREGATES[name](_numbers(values))
        if name == "IF" and len(arguments) == 3:
            chosen = arguments[1] if _number(self._eval(arguments[0])) else arguments[2]
            return self._eval(chosen)
        if name == "ROUND" and len(arguments) in (1, 2):
            values = [_number(self._eval(a)) for a in arguments]
            return float(round(values[0], int(values[1]) if len(values) > 1 else 0))
        if name == "ABS" and len(arguments) == 1:
            return abs(_number(self._eval(arguments[0])))
        raise _Failed("#NAME?" if name not in ("IF", "ROUND", "ABS") else "#VALUE!")


def show(value):
    if value is None:
        return ""
    if type(value) is bool:
        return "TRUE" if value else "FALSE"
    if type(value) is float:
        return format(value + 0.0, ".12g")
    return str(value)
