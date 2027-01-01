"""Build targets besides the desktop app: a website, a zipped website and a multiplayer server.

python3 -m pyengine.website builds a website from the command line;
python3 -m pyengine.builds server <project> <out> makes a server.
"""

import argparse
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from pyengine import frozen, website
from pyengine.core import ProjectError, load_project

# name -> what the Build window says about it
TARGETS = {
    "app": ("Desktop app", "Runs without Python, on the kind of computer it is built on."),
    "web": ("Website", "A folder to put on any web host. Runs in the visitor's browser."),
    "webzip": ("Website .zip", "The same, zipped: upload it to itch.io as an HTML game."),
    "server": ("Multiplayer server", "A zip to unpack on a computer that stays on. Needs Python."),
}

START = '''"""Starts the server: python3 start.py [--port N] [--password WORD]"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # there is no screen

from pyengine.player.app import main  # noqa: E402

raise SystemExit(main([str(Path(__file__).parent / "project"), "--server", *sys.argv[1:]]))
'''

README = """# {name}: multiplayer server

    python3 -m pip install -r requirements.txt
    python3 start.py

Players join with this computer's address. Add --password WORD to require one.
This runs the project's scripts, which are ordinary Python.
"""


def _safe(name):
    return "".join(c for c in name if c.isalnum() or c in " _-").strip() or "Game"


def _ours(target, marker):
    """Never write over a zip that something else made."""
    if target.exists():
        try:
            with zipfile.ZipFile(target) as archive:
                if any(n.endswith(marker) for n in archive.namelist()):
                    return
        except zipfile.BadZipFile:
            pass
        raise ProjectError(f"{target} already exists and was not made by PyEngine")


def website_zip(project, out, name=None):
    name, out = _safe(name or Path(project).name), Path(out).resolve()
    target = out / f"{name} website.zip"
    _ours(target, "game.zip")
    with tempfile.TemporaryDirectory(prefix="pyengine-web-") as temp:
        folder = website.export(project, temp, name)
        out.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(folder.rglob("*")):
                if file.is_file():  # index.html sits at the top, as web hosts expect
                    archive.write(file, file.relative_to(folder).as_posix())
    return target


def server_zip(project, out, name=None):
    project, out = Path(project).resolve(), Path(out).resolve()
    _, kind = load_project(project)
    if kind == "app":
        raise ProjectError("only 2D and 3D games can have a multiplayer server")
    name = _safe(name or project.name)
    target = out / f"{name} server.zip"
    _ours(target, "start.py")
    out.mkdir(parents=True, exist_ok=True)
    package = frozen.source_root() / "pyengine"
    top = f"{name} server"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(package.rglob("*")):
            if file.suffix in (".py", ".c", ".h") and "__pycache__" not in file.parts:
                archive.write(file, f"{top}/{file.relative_to(package.parent).as_posix()}")
        for folder, folders, files in os.walk(project):  # links are left out
            folders[:] = [f for f in folders if not f.startswith(".")]
            for file in files:
                path = Path(folder) / file
                if not path.is_symlink() and not file.startswith(".") and path.suffix != ".bak":
                    archive.write(path, f"{top}/project/{path.relative_to(project).as_posix()}")
        archive.writestr(f"{top}/start.py", START)
        archive.writestr(f"{top}/requirements.txt", "PySide6>=6.10\nmoderngl>=5.12\npymunk>=7\n")
        archive.writestr(f"{top}/README.md", README.format(name=name))
    return target


BUILDERS = {"web": website.export, "webzip": website_zip, "server": server_zip}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m pyengine.builds", description=__doc__)
    parser.add_argument("target", choices=BUILDERS)
    parser.add_argument("project", help="project folder")
    parser.add_argument("out", help="folder to put it in")
    parser.add_argument("--name")
    args = parser.parse_args(argv)
    try:
        made = BUILDERS[args.target](args.project, args.out, args.name)
    except (ProjectError, OSError) as error:
        print(f"Error: {error}", flush=True)
        return 1
    print(f"Built: {made}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
