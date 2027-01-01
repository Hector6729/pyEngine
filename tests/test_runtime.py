from pyengine.core import Game, ModuleScript, Script, Signal
from pyengine.runtime.scripting import Runtime


def run(*sources, **module):
    game, output, timers = Game(), [], []
    for name, source in module.items():
        ModuleScript(name, game.scripts, source=source)
    for index, source in enumerate(sources):
        Script(f"s{index}", game.scripts, source=source)
    runtime = Runtime(game, lambda seconds, fn: timers.append((seconds, fn)), output.append)
    runtime.start()
    return game, runtime, output, timers


def test_error_names_script_and_line_and_others_still_run():
    _, runtime, output, _ = run("x = 1\nboom()", "print('ok')")
    runtime.stop()
    assert output == ["Error: script 's0', line 2: NameError: name 'boom' is not defined", "ok"]


def test_wait_pauses_without_blocking():
    _, runtime, output, timers = run("print('a')\nawait wait(2)\nprint('b')", "print('c')")
    assert output == ["a", "c"] and timers[0][0] == 2
    timers.pop()[1]()
    assert output == ["a", "c", "b"]
    runtime.stop()


def test_stop_cancels_waiting_scripts():
    _, runtime, output, timers = run("await wait(1)\nprint('late')")
    runtime.stop()
    timers.pop()[1]()
    assert output == []


def test_async_event_handler_runs_and_reports():
    game, runtime, output, timers = run(
        "async def on(name):\n    await wait(1)\n    print(name)\n    1/0\n"
        "game.workspace.changed.connect(on)")
    game.workspace.name = "W"
    timers.pop()[1]()
    runtime.stop()
    assert output[0] == "name" and "line 4: ZeroDivisionError" in output[1]
    assert Signal.coroutine_handler is None


def test_require_runs_a_module_once():
    _, runtime, output, _ = run(
        *["require(game.scripts.find('M')).hello()"] * 2,
        M="print('load')\ndef hello():\n    print('hi')")
    runtime.stop()
    assert output == ["load", "hi", "hi"]


def test_stored_disabled_and_c_scripts_do_not_run():
    game = Game()
    Script("a", game.storage, source="print('stored')")
    Script("b", game.scripts, source="print('off')", enabled=False)
    Script("c", game.scripts, language="c", source="int x;")
    output = []
    runtime = Runtime(game, lambda *a: None, output.append)
    runtime.start()
    runtime.stop()
    assert len(output) == 1 and "needs void start" in output[0]  # only the C one ran
