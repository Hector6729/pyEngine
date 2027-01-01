"""Turns a project into a website: a folder to put on any web host.

python3 -m pyengine.website <project> <out> [--name NAME] [--serve]
"""

import functools
import html
import json
import shutil
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template

from pyengine import frozen
from pyengine.core import ModuleScript, ProjectError, Script, load_project, save_project
from pyengine.runtime import shaders

# Python in the browser, and the 2D physics built for it. The page fetches both.
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.3/full/"
PYMUNK = ("https://files.pythonhosted.org/packages/51/af/5837db3d906cb892e9026be81970b44512d822307800"
          "b8963deedba0c8a8/pymunk-7.3.1-cp313-cp313-pyemscripten_2025_0_wasm32.whl")


def export(project, out, name=None, pyodide=PYODIDE, pymunk=PYMUNK):
    """Write the website into out/<name> website and return that folder."""
    project, out = Path(project).resolve(), Path(out).resolve()
    game, kind = load_project(project)
    for node in game.descendants():
        if isinstance(node, (Script, ModuleScript)) and (
                getattr(node, "compiled", False) or getattr(node, "language", "python") == "c"):
            raise ProjectError(f"script {node.name!r} is compiled, which websites cannot run")
    name = "".join(c for c in (name or project.name) if c.isalnum() or c in " _-").strip() or "Game"
    target = out / f"{name} website"
    if target.exists() and not (target / "game.zip").is_file():
        raise ProjectError(f"{target} already exists and was not made by PyEngine")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    stage = target / "stage"
    save_project(game, stage, kind)
    root = frozen.source_root() / "pyengine"
    with zipfile.ZipFile(target / "game.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for part in ("", "core", "runtime", "native", "website"):
            for source in sorted((root / part).glob("*.py")):
                archive.write(source, source.relative_to(root.parent).as_posix())
        for file in sorted(stage.rglob("*")):
            if file.is_file() and file.suffix != ".bak":
                archive.write(file, f"project/{file.relative_to(stage).as_posix()}")
        assets = project / "assets"
        for file in sorted(assets.rglob("*")) if assets.is_dir() else ():
            if file.is_file() and not file.is_symlink():
                archive.write(file, f"project/assets/{file.relative_to(assets).as_posix()}")
    shutil.rmtree(stage)
    if (project / "assets").is_dir():  # the page shows pictures and plays sounds itself
        shutil.copytree(project / "assets", target / "assets",
                        ignore=lambda folder, names: [n for n in names
                                                      if (Path(folder) / n).is_symlink()])
    config = json.dumps({"pyodide": pyodide, "pymunk": pymunk, "id": game.id}).replace("<", "\\u003c")
    page = Template((root / "website" / "index.html").read_text(encoding="utf-8")).safe_substitute(
        title=html.escape(name), config=config, loader=html.escape(pyodide))
    (target / "index.html").write_text(page, encoding="utf-8")
    (target / "shaders.js").write_text(
        f"window.PYENGINE_SHADERS = {json.dumps(_shaders())};\n", encoding="utf-8")
    shutil.copy(root / "website" / "player.js", target / "player.js")  # the editor app keeps sources here
    return target


def _shaders():
    """The desktop renderer's shaders, in the words WebGL 2 uses."""
    top = "#version 300 es\nprecision highp float;\nprecision highp sampler2DShadow;\n"
    found = {name: getattr(shaders, constant).replace("#version 330\n", top, 1)
             for name, constant in (("vertex", "VERTEX"), ("fragment", "FRAGMENT"),
                                    ("skyVertex", "SKY_VERTEX"), ("skyFragment", "SKY_FRAGMENT"),
                                    ("depthVertex", "DEPTH_VERTEX"),
                                    ("depthFragment", "DEPTH_FRAGMENT"))}
    return {**found, **{name: shaders.MATERIALS[name] for name in ("glass", "water")}}


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def serve(folder, port=0):
    """Serve a website to this computer only, in the background. Returns (server, address)."""
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 functools.partial(_Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"
