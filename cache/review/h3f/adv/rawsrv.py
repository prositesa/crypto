"""A raw asyncio loopback server for hostile upgrade/frame scripts (scratch; 127.0.0.1 only)."""

import asyncio
import base64
import hashlib
from collections.abc import Awaitable, Callable

WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter, bytes], Awaitable[None]]


def accept_value(request: bytes) -> bytes:
    key = next(
        line.split(b":", 1)[1].strip()
        for line in request.split(b"\r\n")
        if line.lower().startswith(b"sec-websocket-key")
    )
    return base64.b64encode(hashlib.sha1(key + WS_GUID).digest())  # noqa: S324


def upgrade_answer(request: bytes, extra: bytes = b"") -> bytes:
    return (
        b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
        b"Sec-WebSocket-Accept: " + accept_value(request) + b"\r\n" + extra + b"\r\n"
    )


class RawServer:
    def __init__(self, handler: Handler) -> None:
        self._handler = handler
        self.port = 0
        self.connections = 0
        self.ended = 0
        self.requests: list[bytes] = []
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.writers: list[asyncio.StreamWriter] = []

    @property
    def origin(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self.writers.append(writer)
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            self.requests.append(request)
            await self._handler(reader, writer, request)
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            pass
        finally:
            self.ended += 1
            writer.transport.abort()

    async def stop(self) -> None:
        for writer in self.writers:
            writer.transport.abort()
        if self._server is not None:
            self._server.close()
            async with asyncio.timeout(5):
                await self._server.wait_closed()


async def read_until_eof(reader: asyncio.StreamReader, guard_s: float = 120.0) -> bool:
    """Read and ignore until the client ends the connection; True if it did within the guard."""
    try:
        async with asyncio.timeout(guard_s):
            while await reader.read(65536):
                pass
        return True
    except TimeoutError:
        return False
