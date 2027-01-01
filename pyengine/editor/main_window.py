import html
import math
import os
import re
import shutil
import socket
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import (QEvent, QPointF, QProcess, QProcessEnvironment, QSettings, QSize, Qt,
                            QTimer, QUrl)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QFontDatabase, QIcon, QImage,
                           QKeySequence, QPainter, QPixmap, QDesktopServices)
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QDockWidget,
                               QFileDialog, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
                               QStackedWidget, QTabBar, QTabWidget, QVBoxLayout, QWidget, QRadioButton)

from pyengine import builds, frozen, website
from pyengine.dump import dump, refs_of, script_path
from pyengine.core import (Camera2D, Game, GuiObject, History, ImageLabel, Joint, MeshPart, Model,
                           ModuleScript, Node2D, Node3D, Part, ProjectError, Script, Sound, Sprite,
                           StaticCamera, TileMap, TileType, Vector3, Window, load_project, save_project)
from pyengine.runtime.cameras import heading, plain_view
from pyengine.runtime.gltf import companions, load_mesh
from pyengine.runtime.grid_qt import GridWidget
from pyengine.runtime.rigid import euler

from . import cipher
from .cipher import code
from .appicon import default_image
from .code_editor import CodeEditor
from .explorer import Explorer
from . import theme
from .icons import action_icon, icon_for
from .command import CommandBar
from .play_here import PlayHere
from .ribbon import Ribbon
from .model import INSERTABLE, can_parent, free_name, in_storage, insert_target, is_service, to_text
from .properties import SECTIONS, Properties
from .timeline import Timeline
from .ready import TEMPLATES, fits
from .templates import STARTERS, new_game_2d, new_game_3d, starter_for
from .toolbox import GROUPS, Toolbox, group_fits
from .viewport import Viewport
from .world_view import WorldView
from .welcome import Welcome
from .world_view3d import WorldView3D

SNAPS = {"Off": (0, 0, 0), "Fine": (0.1, 1, 1), "Normal": (0.5, 5, 5), "Coarse": (2, 45, 20)}
FIXED_TABS = 2  # Design and World; script tabs come after
FIXED_WORDS = ("Design", "World")
DROPPABLE = (".glb", ".gltf", ".png", ".jpg", ".jpeg", ".bmp", ".wav", ".mp3", ".ogg")
PACKAGE_ROOT = frozen.source_root()


def new_game():
    game = Game("Untitled")
    Window("Window", game.gui)
    Script("Main", game.scripts)
    return game


class Editor(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or QSettings("PyEngine", "Editor")
        self.process = None
        self.guests = []  # more windows, while trying multiplayer
        self.live = None  # the game running inside the editor
        self.exporter = None
        self.web_server = None  # serves a website being tried out
        self.others = []  # selected besides self.selected
        self._play_folder = None
        self._pending = False

        self.setAcceptDrops(True)
        self.viewport = Viewport(self)
        self.tabs = theme.Tabs(FIXED_TABS)
        self.view2d, self.view3d = WorldView(self), WorldView3D(self)
        self.worlds = QStackedWidget()
        self.worlds.addWidget(self.view2d)
        self.worlds.addWidget(self.view3d)
        self.world = self.view2d
        self.tabs.addTab(self.viewport, "Design")
        self.tabs.addTab(self.worlds, "World")
        self.tabs.tabCloseRequested.connect(self.close_tab)
        # So that the flying keys work as soon as the World tab is shown.
        self.tabs.currentChanged.connect(
            lambda i: self.tabs.widget(i) is self.worlds and self.world.setFocus())
        self.setCentralWidget(self.tabs)

        self.explorer = Explorer(self)
        self.explorer.picked.connect(self.select)
        self.properties = Properties(self)
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.output.setPlaceholderText("Messages and errors appear here.")
        self.output.setMaximumBlockCount(2000)
        self.output.viewport().installEventFilter(self)
        self.output.setToolTip("Double-click a script error to jump to it")
        self.toolbox = Toolbox(self)
        self.clipboard = None
        self.expert = self.settings.value("expert", False, type=bool)
        saved = self.settings.value("snapping", "Normal")
        self.snap_name = saved if saved in SNAPS else "Normal"
        self.docks = {}
        self.timeline = Timeline(self)
        self.refs = {}  # expert mode: object -> the number the dump gives it
        self.machine = QPlainTextEdit(readOnly=True)
        self.machine.setLineWrapMode(QPlainTextEdit.NoWrap)
        for title, widget, area in (("Toolbox", self.toolbox, Qt.LeftDockWidgetArea),
                                    ("Explorer", self.explorer.panel, Qt.RightDockWidgetArea),
                                    ("Properties", self.properties.panel, Qt.RightDockWidgetArea),
                                    ("Output", self._console(), Qt.BottomDockWidgetArea),
                                    ("Animation", self.timeline, Qt.BottomDockWidgetArea),
                                    ("Machine", self.machine, Qt.BottomDockWidgetArea)):
            dock = QDockWidget(title)
            dock.setObjectName(title)  # needed to remember the layout
            dock.setWidget(widget)
            dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
            self.addDockWidget(area, dock)
            self.docks[title] = dock
        self.tabifyDockWidget(self.docks["Output"], self.docks["Animation"])
        self.tabifyDockWidget(self.docks["Animation"], self.docks["Machine"])
        self.docks["Output"].raise_()
        self.setTabPosition(Qt.BottomDockWidgetArea, QTabWidget.North)
        self.setCorner(Qt.BottomLeftCorner, Qt.LeftDockWidgetArea)
        self.setCorner(Qt.BottomRightCorner, Qt.RightDockWidgetArea)
        self._make_actions()
        self.setWindowIcon(QIcon(QPixmap.fromImage(default_image(256))))
        self.summary = QLabel()
        self.statusBar().addPermanentWidget(self.summary)
        self.path = QLabel()  # expert mode: how a script finds the selected object
        self.path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.statusBar().addWidget(self.path)
        theme.apply(self)
        self.machine.setStyleSheet(self.machine.styleSheet() + "QPlainTextEdit { background: #0b0d10; color: #7ee787; "
                                   "font-family: Menlo, monospace; font-size: 10px; }")
        self.viewport.setPalette(theme.light_palette(QApplication.instance()))
        self.resize(1280, 820)
        self.resizeDocks([self.docks["Toolbox"], self.docks["Explorer"]], [200, 300],
                         Qt.Horizontal)
        self.resizeDocks([self.docks["Output"]], [120], Qt.Vertical)
        self.resizeDocks([self.docks["Explorer"], self.docks["Properties"]], [300, 400],
                         Qt.Vertical)
        for key, restore in (("geometry", self.restoreGeometry), ("panels", self.restoreState)):
            saved = self.settings.value(key)
            if saved is not None:
                restore(saved)
        self._open_game(new_game(), None, "app", trusted=True)
        self._show_expert()
        self._autosave_timer = QTimer(self, interval=30_000)
        self._autosave_timer.timeout.connect(self.autosave)
        self._autosave_timer.start()

    def paintEvent(self, event):
        """Plain gaps between the panels, in place of the usual dots."""
        QPainter(self).fillRect(self.rect(), QColor("#17181c"))

    def _action(self, menu, text, keys, slot, icon=None):
        action = QAction(text, self)
        if keys is not None:
            action.setShortcut(keys)
        if icon:
            action.setIcon(action_icon(icon))
        action.triggered.connect(lambda _=False: slot())
        menu.addAction(action)
        self.actions_by_name[text] = action
        return action

    def _make_actions(self):
        self.actions_by_name = {}
        bar = self.menuBar()
        file, edit, view, insert, run, help_ = (
            bar.addMenu(name) for name in ("File", "Edit", "View", "Insert", "Run", "Help"))
        add = self._action
        add(file, "New App", QKeySequence.New, self.new_project, "new")
        add(file, "New 2D Game", QKeySequence("Ctrl+Shift+N"), self.new_2d_project)
        add(file, "New 3D Game", QKeySequence("Ctrl+Alt+N"), self.new_3d_project)
        file.addSeparator()
        add(file, "Open", QKeySequence.Open, self.open_dialog, "open")
        self.recent_menu = file.addMenu("Open Recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        file.addSeparator()
        add(file, "Save", QKeySequence.Save, self.save, "save")
        add(file, "Save As", QKeySequence.SaveAs, self.save_as)
        file.addSeparator()
        add(file, "Set App Icon", None, self.choose_icon)
        add(file, "Build", QKeySequence("Ctrl+E"), self.build_dialog, "export")
        file.addSeparator()
        settings = add(file, "Settings", QKeySequence("Ctrl+,"), self.show_settings)
        settings.setMenuRole(QAction.NoRole)  # a Mac would move it out of this menu

        add(edit, "Undo", QKeySequence.Undo, self.undo, "undo")
        add(edit, "Redo", QKeySequence.Redo, self.redo, "redo")
        edit.addSeparator()
        add(edit, "Cut", QKeySequence.Cut, self.cut)
        add(edit, "Copy", QKeySequence.Copy, self.copy)
        add(edit, "Paste", QKeySequence.Paste, self.paste)
        add(edit, "Duplicate", QKeySequence("Ctrl+D"), lambda: self.duplicate(self.selected))
        add(edit, "Group into Model", QKeySequence("Ctrl+G"), lambda: self.group(self.selected))
        add(edit, "Ungroup", QKeySequence("Ctrl+Shift+G"), lambda: self.ungroup(self.selected))
        add(edit, "Rename", QKeySequence("F2"), self.rename)
        add(edit, "Copy Script Path", QKeySequence("Ctrl+Shift+C"), self.copy_path)
        add(edit, "Delete", QKeySequence.Delete, lambda: self.delete(self.selected))

        add(view, "Focus Selected", QKeySequence("F"), self.focus_selected)
        snapping = view.addMenu("Snapping")
        self.snap_actions = QActionGroup(self)
        for name in SNAPS:
            action = QAction(name, self, checkable=True, checked=name == self.snap_name)
            action.setData(name)
            action.triggered.connect(lambda _=False, n=name: self.set_snapping(n))
            self.snap_actions.addAction(action)
            snapping.addAction(action)
        view.addSeparator()
        for dock in self.docks.values():
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        add(view, "Clear Output", None, self.output.clear)

        self.insert_groups = []
        for title, names in GROUPS:
            group = insert.addMenu(title)
            self.insert_groups.append((title, group.menuAction()))
            for name in names:
                kind = self.toolbox.kinds[name]
                action = group.addAction(icon_for(kind), name)
                action.triggered.connect(lambda _=False, k=kind: self.insert(k))

        add(run, "Play", QKeySequence("Ctrl+R"), self.play, "play")
        add(run, "Play Here", QKeySequence("Ctrl+Shift+R"), self.play_here, "play here")
        add(run, "Play Together", QKeySequence("Ctrl+Alt+R"), self.play_together, "together")
        add(run, "Stop", QKeySequence("Ctrl+."), self.stop, "stop")
        add(help_, "Start Screen", None, self.show_welcome)
        add(help_, "Keyboard Shortcuts", None, self.show_shortcuts)

        self._show_running()
        self.ribbon = Ribbon(self)

    # -- settings ---------------------------------------------------------
    def show_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Settings")
        column = QVBoxLayout(dialog)
        expert = QCheckBox("Expert mode", checked=self.expert)
        column.addWidget(expert)
        about = QLabel("Dense and cryptic, for AI agents: codes for buttons, raw values everywhere\n"
                       "and a text dump of the project. Untick it here to get back.")
        about.setEnabled(False)
        column.addWidget(about)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        column.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            self.set_expert(expert.isChecked())
        dialog.deleteLater()

    def set_expert(self, on):
        self.expert = on
        self.settings.setValue("expert", on)
        self._show_expert()

    def _show_expert(self):
        on, dock = self.expert, self.docks["Machine"]
        dock.toggleViewAction().setVisible(on)
        dock.setVisible(on)
        if on:
            dock.raise_()
            self.resizeDocks([dock], [220], Qt.Vertical)
        else:
            self.docks["Output"].raise_()
        if on:
            self.ribbon.encode(on, self.project_type)
            self._veil(on)
        else:
            self._veil(on)
            self.ribbon.encode(on, self.project_type)
        self.refresh()

    def _veil(self, on):
        """Every word into code, but for File > Settings, which is the way back."""
        def say(word):
            return code(word) if on else word

        def menus(actions):
            for action in actions:
                if action in toggles:
                    continue
                if action.isSeparator() or action.text() in ("Settings", "File"):
                    if action.menu():
                        menus(action.menu().actions())
                    continue
                word = action.property("word") or action.text()
                action.setProperty("word", word)
                action.setText(say(word))
                if action.menu() and action.menu() is not self.recent_menu:
                    menus(action.menu().actions())

        for name, dock in self.docks.items():
            dock.setWindowTitle(say(name))
            dock.titleBarWidget().findChild(QLabel).setText(say(name))
        toggles = [d.toggleViewAction() for d in self.docks.values()]  # they follow the docks
        menus(self.menuBar().actions())
        for tabs, words in ((self.ribbon.tabs, self.ribbon.tab_words), (self.tabs, FIXED_WORDS)):
            for index, word in enumerate(words):
                tabs.setTabText(index, say(word))
        if on:
            for kind in (*INSERTABLE, *(type(s) for s in self.game.children)):
                for word in (kind.__name__, *kind.properties()):
                    code(word)
            for word in (*TEMPLATES, *(t for t, _ in GROUPS), *(t for t, _ in SECTIONS),
                         "Ready-made"):
                code(word)

    def copy_path(self):
        if self.selected is not None:
            QApplication.clipboard().setText(script_path(self.game, self.selected))

    def focus_selected(self):
        """Centre the World view on the selected object."""
        node = self.selected
        if self.project_type == "3d" and isinstance(node, Node3D):
            self.view3d.focus = node.position
            if isinstance(node, Part):
                self.view3d.distance = min(300.0, max(10.0, max(node.size) * 4))
        elif self.project_type == "2d" and isinstance(node, (Sprite, TileMap, Camera2D)):
            self.view2d.centre = node.position
        else:
            return
        self.tabs.setCurrentIndex(1)
        self.world.update()

    # -- snapping and icon ------------------------------------------------
    @property
    def snap(self):
        """(3D studs, 3D degrees, 2D pixels); 0 means no snapping."""
        return SNAPS[self.snap_name]

    def set_snapping(self, name):
        self.snap_name = name
        self.settings.setValue("snapping", name)
        for action in self.snap_actions.actions():
            action.setChecked(action.data() == name)
        self.refresh_later()

    def choose_icon(self):
        if not self.folder:
            self.log("Save the project first, then choose an icon.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose a square picture",
                                              "", "PNG pictures (*.png)")
        if path:
            self.set_icon(path)

    def set_icon(self, path):
        if QImage(str(path)).isNull():
            self.log(f"Error: {path} is not a picture")
            return False
        self.assets.mkdir(exist_ok=True)
        if Path(path).resolve() != (self.assets / "icon.png").resolve():
            shutil.copyfile(path, self.assets / "icon.png")
        self.log("App icon set. Export the app to see it.")
        return True

    def shortcut_text(self):
        lines = [f"{name}: {a.shortcut().toString(QKeySequence.NativeText)}"
                 for name, a in self.actions_by_name.items() if not a.shortcut().isEmpty()]
        lines += ["3D view: 1 move, 2 resize, 3 rotate, arrows pan, scroll zooms",
                  "2D view: drag empty space to pan, scroll zooms"]
        return "\n".join(lines)

    def show_shortcuts(self):
        QMessageBox.information(self, "Keyboard shortcuts", self.shortcut_text())

    # -- clipboard --------------------------------------------------------
    def copy(self):
        nodes = self.selection()
        if not nodes:
            return False
        with self.timeline.resting():
            self.clipboard = [node.clone() for node in nodes]
        return True

    def cut(self):
        if self.copy():
            self.delete(self.selected)

    def paste(self):
        """Paste what was copied; returns the first new object."""
        if not self.clipboard:
            return None
        target, pasted = self.selected, []
        with self.history.group():
            for original in self.clipboard:
                kind, parent = type(original), target
                # Into the selected object when it can hold this, otherwise beside it.
                if parent is None or not can_parent(kind, parent) or type(parent) is kind:
                    parent = parent.parent if parent is not None and parent.parent is not None \
                        and can_parent(kind, parent.parent) \
                        else insert_target(kind, parent, self.game)
                if parent is None:
                    self.log(f"There is nowhere to paste a {kind.__name__} here.")
                    continue
                node = original.clone()
                node.name = free_name(original.name, parent)
                self.history.move(node, parent)
                pasted.append(node)
        if not pasted:
            return None
        self.selected, self.others = pasted[-1], pasted[:-1]
        self.refresh_later()
        return pasted[0]

    def rename(self):
        item = self.explorer.items.get(self.selected)
        if item is not None and not is_service(self.selected):
            self.explorer.setFocus()
            self.explorer.editItem(item, 0)

    # -- recovery ---------------------------------------------------------
    @property
    def recovery_folder(self):
        """Beside the settings file, so it is private to this user."""
        return Path(self.settings.fileName()).parent / "PyEngine-recovery"

    def autosave(self):
        """Keep a copy of unsaved work, without saving over the project or adding undo steps."""
        if self.live or not self.dirty:
            return
        typed = [(tab.script, tab.script.source, tab.toPlainText())
                 for tab in self._code_tabs() if tab.document().isModified()]
        try:
            for script, _, text in typed:
                script.source = text
            with self.timeline.resting():
                save_project(self.game, self.recovery_folder, self.project_type)
            self.settings.setValue("recovery", str(self.folder or ""))
            self.settings.sync()
        except (OSError, ProjectError) as error:
            self.log(f"Error: could not keep a recovery copy: {error}")
        finally:
            for script, source, _ in typed:
                script.source = source

    def recoverable(self):
        return (self.settings.value("recovery") is not None
                and (self.recovery_folder / "project.json").is_file())

    def forget_recovery(self):
        self.settings.remove("recovery")
        shutil.rmtree(self.recovery_folder, ignore_errors=True)

    def recover(self):
        original = self.settings.value("recovery") or ""
        try:
            game, kind = load_project(self.recovery_folder)
        except ProjectError as error:
            self.log(f"Error: could not recover: {error}")
            return False
        folder = Path(original) if original and Path(original).is_dir() else None
        trusted = folder is None or str(folder) in self._trusted_folders()
        self._open_game(game, folder, kind, trusted)
        self.saved_state = object()  # counts as unsaved until it is saved
        self.refresh()
        self.log("Recovered your unsaved work. Save it to keep it.")
        return True

    def offer_recovery(self):
        if not self.recoverable():
            return False
        answer = QMessageBox.question(self, "Recover unsaved work?",
                                      "PyEngine did not close properly last time. "
                                      "Recover what you had not saved?")
        if answer == QMessageBox.Yes:
            return self.recover()
        self.forget_recovery()
        return False

    # -- start screen -----------------------------------------------------
    def show_welcome(self):
        welcome = Welcome(self)
        if welcome.exec() and welcome.choice:
            self.follow(*welcome.choice)

    def follow(self, action, value):
        """Do what was chosen on the start screen."""
        if action == "new":
            {"app": self.new_project, "2d": self.new_2d_project,
             "3d": self.new_3d_project}[value]()
        elif action == "open":
            self.open_dialog()
        elif action == "recent" and self.may_discard():
            self.open_project(value)
        elif action == "example" and self.may_discard():
            chosen, _ = QFileDialog.getSaveFileName(
                self, "Save your own copy of the example as", Path(value).name)
            if chosen:
                self.copy_example(value, chosen)

    def copy_example(self, example, folder):
        """Examples are opened as a copy, so the originals stay as they were."""
        folder = Path(folder).resolve()
        if folder.exists():
            self.log(f"Error: {folder} already exists; choose a new name")
            return False
        shutil.copytree(example, folder, ignore=shutil.ignore_patterns("*.bak", "*.tmp"))
        if not self.open_project(folder):
            return False
        self.trusted = True  # it came with PyEngine
        self._remember_trust()
        return True

    # -- recent projects --------------------------------------------------
    def recent(self):
        value = self.settings.value("recent", [])
        return [value] if isinstance(value, str) else list(value or [])

    def _remember_recent(self, folder):
        others = [f for f in self.recent() if f != str(folder)]
        self.settings.setValue("recent", [str(folder), *others][:8])

    def _fill_recent(self):
        self.recent_menu.clear()
        found = [f for f in self.recent() if (Path(f) / "project.json").exists()]
        for folder in found:
            action = self.recent_menu.addAction(folder)
            action.triggered.connect(
                lambda _=False, f=folder: self.may_discard() and self.open_project(f))
        if not found:
            self.recent_menu.addAction("Nothing yet").setEnabled(False)

    # -- project ----------------------------------------------------------
    def _open_game(self, game, folder, kind, trusted):
        self.stop()
        self.timeline.finish()
        self.timeline.animation = None
        while self.tabs.count() > FIXED_TABS:
            self.tabs.widget(FIXED_TABS).deleteLater()
            self.tabs.removeTab(FIXED_TABS)
        self.game, self.folder, self.project_type = game, folder, kind
        self.trusted = trusted
        self.history = History()
        self.saved_state = self.history.state
        self.selected, self.others = None, []
        self._assets_source = folder
        self.tabs.setTabVisible(1, kind in ("2d", "3d"))
        self.tabs.setCurrentIndex(1 if kind in ("2d", "3d") else 0)
        self.world = self.view3d if kind == "3d" else self.view2d
        self.worlds.setCurrentWidget(self.world)
        self.world.reset()
        self.toolbox.show_for(kind)
        self.ribbon.show_for(kind)
        for title, action in self.insert_groups:
            action.setVisible(group_fits(title, kind))
        self.clipboard = None
        self.refresh()

    @property
    def assets(self):
        return self.folder / "assets" if self.folder else None

    def new_2d_project(self):
        if self.may_discard():
            self._open_game(new_game_2d(), None, "2d", trusted=True)

    def new_3d_project(self):
        if self.may_discard():
            self._open_game(new_game_3d(), None, "3d", trusted=True)

    def _copy_assets(self, destination):
        """Images travel with the project when it is saved elsewhere or played."""
        source = self.assets
        if source and source.is_dir() and source.resolve() != destination.resolve():
            shutil.copytree(source, destination, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.bak", "*.tmp"))

    FILTERS = {"image": "Images (*.png *.jpg *.jpeg *.bmp)",
               "texture": "Images (*.png *.jpg *.jpeg *.bmp)", "mesh": "glTF models (*.glb *.gltf)",
               "file": "Sounds (*.wav *.mp3 *.ogg)"}

    def choose_asset(self, node, name):
        if not self.folder:
            self.log("Save the project first, then choose a file.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", self.FILTERS[name])
        if path:
            self.import_asset(node, name, path)

    def import_asset(self, node, name, path):
        source, others = Path(path), []
        if source.suffix.lower() == ".gltf":  # such a model can come in several files
            try:
                others = [n for n in companions(source) if (source.parent / n).is_file()
                          and ".." not in Path(n).parts and not Path(n).is_absolute()]
            except (OSError, ValueError, TypeError, AttributeError):
                pass  # drawing it says what is wrong with it

        def place(stem):  # a model in several files gets a folder of its own
            return self.assets / (f"{stem}/{source.name}" if others else stem + source.suffix)

        target, number = place(source.stem), 2
        while target.exists() and target.read_bytes() != source.read_bytes():
            target, number = place(f"{source.stem}{number}"), number + 1
        for old, new in ((source, target),
                         *((source.parent / n, target.parent / n) for n in others)):
            if old.resolve() != new.resolve():
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old, new)
        asset = target.relative_to(self.assets).as_posix()
        with self.history.group():
            self.set_property(node, name, asset)
            if name == "mesh":  # keep the model's proportions
                try:
                    _, shape = load_mesh(self.assets, asset)
                except (OSError, ValueError, KeyError, IndexError, TypeError):
                    return
                scale = max(node.size) / max(shape)
                self.set_property(node, "size", Vector3(
                    *(max(0.05, round(side * scale, 3)) for side in shape)))

    def add_file(self, path, onto=None):
        """Put a file that was dropped on the window into the project: as a new object, or for
        a picture dropped onto a Part, as its texture."""
        suffix = Path(path).suffix.lower()
        picture = {"2d": (Sprite, "image"), "3d": (Part, "texture")}.get(
            self.project_type, (ImageLabel, "image"))
        kind, name = {".glb": (MeshPart, "mesh"), ".gltf": (MeshPart, "mesh")}.get(
            suffix, (Sound, "file") if suffix in (".wav", ".mp3", ".ogg") else picture)
        if kind is MeshPart and self.project_type != "3d":
            self.log("Models only work in a 3D game.")
            return None
        if not self.folder:
            self.log("Save the project first, then drop files on it.")
            return None
        if name == "texture" and isinstance(onto, Part):
            self.import_asset(onto, name, path)
            return onto
        with self.history.group():
            node = self.insert(kind, self.game.assets if kind is Sound else
                               self.game.workspace if kind is not ImageLabel else None)
            if node is not None:
                self.set_property(node, "name", free_name(Path(path).stem, node.parent))
                self.import_asset(node, name, path)
                if kind is MeshPart:
                    self.set_property(node, "position", self.view3d.landing(node))
        return node

    def _dropped(self, event):
        return [url.toLocalFile() for url in event.mimeData().urls()
                if Path(url.toLocalFile()).suffix.lower() in DROPPABLE]

    def dragEnterEvent(self, event):
        if self._dropped(event) and not self.live:
            event.acceptProposedAction()

    def dropEvent(self, event):
        at = QPointF(self.view3d.mapFrom(self, event.position().toPoint()))
        onto = self.view3d.pick(at) if self.view3d.isVisible() \
            and self.view3d.rect().contains(at.toPoint()) else None
        for path in self._dropped(event):
            self.add_file(path, onto)
        event.acceptProposedAction()

    @property
    def dirty(self):
        typed = any(tab.document().isModified() for tab in self._code_tabs())
        return typed or self.history.state is not self.saved_state

    def may_discard(self):
        self.stop_here()
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes", "Save your changes first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def new_project(self):
        if self.may_discard():
            self._open_game(new_game(), None, "app", trusted=True)

    def open_dialog(self):
        if self.may_discard():
            folder = QFileDialog.getExistingDirectory(self, "Open a project folder")
            if folder:
                self.open_project(folder)

    def open_project(self, folder):
        try:
            game, kind = load_project(folder)
        except ProjectError as error:
            self.log(f"Error: {error}")
            return False
        folder = Path(folder).resolve()
        trusted = str(folder) in self._trusted_folders()
        self._open_game(game, folder, kind, trusted)
        self._remember_recent(folder)
        self.log(f"Opened {folder}")
        return True

    def save(self):
        return self.save_to(self.folder) if self.folder else self.save_as()

    def save_as(self):
        chosen, _ = QFileDialog.getSaveFileName(self, "Save project as (a new folder)")
        return bool(chosen) and self.save_to(chosen)

    def save_to(self, folder):
        folder = Path(folder).resolve()
        self.stop_here()
        self.commit_scripts()
        try:
            if folder != self.folder and folder.exists() and any(folder.iterdir()) \
                    and not (folder / "project.json").exists():
                raise ProjectError(f"{folder} already holds other files; choose a new folder")
            old_name = self.game.name
            self.game.name = folder.name
            try:
                with self.timeline.resting():
                    save_project(self.game, folder, self.project_type)
                self._copy_assets(folder / "assets")
            except BaseException:
                self.game.name = old_name
                raise
        except (OSError, ProjectError) as error:
            self.log(f"Error: could not save: {error}")
            return False
        self.folder = folder
        if self.trusted:
            self._remember_trust()
        self.saved_state = self.history.state
        self._remember_recent(folder)
        self.forget_recovery()
        self.log(f"Saved {folder}")
        self.statusBar().showMessage("Saved", 3000)
        self.refresh()
        return True

    def _trusted_folders(self):
        value = self.settings.value("trusted", [])
        return [value] if isinstance(value, str) else list(value or [])

    def _remember_trust(self):
        folders = self._trusted_folders()
        if str(self.folder) not in folders:
            self.settings.setValue("trusted", folders + [str(self.folder)])

    def ask_trust(self):
        return QMessageBox.warning(
            self, "Run this project?",
            "Its scripts can do anything your user account can.\n"
            "Only continue if you trust where it came from.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    # -- editing ----------------------------------------------------------
    def select(self, node):
        if node is not self.selected or self.others:
            self.selected, self.others = node, []
            self.refresh_later()

    def select_many(self, nodes, primary):
        others = [n for n in nodes if n is not primary]
        if primary is not self.selected or others != self.others:
            self.selected, self.others = primary, others
            self.refresh_later()

    def toggle(self, node):
        """Add an object to the selection, or take it out (Cmd or Shift click)."""
        if node is None:
            return
        chosen = [n for n in (self.selected, *self.others) if n is not None]
        chosen.remove(node) if node in chosen else chosen.append(node)
        self.select_many(chosen, chosen[-1] if chosen else None)

    def selection(self, node=None):
        """What an action on node applies to: all selected objects if node is one of them.
        Objects inside another selected object are left to their parent."""
        node = node or self.selected
        chosen = [self.selected, *self.others]
        if node not in chosen:
            chosen = [node]
        chosen = [n for n in chosen
                  if n is not None and n.parent is not None and not is_service(n)]
        inside = {d for n in chosen for d in n.descendants()}
        return [n for n in chosen if n not in inside]

    def set_property(self, node, name, value):
        if node is None or (name == "name" and is_service(node)):
            return
        if self.timeline.takes(node, name):
            setattr(node, name, value)
            self.timeline.record([node])
            return
        with self.history.group():
            self.history.set(node, name, value)
            if type(node) is Script and name in ("language", "compiled"):
                starter = starter_for(node)
                if starter and node.source.strip() in ("", *(s.strip() for s in STARTERS)):
                    self.history.set(node, "source", starter)
        self.refresh_later()

    def preview(self, node, name, value):
        """Show a change while the mouse is still down; not yet an undo step."""
        setattr(node, name, value)
        field = self.properties.fields.get(name)
        if node is self.selected and hasattr(field, "setText"):
            field.setText(to_text(value))
        self.world.update()

    def commit_preview(self, node, before, others=None):
        """Turn a finished drag into a single undo step. others: {node: values before}."""
        changes = {node: before, **(others or {})}
        keyed = [n for n, old in changes.items()
                 if any(self.timeline.takes(n, name) and getattr(n, name) != old[name] for name in old)]
        with self.history.group():
            for target, old in changes.items():
                old = {name: value for name, value in old.items()
                       if not self.timeline.takes(target, name)}
                after = {name: getattr(target, name) for name in old}
                for name, value in old.items():
                    setattr(target, name, value)
                for name, value in after.items():
                    self.history.set(target, name, value)
            if keyed:
                self.timeline.record(keyed)
        self.refresh_later()

    def insert(self, kind, parent=None):
        parent = parent or insert_target(kind, self.selected, self.game)
        if parent is None or not can_parent(kind, parent):
            if kind.__name__ == "Animation":
                self.log("Select a Model or Part first, then add an Animation.")
                return None
            if issubclass(kind, Joint):
                self.log(f"Select a Part first, then add a {kind.__name__}.")
                return None
            needs = ("Select a Part or Sprite first, then add" if kind.__name__ in
                     ("Controller", "ClickDetector", "ParticleEmitter", "NameTag",
                      "ProximityPrompt") else "Add a Window before adding")
            self.log(f"{needs} a {kind.__name__}.")
            return None
        node = kind(free_name(kind.__name__, parent))
        with self.history.group():
            self.history.move(node, parent)
            if kind.__name__ == "Terrain":  # a flat Baseplate would hide what is dug
                base = self.game.workspace.find("Baseplate")
                if isinstance(base, Part) and base.anchored:
                    self.history.remove(base)
                    self.log("The Baseplate was removed to make room for the terrain "
                             "(Undo brings it back).")
            if isinstance(node, TileMap):
                ground = TileType("Ground")
                self.history.move(ground, node)
                self.history.set(node, "position", self.view2d.centre)
                self.history.set(node, "tiles", "####")
            if isinstance(node, StaticCamera) and self.project_type == "3d" \
                    and not in_storage(parent):
                self.aim_camera(node)
                self.use_camera(node)
            elif isinstance(node, Node3D) and self.project_type == "3d":
                self.history.set(node, "position", self.view3d.landing(node))
            if kind.__name__ == "ProximityPrompt" and isinstance(parent, Sprite):
                self.history.set(node, "distance", 80.0)
            if kind.__name__ == "Terrain":  # just above the ground plane, to avoid flicker
                self.history.set(node, "position", Vector3(self.view3d.focus.x,
                                                           self.view3d.focus.y, 0.05))
            if isinstance(node, Sprite) and self.project_type == "2d":
                self.history.set(node, "position", self.world.centre)
            if kind.__name__ == "ParticleEmitter" and isinstance(parent, Sprite):
                for name, value in (("speed", 80.0), ("size", 8.0)):  # 2D is in pixels
                    self.history.set(node, name, value)
            if kind.__name__ == "Controller" and isinstance(parent, Sprite):
                self.history.set(node, "walk_speed", 220.0)  # 2D is measured in pixels
                self.history.set(node, "jump_power", 430.0)
            if "text" in node.properties() and kind.__name__ in ("Button", "Label"):
                self.history.set(node, "text", node.name)
        self.selected, self.others = node, []
        self.refresh_later()
        return node

    def aim_camera(self, camera):
        """Put a static camera where the World view is looking from."""
        view = self.view3d.camera()
        with self.history.group():
            self.history.set(camera, "position", Vector3(*(round(c, 2) for c in view.eye)))
            self.history.set(camera, "rotation", Vector3(
                *(round(c, 1) + 0.0 for c in euler((view.right, view.forward, view.up)))))
        self.refresh_later()

    def look_through(self, camera):
        """Move the World view to where a camera is."""
        seen = plain_view(camera, 16, 9)
        world = self.view3d
        world.yaw, world.pitch = heading(camera), math.degrees(math.asin(
            max(-1.0, min(1.0, -seen.forward[2]))))
        world.distance = seen.distance
        world.focus = Vector3(*seen.centre)
        self.tabs.setCurrentIndex(1)
        world.update()

    def use_camera(self, camera):
        self.history.set(self.game.workspace, "camera", camera)
        self.log(f"The game now looks through {camera.name}.")
        self.refresh_later()

    def insert_template(self, name):
        """Add a ready-made object that already has its script."""
        _, kind, build = TEMPLATES[name]
        if not fits(kind, self.project_type):
            self.log(f"{name} only works in a {kind.upper()} game." if kind != "game"
                     else f"{name} only works in a game.")
            return None
        node = build()
        if isinstance(node, GuiObject):
            window = next((n for n in self.game.gui.children if isinstance(n, Window)), None)
            if window is None:
                self.log(f"Add a Window before adding a {name}.")
                return None
            node.name = free_name(node.name, window)
            self.history.move(node, window)
            self.selected, self.others = node, []
            self.tabs.setCurrentIndex(0)
            self.refresh_later()
            return node
        node.name = free_name(node.name, self.game.workspace)
        place = self.view3d.landing(node) if kind == "3d" else self.view2d.centre
        if isinstance(node, Model):
            node.move_to(place)
        else:
            node.position = place
        self.history.move(node, self.game.workspace)
        self.selected, self.others = node, []
        self.refresh_later()
        return node

    def reparent(self, node, parent):
        if is_service(node) or parent is node.parent:
            return
        if not can_parent(type(node), parent) or node is parent or parent in node.descendants():
            self.log(f"{node.name} cannot go inside {parent.name}.")
            return
        self.history.move(node, parent)
        self.refresh_later()

    def delete(self, node):
        nodes = self.selection(node) if node is not None else []
        if not nodes:
            return
        with self.history.group():
            for each in nodes:
                self.history.remove(each)
        self.selected, self.others = None, []
        self.refresh_later()

    def duplicate(self, node):
        nodes = self.selection(node) if node is not None else []
        copies = []
        with self.timeline.resting(), self.history.group():
            for each in nodes:
                copy = each.clone()
                copy.name = free_name(each.name, each.parent)
                self.history.move(copy, each.parent)
                copies.append(copy)
        if copies:
            self.selected, self.others = copies[-1], copies[:-1]
            self.refresh_later()

    def generate_terrain(self, land, height=10.0):
        before = land.heights
        self._seed = getattr(self, "_seed", 0) + 1
        land.generate(height, seed=self._seed)
        after, land.heights = land.heights, before
        with self.history.group():
            self.history.set(land, "heights", after)
            for part in self.game.workspace.descendants():  # nothing loose is left buried
                if isinstance(part, Part) and not part.anchored:
                    x, y, z = part.position
                    ground = land.height_at(x, y)
                    if ground is not None and z - part.size.z / 2 < ground:
                        self.history.set(part, "position",
                                         Vector3(x, y, round(ground + part.size.z / 2, 3)))
        self.refresh_later()

    def group(self, node):
        """Put the selected objects inside a new Model."""
        nodes = self.selection(node) if node is not None else []
        nodes = [n for n in nodes if not is_service(n)]
        if not nodes:
            return None
        parent = nodes[-1].parent
        if not can_parent(Model, parent) or not all(isinstance(n, (Node2D, Node3D, Model))
                                                    for n in nodes):
            self.log("Only Parts, Sprites and Models in the world can be grouped.")
            return None
        model = Model(free_name("Model", parent))
        with self.history.group():
            self.history.move(model, parent)
            for each in nodes:
                self.history.move(each, model)
        self.selected, self.others = model, []
        self.refresh_later()
        return model

    def ungroup(self, node):
        if not isinstance(node, Model):
            self.log("Select a Model to ungroup.")
            return
        inside = list(node.children)
        with self.history.group():
            for each in inside:
                self.history.move(each, node.parent)
            self.history.remove(node)
        self.selected, self.others = (inside[-1] if inside else None), inside[:-1]
        self.refresh_later()

    def undo(self):
        self.commit_scripts()
        with self.timeline.resting():
            self.history.undo()
        self.refresh_later()

    def redo(self):
        self.commit_scripts()
        with self.timeline.resting():
            self.history.redo()
        self.refresh_later()

    def cell_dialog(self, grid):
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Cells of {grid.name}")
        dialog.resize(640, 420)
        table = GridWidget(grid, dialog,
                           write=lambda ref, text: self.set_property(
                               grid, "cells", {**grid.cells, ref: text}))
        QVBoxLayout(dialog).addWidget(table)
        return dialog, table

    def edit_cells(self, grid):
        self.cell_dialog(grid)[0].exec()
        self.refresh_later()

    # -- scripts ----------------------------------------------------------
    def _code_tabs(self):
        return [tab for i in range(FIXED_TABS, self.tabs.count())
                if isinstance(tab := self.tabs.widget(i), CodeEditor)]

    def open_script(self, node):
        if not isinstance(node, (Script, ModuleScript)):
            return None
        if self.live:
            self.log("Press Stop to edit scripts.")
            return None
        for tab in self._code_tabs():
            if tab.script is node:
                self.tabs.setCurrentWidget(tab)
                return tab
        tab = CodeEditor(self, node)
        self.tabs.addTab(tab, node.name)
        self.tabs.setCurrentWidget(tab)
        tab.setFocus()
        return tab

    def close_tab(self, index):
        if self.live and self.tabs.widget(index) is self.live.page:
            self.stop_here()
        elif index >= FIXED_TABS:
            tab = self.tabs.widget(index)
            tab.commit()
            self.tabs.removeTab(index)
            tab.deleteLater()

    def open_error(self, line):
        """Open the script named in an error message at its line."""
        found = re.search(r"script '(.+?)', line (\d+)", line.replace("\xa0", " "))
        if not found:
            return None
        for node in self.game.descendants():
            if isinstance(node, (Script, ModuleScript)) and node.name == found.group(1):
                tab = self.open_script(node)
                tab.go_to_line(int(found.group(2)))
                return tab
        return None

    def _console(self):
        """The Output list with the command bar under it."""
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.command = CommandBar(self)
        layout.addWidget(self.output, 1)
        layout.addWidget(self.command)
        return box

    def eventFilter(self, watched, event):
        if watched is self.output.viewport() and event.type() == QEvent.MouseButtonDblClick:
            cursor = self.output.cursorForPosition(event.position().toPoint())
            if self.open_error(cursor.block().text()):
                return True
        return super().eventFilter(watched, event)

    def commit_scripts(self):
        if self.live:  # the tabs belong to the project, not to the running copy
            return
        for tab in self._code_tabs():
            tab.commit()

    # -- redraw -----------------------------------------------------------
    def refresh_later(self):
        # Deferred: the widget that caused the change must finish before it is replaced.
        if not self._pending:
            self._pending = True
            QTimer.singleShot(0, self, self.refresh)

    def refresh(self):
        self._pending = False
        alive = {self.game, *self.game.descendants()}
        kind = {"app": "App", "2d": "2D game", "3d": "3D game"}[self.project_type]
        self.summary.setText(f"{kind}   ·   {len(alive) - 7} objects"  # not the services
                             f"   ·   Snapping: {self.snap_name}")
        if self.expert:
            self.summary.setText(f"{code(kind)} n=0x{len(alive):X} {code(self.snap_name)}")
        if self.selected not in alive:
            self.selected = None
        self.others = [n for n in self.others if n in alive and n is not self.selected]
        self.refs = refs_of(self.game) if self.expert else {}
        self.path.setText(f"{self.refs[self.selected]} 0x{self.selected.id[:8]} "
                          f"{script_path(self.game, self.selected)}"
                          if self.expert and self.selected in self.refs else "")
        if self.expert:
            bar = self.machine.verticalScrollBar()
            at = bar.value()
            self.machine.setPlainText(f"{dump(self.game, self.selected)}\n{cipher.key()}")
            bar.setValue(at)
        self.path.setVisible(bool(self.path.text()))
        for tab in self._code_tabs():
            if self.live:
                continue
            if tab.script not in alive:
                self.tabs.removeTab(self.tabs.indexOf(tab))
                tab.deleteLater()
            else:
                self.tabs.setTabText(self.tabs.indexOf(tab), tab.script.name)
                if not tab.document().isModified():
                    tab.reload()
        self.explorer.rebuild(self.game, self.selected)
        self.properties.show_node(self.selected)
        self.viewport.rebuild(self.game, self.selected, self.assets)
        self.timeline.rebuild()
        for bar in self.findChildren(QTabBar, options=Qt.FindDirectChildrenOnly):
            if not bar.styleSheet():  # Qt makes the tabs of panels itself, when it needs them
                bar.setStyleSheet(theme.TAB_STYLE)
                bar.setDrawBase(False)
        for dock in (self.docks[n] for n in ("Output", "Animation", "Machine")):  # a tab has the name already
            dock.titleBarWidget().setVisible(
                all(other.isHidden() for other in self.tabifiedDockWidgets(dock)))
        self.world.rebuild(self.selected)
        name = self.folder.name if self.folder else "Untitled"
        if self.live:
            self.setWindowTitle(f"{name} (playing) - PyEngine")
        else:
            self.setWindowTitle(f"{name}{' *' if self.dirty else ''} - PyEngine")
            typing = bool(self._code_tabs())  # text being typed is not in the history yet
            self.actions_by_name["Undo"].setEnabled(self.history.can_undo or typing)
            self.actions_by_name["Redo"].setEnabled(self.history.can_redo or typing)

    def log(self, text):
        for line in text.rstrip("\n").split("\n"):
            color = theme.ERROR if line.startswith(("Error", "Traceback")) else (
                theme.MUTED if line.startswith("---") else None)
            safe = html.escape(line).replace(" ", "&nbsp;")
            self.output.appendHtml(f'<span style="color:{color}">{safe}</span>' if color
                                   else f"<span>{safe}</span>")

    # -- play -------------------------------------------------------------
    def play_together(self, players=2):
        """Try multiplayer alone: one window is the server, the others join it."""
        with socket.socket() as spare:
            spare.bind(("127.0.0.1", 0))
            port = str(spare.getsockname()[1])
        if self.play("--host", "--port", port, "--name", "Player 1"):
            for number in range(2, players + 1):
                guest = self._player("--join", "127.0.0.1", "--port", port, "--name",
                                     f"Player {number}")
                guest.finished.connect(lambda *_, g=guest: g in self.guests
                                       and self.guests.remove(g))
                self.guests.append(guest)

    def _player(self, *options):
        """Start a window that plays what is in the play folder."""
        process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        path = [str(PACKAGE_ROOT), *filter(None, [os.environ.get("PYTHONPATH")])]
        environment.insert("PYTHONPATH", os.pathsep.join(path))
        environment.insert("PYTHONIOENCODING", "utf-8")
        process.setProcessEnvironment(environment)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyRead.connect(lambda: self._read_output(process))
        process.start(sys.executable, ["-u", "-m", "pyengine.player", self._play_folder.name,
                                       *options])
        return process

    def play(self, *options):
        """Run a copy of the project in its own process."""
        self.stop()
        if not self._ready_to_run():
            return False
        self._play_folder = tempfile.TemporaryDirectory(prefix="pyengine-play-")
        with self.timeline.resting():
            save_project(self.game, self._play_folder.name, self.project_type)
        self._copy_assets(Path(self._play_folder.name) / "assets")
        self.output.clear()
        self.log("--- Play ---")
        self.process = process = self._player(*options)
        process.finished.connect(lambda *_: self._finished(process))
        self._show_running()
        return True

    def _show_running(self):
        self.actions_by_name["Stop"].setEnabled(bool(self.process or self.live))

    def _ready_to_run(self):
        self.commit_scripts()
        if not self.trusted:
            if not self.ask_trust():
                return False
            self.trusted = True
            if self.folder:
                self._remember_trust()
        return True

    def play_here(self):
        """Run a copy of the project inside the editor, to watch and change it live."""
        self.stop()
        compiled = [n.name for n in self.game.descendants() if type(n) is Script
                    and n.enabled and (n.compiled or n.language == "c")]
        if compiled:  # a mistake in one could take the editor down with it
            self.log(f"Error: {', '.join(compiled)} is compiled. Use Play, which runs the game "
                     "in its own window.")
            return
        if not self._ready_to_run():
            return
        self.timeline.finish()
        self.autosave()  # a script stuck in a loop would freeze the editor too
        self.world.cancel()
        self.output.clear()
        self.log("--- Play Here ---")
        try:
            self.live = PlayHere(self)
        except (OSError, ProjectError) as error:
            self.log(f"Error: could not start: {error}")
        self._show_running()
        self.refresh()

    def stop_here(self):
        live, self.live = self.live, None
        if live is None:
            return
        self.world.cancel()
        live.close()
        self._show_running()
        self.log("--- Stopped ---")
        self.refresh()

    def _read_output(self, process):
        text = bytes(process.readAll()).decode("utf-8", "replace")
        if text:
            self.log(text)

    def _finished(self, process):
        if process is not self.process:
            return
        self._read_output(process)
        self.process = None
        guests, self.guests = self.guests, []
        for guest in guests:
            guest.kill()
            guest.waitForFinished(3000)
        self._show_running()
        self.log("--- Stopped ---")
        self._play_folder.cleanup()

    def stop(self):
        self.stop_here()
        process = self.process
        if process is not None:
            process.kill()
            process.waitForFinished(3000)
            self._finished(process)

    # -- build ------------------------------------------------------------
    def _build_window(self):
        """The Build window: what to make, and for websites whether to try it at once."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Build")
        layout = QVBoxLayout(dialog)
        dialog.choices = {}
        for key, (title, about) in builds.TARGETS.items():
            choice = QRadioButton(title)
            note = QLabel(about)
            note.setStyleSheet("color: gray")  # quieter than its title
            note.setIndent(24)
            layout.addWidget(choice)
            layout.addWidget(note)
            dialog.choices[key] = choice
        dialog.choices["server"].setEnabled(self.project_type != "app")
        dialog.choices["web"].setChecked(True)
        dialog.open_after = QCheckBox("Open the website in my browser afterwards")
        dialog.open_after.setChecked(True)
        dialog.choices["web"].toggled.connect(dialog.open_after.setEnabled)
        layout.addSpacing(8)
        layout.addWidget(dialog.open_after)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Build")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog

    def build_dialog(self):
        dialog = self._build_window()
        accepted = dialog.exec() == QDialog.Accepted
        target = next(k for k, c in dialog.choices.items() if c.isChecked())
        open_after = target == "web" and dialog.open_after.isChecked()
        dialog.deleteLater()
        if not accepted:
            return
        out = QFileDialog.getExistingDirectory(self, "Choose where to put it")
        if out:
            if target == "app":
                self.export_to(out)
            else:
                made = self.build_to(target, out)
                if made is not None and open_after:
                    self.try_website(made)

    def build_to(self, target, out):
        """Build a website or a server from the project as it is now. Returns what was made."""
        self.commit_scripts()
        name = Path(self.folder).name if self.folder else "Game"
        try:
            with tempfile.TemporaryDirectory(prefix="pyengine-source-") as temp:
                save_project(self.game, temp, self.project_type)
                self._copy_assets(Path(temp) / "assets")
                made = builds.BUILDERS[target](temp, out, name)
        except (ProjectError, OSError) as error:
            self.log(f"Error: {error}")
            return None
        self.log(f"Built: {made}")
        if target == "web":
            self.log("Upload this whole folder to a web host. Opening index.html directly "
                     "from the folder does not work: browsers need it to come from a server.")
        return made

    def try_website(self, folder):
        self.stop_serving()
        self.web_server, address = website.serve(folder)
        self.log(f"Trying it at {address} while the editor is open.")
        QDesktopServices.openUrl(QUrl(address))

    def stop_serving(self):
        if self.web_server is not None:
            self.web_server.shutdown()
            self.web_server.server_close()
            self.web_server = None

    def export_to(self, out):
        """Build a standalone app from the project as it is now, without blocking the editor."""
        if self.exporter is not None:
            self.log("An export is already running.")
            return
        self.stop_here()
        self.commit_scripts()
        if not self.trusted:
            if not self.ask_trust():
                return
            self.trusted = True
            if self.folder:
                self._remember_trust()
        python = frozen.python_with("PyInstaller", "PySide6", "moderngl", "pymunk")
        if python is None:
            version = f"{sys.version_info[0]}.{sys.version_info[1]}"
            self.log(f"Error: exporting needs Python {version} on this computer. Install it, "
                     "then in Terminal run:\npython3 -m pip install pyinstaller PySide6 "
                     "moderngl pymunk")
            return
        temp = tempfile.TemporaryDirectory(prefix="pyengine-source-")
        save_project(self.game, temp.name, self.project_type)
        self._copy_assets(Path(temp.name) / "assets")
        name = Path(self.folder).name if self.folder else "Game"
        process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        path = [str(PACKAGE_ROOT), *filter(None, [os.environ.get("PYTHONPATH")])]
        environment.insert("PYTHONPATH", os.pathsep.join(path))
        environment.insert("PYTHONIOENCODING", "utf-8")
        process.setProcessEnvironment(environment)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyRead.connect(lambda: self._read_output(process))

        def finished(code, *_):
            self._read_output(process)
            self.log("--- Export done ---" if code == 0 else "--- Export failed ---")
            self.exporter = None
            temp.cleanup()

        process.finished.connect(finished)
        self.exporter = process
        self.log("--- Exporting (this can take a few minutes) ---")
        process.start(python,
                      ["-u", "-m", "pyengine.export", temp.name, str(out), "--name", name])

    def closeEvent(self, event):
        if self.may_discard():
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("panels", self.saveState())
            self.forget_recovery()  # closed properly: saved, or thrown away on purpose
            if self.exporter is not None:
                self.exporter.kill()
                self.exporter.waitForFinished(3000)
            self.stop()
            self.stop_serving()
            event.accept()
        else:
            event.ignore()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    editor = Editor()
    editor.show()
    if argv:
        editor.open_project(argv[0])
    QTimer.singleShot(0, editor, lambda: editor.offer_recovery() or argv
                      or editor.show_welcome())
    return app.exec()
