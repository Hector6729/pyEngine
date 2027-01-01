"""Entry point of the packaged editor. It is also the player: "-m module args" runs that
module, which is how the editor starts Play in its own process."""

import os
import runpy
import sys

os.environ["PYENGINE_EDITOR_APP"] = "1"
os.environ["PYENGINE_MAY_COMPILE"] = "1"
args = [a for a in sys.argv[1:] if a != "-u"]
if args[:1] == ["-m"]:
    if args[1] != "pyengine.player":
        raise SystemExit(f"this app cannot run {args[1]}")
    os.environ.pop("PYENGINE_EDITOR_APP")  # the game is not the editor
    sys.argv = [args[1], *args[2:]]
    runpy.run_module(args[1], run_name="__main__", alter_sys=True)
else:
    from pyengine.editor.main_window import main

    raise SystemExit(main(args))
