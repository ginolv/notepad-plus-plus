"""Open-with single-instance IPC (UI layer, Qt).

A :class:`SingleInstanceServer` listens on a per-user local socket and emits
:attr:`files_received` whenever another process hands it a list of file paths
(or an empty list, meaning "just bring the window to the front").

:func:`send_paths_to_existing` is the client side: it tries to connect to a
live server and, if one exists, forwards the paths and returns ``True`` so the
caller can exit.  The caller becomes the primary instance only when it returns
``False``.
"""
from __future__ import annotations

from npp.qt import QLocalServer, QLocalSocket, QObject, pyqtSignal

from ..core.single_instance import decode_paths, encode_paths


class SingleInstanceServer(QObject):
    """Local socket server that receives file paths from sibling processes."""

    #: emitted with the list of received paths (``[]`` means "focus the window").
    files_received = pyqtSignal(list)

    def __init__(self, name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._buffers: dict[QLocalSocket, bytes] = {}
        self._server = QLocalServer(self)
        # ``removeServer`` is only safe here because the caller already probed
        # for a live server (see :func:`send_paths_to_existing`); a crash can
        # otherwise leave a stale socket file that blocks ``listen`` forever.
        QLocalServer.removeServer(name)
        self._listening = self._server.listen(name)
        if self._listening:
            self._server.newConnection.connect(self._on_new_connection)

    def is_active(self) -> bool:
        """Whether the server managed to bind the socket."""
        return self._listening

    def close(self) -> None:
        """Stop listening and drop the socket file."""
        if self._server.isListening():
            self._server.close()
        QLocalServer.removeServer(self._name)

    # -- internal ----------------------------------------------------------
    def _on_new_connection(self) -> None:
        while True:
            conn = self._server.nextPendingConnection()
            if conn is None:
                break
            self._buffers[conn] = b""
            conn.readyRead.connect(lambda c=conn: self._on_ready_read(c))
            conn.disconnected.connect(lambda c=conn: self._on_disconnected(c))
            # The peer may have written before we attached the handler (the
            # client's waitFor* calls are kernel-driven), so drain now.
            if conn.bytesAvailable() > 0:
                self._on_ready_read(conn)

    def _on_ready_read(self, conn: QLocalSocket) -> None:
        """Accumulate the (possibly chunked) payload for this connection."""
        self._buffers[conn] += bytes(conn.readAll())

    def _on_disconnected(self, conn: QLocalSocket) -> None:
        """Emit the whole payload once, when the peer closes.

        The client writes one newline-separated payload and closes, so the
        message is atomic: buffering until disconnect avoids emitting a partial
        list when the stream arrives in chunks.  An empty payload still emits
        ``[]``, which makes the primary raise its window (bare Open-With launch).
        """
        payload = self._buffers.pop(conn, b"")
        paths = decode_paths(payload)
        self.files_received.emit(paths)
        conn.deleteLater()


def send_paths_to_existing(name: str, paths: list[str], timeout_ms: int = 300) -> bool:
    """Forward ``paths`` to an already-running instance.

    Returns ``True`` when a live instance accepted the payload (the caller
    should then exit without showing a window); ``False`` when no instance is
    listening (the caller should become the primary).  An empty ``paths`` list
    still connects, which makes the sibling raise its window.
    """
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(timeout_ms):
        sock.abort()
        return False
    payload = encode_paths(paths)
    if payload:
        sock.write(payload)
        sock.flush()
        sock.waitForBytesWritten(timeout_ms)
    sock.disconnectFromServer()
    if sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
        sock.waitForDisconnected(timeout_ms)
    return True
