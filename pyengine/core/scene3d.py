"""The 3D world: data only. Units are studs, z points up, angles are degrees."""

import math

from .instance import Instance
from .property import Property
from .signal import Event
from .types import Color, Vector3


class Node3D(Instance):
    position = Property(Vector3, Vector3())
    rotation = Property(Vector3, Vector3())
    visible = Property(bool, True)


class Part(Node3D):
    size = Property(Vector3, Vector3(4, 2, 1))
    color = Property(Color, Color(163, 162, 165))
    shape = Property(str, "box", choices=("box", "sphere", "cylinder", "wedge"))
    material = Property(str, "plastic", choices=("plastic", "metal", "neon", "glass", "wood", "brick",
                                                 "concrete", "grass", "sand", "grid"))
    transparency = Property(float, 0.0)  # 0 solid to 1 invisible
    texture = Property(str, "")  # a picture in the assets folder, tinted by color
    texture_size = Property(float, 4.0)  # units each copy covers; 0 stretches one over a face
    anchored = Property(bool, False)  # anchored parts never fall or get pushed
    can_collide = Property(bool, True)
    velocity = Property(Vector3, Vector3())
    tumbles = Property(bool, False)  # turns and topples when pushed, like a real object
    angular_velocity = Property(Vector3, Vector3())  # degrees a second, for tumbling parts
    casts_shadow = Property(bool, True)
    density = Property(float, 1.0)
    friction = Property(float, 0.5)
    bounce = Property(float, 0.0)  # 0 stops dead, 1 bounces back fully
    gravity = Property(float, 1.0)  # share of the world's: 0 floats, 0.5 falls slowly
    touched = Event()

    @property
    def mass(self):
        x, y, z = (abs(s) for s in self.size)
        volume = math.pi / 6 * min(x, y, z) ** 3 if self.shape == "sphere" else x * y * z
        return max(1e-3, volume * max(1e-3, self.density))

    def apply_impulse(self, impulse):
        """A sudden push: heavier parts change speed less."""
        self.velocity = self.velocity + impulse / self.mass

    @property
    def _fixed(self):
        """Nothing here moves it: it is anchored, or another computer says where it is."""
        return self.anchored or bool(self._remote)

    @property
    def grounded(self):
        if self._remote:
            return abs(self.velocity.z) < 0.5
        return getattr(self, "_grounded", False)

    @property
    def in_water(self):
        """How much of it is under Water, from 0 to 1, while the game runs."""
        return getattr(self, "_in_water", 0.0)


class MeshPart(Part):
    """A part that looks like an imported glTF model. It still collides as a box."""

    color = Property(Color, Color(255, 255, 255))  # tints the model
    mesh = Property(str, "")  # a .glb or .gltf file in the assets folder


class Character(Part):
    """A part that looks like a person, with arms and legs that swing as it walks. It still
    collides as a box. Put a Controller inside to steer it."""

    size = Property(Vector3, Vector3(2, 2, 4))
    color = Property(Color, Color(64, 132, 214))  # its shirt
    skin = Property(Color, Color(238, 190, 150))
    trousers = Property(Color, Color(56, 64, 92))
    faces_movement = Property(bool, True)  # turn off to go by its rotation


class Water(Part):
    """A pool, lake or sea. Parts with a density below 1.5 float in it, and characters swim
    (Space goes up). Its surface is always level."""

    size = Property(Vector3, Vector3(24, 24, 6))
    color = Property(Color, Color(40, 130, 170))
    material = Property(str, "water", choices=("water",))
    transparency = Property(float, 0.25)
    anchored = Property(bool, True)
    can_collide = Property(bool, False)


class PointLight(Node3D):
    """Shines in every direction, or with a smaller angle only one way: along its rotation,
    which starts out pointing down."""

    enabled = Property(bool, True)
    color = Property(Color, Color(255, 244, 214))
    brightness = Property(float, 1.0)
    range = Property(float, 20.0)  # how far it reaches
    shadows = Property(bool, True)  # the four nearest to the camera can cast them
    angle = Property(float, 360.0)  # how wide the beam is, in degrees: about 50 for a torch


class Camera3D(Instance):
    """Orbits its target: yaw turns around it, pitch looks down on it."""

    target = Property(Instance)
    focus = Property(Vector3, Vector3())  # used when there is no target
    offset = Property(Vector3, Vector3())  # looks beside the target: x right, y ahead, z up
    distance = Property(float, 24.0)
    yaw = Property(float, 0.0)
    pitch = Property(float, 25.0)
    fov = Property(float, 70.0)
    first_person = Property(bool, False)  # look out of the target's eyes
    can_turn = Property(bool, True)  # dragging the mouse turns it
    # A click takes hold of the mouse: moving it then turns the camera, Esc lets go.
    lock_mouse = Property(bool, False)
    can_zoom = Property(bool, True)  # scrolling moves it closer or further, within these:
    closest = Property(float, 6.0)
    farthest = Property(float, 120.0)
    avoid_walls = Property(bool, True)  # comes closer when a wall or the ground is in the way

    @property
    def look(self):
        """The way it is looking, as a Vector3 one unit long: where a shot would go."""
        yaw, pitch = math.radians(self.yaw), math.radians(max(-89, min(89, self.pitch)))
        return Vector3(-math.cos(pitch) * math.sin(yaw), math.cos(pitch) * math.cos(yaw),
                       -math.sin(pitch))

    @property
    def eye(self):
        """Where a first person camera sees from (other cameras: what they orbit)."""
        body = self.target
        if self.first_person and isinstance(body, Part):
            return body.position + Vector3(0, 0, body.size.z * 0.4)
        return self.centre

    @property
    def centre(self):
        centre = self.target.position if isinstance(self.target, Node3D) else self.focus
        if not any(self.offset):
            return centre
        (x, y, z), turn = self.offset, math.radians(self.yaw)
        return centre + Vector3(x * math.cos(turn) - y * math.sin(turn),
                                x * math.sin(turn) + y * math.cos(turn), z)


class StaticCamera(Node3D):
    """Stays where it is put, tied to no object: position and rotation work as they do for a
    Part. It looks along its Y axis, with Z up. To show it, set it as Workspace's camera."""

    position = Property(Vector3, Vector3(0, -24, 12))
    fov = Property(float, 70.0)

    def look_at(self, point):
        """Turn toward a Vector3 or an object."""
        x, y, z = getattr(point, "position", point) - self.position
        self.rotation = Vector3(math.degrees(math.atan2(z, math.hypot(x, y))), 0,
                                math.degrees(math.atan2(-x, y)) if x or y else 0)
