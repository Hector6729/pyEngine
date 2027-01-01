import math

from PySide6.QtWidgets import QApplication

from pyengine.core import Camera3D, Part, Vector3, load_project
from pyengine.runtime.cameras import LOCKED, turn
from pyengine.runtime.input import Input
from pyengine.runtime.scripting import Runtime
from pyengine.runtime.simulation import Simulation


def test_a_camera_knows_where_it_looks():
    camera = Camera3D(yaw=0, pitch=0)
    assert camera.look.distance(Vector3(0, 1, 0)) < 1e-9
    camera.yaw = 90
    assert camera.look.distance(Vector3(-1, 0, 0)) < 1e-9
    camera.pitch = 30  # looking down
    assert camera.look.z < -0.49


def test_the_eye_is_at_the_head_in_first_person():
    body = Part(position=Vector3(1, 2, 3), size=Vector3(2, 2, 5))
    camera = Camera3D(target=body, first_person=True)
    assert camera.eye.distance(Vector3(1, 2, 5)) < 1e-9


def test_turning_stops_at_straight_up_and_down():
    camera = Camera3D(first_person=True, yaw=0, pitch=0)
    turn(camera, 100, 10000, LOCKED)
    assert camera.yaw == -15 and camera.pitch == 80
    camera.can_turn = False
    turn(camera, 100, -100, LOCKED)
    assert camera.yaw == -15 and camera.pitch == 80


class Game:
    def __init__(self, tmp_path):
        QApplication.instance() or QApplication([])
        self.game, _ = load_project("examples/shooter")
        self.keys, self.output = Input(), []
        self.runtime = Runtime(self.game, lambda *_: None, self.output.append,
                               input_state=self.keys)
        self.loop = Simulation(self.game, self.runtime)
        self.runtime.start()
        self.bots = self.game.workspace.find("Bots")
        self.body = self.game.workspace.find("Player").find("Controller")

    def run(self, seconds):
        for _ in range(int(seconds * 60)):
            self.loop.step()

    def text(self, name):
        return self.game.gui.find("Game").find(name).text

    def aim_at_nearest(self):
        camera = self.game.workspace.camera
        bot = min(self.bots.children, key=lambda b: b.position.distance(camera.eye))
        way = bot.position - camera.eye
        camera.yaw = math.degrees(math.atan2(-way.x, way.y))
        camera.pitch = -math.degrees(math.atan2(way.z, math.hypot(way.x, way.y)))


def test_the_shooter_can_be_played_lost_and_started_again(tmp_path, monkeypatch):
    monkeypatch.setenv("PYENGINE_DATA", str(tmp_path))
    play = Game(tmp_path)
    try:
        play.run(2.5)
        assert len(play.bots.children) == 3
        nearest = min(b.position.distance(play.game.workspace.camera.eye)
                      for b in play.bots.children)
        play.run(1)
        assert min(b.position.distance(play.game.workspace.camera.eye)
                   for b in play.bots.children) < nearest  # they come for you
        for _ in range(1200):
            if not play.bots.children:
                break
            play.aim_at_nearest()
            play.keys.press("F")
            play.loop.step()
        play.keys.release("F")
        assert not play.bots.children and "SCORE 0 " not in play.text("Score") + " "
        play.run(60)  # stand still until overrun
        assert play.body.health == 0 and "try again" in play.text("Message")
        play.keys.press("Enter")
        play.run(0.1)
        assert play.body.health == 100 and "SCORE 0" in play.text("Score")
        assert not [line for line in play.output if "Error" in line]
    finally:
        play.runtime.stop()


def test_a_shot_uses_ammunition_and_r_reloads(tmp_path, monkeypatch):
    monkeypatch.setenv("PYENGINE_DATA", str(tmp_path))
    play = Game(tmp_path)
    try:
        play.keys.press("F")
        play.run(0.05)
        play.keys.release("F")
        assert play.text("Ammo") == "AMMO 11/12"
        play.keys.press("R")
        play.run(0.05)
        assert play.text("Ammo") == "RELOADING"
        play.run(1.3)
        assert play.text("Ammo") == "AMMO 12/12"
    finally:
        play.runtime.stop()


def test_a_click_takes_the_mouse_and_escape_gives_it_back():
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent

    from pyengine.player.app import start

    app = QApplication.instance() or QApplication([])
    game, kind = load_project("examples/shooter")
    view, runtime = start(game, lambda line: None, "examples/shooter", kind=kind, run_loop=False)
    window = next(w for node, w in view.widgets.items() if node.name == "Game")
    mouse, camera = runtime.input.mouse, game.workspace.camera

    def event(kind, at, button=Qt.LeftButton):
        return QMouseEvent(kind, QPointF(at), QPointF(window.mapToGlobal(at)), button, button,
                           Qt.NoModifier)

    try:
        window.mousePressEvent(event(QEvent.MouseButtonPress, QPoint(100, 100)))
        assert mouse.locked and not mouse.is_down  # the first click does not fire
        window.mouseMoveEvent(event(QEvent.MouseMove, window.rect().center() + QPoint(40, 0),
                                    Qt.NoButton))
        assert round(camera.yaw, 2) == -6
        window.mousePressEvent(event(QEvent.MouseButtonPress, window.rect().center()))
        assert mouse.is_down
        window.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        assert not mouse.locked and not mouse.is_down
    finally:
        runtime.stop()
        view.close()
        app.processEvents()
