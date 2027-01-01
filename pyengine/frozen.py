"""Differences when the editor runs as a packaged app instead of from the source folder."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

# The launcher of the packaged editor sets this. Exported games are frozen too, but are not it.
EDITOR = "PYENGINE_EDITOR_APP"
PLACES = ("/Library/Frameworks/Python.framework/Versions/{v}/bin/python3",
          "/opt/homebrew/bin/python{v}", "/usr/local/bin/python{v}")


def is_editor():
    return getattr(sys, "frozen", False) and os.environ.get(EDITOR) == "1"


def source_root():
    """The folder to put on PYTHONPATH so that another Python can import pyengine."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "source"
    return Path(__file__).resolve().parents[1]


def python_with(*modules):
    """A Python that has these modules. In the packaged editor that is one installed on the
    computer, of the same version as the app's own. None if there is none."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    version = f"{sys.version_info[0]}.{sys.version_info[1]}"
    # An app started from Finder has a very short PATH, so look in the usual places too.
    found = [shutil.which(f"python{version}"), *(p.format(v=version) for p in PLACES)]
    check = f"import sys\nassert sys.version_info[:2] == {tuple(sys.version_info[:2])}\n"
    check += "".join(f"import {m}\n" for m in modules)
    for python in filter(None, found):
        try:
            if subprocess.run([python, "-c", check], capture_output=True,
                              timeout=30).returncode == 0:
                return python
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None
