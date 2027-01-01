import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextCursor  # noqa: E402

from test_ribbon import editor  # noqa: E402, F401


def type_in(editor, text):
    script = editor.game.scripts.find("Main")
    editor.set_property(script, "source", "")
    editor.open_script(script)
    code = editor._code_tabs()[0]
    code.setPlainText(text)
    code.moveCursor(QTextCursor.End)
    return code


@pytest.mark.parametrize("text, has, lacks", [
    ('player = game.workspace.find("Player")\nplayer.', {"velocity", "touched", "destroy"},
     {"while", "text", "zoom"}),
    ("box = Part()\nbox.pos", {"position"}, {"possible"}),
    ("game.workspace.before_step.", {"connect"}, {"velocity"}),
    ("x = game.workspace.find('Player').position\nx.", {"lerp", "z"}, {"velocity"}),
    ("input.", {"is_down", "key_down"}, {"velocity"}),
    ("mouse.", {"target", "clicked"}, {"velocity"}),
    ('game.workspace.find("', {"Player", "Baseplate"}, {"while", "Window"}),
    ("unknown_thing.", set(), {"velocity"}),
    ("a = b\nb = a\na.", set(), {"velocity"}),
])
def test_suggestions_know_what_is_before_the_dot(editor, text, has, lacks):  # noqa: F811
    found = set(type_in(editor, text).suggest())
    assert has <= found and not lacks & found, found


def test_choosing_a_name_inside_find(editor):  # noqa: F811
    code = type_in(editor, 'game.workspace.find("Pl')
    assert code.suggest() == ["Player"]
    code._complete("Player")
    assert code.toPlainText() == 'game.workspace.find("Player'


def test_an_open_script_follows_its_language(editor):  # noqa: F811
    code = type_in(editor, "")
    code.commit()
    editor.set_property(code.script, "language", "c")
    editor.refresh()
    code.check()
    assert "void start" in code.toPlainText() and code.error is None
    code.moveCursor(QTextCursor.End)
    code.insertPlainText("engine->")
    assert {"find", "set3", "print"} <= set(code.suggest())
    block = code.document().firstBlock()
    assert block.layout().formats(), "C is coloured"
