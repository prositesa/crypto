"""B13/AMENDMENT 6: bounded Grok DOC-event observation inside SAFE_BOX.

Owner document: .cache/brain-design/PLAN.md B13 and AMENDMENT 6.
Only documented top-level tool_call/tool_call_update discriminators are watched.
This is neither a version-pinned CLI parser nor an attestation/S09 implementation.
The trusted pipe owner supplies framing and limits and enforces its outer deadline.
The read FD is transferred here. The connected IMAGE control socket is borrowed:
clean stdout EOF leaves it open; a latched refusal/cancellation requests EOF once.
No answer, arguments, raw output, clock, child spawning or reaping lives here.
"""

import asyncio
import fcntl
import json
import os
import socket
import stat
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Never

_JSON_SPACE: Final = b" \t\r\n"
_TOOL_TYPES: Final = frozenset({"tool_call", "tool_call_update"})


class Framing(StrEnum):
    """An explicit owner choice, never inferred from untrusted output."""

    OBJECT = "object"
    JSON_LINES = "json_lines"


class StopReason(StrEnum):
    """No-tool EOF is an observation, never approval or an attestation."""

    NO_TOOL_OBSERVED = "no_tool_observed"
    TOOL_EVENT = "tool_event"
    INVALID_OUTPUT = "invalid_output"
    OUTPUT_LIMIT = "output_limit"
    IO_FAILURE = "io_failure"


@dataclass(frozen=True, slots=True)
class WatchLimits:
    """All resource values are passed by the existing trusted owner."""

    max_stdout_bytes: int
    max_frame_bytes: int
    max_json_depth: int
    read_chunk_bytes: int

    def __post_init__(self) -> None:
        for value in (
            self.max_stdout_bytes,
            self.max_frame_bytes,
            self.max_json_depth,
            self.read_chunk_bytes,
        ):
            if type(value) is not int or value <= 0:
                raise ValueError("invalid watch limits")


@dataclass(frozen=True, slots=True)
class Observation:
    """Safe counts and a local reason; it carries no raw output or authority."""

    reason: StopReason
    bytes_read: int
    records: int


@dataclass(frozen=True, slots=True)
class PipeObservation:
    """EOF request is local bookkeeping, not proof of peer termination."""

    observation: Observation
    control_eof_requested: bool
    control_close_failed: bool
    stdout_close_failed: bool


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _nonfinite(value: str) -> Never:
    del value
    raise ValueError("nonfinite JSON number")


class GrokToolWatch:
    """Linear framing with bounded buffering and a permanent refusal latch."""

    def __init__(self, framing: Framing, limits: WatchLimits) -> None:
        if type(framing) is not Framing or type(limits) is not WatchLimits:
            raise ValueError("invalid watch configuration")
        self._framing = framing
        self._limits = limits
        self._buffer = bytearray()
        self._closers: list[int] = []
        self._quoted = False
        self._escaped = False
        self._after_record = False
        self._line_break = False
        self._bytes_read = 0
        self._records = 0
        self._terminal: Observation | None = None

    @property
    def remaining_bytes(self) -> int:
        """Permit the consumer to read only the remaining budget plus one."""
        return max(0, self._limits.max_stdout_bytes - self._bytes_read)

    def _stop(self, reason: StopReason) -> Observation:
        if self._terminal is None:
            self._terminal = Observation(reason, self._bytes_read, self._records)
            self._buffer.clear()
            self._closers.clear()
        return self._terminal

    def io_failure(self) -> Observation:
        """Used only after an actual owned read/descriptor failure."""
        return self._stop(StopReason.IO_FAILURE)

    def feed(self, data: bytes) -> Observation | None:
        """Consume actual bytes; once stopped, later bytes cannot clear a breach."""
        if self._terminal is not None:
            return self._terminal
        if type(data) is not bytes:
            return self._stop(StopReason.INVALID_OUTPUT)
        self._bytes_read += len(data)
        if self._bytes_read > self._limits.max_stdout_bytes:
            return self._stop(StopReason.OUTPUT_LIMIT)
        for value in data:
            if not self._buffer:
                result = self._begin(value)
            else:
                result = self._inside(value)
            if result is not None:
                return result
        return None

    def _begin(self, value: int) -> Observation | None:
        if value in _JSON_SPACE:
            if value == ord("\n"):
                self._line_break = True
            return None
        if self._after_record and (
            self._framing is Framing.OBJECT or not self._line_break
        ):
            return self._stop(StopReason.INVALID_OUTPUT)
        if value != ord("{"):
            return self._stop(StopReason.INVALID_OUTPUT)
        self._buffer.append(value)
        self._closers.append(ord("}"))
        self._after_record = False
        self._line_break = False
        return None

    def _inside(self, value: int) -> Observation | None:
        self._buffer.append(value)
        if len(self._buffer) > self._limits.max_frame_bytes:
            return self._stop(StopReason.OUTPUT_LIMIT)
        if self._quoted:
            self._string_byte(value)
            return None
        if value == ord('"'):
            self._quoted = True
        elif value in (ord("{"), ord("[")):
            self._closers.append(ord("}") if value == ord("{") else ord("]"))
            if len(self._closers) > self._limits.max_json_depth:
                return self._stop(StopReason.INVALID_OUTPUT)
        elif value in (ord("}"), ord("]")):
            if not self._closers or self._closers.pop() != value:
                return self._stop(StopReason.INVALID_OUTPUT)
            if not self._closers:
                return self._record()
        return None

    def _string_byte(self, value: int) -> None:
        if self._escaped:
            self._escaped = False
        elif value == ord("\\"):
            self._escaped = True
        elif value == ord('"'):
            self._quoted = False

    def _record(self) -> Observation | None:
        try:
            value: object = json.loads(
                self._buffer.decode("utf-8", errors="strict"),
                object_pairs_hook=_unique_object,
                parse_constant=_nonfinite,
            )
        except (UnicodeError, ValueError, RecursionError):
            return self._stop(StopReason.INVALID_OUTPUT)
        self._buffer.clear()
        if not isinstance(value, dict):
            return self._stop(StopReason.INVALID_OUTPUT)
        kind: object = value.get("type")
        if "type" in value and not isinstance(kind, str):
            return self._stop(StopReason.INVALID_OUTPUT)
        self._records += 1
        if kind in _TOOL_TYPES:
            return self._stop(StopReason.TOOL_EVENT)
        self._after_record = True
        return None

    def finish(self) -> Observation:
        """Actual EOF is clean only after at least one complete strict object."""
        if self._terminal is not None:
            return self._terminal
        if self._buffer or not self._records:
            return self._stop(StopReason.INVALID_OUTPUT)
        return self._stop(StopReason.NO_TOOL_OBSERVED)


def _validate_pipe(read_fd: int) -> None:
    if type(read_fd) is not int or read_fd < 0:
        raise ValueError("invalid owned stdout descriptor")
    if not stat.S_ISFIFO(os.fstat(read_fd).st_mode):
        raise ValueError("owned stdout is not a pipe")
    mode = fcntl.fcntl(read_fd, fcntl.F_GETFL) & os.O_ACCMODE
    if mode != os.O_RDONLY:
        raise ValueError("owned stdout is not a read pipe")


def _validate_control(control: socket.socket) -> None:
    if type(control) is not socket.socket or control.family != socket.AF_UNIX:
        raise ValueError("invalid held IMAGE control")
    if control.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM:
        raise ValueError("invalid held IMAGE control type")
    control.getpeername()


async def _read_pipe(read_fd: int, maximum: int) -> bytes:
    loop = asyncio.get_running_loop()
    received: asyncio.Future[bytes] = loop.create_future()

    def ready() -> None:
        if received.done():
            return
        try:
            data = os.read(read_fd, maximum)
        except BlockingIOError:
            return
        except OSError:
            received.set_exception(OSError("owned stdout read failed"))
        else:
            received.set_result(data)

    loop.add_reader(read_fd, ready)
    try:
        return await received
    finally:
        loop.remove_reader(read_fd)


def _request_eof(control: socket.socket) -> bool:
    try:
        control.shutdown(socket.SHUT_RDWR)
    except OSError:
        # A disconnected peer already has EOF; close still releases our endpoint.
        pass
    try:
        control.close()
    except OSError:
        return True
    return False


async def watch_owned_pipe(
    read_fd: int,
    control: socket.socket,
    *,
    framing: Framing,
    limits: WatchLimits,
) -> PipeObservation:
    """Observe a transferred real pipe and cancel through one existing connection.

    Awaiting the read is cancellable; no local clock or guessed deadline is used.
    Cancellation/invalid configuration also releases the owned pipe and requests
    control EOF. A clean no-tool EOF leaves the borrowed control with its owner.
    This function does not establish the control peer's identity or an IMAGE pin.
    """
    if type(read_fd) is not int or read_fd < 0 or type(control) is not socket.socket:
        raise ValueError("invalid transferred descriptors")
    observation: Observation | None = None
    eof_requested = False
    control_failed = False
    stdout_failed = False
    try:
        _validate_control(control)
        _validate_pipe(read_fd)
        watcher = GrokToolWatch(framing, limits)
        os.set_blocking(read_fd, False)
        while observation is None:
            maximum = min(limits.read_chunk_bytes, watcher.remaining_bytes + 1)
            try:
                data = await _read_pipe(read_fd, maximum)
            except OSError:
                observation = watcher.io_failure()
            else:
                observation = watcher.feed(data) if data else watcher.finish()
                del data
    finally:
        if observation is None or observation.reason is not StopReason.NO_TOOL_OBSERVED:
            eof_requested = True
            control_failed = _request_eof(control)
        try:
            os.close(read_fd)
        except OSError:
            stdout_failed = True
    return PipeObservation(observation, eof_requested, control_failed, stdout_failed)