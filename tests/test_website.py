import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import pytest

from pyengine import builds, website
from pyengine.core import ProjectError, Script, load_project, save_project

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"

# Runs a built website's game.zip the way the browser does: no Qt, no OpenGL.
PLAY = """
import builtins, json, sys
real = builtins.__import__
def guard(name, *rest, **named):
    if name.startswith("PySide6") or name == "moderngl":
        raise ImportError("not in a browser: " + name)
    return real(name, *rest, **named)
builtins.__import__ = guard
sys.path.insert(0, sys.argv[1])
from pyengine.website.browser import Player
assert __import__("pyengine").__file__.startswith(sys.argv[1])
player = Player(sys.argv[1] + "/project", lambda line: None, {})
for number in range(30):
    events = sys.argv[2] if number == 20 else "[]"
    events = events.replace("$button", next((n.id for n in player.game.gui.descendants()
                            if getattr(n, "text", None) == "7"), ""))
    frame = json.loads(player.frame(events, 1 / 60))
    if number == 0:
        first = frame
print(json.dumps({"first": first, "last": frame, "log": list(
    player.runtime._reported),
    "texts": [n.text for n in player.game.gui.descendants() if hasattr(n, "text")]}))
"""


def play(tmp_path, example, events=()):
    folder = website.export(EXAMPLES / example, tmp_path / "out")
    unpacked = tmp_path / "unpacked"
    with zipfile.ZipFile(folder / "game.zip") as archive:
        archive.extractall(unpacked)
    done = subprocess.run([sys.executable, "-c", PLAY, str(unpacked), json.dumps(list(events))],
                          capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    return folder, json.loads(done.stdout.splitlines()[-1])


def test_a_website_has_a_page_the_player_and_the_game(tmp_path):
    folder = website.export(EXAMPLES / "calculator", tmp_path, "My <Calc>")
    assert folder.name == "My Calc website"
    page = (folder / "index.html").read_text()
    assert "My Calc" in page and website.PYODIDE in page and "$" not in page.split("<script>")[0]
    assert {"index.html", "player.js", "game.zip"} <= {p.name for p in folder.iterdir()}
    assert not (folder / "stage").exists()
    website.export(EXAMPLES / "calculator", tmp_path, "My <Calc>")  # again, over its own


@pytest.mark.parametrize("example", ["calculator", "spreadsheet", "platformer", "obby", "shooter"])
def test_every_example_runs_without_qt(tmp_path, example):
    _, result = play(tmp_path, example)
    window = result["first"]["windows"][0]
    assert window["inside"] and not result["log"]
    if example in ("obby", "shooter"):
        assert window["scene"]["draws"] and window["scene"]["meshes"]
        assert not result["last"]["windows"][0]["scene"]["meshes"]  # shapes are sent once
    if example == "platformer":
        assert window["scene"]["quads"]


def test_clicking_a_button_runs_its_script(tmp_path):
    _, result = play(tmp_path, "calculator", [{"t": "click", "id": "$button"}])
    assert result["texts"].count("7") == 2  # the key itself, and now the display


def test_it_will_not_write_over_a_folder_it_did_not_make(tmp_path):
    (tmp_path / "calculator website").mkdir()
    (tmp_path / "calculator website" / "mine.txt").write_text("keep")
    with pytest.raises(ProjectError):
        website.export(EXAMPLES / "calculator", tmp_path)
    assert (tmp_path / "calculator website" / "mine.txt").read_text() == "keep"


def test_compiled_scripts_are_refused(tmp_path):
    game, kind = load_project(EXAMPLES / "calculator")
    next(n for n in game.descendants() if isinstance(n, Script)).compiled = True
    save_project(game, tmp_path / "project", kind)
    with pytest.raises(ProjectError, match="compiled"):
        website.export(tmp_path / "project", tmp_path / "out")


def test_the_built_website_is_served(tmp_path):
    folder = website.export(EXAMPLES / "calculator", tmp_path)
    server, address = website.serve(folder)
    try:
        with urllib.request.urlopen(address + "player.js", timeout=10) as reply:
            assert reply.status == 200 and b"loadPyodide" in reply.read()
    finally:
        server.shutdown()
        server.server_close()


def test_the_zip_has_index_html_at_the_top(tmp_path):
    made = builds.website_zip(EXAMPLES / "calculator", tmp_path)
    with zipfile.ZipFile(made) as archive:
        assert "index.html" in archive.namelist()
    builds.website_zip(EXAMPLES / "calculator", tmp_path)  # again, over its own
    made.write_bytes(b"something else")
    with pytest.raises(ProjectError):
        builds.website_zip(EXAMPLES / "calculator", tmp_path)


def test_apps_have_no_server(tmp_path):
    with pytest.raises(ProjectError):
        builds.server_zip(EXAMPLES / "calculator", tmp_path)


def test_the_server_package_starts_and_listens(tmp_path):
    made = builds.server_zip(EXAMPLES / "obby", tmp_path, "Obby")
    with zipfile.ZipFile(made) as archive:
        archive.extractall(tmp_path / "unpacked")
    folder = tmp_path / "unpacked" / "Obby server"
    process = subprocess.Popen([sys.executable, "-u", "start.py", "--port", "0"], cwd=folder,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        line = process.stdout.readline()
        while line and "join" not in line:
            line = process.stdout.readline()
        assert "join" in line
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_the_editor_builds_a_website_with_unsaved_changes(tmp_path):
    from PySide6.QtWidgets import QApplication

    from pyengine.editor.main_window import Editor

    app = QApplication.instance() or QApplication([])
    editor = Editor()
    try:
        editor.open_project(str(EXAMPLES / "calculator"))
        editor.game.gui.children[0].title = "Changed, not saved"
        made = editor.build_to("web", tmp_path)
        with zipfile.ZipFile(made / "game.zip") as archive:
            assert any(b"Changed, not saved" in archive.read(n) for n in archive.namelist()
                       if n.startswith("project/") and n.endswith(".json"))
        window = editor._build_window()
        assert window.choices["web"].isChecked() and not window.choices["server"].isEnabled()
        editor.try_website(made)
        editor.stop_serving()
    finally:
        editor.saved_state = editor.history.state
        editor.close()
        app.processEvents()
