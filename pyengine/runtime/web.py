"""The `http` object of scripts: asking web servers for things, without blocking the window."""

import json

from PySide6.QtCore import QObject, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from pyengine.core import Signal

LIMIT = 64 * 1024 * 1024


class Pending:
    """Something that is finished later. await it to get its result."""

    def __init__(self, result=None):
        self.result, self.done = result, False
        self.completed = Signal()

    def finish(self, result=None):
        if not self.done:
            self.result, self.done = result, True
            self.completed.fire()

    def __await__(self):
        if not self.done:
            yield self
        return self.result


class Reply:
    """ok, status (200 is fine, 404 not found...), error, data (bytes), text and json()."""

    def __init__(self, status=0, data=b"", error="", headers=None):
        self.status, self.data, self.error = status, data, error
        self.headers = headers or {}
        self.ok = not error and 200 <= status < 300

    @property
    def text(self):
        return self.data.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.data)

    def __repr__(self):
        return f"<Reply {self.status}{' ' + self.error if self.error else ''}>"


class Http(QObject):
    def __init__(self):
        super().__init__()
        self._manager = None
        self._running = set()

    def get(self, url, headers=None, timeout=15):
        """reply = await http.get("https://example.com/scores.json")"""
        return self._send("GET", url, None, headers, timeout)

    def post(self, url, data=None, headers=None, timeout=15):
        """data: text, bytes, or anything JSON can hold."""
        return self._send("POST", url, data, headers, timeout)

    def request(self, method, url, data=None, headers=None, timeout=15):
        """Any other method, such as "PUT" or "DELETE"."""
        return self._send(method.upper(), url, data, headers, timeout)

    def _send(self, method, url, data, headers, timeout):
        address = QUrl(str(url))
        if address.scheme() not in ("http", "https") or not address.host():
            raise ValueError(f"{url!r} is not a web address; it starts with https://")
        asked = QNetworkRequest(address)
        asked.setTransferTimeout(int(timeout * 1000))
        headers = dict(headers or {})
        if data is not None and not isinstance(data, (str, bytes)):
            data = json.dumps(data)
            headers.setdefault("Content-Type", "application/json")
        for name, value in headers.items():
            asked.setRawHeader(str(name).encode(), str(value).encode())
        self._manager = self._manager or QNetworkAccessManager(self)
        body = data.encode() if isinstance(data, str) else data or b""
        reply = self._manager.sendCustomRequest(asked, method.encode(), body)
        pending = Pending()
        self._running.add(reply)

        def progress(got, _):
            if got > LIMIT:
                reply.abort()

        def finished():
            self._running.discard(reply)
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
            found = {bytes(k.data()).decode("latin-1").lower(): bytes(v.data()).decode("latin-1")
                     for k, v in reply.rawHeaderPairs()}
            # 404 is an answer too: an error means that none came, or not all of it.
            error = reply.errorString() if reply.error().value and status < 300 else ""
            pending.finish(Reply(status, bytes(reply.readAll().data()), error, found))
            reply.deleteLater()

        reply.downloadProgress.connect(progress)
        reply.finished.connect(finished)
        return pending

    def close(self):
        for reply in list(self._running):
            reply.finished.disconnect()
            reply.abort()
            reply.deleteLater()
        self._running.clear()
