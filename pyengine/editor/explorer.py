"""The object tree."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLineEdit, QMenu, QTreeWidget,
                               QTreeWidgetItem)

from .cipher import Coded, code
from .icons import action_icon, icon_for
from .model import INSERTABLE, can_parent, is_service
from .theme import MUTED, searchable


class Explorer(QTreeWidget):
    picked = Signal(object)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.items = {}  # Instance -> item
        self.by_id = {}  # id -> Instance
        self._collapsed = set()
        self._loading = False
        self.search = QLineEdit(placeholderText="Search objects", clearButtonEnabled=True)
        self.search.textChanged.connect(lambda _: self.filter())
        self.panel = searchable(self)
        self.setItemDelegateForColumn(0, Coded(
            editor, lambda index: self.shown(self.by_id[index.data(Qt.UserRole)]), self))
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setColumnCount(2)  # the name, and an eye to hide or show it
        self.header().setStretchLastSection(False)
        self.header().setMinimumSectionSize(20)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.header().resizeSection(1, 26)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)  # Cmd or Shift click
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemSelectionChanged.connect(self._selection_changed)
        self.itemChanged.connect(self._renamed)
        self.itemDoubleClicked.connect(lambda item, _: editor.open_script(self.node(item)))
        self.itemCollapsed.connect(lambda item: self._collapsed.add(self.node(item)))
        self.itemExpanded.connect(lambda item: self._collapsed.discard(self.node(item)))

    def shown(self, node):
        """The text of an object's row."""
        if not self.editor.expert:
            return node.name
        changed = sum(getattr(node, n) != p.default for n, p in node.properties().items())
        return (f"⟨{self.editor.refs.get(node, '?')}⟩ {code(node.class_name)} "
                f"Δ{changed}↳{len(node.children)}·{node.id[:6]}")

    def node(self, item):
        return self.by_id.get(item.data(0, Qt.UserRole)) if item is not None else None

    def rebuild(self, game, selected):
        self._loading = True
        self.clear()
        self.items = {}
        self.by_id = {}
        for service in game.children:
            self._add(service, self.invisibleRootItem())
        if selected in self.items:
            self.setCurrentItem(self.items[selected])
        for node in self.editor.others:
            if node in self.items:
                self.items[node].setSelected(True)
        if self.search.text():
            self.filter()
        self._loading = False

    def filter(self):
        """Show what matches the search, and whatever holds it."""
        wanted = self.search.text().strip().lower()

        def visit(item):
            inside = [visit(item.child(i)) for i in range(item.childCount())]
            shown = any(inside) or wanted in f"{item.text(0)} {item.toolTip(0)}".lower()
            item.setHidden(not shown)
            item.setExpanded(bool(wanted) or self.node(item) not in self._collapsed)
            return shown

        self.blockSignals(True)  # opening things to search in them is not the user's doing
        for i in range(self.topLevelItemCount()):
            visit(self.topLevelItem(i))
        self.blockSignals(False)

    def _add(self, node, parent):
        item = QTreeWidgetItem(parent, [node.name])
        item.setData(0, Qt.UserRole, node.id)  # dragging copies this, so not the object
        self.by_id[node.id] = node
        item.setToolTip(0, node.class_name)
        item.setIcon(0, icon_for(node))
        if "visible" in node.properties():
            item.setIcon(1, action_icon("eye" if node.visible else "eye off"))
            item.setToolTip(1, "Hide it" if node.visible else "Show it")
            if not node.visible:
                item.setForeground(0, QColor(MUTED))
        if not is_service(node):
            item.setFlags(item.flags() | Qt.ItemIsEditable)
        self.items[node] = item
        for child in node.children:
            self._add(child, item)
        item.setExpanded(node not in self._collapsed)

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        node = self.node(self.itemAt(point))
        if (event.button() == Qt.LeftButton and self.columnAt(point.x()) == 1
                and node is not None and "visible" in node.properties()):
            self.editor.set_property(node, "visible", not node.visible)
        else:
            super().mousePressEvent(event)

    def _selection_changed(self):
        if self._loading:
            return
        nodes = [self.node(item) for item in self.selectedItems()]
        current = self.node(self.currentItem())
        primary = current if current in nodes else (nodes[-1] if nodes else None)
        self.editor.select_many(nodes, primary)

    def _renamed(self, item, _):
        if not self._loading:
            self.editor.set_property(self.node(item), "name", item.text(0))

    def dropEvent(self, event):
        nodes = [self.node(item) for item in self.selectedItems()]
        item = self.itemAt(event.position().toPoint())
        target = self.node(item)
        if self.dropIndicatorPosition() in (QAbstractItemView.AboveItem,
                                            QAbstractItemView.BelowItem):
            target = target.parent
        event.setDropAction(Qt.IgnoreAction)  # the tree is redrawn from the project
        event.accept()
        if nodes and target is not None:
            with self.editor.history.group():
                for node in nodes:
                    self.editor.reparent(node, target)

    def _menu(self, point):
        node = self.node(self.itemAt(point))
        if node is None:
            return
        menu = QMenu(self)
        insert = menu.addMenu("Insert")
        for kind in INSERTABLE:
            if can_parent(kind, node):
                insert.addAction(icon_for(kind), kind.__name__, lambda k=kind: self.editor.insert(k, node))
        if not is_service(node):
            menu.addAction("Rename", lambda: self.editItem(self.items[node], 0))
            menu.addAction("Duplicate", lambda: self.editor.duplicate(node))
            menu.addAction("Delete", lambda: self.editor.delete(node))
        menu.exec(self.viewport().mapToGlobal(point))
