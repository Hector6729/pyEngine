"""Keeps unanchored Parts on top of Terrain. (Tumbling parts are handled in rigid.py.)"""

from pyengine.core import Part, Terrain, Vector3

from .math3d import normalize


def terrains(workspace):
    return [n for n in workspace.descendants() if isinstance(n, Terrain) and n.visible]


def height(lands, x, y):
    found = [h for h in (land.height_at(x, y) for land in lands) if h is not None]
    return max(found, default=None)


def slope_normal(land, x, y, reach=0.3):
    here = land.height_at(x, y)

    def at(px, py):
        value = land.height_at(px, py)
        return here if value is None else value

    return normalize((at(x - reach, y) - at(x + reach, y),
                      at(x, y - reach) - at(x, y + reach), 2 * reach))


def settle(workspace, skip=lambda part: False):
    """Lift parts out of the ground, and keep walkers on it going downhill."""
    lands = terrains(workspace)
    if not lands:
        return
    for part in workspace.descendants():
        if (not isinstance(part, Part) or part._fixed or not part.can_collide
                or skip(part)):
            continue
        x, y, z = part.position
        half = part.size.z / 2
        ground = height(lands, x, y)
        if ground is None:
            part._on_land = False
            continue
        gap = z - half - ground
        rising = part.velocity.z > 0.01
        if gap <= 0.02 or (getattr(part, "_on_land", False) and not rising and gap < 0.6):
            part.position = Vector3(x, y, ground + half)
            part.velocity = Vector3(part.velocity.x, part.velocity.y, max(0.0, part.velocity.z))
            part._grounded = part._on_land = True
        else:
            part._on_land = False
