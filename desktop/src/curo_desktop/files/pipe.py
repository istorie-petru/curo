"""The Curo pipe, desktop end (canon 5.1, FS-9): folder sync away from home through the server's Cloudflare tunnel.

Away from home the server's Syncthing can't be reached directly (the router forwards no port). Curo then listens on
127.0.0.1 and gives that address to its own Syncthing as the server's; every connection Syncthing opens there is carried
inside one WebSocket to https://<server>/sync/pipe, signed with this computer's key, and the server hands it to its Syncthing.
What travels is Syncthing's own TLS between the two pinned device IDs, so the tunnel only carries ciphertext.

Away rules (canon 5.1): notes and α always sync; Photos and Pineart too, with a speed cap; Music, Books and Films wait for
home. Standard library only: a small RFC 6455 client (binary frames, masked, ping/pong, close).
"""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
from typing import Any
from urllib.parse import urlparse

from .. import activity

PIPE_PORT = int(os.environ.get("CURO_PIPE_PORT", "22021"))
PATH = "/sync/pipe"
AWAY_CAP_KBPS = 4096  # Photos and Pineart away from home: about 4 MB/s, so the tunnel never carries bulk
HOME_ONLY = {"music", "calibre", "videos"}
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class PipeError(OSError):
    pass


# ---------------------------------------------------------------- a minimal WebSocket client
class WebSocket:
    def __init__(self, url: str, headers: dict[str, str], timeout: float = 20):
        u = urlparse(url)
        secure = u.scheme in ("https", "wss")
        port = u.port or (443 if secure else 80)
        raw = socket.create_connection((u.hostname, port), timeout=timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if secure else raw
        key = base64.b64encode(os.urandom(16)).decode()
        host = u.hostname + (f":{u.port}" if u.port else "")
        lines = [f"GET {u.path or '/'} HTTP/1.1", f"Host: {host}", "Upgrade: websocket", "Connection: Upgrade",
                 f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13", "User-Agent: curo-desktop"]
        lines += [f"{k}: {v}" for k, v in headers.items()]
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise PipeError("The server closed the pipe during the handshake")
            head += chunk
        head, self._buf = head.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            raise PipeError(f"The server refused the pipe ({status.split(' ', 2)[1] if ' ' in status else status})")
        accept = base64.b64encode(hashlib.sha1((key + _GUID).encode()).digest()).decode()
        if accept.encode() not in head:
            raise PipeError("The server's answer to the pipe handshake was wrong")
        self.sock.settimeout(None)
        self.lock = threading.Lock()

    def _read(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise EOFError
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send(self, data: bytes, opcode: int = 0x2) -> None:
        head = bytes([0x80 | opcode])
        n = len(data)
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack("!H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack("!Q", n)
        mask = os.urandom(4)
        body = _mask(data, mask) if n else b""
        with self.lock:
            self.sock.sendall(head + mask + body)

    def recv(self) -> bytes | None:
        """The next binary or text message; None when the server closes."""
        message = b""
        while True:
            b1, b2 = self._read(2)
            fin, opcode, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n)
            if mask:
                data = _mask(data, mask)
            if opcode == 0x8:
                return None
            if opcode == 0x9:
                self.send(data, 0xA)
                continue
            if opcode == 0xA:
                continue
            message += data
            if fin:
                return message

    def close(self) -> None:
        try:
            self.send(b"", 0x8)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def _mask(data: bytes, mask: bytes) -> bytes:
    """XOR with the 4-byte mask, fast enough for big frames (int arithmetic over the whole buffer)."""
    n = len(data)
    if not n:
        return b""
    key = int.from_bytes((mask * (n // 4 + 1))[:n], "big")
    return (int.from_bytes(data, "big") ^ key).to_bytes(n, "big")


# ---------------------------------------------------------------- the local end
class Pipe:
    """Listens on 127.0.0.1:PIPE_PORT; each connection Syncthing opens goes through its own signed WebSocket."""

    def __init__(self, server: str, sealed: Any, port: int = PIPE_PORT):
        u = urlparse(server)
        self.url = ("wss" if u.scheme == "https" else "ws") + "://" + u.netloc + PATH
        self.sealed = sealed
        self.port = port
        self.sock: socket.socket | None = None
        self.open = 0
        self.last_error = ""

    @property
    def address(self) -> str:
        return f"tcp://127.0.0.1:{self.port}"

    def start(self) -> None:
        if self.sock:
            return
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(8)
        self.sock = s
        threading.Thread(target=self._accept, daemon=True, name="curodav-pipe").start()

    def stop(self) -> None:
        if self.sock:
            self.sock.close()
            self.sock = None

    def headers(self) -> dict[str, str]:
        """A fresh signed handshake (the challenge is used once)."""
        return self.sealed.signed_headers("GET", PATH)

    def _accept(self) -> None:
        while self.sock:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._carry, args=(conn,), daemon=True).start()

    def _carry(self, conn: socket.socket) -> None:
        try:
            ws = WebSocket(self.url, self.headers())
        except Exception as exc:  # noqa: BLE001  Syncthing simply tries again later
            if str(exc) != self.last_error:
                activity.log(f"The away pipe could not open: {exc}", "warning")
            self.last_error = str(exc)
            conn.close()
            return
        self.last_error = ""
        self.open += 1

        def down() -> None:  # server -> local Syncthing
            try:
                while (data := ws.recv()) is not None:
                    conn.sendall(data)
            except (OSError, EOFError):
                pass
            finally:
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        t = threading.Thread(target=down, daemon=True)
        t.start()
        try:
            while data := conn.recv(65536):
                ws.send(data)
        except OSError:
            pass
        finally:
            ws.close()
            conn.close()
            t.join(5)
            self.open -= 1


# ---------------------------------------------------------------- home or away
def at_home(server_host: str, sync_port: int, timeout: float = 2.0) -> bool:
    """Home = the server's Syncthing answers straight on the network (LAN)."""
    try:
        with socket.create_connection((server_host, sync_port), timeout=timeout):
            return True
    except OSError:
        return False
