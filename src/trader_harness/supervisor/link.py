"""B6 core-link client: kernel peer, exact HELLO echo, then native application frames.

Owner document: .cache/brain-design/PLAN.md 5.3, B6 and AMENDMENT 6.
The startup owner supplies genuine RunnerHello probe facts; core must check its
pins before echoing. This module neither probes a CLI nor enables a provider.
It never spawns, retries, changes accounts, owns attestd resources or fabricates
an attestation/result. Ordinary tests prove DATA/denial; actual core uid1001
positive evidence belongs to the separate controlled Linux fixture.
"""

from __future__ import annotations

import asyncio
import math
import os
import socket
import stat
import struct
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never, Protocol, cast

from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    LINK_VERBS_TO_CORE,
    LINK_VERBS_TO_RUNNER,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    decode_frame,
    encode_frame,
    frame_length,
)

if TYPE_CHECKING:
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.clock import Clock

_CORE_UID: Final = 1001
_BRAIN_SOCKET: Final = Path("/run/trader-brain/brain.sock")
_CREDENTIALS: Final = struct.Struct("3i")
_MAX_FRAMES_PER_SECOND: Final = 10  # Primary PLAN5.3, not a provider quota/setting.
_NS_PER_SECOND: Final = 1_000_000_000
_MILLISECONDS: Final = 1000


class LinkRefusedError(RuntimeError):
    """Fixed, data-free local refusal; no raw frame or foreign exception is echoed."""


def _reject() -> Never:
    """A data-free inner refusal, never a peer/ACK checker or state mutation."""
    raise LinkRefusedError("core link unavailable")


class _PeerSocket(Protocol):
    @property
    def family(self) -> int: ...
    def fileno(self) -> int: ...
    def getpeername(self) -> object: ...
    def getsockopt(self, level: int, option: int, size: int) -> bytes: ...


def _seconds(milliseconds: int) -> float:
    if type(milliseconds) is not int or milliseconds <= 0:
        raise LinkRefusedError("trusted frame timeout unavailable")
    try:
        seconds = milliseconds / _MILLISECONDS
    except OverflowError:
        raise LinkRefusedError("invalid frame timeout") from None
    if not math.isfinite(seconds):
        raise LinkRefusedError("invalid frame timeout")
    return seconds


def _peer_stamp(
    writer: asyncio.StreamWriter,
    endpoint: Path,
) -> tuple[int, int, int, int, int]:
    raw: object = writer.get_extra_info("socket")
    option = getattr(socket, "SO_PEERCRED", None)
    if raw is None or type(option) is not int:
        raise LinkRefusedError("kernel peer credentials unavailable")
    peer = cast("_PeerSocket", raw)
    try:
        if peer.family != socket.AF_UNIX:
            raise LinkRefusedError("local UNIX core required")
        pid, uid, gid = _CREDENTIALS.unpack(
            peer.getsockopt(socket.SOL_SOCKET, option, _CREDENTIALS.size)
        )
        descriptor = os.fstat(peer.fileno())
        address = peer.getpeername()
    except (OSError, ValueError, AttributeError, TypeError, struct.error):
        raise LinkRefusedError("kernel peer credentials unavailable") from None
    # UID is the primary B6 authority. Across PID namespaces the actual kernel
    # PID may be0; do not pretend it is a host PID or weaken attest_client's rule.
    if uid != _CORE_UID or gid < 0 or not stat.S_ISSOCK(descriptor.st_mode):
        raise LinkRefusedError("authenticated core peer required")
    if address != str(endpoint):
        raise LinkRefusedError("core endpoint differs")
    return pid, uid, gid, descriptor.st_dev, descriptor.st_ino


def _check_hello_echo(data: bytes, expected: bytes) -> None:
    """Pure DATA check, never a receipt or a way to mark a client acknowledged."""
    if type(data) is not bytes or type(expected) is not bytes:
        raise LinkRefusedError("invalid hello bytes")
    decoded = decode_frame(data, accept=frozenset({LinkVerb.HELLO}))
    if type(decoded.body) is not RunnerHello or data != expected:
        raise LinkRefusedError("hello echo differs")


async def _read_frame(reader: asyncio.StreamReader, seconds: float) -> bytes:
    # Silence between whole frames is idle; HELLO retains connect's outer deadline.
    first = await reader.read(1)
    if not first:
        raise asyncio.IncompleteReadError(first, FRAME_HEADER_BYTES)
    # One remaining-prefix/body deadline, never reset after the first byte.
    async with asyncio.timeout(seconds):
        try:
            header = first + await reader.readexactly(FRAME_HEADER_BYTES - 1)
        except asyncio.IncompleteReadError as exc:
            raise asyncio.IncompleteReadError(first + exc.partial, FRAME_HEADER_BYTES) from None
        size = frame_length(header)  # Native512KiB bound before allocation/read.
        return header + await reader.readexactly(size)


async def _close_writer(writer: asyncio.StreamWriter, seconds: float) -> None:
    closed = False
    try:
        writer.close()
        async with asyncio.timeout(seconds):
            await writer.wait_closed()
        closed = True
    except (OSError, RuntimeError, TimeoutError):
        pass
    finally:
        if not closed:
            writer.transport.abort()


class _FrameRate:
    """Shared runner rolling10frames/second; no wait/retry/provider budget."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._times: deque[int] = deque()
        self._last: int | None = None

    def take(self) -> None:
        now = self._clock.monotonic_ns()
        if type(now) is not int or (self._last is not None and now < self._last):
            raise LinkRefusedError("invalid monotonic reading")
        self._last = now
        while self._times and now - self._times[0] >= _NS_PER_SECOND:
            self._times.popleft()
        if len(self._times) >= _MAX_FRAMES_PER_SECOND:
            raise LinkRefusedError("link frame rate exceeded")
        self._times.append(now)


class BrainLinkClient:
    """One authenticated connection, with no injectable peer/ACK/transport authority.

    Endpoint is explicit only to allow controlled UNIX fixtures. Core uid1001 is
    immutable. The clock and positive frame timeout come from trusted composition;
    no new default timeout is guessed. A closed/failed instance never reconnects.
    """

    def __init__(
        self,
        hello: RunnerHello,
        clock: Clock,
        *,
        frame_timeout_ms: int | None = None,
        endpoint: Path | None = None,
    ) -> None:
        if type(hello) is not RunnerHello:
            raise LinkRefusedError("native hello required")
        if endpoint is not None and not isinstance(endpoint, Path):
            raise LinkRefusedError("UNIX endpoint path required")
        selected = _BRAIN_SOCKET if endpoint is None else endpoint
        if not selected.is_absolute():
            raise LinkRefusedError("absolute UNIX endpoint required")
        self._endpoint = Path(selected)
        try:
            native = RunnerHello(
                provider_id=hello.provider_id,
                cli_version=hello.cli_version,
                tree_sha256=hello.tree_sha256,
                start_nonce=hello.start_nonce,
            )
        except (ValueError, TypeError):
            raise LinkRefusedError("invalid native hello") from None
        self._hello = encode_frame(LinkFrame(LinkVerb.HELLO, native))
        self._provider: ProviderId = native.provider_id
        self._seconds = None if frame_timeout_ms is None else _seconds(frame_timeout_ms)
        self._attempted = False
        self._closed = False
        self._acknowledged = False
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._peer: tuple[int, int, int, int, int] | None = None
        self._read_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._incoming = _FrameRate(clock)
        self._outgoing = self._incoming

    @property
    def acknowledged(self) -> bool:
        """Local observation only; no caller may supply/set an ACK flag."""
        return self._acknowledged and not self._closed

    def _timeout(self) -> float:
        seconds = self._seconds
        if seconds is None:
            raise LinkRefusedError("trusted frame timeout unavailable")
        return seconds

    def _channel(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        reader, writer, peer = self._reader, self._writer, self._peer
        if not self.acknowledged or reader is None or writer is None or peer is None:
            raise LinkRefusedError("hello not acknowledged")
        if writer.is_closing() or _peer_stamp(writer, self._endpoint) != peer:
            raise LinkRefusedError("core connection changed")
        return reader, writer

    def _is_current(self, writer: asyncio.StreamWriter) -> bool:
        # Awaiting IO may permit aclose; retain both guards without assuming a
        # pre-await False field remains False (the type checker cannot model it).
        return not self._closed and self._writer is writer

    async def connect(self) -> None:
        if self._attempted or self._closed:
            raise LinkRefusedError("core link already used")
        self._attempted = True
        seconds = self._timeout()
        try:
            async with asyncio.timeout(seconds):
                reader, writer = await asyncio.open_unix_connection(str(self._endpoint))
                if (
                    type(reader) is not asyncio.StreamReader
                    or type(writer) is not asyncio.StreamWriter
                ):
                    _reject()
                self._reader, self._writer = reader, writer
                peer = _peer_stamp(writer, self._endpoint)  # Before any HELLO bytes.
                self._outgoing.take()
                writer.write(self._hello)
                await writer.drain()
                raw = await _read_frame(reader, seconds)
                _check_hello_echo(raw, self._hello)
                self._incoming.take()
                if _peer_stamp(writer, self._endpoint) != peer:
                    _reject()
                if not self._is_current(writer):
                    _reject()
                self._peer = peer
                self._acknowledged = True
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - untrusted wire/IO faults leave no raw payload/exception text
            raise LinkRefusedError("core link unavailable") from None
        finally:
            if not self.acknowledged:
                await self.aclose()

    async def receive(self) -> LinkFrame:
        # Refuse before acquiring a lock; never queue a pre-ACK call.
        if not self.acknowledged:
            raise LinkRefusedError("hello not acknowledged")
        try:
            async with self._read_lock:
                reader, writer = self._channel()
                peer = self._peer
                raw = await _read_frame(reader, self._timeout())
                frame = decode_frame(raw, accept=LINK_VERBS_TO_RUNNER)
                self._incoming.take()
                if _peer_stamp(writer, self._endpoint) != peer:
                    _reject()
                return frame
        except asyncio.CancelledError:
            await self.aclose()
            raise
        except Exception:  # noqa: BLE001 - no raw application frame is echoed/logged
            await self.aclose()
            raise LinkRefusedError("core receive unavailable") from None

    async def send(self, frame: LinkFrame) -> None:
        if not self.acknowledged:
            raise LinkRefusedError("hello not acknowledged")
        try:
            async with self._write_lock:
                _reader, writer = self._channel()
                if type(frame) is not LinkFrame:
                    _reject()
                frame.__post_init__()
                if frame.verb not in LINK_VERBS_TO_CORE or frame.verb is LinkVerb.HELLO:
                    _reject()
                provider: object = getattr(frame.body, "provider_id", None)
                if provider is not self._provider:
                    _reject()
                payload = encode_frame(frame)
                self._outgoing.take()
                peer = self._peer
                async with asyncio.timeout(self._timeout()):
                    writer.write(payload)
                    await writer.drain()
                if _peer_stamp(writer, self._endpoint) != peer:
                    _reject()
        except asyncio.CancelledError:
            await self.aclose()
            raise
        except Exception:  # noqa: BLE001 - fixed data-free refusal, never retry the frame
            await self.aclose()
            raise LinkRefusedError("core send unavailable") from None

    async def aclose(self) -> None:
        self._closed = True
        self._attempted = True
        self._acknowledged = False
        writer, self._writer = self._writer, None
        self._reader = None
        self._peer = None
        if writer is not None:
            await _close_writer(writer, self._timeout())
