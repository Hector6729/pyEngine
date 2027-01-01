"""The bar across the top: tabs of buttons, many of which open a menu of choices."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QColorDialog, QFrame, QHBoxLayout, QMenu, QTabWidget, QToolBar,
                               QToolButton, QWidget)

from pyengine.core import Color, Part, Sprite, Terrain

from .icons import button_icon, icon_for
from .theme import CORNER_STYLE
from .toolbox import GROUPS, group_fits

SHAPES = {"Block": "box", "Ball": "sphere", "Cylinder": "cylinder", "Wedge": "wedge"}
COLOURS = {"White": (242, 243, 243), "Grey": (163, 162, 165), "Black": (27, 42, 53),
           "Red": (196, 40, 28), "Orange": (218, 133, 65), "Yellow": (245, 205, 48),
           "Green": (75, 151, 75), "Blue": (13, 105, 172), "Purple": (107, 50, 124),
           "Pink": (255, 102, 204), "Brown": (124, 92, 70)}
HILLS = {"Gentle": 5.0, "Hills": 10.0, "Mountains": 26.0}
BRUSHES = {"Small": 4.0, "Medium": 8.0, "Large": 16.0, "Huge": 32.0}
SHORT = {"New App": "New", "Group into Model": "Group"}


def swatch(colour, pattern=Qt.NoBrush, ink="black"):
    picture = QPixmap(28, 28)
    picture.setDevicePixelRatio(2)
    picture.fill(QColor(*colour))
    painter = QPainter(picture)
    painter.fillRect(0, 0, 14, 14, QBrush(QColor(ink), pattern))
    painter.end()
    return QIcon(picture)


# How each material looks in the menu: its colour, and a pattern over it.
MATERIALS = {
    "plastic": ((163, 162, 165),), "metal": ((120, 126, 138), Qt.Dense6Pattern, "#dfe4ee"),
    "neon": ((90, 255, 180),), "glass": ((170, 215, 245), Qt.FDiagPattern, "white"),
    "wood": ((150, 100, 60), Qt.HorPattern, "#6b4020"),
    "brick": ((165, 75, 60), Qt.CrossPattern, "#d8c8b8"),
    "concrete": ((140, 140, 140), Qt.Dense6Pattern, "#6e6e6e"),
    "grass": ((80, 150, 70), Qt.Dense5Pattern, "#2f6b2a"),
    "sand": ((215, 195, 140), Qt.Dense6Pattern, "#a58a55"),
    "grid": ((95, 100, 112), Qt.CrossPattern, "#c3c9d4")}


class _Tabs(QTabWidget):
    """Shows only the icons when the window is too narrow for the words too."""

    def __init__(self):
        super().__init__()
        self.buttons, self.small, self.full = [], False, 0
        self.expert = False  # icons only, however wide the window

    def minimumSizeHint(self):
        return QSize(420, super().minimumSizeHint().height())

    def fit(self):
        if not self.small:
            self.full = max(self.widget(i).sizeHint().width() for i in range(self.count()))
        small = self.expert or self.width() < self.full
        if small != self.small or self.expert:
            self.small = small
            for button in self.buttons:
                button.setToolButtonStyle(Qt.ToolButtonTextOnly if self.expert else
                                          Qt.ToolButtonIconOnly if small
                                          else Qt.ToolButtonTextUnderIcon)
                button.setMinimumSize(30 if small else 52, 48)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Ribbon:
    def __init__(self, editor):
        self.editor = editor
        self.tabs = _Tabs()
        self.tab_words = []
        self.tabs.setObjectName("Ribbon")
        self.tabs.setStyleSheet("QTabWidget#Ribbon::pane { border: 0; background: #24272e; }"
                                "QTabWidget#Ribbon > QStackedWidget > QWidget { background: #24272e; }"
                                "QTabBar::tab { padding: 5px 16px; background: #24272e; color: #e3e6eb;"
                                " border: 0; border-bottom: 2px solid transparent; }"
                                "QTabBar::tab:selected { background: #2c3038;"
                                " border-bottom: 2px solid #3d8bfd; }")
        self.only_3d = []  # widgets that make no sense outside a 3D game
        self.only_games = []  # and outside any game
        self.editing = []  # buttons that change the project: off while it plays
        self.groups = []  # (title, menu action) hidden when the project has no use for it
        self.modes = {}  # what dragging does -> its button
        self.menus = {}  # button text -> its menu
        self.buttons = {}  # text -> button
        bar = QToolBar("Main")
        bar.setObjectName("Main")
        bar.setMovable(False)
        bar.addWidget(self.tabs)
        editor.addToolBar(bar)
        self._corner()
        self._home()
        self._model()
        self._terrain()
        self._test()
        self._view()
        self.tabs.setFixedHeight(92)
        self.show_mode("position")

    # -- building blocks --------------------------------------------------
    def _page(self, title):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(2)
        row.setAlignment(Qt.AlignLeft)
        self.tabs.addTab(page, title)
        self.tab_words.append(title)
        return row

    def _line(self, row):
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setStyleSheet("color: #555;")
        row.addWidget(line)
        return line

    def encode(self, on, kind):
        """Expert mode: codes in place of words and pictures."""
        self.tabs.expert = on
        for number, button in enumerate(self.tabs.buttons):
            word = button.property("word") or button.text()
            button.setProperty("word", word)
            action = button.defaultAction()
            code = f"x{number:02X}"
            if action is None:
                button.setText(code if on else word)
            else:
                name = action.property("word") or action.text()
                action.setIconText(code if on else SHORT.get(name, name))
                keys = action.shortcut().toString(QKeySequence.NativeText)
                action.setToolTip(code if on else f"{name}  {keys}".strip())
        self.show_for(kind)  # which also measures the buttons again

    def _button(self, row, text, icon=None):
        button = QToolButton()
        button.setText(text)
        button.setFocusPolicy(Qt.NoFocus)
        button.setIconSize(QSize(20, 20))
        button.setMinimumSize(52, 48)
        icon = icon or button_icon(text.removesuffix(" ▾"))
        if icon is not None:
            button.setIcon(icon)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        row.addWidget(button)
        self.buttons.setdefault(text, button)
        self.tabs.buttons.append(button)
        if text.removesuffix(" ▾") not in self.editor.actions_by_name:
            button.setToolTip(text.removesuffix(" ▾"))
            self.editing.append(button)
        return button

    def _actions(self, row, *names):
        """Buttons for actions the menu bar already has."""
        for name in names:
            action = self.editor.actions_by_name[name]
            button = self._button(row, name)
            if action.icon().isNull() and button_icon(name):
                action.setIcon(button_icon(name))
                action.setIconVisibleInMenu(False)
            button.setDefaultAction(action)
            if not action.icon().isNull():
                button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            action.setIconText(SHORT.get(name, name))
            keys = action.shortcut().toString(QKeySequence.NativeText)
            action.setToolTip(f"{name}  {keys}".strip())

    def _menu(self, row, text, choices, icon=None):
        """choices: [(label, function, icon or None)], or (label, [choices]) for a submenu."""
        button = self._button(row, text + " ▾", icon)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setStyleSheet("QToolButton::menu-indicator { image: none; }")  # text has ▾
        menu = self.menus[text] = QMenu(button)

        def fill(into, items):
            for label, what, *picture in items:
                if isinstance(what, list):
                    fill(into.addMenu(label), what)
                    continue
                action = into.addAction(label)
                if picture and picture[0] is not None:
                    action.setIcon(picture[0])
                action.triggered.connect(lambda _=False, f=what: f())

        fill(menu, choices)
        button.setMenu(menu)
        return button

    # -- what the buttons do ----------------------------------------------
    def parts(self, name="anchored"):
        """The selected Parts, or Sprites too for what both have."""
        return [n for n in dict.fromkeys((self.editor.selected, *self.editor.others))
                if isinstance(n, (Part, Sprite)) and name in n.properties()]

    def set_parts(self, name, value):
        """Change one property of every selected Part, as one undo step."""
        parts = [p for p in self.parts(name)
                 if value in (p.properties()[name].choices or (value,))]  # not grass on Water
        if not parts:
            self.editor.log("Select a Sprite first." if self.editor.project_type == "2d"
                            else "Select a Part first.")
            return
        with self.editor.history.group():
            for part in parts:
                self.editor.set_property(part, name, value)

    def toggle_parts(self, name):
        parts = self.parts(name)
        self.set_parts(name, not getattr(parts[0], name) if parts else True)

    def pick_colour(self):
        chosen = QColorDialog.getColor(parent=self.editor)
        if chosen.isValid():
            self.set_parts("color", Color(chosen.red(), chosen.green(), chosen.blue()))

    def insert_part(self, shape):
        node = self.editor.insert(Part, self.editor.game.workspace)
        if node is not None and shape != "box":
            self.editor.set_property(node, "shape", shape)

    def tool(self, mode):
        self.editor.tabs.setCurrentIndex(1)
        self.editor.view3d.set_mode(mode)

    def land(self):
        """The selected Terrain, else the first one, made if there is none."""
        if isinstance(self.editor.selected, Terrain):
            return self.editor.selected
        found = next((n for n in self.editor.game.workspace.descendants()
                      if isinstance(n, Terrain)), None)
        if found is None:
            return self.editor.insert(Terrain, self.editor.game.workspace)
        self.editor.select(found)
        return found

    def generate(self, height):
        self.editor.generate_terrain(self.land(), height)

    def flatten(self):
        self.editor.set_property(self.land(), "heights", "")

    def sculpt(self):
        land = self.land()
        self.editor.refresh()
        self.editor.view3d.selected = land
        self.tool("sculpt")

    def brush(self, size):
        self.editor.view3d.brush = size
        self.sculpt()

    # -- the tabs ---------------------------------------------------------
    def _insert_choices(self):
        kinds = self.editor.toolbox.kinds
        return [(title, [(name, lambda k=kinds[name]: self.editor.insert(k),
                          icon_for(kinds[name])) for name in names])
                for title, names in GROUPS]

    def _part_menu(self, row):
        choices = [(label, lambda s=shape: self.insert_part(s), None)
                   for label, shape in SHAPES.items()]
        self.only_3d.append(self._menu(row, "Part", choices, icon_for(Part)))

    def _tools(self, row):
        for label, mode in (("Move", "position"), ("Resize", "size"), ("Rotate", "rotation")):
            button = self._button(row, label)
            button.setCheckable(True)
            button.setAutoExclusive(False)
            button.clicked.connect(lambda _=False, m=mode: self.tool(m))
            self.modes[mode] = button
            self.only_3d.append(button)

    def _corner(self):
        """Play and Stop, in reach whichever tab is open."""
        corner = QWidget()
        corner.setStyleSheet(CORNER_STYLE)
        row = QHBoxLayout(corner)
        row.setContentsMargins(0, 3, 8, 3)
        row.setSpacing(4)
        for name in ("Play", "Play Here", "Stop"):
            button = QToolButton()
            button.setFocusPolicy(Qt.NoFocus)
            button.setDefaultAction(self.editor.actions_by_name[name])
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setIconSize(QSize(24, 14))  # wider than the picture: a gap before the word
            row.addWidget(button)
        self.tabs.setCornerWidget(corner, Qt.TopRightCorner)

    def _home(self):
        row = self._page("Home")
        self._actions(row, "New App", "Open", "Save")
        self._line(row)
        self._actions(row, "Undo", "Redo")
        self._line(row)
        self._actions(row, "Cut", "Copy", "Paste", "Duplicate", "Delete")
        self.only_3d.append(self._line(row))
        self._tools(row)
        self._line(row)
        self._part_menu(row)
        self._menu(row, "Insert", self._insert_choices())
        for action in self.menus["Insert"].actions():
            self.groups.append((action.text(), action))

    def _model(self):
        row = self._page("Model")
        self._actions(row, "Group into Model", "Ungroup")
        self.only_games.append(self._line(row))
        self._menu(row, "Color",
                   [(name, lambda c=rgb: self.set_parts("color", Color(*c)), swatch(rgb))
                    for name, rgb in COLOURS.items()] + [("Other...", self.pick_colour, None)])
        material = self._menu(row, "Material",
                   [(m.title(), lambda m=m: self.set_parts("material", m), swatch(*MATERIALS[m]))
                    for m in Part.material.choices])
        shape = self._menu(row, "Shape", [(label, lambda s=s: self.set_parts("shape", s), None)
                                  for label, s in SHAPES.items()])
        self.only_3d += [material, shape]
        self.only_games.append(self.buttons["Color ▾"])
        for label, name in (("Anchor", "anchored"), ("Collide", "can_collide")):
            button = self._button(row, label)
            button.setToolTip(f"Switch {name} on or off for the selected Parts")
            button.clicked.connect(lambda _=False, n=name: self.toggle_parts(n))
            (self.only_3d if name == "anchored" else self.only_games).append(button)
        self.only_games.append(self._line(row))
        self.only_games.append(self._menu(row, "Snapping", []))
        self.menus["Snapping"].addActions(self.editor.snap_actions.actions())
        for title, names in GROUPS:
            if title in ("Joints", "Effects", "Behaviour", "Lighting"):
                kinds = self.editor.toolbox.kinds
                self.groups.append((title, self._menu(
                    row, title, [(n, lambda k=kinds[n]: self.editor.insert(k),
                                  icon_for(kinds[n])) for n in names])))

    def _terrain(self):
        row = self._page("Terrain")
        self.only_3d.append(self.tabs.widget(self.tabs.count() - 1))
        add = self._button(row, "Add", icon_for(Terrain))
        add.clicked.connect(lambda _=False: self.land())
        self._menu(row, "Generate", [(name, lambda h=h: self.generate(h), None)
                                     for name, h in HILLS.items()])
        flat = self._button(row, "Flatten")
        flat.clicked.connect(lambda _=False: self.flatten())
        self._line(row)
        dig = self._button(row, "Sculpt")
        dig.setToolTip("Drag to raise the ground; Shift-drag lowers it")
        dig.setCheckable(True)
        dig.clicked.connect(lambda _=False: self.sculpt())
        self.modes["sculpt"] = dig
        self._menu(row, "Brush", [(name, lambda s=s: self.brush(s), None)
                                  for name, s in BRUSHES.items()])

    def _test(self):
        row = self._page("Test")
        self._actions(row, "Play", "Play Here", "Play Together", "Stop")
        self._line(row)
        self._actions(row, "Build")

    def _view(self):
        row = self._page("View")
        for dock in self.editor.docks.values():
            action = dock.toggleViewAction()
            button = self._button(row, action.text())
            self.editing.remove(button)  # panels stay usable while playing
            action.setIcon(button_icon(action.text()))
            action.setIconVisibleInMenu(False)
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self._line(row)
        self._actions(row, "Focus Selected", "Clear Output", "Keyboard Shortcuts",
                      "Start Screen", "Settings")

    def show_for(self, kind):
        """Hide what this type of project has no use for."""
        for widget in self.only_games:
            widget.setVisible(kind != "app")
        for title, shown in self.groups:
            shown.setVisible(group_fits(title, kind))
        for widget in self.only_3d:
            index = self.tabs.indexOf(widget)
            if index >= 0:
                self.tabs.setTabVisible(index, kind == "3d")
            else:
                widget.setVisible(kind == "3d")
        self.tabs.small = False
        for button in self.tabs.buttons:
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setMinimumSize(52, 48)
        self.tabs.fit()

    def show_mode(self, mode):
        """Mark the tool in use."""
        for name, button in self.modes.items():
            button.setChecked(name == mode)

    def set_editing(self, on):
        for button in self.editing:
            button.setEnabled(on)
