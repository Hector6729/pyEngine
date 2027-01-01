"""On-screen objects. These hold data only; runtime/gui_qt.py draws them."""

import re
from collections.abc import Mapping
from types import MappingProxyType

from .formulas import MAX_COLUMNS, MAX_ROWS, Sheet, show, split_ref
from .instance import Instance
from .property import Property
from .signal import Event
from .types import Color, UDim2


class HexColor(Property):
    """"#rrggbb", or empty for the usual look."""

    def __init__(self):
        super().__init__(str, "")

    def check(self, value):
        if isinstance(value, Color):
            value = "#{:02x}{:02x}{:02x}".format(*value)
        value = super().check(value)
        if value and not re.fullmatch("#[0-9a-fA-F]{6}", value):
            raise ValueError(f"{self.name} looks like #ff8800")
        return value


class GuiObject(Instance):
    position = Property(UDim2, UDim2())
    size = Property(UDim2, UDim2(0, 100, 0, 30))
    visible = Property(bool, True)
    enabled = Property(bool, True)  # off: grey, and does not react
    tooltip = Property(str, "")  # shown when the mouse rests on it
    z_index = Property(int, 0)  # higher ones cover lower ones
    transparency = Property(float, 0.0)  # 0 solid to 1 invisible
    text_size = Property(int, 14)
    bold = Property(bool, False)
    background = HexColor()
    text_color = HexColor()
    corner_radius = Property(int, 0)
    border_color = HexColor()
    border_width = Property(int, 1)


class Window(Instance):
    title = Property(str, "PyEngine")
    width = Property(int, 400)
    height = Property(int, 300)
    background = HexColor()
    resizable = Property(bool, True)
    fullscreen = Property(bool, False)
    show_world = Property(bool, False)  # draw the 2D world behind this window's objects
    key_pressed = Event()


class Frame(GuiObject):
    pass


class Label(GuiObject):
    text = Property(str, "")
    align = Property(str, "left", choices=("left", "center", "right"))
    vertical_align = Property(str, "center", choices=("top", "center", "bottom"))
    wrap = Property(bool, False)  # long text goes on in the next line


class Button(GuiObject):
    text = Property(str, "Button")
    image = Property(str, "")  # a picture in the assets folder, in front of the text
    hover_color = HexColor()  # under the mouse; empty is a little lighter than the background
    clicked = Event()


class TextBox(GuiObject):
    text = Property(str, "")
    placeholder = Property(str, "")
    align = Property(str, "left", choices=("left", "center", "right"))
    multiline = Property(bool, False)  # several lines; then Ctrl+Enter submits
    read_only = Property(bool, False)
    password = Property(bool, False)  # shows dots
    max_length = Property(int, 0)  # 0: as long as you like
    submitted = Event()


class CheckBox(GuiObject):
    text = Property(str, "Option")
    checked = Property(bool, False)
    toggled = Event()


class Slider(GuiObject):
    size = Property(UDim2, UDim2(0, 160, 0, 24))
    value = Property(float, 50.0)
    minimum = Property(float, 0.0)
    maximum = Property(float, 100.0)
    step = Property(float, 0.0)  # it only stops at whole steps; 0 is anywhere
    vertical = Property(bool, False)
    moved = Event()


class ProgressBar(GuiObject):
    size = Property(UDim2, UDim2(0, 160, 0, 20))
    value = Property(float, 50.0)
    minimum = Property(float, 0.0)
    maximum = Property(float, 100.0)
    show_text = Property(bool, True)
    bar_color = HexColor()


class ImageLabel(GuiObject):
    size = Property(UDim2, UDim2(0, 100, 0, 100))
    image = Property(str, "")  # a picture in the assets folder
    fit = Property(str, "stretch", choices=("stretch", "fit", "fill"))  # fit keeps its shape


class Cells(Property):
    """{cell name: text}. Read-only: assign a new mapping, or use DataGrid.set."""

    def __init__(self):
        super().__init__(dict, MappingProxyType({}))

    def check(self, value):
        if not isinstance(value, Mapping):
            raise TypeError("cells expects a mapping such as {'A1': '5'}")
        for ref, text in value.items():
            split_ref(ref)
            if type(text) is not str:
                raise TypeError("cell contents must be text")
        return MappingProxyType({k: v for k, v in value.items() if v})


class Count(Property):
    def __init__(self, default, maximum):
        super().__init__(int, default)
        self.maximum = maximum

    def check(self, value):
        value = super().check(value)
        if not 1 <= value <= self.maximum:
            raise ValueError(f"{self.name} must be from 1 to {self.maximum}")
        return value


class DataGrid(GuiObject):
    """A spreadsheet-style table. Text starting with = is a formula."""

    size = Property(UDim2, UDim2(0, 320, 0, 200))
    rows = Count(20, MAX_ROWS)
    columns = Count(8, MAX_COLUMNS)
    cells = Cells()
    cell_selected = Event()
    edited = Event()

    def _inside(self, ref):
        row, column = split_ref(ref)
        if row >= self.rows or column >= self.columns:
            raise ValueError(f"{ref} is outside this grid")

    def get(self, ref):
        """The text typed into a cell."""
        self._inside(ref)
        return self.cells.get(ref, "")

    def set(self, ref, text):
        self._inside(ref)
        if text != self.get(ref):
            self.cells = {**self.cells, ref: str(text)}
            self.edited.fire(ref)

    def _sheet(self):
        key = (self.cells, self.rows, self.columns)
        cached = getattr(self, "_cache", None)
        if cached is None or cached[0][0] is not key[0] or cached[0][1:] != key[1:]:
            cached = self._cache = (key, Sheet(*key))
        return cached[1]

    def value(self, ref):
        """The computed value: None, a number, text, True/False or an error."""
        self._inside(ref)
        return self._sheet().value(ref)

    def text_at(self, ref):
        """The computed value as shown on screen."""
        return show(self.value(ref))


class Layout(Instance):
    """Arranges its parent's other GUI objects in a row, a column or a grid."""

    direction = Property(str, "vertical", choices=("vertical", "horizontal", "grid"))
    columns = Property(int, 3)  # of a grid
    align = Property(str, "start", choices=("start", "center", "end"))  # when there is room left
    padding = Property(int, 4)
    fill = Property(bool, False)
