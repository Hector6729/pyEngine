"""The DataGrid widget. Qt only asks for the cells that are on screen."""

from PySide6.QtCore import QAbstractTableModel, Qt
from PySide6.QtWidgets import QTableView

from pyengine.core.formulas import Error, cell_name, column_name


class _Model(QAbstractTableModel):
    def __init__(self, node, write):
        super().__init__()
        self.node, self.write = node, write

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else self.node.rows

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else self.node.columns

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return column_name(section) if orientation == Qt.Horizontal else section + 1
        return None

    def data(self, index, role=Qt.DisplayRole):
        ref = cell_name(index.row(), index.column())
        if role == Qt.EditRole:
            return self.node.get(ref)
        if role == Qt.DisplayRole:
            return self.node.text_at(ref)
        if role == Qt.TextAlignmentRole:
            value = self.node.value(ref)
            number = isinstance(value, float) and not isinstance(value, Error)
            return (Qt.AlignRight if number else Qt.AlignLeft) | Qt.AlignVCenter
        return None

    def flags(self, index):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole:
            return False
        self.write(cell_name(index.row(), index.column()), str(value))
        return True


class GridWidget(QTableView):
    def __init__(self, node, parent=None, write=None):
        super().__init__(parent)
        self.node = node
        self._shape = (node.rows, node.columns)
        self.setModel(_Model(node, write or node.set))
        self.selectionModel().currentChanged.connect(self._selected)
        if write is not None:  # used on its own: redraw when the grid changes
            node.changed.connect(self._changed)
            self.destroyed.connect(lambda: node.changed.disconnect(self._changed))

    def _changed(self, _):
        self.reload()

    def _selected(self, index, _):
        if index.isValid():
            self.node.cell_selected.fire(cell_name(index.row(), index.column()))

    def reload(self):
        model = self.model()
        if (self.node.rows, self.node.columns) != self._shape:
            self._shape = (self.node.rows, self.node.columns)
            model.beginResetModel()
            model.endResetModel()
        else:
            self.viewport().update()
