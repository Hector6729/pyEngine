"""The mouse, as scripts see it, and working out what was clicked."""

from pyengine.core import ClickDetector, Part, Signal, Terrain, Vector2, Vector3

from .hull import ray_part


class Mouse:
    def __init__(self):
        self.position = Vector2()  # pixels from the window's top left
        self.is_down = False
        self.locked = False  # held by the game window: see Camera3D.lock_mouse
        self.clicked = Signal()  # a click in the game world, not on a button
        self.target = None  # the Part or Sprite under the last click
        self.hit = None  # where that was in the world

    def move(self, point):
        self.position = Vector2(point.x(), point.y())


def pick(world, point):
    """(object or None, world position or None) under a point of the world widget."""
    if world is None:
        return None, None
    ratio = world.devicePixelRatioF()
    game = world.game
    if hasattr(world.renderer, "sky_mesh"):  # the 3D renderer
        view = world.view()
        ray = view.ray(point.x() * ratio, point.y() * ratio)
        best = None
        for node in game.workspace.descendants():
            if isinstance(node, Part) and node.visible:
                hit = ray_part(view.eye, ray, node)
                found = hit and hit[0]
                if found is not None and (best is None or found < best[0]):
                    best = (found, node)
            elif isinstance(node, Terrain) and node.visible:
                found = node.raycast(view.eye, ray)
                if found is not None and (best is None or found < best[0]):
                    best = (found, node)
        if best is None:
            return None, None
        return best[1], Vector3(*(e + r * best[0] for e, r in zip(view.eye, ray)))
    from .render2d import sprites_in_order
    centre, zoom = world.view()
    at = Vector2(centre.x + (point.x() - world.width() / 2) / zoom,
                 centre.y - (point.y() - world.height() / 2) / zoom)
    hits = [s for s in sprites_in_order(game.workspace)
            if abs(at.x - s.position.x) <= s.size.x / 2
            and abs(at.y - s.position.y) <= s.size.y / 2]
    return (hits[-1] if hits else None), at


def click(mouse, world, point):
    mouse.target, mouse.hit = pick(world, point)
    away = mouse.hit.distance(Vector3(*world.view().eye)) if isinstance(mouse.hit, Vector3) else 0
    mouse.clicked.fire()
    if mouse.target is not None:
        for child in mouse.target.children:
            if isinstance(child, ClickDetector) and child.enabled \
                    and not 0 < child.max_distance < away:
                child.clicked.fire()
