"""Turns a project into an app that runs without Python installed, using PyInstaller.
The app is for the kind of computer it is built on (a Mac builds a Mac app)."""

import argparse
import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pyengine import frozen, native
from pyengine.runtime import native_scripts
from pyengine.editor.appicon import project_image, write_icns
from pyengine.core import ModuleScript, ProjectError, Script, load_project, save_project

PACKAGE_ROOT = frozen.source_root()
LAUNCHER = """import sys
from pathlib import Path

from pyengine.player.app import main

raise SystemExit(main([str(Path(sys._MEIPASS) / "project"), *sys.argv[1:]]))
"""


class ExportError(Exception):
    pass


def script_imports(game):
    """Modules the project's scripts import. PyInstaller cannot see inside scripts."""
    names = set()
    for node in game.descendants():
        if isinstance(node, (Script, ModuleScript)) and getattr(node, "language", "python") != "c":
            try:
                tree = ast.parse(node.source)
            except SyntaxError as error:
                raise ExportError(f"script {node.name!r} has a syntax error on line "
                                  f"{error.lineno}") from None
            for part in ast.walk(tree):
                if isinstance(part, ast.Import):
                    names.update(alias.name for alias in part.names)
                elif isinstance(part, ast.ImportFrom) and part.module and not part.level:
                    names.add(part.module)
    return sorted(names)


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9 _-]", "", name).strip() or "Game"


def export(project, out, name=None):
    """Build the app and return its path."""
    project, out = Path(project).resolve(), Path(out).resolve()
    if importlib.util.find_spec("PyInstaller") is None:
        raise ExportError("PyInstaller is not installed. In Terminal run:\n"
                          "python3 -m pip install pyinstaller")
    game, kind = load_project(project)
    name = safe_name(name or project.name)
    product = f"{name}.app" if sys.platform == "darwin" else name
    target = out / product
    if target.exists() and not any(target.rglob("project/project.json")):
        raise ExportError(f"{target} already exists and was not made by PyEngine")
    with tempfile.TemporaryDirectory(prefix="pyengine-export-") as temp:
        temp = Path(temp)
        stage = temp / "project"
        save_project(game, stage, kind)
        if (project / "assets").is_dir():
            shutil.copytree(project / "assets", stage / "assets", dirs_exist_ok=True)
        for node in game.descendants():  # the app gets these ready made
            if type(node) is Script and node.enabled and (node.compiled or node.language == "c"):
                try:
                    built = native_scripts.build(node, temp / "compiling")
                except native_scripts.CompileError as error:
                    raise ExportError(str(error)) from None
                (stage / "compiled").mkdir(exist_ok=True)
                shutil.copy(built, stage / "compiled" / built.name)
        for backup in stage.rglob("*.bak"):
            backup.unlink()
        icon = temp / "icon.icns"
        write_icns(icon, project_image(project))
        launcher = temp / "launcher.py"
        launcher.write_text(LAUNCHER, encoding="utf-8")
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
                   "--name", name, "--distpath", str(temp / "dist"),
                   "--add-data", f"{native_scripts.HEADER}{os.pathsep}pyengine/native",
                   "--workpath", str(temp / "work"), "--specpath", str(temp),
                   "--paths", str(PACKAGE_ROOT), "--add-data", f"{stage}{os.pathsep}project",
                   "--collect-all", "glcontext", "--collect-all", "pymunk"]
        if sys.platform == "darwin":
            command += ["--icon", str(icon)]
        if native.LIBRARY.is_file():  # the C parts, if they have been built
            command += ["--add-binary", f"{native.LIBRARY}{os.pathsep}pyengine/native"]
        for module in ["math", *script_imports(game)]:
            command += ["--hidden-import", module]
        if subprocess.run([*command, str(launcher)], cwd=temp).returncode:
            raise ExportError("PyInstaller failed; its messages are above")
        out.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        shutil.move(temp / "dist" / product, target)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m pyengine.export", description=__doc__)
    parser.add_argument("project", help="project folder")
    parser.add_argument("out", help="folder to put the app in")
    parser.add_argument("--name", help="app name (default: the project folder's name)")
    args = parser.parse_args(argv)
    try:
        target = export(args.project, args.out, args.name)
    except (ExportError, ProjectError, OSError) as error:
        print(f"Error: {error}", flush=True)
        return 1
    print(f"Exported: {target}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
