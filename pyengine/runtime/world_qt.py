"""The widget that shows the running game, and the loop that drives it."""

from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from pyengine.core import Camera2D, Vector2

from .cameras import current, view_of
from .physics2d import STEP
from .simulation import Simulation


class WorldWidget(QWidget):
    def __init__(self, game, renderer, parent=None):
        super().__init__(parent)
        self.game, self.renderer = game, renderer
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def view(self):
        camera = current(self.game.workspace, (Camera2D,))
        if camera is None:
            return Vector2(), 1.0
        return getattr(camera, "_seen", None) or camera.centre, camera.zoom

    def paintEvent(self, _):
        centre, zoom = self.view()
        ratio = self.devicePixelRatioF()  # 2 on Retina screens
        image = self.renderer.render(self.game.workspace, round(self.width() * ratio),
                                     round(self.height() * ratio), centre, zoom * ratio, ratio)
        image.setDevicePixelRatio(ratio)
        QPainter(self).drawImage(0, 0, image)


class World3DWidget(WorldWidget):
    def view(self):
        ratio = self.devicePixelRatioF()
        return view_of(current(self.game.workspace), self.game.workspace,
                       round(self.width() * ratio), round(self.height() * ratio))

    def paintEvent(self, _):
        image = self.renderer.render(self.game, self.view(), self.devicePixelRatioF())
        image.setDevicePixelRatio(self.devicePixelRatioF())
        QPainter(self).drawImage(0, 0, image)


class GameLoop(Simulation):
    """Fixed 60 steps a second: before_step, physics, heartbeat, then redraw."""

    def __init__(self, game, view, runtime=None):
        super().__init__(game, runtime)
        self.view = view
        self.clock = QElapsedTimer()
        self.timer = QTimer(view)
        self.timer.timeout.connect(self._tick)

    def start(self):
        self.clock.start()
        self.timer.start(16)

    def stop(self):
        self.timer.stop()

    def _tick(self):
        # After a stall, skip the lost time rather than running many steps at once.
        self.owed = min(self.owed + self.clock.restart() / 1000, 5 * STEP)
        while self.owed >= STEP:
            self.step()
            self.owed -= STEP
        self.view.redraw()
