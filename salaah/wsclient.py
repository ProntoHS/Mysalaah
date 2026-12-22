"""A small WebSocket client for Challenge mode (3.25), from the standard library alone.

Deliberately not QtWebSockets or a pip package: an update replaces salaah/ and assets/ and
installs nothing, so whatever the mat needs has to be on it already.

Everything slow happens on a thread. The screen calls :meth:`send` and :meth:`poll`, neither of
which waits for the network.
"""
from __future__ import annotations

import base64
import hashlib
import os
import queue
import select
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

CONNECT_PATIENCE = 8.0
LARGEST = 4096
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def frame(opcode: int, payload: bytes) -> bytes:
    """One masked frame, as a client must send them."""
    head = bytearray([0x80 | opcode])
    size = len(payload)
    if size < 126:
        head.append(0x80 | size)
    else:
        head.append(0x80 | 126)
        head += struct.pack(">H", size)
    mask = os.urandom(4)
    return bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


class Client:
    """``poll()`` answers what has arrived: ("open",), ("text", str) and, once, ("closed",)."""

    def __init__(self, url: str):
        self.url = url
        self.inbox: queue.Queue = queue.Queue()
        self.outbox: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="challenge")
        self.thread.start()

    def send(self, text: str) -> None:
        if not self._stop.is_set():
            self.outbox.put(text)

    def poll(self) -> list[tuple]:
        got = []
        while True:
            try:
                got.append(self.inbox.get_nowait())
            except queue.Empty:
                return got

    def close(self) -> None:
        """Say what is queued, then hang up. Returns at once."""
        self._stop.set()

    # ------------------------------------------------------------------- the thread
    def _connect(self) -> tuple:
        parts = urlsplit(self.url)
        secure = parts.scheme == "wss"
        port = parts.port or (443 if secure else 80)
        sock = socket.create_connection((parts.hostname, port), CONNECT_PATIENCE)
        if secure:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        host = parts.hostname if parts.port is None else f"{parts.hostname}:{parts.port}"
        sock.sendall((f"GET {parts.path or '/'} HTTP/1.1\r\nHost: {host}\r\n"
                      "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                      "User-Agent: MySalaah\r\n\r\n").encode())
        data = b""
        while b"\r\n\r\n" not in data:
            more = sock.recv(1024)
            if not more or len(data) > 8192:
                raise OSError("no answer")
            data += more
        head, rest = data.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        fields = dict(line.split(":", 1) for line in lines[1:] if ":" in line)
        fields = {k.strip().lower(): v.strip() for k, v in fields.items()}
        wanted = base64.b64encode(hashlib.sha1((key + _GUID).encode()).digest()).decode()
        if " 101 " not in lines[0] + " " or fields.get("sec-websocket-accept") != wanted:
            raise OSError("not a websocket: " + lines[0])
        return sock, rest

    def _run(self) -> None:
        sock = None
        try:
            sock, data = self._connect()
            self.inbox.put(("open",))
            buffer = bytearray(data)
            while True:
                while True:
                    try:
                        text = self.outbox.get_nowait()
                    except queue.Empty:
                        break
                    sock.sendall(frame(0x1, text.encode()))
                if self._stop.is_set():
                    sock.sendall(frame(0x8, struct.pack(">H", 1000)))
                    break
                if not self._read(sock, buffer):
                    break
                waiting = getattr(sock, "pending", lambda: 0)()
                if waiting or select.select([sock], [], [], 0.01)[0]:
                    more = sock.recv(4096)
                    if not more:
                        break
                    buffer += more
        except (OSError, ValueError):
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            self.inbox.put(("closed",))

    def _read(self, sock, buffer: bytearray) -> bool:
        """Take every whole frame out of [buffer]. False when the other end has finished."""
        while len(buffer) >= 2:
            opcode, size, at = buffer[0] & 0x0F, buffer[1] & 0x7F, 2
            if size == 126:
                if len(buffer) < 4:
                    return True
                size, at = struct.unpack(">H", buffer[2:4])[0], 4
            if size == 127 or size > LARGEST or buffer[1] & 0x80 or not buffer[0] & 0x80:
                return False      # nothing the service says looks like this
            if len(buffer) < at + size:
                return True
            payload = bytes(buffer[at:at + size])
            del buffer[:at + size]
            if opcode == 0x1:
                self.inbox.put(("text", payload.decode("utf-8", "replace")))
            elif opcode == 0x8:
                return False
            elif opcode == 0x9:
                sock.sendall(frame(0xA, payload))
        return True
