"""The start screen: make something new, or go back to something."""

import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from pyengine import frozen

from .appicon import default_image
from .icons import action_icon
from .theme import PANEL_STYLE

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
NEW = (("app", "App", "Buttons, text and tables", "Window"),
       ("2d", "2D game", "A player, ground and physics", "Sprite"),
       ("3d", "3D game", "A character on a floor", "Part"))
STYLE = PANEL_STYLE + """
QDialog { background: #24272e; }
QPushButton#card { text-align: left; padding: 14px; border-radius: 8px; }
QPushButton#card:hover, QPushButton#card:focus { border-color: #3d8bfd; }
QListWidget { border-radius: 8px; padding: 6px; }
QListWidget::item { padding: 5px; border-radius: 4px; }
"""


def editable(example):
    """A packaged app must not be written into, so its examples are copied out first."""
    if not frozen.is_editor():
        return example
    copy = Path.home() / "Documents" / "PyEngine Examples" / example.name
    if not copy.exists():
        shutil.copytree(example, copy)
    return copy


class Welcome(QDialog):
    """exec() then read .choice: (action, value), or None if it was closed."""

    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle("Welcome to PyEngine")
        self.resize(720, 480)
        self.setStyleSheet(STYLE)
        self.choice = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        top = QHBoxLayout()
        logo = QLabel()
        picture = QPixmap.fromImage(default_image(112))
        picture.setDevicePixelRatio(2)
        logo.setPixmap(picture)
        top.addWidget(logo)
        top.addWidget(QLabel("<h2>PyEngine</h2>What would you like to make?"), 1)
        layout.addLayout(top)
        row = QHBoxLayout()
        self.new_buttons = {}
        for kind, title, text, icon in NEW:
            button = QPushButton(f"{title}\n{text}")
            button.setObjectName("card")
            button.setIcon(action_icon(icon))
            button.setIconSize(QSize(28, 28))
            button.setMinimumHeight(70)
            button.clicked.connect(lambda _=False, k=kind: self.pick("new", k))
            row.addWidget(button)
            self.new_buttons[kind] = button
        layout.addLayout(row)
        lists = QHBoxLayout()
        self.recent = self._list(lists, "Recent", "recent", [
            (Path(f).name, f) for f in editor.recent() if (Path(f) / "project.json").exists()])
        self.examples = self._list(lists, "Start from an example", "example", [
            (p.parent.name.capitalize(), str(editable(p.parent)))
            for p in sorted(EXAMPLES.glob("*/project.json"))])
        layout.addLayout(lists)
        open_button = QPushButton("Open a project folder...")
        open_button.clicked.connect(lambda: self.pick("open", None))
        layout.addWidget(open_button, 0, Qt.AlignLeft)
        self.setPalette(editor.palette())

    def _list(self, parent, title, action, entries):
        column = QVBoxLayout()
        column.addWidget(QLabel(f"<b>{title}</b>"))
        box = QListWidget()
        for name, folder in entries:
            item = QListWidgetItem(action_icon("Folder"), name, box)
            item.setData(Qt.UserRole, folder)
            item.setToolTip(folder)
        if not entries:
            item = QListWidgetItem("Nothing yet", box)
            item.setFlags(Qt.NoItemFlags)
            item.setForeground(Qt.gray)
        box.itemActivated.connect(lambda i: self.pick(action, i.data(Qt.UserRole)))
        column.addWidget(box)
        parent.addLayout(column)
        return box

    def pick(self, action, value):
        if action == "open" or value:
            self.choice = (action, value)
            self.accept()
