window = game.gui.find("Calculator")
display = window.find("Display")
calculator = require(game.scripts.find("Logic")).Calculator()


def press(key):
    display.text = calculator.press(key)


for item in window.children:
    if item.class_name == "Button":
        item.clicked.connect(lambda key=item.name: press(key))

KEYS = {"Enter": "=", "Escape": "C", "c": "C"}
window.key_pressed.connect(lambda key: press(KEYS.get(key, key)))
