"""Multiplayer: a server and players, each with their own copy of the game, over real sockets."""

import socket
import struct
import time

import pytest
from PySide6.QtWidgets import QApplication

from pyengine.core import (Camera3D, Character, ClickDetector, Controller, Folder, Part,
                           ProximityPrompt, Script, Sprite, Vector2, Vector3, load_project,
                           save_project, Game)
from pyengine.runtime import wire
from pyengine.runtime.scripting import Runtime
from pyengine.runtime.world_qt import GameLoop


class View:
    def redraw(self):
        pass


class Computer:
    def __init__(self, folder):
        from PySide6.QtCore import QObject, QTimer
        self.game, _ = load_project(folder)
        self.said = []
        self.later = QObject()
        self.runtime = Runtime(self.game, lambda s, f: QTimer.singleShot(int(s * 1000), self.later,
                                                                         f), self.said.append)
        self.net, self.world = self.runtime.network, self.game.workspace
        self.loop = GameLoop(self.game, self.later, self.runtime)
        self.runtime.start()


@pytest.fixture
def table(tmp_path):
    """Make computers that all have the same game."""
    QApplication.instance() or QApplication([])
    game = Game("Arena")
    Part("Floor", game.workspace, size=Vector3(80, 80, 2), position=Vector3(0, 0, -1),
         anchored=True)
    player = Character("Player", game.workspace, position=Vector3(0, 0, 2.5))
    Controller("Controller", player)
    Camera3D("Camera", game.workspace, target=player)
    Script("Rules", game.scripts, runs_on="server",
           source="every(0.1, lambda: print('rules'))\n")
    door = Part("Door", game.workspace, position=Vector3(6, 0, 2), anchored=True)
    ProximityPrompt("Open", door)
    ClickDetector("Click", door)
    save_project(game, tmp_path / "game", "3d")
    made = []

    def computer():
        made.append(Computer(tmp_path / "game"))
        return made[-1]

    yield computer
    for each in reversed(made):
        each.runtime.stop()


def until(check, *computers, seconds=5):
    """Let everything run until something is so."""
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "it never happened"
        QApplication.processEvents()
        for each in computers:
            each.loop.step()
        time.sleep(0.002)


def run(seconds, *computers):
    end = time.monotonic() + seconds
    until(lambda: time.monotonic() > end, *computers, seconds=seconds + 5)


def meet(computer, count=1, **options):
    server = computer()
    server.net.host(port=0, **options)
    players = [computer() for _ in range(count)]
    for n, each in enumerate(players):
        each.net.join("127.0.0.1", server.net.port, name=f"Guest {n}",
                      password=options.get("password", ""))
        until(lambda: each.net.mode == "client", server, each)
    return server, *players


def near(a, b, gap=0.1):
    return max(map(abs, a - b)) < gap


def test_players_see_each_other_move(table):
    server, ann, ben = meet(table, 2)
    assert ann.net.me.character is ann.world.find("Camera").target, "the camera follows your own"
    everyone = (server, ann, ben)
    until(lambda: len(ben.net.players) == 3 and len(ann.net.players) == 3, *everyone)
    assert [p.name for p in server.net.players] == ["Host", "Guest 0", "Guest 1"]
    body, still = ann.net.me.character, ben.net.me.character.position.x
    ann.runtime.input.press("D")
    run(0.5, *everyone)
    ann.runtime.input.release("D")
    run(0.4, *everyone)
    assert body.position.x > 2, "she walked"
    for other in (server, ben):
        seen = next(p for p in other.net.players if p.name == "Guest 0").character
        assert seen is not body and near(seen.position, body.position)
    assert abs(ben.net.me.character.position.x - still) < 0.1, "nobody else did"
    server.runtime.input.press("A")
    run(0.4, *everyone)
    server.runtime.input.release("A")
    run(0.4, *everyone)
    host = next(p for p in ann.net.players if p.name == "Host").character
    assert host.position.x < -2 and near(host.position, server.net.me.character.position)


def test_the_world_is_the_servers(table):
    server, ann = meet(table)
    ball = Part("Ball", server.world, position=Vector3(3, 9, 12))
    folder = Folder("Things", server.world)
    until(lambda: ann.world.find("Ball") and ann.world.find("Things"), server, ann)
    until(lambda: ball.grounded, server, ann)
    run(0.3, server, ann)
    seen = ann.world.find("Ball")
    assert near(seen.position, ball.position)
    ball.parent = folder
    ball.name = "Moved"
    until(lambda: seen.parent is ann.world.find("Things") and seen.name == "Moved", server, ann)
    server.world.set_attribute("score", 7)
    heard = []
    ann.world.attribute_changed.connect(heard.append)
    until(lambda: heard == ["score"] and ann.world.get_attribute("score") == 7, server, ann)
    ball.destroy()
    until(lambda: seen._destroyed, server, ann)
    Part("Mine", ann.world)
    run(0.2, server, ann)
    assert server.world.find("Mine") is None, "what a player adds is only theirs"


def test_somebody_joining_late_gets_the_world_as_it_is(table):
    server = table()
    server.world.find("Door").destroy()
    Part("New", server.world, anchored=True, position=Vector3(1, 2, 3))
    server.net.host(port=0)
    ann = table()
    ann.net.join(f"127.0.0.1:{server.net.port}")
    until(lambda: ann.net.mode == "client", server, ann)
    assert ann.world.find("Door") is None and ann.world.find("New").position == Vector3(1, 2, 3)


def test_rules_only_run_on_the_server(table):
    server, ann = meet(table)
    ann.runtime._reported.clear()
    ann.said.clear()
    server.said.clear()
    run(0.5, server, ann)
    assert "rules" in server.said and "rules" not in ann.said


def test_messages(table):
    server, ann, ben = meet(table, 2)
    got = []
    server.net.on("guess", lambda player, data: got.append((player.name, data)))
    for each in (server, ann, ben):
        each.net.on("news", lambda player, data, who=each: got.append((who, player, data)))
    ann.net.to_server("guess", {"number": 5, "at": Vector3(1, 2, 3)})
    until(lambda: got, server, ann, ben)
    assert got == [("Guest 0", {"number": 5, "at": [1, 2, 3]})]
    got.clear()
    server.net.to_server("guess", 1)
    assert got == [("Host", 1)], "the host's own arrive too"
    got.clear()
    server.net.to_all("news", [1])
    until(lambda: len(got) == 3, server, ann, ben)
    assert {who for who, *_ in got} == {server, ann, ben}
    got.clear()
    server.net.to_player(server.net.players[2], "news", "psst")
    until(lambda: got, server, ann, ben)
    assert got == [(ben, None, "psst")]
    with pytest.raises(RuntimeError, match="only the server"):
        ann.net.to_all("news")
    with pytest.raises(TypeError, match="cannot be sent"):
        ann.net.to_server("guess", object())


def test_alone_messages_and_scripts_work_the_same(table):
    alone, got = table(), []
    assert alone.net.is_server and alone.net.me.character is alone.world.find("Player")
    alone.net.on("hello", lambda player, data: got.append((player, data)))
    alone.net.to_server("hello", (1, 2))
    alone.net.to_all("hello", "x")
    assert got == [(alone.net.me, [1, 2]), (None, "x")]


def test_the_server_can_move_hurt_and_touch_a_player(table):
    server, ann = meet(table)
    them, mine = server.net.players[1].character, ann.net.me.character
    touched = []
    them.touched.connect(lambda other: touched.append(other.name))
    run(0.3, server, ann)
    ann.runtime.input.press("D")  # she keeps sending where she is
    them.position = Vector3(-20, 10, 5)
    until(lambda: mine.position.y > 9, server, ann)
    ann.runtime.input.release("D")
    run(0.4, server, ann)
    assert near(them.position, mine.position) and them.position.x < -5
    assert "Floor" in touched
    steering = them.find("Controller")
    died = []
    steering.died.connect(lambda: died.append(True))
    steering.take_damage(30)
    until(lambda: mine.find("Controller").health == 70, server, ann)
    steering.take_damage(70)
    until(lambda: died, server, ann)
    mine.find("Controller").respawn_after = 0.2
    until(lambda: steering.health == 100, server, ann)


def test_prompts_and_clicks_reach_the_server(table):
    server, ann = meet(table)
    used = []
    door = server.world.find("Door")
    door.find("Open").triggered.connect(lambda: used.append(server.net.sender.name))
    door.find("Click").clicked.connect(lambda: used.append("click"))
    until(lambda: ann.world.find("Door").find("Open").shown, server, ann)
    ann.runtime.input.press("E")
    until(lambda: used == ["Guest 0"], server, ann)
    ann.world.find("Door").find("Click").clicked.fire()
    until(lambda: used[-1] == "click", server, ann)
    ann.net.me.character.position = Vector3(-30, 0, 3)
    run(0.2, server, ann)
    used.clear()
    ann.world.find("Door").find("Open").triggered.fire()  # a cheat: nowhere near it
    run(0.2, server, ann)
    assert used == []


def test_coming_and_going(table):
    server = table()
    log = []
    server.net.player_joined.connect(lambda p: log.append("+" + p.name))
    server.net.player_left.connect(lambda p: log.append("-" + p.name))
    server.net.host(port=0, max_players=2)
    ann, ben = table(), table()
    ann.net.disconnected.connect(log.append)
    ann.net.join("127.0.0.1", server.net.port, name="Ann")
    until(lambda: ann.net.mode == "client", server, ann)
    answer = ben.net.join("127.0.0.1", server.net.port)
    until(lambda: answer.done, server, ben)
    assert answer.result is False and "full" in ben.net.error
    assert len(server.world.children) == 5
    ann.net.leave()
    until(lambda: "-Ann" in log, server, ann)
    assert len(server.world.children) == 4, "her character went with her"
    ann.net.join("127.0.0.1", server.net.port, name="Ann")
    until(lambda: ann.net.mode == "client", server, ann)
    server.net.players[1].kick("Be nice")
    until(lambda: "Be nice" in log, server, ann)
    ann.net.join("127.0.0.1", server.net.port, name="Ann")
    until(lambda: ann.net.mode == "client", server, ann)
    server.net.leave()
    until(lambda: ann.net.mode == "alone", ann)
    assert "closed" in ann.net.error and server.net.mode == "alone"


def test_what_can_go_wrong_when_joining(table, tmp_path):
    server, ann = table(), table()
    server.net.host(port=0, password="sesame")
    port = server.net.port
    for address, password, why in (("", "", "address"), ("127.0.0.1:x", "", "address"),
                                   ("127.0.0.1:1", "", "refused"),
                                   (f"127.0.0.1:{port}", "guess", "Wrong password")):
        answer = ann.net.join(address, password=password)
        until(lambda: answer.done, server, ann)
        assert answer.result is False and why in ann.net.error
    answer = ann.net.join("127.0.0.1", port, password="sesame")
    until(lambda: answer.done, server, ann)
    assert answer.result is True
    with pytest.raises(OSError, match="cannot use port"):
        table().net.host(port=port)
    save_project(Game("Other"), tmp_path / "other", "3d")
    stranger = Computer(tmp_path / "other")
    answer = stranger.net.join("127.0.0.1", port, password="sesame")
    until(lambda: answer.done, server)
    assert "another game" in stranger.net.error
    stranger.runtime.stop()


def test_a_server_nobody_plays_on(table):
    server = table()
    server.net.host(port=0, dedicated=True)
    assert server.net.me is None and server.net.players == []
    assert server.world.find("Player") is None
    ann = table()
    ann.net.join("127.0.0.1", server.net.port, name="Ann")
    until(lambda: ann.net.mode == "client", server, ann)
    assert ann.net.me.character.parent is ann.world and len(ann.net.players) == 1


def test_finding_games(table):
    server, ann = table(), table()
    server.net.host(port=0, name="Zoë")
    search = ann.net.find_games(server.net.port, seconds=0.3)
    until(lambda: search.done, server, ann)
    assert search.result and search.result[0]["name"] == "Zoë"
    assert search.result[0]["port"] == server.net.port


@pytest.mark.parametrize("sent", [
    b"\xff\xff\xff\xff", b"GET / HTTP/1.1\r\n\r\n", struct.pack(">I", 5) + b"[1,2]",
    wire.pack({"t": "own", "seen": 0, "body": {}}), wire.pack({"t": "hello"}),
    struct.pack(">I", 2000) + b"[" * 2000])
def test_strangers_talking_nonsense_are_cut_off(table, sent):
    server = table()
    server.net.host(port=0)
    with socket.create_connection(("127.0.0.1", server.net.port)) as line:
        line.sendall(sent)
        line.settimeout(0.01)

        def gone():
            try:
                return line.recv(4096) == b""
            except TimeoutError:
                return False
            except ConnectionError:
                return True

        until(gone, server)
    assert len(server.net.players) == 1


def test_a_player_cannot_do_more_than_play(table):
    """Messages a cheater could send by changing their own copy."""
    server, ann = meet(table)
    run(0.2, server, ann)
    them, peer = server.net.players[1].character, ann.net._peer
    floor = server.world.find("Floor")
    peer.send({"t": "own", "seen": ann.net._seen, "health": 1e9,
               "body": {"position": [1, 2, 3], "size": [99, 99, 99], "anchored": True}})
    until(lambda: them.position == Vector3(1, 2, 3) or near(them.position, Vector3(1, 2, 3), 3),
          server)
    assert them.size != Vector3(99, 99, 99) and not them.anchored
    assert them.find("Controller").health == 100
    peer.send({"t": "fire", "id": floor.id})
    peer.send({"t": "world", "changes": [["remove", floor.id]], "values": [], "forced": 0})
    until(lambda: len(server.net.players) == 1, server)
    assert not floor._destroyed


def test_a_server_cannot_send_code(table):
    server, ann = meet(table)
    for kind in ("Script", "ModuleScript", "Game", "Instance", "Nothing"):
        with pytest.raises(wire.BadMessage):
            ann.net._new(kind)
    Script("Evil", server.world, source="print('evil')")
    holder = Part("Holder", server.world, anchored=True)
    Script("Evil", holder, source="print('evil')")
    until(lambda: ann.world.find("Holder"), server, ann)
    run(0.2, server, ann)
    assert "evil" in server.said and "evil" not in ann.said
    assert not ann.world.find("Holder").children


def test_sprites_too(tmp_path):
    QApplication.instance() or QApplication([])
    game = Game("Flat")
    Sprite("Ground", game.workspace, position=Vector2(0, -100), size=Vector2(900, 40),
           physics="static")
    hero = Sprite("Hero", game.workspace, physics="dynamic", fixed_rotation=True)
    Controller("Controller", hero, walk_speed=220.0, jump_power=430.0)
    Sprite("Coin", game.workspace, position=Vector2(120, -60), physics="static", can_collide=False)
    save_project(game, tmp_path, "2d")
    server, ann = meet(lambda: Computer(tmp_path))
    found = []
    server.world.find("Coin").touched.connect(found.append)
    run(0.5, server, ann)
    ann.runtime.input.press("D")
    until(lambda: ann.net.me.character.position.x > 120, server, ann)
    ann.runtime.input.release("D")
    run(0.4, server, ann)
    them = server.net.players[1].character
    assert near(them.position, ann.net.me.character.position, 3) and them in found
    ann.runtime.stop()
    server.runtime.stop()


def test_a_server_program_and_playing_together(tmp_path):
    """The real thing: a server without a window, and the editor's Play Together."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    from PySide6.QtCore import QSettings
    from pyengine.editor.main_window import Editor
    app = QApplication.instance() or QApplication([])
    editor = Editor(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    editor.new_3d_project()
    menu = editor.insert_template("Multiplayer menu")
    assert menu.parent is editor.game.gui.children[0]
    save_project(editor.game, tmp_path / "game", "3d")
    with socket.socket() as spare:
        spare.bind(("127.0.0.1", 0))
        port = str(spare.getsockname()[1])
    root = str(Path(__file__).parents[1])
    environment = {**os.environ, "PYTHONPATH": root, "QT_QPA_PLATFORM": "offscreen"}
    command = [sys.executable, "-m", "pyengine.player", str(tmp_path / "game"), "--port", port]
    server = subprocess.Popen([*command, "--server"], env=environment, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines = []
    while "stop the server" not in "".join(lines[-1:]):
        lines.append(server.stdout.readline())
        assert lines[-1], lines
    guest = subprocess.Popen([*command, "--join", "127.0.0.1", "--name", "Ann"], env=environment)
    while "Ann joined" not in lines[-1]:
        lines.append(server.stdout.readline())
        assert lines[-1], lines
    guest.kill()
    guest.wait()
    while "Ann left" not in lines[-1]:
        lines.append(server.stdout.readline())
        assert lines[-1], lines
    server.terminate()
    assert server.wait(10) == 0 and "Error" not in "".join(lines)

    os.environ["PYENGINE_DATA"] = str(tmp_path / "data")
    editor.trusted = True
    editor.play_together()
    end = time.monotonic() + 20
    while "Joined" not in editor.output.toPlainText() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    said = editor.output.toPlainText()
    editor.stop()
    assert "Joined 127.0.0.1" in said and "Error" not in said, said
    assert editor.process is None and editor.guests == []
    editor.saved_state = editor.history.state  # nothing to ask about when closing
    editor.close()


def test_the_guides_messages_and_files(table):
    from pyengine.core import Folder
    server, ann = meet(table)
    shop = """
def buy(player, item):
    if item == "sword": network.to_player(player, "bought", item)
network.on("buy", buy)
files.write("notes.txt", "hello")
files.write_json("level.json", {"coins": 3})
print(files.read("notes.txt"), files.read_json("level.json")["coins"], "notes.txt" in files.list())
"""
    asking = """
network.on("bought", lambda _, item: print("got", item))
network.to_server("buy", "sword")
"""
    for computer, source in ((server, shop), (ann, asking)):
        # Found by the runtime as a part of something that appears while the game runs.
        box = Folder("Box")
        Script("New", box, source=source)
        box.parent = computer.game.workspace
        run(0.1, server, ann)
    until(lambda: "got sword" in ann.said, server, ann)
    assert "hello 3 True" in server.said


def test_a_guest_waits_for_a_server_that_is_still_starting(table):
    import argparse
    import socket
    from pyengine.player import app
    with socket.socket() as spare:
        spare.bind(("127.0.0.1", 0))
        port = spare.getsockname()[1]
    server, ann, said = table(), table(), []
    options = argparse.Namespace(host=False, server=False, join="127.0.0.1", port=port,
                                 password="", name="Ann", max_players=4)
    app._connect(ann.runtime.network, options, said.append)
    run(0.5, server, ann)
    assert said == [] and ann.net.mode == "alone"
    server.net.host(port=port)
    until(lambda: said == ["Joined 127.0.0.1"], server, ann)
    assert ann.net.mode == "client"
