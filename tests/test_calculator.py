import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyengine.core import Button, UDim2, load_project  # noqa: E402
from pyengine.player.app import start  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1] / "examples" / "calculator"


@pytest.fixture
def calc():
    app = QApplication.instance() or QApplication([])
    game, kind = load_project(PROJECT)
    output = []
    view, runtime = start(game, output.append)
    app.processEvents()
    window = game.gui.find("Calculator")

    def press(keys):
        for key in keys:
            QTest.mouseClick(view.widgets[window.find(key)], Qt.LeftButton)
        return view.widgets[window.find("Display")].text()

    yield game, view, window, press
    assert output == [] and kind == "app"
    runtime.stop()
    view.close()


@pytest.mark.parametrize("keys, shown", [
    ("12+30=", "42"), ("7*6=", "42"), ("2+3*4=", "20"), ("9-12=", "-3"),
    (".5+.25=", "0.75"), (".1+.2=", "0.3"), ("1..5=", "1.5"), ("5+=", "10"),
    ("8+*2=", "16"), ("1/0=", "Error"), ("1/0=7", "7"), ("12C3", "3"),
])
def test_buttons(calc, keys, shown):
    assert calc[3](keys) == shown


def test_keyboard(calc):
    _, view, window, press = calc
    widget = view.widgets[window]
    QTest.keyClicks(widget, "6*7")
    QTest.keyClick(widget, Qt.Key_Return)
    assert press("") == "42"
    QTest.keyClick(widget, Qt.Key_Escape)
    assert press("") == "0"


def test_layout_follows_window_size_and_tree_changes(calc):
    game, view, window, _ = calc
    seven = view.widgets[window.find("7")]
    before = seven.width()
    view.widgets[window].resize(640, 440)
    QApplication.processEvents()
    assert seven.width() > before * 1.8
    extra = Button("x", window, position=UDim2(0, 1, 0, 2), size=UDim2(0, 30, 0, 20))
    assert view.widgets[extra].geometry().getRect() == (1, 2, 30, 20)
    extra.destroy()
    assert extra not in view.widgets
