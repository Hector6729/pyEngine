player = game.workspace.find("Player")
coins = game.workspace.find("Coins")
hazards = game.workspace.find("Hazards")
goal = game.workspace.find("Goal")
hud = game.gui.find("Game")
score = hud.find("Score")
message = hud.find("Message")
coin_sound = game.assets.find("Coin")
jump_sound = game.assets.find("Jump")
win_sound = game.assets.find("Win")
fail_sound = game.assets.find("Fail")

start = player.position
total = len(coins.children)
collected = 0
finished = False


def show_score():
    score.text = f"Coins {collected}/{total}"


def respawn():
    fail_sound.play()
    player.position = start
    player.velocity = Vector2(0, 0)


def move(dt):
    if player.position.y < -300:
        respawn()
    direction = 0 if finished else input.is_down("Right") - input.is_down("Left")
    rise = player.velocity.y
    jump = input.is_down("Space") or input.is_down("Up")
    if jump and player.grounded and not finished:
        rise = 430
        jump_sound.play()
    player.velocity = Vector2(direction * 220, rise)


def float_away(coin):
    rising = tween(coin, 0.3, "out", position=coin.position + Vector2(0, 40),
                   size=Vector2(2, 2))
    rising.completed.connect(coin.destroy)


def touched(other):
    global collected, finished
    if other.parent is coins:
        other.physics = "none"
        coin_sound.play()
        float_away(other)
        collected += 1
        show_score()
    elif other.parent is hazards:
        respawn()
    elif other is goal:
        finished = True
        message.text = "You made it!"
        win_sound.play()


game.workspace.before_step.connect(move)
player.touched.connect(touched)
show_score()
