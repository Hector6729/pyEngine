"""The things that can be added, grouped and searchable. Only groups that make sense for the
open project are shown."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .cipher import Coded, code
from .icons import icon_for
from .model import INSERTABLE
from .ready import TEMPLATES, fits as made_for

GROUPS = (
    ("Interface", ("Window", "Frame", "Label", "Button", "TextBox", "CheckBox", "Slider",
                   "ProgressBar", "ImageLabel", "DataGrid", "Layout")),
    ("2D", ("Sprite", "TileMap", "TileType", "Camera2D")),
    ("3D", ("Part", "Character", "MeshPart", "SpawnPoint", "Terrain", "Water", "PointLight", "Camera3D", "StaticCamera")),
    ("Lighting", ("Sky", "Sun", "Fog")),
    ("Behaviour", ("Controller", "ClickDetector", "ProximityPrompt")),
    ("Joints", ("BallSocket", "Hinge", "Weld", "Rope", "Rod", "Spring")),
    ("Effects", ("ParticleEmitter", "NameTag")),
    ("Values", ("NumberValue", "TextValue", "BoolValue")),
    ("Logic and sound", ("Model", "Animation", "BindableEvent", "Script", "ModuleScript", "Sound", "Folder")),
)


def group_fits(title, project_type):
    return not (title in ("Effects", "Behaviour") and project_type == "app"
                or title == "2D" and project_type != "2d"
                or title in ("3D", "Lighting", "Joints") and project_type != "3d")


class Toolbox(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.kinds = {kind.__name__: kind for kind in INSERTABLE}
        self.search = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setToolTip("Double-click to add")
        self.tree.setItemDelegate(Coded(
            editor, lambda index: code(index.data(Qt.UserRole) or index.data()), self.tree))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 0)
        layout.addWidget(self.search)
        layout.addWidget(self.tree)
        groups = [*GROUPS[:3], ("Ready-made", tuple(TEMPLATES)), *GROUPS[3:]]
        for title, names in groups:
            group = QTreeWidgetItem(self.tree, [title])
            group.setFlags(Qt.ItemIsEnabled)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            for name in names:
                item = QTreeWidgetItem(group, [name.removesuffix(" (3D)").removesuffix(" (2D)")])
                item.setData(0, Qt.UserRole, name)
                item.setIcon(0, icon_for(TEMPLATES[name][0] if name in TEMPLATES
                                         else self.kinds[name]))
            group.setExpanded(True)
        self.project_type = "app"
        self.search.textChanged.connect(lambda _: self.filter())
        self.search.returnPressed.connect(self._add_first)
        self.tree.itemActivated.connect(lambda item, _: self.add(item.data(0, Qt.UserRole)))

    def add(self, name):
        if name in TEMPLATES:
            self.editor.insert_template(name)
        elif name in self.kinds:
            self.editor.insert(self.kinds[name])

    def visible_names(self):
        found = []
        for g in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(g)
            if not group.isHidden():
                found += [group.child(i).data(0, Qt.UserRole) for i in range(group.childCount())
                          if not group.child(i).isHidden()]
        return found

    def show_for(self, project_type):
        self.project_type = project_type
        self.filter()

    def filter(self):
        wanted = self.search.text().strip().lower()
        for g in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(g)
            title = group.text(0)
            fits = group_fits(title, self.project_type)
            shown = 0
            for i in range(group.childCount()):
                child = group.child(i)
                name = child.data(0, Qt.UserRole)
                match = wanted in name.lower() and (
                    name not in TEMPLATES or made_for(TEMPLATES[name][1], self.project_type))
                child.setHidden(not match)
                shown += match
            group.setHidden(not fits or not shown)

    def _add_first(self):
        names = self.visible_names()
        if names and self.search.text().strip():
            self.add(names[0])
            self.search.clear()
