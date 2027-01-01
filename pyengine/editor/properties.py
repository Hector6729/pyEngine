"""Edit the selected object's properties."""

import math

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QColorDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget)

from pyengine.dump import TYPES
from pyengine.core import (Animation, Camera2D, Camera3D, Color, DataGrid, Frame, GuiObject,
                           ImageLabel, Joint, Layout, Lighting, Node2D, Node3D, Part, PointLight,
                           ProgressBar, Sky, Slider, Sprite, StaticCamera, Sun, Terrain, TextBox,
                           TileMap, UDim2, Vector2, Vector3, Water, Workspace)
from pyengine.core.gui import HexColor
from pyengine.runtime.cameras import CHOICES, KINDS, current

from .cipher import code
from .fields import Check, Choice, Drag, Numbers, Share
from .icons import action_icon, icon_for
from .model import TUPLES, from_text, is_service, to_text
from .theme import searchable

HINTS = {"color": "Red, green, blue (0 to 255).", "attributes": 'Your own values: {"health": 100}',
         "tags": "Words to find it by, with commas between them.",
         "enabled": "Whether it does anything.",
         "brightness": "How strong the light is. 1 is usual.",
         "range": "How far it reaches. For a Sound, 0 is equally loud everywhere.",
         "angle": "How wide the beam is. 360 shines all round; about 50 is a torch.",
         "casts_shadow": "Whether it keeps light from what is behind it.",
         "gravity": "How strongly it falls: 1 as usual, 0 floats.",
         "offset": "How far from the middle.",
         "other_offset": "Where the far end is. Drag its ring in the World view.",
         "length": "0 keeps the distance it has at the start.",
         "run_speed": "Walking speed while Shift is held. 0: it cannot run.",
         "acceleration": "How fast it gets up to speed and stops. 1 is like ice.",
         "extra_jumps": "How often it can jump again in the air.",
         "heal_rate": "Health that comes back each second.",
         "max_distance": "It does not work or show further away than this. 0: any distance.",
         "smoothing": "Seconds the camera takes to catch up.",
         "end_size": "Share of its size left at the end: 0 shrinks away, 2 doubles.",
         "z_index": "Higher ones cover lower ones.",
         "step": "It only stops at whole steps. 0 is anywhere.",
         "max_length": "The most letters. 0 is no limit.",
         "runs_on": "In multiplayer: on every computer, only the server, or only the players'."}
SHARES = ("transparency", "volume")  # always from 0 to 1
DEGREES = ("rotation", "yaw", "pitch", "fov", "spread", "lowest_angle", "highest_angle",
           "angle")
LABEL = 96  # the width of the column of names

# Properties not named here belong to what makes the object special, and come first.
SECTIONS = (
    ("Place", ("position", "rotation", "size", "offset", "other_offset", "axis", "anchored", "z_index")),
    ("Look", ("visible", "color", "skin", "trousers", "tint", "end_color", "shape", "material", "transparency", "texture",
              "texture_size", "image", "fit", "flip_x", "flip_y", "mesh", "casts_shadow", "background",
              "hover_color", "bar_color", "text_color", "text_size", "bold", "align", "vertical_align",
              "wrap", "border_color", "border_width", "corner_radius", "thickness", "glow")),
    ("Physics", ("physics", "can_collide", "velocity", "angular_velocity", "tumbles", "density", "gravity", "gravity_3d",
                 "friction", "bounce", "fixed_rotation")),
    ("Data", ("attributes", "tags")),
)


def idle(node, project_type=None):
    """The properties that change nothing on this object as it is now."""
    found = set()

    def when(kinds, test, *names):
        if isinstance(node, kinds) and test:
            found.update(names)

    when((PointLight, StaticCamera), True, "visible")
    when(Camera2D, True, "rotation", "visible", "z_index")
    when((Terrain, TileMap, Water), True, "rotation")
    when(Water, True, "shape", "material", "texture", "texture_size", "anchored", "can_collide",
         "casts_shadow", "velocity", "tumbles", "angular_velocity", "density", "friction", "bounce",
         "gravity")
    when(Part, not getattr(node, "tumbles", 0), "angular_velocity")
    when(Part, not getattr(node, "texture", 0), "texture_size")
    when(Sprite, getattr(node, "physics", 0) == "none", "can_collide", "friction", "bounce",
         "fixed_rotation", "gravity", "velocity")
    when(Sprite, not getattr(node, "image", 0), "tint")
    when(Camera3D, getattr(node, "target", 0), "focus")
    when(Camera3D, getattr(node, "first_person", 0), "distance", "can_zoom")
    when(Camera3D, getattr(node, "first_person", 0) or not getattr(node, "can_zoom", 0),
         "closest", "farthest")
    when((Slider, ImageLabel, Frame), True, "text_size", "bold", "text_color")
    when(TextBox, getattr(node, "multiline", 0), "password", "align")
    when(Layout, getattr(node, "direction", 0) != "grid", "columns")
    when(GuiObject, not (getattr(node, "border_color", 0) or getattr(node, "background", 0)
                         or getattr(node, "corner_radius", 0)), "border_width")
    when(Workspace, project_type == "3d", "gravity", "background", "fall_height_2d")
    when(Workspace, project_type == "2d", "gravity_3d", "fall_height")
    inside = [type(c) for c in node.children] if isinstance(node, Lighting) else ()
    when(Lighting, Sun in inside, "sun_direction", "sun_color", "ambient", "shadows")
    when(Lighting, Sky in inside, "sky")
    return found


def sections(node, hidden=()):
    """[(title, [property name])] in the order to show them."""
    names = [n for n in node.properties() if n != "name" and n not in hidden]
    placed = {n for _, group in SECTIONS for n in group}
    found = [(node.class_name, [n for n in names if n not in placed])]
    found += [(title, [n for n in group if n in names]) for title, group in SECTIONS]
    return [(title, group) for title, group in found if group]


def merged(old, new, mine):
    """new for another selected object: of a position or size, only the numbers that changed."""
    if isinstance(new, (Vector2, Vector3, UDim2)):
        return type(new)(*(b if a != b else c for a, b, c in zip(old, new, mine)))
    return new


class Properties(QScrollArea):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.fields = {}  # property name -> widget
        self.lines = {}  # text boxes that sit inside a field, such as beside a colour
        self.groups = []  # [(title, its bar, [(property name, row)])]
        self.folded = set(str(editor.settings.value("folded", "")).split(",")) - {""}
        self.shown = None
        self.setWidgetResizable(True)
        self.search = QLineEdit(placeholderText="Search properties", clearButtonEnabled=True)
        self.search.textChanged.connect(lambda _: self.filter())
        self.header = QWidget()
        self.panel = searchable(self, self.header, look="page")

    def show_node(self, node):
        # The panel is rebuilt after each change; stay where the user had scrolled to, and in
        # the box they were typing in.
        scrolled, focused = 0, None
        if node is self.shown:
            scrolled = self.verticalScrollBar().value()
            focused = QApplication.focusWidget()
            focused = focused.objectName() if self.panel.isAncestorOf(focused) else None
        self.shown = node
        self.fields, self.lines, self.groups = {}, {}, []
        old, self.header = self.header, self._header(node)
        self.panel.layout().replaceWidget(old, self.header)
        self.header.show()
        old.hide()  # it is only gone at the next turn of the event loop
        old.deleteLater()
        self.search.setVisible(node is not None)
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 10)
        column.setSpacing(0)
        useless = idle(node, self.editor.project_type) if node is not None else set()
        expert = self.editor.expert  # shows everything, dimming what does nothing now
        for title, names in sections(node, () if expert else useless) \
                if node is not None else ():
            bar = QPushButton()
            bar.setObjectName("section")
            bar.clicked.connect(lambda _=False, t=title: self.fold(t))
            column.addWidget(bar)
            rows = []
            for name in names:
                prop = node.properties()[name]
                field = self._field(node, name, prop)
                if field is not None:
                    self.fields[name] = field
                    rows.append((name, self._row(node, name, prop, field)))
                    if name in useless:
                        rows[-1][1].findChild(QLabel).setEnabled(False)
                    column.addWidget(rows[-1][1])
            self.groups.append((title, bar, rows))
        if isinstance(node, (Animation, Terrain, *KINDS)):
            column.addWidget(self._tools(node))
        column.addStretch(1)
        self.filter()
        self.setWidget(page)
        if scrolled:
            page.adjustSize()
            self.verticalScrollBar().setValue(scrolled)
        box = self.panel.findChild(QLineEdit, focused) if focused else None
        if box is not None:
            box.setFocus()
            box.selectAll()

    def _header(self, node):
        """What is selected: its icon, its name to change, and its class."""
        header = QWidget()
        column = QVBoxLayout(header)
        column.setContentsMargins(6, 4, 6, 2)
        if node is None:
            column.addWidget(self._hint("Select an object to see its properties."))
            return header
        row = QHBoxLayout()
        row.setSpacing(8)
        picture = QLabel()
        picture.setPixmap(icon_for(node).pixmap(16, 16))
        row.addWidget(picture)
        if is_service(node):
            row.addWidget(QLabel(f"<b>{node.name}</b>"), 1)
        else:
            self.fields["name"] = self._line(node, "name", node.properties()["name"])
            self.fields["name"].setToolTip("Its name. Scripts find it by this.")
            row.addWidget(self.fields["name"], 1)
            kind = code(node.class_name) if self.editor.expert else node.class_name
            row.addWidget(self._hint(kind, wrap=False))
        column.addLayout(row)
        if self.editor.others:
            column.addWidget(self._hint(f"{len(self.editor.others) + 1} objects selected. "
                                        "A change here applies to all of them."))
        return header

    @staticmethod
    def _hint(text, wrap=True):
        hint = QLabel(text)
        hint.setWordWrap(wrap)
        hint.setEnabled(False)
        return hint

    def _row(self, node, name, prop, field):
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(10, 2, 4, 2)
        line.setSpacing(6)
        expert = self.editor.expert
        title = f"{code(name)}:{TYPES.get(prop.kind, 'ref')}" if expert else name.replace("_", " ").title()
        label = Drag(title) if prop.kind in (int, float) else QLabel(title)
        label.setFixedWidth(LABEL + 12 if expert else LABEL)
        label.setToolTip("\n".join(filter(None, (
            HINTS.get(name), isinstance(label, Drag) and "Drag sideways to change.",
            f"In scripts: {name}"))))
        if isinstance(label, Drag):
            self._draggable(label, node, name, prop.kind)
        for index, letter in enumerate(getattr(field, "letters", ())):
            self._draggable(letter, node, name, float, index)
        line.addWidget(label)
        line.addWidget(field, 1)
        reset = QToolButton()
        reset.setFixedSize(16, 16)
        if getattr(node, name) != prop.default and not isinstance(field, (QPushButton, QLabel)):
            reset.setIcon(action_icon("undo"))
            reset.setIconSize(QSize(12, 12))
            reset.setToolTip(f"Put back the usual value: {to_text(prop.default) or 'nothing'}")
            reset.clicked.connect(lambda _=False: self.save(node, name, prop.default))
        else:
            reset.setEnabled(False)
        line.addWidget(reset)
        return row

    def fold(self, title):
        """Close a section, or open it again."""
        self.folded ^= {title}
        self.editor.settings.setValue("folded", ",".join(sorted(self.folded)))
        self.filter()

    def filter(self):
        """Show the rows that match the search; without one, those of the open sections."""
        wanted = self.search.text().strip().lower().replace(" ", "_")
        for title, bar, rows in self.groups:
            closed = title in self.folded and not wanted
            for name, row in rows:
                row.setVisible(wanted in name and not closed)
            bar.setText(f"{'▸' if closed else '▾'}  {code(title) if self.editor.expert else title}")
            bar.setVisible(any(wanted in name for name, _ in rows))

    # -- changing values --------------------------------------------------
    def chosen(self, node, name):
        """The selected objects that a change to this property of node is for."""
        return [n for n in (node, *self.editor.others) if n is node
                or name in n.properties() and n.properties()[name].kind is
                node.properties()[name].kind]

    def save(self, node, name, value):
        """Change the property of everything selected that has it, as one undo step."""
        old = getattr(node, name)
        nodes = [node] if name == "name" else self.chosen(node, name)
        with self.editor.history.group():
            for each in nodes:
                self.editor.set_property(each, name, merged(old, value, getattr(each, name)))

    def _draggable(self, label, node, name, kind, index=None):
        """Let dragging the label change the number, or the index-th one of several."""
        before = {}

        def begin():
            before.update((n, getattr(n, name)) for n in self.chosen(node, name))

        def move(pixels):
            old = before[node]
            number = old if index is None else tuple(old)[index]
            if name in SHARES:
                number = round(max(0.0, min(1.0, number + pixels * 0.005)), 2)
            elif kind is int or isinstance(old, UDim2) and index % 2:
                number = type(number)(round(number + pixels * max(0.2, abs(number) * 0.005)))
            elif isinstance(old, UDim2):
                number = round(number + pixels * 0.005, 2)
            else:
                rate = 1.0 if name in DEGREES else 0.05 * max(1.0, math.sqrt(abs(number)))
                number = round(number + pixels * rate, 1 if rate > 0.2 else 2)
            new = number
            if index is not None:
                new = type(old)(*(number if i == index else n for i, n in enumerate(old)))
            for each, mine in before.items():
                self.editor.preview(each, name, merged(old, new, mine))

        def end():
            others = {n: {name: old} for n, old in before.items() if n is not node}
            self.editor.commit_preview(node, {name: before[node]}, others)
            before.clear()

        label.began.connect(begin)
        label.moved.connect(move)
        label.ended.connect(end)

    def _tools(self, node):
        editor, box = self.editor, QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(10, 10, 10, 0)

        def button(text, action):
            made = QPushButton(text)
            made.clicked.connect(lambda _=False: action())
            column.addWidget(made)

        if isinstance(node, Terrain):
            button("Generate hills", lambda: editor.generate_terrain(node))
            button("Flatten", lambda: editor.set_property(node, "heights", ""))
            hint = ("Press 4 in the World view and drag to raise the ground; "
                    "Shift-drag lowers it; [ and ] size the brush.")
        elif isinstance(node, KINDS):
            if isinstance(node, StaticCamera):
                button("Move here from the World view", lambda: editor.aim_camera(node))
            button("Look through it", lambda: editor.look_through(node))
            hint = "This is the camera the game uses."
            if current(editor.game.workspace) is not node:
                button("Use this camera", lambda: editor.use_camera(node))
                hint = "The game is looking through another camera."
        else:
            button("Open the Animation panel", lambda: (editor.docks["Animation"].show(),
                                                        editor.docks["Animation"].raise_()))
            hint = (f"{len(node.frames())} keyframes, {node.length:g} s. In the Animation panel, "
                    "click a time and move a Part: that makes a keyframe.")
        column.addWidget(self._hint(hint))
        return box

    def _field(self, node, name, prop):
        if name in ("heights", "keyframes"):
            return None
        value = getattr(node, name)
        save = self.save
        if name == "source":
            button = QPushButton("Edit script")
            button.clicked.connect(lambda: self.editor.open_script(node))
            return button
        if isinstance(node, DataGrid) and name == "cells":
            button = QPushButton("Edit cells")
            button.clicked.connect(lambda: self.editor.edit_cells(node))
            return button
        if prop.is_reference:
            wanted = (Part if isinstance(node, Joint) else
                      CHOICES[self.editor.project_type] if isinstance(node, Workspace) else
                      Node3D if isinstance(node, Camera3D) else Node2D)
            choices = [None] + [n for n in self.editor.game.workspace.descendants()
                                if isinstance(n, wanted) and n is not node]
            box = Choice(["none" if n is None else n.name for n in choices],
                         choices.index(value) if value in choices else 0)
            box.activated.connect(lambda i: save(node, name, choices[i]))
            return box
        if prop.choices:
            box = Choice([c.capitalize() for c in prop.choices], prop.choices.index(value))
            box.activated.connect(lambda i: save(node, name, prop.choices[i]))
            return box
        if prop.kind is bool:
            box = Check()
            box.setChecked(value)
            box.clicked.connect(lambda checked: save(node, name, checked))
            return box
        if name in ("image", "mesh", "file", "texture"):
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            current = QLabel(value or "none")
            choose = QPushButton("Choose...")
            choose.clicked.connect(lambda: self.editor.choose_asset(node, name))
            layout.addWidget(current, 1)
            layout.addWidget(choose)
            return row
        if name == "tiles":
            return QLabel("paint them in the World tab")
        if prop.kind is Color or isinstance(prop, HexColor):
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            swatch = QPushButton()
            swatch.setFixedWidth(34)
            swatch.setToolTip("Pick a colour")
            shown = (f"rgb({value.r}, {value.g}, {value.b})" if prop.kind is Color
                     else value or "transparent")
            swatch.setStyleSheet(f"background: {shown}; border: 1px solid #5a6170; color: white;")
            swatch.clicked.connect(lambda: self.pick_color(node, name))
            self.lines[name] = self._line(node, name, prop)
            self.lines[name].setPlaceholderText("default")
            layout.addWidget(swatch)
            layout.addWidget(self.lines[name], 1)
            return row
        if prop.kind in (UDim2, Vector2, Vector3):
            return self._connect(Numbers(prop.kind, name, to_text(value)), node, name, prop)
        if prop.kind in (str, int, float, *TUPLES):
            return self._line(node, name, prop)
        return None

    def _line(self, node, name, prop):
        line = (Share if name in SHARES else QLineEdit)(to_text(getattr(node, name)))
        line.setObjectName(name)
        line.setMinimumWidth(40)
        line.setCursorPosition(0)
        return self._connect(line, node, name, prop)

    def _connect(self, line, node, name, prop):
        def commit():
            if line.text() == to_text(getattr(node, name)):
                return
            try:
                self.save(node, name, from_text(prop.kind, line.text()))
            except (ValueError, TypeError) as error:
                self.editor.log(f"Error: {name}: {error}")
                line.setText(to_text(getattr(node, name)))

        line.editingFinished.connect(commit)
        return line

    def pick_color(self, node, name):
        old = getattr(node, name)
        old = QColor(*old) if isinstance(old, Color) else QColor(old or "#ffffff")
        chosen = QColorDialog.getColor(old, self, "Pick a colour")
        if chosen.isValid():
            self.save(node, name, Color(chosen.red(), chosen.green(), chosen.blue())
                      if node.properties()[name].kind is Color else chosen.name())
