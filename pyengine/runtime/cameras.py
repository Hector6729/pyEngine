"""Which camera the game looks through, and what it sees."""

import math

from pyengine.core import Camera2D, Camera3D, Part, StaticCamera, Terrain, Vector3

from .hull import ray_part
from .math3d import View, add, rotation_axes, sub

KINDS = (Camera3D, StaticCamera)
CHOICES = {"2d": (Camera2D,), "3d": KINDS, "app": ()}  # by type of project


def current(workspace, kinds=KINDS):
    """The one chosen in Workspace.camera, else the first there is."""
    first = None
    for node in workspace.descendants():
        if isinstance(node, kinds):
            if node is workspace.camera:
                return node
            first = first or node
    return first


def turn(camera, dx, dy, speed):
    """The mouse moved dx, dy pixels: turn that many degrees for each."""
    if camera.can_turn:
        camera.yaw = (camera.yaw - dx * speed + 180) % 360 - 180
        lowest = -80.0 if camera.first_person else -10.0
        camera.pitch = max(lowest, min(80.0, camera.pitch + dy * speed))


DRAG, LOCKED = 0.4, 0.15  # degrees a pixel: dragging, and holding the mouse


def heading(camera):
    """Which way is forward on the ground, in degrees, for walking."""
    if isinstance(camera, StaticCamera):
        x, y, _ = rotation_axes(camera.rotation)[1]
        return math.degrees(math.atan2(-x, y))
    return camera.yaw if camera else 0.0


def plain_view(camera, width, height):
    """What it sees, leaving out walls and eyes."""
    if isinstance(camera, StaticCamera):
        return View.placed(camera.position, rotation_axes(camera.rotation), camera.fov,
                           width, height)
    return View(camera.centre, camera.distance, camera.yaw, camera.pitch, camera.fov,
                width, height)


def room(camera, view, workspace):
    """How far back the camera can go before something solid that stays put is in the way."""
    start, full = tuple(camera.centre), camera.distance
    back = tuple(-c for c in view.forward)
    middle = tuple(a + b * full / 2 for a, b in zip(start, back))
    free = full
    for node in workspace.descendants():
        if isinstance(node, Part):
            if (not node.anchored or not node.can_collide or not node.visible
                    or node.transparency > 0.2 or node is camera.target):
                continue
            (x, y, z), (w, h, d) = sub(tuple(node.position), middle), node.size
            if math.sqrt(x * x + y * y + z * z) > (full + math.sqrt(w * w + h * h + d * d)) / 2:
                continue  # nowhere near: the exact check costs more
            found = ray_part(start, back, node)
            if found and 0 < found[0] < free:
                free = found[0]
        elif isinstance(node, Terrain) and node.visible:
            free = min(free, node.raycast(start, back, full) or full)
    return full if free >= full else max(1.0, free - 0.5)


def view_of(camera, workspace, width, height):
    if camera is None:
        return View(Vector3(), 30, 0, 30, 70, width, height)
    if isinstance(camera, StaticCamera):
        return plain_view(camera, width, height)
    shape = camera.yaw, camera.pitch, camera.fov, width, height
    body = camera.target
    if camera.first_person and isinstance(body, Part):
        eyes = View(body.position, 0.5, *shape)  # the view turns about its middle
        head = add(tuple(body.position), (0, 0, 1), body.size.z * 0.4)
        view = View(add(head, eyes.forward, 0.5), 0.5, *shape)
        view.hidden = body
        return view
    centre = camera.centre
    if getattr(body, "_raised", 0.0):  # glide up stairs
        centre = centre - Vector3(0, 0, body._raised)
    view = View(centre, camera.distance, *shape)
    if camera.avoid_walls:
        free = room(camera, view, workspace)
        if free < camera.distance:
            view = View(centre, free, *shape)
            if isinstance(body, Part) and free < max(body.size) / 2 + 0.5:
                view.hidden = body
    return view
