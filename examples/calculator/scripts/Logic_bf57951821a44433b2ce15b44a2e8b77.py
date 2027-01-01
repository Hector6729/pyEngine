"""Calculator logic. No eval: each key is handled explicitly."""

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
