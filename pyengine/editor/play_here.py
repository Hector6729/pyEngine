"""Play inside the editor. The game is a copy of the project, so Explorer, Properties and the
command bar show and change it while it runs, and Stop leaves the project as it was."""

import gc
import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from pyengine.core import History, Window, load_project, save_project
from pyengine.player.app import start

from .fields import Numbers
from .model import to_text

KEPT = ("Stop", "Clear Output", "Keyboard Shortcuts")  # actions that stay usable
GAP = 12


class PlayHere:
    def __init__(self, editor):
        self.editor = editor
        self.folder = tempfile.TemporaryDirectory(prefix="pyengine-here-")
        folder = Path(self.folder.name)
        save_project(editor.game, folder, editor.project_type)
        editor._copy_assets(folder / "assets")
        copy, kind = load_project(folder)

        self.saved = {name: getattr(editor, name)
                      for name in ("game", "history", "saved_state", "selected", "others")}
        twins = {node.id: node for node in (copy, *copy.descendants())}

        def twin(node):
            return None if node is None else twins.get(node.id)

        editor.game, editor.history = copy, History()
        editor.saved_state = editor.history.state
        editor.selected = twin(self.saved["selected"])
        editor.others = [twin(n) for n in self.saved["others"]]

        self.page = QScrollArea()
        area = QWidget()
        self.page.setWidget(area)
        self.view = self.runtime = None
        try:
            self.view, self.runtime = start(copy, editor.log, folder, kind=kind,
                                            container=area)
        except BaseException:
            self.close()
            raise
        x = right = bottom = 0
        for node, widget in self.view.widgets.items():
            if isinstance(node, Window):  # side by side
                widget.move(x, 0)
                x = right = x + widget.width() + GAP
                bottom = max(bottom, widget.height())
        area.resize(right, bottom)
        windows = [w for n, w in self.view.widgets.items() if isinstance(n, Window)]
        if len(windows) == 1:  # one game window fills the tab, whatever its size
            layout = QVBoxLayout(area)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(windows[0])
            self.page.setWidgetResizable(True)

        self.enabled = {a: a.isEnabled() for a in editor.actions_by_name.values()}
        for name, action in editor.actions_by_name.items():
            if name not in KEPT and action not in [d.toggleViewAction()
                                                   for d in editor.docks.values()]:
                action.setEnabled(False)
        editor.ribbon.set_editing(False)
        for tab in editor._code_tabs():
            tab.setEnabled(False)
        editor.tabs.addTab(self.page, "Play")
        editor.tabs.setCurrentWidget(self.page)
        for node, widget in self.view.widgets.items():
            if isinstance(node, Window):
                widget.setFocus()

        self.shape = self._shape()
        self.timer = QTimer(self.page, interval=150)
        self.timer.timeout.connect(self.sync)
        self.timer.start()

    def _shape(self):
        return [(n.id, n.name, n.parent.id) for n in self.editor.game.descendants()]

    def sync(self):
        """Show what the running game has changed."""
        editor = self.editor
        shape = self._shape()
        if shape != self.shape:
            self.shape = shape
            editor.refresh()
            return
        node = editor.selected
        if node is not None:
            fields = {**editor.properties.fields, **editor.properties.lines}
            for name, field in fields.items():
                if field.hasFocus():  # being typed in
                    continue
                value = getattr(node, name)
                if isinstance(field, (QLineEdit, Numbers)):
                    if field.text() != to_text(value):
                        field.setText(to_text(value))
                elif isinstance(field, QCheckBox):
                    field.setChecked(value)
        if editor.tabs.currentWidget() is editor.worlds:
            editor.world.update()

    def close(self):
        """Stop the game and give the project back."""
        editor = self.editor
        if hasattr(self, "timer"):
            self.timer.stop()
        if self.runtime is not None:
            self.runtime.stop()
            if self.runtime.loop is not None:
                self.runtime.loop.stop()
        if self.view is not None:
            self.view.close()
        for action, enabled in getattr(self, "enabled", {}).items():
            action.setEnabled(enabled)
        editor.ribbon.set_editing(True)
        for name, value in self.saved.items():
            setattr(editor, name, value)
        for tab in editor._code_tabs():
            tab.setEnabled(True)
        index = editor.tabs.indexOf(self.page)
        if index >= 0:
            editor.tabs.removeTab(index)
        self.page.deleteLater()
        self.folder.cleanup()
        self.view = self.runtime = None
        QTimer.singleShot(0, gc.collect)  # the finished game holds a lot of memory
