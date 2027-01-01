"""Ready-made objects for the Toolbox, with their scripts inside."""

from pyengine.core import (Button, Character, Color, Controller, Frame, Label, Model, NameTag,
                           ParticleEmitter, Part, PointLight, ProximityPrompt, Script, Sprite,
                           TextBox, UDim2, Vector2, Vector3)

SPIN = '''coin = script.parent


def spin(dt):
    turned = coin.rotation
    coin.rotation = Vector3(turned.x, turned.y, (turned.z + 120 * dt) % 360)


def touched(other):
    controller = other.find("Controller")
    if controller and controller.player:
        coin.destroy()


game.workspace.before_step.connect(spin)
coin.touched.connect(touched)
'''

SLIDE = '''platform = script.parent
home = platform.position


async def slide():
    while True:
        await tween(platform, 2, position=home + Vector3(10, 0, 0))
        await tween(platform, 2, position=home)


await slide()
'''

COLLECT = '''coin = script.parent


def touched(other):
    controller = other.find("Controller")
    if controller and controller.player:
        coin.destroy()


coin.touched.connect(touched)
'''

DOOR = '''door = script.parent
prompt = door.find("ProximityPrompt")
closed = door.position
side = door.size.x / 2  # from its middle to the hinges
is_open = busy = False


async def swing():
    global is_open, busy
    if busy:
        return
    busy = True
    for step in range(1, 21):
        share = step / 20 if not is_open else 1 - step / 20
        angle = math.radians(90 * share)
        door.rotation = Vector3(0, 0, 90 * share)
        door.position = closed + Vector3(side * (math.cos(angle) - 1), side * math.sin(angle), 0)
        await wait(0.02)
    is_open = not is_open
    prompt.action_text = "Close" if is_open else "Open"
    busy = False


prompt.triggered.connect(swing)
'''

HURT = '''lava = script.parent


def touched(other):
    controller = other.find("Controller")
    if controller:
        controller.take_damage(100)


lava.touched.connect(touched)
'''

LAUNCH = '''pad = script.parent


def touched(other):
    if not other.anchored:
        other.velocity = Vector3(other.velocity.x, other.velocity.y, 45)


pad.touched.connect(touched)
'''

CHECKPOINT = '''pad = script.parent


def touched(other):
    controller = other.find("Controller")
    if controller and controller.player:
        controller.restart_at(pad.position + Vector3(0, 0, 3))
        pad.color = Color(80, 220, 120)


pad.touched.connect(touched)
'''

HUNT = '''enemy = script.parent
controller = enemy.find("Controller")


async def hunt():
    while controller.alive:
        # Played alone, network.players is just you.
        bodies = [p.character for p in network.players if p and p.character]
        player = min(bodies, key=lambda b: enemy.position.distance(b.position), default=None)
        away = enemy.position.distance(player.position) if player else 1000
        if away < 40:
            controller.move_to(player.position)
        else:
            controller.stop()
        target = player.find("Controller") if player else None
        if away < 3.5 and target:
            target.take_damage(20)
            await wait(0.7)
        await wait(0.2)


await hunt()
'''

WANDER = '''enemy = script.parent
home = enemy.position.x
direction = 1


def walk(dt):
    global direction
    if abs(enemy.position.x - home) > 80:
        direction = 1 if enemy.position.x < home else -1
    enemy.velocity = Vector2(70 * direction, enemy.velocity.y)


def touched(other):
    controller = other.find("Controller")
    if controller:
        controller.take_damage(25)


game.workspace.before_step.connect(walk)
enemy.touched.connect(touched)
'''


def _block(parent, name, at, size, color, **more):
    return Part(name, parent, position=Vector3(*at), size=Vector3(*size), color=Color(*color),
                **{"anchored": True, **more})


def _scripted(node, source, runs_on="server"):
    """In multiplayer, what moves by itself is run by the server only."""
    Script("Script", node, source=source, runs_on=runs_on)
    return node


def spinning_coin():
    return _scripted(_block(None, "Coin", (0, 0, 0), (2, 0.5, 2), (255, 205, 40),
                            can_collide=False, material="metal"), SPIN)


def moving_platform():
    return _scripted(_block(None, "Platform", (0, 0, 0), (6, 6, 1), (200, 130, 60),
                            material="wood"), SLIDE)


def tree():
    model = Model("Tree")
    _block(model, "Trunk", (0, 0, 3.5), (1.4, 1.4, 7), (120, 82, 52), shape="cylinder",
           material="wood")
    for index, (at, size) in enumerate((((0, 0, 9), 7), ((1.8, 0.8, 7.4), 5), ((-1.6, -1, 7.8), 5))):
        _block(model, f"Leaves{index + 1}", at, (size,) * 3, (74 + 8 * index, 140, 62),
               shape="sphere", material="grass", can_collide=False)
    return model


def rock():
    model = Model("Rock")
    _block(model, "Big", (0, 0, 1.2), (5, 4, 3), (128, 128, 132), material="concrete",
           rotation=Vector3(12, 8, 25))
    _block(model, "Small", (2.8, 1, 0.6), (2.4, 2.2, 1.8), (116, 116, 122), material="concrete",
           rotation=Vector3(-10, 15, 60))
    return model


def house():
    model = Model("House")
    wall = {"color": (196, 118, 92), "material": "brick"}
    _block(model, "Floor", (0, 0, 0.25), (20, 16, 0.5), (150, 108, 72), material="wood")
    _block(model, "Back", (0, 7.5, 5.5), (20, 1, 10), **wall)
    for side, name in ((-1, "Left"), (1, "Right")):
        _block(model, f"{name}Low", (side * 9.5, 0, 2), (1, 14, 3), **wall)
        _block(model, f"{name}High", (side * 9.5, 0, 9), (1, 14, 3), **wall)
        for end in (-1, 1):
            _block(model, f"{name}Post", (side * 9.5, end * 5, 5.5), (1, 4, 4), **wall)
        _block(model, f"{name}Window", (side * 9.5, 0, 5.5), (0.3, 6, 4), (190, 225, 245),
               material="glass")
        _block(model, f"{name}Front", (side * 6.25, -7.5, 5.5), (7.5, 1, 10), **wall)
        _block(model, f"{name}Roof", (0, side * 4.5, 13), (22, 9, 5), (112, 62, 56),
               shape="wedge", material="wood", rotation=Vector3(0, 0, 0 if side < 0 else 180))
    _block(model, "AboveDoor", (0, -7.5, 9.5), (5, 1, 2), **wall)
    _hang(model, (0, -7.5, 4.5))
    return model


def _hang(parent, at):
    door = _block(parent, "Door", at, (4.8, 0.4, 7.8), (122, 78, 46), material="wood")
    ProximityPrompt("ProximityPrompt", door, action_text="Open")
    return _scripted(door, DOOR)


def door():
    model = Model("Doorway")
    for side in (-1, 1):
        _block(model, "Post", (side * 2.9, 0, 4.2), (0.8, 1, 8.4), (90, 60, 40), material="wood")
    _block(model, "Top", (0, 0, 8.8), (6.6, 1, 0.8), (90, 60, 40), material="wood")
    _hang(model, (0, 0, 4.1))
    return model


def stairs():
    model = Model("Stairs")
    for step in range(8):
        _block(model, f"Step{step + 1}", (0, step * 1.5, (step + 1) * 0.5), (8, 1.5, step + 1.0),
               (160, 160, 168), material="concrete")
    return model


def street_lamp():
    model = Model("Lamp")
    _block(model, "Pole", (0, 0, 5), (0.5, 0.5, 10), (60, 64, 72), shape="cylinder",
           material="metal")
    _block(model, "Bulb", (0, 0, 10.6), (1.6, 1.6, 1.6), (255, 232, 170), shape="sphere",
           material="neon")
    PointLight("Light", model, position=Vector3(0, 0, 9.4), range=26.0)
    return model


def crate():
    return _block(None, "Crate", (0, 0, 0), (3, 3, 3), (176, 124, 72), material="wood",
                  anchored=False, tumbles=True)


def campfire():
    model = Model("Campfire")
    for turn in range(3):
        _block(model, f"Log{turn + 1}", (0, 0, 0.35), (4, 0.7, 0.7), (104, 70, 44),
               material="wood", rotation=Vector3(0, 0, turn * 60))
    flame = _block(model, "Flame", (0, 0, 1), (0.8, 0.8, 0.8), (255, 150, 40), material="neon",
                   shape="sphere", can_collide=False)
    ParticleEmitter("Fire", flame, rate=40.0, color=Color(255, 190, 60),
                    end_color=Color(220, 50, 20))
    PointLight("Light", model, position=Vector3(0, 0, 3), color=Color(255, 170, 90))
    return model


def lava():
    return _scripted(_block(None, "Lava", (0, 0, 0), (8, 8, 0.6), (255, 84, 24),
                            material="neon"), HURT, "everywhere")


def jump_pad():
    return _scripted(_block(None, "JumpPad", (0, 0, 0), (5, 5, 0.6), (70, 220, 255),
                            material="neon"), LAUNCH, "everywhere")


def checkpoint():
    return _scripted(_block(None, "Checkpoint", (0, 0, 0), (6, 6, 0.5), (235, 235, 240),
                            material="plastic"), CHECKPOINT, "everywhere")


def enemy():
    body = Character("Enemy", color=Color(150, 40, 46), skin=Color(120, 170, 96),
                     trousers=Color(52, 44, 58))
    Controller("Controller", body, player=False, walk_speed=9.0, respawn_after=0.0)
    NameTag("NameTag", body, text="Enemy", text_size=14)
    return _scripted(body, HUNT)


def collectible():
    coin = Sprite("Coin", color=Color(255, 215, 0), size=Vector2(18, 18), physics="static",
                  can_collide=False)
    return _scripted(coin, COLLECT)


def enemy_2d():
    return _scripted(Sprite("Enemy", color=Color(210, 60, 70), size=Vector2(30, 30),
                            physics="dynamic", friction=0.0, fixed_rotation=True), WANDER)


LOBBY = '''menu = script.parent
status = menu.find("Status")
address = menu.find("Address")
games = []


def show():
    host, join = menu.find("Host"), menu.find("Join")
    alone = network.mode == "alone"
    for part in (host, join, address):
        part.visible = alone
    menu.find("Leave").visible = not alone


def host():
    try:
        network.host(name=menu.find("You").text)
    except OSError as error:
        status.text = str(error)
        return
    where = network.addresses
    status.text = f"Others can join at {where[0]}" if where else "Others can join"
    show()


async def join():
    where = address.text
    if not where:  # look on this Wi-Fi
        status.text = "Looking for games..."
        found = await network.find_games()
        if not found:
            status.text = "No game found here. Type the host's address."
            return
        where = f"{found[0]['address']}:{found[0]['port']}"
    status.text = "Joining..."
    if await network.join(where, name=menu.find("You").text):
        status.text = "Joined"
    else:
        status.text = network.error
    show()


def leave():
    network.leave()
    status.text = "You left"
    show()


def lost(reason):
    status.text = reason
    show()


menu.find("Host").clicked.connect(host)
menu.find("Join").clicked.connect(join)
menu.find("Leave").clicked.connect(leave)
network.disconnected.connect(lost)
network.player_joined.connect(lambda player: print(player.name, "joined"))
show()
'''


def join_menu():
    """A panel to host or join, for the corner of the game window."""
    def at(x, y):
        return UDim2(0, x, 0, y)

    look = {"background": "#22252c", "text_color": "#f2f4f8", "corner_radius": 6}
    menu = Frame("Multiplayer", position=at(16, 16), size=at(220, 176), background="#14161a",
                 corner_radius=8)
    Label("Status", menu, position=at(12, 8), size=at(196, 36), text="Play together",
          text_color="#f2f4f8")
    TextBox("You", menu, position=at(12, 48), size=at(196, 28), text="Player",
            placeholder="Your name", **look)
    TextBox("Address", menu, position=at(12, 82), size=at(196, 28),
            placeholder="Address, or empty to search", **look)
    Button("Host", menu, position=at(12, 124), size=at(94, 36), text="Host", **look)
    Button("Join", menu, position=at(114, 124), size=at(94, 36), text="Join",
           **{**look, "background": "#2f6fdb"})
    Button("Leave", menu, position=at(12, 124), size=at(196, 36), text="Leave", visible=False,
           **look)
    return _scripted(menu, LOBBY, "players")


def fits(kind, project_type):
    return kind == project_type or kind == "game" and project_type != "app"


# Toolbox name -> (icon class, project type, builder)
TEMPLATES = {
    "House (3D)": (Model, "3d", house),
    "Tree (3D)": (Model, "3d", tree),
    "Rock (3D)": (Model, "3d", rock),
    "Stairs (3D)": (Model, "3d", stairs),
    "Door (3D)": (Model, "3d", door),
    "Street lamp (3D)": (Model, "3d", street_lamp),
    "Campfire (3D)": (Model, "3d", campfire),
    "Crate (3D)": (Part, "3d", crate),
    "Spinning coin (3D)": (Part, "3d", spinning_coin),
    "Moving platform (3D)": (Part, "3d", moving_platform),
    "Jump pad (3D)": (Part, "3d", jump_pad),
    "Checkpoint (3D)": (Part, "3d", checkpoint),
    "Lava (3D)": (Part, "3d", lava),
    "Enemy (3D)": (Character, "3d", enemy),
    "Collectible (2D)": (Sprite, "2d", collectible),
    "Enemy (2D)": (Sprite, "2d", enemy_2d),
    "Multiplayer menu": (Frame, "game", join_menu),
}
