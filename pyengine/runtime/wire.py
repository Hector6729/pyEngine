"""What multiplayer sends: JSON messages with their length in front, over one connection each.

Everything that arrives is treated as if a stranger had written it: it is only ever data (never
code or pickles), its size is limited, and a message that makes no sense ends the connection."""

import hashlib
import hmac
import json
import struct

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QAbstractSocket, QNetworkProxy

from pyengine.core import (Camera2D, Camera3D, Color, Instance, ModuleScript, Script, StaticCamera,
                           UDim2, Vector2, Vector3)
from pyengine.core.instance import SERVICES, Game

VERSION = 1
FROM_PLAYER = 64 * 1024  # the longest message a server takes
FROM_SERVER = 32 * 1024 * 1024  # a whole world with terrain is big
WAITING = 16 * 1024 * 1024  # a player this far behind is dropped
TUPLES = (Vector2, Vector3, UDim2, Color)
# Each computer has its own cameras, and no computer runs code that another sent.
LOCAL = (Script, ModuleScript, Camera2D, Camera3D, StaticCamera, Game, *SERVICES)


class BadMessage(ValueError):
    pass


def _refuse(_):
    raise BadMessage("not a number")


def pack(message):
    def simple(value):
        if isinstance(value, TUPLES):
            return list(value)
        raise TypeError(f"{type(value).__name__} cannot be sent; use numbers, text, lists and "
                        "dictionaries")
    data = json.dumps(message, default=simple, separators=(",", ":"), allow_nan=False).encode()
    return struct.pack(">I", len(data)) + data


def unpack(data):
    try:
        message = json.loads(data, parse_constant=_refuse)
    except (ValueError, RecursionError) as error:
        raise BadMessage(str(error)) from None
    if not isinstance(message, dict) or not isinstance(message.get("t"), str):
        raise BadMessage("not a message")
    return message


def proof(password, nonce):
    """Shows that somebody knows the password, without sending it."""
    return hmac.new(password.encode(), nonce.encode(), hashlib.sha256).hexdigest()


class Peer(QObject):
    """One end of a connection. got(peer, message) and lost(peer, reason) are called back."""

    def __init__(self, socket, limit, got, lost):
        super().__init__()
        self.socket, self.limit, self.got, self.lost = socket, limit, got, lost
        self.buffer, self.open = bytearray(), True
        self.quiet = 0.0  # seconds since it said anything
        self.budget = None  # bytes it may still send this second; None is no limit
        socket.setParent(self)
        socket.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        socket.readyRead.connect(self._read)
        socket.disconnected.connect(lambda: self.close("the connection was closed"))
        socket.errorOccurred.connect(lambda _: self.close(socket.errorString()))

    def send(self, message):
        self.send_packed(pack(message))

    def send_packed(self, data):
        if self.open and self.socket.state() == QAbstractSocket.ConnectedState:
            self.socket.write(data)
            if self.socket.bytesToWrite() > WAITING:
                self.close("the connection is too slow")

    def _read(self):
        data = bytes(self.socket.readAll().data())
        self.quiet = 0.0
        if self.budget is not None:
            self.budget -= len(data)
            if self.budget < 0:
                self.close("too much was sent")
                return
        self.buffer += data
        while self.open and len(self.buffer) >= 4:
            size = struct.unpack(">I", self.buffer[:4])[0]
            if size > self.limit:
                self.close("a message was too long")
                return
            if len(self.buffer) < 4 + size:
                return
            body = bytes(self.buffer[4:4 + size])
            del self.buffer[:4 + size]
            try:
                self.got(self, unpack(body))
            except (BadMessage, KeyError, TypeError, ValueError, AttributeError, IndexError):
                self.close("a message made no sense")

    def close(self, reason=""):
        if not self.open:
            return
        self.open = False
        self.socket.flush()
        self.socket.disconnectFromHost()
        self.lost(self, reason)
        self.deleteLater()


# -- objects ------------------------------------------------------------------
def shared(node):
    """Is this an object that all computers see?"""
    return not isinstance(node, LOCAL)


def encode_value(value):
    if isinstance(value, Instance):
        return value.id
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, (Vector2, Vector3)):
        return [round(c, 3) for c in value]
    if isinstance(value, TUPLES):
        return list(value)
    return dict(value) if isinstance(value, dict) else value


def encode(node):
    props = {}
    for name, prop in node.properties().items():
        value = getattr(node, name)
        if value != prop.default:
            props[name] = encode_value(value)
    return [node.id, node.class_name, props, [encode(c) for c in node.children if shared(c)]]


def decode_value(prop, value, nodes):
    if prop.is_reference:
        return nodes.get(value)
    if prop.kind in TUPLES:
        return prop.kind(*value)
    return value
