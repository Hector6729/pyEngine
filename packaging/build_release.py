"""Builds the PyEngine app. Run it on the kind of computer the app is for:

    python3 packaging/build_release.py

On a Mac the result is dist/PyEngine.app and dist/PyEngine-mac.zip. It installs what it needs
into packaging/.venv, so your own Python is left alone."""

import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "packaging" / ".venv"
NEEDS = ["PySide6>=6.10", "moderngl>=5.12", "pymunk>=7", "pyinstaller>=6.22"]
# Scripts are invisible to PyInstaller, so name what they are likely to import.
SCRIPT_MODULES = ("math", "random", "json", "csv", "datetime", "time", "re", "itertools",
                  "collections", "functools", "dataclasses", "enum", "heapq", "statistics",
                  "pathlib", "string", "decimal", "fractions", "copy", "bisect", "colorsys")


def build(python, out):
    """Run PyInstaller with this Python, which must have everything in NEEDS."""
    subprocess.run([python, "-m", "pyengine.native.build"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix="pyengine-release-") as temp:
        temp = Path(temp)
        source = temp / "pyengine"
        shutil.copytree(ROOT / "pyengine", source, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "examples", temp / "examples",
                        ignore=shutil.ignore_patterns("__pycache__", "*.bak", "*.py[co]"))
        icon = temp / "icon.icns"
        subprocess.run([python, "-c", "import sys; from PySide6.QtGui import QGuiApplication;"
                        "from pyengine.editor.appicon import default_image, write_icns;"
                        "app = QGuiApplication([]); write_icns(sys.argv[1], default_image())",
                        str(icon)], cwd=ROOT, check=True,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        sep = os.pathsep
        library = ROOT / "pyengine" / "native" / "_physics3d.so"
        command = [python, "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", "PyEngine",
                   "--distpath", str(out), "--workpath", str(temp / "work"),
                   "--specpath", str(temp), "--paths", str(ROOT),
                   "--add-data", f"{source}{sep}source/pyengine",
                   "--add-data", f"{temp / 'examples'}{sep}examples",
                   "--add-data", f"{ROOT / 'pyengine' / 'native' / 'engine.h'}{sep}pyengine/native",
                   "--add-binary", f"{library}{sep}pyengine/native",
                   "--collect-submodules", "pyengine", "--collect-all", "glcontext",
                   "--collect-all", "pymunk"]
        if sys.platform == "darwin":
            command += ["--icon", str(icon), "--osx-bundle-identifier", "org.pyengine.editor"]
        for module in SCRIPT_MODULES:
            command += ["--hidden-import", module]
        subprocess.run([*command, str(ROOT / "packaging" / "editor_launcher.py")], cwd=temp,
                       check=True)


def main():
    if not ENV.exists():
        print("Setting up (only the first time)...", flush=True)
        venv.create(ENV, with_pip=True)
    python = str(ENV / "bin" / "python3")
    subprocess.run([python, "-m", "pip", "install", "--quiet", *NEEDS], check=True)
    out = ROOT / "dist"
    build(python, out)
    if sys.platform == "darwin":
        archive = out / "PyEngine-mac.zip"
        archive.unlink(missing_ok=True)
        # ditto keeps the links and permissions an app needs; a plain zip would not.
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(out / "PyEngine.app"),
                        str(archive)], check=True)
        print(f"Done: {out / 'PyEngine.app'}\nTo share it: {archive}")
    else:
        print(f"Done: {out / 'PyEngine'}")


if __name__ == "__main__":
    main()
