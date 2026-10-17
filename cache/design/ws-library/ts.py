"""ts: a fault-injecting in-process WebSocket test server kit built on websockets.asyncio.server.serve.

Scratch code for the design investigation; the engineer can lift the ideas.
"""
import asyncio
import socket
import struct
from http import HTTPStatus

from websockets.asyncio.server import ServerConnection, serve
from websockets.frames import PONG

OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


def raw_frame(opcode: int, payload: bytes = b"", *, fin: bool = True, rsv: int = 0, mask: bool = False,
              length_override: int | None = None) -> bytes:
    """Hand-built frame bytes (server->client frames are unmasked on a correct wire)."""
    b0 = (0x80 if fin else 0) | (rsv << 4) | opcode
    n = len(payload) if length_override is None else length_override
    m = 0x80 if mask else 0
    if n < 126:
        header = bytes([b0, m | n])
    elif n < 65536:
        header = bytes([b0, m | 126]) + n.to_bytes(2, "big")
    else:
        header = bytes([b0, m | 127]) + n.to_bytes(8, "big")
    if mask:
        key = b"\x01\x02\x03\x04"
        header += key
        payload = bytes(c ^ key[i % 4] for i, c in enumerate(payload))
    return header + payload


def send_raw(ws: ServerConnection, data: bytes) -> None:
    """Write bytes straight to the socket, bypassing the Sans-I/O layer (for malformed frames)."""
    ws.transport.write(data)


def reset_connection(ws: ServerConnection) -> None:
    """Abortive close: SO_LINGER(1, 0) then abort -> the peer sees a TCP RST (WinError 10054 on Windows)."""
    sock = ws.transport.get_extra_info("socket")
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
    ws.transport.abort()


def fin_without_close_frame(ws: ServerConnection) -> None:
    """Orderly TCP FIN (or TLS close_notify) with no WebSocket Close frame."""
    ws.transport.close()


def stop_answering_pings(ws: ServerConnection) -> None:
    """Instance-level override: the server keeps reading and sending data but drops its automatic PONG replies."""
    original = ws.protocol.send_frame

    def send_frame(frame):
        if frame.opcode is PONG:
            return
        original(frame)

    ws.protocol.send_frame = send_frame  # type: ignore[method-assign]


def refuse_with(status: int, body: str = "no\n", **headers: str):
    """process_request hook that refuses the upgrade with an HTTP status (403, 418, 429, 301 ...)."""

    def process_request(connection, request):
        response = connection.respond(HTTPStatus(status), body)
        for k, v in headers.items():
            response.headers[k.replace("_", "-")] = v
        return response

    return process_request


def delay_handshake(seconds: float):
    async def process_request(connection, request):
        await asyncio.sleep(seconds)
        return None

    return process_request


async def start(handler, *, ssl=None, process_request=None, compression=None, ping_interval=None, max_size=2**20, **kw):
    server = await serve(handler, "127.0.0.1", 0, ssl=ssl, process_request=process_request, compression=compression,
                         ping_interval=ping_interval, max_size=max_size, **kw)
    return server, server.sockets[0].getsockname()[1]
