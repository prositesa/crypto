"""H3 hostile kit: a raw asyncio TCP server that speaks (or abuses) WebSocket by hand, plus probes.

Independent of websockets.server and of the project's ScriptedWsServer. Loopback only.
Run scripts as:  python -I -X utf8 script.py   with PYTHONPATH=<work>/src:<adv>
"""

import asyncio
import base64
import gc
import hashlib
import os
import socket
import struct
import sys
import time
import tracemalloc
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from trader.adapters.base.transport import StreamSettings
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.stream_seam import (
    ControlMethod,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamRoute,
    StreamTarget,
)

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
LOOP = "127.0.0.1"


def frame(opcode: int, payload: bytes = b"", *, fin: bool = True, rsv: int = 0) -> bytes:
    first = (0x80 if fin else 0) | (rsv << 4) | opcode
    n = len(payload)
    if n < 126:
        head = bytes([first, n])
    elif n < 65536:
        head = bytes([first, 126]) + n.to_bytes(2, "big")
    else:
        head = bytes([first, 127]) + n.to_bytes(8, "big")
    return head + payload


def header_only(opcode: int, length: int, *, fin: bool = True, rsv: int = 0) -> bytes:
    first = (0x80 if fin else 0) | (rsv << 4) | opcode
    if length < 126:
        return bytes([first, length])
    if length < 65536:
        return bytes([first, 126]) + length.to_bytes(2, "big")
    return bytes([first, 127]) + length.to_bytes(8, "big")


async def read_request(reader: asyncio.StreamReader) -> dict[str, str]:
    raw = await reader.readuntil(b"\r\n\r\n")
    lines = raw.decode("latin-1").split("\r\n")
    headers = {"_request": lines[0]}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return headers


def accept_response(headers: dict[str, str], *, deflate: bool = False, extra: str = "") -> bytes:
    key = headers["sec-websocket-key"].encode()
    accept = base64.b64encode(hashlib.sha1(key + GUID).digest()).decode()
    ext = "Sec-WebSocket-Extensions: permessage-deflate; server_no_context_takeover\r\n" if deflate else ""
    return (
        "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept}\r\n{ext}{extra}\r\n"
    ).encode()


@dataclass
class Observed:
    """What the server side saw of one connection."""

    accepted_at: float = 0.0
    eof_at: float | None = None
    reset_at: float | None = None
    bytes_in: int = 0
    request: dict[str, str] = field(default_factory=dict)
    done: asyncio.Event = field(default_factory=asyncio.Event)


Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter, Observed], Awaitable[None]]


class Raw:
    """A raw server; `handler` decides everything. Records connection ends."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.server: asyncio.Server | None = None
        self.port = 0
        self.seen: list[Observed] = []
        self._tasks: set[asyncio.Task[None]] = set()
        self.writers: list[asyncio.StreamWriter] = []

    @property
    def origin(self) -> str:
        return f"ws://{LOOP}:{self.port}"

    async def start(self) -> "Raw":
        self.server = await asyncio.start_server(self._on, LOOP, 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def _on(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        obs = Observed(accepted_at=time.monotonic())
        self.seen.append(obs)
        self.writers.append(writer)
        task = asyncio.current_task()
        assert task is not None
        self._tasks.add(task)
        try:
            await self.handler(reader, writer, obs)
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            obs.done.set()
            with_suppress(writer.close)
            self._tasks.discard(task)

    async def stop(self) -> None:
        assert self.server is not None
        self.server.close()
        for w in self.writers:
            with_suppress(w.close)
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        with_suppress_async = self.server.wait_closed()
        try:
            await asyncio.wait_for(with_suppress_async, 5)
        except TimeoutError:
            pass


def with_suppress(fn: Callable[[], object]) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001
        pass


async def watch_eof(reader: asyncio.StreamReader, obs: Observed) -> None:
    """Read until the client ends the connection; stamp when."""
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                obs.eof_at = time.monotonic()
                return
            obs.bytes_in += len(data)
    except (ConnectionResetError, OSError):
        obs.reset_at = time.monotonic()


def settings_for(origin: str, **kw: object) -> StreamSettings:
    return StreamSettings.model_validate(
        {"allowed_origins": frozenset({origin}), "allow_plaintext_loopback": True, **kw}
    )


def target(origin: str, route: StreamRoute = StreamRoute.PUBLIC) -> StreamTarget:
    return StreamTarget(origin, route)


def sub(name: str, request_id: int = 1) -> StreamControl:
    return StreamControl(ControlMethod.SUBSCRIBE, (name,), request_id)


class Ticker:
    """Measures the worst event-loop stall (ms) with a 5 ms ticker."""

    def __init__(self, period: float = 0.005) -> None:
        self.period = period
        self.worst = 0.0
        self.count = 0
        self._task: asyncio.Task[None] | None = None

    async def _run(self) -> None:
        last = time.perf_counter()
        while True:
            await asyncio.sleep(self.period)
            now = time.perf_counter()
            gap = now - last - self.period
            self.worst = max(self.worst, gap)
            self.count += 1
            last = now

    def start(self) -> None:
        self._task = asyncio.ensure_future(self._run())

    async def stop(self) -> float:
        assert self._task is not None
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        return self.worst * 1000


def deflate_raw(data: bytes) -> bytes:
    c = zlib.compressobj(wbits=-15)
    out = c.compress(data) + c.flush(zlib.Z_SYNC_FLUSH)
    return out[:-4]  # strip the 00 00 ff ff tail as RFC 7692 requires


def run(main: Awaitable[object], *, selector: bool = False) -> object:
    async def wrapper() -> object:
        return await main

    if selector:
        return asyncio.run(wrapper(), loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(wrapper())


def fd_count() -> int:
    """Open handle count of this process (Windows)."""
    import ctypes
    from ctypes import wintypes

    h = ctypes.windll.kernel32.GetCurrentProcess()
    n = wintypes.DWORD()
    ctypes.windll.kernel32.GetProcessHandleCount(h, ctypes.byref(n))
    return int(n.value)


def rss_mb() -> float:
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    h = ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
    return pmc.WorkingSetSize / (1024 * 1024)
