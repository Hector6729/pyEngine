"""One step of a running game, with no window or toolkit: the desktop and the website share it."""

import math

from pyengine.core import Animation, Camera2D, Sound

from . import particles, prompts, water
from .cameras import current, plain_view
from .controls import drive
from .ground import settle
from .physics2d import STEP, Physics2D
from .physics3d import Physics3D
from .rigid import RigidWorld, joints_in, jointed_parts, moves


class Simulation:
    def __init__(self, game, runtime=None):
        self.game, self.runtime = game, runtime
        if runtime is not None:
            runtime.external_clock = True  # tweens keep step with the physics
        self.physics = Physics2D(game)
        self.physics3d = Physics3D(game)
        self.rigid = RigidWorld(game)
        self.owed = 0.0

    def step(self):
        if hasattr(self.runtime, "network"):
            self.runtime.network.step(STEP)
        self.game.workspace.before_step.fire(STEP)
        if self.runtime is not None:
            drive(self.game, self.runtime.input)
        water.flow(self.game, STEP)
        self.physics.step()
        self.rigid.step(STEP)
        self.physics3d.step(STEP)
        jointed = jointed_parts(joints_in(self.game.workspace))
        settle(self.game.workspace, skip=lambda part: moves(part, jointed))
        for node in self.game.workspace.descendants():
            if isinstance(node, Animation) and not node._remote:
                node.advance(STEP)
        particles.step(self.game, STEP)
        prompts.update(self.game.workspace)
        camera = current(self.game.workspace, (Camera2D,))
        if camera is not None:  # a smooth one lags behind what it follows
            seen = getattr(camera, "_seen", None)
            camera._seen = camera.centre if seen is None or camera.smoothing <= 0 else \
                seen + (camera.centre - seen) * (1 - math.exp(-STEP * 3 / camera.smoothing))
        if hasattr(Sound.backend, "hear"):
            camera = current(self.game.workspace)
            if camera is not None:
                view = plain_view(camera, 1, 1)
                Sound.backend.hear(view.eye, view.right)
            else:
                camera = current(self.game.workspace, (Camera2D,))
                if camera is not None:
                    at = getattr(camera, "_seen", None) or camera.centre
                    Sound.backend.hear((at.x, at.y, 0.0), (1.0, 0.0, 0.0),
                                       400 / max(0.01, camera.zoom))
        if self.runtime is not None:
            self.runtime.advance_tweens(STEP)
        self.game.workspace.heartbeat.fire(STEP)
