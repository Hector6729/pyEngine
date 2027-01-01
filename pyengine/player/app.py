import argparse
import os
import signal
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from pyengine.core import ProjectError, Sound, load_project
from pyengine.runtime.audio import Audio
from pyengine.runtime.gui_qt import GuiView
from pyengine.runtime.input import Input
from pyengine.runtime.network import PORT
from pyengine.runtime.scripting import Runtime
from pyengine.runtime.world_qt import GameLoop


def start(game, output=print, folder=None, run_loop=True, kind="2d", container=None,
          role="alone"):
    """Build the windows and start the scripts. Needs a QApplication. role: "client" when it will
    join a server at once, "dedicated" for a server without a screen."""
    keys = Input()
    view = GuiView(game, container, input_state=keys, log=output,
                   kind=None if role == "dedicated" else kind,
                   assets=Path(folder) / "assets" if folder else None)
    runtime = Runtime(game, lambda seconds, fn: QTimer.singleShot(int(seconds * 1000), view, fn),
                      output, input_state=keys)
    runtime.loop, runtime.role = None, role
    if role != "dedicated":
        runtime.audio = Sound.backend = Audio(Path(folder) / "assets" if folder else None, output)
    if any(getattr(window, "show_world", False) for window in game.gui.children):
        runtime.loop = GameLoop(game, view, runtime)
    runtime.start()
    if runtime.loop is not None and run_loop:
        runtime.loop.start()
    icon = Path(folder) / "assets" / "icon.png" if folder else None
    if icon and icon.is_file() and container is None:
        QApplication.instance().setWindowIcon(QIcon(str(icon)))
    if role != "dedicated":
        view.show()
    return view, runtime


class ErrorReporter:
    """An exported app has no Terminal, so its first script error is also shown in a box."""

    def __init__(self, write, show):
        self.write, self.show, self.shown = write, show, False

    def __call__(self, line):
        self.write(line)
        if not self.shown and line.startswith("Error"):
            self.shown = True
            self.show(line)


def _log_line(line):
    if sys.stdout is not None:  # a windowed app may have nowhere to print
        print(line, flush=True)


def _options():
    parser = argparse.ArgumentParser(
        prog="python3 -m pyengine.player",
        description="Runs a project. Its scripts can do anything your account can, so only run "
                    "projects you trust.")
    parser.add_argument("project", help="the project's folder")
    way = parser.add_mutually_exclusive_group()
    way.add_argument("--host", action="store_true", help="play, and let others join")
    way.add_argument("--server", action="store_true", help="only be the server, with no window")
    way.add_argument("--join", metavar="ADDRESS", help="join the game at this address")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--password", default="", help="needed to join")
    parser.add_argument("--name", default="", help="what others see you as")
    parser.add_argument("--max-players", type=int, default=16)
    return parser


def _connect(network, options, output):
    """Be the server or join one, as the command line says. False when that is impossible."""
    if options.host or options.server:
        try:
            network.host(options.port, options.password, options.max_players,
                         options.name or "Host", dedicated=options.server)
        except (OSError, OverflowError) as error:
            output(f"Error: {error}")
            return False
        where = " or ".join(f"{a}:{network.port}" for a in network.addresses)
        output(f"Others can join at {where or f'port {network.port}'}")
        if options.server:
            network.player_joined.connect(lambda p: output(f"{p.name} joined"))
            network.player_left.connect(lambda p: output(f"{p.name} left"))
            output("Press Ctrl+C to stop the server.")
    elif options.join:
        until = time.monotonic() + 8  # the server may be starting at this very moment

        def join():
            answer = network.join(options.join, options.port, options.name or "Player",
                                  options.password)

            def joined():
                if answer.result:
                    output(f"Joined {options.join}")
                elif "refused" in network.error and time.monotonic() < until:
                    QTimer.singleShot(300, network, join)
                else:
                    output(f"Error: could not join {options.join}: {network.error}")
            joined() if answer.done else answer.completed.connect(joined)
        join()
        network.disconnected.connect(lambda why: output(f"Left the game: {why}"))
    return True


def _error_box(line):
    box = QMessageBox(QMessageBox.Warning, "Something went wrong", line)
    box.setAttribute(Qt.WA_DeleteOnClose)
    box.show()
    _boxes.append(box)


_boxes = []


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    options = _options().parse_args([a for a in argv if not a.startswith("-psn")])  # Finder's
    try:
        game, kind = load_project(options.project)
    except ProjectError as error:
        print(error)
        return 1
    if options.server:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")  # the same light look as the editor's Design view
    app.setPalette(app.style().standardPalette())
    output = (ErrorReporter(_log_line, _error_box) if getattr(sys, "frozen", False)
              else _log_line)
    role = "dedicated" if options.server else "client" if options.join else "alone"
    view, runtime = start(game, output, folder=options.project, kind=kind, role=role)
    if options.server:
        signal.signal(signal.SIGINT, lambda *_: app.quit())
        signal.signal(signal.SIGTERM, lambda *_: app.quit())
    if not _connect(runtime.network, options, output):
        runtime.stop()
        return 1
    if not view.widgets and not options.server:
        print("This project has no window to show.")
        runtime.stop()
        return 1
    try:
        return app.exec()
    finally:
        runtime.stop()
        if runtime.loop is not None:
            runtime.loop.stop()
        view.close()
