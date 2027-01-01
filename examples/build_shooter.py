"""Creates examples/shooter, "Scrapyard": a first person shooter against waves of scrap bots.
Run again after changing this file."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from make_assets import noise, tone

from pyengine.core import (Camera3D, Character, Color, Controller, Folder, Fog, Frame, Game, Label,
                           Part, Script, Sky, Sound, Sun, UDim2, Vector3, Window, save_project)

RULES = '''player = game.workspace.find("Player")
camera = game.workspace.find("Camera")
body = player.find("Controller")
bots = game.workspace.find("Bots")
wrecks = game.workspace.find("Wrecks")
effects = game.workspace.find("Effects")
gun = game.workspace.find("Gun")
flash = gun.find("Flash")
hud = game.gui.find("Game")
sounds = {s.name: s for s in game.assets.children}

CLIP = 12
start = player.position
# Where each piece of the gun sits: (right, ahead, up) of the eye.
held = [(gun.find("Barrel"), 0.46, 1.9, -0.38), (gun.find("Body"), 0.46, 1.45, -0.43),
        (gun.find("Grip"), 0.46, 1.3, -0.62), (gun.find("Sight"), 0.46, 2.1, -0.28),
        (flash, 0.46, 2.5, -0.38)]
attacks = {}  # bot -> seconds until it may hit again
ammo, cooldown, reload_left, kick = CLIP, 0.0, 0.0, 0.0
wave, score, pause, think, turn_of = 0, 0, 2.0, 0.0, 0
over = False
best = load_data("best", 0)


def show():
    hud.find("Health").text = f"HEALTH {math.ceil(body.health)}"
    hud.find("Ammo").text = "RELOADING" if reload_left > 0 else f"AMMO {ammo}/{CLIP}"
    hud.find("Score").text = f"WAVE {wave}   SCORE {score}   BEST {max(score, best)}"


def say(text, seconds=0):
    message = hud.find("Message")
    message.text = text
    if seconds:
        after(seconds, lambda: setattr(message, "text", "") if message.text == text else None)


def sides():
    """Right and up, as the camera sees them."""
    yaw = math.radians(camera.yaw)
    ahead = camera.look
    right = Vector3(math.cos(yaw), math.sin(yaw), 0)
    up = Vector3(right.y * ahead.z, -right.x * ahead.z, right.x * ahead.y - right.y * ahead.x)
    return right, ahead, up


def hold_gun():
    right, ahead, up = sides()
    eye = camera.eye
    dip = 0.35 if reload_left > 0 else 0.0
    for part, x, y, z in held:
        part.position = eye + right * x + ahead * (y - kick) + up * (z - dip)
        part.rotation = Vector3(-camera.pitch, 0, camera.yaw)


def spark(position, color):
    piece = Part("Spark", effects, position=position, size=Vector3(0.25, 0.25, 0.25),
                 color=color, material="neon", anchored=True, can_collide=False,
                 casts_shadow=False)
    after(0.1, piece.destroy)


def reload():
    global reload_left
    if reload_left <= 0 and ammo < CLIP and not over:
        reload_left = 1.1
        sounds["Reload"].play()


def destroy_bot(bot, headshot):
    global score
    score += 150 if headshot else 100
    bot.find("Hum").stop()
    bot.find("Controller").health = 0
    bot.parent = wrecks
    bot.can_collide = False
    bot.anchored = True
    attacks.pop(bot, None)
    sounds["Down"].play()
    after(1.5, bot.destroy)


def hit_marker():
    mark = hud.find("Hit")
    mark.visible = True
    after(0.12, lambda: setattr(mark, "visible", False))


def shoot():
    global ammo, cooldown, kick
    ammo -= 1
    cooldown, kick = 0.2, 0.25
    sounds["Shot"].play()
    flash.visible = True
    after(0.05, lambda: setattr(flash, "visible", False))
    right, ahead, up = sides()
    stray = right * random.uniform(-0.008, 0.008) + up * random.uniform(-0.008, 0.008)
    hit = raycast(camera.eye, ahead + stray, 200, ignore=[player, gun, effects, wrecks])
    camera.pitch = max(-80, camera.pitch - 0.6)
    if hit is None:
        return
    bot = hit.part
    if bot.parent is not bots:
        spark(hit.position, Color(255, 230, 160))
        return
    headshot = hit.position.z > bot.position.z + bot.size.z * 0.28
    spark(hit.position, Color(255, 120, 60))
    hit_marker()
    sounds["Hit"].play()
    controller = bot.find("Controller")
    controller.take_damage(100 if headshot else 34)
    if not controller.alive:
        destroy_bot(bot, headshot)


def spawn_bot():
    for _ in range(30):
        edge = random.choice([-27, 27])
        along = random.uniform(-27, 27)
        spot = Vector3(edge, along, 2) if random.random() < 0.5 else Vector3(along, edge, 2)
        if spot.distance(player.position) > 25:
            break
    bot = Character("Bot", bots, position=spot, color=Color(170, 50, 40),
                    skin=Color(150, 160, 170), trousers=Color(60, 62, 70), material="metal")
    Controller("Controller", bot, player=False, respawn_after=0,
               walk_speed=min(12.0, 5.0 + wave * 0.6))
    Sound("Hum", bot, file="hum.wav", looped=True, range=55.0, volume=0.6).play()
    attacks[bot] = 0.5


def next_wave():
    global wave
    wave += 1
    say(f"Wave {wave}", 2)
    for _ in range(min(12, 2 + wave)):
        spawn_bot()


def steer(bot):
    """Straight at the player if nothing is in the way, else round it."""
    way = player.position - bot.position
    seen = raycast(bot.position, way, way.distance(Vector3()), ignore=[player, bots, wrecks, gun,
                                                                       effects])
    path = [] if seen is None else find_path(bot.position, player.position, radius=1.3)
    controller = bot.find("Controller")
    if path:
        controller.follow(path[1:] or path)
    else:
        controller.move_to(player.position)


def end():
    global over, best
    over = True
    best = max(best, score)
    save_data("best", best)
    for bot in bots.children:
        bot.find("Controller").stop()
        bot.find("Hum").stop()
    say(f"Overrun at wave {wave} with {score} points. Press Enter to try again.")


def restart():
    global ammo, wave, score, pause, over, reload_left
    for bot in list(bots.children):
        bot.destroy()
    attacks.clear()
    body.health = body.max_health
    player.position, player.velocity = start, Vector3()
    ammo, wave, score, pause, over, reload_left = CLIP, 0, 0, 2.0, False, 0.0
    say("Get ready", 1.5)


def hurt():
    body.take_damage(9)
    sounds["Hurt"].play()
    red = hud.find("Hurt")
    red.visible = True
    after(0.15, lambda: setattr(red, "visible", False))
    if not body.alive:
        end()


def step(dt):
    global cooldown, reload_left, ammo, kick, pause, think, turn_of
    cooldown -= dt
    kick = max(0.0, kick - dt * 1.5)
    hud.find("Aim").visible = not input.mouse.locked and not over
    if reload_left > 0:
        reload_left -= dt
        if reload_left <= 0:
            ammo = CLIP
    hold_gun()
    if over:
        show()
        return
    firing = input.mouse.is_down and input.mouse.locked or input.is_down("F")
    if firing and cooldown <= 0 and reload_left <= 0:
        if ammo:
            shoot()
        else:
            reload()
    alive = list(bots.children)
    if not alive:
        pause -= dt
        if pause <= 0:
            pause = 3.0
            next_wave()
    think -= dt
    if alive and think <= 0:  # one bot thinks at a time, so that many stay quick
        think = max(0.05, 0.4 / len(alive))
        turn_of = (turn_of + 1) % len(alive)
        steer(alive[turn_of])
    for bot in alive:
        attacks[bot] = attacks.get(bot, 0.5) - dt
        if attacks[bot] <= 0 and bot.position.distance(player.position) < 3.4:
            attacks[bot] = 0.9
            hurt()
            if over:
                break
    show()


def pressed(key):
    if key == "R":
        reload()
    elif key == "Enter" and over:
        restart()


input.key_down.connect(pressed)
game.workspace.heartbeat.connect(step)
say("Click to aim. WASD move, Space jump, click shoot, R reload, Esc free mouse.", 8)
'''


def build():
    game = Game("Scrapyard")
    window = Window("Game", game.gui, title="Scrapyard", width=960, height=600, show_world=True,
                    resizable=True)
    Frame("Hurt", window, size=UDim2(1, 0, 1, 0), background="#c81e1e", transparency=0.7,
          visible=False)

    def text(name, words, x, y, w, h, **more):
        return Label(name, window, text=words, position=UDim2(*x, *y), size=UDim2(0, w, 0, h),
                     **more)

    text("Cross", "+", (0.5, -20), (0.5, -20), 40, 40, align="center", text_size=26)
    text("Hit", "X", (0.5, -20), (0.5, -20), 40, 40, align="center", text_size=22, bold=True,
         text_color="#ff5040", visible=False)
    text("Health", "", (0, 16), (1, -44), 200, 30, text_size=20, bold=True)
    text("Ammo", "", (1, -216), (1, -44), 200, 30, text_size=20, bold=True, align="right")
    Label("Score", window, align="center", text_size=18, bold=True, position=UDim2(0, 0, 0, 8),
          size=UDim2(1, 0, 0, 28))
    Label("Message", window, align="center", text_size=20, bold=True,
          position=UDim2(0, 0, 0, 60), size=UDim2(1, 0, 0, 32))
    Label("Aim", window, text="Click to take aim", align="center", text_size=18,
          position=UDim2(0, 0, 0.62, 0), size=UDim2(1, 0, 0, 30))

    world = game.workspace
    Sky("Sky", game.lighting, top=Color(70, 90, 130), horizon=Color(220, 170, 130))
    Sun("Sun", game.lighting)
    Fog("Fog", game.lighting, start=60.0, end=190.0, color=Color(190, 160, 140))

    def block(name, position, size, color, parent=world, **more):
        return Part(name, parent, position=Vector3(*position), size=Vector3(*size),
                    color=Color(*color), anchored=True, **more)

    arena = Folder("Arena", world)
    block("Floor", (0, 0, -0.5), (62, 62, 1), (112, 100, 88), arena, material="concrete")
    for number, (x, y, w, h) in enumerate(((0, 31, 62, 1), (0, -31, 62, 1), (31, 0, 1, 62),
                                           (-31, 0, 1, 62))):
        block(f"Wall{number + 1}", (x, y, 3), (w, h, 7), (120, 72, 55), arena, material="brick")
    for number, (x, y, w, h, tall) in enumerate((
            (-12, 9, 7, 3, 3), (13, 11, 3, 9, 5), (-14, -12, 3, 8, 5), (10, -10, 8, 3, 3),
            (0, 17, 4, 4, 4), (-22, 1, 4, 4, 4), (22, -2, 4, 4, 4))):
        block(f"Crate{number + 1}", (x, y, tall / 2), (w, h, tall), (150, 112, 66), arena,
              material="wood")

    gun = Folder("Gun", world)
    for name, size, color, more in (
            ("Barrel", (0.12, 0.9, 0.12), (40, 42, 48), {"material": "metal"}),
            ("Body", (0.2, 0.55, 0.24), (70, 74, 84), {"material": "metal"}),
            ("Grip", (0.14, 0.18, 0.3), (60, 45, 35), {}),
            ("Sight", (0.04, 0.06, 0.08), (255, 120, 60), {"material": "neon"}),
            ("Flash", (0.24, 0.24, 0.24), (255, 220, 120), {"material": "neon", "shape": "sphere",
                                                            "visible": False})):
        block(name, (0, -8, 2), size, color, gun, can_collide=False, casts_shadow=False, **more)
    Folder("Bots", world)
    Folder("Wrecks", world)
    Folder("Effects", world)

    player = Character("Player", world, position=Vector3(0, -8, 2))
    Controller("Controller", player, walk_speed=13.0, jump_power=18.0, respawn_after=0.0)
    world.camera = Camera3D("Camera", world, target=player, first_person=True, lock_mouse=True,
                            fov=75.0, pitch=0.0, can_zoom=False)
    for name in ("Shot", "Hit", "Down", "Reload", "Hurt"):
        Sound(name, game.assets, file=f"{name.lower()}.wav", volume=0.5)
    Script("Rules", game.scripts, source=RULES)
    return game


def sounds(folder):
    noise(folder / "shot.wav", 0.22, softness=2)
    noise(folder / "hurt.wav", 0.25, softness=14)
    tone(folder / "hit.wav", [(1400, 0.05)])
    tone(folder / "down.wav", [(420, 0.08), (280, 0.1), (160, 0.18)])
    tone(folder / "reload.wav", [(500, 0.06), (1, 0.5), (800, 0.08)])
    tone(folder / "hum.wav", [(110, 0.25), (140, 0.25), (110, 0.25), (90, 0.25)])


if __name__ == "__main__":
    save_project(build(), HERE / "shooter", "3d")
    sounds(HERE / "shooter" / "assets")
    print("saved", HERE / "shooter")
