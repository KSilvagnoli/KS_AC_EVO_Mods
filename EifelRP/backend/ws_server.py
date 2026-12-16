"""
EifelRP — Pure-Stdlib Async HTTP + RFC 6455 WebSocket Server
==============================================================
Lightweight local server built purely on Python's asyncio standard library
(zero external pip dependencies). Serves:
  - Static frontend assets from `frontend/`
  - JSON REST API endpoints registered by core & future plugins
  - Real-time RFC 6455 WebSocket stream at `/ws`

Every request passes a guard before anything is read or answered (see `pairing.py`). The same
server can also listen on one home network address for real phones: `open_lan()`.
"""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
import errno
import hashlib
import ipaddress
import json
import mimetypes
from pathlib import Path
import socket
import struct
from typing import Any, Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

STATUS_TEXT = {
    200: "OK",
    201: "Created",
    204: "No Content",
    302: "Found",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    413: "Content Too Large",
    429: "Too Many Requests",
    500: "Internal Server Error",
}

MAX_BODY = 2 * 1024 * 1024
# A phone that fell asleep stops reading. Past the first limit it misses live telemetry, past the
# second one it is dropped; it gets the full state again when it comes back.
LAGGING_BYTES = 256 * 1024
DROP_BYTES = 8 * 1024 * 1024
EXTRA_TYPES = {".ogg": "audio/ogg", ".webmanifest": "application/manifest+json"}


@dataclass
class HttpRequest:
    method: str
    path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes
    peer: str = "127.0.0.1"  # the caller's address
    local: str = "127.0.0.1"  # our address it connected to
    remote: bool = False  # not from this PC
    phone_id: str | None = None  # the paired phone, filled in by the guard
    reply_headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        if not self.body:
            return {}
        return json.loads(self.body.decode("utf-8"))


RouteHandler = Callable[[HttpRequest, dict[str, str]], Awaitable[tuple[int, Any]]]
# Returns None to let a request through, or (status, JSON message) to refuse it.
Guard = Callable[[HttpRequest], "tuple[int, Any] | None"]


def _this_pc_only(req: HttpRequest) -> tuple[int, Any] | None:
    return (403, {"error": "Only this PC can use EifelRP."}) if req.remote else None


class WebSocketClient:
    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        remote: bool = False,
        phone_id: str | None = None,
    ) -> None:
        self.reader = reader
        self.writer = writer
        self.remote = remote
        self.phone_id = phone_id
        self.closed = False
        self._send_lock = asyncio.Lock()

    async def send_text(self, text: str) -> None:
        if self.closed:
            return
        payload = text.encode("utf-8")
        frame = _encode_ws_frame(0x1, payload)
        async with self._send_lock:
            if self.closed:
                return
            try:
                self.writer.write(frame)
                await self.writer.drain()
            except (ConnectionError, OSError):
                self.closed = True

    def push(self, frame: bytes, *, skippable: bool = False) -> None:
        """Queue a frame without waiting, so one sleeping phone can't hold up everyone else."""
        if self.closed or self.writer.transport.is_closing():
            self.closed = True
            return
        waiting = self.writer.transport.get_write_buffer_size()
        if waiting > DROP_BYTES:
            self.abort()
        elif not (skippable and waiting > LAGGING_BYTES):
            try:
                self.writer.write(frame)
            except (ConnectionError, OSError, RuntimeError):
                self.closed = True

    def abort(self) -> None:
        self.closed = True
        self.writer.transport.abort()

    async def send_json(self, obj: Any) -> None:
        await self.send_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))

    async def send_pong(self, payload: bytes) -> None:
        if self.closed:
            return
        frame = _encode_ws_frame(0xA, payload[:125])
        async with self._send_lock:
            if self.closed:
                return
            try:
                self.writer.write(frame)
                await self.writer.drain()
            except (ConnectionError, OSError):
                self.closed = True

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.writer.write(_encode_ws_frame(0x8, b""))
            await self.writer.drain()
        except (ConnectionError, OSError):
            pass
        try:
            self.writer.close()
            await self.writer.wait_closed()
        except (ConnectionError, OSError):
            pass


def _encode_ws_frame(opcode: int, payload: bytes) -> bytes:
    header = bytearray()
    header.append(0x80 | (opcode & 0x0F))
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + payload


def _is_loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


async def _answers(address: str, port: int) -> bool:
    """Whether a program on this PC already listens there. It would answer at once."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(address, port), 0.4)
    except OSError:  # includes the timeout
        return False
    writer.close()
    return True


async def _read_ws_frame(reader: asyncio.StreamReader) -> tuple[int, bytes] | None:
    try:
        hdr = await reader.readexactly(2)
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        return None

    b1, b2 = hdr[0], hdr[1]
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F

    try:
        if length == 126:
            length = struct.unpack("!H", await reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", await reader.readexactly(8))[0]

        if length > 2 * 1024 * 1024:
            return None

        mask_key = await reader.readexactly(4) if masked else b""
        data = await reader.readexactly(length) if length else b""
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        return None

    if masked and data:
        unmasked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))
        return opcode, unmasked
    return opcode, data


@dataclass
class BinaryReply:
    """A handler's answer that is not JSON, such as a picture. Phones keep it, so its address must change with it."""

    data: bytes
    content_type: str


class LocalAppServer:
    """Extensible local HTTP + WebSocket server for EifelRP modules."""

    def __init__(
        self,
        host: str,
        port: int,
        static_dir: Path,
        on_ws_connect: Callable[[WebSocketClient], Awaitable[None]] | None = None,
        on_ws_disconnect: Callable[[WebSocketClient], Awaitable[None]] | None = None,
        on_ws_message: Callable[[WebSocketClient, dict[str, Any]], Awaitable[None]] | None = None,
        guard: Guard = _this_pc_only,
    ) -> None:
        self.host = host
        self.port = port
        self.static_dir = static_dir.resolve()
        self.on_ws_connect = on_ws_connect
        self.on_ws_disconnect = on_ws_disconnect
        self.on_ws_message = on_ws_message
        self.guard = guard
        self.lan_address: str | None = None  # the address and port real phones reach, while that is open
        self.lan_port: int | None = None
        self.clients: set[WebSocketClient] = set()
        self._routes: list[tuple[str, list[str], RouteHandler]] = []
        self._server: asyncio.AbstractServer | None = None
        self._lan_server: asyncio.AbstractServer | None = None

    def add_route(self, method: str, pattern: str, handler: RouteHandler) -> None:
        """Register a route such as ('PUT', '/api/pois/{id}', handler)."""
        parts = [p for p in pattern.strip("/").split("/") if p]
        self._routes.append((method.upper(), parts, handler))

    def _match_route(self, method: str, path: str) -> tuple[RouteHandler, dict[str, str]] | None:
        req_parts = [p for p in path.strip("/").split("/") if p]
        for r_method, r_parts, handler in self._routes:
            if r_method != method or len(r_parts) != len(req_parts):
                continue
            params: dict[str, str] = {}
            matched = True
            for rp, qp in zip(r_parts, req_parts):
                if rp.startswith("{") and rp.endswith("}"):
                    params[rp[1:-1]] = qp
                elif rp != qp:
                    matched = False
                    break
            if matched:
                return handler, params
        return None

    async def start(self, fallback_ports: tuple[int, ...] = ()) -> int:
        candidates: list[int] = [int(self.port)]
        for p in fallback_ports:
            pi = int(p)
            if pi not in candidates:
                candidates.append(pi)

        last_exc: OSError | None = None
        for idx, cand in enumerate(candidates):
            try:
                self._server = await asyncio.start_server(self._handle_client, self.host, cand)
                sock = self._server.sockets[0] if self._server.sockets else None
                self.port = int(sock.getsockname()[1]) if sock is not None else cand
                return self.port
            except OSError as exc:
                last_exc = exc
                winerr = getattr(exc, "winerror", None)
                retryable = (
                    exc.errno in (errno.EACCES, errno.EADDRINUSE)
                    or winerr in (10013, 10048)
                )
                if not retryable or idx == len(candidates) - 1:
                    raise
        assert last_exc is not None
        raise last_exc

    async def open_lan(self, address: str | None, port: int = 0) -> None:
        """Also listen on this home network address. None stops that again.

        Never moves to another port: phones keep this address on their home screen.
        """
        if self._lan_server is not None:
            self._lan_server.close()
            self._lan_server = None
            self.lan_address = self.lan_port = None
            self.drop_phones()
        if address is not None:
            # Windows lets us in next to a program that has this port on all addresses, so ask first.
            if port and await _answers(address, port):
                raise OSError(errno.EADDRINUSE, "Port in use")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # and keep others from joining us
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind((address, port))
                self._lan_server = await asyncio.start_server(self._handle_lan_client, sock=sock)
            except OSError:
                sock.close()
                raise
            self.lan_address, self.lan_port = sock.getsockname()[:2]

    def drop_phones(self, phone_id: str | None = None) -> None:
        """Cut the live connection of one real phone, or of all of them."""
        for client in list(self.clients):
            if client.remote and phone_id in (None, client.phone_id):
                client.abort()
                self.clients.discard(client)

    async def stop(self) -> None:
        await self.open_lan(None)
        for client in list(self.clients):
            await client.close()
        self.clients.clear()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def broadcast_json(self, obj: Any) -> None:
        if not self.clients:
            return
        text = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
        frame = _encode_ws_frame(0x1, text.encode("utf-8"))
        skippable = isinstance(obj, dict) and obj.get("type") == "telemetry"
        for c in list(self.clients):
            c.push(frame, skippable=skippable)
            if c.closed:
                self.clients.discard(c)

    async def _handle_lan_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await self._handle_client(reader, writer, lan=True)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, lan: bool = False
    ) -> None:
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10.0)
        except (
            asyncio.TimeoutError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
            ConnectionError,
            OSError,
        ):
            writer.close()
            return

        head_text = raw_head.decode("iso-8859-1", errors="replace")
        lines = head_text.split("\r\n")
        if not lines or " " not in lines[0]:
            writer.close()
            return

        req_line = lines[0].split(" ")
        if len(req_line) < 2:
            writer.close()
            return
        method = req_line[0].upper()
        raw_target = req_line[1]

        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        try:
            parsed_url = urlsplit(raw_target)
        except ValueError:
            writer.close()
            return
        path = parsed_url.path or "/"
        query = parse_qs(parsed_url.query)
        peer = str((writer.get_extra_info("peername") or ("",))[0])
        local = str((writer.get_extra_info("sockname") or ("",))[0])
        req = HttpRequest(
            method=method,
            path=path,
            query=query,
            headers=headers,
            body=b"",
            peer=peer,
            local=local,
            remote=lan or not (_is_loopback(peer) and _is_loopback(local)),
        )

        refused = self.guard(req)
        if refused is not None:
            status, message = refused
            await self._send_response(
                writer, status, json.dumps(message).encode("utf-8"), "application/json; charset=utf-8",
                extra=req.reply_headers,
            )
            return

        # WebSocket upgrade on /ws
        if (
            method == "GET"
            and path == "/ws"
            and headers.get("upgrade", "").lower() == "websocket"
            and "sec-websocket-key" in headers
        ):
            await self._handle_websocket(reader, writer, req)
            return

        # Read HTTP request body if present
        length_text = headers.get("content-length", "0") or "0"
        content_len = int(length_text) if length_text.isascii() and length_text.isdigit() else -1
        # An unpaired phone only ever sends its short code.
        if not 0 <= content_len <= (1024 if req.remote and req.phone_id is None else MAX_BODY):
            await self._send_response(writer, 413, b'{"error":"Too much data"}', "application/json; charset=utf-8")
            return
        if content_len:
            try:
                req.body = await asyncio.wait_for(reader.readexactly(content_len), timeout=10.0)
            except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError):
                writer.close()
                return

        # Dynamic API route
        match = self._match_route(method, path)
        if match is not None:
            handler, params = match
            try:
                status, payload = await handler(req, params)
                if isinstance(payload, BinaryReply):
                    await self._send_response(
                        writer, status, payload.data, payload.content_type, cache="private, max-age=604800", extra=req.reply_headers
                    )
                    return
                body_bytes = (
                    payload
                    if isinstance(payload, (bytes, bytearray))
                    else json.dumps(payload, ensure_ascii=False).encode("utf-8")
                )
                await self._send_response(
                    writer, status, bytes(body_bytes), "application/json; charset=utf-8", extra=req.reply_headers
                )
            except ValueError as exc:
                err_bytes = json.dumps({"error": str(exc)}).encode("utf-8")
                await self._send_response(writer, 400, err_bytes, "application/json; charset=utf-8")
            except Exception as exc:  # pragma: no cover
                err_bytes = json.dumps({"error": str(exc)}).encode("utf-8")
                await self._send_response(writer, 500, err_bytes, "application/json; charset=utf-8")
            return

        # Static frontend asset serving
        if method in ("GET", "HEAD"):
            await self._serve_static(writer, path, head_only=(method == "HEAD"), extra=req.reply_headers)
            return

        await self._send_response(
            writer, 404, b'{"error":"Not found"}', "application/json; charset=utf-8"
        )

    async def _handle_websocket(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, req: HttpRequest
    ) -> None:
        accept_raw = hashlib.sha1((req.headers["sec-websocket-key"] + WS_GUID).encode("ascii")).digest()
        accept_b64 = base64.b64encode(accept_raw).decode("ascii")
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_b64}\r\n\r\n"
        )
        writer.write(handshake.encode("ascii"))
        await writer.drain()

        client = WebSocketClient(reader, writer, remote=req.remote, phone_id=req.phone_id)
        self.clients.add(client)
        try:
            if self.on_ws_connect is not None:
                await self.on_ws_connect(client)

            while not client.closed:
                frame = await _read_ws_frame(reader)
                if frame is None:
                    break
                opcode, data = frame
                if opcode == 0x8:  # Close
                    break
                elif opcode == 0x9:  # Ping
                    await client.send_pong(data)
                elif opcode == 0x1 and self.on_ws_message is not None:
                    try:
                        msg = json.loads(data.decode("utf-8"))
                        if isinstance(msg, dict):
                            await self.on_ws_message(client, msg)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        pass
        finally:
            self.clients.discard(client)
            await client.close()
            if self.on_ws_disconnect is not None:
                await self.on_ws_disconnect(client)

    async def _serve_static(
        self, writer: asyncio.StreamWriter, url_path: str, head_only: bool = False,
        extra: dict[str, str] | None = None,
    ) -> None:
        rel = "index.html" if url_path in ("/", "") else url_path.lstrip("/")
        target = (self.static_dir / rel).resolve()
        if not target.is_relative_to(self.static_dir) or not target.is_file():
            await self._send_response(writer, 404, b"Not Found", "text/plain; charset=utf-8")
            return

        ctype, _ = mimetypes.guess_type(str(target))
        ctype = EXTRA_TYPES.get(target.suffix.lower(), ctype)
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"

        data = target.read_bytes()
        await self._send_response(writer, 200, b"" if head_only else data, ctype, content_length=len(data), extra=extra)

    async def _send_response(
        self,
        writer: asyncio.StreamWriter,
        status: int,
        body: bytes,
        content_type: str,
        content_length: int | None = None,
        cache: str = "no-store",
        extra: dict[str, str] | None = None,
    ) -> None:
        reason = STATUS_TEXT.get(status, "OK")
        clen = len(body) if content_length is None else content_length
        header = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {clen}\r\n"
            f"Cache-Control: {cache}\r\n"
            "X-Content-Type-Options: nosniff\r\n"
            "X-Frame-Options: SAMEORIGIN\r\n"
            + "".join(f"{name}: {value}\r\n" for name, value in (extra or {}).items())
            + "Connection: close\r\n\r\n"
        )
        try:
            writer.write(header.encode("ascii") + body)
            await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass
