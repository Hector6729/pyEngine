"""What a running app remembers between starts: plain JSON, one file per project."""

import json
import os
import re
from pathlib import Path

from pyengine.core.serialize import write_atomically


class DataStore:
    def __init__(self, project_id, folder=None):
        if not re.fullmatch(r"[0-9a-f]{32}", project_id):
            raise ValueError("not a project id")
        folder = folder or os.environ.get("PYENGINE_DATA")
        if not folder:
            from PySide6.QtCore import QStandardPaths
            base = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
            folder = Path(base) / "PyEngine"
        self.path = Path(folder) / f"{project_id}.json"

    def _read(self):
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{self.path} is damaged")
        return data

    def load(self, key, default=None):
        return self._read().get(key, default)

    def save(self, key, value):
        data = {**self._read(), key: value}
        write_atomically(self.path, json.dumps(data, indent=2, allow_nan=False) + "\n")
