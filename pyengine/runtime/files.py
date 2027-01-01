"""The `files` object of scripts: reading and writing files.

A plain name such as "levels/one.txt" is in the project's own folder (files.folder). A full path,
such as one from open_dialog, can be anywhere."""

import csv
import io
import json
import shutil
from pathlib import Path

from pyengine.core.serialize import write_atomically


class Files:
    def __init__(self, folder):
        self._folder = Path(folder)

    @property
    def folder(self):
        """Where plain names are kept."""
        self._folder.mkdir(parents=True, exist_ok=True)
        return str(self._folder)

    def path(self, name):
        """The full path of a name."""
        name = Path(str(name)).expanduser()
        if name.is_absolute():
            return str(name)
        full = (self._folder / name).resolve()
        if not full.is_relative_to(self._folder.resolve()):
            raise ValueError(f"{name} is outside the project's folder; use a full path for that")
        return str(full)

    def _ready(self, name):
        path = Path(self.path(name))
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    # -- text and bytes ---------------------------------------------------
    def read(self, name, default=None):
        """The text of a file; default if there is no such file (an error without one)."""
        path = Path(self.path(name))
        if default is not None and not path.is_file():
            return default
        return path.read_text(encoding="utf-8")

    def write(self, name, text):
        """Replace the whole file. It is never left half written."""
        write_atomically(self._ready(name), str(text))

    def append(self, name, text):
        with open(self._ready(name), "a", encoding="utf-8") as file:
            file.write(str(text))

    def lines(self, name):
        return self.read(name).splitlines()

    def read_bytes(self, name):
        return Path(self.path(name)).read_bytes()

    def write_bytes(self, name, data):
        self._ready(name).write_bytes(data)

    # -- data -------------------------------------------------------------
    def read_json(self, name, default=None):
        if default is not None and not self.exists(name):
            return default
        return json.loads(self.read(name))

    def write_json(self, name, value):
        self.write(name, json.dumps(value, indent=2, ensure_ascii=False) + "\n")

    def read_csv(self, name):
        """A list of rows, each a list of texts."""
        return list(csv.reader(io.StringIO(self.read(name))))

    def write_csv(self, name, rows):
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(rows)
        self.write(name, out.getvalue())

    # -- looking after them -----------------------------------------------
    def exists(self, name):
        return Path(self.path(name)).exists()

    def list(self, folder="."):
        """The names in a folder, sorted; folders end in /."""
        path = Path(self.path(folder))
        if not path.is_dir():
            return []
        return sorted(p.name + ("/" if p.is_dir() else "") for p in path.iterdir())

    def size(self, name):
        return Path(self.path(name)).stat().st_size

    def make_folder(self, name):
        Path(self.path(name)).mkdir(parents=True, exist_ok=True)

    def copy(self, name, to):
        shutil.copyfile(self.path(name), self._ready(to))

    def rename(self, name, to):
        """Also moves. It refuses to replace another file."""
        target = self._ready(to)
        if target.exists():
            raise FileExistsError(f"{to} already exists")
        shutil.move(self.path(name), target)

    def delete(self, name):
        """Delete one file, or an empty folder. True if there was one."""
        path = Path(self.path(name))
        if path.is_dir():
            path.rmdir()
        elif path.exists():
            path.unlink()
        else:
            return False
        return True

    # -- asking the user --------------------------------------------------
    def open_dialog(self, title="Open", kinds="All files (*)"):
        """Ask for a file to open. kinds: "Text (*.txt *.md)". None if cancelled."""
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getOpenFileName(None, title, "", kinds)[0] or None

    def save_dialog(self, title="Save", name="", kinds="All files (*)"):
        """Ask where to save. None if cancelled."""
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getSaveFileName(None, title, name, kinds)[0] or None

    def folder_dialog(self, title="Choose a folder"):
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getExistingDirectory(None, title) or None
