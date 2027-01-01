"""The `network` object of scripts: multiplayer.

One computer is the server: it runs the world and tells the others what changes in Workspace and
Lighting. Every player moves their own character and tells the server where it is. Anything else is
up to scripts, which send each other messages."""

import json
import math
import re
import secrets

from PySide6.QtCore import QObject, QTimer
from PySide6.QtNetwork import (QAbstractSocket, QHostAddress, QNetworkInterface, QNetworkProxy,
                               QTcpServer, QTcpSocket, QUdpSocket)

from pyengine.core import (ClickDetector, Controller, Instance, NameTag, Part, ProximityPrompt,
                           Script, Signal, Sprite, Vector2, Vector3)

from . import wire
from .controls import respawn
from .web import Pending

PORT = 7777
RATE = 20  # updates a second
BUDGET = 512 * 1024  # bytes a player may send each second
OWNED = ("position", "rotation", "velocity")  # what a player decides about their character
JUMP = {2: 400.0, 3: 15.0}  # further than this is a jump, not a movement to smooth
FORWARDED = {ProximityPrompt: "triggered", ClickDetector: "clicked"}
HELLO = b"PyEngine game? "


def clean(name):
    """A name fit to show, whoever sent it."""
    return re.sub(r"[^\w .\-]", "", str(name))[:24].strip() or "Player"


def player_body(workspace):
    """The character steered by the keyboard on this computer."""
    return next((c.parent for c in workspace.descendants() if isinstance(c, Controller) and c.player
                 and isinstance(c.parent, (Part, Sprite)) and not c.parent._remote), None)


class Player:
    """Somebody in the game. character is their Part or Sprite, or None."""

    def __init__(self, number, name, character=None, peer=None):
        self.id, self.name, self.character = number, name, character
        self._peer, self._forced = peer, 0

    def kick(self, reason="You were removed from the game"):
        if self._peer is not None:
            self._peer.send({"t": "bye", "reason": str(reason)})
            self._peer.close(str(reason))

    def __repr__(self):
        return f"<Player {self.id} {self.name!r}>"


class Network(QObject):
    def __init__(self, runtime):
        super().__init__()
        self._runtime, self._game = runtime, runtime.game
        self.mode = "alone"  # or "server" or "client"
        self.dedicated = False  # a server that nobody plays on
        self.error = ""  # why the last join or connection ended
        self.sender = None  # while the server handles something: the Player it came from
        self.player_joined, self.player_left = Signal(), Signal()
        self.connected, self.disconnected = Signal(), Signal()
        self._handlers = {}
        self._timer = QTimer(self, interval=1000 // RATE)
        self._timer.timeout.connect(self.flush)
        self._clear()
        self._me = Player(1, "Player")

    def _clear(self):
        self._server = self._finder = self._peer = self._joining = self._template = None
        self._players, self._waiting = {}, set()
        self._nodes, self._links = {}, {}  # id -> object; object -> [(signal, handler)]
        self._changes, self._dirty, self._owners = [], {}, {}
        self._glides, self._sent, self._seen = {}, {}, 0
        self._applying, self._beat, self._name = None, 0, ""

    # -- what scripts can ask ---------------------------------------------
    @property
    def is_server(self):
        """True where the world is run: on the server, and when playing alone."""
        return self.mode != "client"

    @property
    def me(self):
        """The Player at this computer (None on a server nobody plays on)."""
        if self.mode == "alone" and (self._me.character is None or self._me.character._destroyed):
            self._me.character = player_body(self._game.workspace)
        return None if self.dedicated else self._me

    @property
    def players(self):
        """Everybody in the game, the one at this computer included."""
        if self.mode == "alone":
            return [self.me]
        return sorted(self._players.values(), key=lambda p: p.id)

    @property
    def port(self):
        return self._server.serverPort() if self._server else 0

    @property
    def addresses(self):
        """What others can type to join this computer, over the same Wi-Fi or cable."""
        return [a.toString() for a in QNetworkInterface.allAddresses()
                if a.protocol() == QAbstractSocket.IPv4Protocol and not a.isLoopback()]

    def on(self, name, function):
        """Call function(player, data) for each message with this name. player is who sent it, or
        None for the server."""
        return self._handlers.setdefault(name, Signal()).connect(function)

    def to_server(self, name, data=None):
        """Send a message to the server; played alone, or on the server, it arrives at once."""
        if self.mode == "client":
            self._peer.send({"t": "msg", "name": name, "data": data})
        else:
            self._deliver(self.me, name, json.loads(wire.pack([data])[4:])[0])

    def to_all(self, name, data=None):
        """Send a message from the server to every player."""
        self._server_only("to_all")
        for player in self.players:
            self.to_player(player, name, data)

    def to_player(self, player, name, data=None):
        """Send a message from the server to one Player."""
        self._server_only("to_player")
        if player._peer is not None:
            player._peer.send({"t": "msg", "name": name, "data": data})
        elif player is self.me:
            self._deliver(None, name, json.loads(wire.pack([data])[4:])[0])

    def _server_only(self, what):
        if self.mode == "client":
            raise RuntimeError(f"only the server can use network.{what}; send the server a "
                               "message with network.to_server")

    def _deliver(self, player, name, data):
        self.sender = player
        try:
            if name in self._handlers:
                self._handlers[name].fire(player, data)
        finally:
            self.sender = None

    # -- being the server -------------------------------------------------
    def host(self, port=PORT, password="", max_players=16, name="Host", dedicated=False,
             name_tags=True):
        """Let others join this game. Raises OSError when the port is taken."""
        self.leave()
        server = QTcpServer(self)
        server.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        if not server.listen(QHostAddress(QHostAddress.AnyIPv4), port):
            raise OSError(f"cannot use port {port}: {server.errorString()}")
        server.setMaxPendingConnections(16)
        server.newConnection.connect(self._knock)
        self._server, self.mode, self.dedicated = server, "server", dedicated
        self._password, self._most, self._tags = password, max_players, name_tags
        self._next = 2
        body = player_body(self._game.workspace)
        self._template = body.clone() if body is not None else None
        # The ids in the project, so that a joining computer finds its own copy.
        self._originals = [n.id for n in (body, *body.descendants())] if body is not None else []
        if dedicated:
            if body is not None:
                body.parent = self._game.storage  # nobody steers it
        else:
            self._me = Player(1, clean(name), body)
            self._players[1] = self._me
            self._tag(self._me)
        for root in (self._game.workspace, self._game.lighting):
            self._watch(root)
        self._finder = QUdpSocket(self)
        if self._finder.bind(QHostAddress(QHostAddress.AnyIPv4), self.port,
                             QUdpSocket.ShareAddress | QUdpSocket.ReuseAddressHint):
            self._finder.readyRead.connect(self._answer_finders)
        self._timer.start()
        return True

    def _tag(self, player):
        if self._tags and player.character is not None and not any(
                isinstance(c, NameTag) for c in player.character.children):
            NameTag("NameTag", player.character, text=player.name)

    def _knock(self):
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            socket.setSocketOption(QAbstractSocket.LowDelayOption, 1)
            peer = wire.Peer(socket, wire.FROM_PLAYER, self._from_player, self._player_lost)
            peer.budget, peer.player = BUDGET, None
            if len(self._players) + len(self._waiting) >= self._most + 4:
                peer.close("full")
                continue
            peer.nonce = secrets.token_hex(16)
            self._waiting.add(peer)
            peer.send({"t": "challenge", "nonce": peer.nonce})

    def _refuse(self, peer, reason):
        peer.send({"t": "bye", "reason": reason})
        peer.close(reason)

    def _from_player(self, peer, message):
        kind, player = message["t"], peer.player
        if player is None:
            if kind != "hello":
                raise wire.BadMessage("not welcome yet")
            if message["version"] != wire.VERSION:
                self._refuse(peer, "The server uses another version of PyEngine")
            elif message["game"] != self._game.id:
                self._refuse(peer, "The server runs another game")
            elif not secrets.compare_digest(str(message["proof"]).encode(),
                                            wire.proof(self._password, peer.nonce).encode()):
                self._refuse(peer, "Wrong password")
            elif len(self._players) >= self._most:
                self._refuse(peer, "The game is full")
            else:
                self._welcome(peer, clean(message["name"]))
        elif kind == "ping":
            peer.send({"t": "pong"})
        elif kind == "own":
            if message["seen"] == player._forced:  # else it has not heard of a change made here
                self._moved(player, message["body"], message.get("health"))
        elif kind == "msg":
            self._deliver(player, str(message["name"])[:64], message.get("data"))
        elif kind == "fire":
            self._fired(player, self._nodes.get(message["id"]))
        else:
            raise wire.BadMessage(kind)

    def _moved(self, player, values, health):
        body, self._applying = player.character, player
        try:
            if body is None or body._destroyed:
                return
            for name in OWNED:
                if name in values:
                    prop = body.properties()[name]
                    setattr(body, name, wire.decode_value(prop, values[name], {}))
            steering = next((c for c in body.children if isinstance(c, Controller)), None)
            if health is not None and steering is not None:
                steering.health = min(float(health), steering.max_health)
        finally:
            self._applying = None

    def _fired(self, player, node):
        """A player used a prompt or clicked something."""
        event = next((e for kind, e in FORWARDED.items() if isinstance(node, kind)), None)
        if event is None or not node.enabled:
            return
        body, thing = player.character, node.parent
        if isinstance(node, ProximityPrompt) and (body is None or distance(body, thing)
                                                  > node.distance * 1.5 + 4):
            return  # too far away to have pressed it
        self.sender = player
        try:
            getattr(node, event).fire()
        finally:
            self.sender = None

    def _welcome(self, peer, name):
        self._waiting.discard(peer)
        taken = {p.name for p in self._players.values()}
        given, count = name, 2
        while given in taken:
            given, count = f"{name} {count}", count + 1
        player = Player(self._next, given, None, peer)
        self._next += 1
        renamed = {}
        if self._template is not None:
            body = self._template.clone()
            renamed = dict(zip(self._originals, (n.id for n in (body, *body.descendants()))))
            body.name = given
            body._remote = "player"
            player.character = body
            self._owners[body.id] = player
            for child in body.children:
                if isinstance(child, Controller):
                    self._owners[child.id] = player
            body._home = body.position
            respawn(self._game, body)
            body.position = self._beside(body)
            body.parent = self._game.workspace
            self._tag(player)
        self.flush()  # so that what the world holds now is not sent twice
        self._players[player.id] = peer.player = player
        if player.character is not None:
            player._forced = 0
        peer.send({"t": "welcome", "me": player.id, "ids": renamed, "players": self._listed(),
                   "world": [wire.encode(self._game.workspace), wire.encode(self._game.lighting)]})
        self._tell_players()
        self.player_joined.fire(player)

    def _beside(self, body):
        """Where body is, or next to it if somebody stands there already."""
        others = [p.character for p in self._players.values()
                  if p.character is not None and not p.character._destroyed]
        wide, flat = max(tuple(body.size)[:2]) * 1.5, isinstance(body, Sprite)
        for ring in range(6):
            for turn in range(1 if not ring else 2 if flat else 6 * ring):
                angle = math.tau * turn / (2 if flat else 6 * max(1, ring))
                aside = math.cos(angle) * ring * wide, math.sin(angle) * ring * wide
                at = body.position + (Vector2(aside[0], 0) if flat else Vector3(*aside, 0))
                if all(max(map(abs, tuple(at - o.position)[:2])) >= wide * 0.7 for o in others):
                    return at
        return body.position

    def _listed(self):
        return [[p.id, p.name, p.character.id if p.character is not None
                 and not p.character._destroyed else None] for p in self.players]

    def _tell_players(self):
        for player in self._players.values():
            if player._peer is not None:
                player._peer.send({"t": "players", "players": self._listed()})

    def _player_lost(self, peer, reason):
        self._waiting.discard(peer)
        player, peer.player = peer.player, None
        if player is None or self.mode != "server":
            return
        self._players.pop(player.id, None)
        self._owners = {i: p for i, p in self._owners.items() if p is not player}
        self.player_left.fire(player)
        if player.character is not None and not player.character._destroyed:
            player.character.destroy()
        self._tell_players()

    def _answer_finders(self):
        while self._finder is not None and self._finder.hasPendingDatagrams():
            asked = self._finder.receiveDatagram(256)
            if bytes(asked.data().data()) == HELLO + self._game.id.encode():
                self._finder.writeDatagram(json.dumps(
                    {"name": self._me.name if not self.dedicated else "Server",
                     "players": len(self._players), "max_players": self._most,
                     "port": self.port, "password": bool(self._password)}).encode(),
                    asked.senderAddress(), asked.senderPort())

    # -- noticing changes on the server -----------------------------------
    def _watch(self, root):
        for node in (root, *root.descendants()):
            if node is not root and (not wire.shared(node) or node.parent.id not in self._nodes):
                continue
            self._nodes[node.id] = node
            links = [(node.changed, lambda name, n=node: self._changed(n, name)),
                     (node.child_added, lambda child, n=node: self._added(n, child)),
                     (node.child_removed, self._removed)]
            for signal, handler in links:
                signal.connect(handler)
            self._links[node] = links

    def _forget(self, root):
        for node in (root, *root.descendants()):
            self._nodes.pop(node.id, None)
            self._dirty.pop(node, None)
            self._glides.pop(node, None)
            for signal, handler in self._links.pop(node, ()):
                signal.disconnect(handler)

    def _added(self, parent, child):
        if wire.shared(child) and child.id not in self._nodes:
            self._watch(child)
            self._changes.append(["add", parent.id, wire.encode(child)])

    def _removed(self, child):
        if child.id not in self._nodes:
            return
        if child.parent is not None and child.parent.id in self._nodes:
            self._changes.append(["move", child.id, child.parent.id])
        else:
            self._forget(child)
            self._changes.append(["remove", child.id])

    def _changed(self, node, name):
        prop = type(node).properties().get(name)
        if prop is None or (node is self._game.workspace and name == "camera"):
            return
        owner = self._owners.get(node.id)
        if owner is not None and self._applying is None and name in (*OWNED, "health"):
            owner._forced += 1  # until they have heard of it, what they send is out of date
        self._dirty.setdefault(node, {})[name] = self._applying

    # -- sending ----------------------------------------------------------
    def flush(self):
        """Send what has changed since the last time."""
        self._beat += 1
        peers = [self._peer] if self._peer else [
            *self._waiting, *(p._peer for p in self._players.values() if p._peer)]
        for peer in peers:
            peer.quiet += 1 / RATE
            if peer.budget is not None and self._beat % RATE == 0:
                peer.budget = BUDGET
            if peer.quiet > (15 if peer not in self._waiting else 5):
                peer.close("the connection went quiet")
        if self.mode == "server":
            self._send_world()
        elif self.mode == "client":
            self._send_own()

    def _send_world(self):
        changes, self._changes = self._changes, []
        dirty, self._dirty = self._dirty, {}
        if not changes and not dirty:
            return
        values = [(node.id, {name: (wire.encode_value(getattr(node, name)), source)
                             for name, source in names.items()}) for node, names in dirty.items()]
        for player in list(self._players.values()):
            if player._peer is None:
                continue
            mine = []
            for number, names in values:
                told = {name: value for name, (value, source) in names.items()
                        if source is not player}
                if told:
                    mine.append([number, told])
            if changes or mine:
                player._peer.send({"t": "world", "changes": changes, "values": mine,
                                   "forced": player._forced})

    def _send_own(self):
        if self._beat % (RATE * 2) == 0:
            self._peer.send({"t": "ping"})
        body = self._me.character
        if body is None or body._destroyed or self._me.id == 0:
            return
        steering = next((c for c in body.children if isinstance(c, Controller)), None)
        now = {name: wire.encode_value(getattr(body, name)) for name in OWNED}
        health = steering.health if steering is not None else None
        if (now, health) == self._sent:
            return
        self._sent = now, health
        self._peer.send({"t": "own", "seen": self._seen, "body": now, "health": health})

    # -- joining ----------------------------------------------------------
    def join(self, address, port=PORT, name="Player", password=""):
        """if await network.join("192.168.1.20"): ...  False when it did not work, and then
        network.error says why. "address:port" works too."""
        self.leave()
        address, _, given = str(address).strip().partition(":")
        if given:
            port = int(given) if given.isdigit() else 0
        self._joining, self._name, self._password = Pending(False), name, password
        if not address or not 0 < port < 65536:
            self.error = "That is not an address; it looks like 192.168.1.20"
            self._joining.finish(False)
            return self._joining
        socket = QTcpSocket()
        self._peer = wire.Peer(socket, wire.FROM_SERVER, self._from_server, self._server_lost)
        self._peer.player = None
        socket.connectToHost(address, port, protocol=QAbstractSocket.IPv4Protocol)
        peer = self._peer
        QTimer.singleShot(8000, self, lambda: peer is self._peer and self.mode == "alone"
                          and peer.close("Nobody answered"))
        return self._joining

    def _from_server(self, peer, message):
        kind = message["t"]
        if kind == "challenge" and self.mode == "alone":
            peer.socket.setSocketOption(QAbstractSocket.LowDelayOption, 1)
            peer.send({"t": "hello", "version": wire.VERSION, "game": self._game.id,
                       "name": self._name, "proof": wire.proof(self._password, message["nonce"])})
        elif kind == "welcome" and self.mode == "alone":
            self._enter(message)
        elif kind == "world":
            self._apply(message)
        elif kind == "players":
            self._list_players(message["players"])
        elif kind == "msg":
            self._deliver(None, message["name"], message.get("data"))
        elif kind == "bye":
            peer.close(str(message["reason"])[:200])

    def _enter(self, message):
        """Take over the server's world in place of our own."""
        self.mode, self._runtime.role = "client", "client"
        for script in [n for n in self._game.descendants()
                       if type(n) is Script and n.runs_on == "server"]:
            script.destroy()  # which also ends what it started
        local = {n.id: n for root in (self._game.workspace, self._game.lighting)
                 for n in (root, *root.descendants()) if wire.shared(n) or n is root}
        # Our character keeps being the same object here, so scripts and cameras still know it.
        for old, new in message["ids"].items():
            if old in local:
                node = local.pop(old)
                node.id = new
                local[new] = node
        self._nodes = local
        kept, later = set(), []
        for entry, root in zip(message["world"], (self._game.workspace, self._game.lighting)):
            self._build(entry, root.parent, kept, later, root)
        self._point(later)
        for number in [i for i in local if i not in kept]:
            node = self._nodes.pop(number)
            if not node._destroyed:
                node.destroy()
        self._me = Player(message["me"], self._name)
        self._list_players(message["players"], quiet=True)
        body = self._me.character
        if body is not None:
            for node in (body, *body.descendants()):
                node._remote = False
            body._home = body.position
        self._timer.start()
        self._joining.finish(True)
        self.connected.fire()

    def _build(self, entry, parent, kept, later, node=None):
        """Make an object and what is in it, or bring the one we have up to date."""
        number, kind, props, children = entry
        node = node or self._nodes.get(number)
        made = node is None or node._destroyed
        if made:
            node = self._new(kind)
            node.id = number
        elif node.class_name != kind:
            raise wire.BadMessage("the worlds do not match")
        kept.add(number)
        self._nodes[number] = node
        node._remote = True
        for name, prop in node.properties().items():
            if name == "camera" and parent is self._game:
                continue
            if prop.is_reference:
                later.append((node, name, props.get(name)))
            elif name in props:
                self._set(node, name, props[name])
            elif not made and getattr(node, name) != prop.default:
                setattr(node, name, prop.default)
        for child in children:
            self._build(child, node, kept, later)
        if node.parent is not parent:
            node.parent = parent
        for forwarded, event in FORWARDED.items():
            if isinstance(node, forwarded) and node not in self._links:
                self._links[node] = [(getattr(node, event), getattr(node, event).connect(
                    lambda number=number: self._peer and self._peer.send(
                        {"t": "fire", "id": number})))]
        return node

    @staticmethod
    def _new(kind):
        found = Instance.classes.get(kind)
        if found is None or found is Instance or issubclass(found, wire.LOCAL):
            raise wire.BadMessage(f"cannot make {kind}")
        return found()

    def _point(self, later):
        for node, name, number in later:
            if not node._destroyed:
                setattr(node, name, self._nodes.get(number))

    def _set(self, node, name, value):
        prop = node.properties()[name]
        if name != "attributes":
            setattr(node, name, wire.decode_value(prop, value, self._nodes))
            return
        before, after = (json.loads(text or "{}") for text in (node.attributes, value))
        node.attributes = value
        for key in {*before, *after}:
            if before.get(key) != after.get(key):
                node.attribute_changed.fire(key)

    def _apply(self, message):
        later = []
        for change, number, *rest in message["changes"]:
            node = self._nodes.get(number)
            if node is None or node._destroyed:
                continue
            if change == "add":
                self._build(rest[0], node, set(), later)
            elif change == "move" and rest[0] in self._nodes:
                node.parent = self._nodes[rest[0]]
            elif change == "remove":
                self._forget(node)
                node.destroy()
        self._point(later)
        forced = message["forced"] != self._seen
        self._seen = message["forced"]
        mine = self._me.character
        for number, values in message["values"]:
            node = self._nodes.get(number)
            if node is None or node._destroyed:
                continue
            if node is mine and forced:
                self._sent = {}
            for name, value in values.items():
                if name in ("position", "rotation") and node._remote:
                    self._glide(node, name, wire.decode_value(node.properties()[name], value, {}))
                else:
                    self._set(node, name, value)

    def _list_players(self, listed, quiet=False):
        before, self._players = self._players, {}
        for number, name, body in listed:
            player = self._me if number == self._me.id else before.get(number) or Player(number, "")
            player.name, player.character = name, self._nodes.get(body)
            self._players[number] = player
        if not quiet:
            for number in self._players.keys() - before.keys():
                self.player_joined.fire(self._players[number])
            for number in before.keys() - self._players.keys():
                self.player_left.fire(before[number])

    def _server_lost(self, peer, reason):
        if peer is not self._peer:
            return
        entered, pending = self.mode == "client", self._joining
        self.error = reason
        self._timer.stop()
        for links in self._links.values():
            for signal, handler in links:
                signal.disconnect(handler)
        me = self._me
        self._clear()
        self.mode, self._me = "alone", me  # the world stays as it was last seen
        if entered:
            self.disconnected.fire(reason)
        elif pending is not None:
            pending.finish(False)

    # -- smooth movement --------------------------------------------------
    def _glide(self, node, name, goal):
        """The server only says 20 times a second where things are; move there in between."""
        now = getattr(node, name)
        if name == "position" and max(map(abs, goal - now)) > JUMP[len(tuple(goal))]:
            self._glides.get(node, {}).pop(name, None)
            setattr(node, name, goal)
            return
        self._glides.setdefault(node, {})[name] = [now, goal, 0.0]

    def step(self, dt):
        for node in list(self._glides):
            if node._destroyed:
                del self._glides[node]
                continue
            going = self._glides[node]
            for name in list(going):
                start, goal, spent = going[name]
                spent += dt * RATE / 2
                going[name][2] = spent
                if spent >= 1:
                    del going[name]
                    setattr(node, name, goal)
                elif name == "position":
                    setattr(node, name, start + (goal - start) * spent)
                elif isinstance(goal, Vector3):
                    node.rotation = Vector3(*(a + ((b - a + 180) % 360 - 180) * spent
                                              for a, b in zip(start, goal)))
                else:
                    node.rotation = start + ((goal - start + 180) % 360 - 180) * spent
            if not going:
                del self._glides[node]

    # -- finding and leaving ----------------------------------------------
    def find_games(self, port=PORT, seconds=1.0):
        """games = await network.find_games()  Servers of this same game on this Wi-Fi or cable:
        [{"name", "address", "port", "players", "max_players", "password"}]"""
        pending, asking = Pending([]), QUdpSocket(self)
        found = {}

        def read():
            while asking.hasPendingDatagrams():
                answer = asking.receiveDatagram(1024)
                address = QHostAddress(answer.senderAddress().toIPv4Address()).toString()
                try:
                    data = json.loads(bytes(answer.data().data()))
                    found[address, data["port"]] = {
                        "name": clean(data["name"]), "address": address, "port": int(data["port"]),
                        "players": int(data["players"]), "max_players": int(data["max_players"]),
                        "password": bool(data["password"])}
                except (ValueError, TypeError, KeyError):
                    pass  # something else is talking here

        def finish():
            asking.close()
            asking.deleteLater()
            pending.finish(list(found.values()))

        asking.bind(QHostAddress(QHostAddress.AnyIPv4), 0)
        asking.readyRead.connect(read)
        for address in (QHostAddress.Broadcast, QHostAddress.LocalHost):
            asking.writeDatagram(HELLO + self._game.id.encode(), QHostAddress(address), port)
        QTimer.singleShot(int(seconds * 1000), self, finish)
        return pending

    def leave(self):
        """Stop being the server, or leave the one you joined."""
        if self.mode == "server" or self._server is not None:
            self.mode = "alone"
            for player in list(self._players.values()):
                player.kick("The server was closed")
                if player._peer is not None and player.character is not None \
                        and not player.character._destroyed:
                    player.character.destroy()
            for peer in list(self._waiting):
                peer.close()
            self._server.close()
            self._server.deleteLater()
            self._finder.close()
            for links in self._links.values():
                for signal, handler in links:
                    signal.disconnect(handler)
            self._timer.stop()
            self._clear()
            self.dedicated = False
        elif self._peer is not None:
            self._peer.close("You left")


def distance(body, thing):
    """How far apart two things are, in whichever world they are."""
    if type(getattr(thing, "position", None)) is not type(body.position):
        return float("inf")
    return sum((a - b) ** 2 for a, b in zip(body.position, thing.position)) ** 0.5
