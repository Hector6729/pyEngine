player = game.workspace.find("Player")
lava = game.workspace.find("Lava")
goal = game.workspace.find("Goal")
platform = game.workspace.find("Moving")
message = game.gui.find("Game").find("Message")

start = player.position
clock = 0.0
won = False
win_sound = game.assets.find("Win")
fail_sound = game.assets.find("Fail")
gem = game.workspace.find("Gem")


async def bob():
    while True:
        await tween(gem, 1, position=gem.position + Vector3(0, 0, 1))
        await tween(gem, 1, position=gem.position - Vector3(0, 0, 1))


def step(dt):
    global clock
    clock += dt
    at = platform.position
    platform.position = Vector3(6 * math.sin(clock * 0.8), at.y, at.z)
    gem.rotation = Vector3(0, 0, clock * 90 % 360)


def touched(other):
    global won
    if other is lava:
        fail_sound.play()
        player.position = start
        player.velocity = Vector3(0, 0, 0)
        message.text = "Try again!"
    elif other is goal and not won:
        won = True
        win_sound.play()
        message.text = "You made it!"


game.workspace.before_step.connect(step)
player.touched.connect(touched)
await bob()
