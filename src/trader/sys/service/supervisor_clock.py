"""One fixed read of the original launch parent's confirmed UTC-nanosecond floor.

The caller owns the Clock and absolute deadline. This leaf chooses no H value,
does not read clock.mark/configuration, and returns telemetry, never readiness.
"""

from __future__ import annotations

import array
import asyncio
import json
import os
import select
import socket
import stat
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from trader_domain.clock import Clock

_RUN = Path("/run/trader-vps-clock")
_SOCKET = "clock.sock"
_SUPERVISOR_UID = 0  # Current IMAGE run_services requires native Root.
_CORE_GID = 1001
_DIRECTORY_MODE = 0o750
_SOCKET_MODE = 0o660
_REPLY_MAX = 65536  # Existing L9 bounded read transport.
_PEER = struct.Struct("3i")
_REQUEST = b'{"verb":"clock.floor"}\n'
type MarkState = Literal["OK", "REFUSED", "UNWRITTEN", "UNAVAILABLE"]


class SupervisorClockUnavailableError(RuntimeError):
    """No complete current-parent observation; never a numeric fallback."""


@dataclass(frozen=True, slots=True)
class SupervisorClockFloor:
    clock_mark: MarkState
    floor_utc_ns: int | None
    sampled_mono_ns: int


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate clock field")
        value[key] = item
    return value


def _decode(raw: bytes, now: int) -> SupervisorClockFloor:
    if not raw.endswith(b"\n"):
        raise ValueError("incomplete clock frame")
    value: object = json.loads(raw, object_pairs_hook=_pairs)
    if type(value) is not dict or set(value) != {
        "schema",
        "ts_mono_ns",
        "clock_mark",
        "clock_floor_utc_ns",
    }:
        raise ValueError("closed clock frame required")
    schema, stamp, status, floor = (
        value[key] for key in ("schema", "ts_mono_ns", "clock_mark", "clock_floor_utc_ns")
    )
    if type(schema) is not int or schema != 1 or type(stamp) is not int or not 0 <= stamp <= now:
        raise ValueError("clock observation refused")
    if type(status) is not str or status not in {"OK", "REFUSED", "UNWRITTEN", "UNAVAILABLE"}:
        raise ValueError("clock status refused")
    if floor is not None and (type(floor) is not int or floor < 0 or status != "OK"):
        raise ValueError("confirmed clock floor refused")
    return SupervisorClockFloor(cast("MarkState", status), floor, stamp)


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink


class _Endpoint:
    def __init__(self) -> None:
        self.held: list[tuple[int, Path, tuple[int, ...]]] = []
        self.opened: list[int] = []
        self.socket_identity: tuple[int, ...] | None = None

    def open(self) -> None:
        parent = -1
        for path in (_RUN.parent, _RUN):
            descriptor = os.open(
                str(path) if parent < 0 else path.name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=None if parent < 0 else parent,
            )
            self.opened.append(descriptor)
            info = os.fstat(descriptor)
            self.held.append((descriptor, path, _identity(info)))
            if info.st_uid != _SUPERVISOR_UID or info.st_mode & 0o022:
                raise ValueError("clock parent ownership refused")
            parent = descriptor
        info = os.fstat(parent)
        if (info.st_gid, stat.S_IMODE(info.st_mode)) != (_CORE_GID, _DIRECTORY_MODE):
            raise ValueError("clock parent role refused")
        info = os.stat(_SOCKET, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISSOCK(info.st_mode) or (
            info.st_uid,
            info.st_gid,
            stat.S_IMODE(info.st_mode),
            info.st_nlink,
        ) != (_SUPERVISOR_UID, _CORE_GID, _SOCKET_MODE, 1):
            raise ValueError("clock endpoint ownership refused")
        self.socket_identity = _identity(info)
        self.check()

    def check(self) -> None:
        for descriptor, path, expected in self.held:
            if _identity(os.fstat(descriptor)) != expected or _identity(path.lstat()) != expected:
                raise ValueError("clock parent changed")
        if (
            not self.held
            or _identity(os.stat(_SOCKET, dir_fd=self.held[-1][0], follow_symlinks=False))
            != self.socket_identity
        ):
            raise ValueError("clock endpoint changed")

    def close(self) -> None:
        failures: list[Exception] = []
        opened, self.opened = self.opened, []
        self.held = []
        for descriptor in reversed(opened):
            try:
                os.close(descriptor)
            except OSError as error:
                failures.append(error)
        if failures:
            raise ExceptionGroup("clock directory cleanup failed", failures)


def _retire_ancillary(ancillary: list[tuple[int, int, bytes]], flags: int) -> None:
    received: list[int] = []
    for level, kind, raw in ancillary:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            descriptors = array.array("i")
            descriptors.frombytes(raw[: len(raw) - len(raw) % descriptors.itemsize])
            received.extend(descriptors)
    failures: list[Exception] = []
    for descriptor in received:
        try:
            os.close(descriptor)
        except OSError as error:
            failures.append(error)
    if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        failure = ValueError("clock ancillary refused")
        if failures:
            raise ExceptionGroup(
                "unexpected clock descriptors cleanup failed", [failure, *failures]
            )
        raise failure


class NativeSupervisorClock:
    """Read once at a time from this Core's actual live launch parent, not PID1."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._reading = False

    def _remaining(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(deadline_ns) is not int or type(now) is not int or now < 0 or deadline_ns <= now:
            raise TimeoutError("original clock read deadline expired")
        return (deadline_ns - now) / 1_000_000_000

    @staticmethod
    def _parent(pid: int, descriptor: int) -> None:
        if os.getppid() != pid or select.select([descriptor], [], [], 0)[0]:
            raise ValueError("original clock parent retired")

    @staticmethod
    def _peer(connection: socket.socket, pid: int) -> None:
        peer_pid, uid, _gid = _PEER.unpack(
            connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
        )
        if (
            peer_pid != pid
            or uid != _SUPERVISOR_UID
            or connection.getpeername() != str(_RUN / _SOCKET)
        ):
            raise ValueError("clock parent peer refused")

    async def _readable(self, connection: socket.socket, parent: int, deadline_ns: int) -> None:
        loop = asyncio.get_running_loop()
        ready: asyncio.Future[None] = loop.create_future()

        def wake() -> None:
            if not ready.done():
                ready.set_result(None)

        registered: list[int] = []
        try:
            for descriptor in (connection.fileno(), parent):
                loop.add_reader(descriptor, wake)
                registered.append(descriptor)
            async with asyncio.timeout(self._remaining(deadline_ns)):
                await ready
        finally:
            for descriptor in registered:
                loop.remove_reader(descriptor)

    async def _reply(
        self,
        connection: socket.socket,
        endpoint: _Endpoint,
        pid: int,
        parent: int,
        deadline_ns: int,
    ) -> bytes:
        reply = bytearray()
        while True:
            self._remaining(deadline_ns)
            self._parent(pid, parent)
            endpoint.check()
            self._peer(connection, pid)
            try:
                data, ancillary, flags, _address = connection.recvmsg(
                    _REPLY_MAX + 1 - len(reply), socket.CMSG_SPACE(1024), socket.MSG_CMSG_CLOEXEC
                )
            except BlockingIOError:
                await self._readable(connection, parent, deadline_ns)
                continue
            _retire_ancillary(ancillary, flags)
            reply.extend(data)
            if len(reply) > _REPLY_MAX:
                raise ValueError("clock reply too large")
            if not data:
                self._remaining(deadline_ns)
                self._parent(pid, parent)
                endpoint.check()
                self._peer(connection, pid)
                return bytes(reply)

    async def read(self, *, deadline_ns: int) -> SupervisorClockFloor:  # noqa: PLR0915 -- One parent/endpoint/socket custody with independent cleanup.
        """Consume only the caller's existing absolute deadline and original Clock."""
        self._remaining(deadline_ns)
        if self._reading:
            raise SupervisorClockUnavailableError("SUPERVISOR_CLOCK_READ_ALREADY_OWNED")
        self._reading = True
        parent = -1
        endpoint = _Endpoint()
        connection: socket.socket | None = None
        primary: BaseException | None = None
        try:
            started = self._clock.monotonic_ns()
            pid = os.getppid()
            parent = os.pidfd_open(pid, 0)
            self._parent(pid, parent)
            endpoint.open()
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
            connection.setblocking(False)  # noqa: FBT003 -- One event-loop-owned socket.
            loop = asyncio.get_running_loop()
            async with asyncio.timeout(self._remaining(deadline_ns)):
                await loop.sock_connect(connection, str(_RUN / _SOCKET))
                self._parent(pid, parent)
                endpoint.check()
                self._peer(connection, pid)
                await loop.sock_sendall(connection, _REQUEST)
                connection.shutdown(socket.SHUT_WR)
                raw = await self._reply(connection, endpoint, pid, parent, deadline_ns)
                self._remaining(deadline_ns)
                result = _decode(raw, self._clock.monotonic_ns())
                if result.sampled_mono_ns < started:
                    raise ValueError("clock report predates this original read")  # noqa: TRY301 -- Preserve the original custody cleanup.
                self._parent(pid, parent)
                endpoint.check()
                self._peer(connection, pid)
                self._remaining(deadline_ns)
                return result
        except BaseException as error:
            primary = error
            if isinstance(error, (OSError, ValueError, TimeoutError)):
                raise SupervisorClockUnavailableError("SUPERVISOR_CLOCK_UNAVAILABLE") from error
            raise
        finally:
            failures: list[BaseException] = []
            if connection is not None:
                try:
                    connection.close()
                except OSError as error:
                    failures.append(error)
            try:
                endpoint.close()
            except (OSError, ExceptionGroup) as error:
                failures.append(error)
            if parent >= 0:
                try:
                    os.close(parent)
                except OSError as error:
                    failures.append(error)
            self._reading = False
            if failures:
                if primary is not None:
                    failures.insert(0, primary)
                raise BaseExceptionGroup("clock read and cleanup failures", failures)
