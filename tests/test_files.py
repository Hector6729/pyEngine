"""What scripts can do with files and web servers."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import Game, Part, Script, Storage
from pyengine.runtime.data import DataStore
from pyengine.runtime.files import Files
from pyengine.runtime.scripting import Runtime


def test_reading_and_writing(tmp_path):
    files = Files(tmp_path / "mine")
    files.write("notes/today.txt", "héllo\n")
    files.append("notes/today.txt", "two\n")
    assert files.read("notes/today.txt") == "héllo\ntwo\n"
    assert files.lines("notes/today.txt") == ["héllo", "two"]
    assert files.read("none.txt", "") == "" and files.read_json("none.json", []) == []
    with pytest.raises(FileNotFoundError):
        files.read("none.txt")
    files.write_json("a.json", {"x": [1, 2]})
    files.write_csv("b.csv", [["name", "age"], ["A, B", 3]])
    files.write_bytes("c.bin", b"\0\1")
    assert files.read_json("a.json") == {"x": [1, 2]} and files.read_bytes("c.bin") == b"\0\1"
    assert files.read_csv("b.csv") == [["name", "age"], ["A, B", "3"]]
    assert files.list() == ["a.json", "b.csv", "c.bin", "notes/"] and files.list("nothing") == []
    files.rename("a.json", "notes/a.json")
    files.copy("c.bin", "d.bin")
    with pytest.raises(FileExistsError):
        files.rename("c.bin", "d.bin")
    assert files.size("d.bin") == 2
    assert files.delete("c.bin") and not files.delete("c.bin") and not files.exists("c.bin")
    with pytest.raises(OSError):
        files.delete("notes")  # not empty


def test_a_plain_name_stays_in_the_projects_folder(tmp_path):
    files = Files(tmp_path / "mine")
    with pytest.raises(ValueError, match="outside"):
        files.write("../oops.txt", "")
    files.write(str(tmp_path / "chosen.txt"), "x")  # a full path is meant
    assert (tmp_path / "chosen.txt").read_text() == "x"


def run(source, tmp_path, check, kind=None):
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QObject, QTimer
    game, said, later = Game(), [], QObject()
    if kind:
        kind(game)
    Script("Main", game.scripts, source=source)
    runtime = Runtime(game, lambda s, f: QTimer.singleShot(int(s * 1000), later, f), said.append,
                      data=DataStore(game.id, tmp_path))
    runtime.start()
    end = time.monotonic() + 5
    while not check(said) and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.002)
    runtime.stop()
    return said


class Web(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(404 if "lost" in self.path else 200)
        self.end_headers()
        self.wfile.write(json.dumps({"path": self.path, "key": self.headers.get("Key")}).encode())

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(201)
        self.end_headers()
        self.wfile.write(body + self.headers["Content-Type"].encode())

    def log_message(self, *_):
        pass


def test_asking_a_web_server(tmp_path):
    server = HTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    said = run(f"""
base = "http://127.0.0.1:{server.server_port}"
reply = await http.get(base + "/a", headers={{"Key": "k"}})
print(reply.ok, reply.status, reply.json())
reply = await http.get(base + "/lost")
print(reply.ok, reply.status, repr(reply.error))
reply = await http.post(base, {{"score": 3}})
print(reply.status, reply.text)
reply = await http.get("http://127.0.0.1:1/")
print(reply.ok, reply.status, bool(reply.error))
try:
    http.get("file:///etc/passwd")
except ValueError as error:
    print("no")
""", tmp_path, lambda said: "no" in said)
    server.shutdown()
    server.server_close()
    assert said == ["True 200 {'path': '/a', 'key': 'k'}", "False 404 ''",
                    "201 {\"score\": 3}application/json", "False 0 True", "no"]


def test_files_in_a_script_and_scripts_in_copies(tmp_path):
    def enemy(game):
        made = Part("Enemy", next(c for c in game.children if isinstance(c, Storage)))
        Script("Brain", made, source="print('alive', script.parent.name)")
    said = run("""
files.write("best.txt", 12)
print(files.read("best.txt"))
enemy = game.storage.find("Enemy").clone()
enemy.parent = game.workspace
enemy.name = "Bob"
""", tmp_path, lambda said: len(said) == 2, enemy)
    assert said == ["12", "alive Bob"]
