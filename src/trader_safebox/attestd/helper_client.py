"""SafeBox's independent IMAGE v1 transport; no IMAGE/product imports or trust flags.

Only the fixed root-owned helper endpoint is used. SO_PEERCRED uid0 is checked
BEFORE any request byte is sent. R/three directional pipes and P/one actual PTY
master are validated independently here. EOF never substitutes for the bounded
versioned cleanup receipt. Unknown/failed cleanup latches this client HELD.
"""

from __future__ import annotations

import asyncio
import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import socket
import stat
import struct
import sys
from contextlib import suppress
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from trader_safebox.attestd import account_protocol as account_wire
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.protocol import MAX_CALL_BYTES, BoundCall, encode_call
from trader_safebox.attestd.render import RenderedPrompt, render_prompt
from trader_safebox.attestd.spawn_profile import SCHEMALESS_KIND_NAMES, LaunchProfile
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    AccountStatusRequestV2,
    StatusBinding,
    StatusBindingPort,
    StatusBindingPortV2,
    StatusBindingV2,
    StatusNotStartedError,
    validate_status_binding,
    validate_status_binding_v2,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader_safebox.attestd.account_core_rpc import (
        AccountCoreRpc,
        CoreDispatchClaim,
        OwnedAccountCurrent,
    )
    from trader_safebox.attestd.execution import AccountBinding, AccountBindingPort
    from trader_safebox.vault.clock import Clock

HELPER_SOCKET: Final = Path("/run/brain/helper.sock")
_ATTESTD_GID: Final = 1120
_ATTESTD_UID: Final = 1120
_SOCKET_MODE: Final = 0o660
_RECEIPT_CAP: Final = 1024
_RIGHTS_CAP: Final = 64
_PIPE_COUNT: Final = 3
_MAX_WAIT_STATUS: Final = 65535
_MAX_SIGNAL: Final = 64
_STATUS_BYTE: Final = 0xFF
_MAX_NS: Final = 2**63 - 1
_MAX_TIMEOUT_MS: Final = 300000
_MILLISECONDS: Final = 1_000_000
_NANOSECONDS: Final = 1_000_000_000
_TIOCGPTN: Final = 0x80045430
_UCRED: Final = struct.Struct("3i")
_LENGTH: Final = struct.Struct("!I")
_INTEGER: Final = struct.Struct("i")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_CALL_ID: Final = re.compile(r"cal_[0-9A-HJKMNP-TV-Z]{26}")
_CONTEXT_SHA: Final = re.compile(r"[0-9a-f]{64}")
_CLOCK_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_CLOCK_NAMESPACE: Final = re.compile(r"time:\[[1-9][0-9]{0,19}\]")
_CLOCK_FIELDS: Final = frozenset(
    {
        "helper_reply",
        "helper_version",
        "nonce",
        "peer_pid",
        "peer_uid",
        "peer_start_ticks",
        "boot_id",
        "time_namespace",
        "measured_mono_ns",
        "peer_proc_dev",
        "peer_proc_ino",
        "peer_ns_dev",
        "peer_ns_ino",
    }
)
_CLOCK_VERSION: Final = 2
_CLOCK_LOCAL_CAP: Final = 8192
_CLOCK_OFFSET_CAP: Final = 4096
_CLOCK_BOOT_CAP: Final = 37
_CLOCK_START_INDEX: Final = 19
_CLOCK_OFFSET_ROWS: Final = 2
_CLOCK_OFFSET_COLUMNS: Final = 3
_UINT64_MAX: Final = 2**64 - 1
_REASONS: Final = frozenset(
    {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
)
_REFUSALS: Final = frozenset(
    {"NOT_SIGNED_IN", "ACCOUNT_METADATA_REFUSED", "PROFILE_HELD", "SPAWN_FAILED", "FAILED"}
)
_FAILURES: Final = frozenset({"EXECUTION_FAILED", "CLEANUP_FAILED"})


class HelperError(ValueError):
    """Fixed data-free transport/protocol refusal; never echoes CLI/input bytes."""


class HelperHeldError(HelperError):
    """The trusted helper or actual confirmed cleanup is unavailable."""


class _LocalContextMismatchError(HelperHeldError):
    """Only a proved CALL/LOGIN local comparison changed before request write."""


class HelperRefusalError(HelperError):
    def __init__(self, code: str, cleanup: str) -> None:
        super().__init__("IMAGE refused the launch")
        self.code, self.cleanup = code, cleanup


class HelperFailureError(HelperError):
    def __init__(
        self, code: str, cleanup: str, wait_status: int | None, peak_rss_bytes: int
    ) -> None:
        super().__init__("IMAGE execution or cleanup failed")
        self.code, self.cleanup = code, cleanup
        self.wait_status, self.peak_rss_bytes = wait_status, peak_rss_bytes


class HandoffKind(StrEnum):
    CALL = "CALL"
    PTY = "PTY"


@dataclass(frozen=True, slots=True)
class TerminalReceipt:
    reason: str
    wait_status: int
    peak_rss_bytes: int
    exit_code: int | None
    signal: int | None


def now(clock: Clock) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise HelperError("invalid SafeBox monotonic clock")
    return value


def _timeout(value: int) -> int:
    if type(value) is not int or not 0 < value <= _MAX_TIMEOUT_MS:
        raise HelperError("invalid finite helper timeout")
    return value


async def _ready(
    connection: socket.socket, deadline: int, clock: Clock, *, writing: bool = False
) -> None:
    remaining = deadline - now(clock)
    if remaining <= 0:
        raise HelperError("IMAGE transport deadline")
    loop = asyncio.get_running_loop()
    future: asyncio.Future[None] = loop.create_future()

    def available() -> None:
        if not future.done():
            future.set_result(None)

    descriptor = connection.fileno()
    add = loop.add_writer if writing else loop.add_reader
    remove = loop.remove_writer if writing else loop.remove_reader
    add(descriptor, available)
    try:
        async with asyncio.timeout(remaining / _NANOSECONDS):
            await future
    except TimeoutError:
        raise HelperError("IMAGE transport deadline") from None
    finally:
        remove(descriptor)


def _close(descriptors: tuple[int, ...] | list[int]) -> None:
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            continue


def _rights(ancillary: list[tuple[int, int, bytes]]) -> list[int]:
    result: list[int] = []
    for level, kind, data in ancillary:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            aligned = data[: len(data) - len(data) % _INTEGER.size]
            result.extend(item[0] for item in _INTEGER.iter_unpack(aligned))
    return result


async def _message(
    connection: socket.socket, count: int, deadline: int, clock: Clock
) -> tuple[bytes, list[tuple[int, int, bytes]], int]:
    while True:
        if now(clock) >= deadline:
            raise HelperError("IMAGE transport deadline")
        try:
            payload, ancillary, flags, _ = connection.recvmsg(
                count, socket.CMSG_SPACE(_RIGHTS_CAP), socket.MSG_CMSG_CLOEXEC
            )
        except BlockingIOError:
            await _ready(connection, deadline, clock)
            continue
        return payload, ancillary, flags


async def _read_exact(connection: socket.socket, size: int, deadline: int, clock: Clock) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        payload, ancillary, flags = await _message(connection, remaining, deadline, clock)
        _close(_rights(ancillary))
        if not payload or ancillary or flags & ~int(socket.MSG_CMSG_CLOEXEC):
            raise HelperError("IMAGE receipt transport refused")
        chunks.append(payload)
        remaining -= len(payload)
    return b"".join(chunks)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise HelperError("duplicate IMAGE receipt field")
    return result


def _constant(value: str) -> object:
    del value
    raise HelperError("invalid IMAGE receipt number")


async def _frame(connection: socket.socket, deadline: int, clock: Clock) -> dict[str, object]:
    size = _LENGTH.unpack(await _read_exact(connection, _LENGTH.size, deadline, clock))[0]
    if not 0 < size <= _RECEIPT_CAP:
        raise HelperError("invalid IMAGE receipt bound")
    try:
        value = json.loads(
            (await _read_exact(connection, size, deadline, clock)).decode("ascii"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise HelperError("invalid IMAGE receipt JSON") from None
    if type(value) is not dict:
        raise HelperError("invalid IMAGE receipt object")
    return value


def _header(value: dict[str, object], kind: str, fields: set[str]) -> str:
    if (
        set(value) != fields
        or value["type"] != kind
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise HelperError("invalid IMAGE v1 receipt")
    cleanup = value["cleanup"]
    if type(cleanup) is not str or cleanup not in {"COMPLETE", "FAILED"}:
        raise HelperError("invalid IMAGE cleanup outcome")
    return cleanup


def _wait_status(value: object) -> tuple[int, int | None, int | None]:
    if type(value) is not int or not 0 <= value <= _MAX_WAIT_STATUS:
        raise HelperError("invalid raw waitpid status")
    if os.WIFEXITED(value):
        return value, os.WEXITSTATUS(value), None
    if os.WIFSIGNALED(value) and value <= _STATUS_BYTE and 1 <= os.WTERMSIG(value) <= _MAX_SIGNAL:
        return value, None, os.WTERMSIG(value)
    raise HelperError("waitpid status is not a terminal process end")


def _rss(value: object) -> int:
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise HelperError("invalid IMAGE RSS observation")
    return value


def _refusal(value: dict[str, object]) -> HelperRefusalError:
    cleanup = _header(value, "helper.refusal", {"type", "version", "code", "cleanup"})
    code = value["code"]
    if type(code) is not str or code not in _REFUSALS or (cleanup == "FAILED" and code != "FAILED"):
        raise HelperError("invalid IMAGE refusal code")
    return HelperRefusalError(code, cleanup)


def decode_terminal(value: dict[str, object]) -> TerminalReceipt:
    """Closed v1 receipt validation; no EOF, guessed code or waitpid-to-exit shortcut."""
    if value.get("type") == "helper.failure":
        cleanup = _header(
            value,
            "helper.failure",
            {"type", "version", "code", "cleanup", "wait_status", "peak_rss_bytes"},
        )
        code = value["code"]
        if (
            type(code) is not str
            or code not in _FAILURES
            or (code == "CLEANUP_FAILED") != (cleanup == "FAILED")
        ):
            raise HelperError("invalid IMAGE failure outcome")
        status = None if value["wait_status"] is None else _wait_status(value["wait_status"])[0]
        raise HelperFailureError(code, cleanup, status, _rss(value["peak_rss_bytes"]))
    cleanup = _header(
        value,
        "helper.exit",
        {"type", "version", "reason", "wait_status", "peak_rss_bytes", "cleanup"},
    )
    reason = value["reason"]
    if cleanup != "COMPLETE" or type(reason) is not str or reason not in _REASONS:
        raise HelperError("invalid IMAGE terminal outcome")
    status, exit_code, signum = _wait_status(value["wait_status"])
    return TerminalReceipt(reason, status, _rss(value["peak_rss_bytes"]), exit_code, signum)


def _pipes(descriptors: list[int]) -> None:
    if len(descriptors) != _PIPE_COUNT or len(set(descriptors)) != _PIPE_COUNT:
        raise HelperError("three distinct IMAGE pipes required")
    identities: set[tuple[int, int]] = set()
    for descriptor, mode in zip(descriptors, (os.O_WRONLY, os.O_RDONLY, os.O_RDONLY), strict=True):
        details = os.fstat(descriptor)
        identities.add((details.st_dev, details.st_ino))
        if (
            not stat.S_ISFIFO(details.st_mode)
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != mode
        ):
            raise HelperError("invalid IMAGE pipe direction or type")
        _inherit(descriptor, enabled=False)
    if len(identities) != _PIPE_COUNT:
        raise HelperError("duplicate IMAGE pipe identity")


def _pty(descriptors: list[int]) -> None:
    if len(descriptors) != 1:
        raise HelperError("one IMAGE PTY required")
    descriptor = descriptors[0]
    if not stat.S_ISCHR(os.fstat(descriptor).st_mode) or not os.isatty(descriptor):
        raise HelperError("IMAGE PTY master required")
    fcntl.ioctl(descriptor, _TIOCGPTN, struct.pack("I", 0))
    _inherit(descriptor, enabled=False)


def _inherit(descriptor: int, *, enabled: bool) -> None:
    os.set_inheritable(descriptor, enabled)


async def receive_handoff(
    connection: socket.socket, kind: HandoffKind, *, deadline: int, clock: Clock
) -> tuple[int, ...]:
    """Independent receiver; production caller has already authenticated root."""
    payload, ancillary, flags = await _message(connection, 1, deadline, clock)
    descriptors = _rights(ancillary)
    try:
        if payload == b"F":
            if ancillary or flags & ~int(socket.MSG_CMSG_CLOEXEC):
                raise HelperError("IMAGE refusal cannot transfer descriptors")  # noqa: TRY301 - close all received FDs.
            raise _refusal(await _frame(connection, deadline, clock))  # noqa: TRY301
        expected = b"R" if kind is HandoffKind.CALL else b"P"
        if (
            type(kind) is not HandoffKind
            or payload != expected
            or flags & ~int(socket.MSG_CMSG_CLOEXEC)
            or len(ancillary) != 1
            or ancillary[0][:2] != (socket.SOL_SOCKET, socket.SCM_RIGHTS)
            or len(ancillary[0][2]) != len(descriptors) * _INTEGER.size
        ):
            raise HelperError("invalid IMAGE descriptor handoff")  # noqa: TRY301
        (_pipes if kind is HandoffKind.CALL else _pty)(descriptors)
        return tuple(descriptors)
    except BaseException:
        _close(descriptors)
        raise


def _endpoint() -> os.stat_result:
    for parent in reversed(HELPER_SOCKET.parents):
        details = parent.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise HelperHeldError("IMAGE endpoint ancestor custody refused")
    details = HELPER_SOCKET.lstat()
    if (
        not stat.S_ISSOCK(details.st_mode)
        or details.st_uid != 0
        or details.st_gid != _ATTESTD_GID
        or details.st_nlink != 1
        or stat.S_IMODE(details.st_mode) != _SOCKET_MODE
    ):
        raise HelperHeldError("IMAGE endpoint custody refused")
    return details


def authenticate_root(connection: socket.socket) -> None:
    if connection.family != socket.AF_UNIX or connection.type != socket.SOCK_STREAM:
        raise HelperHeldError("local IMAGE stream required")
    pid, uid, _ = _UCRED.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    )
    if uid != 0 or pid <= 0:
        raise HelperHeldError("IMAGE root peer required")


def _local_inode(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _local_read(descriptor: int, cap: int) -> bytes:
    before = os.fstat(descriptor)
    if not stat.S_ISREG(before.st_mode):
        raise HelperHeldError("local clock anchor refused")
    data = bytearray()
    while len(data) <= cap:
        part = os.read(descriptor, cap + 1 - len(data))
        if not part:
            break
        data.extend(part)
    if len(data) > cap or _local_inode(os.fstat(descriptor)) != _local_inode(before):
        raise HelperHeldError("local clock anchor changed")
    return bytes(data)


def _local_file(directory: int, name: str, cap: int) -> bytes:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        before = _local_inode(os.fstat(descriptor))
        value = _local_read(descriptor, cap)
        if _local_inode(os.stat(name, dir_fd=directory, follow_symlinks=False)) != before:
            raise HelperHeldError("local clock path changed")
        return value
    finally:
        os.close(descriptor)


def _local_start(data: bytes, pid: int) -> int:
    prefix, separator, tail = data.rpartition(b") ")
    columns = tail.split()
    if (
        not separator
        or not prefix.startswith(str(pid).encode("ascii") + b" (")
        or len(columns) <= _CLOCK_START_INDEX
        or len(columns[0]) != 1
        or columns[0] not in {b"R", b"S", b"D", b"T", b"t", b"W", b"P", b"I"}
        or re.fullmatch(rb"[0-9]+", columns[_CLOCK_START_INDEX]) is None
    ):
        raise HelperHeldError("local process clock identity refused")
    value = int(columns[_CLOCK_START_INDEX])
    if not 0 < value <= _MAX_NS:
        raise HelperHeldError("local process clock identity refused")
    return value


def _local_feature(directory: int, name: str, *, link: bool) -> str | None:
    flags = (os.O_PATH if link else os.O_RDONLY | os.O_NONBLOCK) | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(name, flags, dir_fd=directory)
    except FileNotFoundError as error:
        if error.errno != errno.ENOENT:
            raise
        return None  # Absence is DATA only until a native Root proof agrees.
    try:
        info = os.fstat(descriptor)
        if link:
            if not stat.S_ISLNK(info.st_mode):
                raise HelperHeldError("local namespace link refused")
            value = os.readlink("", dir_fd=descriptor)
            if _CLOCK_NAMESPACE.fullmatch(value) is None:
                raise HelperHeldError("local namespace link refused")
        else:
            raw = _local_read(descriptor, _CLOCK_OFFSET_CAP)
            rows = [row.split() for row in raw.splitlines()]
            if len(rows) != _CLOCK_OFFSET_ROWS or {row[0] for row in rows if row} != {
                b"monotonic",
                b"boottime",
            }:
                raise HelperHeldError("local clock offsets refused")
            for row in rows:
                if (
                    len(row) != _CLOCK_OFFSET_COLUMNS
                    or re.fullmatch(rb"-?[0-9]+", row[1]) is None
                    or re.fullmatch(rb"[0-9]+", row[2]) is None
                    or not 0 <= int(row[2]) < _NANOSECONDS
                ):
                    raise HelperHeldError("local clock offsets refused")
            value = hashlib.sha256(raw).hexdigest()
        if _local_inode(os.fstat(descriptor)) != _local_inode(info) or (
            _local_inode(os.stat(name, dir_fd=directory, follow_symlinks=False))
            != _local_inode(info)
        ):
            raise HelperHeldError("local clock feature changed")
        return value
    finally:
        os.close(descriptor)


@dataclass(frozen=True, slots=True)
class _LocalSnapshot:
    pid: int
    start_ticks: int
    boot_id: str
    root: tuple[int, ...]
    process: tuple[int, ...]
    namespaces: tuple[int, ...]
    features: tuple[str | None, str | None, str | None]


class _LocalClockView:
    """Actual held local anchors, matched to Root's independently native proc proof."""

    def __init__(self) -> None:
        if sys.platform != "linux" or os.getresuid() != (_ATTESTD_UID,) * 3:
            raise HelperHeldError("clock measurement requires actual attestd UID")
        self.pid = os.getpid()
        self.descriptors: list[int] = []
        flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            self.descriptors.append(os.open("/proc", flags))
            self.descriptors.append(os.open(str(self.pid), flags, dir_fd=self.descriptors[0]))
            self.descriptors.append(os.open("ns", flags, dir_fd=self.descriptors[1]))
            self.identities = tuple(_local_inode(os.fstat(fd)) for fd in self.descriptors)
            self.snapshot()
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        _close(self.descriptors)
        self.descriptors.clear()

    def _boot(self) -> str:
        held: list[int] = []
        directory = self.descriptors[0]
        flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            for name in ("sys", "kernel", "random"):
                opened = os.open(name, flags, dir_fd=directory)
                held.append(opened)
                info = os.fstat(opened)
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                    raise HelperHeldError("local kernel boot ancestry refused")
                directory = opened
            raw = _local_file(directory, "boot_id", _CLOCK_BOOT_CAP)
            if not raw.endswith(b"\n"):
                raise HelperHeldError("local kernel boot identity refused")
            value = raw[:-1].decode("ascii")
            if _CLOCK_BOOT.fullmatch(value) is None:
                raise HelperHeldError("local kernel boot identity refused")
            return value
        finally:
            _close(held)

    def snapshot(self) -> _LocalSnapshot:
        if (
            len(self.descriptors) != _PIPE_COUNT
            or os.getpid() != self.pid
            or os.getresuid() != (_ATTESTD_UID,) * 3
        ):
            raise HelperHeldError("local clock process changed")
        root, process, namespaces = self.descriptors
        actual = tuple(_local_inode(os.fstat(fd)) for fd in self.descriptors)
        paths = (
            Path("/proc").lstat(),
            os.stat(str(self.pid), dir_fd=root, follow_symlinks=False),
            os.stat("ns", dir_fd=process, follow_symlinks=False),
        )
        if actual != self.identities or tuple(_local_inode(info) for info in paths) != actual:
            raise HelperHeldError("local clock directory changed")
        if any(not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022 for info in paths):
            raise HelperHeldError("local clock directory refused")
        if paths[0].st_uid != 0 or os.readlink("self", dir_fd=root) != str(self.pid):
            raise HelperHeldError("local proc view refused")
        start = _local_start(_local_file(process, "stat", _CLOCK_LOCAL_CAP), self.pid)
        features = (
            _local_feature(namespaces, "time", link=True),
            _local_feature(namespaces, "time_for_children", link=True),
            _local_feature(process, "timens_offsets", link=False),
        )
        if any(value is None for value in features) and features != (None, None, None):
            raise HelperHeldError("partial local clock feature view refused")
        return _LocalSnapshot(
            self.pid, start, self._boot(), actual[0], actual[1], actual[2], features
        )


@dataclass(frozen=True, slots=True)
class _ClockProof:
    raw: bytes
    nonce: str
    view: _LocalClockView
    snapshot: _LocalSnapshot
    before_ns: int
    received_ns: int
    seal: str


def _proof_seal(
    raw: bytes, nonce: str, snapshot: _LocalSnapshot, before_ns: int, received_ns: int
) -> str:
    # Local cache-integrity DATA, not a signature or a source of authority.
    data = _encode(
        {
            "raw": raw.decode("ascii"),
            "nonce": nonce,
            "snapshot": asdict(snapshot),
            "before_ns": before_ns,
            "received_ns": received_ns,
        }
    )
    return hashlib.sha256(data).hexdigest()


def _clock_reply(
    raw: bytes, nonce: str, snapshot: _LocalSnapshot, before: int, after: int
) -> dict[str, object]:
    try:
        value = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise HelperHeldError("IMAGE clock metadata refused") from None
    if type(value) is not dict or set(value) != _CLOCK_FIELDS or _encode(value) != raw:
        raise HelperHeldError("IMAGE clock metadata schema refused")
    if type(nonce) is not str or _CONTEXT_SHA.fullmatch(nonce) is None:
        raise HelperHeldError("IMAGE clock nonce refused")
    row = cast("dict[str, object]", value)
    native_fields = (
        "peer_pid",
        "peer_uid",
        "peer_start_ticks",
        "measured_mono_ns",
        "peer_proc_dev",
        "peer_proc_ino",
        "peer_ns_dev",
        "peer_ns_ino",
    )
    if any(type(row[name]) is not int for name in native_fields):
        raise HelperHeldError("IMAGE clock native fields refused")
    root_mono = cast("int", row["measured_mono_ns"])
    if (
        row["helper_reply"] != "CLOCK"
        or type(row["helper_version"]) is not int
        or row["helper_version"] != _CLOCK_VERSION
        or row["nonce"] != nonce
        or row["peer_uid"] != _ATTESTD_UID
        or row["peer_pid"] != snapshot.pid
        or row["peer_start_ticks"] != snapshot.start_ticks
        or row["boot_id"] != snapshot.boot_id
        or not before <= root_mono <= after <= _MAX_NS
    ):
        raise HelperHeldError("IMAGE clock peer identity refused")
    anchors = {
        "peer_proc_dev": snapshot.process[0],
        "peer_proc_ino": snapshot.process[1],
        "peer_ns_dev": snapshot.namespaces[0],
        "peer_ns_ino": snapshot.namespaces[1],
    }
    if any(
        not 0 <= cast("int", row[name]) <= _UINT64_MAX or row[name] != expected
        for name, expected in anchors.items()
    ):
        raise HelperHeldError("IMAGE clock native anchors differ")
    # All-absent local DATA becomes a domain only after the actual Root owner
    # has independently proved native proc/global absence and domain equality.
    domain = "kernel-global" if snapshot.features == (None, None, None) else snapshot.features[0]
    if type(row["time_namespace"]) is not str or row["time_namespace"] != domain:
        raise HelperHeldError("IMAGE clock current domain differs")
    return row


async def _clock_frame(connection: socket.socket, deadline: int, clock: Clock) -> bytes:
    length = _LENGTH.unpack(await _read_exact(connection, _LENGTH.size, deadline, clock))[0]
    if not 0 < length <= _RECEIPT_CAP:
        raise HelperHeldError("IMAGE clock metadata bound refused")
    raw = await _read_exact(connection, length, deadline, clock)
    payload, ancillary, flags = await _message(connection, 1, deadline, clock)
    _close(_rights(ancillary))
    if payload or ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        raise HelperHeldError("IMAGE clock metadata must end without rights or trailing DATA")
    return raw


async def _lookup_frame(connection: socket.socket, deadline: int, clock: Clock) -> bytes:
    length = _LENGTH.unpack(await _read_exact(connection, _LENGTH.size, deadline, clock))[0]
    if not 0 < length <= account_wire.MAX_BYTES:
        raise HelperHeldError("IMAGE lookup metadata bound refused")
    raw = await _read_exact(connection, length, deadline, clock)
    payload, ancillary, flags = await _message(connection, 1, deadline, clock)
    _close(_rights(ancillary))
    if payload or ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        raise HelperHeldError("IMAGE lookup metadata must end without rights or trailing DATA")
    return raw


def validate_account_binding(
    binding: AccountBinding | None, profile: LaunchProfile, *, call: BoundCall | None = None
) -> dict[str, object]:
    from trader_safebox.attestd.execution import AccountBinding  # noqa: PLC0415 -- independent adapter cycle; actual type checked at use.

    if type(profile) is not LaunchProfile or type(binding) is not AccountBinding:
        raise HelperHeldError("authenticated account context unavailable")
    profile.require_ready()
    if (
        type(binding.account_id) is not str
        or _ACCOUNT.fullmatch(binding.account_id) is None
        or type(binding.provider) is not str
        or binding.provider != profile.provider
        or type(binding.cli_uid) is not int
        or binding.cli_uid != profile.cli_uid
        or type(binding.home) is not str
        or binding.home
        != f"/home/ai/{profile.provider.removesuffix('_cli')}/accounts/{binding.account_id}/home"
        or type(binding.context_ref) is not str
        or type(binding.context_sha256) is not str
        or _CONTEXT_SHA.fullmatch(binding.context_sha256) is None
    ):
        raise HelperHeldError("authenticated account context refused")
    expected = f"login/{profile.provider}.json"
    if call is not None:
        if (
            type(call) is not BoundCall
            or call.profile != profile
            or _CALL_ID.fullmatch(call.request.call_id) is None
            or call.request.kind.value in {"STATUS", "VERSION"}
        ):
            raise HelperHeldError("account call context refused")
        digest = hashlib.sha256(encode_call(call.request)).hexdigest()
        expected = f"calls/{call.request.call_id}.{digest}.json"
    if binding.context_ref != expected:
        raise HelperHeldError("account context reference refused")
    return {
        "helper_version": 2,
        "account_id": binding.account_id,
        "context_ref": binding.context_ref,
        "context_sha256": binding.context_sha256,
    }


def _request(
    call: BoundCall, rendered: RenderedPrompt | None, binding: AccountBinding | None = None
) -> bytes:
    if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
        raise HelperError("invalid bound helper call")
    encode_call(call.request)
    profile, request = call.profile, call.request
    profile.check_model(request.model)
    if request.kind.value == "STATUS":
        raise HelperHeldError("uncorrelated account status unavailable")
    context = (
        {}
        if request.kind.value == "VERSION"
        else validate_account_binding(binding, profile, call=call)
    )
    if request.kind.value == "VERSION" and binding is not None:
        raise HelperError("installation version cannot carry account context")
    system = prompt = schema = schema_id = ""
    if request.kind.value in SCHEMALESS_KIND_NAMES:
        profile.frozen_command(request.kind.value)
        if rendered is not None:
            raise HelperError("frozen helper command cannot carry a prompt")
    else:
        if type(rendered) is not RenderedPrompt:
            raise HelperError("rendered charter input required")
        if render_prompt(call, rendered.charter_core.decode("utf-8")) != rendered:
            raise HelperError("helper input differs from this call rendering")
        system, prompt = rendered.system.decode("utf-8"), rendered.prompt.decode("utf-8")
        schema = "" if rendered.schema is None else rendered.schema.decode("ascii")
        schema_id = request.body.schema_id or ""
    return _encode(
        {
            "helper_mode": "CALL",
            "provider": profile.provider,
            "kind": request.kind.value,
            "model": request.model,
            "system": system,
            "prompt": prompt,
            "schema_id": schema_id,
            "schema": schema,
            **context,
        }
    )


def _encode(value: dict[str, object]) -> bytes:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(data) <= MAX_CALL_BYTES:
        raise HelperError("IMAGE request exceeds its bound")
    return data


def _peer_credentials(connection: socket.socket) -> bytes:
    # Root authentication remains in _connect, before any request byte. Retain
    # the actual native peer here so completion cannot switch to another stream.
    if connection.family != socket.AF_UNIX or connection.type != socket.SOCK_STREAM:
        raise HelperHeldError("local IMAGE completion stream required")
    try:
        credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    except OSError:
        raise HelperHeldError("IMAGE completion peer unavailable") from None
    pid, uid, gid = _UCRED.unpack(credentials)
    if pid <= 0 or uid < 0 or gid < 0:
        raise HelperHeldError("IMAGE completion peer refused")
    return credentials


async def _closed(connection: socket.socket, peer: bytes, deadline: int, clock: Clock) -> None:
    if _peer_credentials(connection) != peer:
        raise HelperHeldError("IMAGE completion peer changed")
    payload, ancillary, flags = await _message(connection, 1, deadline, clock)
    _close(_rights(ancillary))
    if payload or ancillary or flags & ~int(socket.MSG_CMSG_CLOEXEC):
        raise HelperHeldError("IMAGE completion requires EOF without trailing DATA or rights")
    if now(clock) >= deadline or _peer_credentials(connection) != peer:
        raise HelperHeldError("IMAGE completion peer or deadline changed")


class HelperSession:
    """Own control+handoff descriptors; terminal read is single-owner and cancellation-safe."""

    def __init__(
        self,
        client: HelperClient,
        connection: socket.socket,
        descriptors: tuple[int, ...],
        duration_ms: int,
    ) -> None:
        self.client, self.connection = client, connection
        self._peer = _peer_credentials(connection)
        self._owned = descriptors
        self._deadline = (
            now(client.clock) + (duration_ms + client.cleanup_timeout_ms) * _MILLISECONDS
        )
        self._waiter: asyncio.Task[TerminalReceipt] | None = None
        self._complete = False
        self._cancel_sent = False

    def take_descriptors(self) -> tuple[int, ...]:
        if not self._owned:
            raise HelperError("IMAGE descriptors already transferred")
        result, self._owned = self._owned, ()
        return result

    async def _terminal(self) -> TerminalReceipt:
        result: TerminalReceipt | HelperFailureError
        try:
            try:
                result = decode_terminal(
                    await _frame(self.connection, self._deadline, self.client.clock)
                )
            except HelperFailureError as error:
                result = error
                if error.cleanup != "COMPLETE":
                    self.client.hold()
            deadline = min(
                self._deadline,
                now(self.client.clock)
                + min(self.client.frame_timeout_ms, self.client.cleanup_timeout_ms) * _MILLISECONDS,
            )
            await _closed(self.connection, self._peer, deadline, self.client.clock)
        except BaseException:
            self.client.hold()
            raise
        if isinstance(result, HelperFailureError):
            self._complete = result.cleanup == "COMPLETE"
            raise result
        self._complete = True
        return result

    async def wait(self) -> TerminalReceipt:
        if self._waiter is None:
            self._waiter = asyncio.create_task(self._terminal())
        return await asyncio.shield(self._waiter)

    async def cancel_and_wait(self) -> TerminalReceipt:
        try:
            remaining = min(
                self._deadline - now(self.client.clock),
                self.client.cleanup_timeout_ms * _MILLISECONDS,
            )
            async with asyncio.timeout(max(0, remaining) / _NANOSECONDS):
                if not self._complete and not self._cancel_sent:
                    self._cancel_sent = True
                    try:
                        await asyncio.get_running_loop().sock_sendall(self.connection, b"C")
                    except BrokenPipeError:
                        # EPIPE proves no completion: only the unchanged wait verifier can.
                        return await self.wait()
                return await self.wait()
        except HelperFailureError:
            raise
        except BaseException:  # noqa: BLE001 - cancellation cannot imply completed cleanup.
            self.client.hold()
            raise HelperHeldError("IMAGE cleanup unconfirmed") from None

    async def close(self) -> None:
        try:
            try:
                await self.cancel_and_wait()
            except HelperFailureError as error:
                if error.cleanup != "COMPLETE":
                    raise
        finally:
            _close(self._owned)
            self._owned = ()
            self.connection.close()
            if self._waiter is not None and not self._waiter.done():
                self._waiter.cancel()
                await asyncio.gather(self._waiter, return_exceptions=True)


class HelperClient:
    """Trusted composition supplies finite timeouts and the EXISTING SafeBox clock."""

    def __init__(self, clock: Clock, *, frame_timeout_ms: int, cleanup_timeout_ms: int) -> None:
        self.clock = clock
        self.frame_timeout_ms = _timeout(frame_timeout_ms)
        self.cleanup_timeout_ms = _timeout(cleanup_timeout_ms)
        self._held = False
        self._pending_starts: dict[
            asyncio.Task[HelperSession], StatusNotStartedError | _LocalContextMismatchError | None
        ] = {}
        self._account_results: dict[str, OwnedAccountOperationResult] = {}
        self._lookup_results: dict[str, OwnedRetainedAccountOperationResult] = {}
        self._account_sessions: set[AccountOperationSession] = set()
        self._clock_cache: _ClockProof | None = None
        self._clock_view: _LocalClockView | None = None
        self._identity_generation = 0
        now(clock)

    def hold(self) -> None:
        self._held = True
        self.close_identity()

    def close_identity(self) -> None:
        self._identity_generation += 1
        self._discard_identity()

    def _discard_identity(self) -> None:
        # Descriptor ownership is separate from cache DATA: even a corrupt
        # cache cannot redirect cleanup to an arbitrary object or descriptor.
        view, self._clock_view = self._clock_view, None
        self._clock_cache = None
        if view is not None:
            view.close()

    def _identity_owner_current(self, generation: int) -> bool:
        # Re-read lifecycle state after an await; an earlier non-held branch
        # does not pin the live owner across shutdown or a cleanup failure.
        return not self._held and generation == self._identity_generation

    async def measure(self) -> ContextIdentity:
        """One actual Root-authenticated metadata RPC, never inside a credential stream.

        Root proves the native proc/domain equality. Local inode/boot/start and
        nonce/bracket checks bind its reply to this process, not a supplied PID.
        Only this path can populate the private ephemeral proof cache.
        """
        if self._held:
            raise HelperHeldError("IMAGE clock transport held")
        generation = self._identity_generation
        view = _LocalClockView()
        connection: socket.socket | None = None
        retained = False
        try:
            first = view.snapshot()
            nonce = secrets.token_hex(32)
            data = _encode({"helper_mode": "CLOCK", "helper_version": 2, "nonce": nonce})
            before = now(self.clock)
            deadline = before + self.frame_timeout_ms * _MILLISECONDS
            connection = await self._connect(deadline)
            authenticate_root(connection)
            async with asyncio.timeout(max(0, deadline - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(data)) + data
                )
                raw = await _clock_frame(connection, deadline, self.clock)
            authenticate_root(connection)
            second = view.snapshot()
            received = now(self.clock)
            if first != second or received > deadline:
                raise HelperHeldError("IMAGE clock local anchors changed")
            row = _clock_reply(raw, nonce, second, before, received)
            stamp = now(self.clock)
            if not received <= stamp <= deadline:
                raise HelperHeldError("IMAGE clock validation deadline")
            proof = _ClockProof(
                raw,
                nonce,
                view,
                second,
                before,
                stamp,
                _proof_seal(raw, nonce, second, before, stamp),
            )
            if not self._identity_owner_current(generation):
                raise HelperHeldError("IMAGE clock owner closed during measurement")
            self._discard_identity()
            self._clock_cache = proof
            self._clock_view = view
            retained = True
            return ContextIdentity(second.boot_id, cast("str", row["time_namespace"]), stamp)
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            self.close_identity()
            raise HelperHeldError("IMAGE native clock measurement unavailable") from None
        finally:
            if connection is not None:
                connection.close()
            if not retained:
                view.close()

    async def measure_cached(self) -> ContextIdentity:
        """Local cached-proof validation only. No connect, RPC, fallback or launch."""
        proof = self._clock_cache
        if self._held or type(proof) is not _ClockProof:
            self.close_identity()
            raise HelperHeldError("IMAGE native clock proof unavailable")
        try:
            if (
                type(proof.view) is not _LocalClockView
                or proof.view is not self._clock_view
                or type(proof.snapshot) is not _LocalSnapshot
            ):
                raise HelperHeldError("IMAGE native clock proof shape refused")
            if proof.seal != _proof_seal(
                proof.raw, proof.nonce, proof.snapshot, proof.before_ns, proof.received_ns
            ):
                raise HelperHeldError("IMAGE native clock proof changed")
            actual = proof.view.snapshot()
            stamp = now(self.clock)
            if actual != proof.snapshot or not (
                0 <= stamp - proof.received_ns <= self.frame_timeout_ms * _MILLISECONDS
            ):
                raise HelperHeldError("IMAGE native clock proof expired or changed")
            row = _clock_reply(proof.raw, proof.nonce, actual, proof.before_ns, proof.received_ns)
            root_mono = cast("int", row["measured_mono_ns"])
            if not 0 <= stamp - root_mono <= self.frame_timeout_ms * _MILLISECONDS:
                raise HelperHeldError("IMAGE native clock proof is stale")
            return ContextIdentity(actual.boot_id, cast("str", row["time_namespace"]), stamp)
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            self.close_identity()
            raise HelperHeldError("IMAGE native clock cached proof refused") from None

    async def _connect(self, deadline: int) -> socket.socket:
        if sys.platform != "linux" or self._held:
            raise HelperHeldError("IMAGE transport held")
        try:
            before = _endpoint()
        except OSError:
            raise HelperHeldError("IMAGE endpoint unavailable") from None
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(0.0)
        try:
            async with asyncio.timeout(max(0, deadline - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_connect(connection, str(HELPER_SOCKET))
            authenticate_root(connection)  # MUST precede any request write.
            after = _endpoint()
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise HelperHeldError("IMAGE endpoint changed during connect")  # noqa: TRY301 - close owned socket.
        except BaseException:
            connection.close()
            raise
        else:
            return connection

    async def _lookup_connect(self, deadline: int) -> socket.socket:
        if sys.platform != "linux":
            raise HelperHeldError("IMAGE transport held")
        try:
            before = _endpoint()
        except OSError:
            raise HelperHeldError("IMAGE endpoint unavailable") from None
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(0.0)
        try:
            async with asyncio.timeout(max(0, deadline - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_connect(connection, str(HELPER_SOCKET))
            authenticate_root(connection)  # MUST precede any request write.
            after = _endpoint()
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise HelperHeldError("IMAGE endpoint changed during connect")  # noqa: TRY301 - close owned socket.
        except BaseException:
            connection.close()
            raise
        else:
            return connection

    async def _lookup_clock(self, deadline_ns: int) -> ContextIdentity:
        """Fresh native metadata measurement; never consumes or populates execution proof."""
        generation = self._identity_generation
        view = _LocalClockView()
        connection: socket.socket | None = None
        try:
            first = view.snapshot()
            nonce = secrets.token_hex(32)
            data = _encode({"helper_mode": "CLOCK", "helper_version": 2, "nonce": nonce})
            before = now(self.clock)
            account_wire.require(condition=before < deadline_ns <= account_wire.MAX_NS)
            connection = await self._lookup_connect(deadline_ns)
            authenticate_root(connection)
            sending = now(self.clock)
            account_wire.require(condition=before <= sending < deadline_ns)
            async with asyncio.timeout((deadline_ns - sending) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(data)) + data
                )
                raw = await _clock_frame(connection, deadline_ns, self.clock)
            authenticate_root(connection)
            second = view.snapshot()
            received = now(self.clock)
            account_wire.require(condition=first == second and before <= received < deadline_ns)
            row = _clock_reply(raw, nonce, second, before, received)
            stamp = now(self.clock)
            account_wire.require(
                condition=received <= stamp < deadline_ns
                and generation == self._identity_generation
            )
            return ContextIdentity(second.boot_id, cast("str", row["time_namespace"]), stamp)
        finally:
            if connection is not None:
                connection.close()
            view.close()

    async def lookup_account_operation(
        self,
        request: account_wire.AccountOperationRequest,
        claim_hash: str,
        *,
        deadline_ns: int,
    ) -> OwnedRetainedAccountOperationResult:
        """Native Root read-only reply custody, disjoint from execution completion receipts."""
        generation = self._identity_generation
        account_wire.require(condition=request.provider_id not in self._lookup_results)
        before = now(self.clock)
        first = await self._lookup_clock(deadline_ns)
        token = secrets.token_hex(16)
        body = account_wire.canonical(
            {
                "format": "helper.account-operation.lookup.request.v1",
                "nonce": token,
                "request": account_wire.decode(request.bytes()),
                "core_dispatch_claim_sha256": account_wire.digest(claim_hash),
            }
        )
        connection = await self._lookup_connect(deadline_ns)
        try:
            peer = _peer_credentials(connection)
            authenticate_root(connection)
            async with asyncio.timeout(max(0, deadline_ns - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(body)) + body
                )
                raw = await _lookup_frame(connection, deadline_ns, self.clock)
            authenticate_root(connection)
            account_wire.require(condition=_peer_credentials(connection) == peer)
        finally:
            connection.close()
        row = account_wire.root_lookup_reply(raw, token, request, claim_hash)
        account_wire.require(condition=row["state"] == "FOUND")
        second = await self._lookup_clock(deadline_ns)
        last = now(self.clock)
        account_wire.require(
            condition=(first.boot_id, first.time_namespace)
            == (second.boot_id, second.time_namespace)
            and before <= first.measured_mono_ns <= second.measured_mono_ns <= last < deadline_ns
            and generation == self._identity_generation
        )
        root = cast("dict[str, object]", row["terminal"])
        public = {
            **root,
            "format": "brain.account-operation.result.v1",
            "root_terminal_sha256": row["terminal_sha256"],
        }
        encoded = account_wire.canonical(public)
        account_wire.decode_result(encoded, request, claim_hash)
        result = OwnedRetainedAccountOperationResult(
            request, claim_hash, encoded, deadline_ns, generation
        )
        self._lookup_results[request.provider_id] = result
        return result

    def retained_result_bytes(self, result: OwnedRetainedAccountOperationResult) -> bytes:
        account_wire.require(
            condition=type(result) is OwnedRetainedAccountOperationResult
            and self._lookup_results.get(result.request.provider_id) is result
            and result.generation == self._identity_generation
            and now(self.clock) < result.deadline_ns
        )
        return result.raw

    def retire_retained_result(self, result: OwnedRetainedAccountOperationResult) -> None:
        account_wire.require(
            condition=type(result) is OwnedRetainedAccountOperationResult
            and self._lookup_results.get(result.request.provider_id) is result
        )
        del self._lookup_results[result.request.provider_id]

    async def _grant(
        self,
        data: bytes,
        kind: HandoffKind,
        duration_ms: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> HelperSession:
        deadline = now(self.clock) + self.frame_timeout_ms * _MILLISECONDS
        connection = await self._connect(deadline)
        descriptors: tuple[int, ...] = ()
        peer: bytes | None = None
        try:
            peer = _peer_credentials(connection)
            async with asyncio.timeout(self.frame_timeout_ms / 1000):
                if revalidate is not None:
                    try:
                        await revalidate()
                    except (StatusNotStartedError, _LocalContextMismatchError) as error:
                        # Only this owned task's local fence, after Root authentication,
                        # before entering sock_sendall, can prove no request was attempted.
                        pending = asyncio.current_task()
                        if pending in self._pending_starts:
                            self._pending_starts[pending] = error
                        raise
                if now(self.clock) >= deadline:
                    raise HelperHeldError("IMAGE context validation deadline")  # noqa: TRY301 -- close owned connection.
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(data)) + data
                )
                descriptors = await receive_handoff(
                    connection, kind, deadline=deadline, clock=self.clock
                )
            return HelperSession(self, connection, descriptors, duration_ms)
        except HelperRefusalError as error:
            if error.cleanup != "COMPLETE":
                self.hold()
            try:
                if peer is None:
                    raise HelperHeldError("IMAGE refusal peer unavailable")  # noqa: TRY301 - close owned connection.
                await _closed(
                    connection,
                    peer,
                    min(deadline, now(self.clock) + self.cleanup_timeout_ms * _MILLISECONDS),
                    self.clock,
                )
            except BaseException:
                self.hold()
                raise
            finally:
                connection.close()
            raise
        except BaseException as error:
            _close(descriptors)
            pending = asyncio.current_task()
            if pending is None or self._pending_starts.get(pending) is not error:
                self.hold()
            connection.close()  # root independently treats disconnect as cancel+cleanup.
            raise

    async def _start(
        self,
        data: bytes,
        kind: HandoffKind,
        duration_ms: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> HelperSession:
        if self._held:
            raise HelperHeldError("IMAGE transport held")

        async def grant_owned() -> HelperSession:
            task = asyncio.current_task()
            if task is None:
                raise HelperHeldError("IMAGE start task unavailable")
            self._pending_starts[task] = None
            return await (
                self._grant(data, kind, duration_ms)
                if revalidate is None
                else self._grant(data, kind, duration_ms, revalidate)
            )

        pending = asyncio.create_task(grant_owned())
        try:
            return await asyncio.shield(pending)
        except asyncio.CancelledError:
            cleanup = asyncio.create_task(self._abandon_start(pending))
            try:
                await asyncio.shield(cleanup)
            except BaseException:  # noqa: BLE001 - repeated cancellation leaves authority held.
                self.hold()
                raise HelperHeldError("IMAGE start cleanup unconfirmed") from None
            raise
        finally:
            self._pending_starts.pop(pending, None)

    async def _abandon_start(self, pending: asyncio.Task[HelperSession]) -> None:
        try:
            async with asyncio.timeout((self.frame_timeout_ms + self.cleanup_timeout_ms) / 1000):
                session = await asyncio.shield(pending)
                await session.close()
        except (StatusNotStartedError, _LocalContextMismatchError) as error:
            if (
                self._pending_starts.get(pending) is not error
                or not pending.done()
                or pending.cancelled()
                or pending.exception() is not error
            ):
                self.hold()
                raise
        except HelperRefusalError as error:
            if error.cleanup != "COMPLETE":
                self.hold()
                raise
        except BaseException:
            self.hold()
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            raise

    def account_result_bytes(self, result: OwnedAccountOperationResult) -> bytes:
        if (
            type(result) is not OwnedAccountOperationResult
            or self._account_results.get(result.provider) is not result
        ):
            raise HelperHeldError("actual account operation result owner required")
        return result.raw

    def retire_account_result(self, result: OwnedAccountOperationResult) -> None:
        self.account_result_bytes(result)
        del self._account_results[result.provider]

    async def start_account_operation(  # noqa: C901, PLR0912, PLR0915 - Keep one native permit, channel, initial reader and cancellation lifecycle together.
        self,
        profile: LaunchProfile,
        request: account_wire.AccountOperationRequest,
        claim: CoreDispatchClaim,
        current: OwnedAccountCurrent,
        *,
        owner: AccountCoreRpc,
        cancel: asyncio.Event,
    ) -> AccountOperationSession:
        from trader_safebox.attestd.account_core_rpc import AccountCoreRpc  # noqa: PLC0415 - native owner cycle.

        if type(owner) is not AccountCoreRpc or owner.clock is not self.clock:
            raise HelperHeldError("actual account Core RPC owner required")
        if self._held or request.provider_id in self._account_results:
            raise HelperHeldError("account operation cleanup or completion held")
        row = owner.owned(current, profile, request)
        if owner.owned_claim(claim, request) is not current:
            raise HelperHeldError("account operation claim owner differs")
        if cancel.is_set():
            raise HelperHeldError("account operation cancelled before Root binding")
        before = now(self.clock)
        identity = await self.measure()
        generation = self._identity_generation
        if (identity.boot_id, identity.time_namespace) != (row["boot_id"], row["time_namespace"]):
            raise HelperHeldError("account operation native Clock domain differs")
        deadline = cast("int", row["expires_mono_ns"])
        if not before <= now(self.clock) < deadline:
            raise HelperHeldError("account operation expired before Root connection")
        data = account_wire.canonical(
            {
                "format": "helper.account-operation.request.v1",
                "request": account_wire.decode(request.bytes()),
                "core_dispatch_claim_sha256": claim.sha256,
            }
        )
        if cancel.is_set():
            raise HelperHeldError("account operation cancelled before Root binding")
        handshake_end = min(deadline, now(self.clock) + self.frame_timeout_ms * _MILLISECONDS)
        connection = await self._connect(handshake_end)
        session = object.__new__(AccountOperationSession)
        try:
            session._initialize(  # noqa: SLF001 - Only this native current/claim/socket factory initializes a session.
                self,
                connection,
                request,
                claim.sha256,
                deadline,
                generation,
                (identity.boot_id, identity.time_namespace),
            )
        except BaseException:
            self.hold()
            connection.close()
            raise
        self._account_sessions.add(session)
        session._ready_deadline = handshake_end  # noqa: SLF001 - Factory-owned frame budget, never a caller permit.

        async def grant() -> None:
            # Exact native permit and owner are rechecked immediately before first bytes.
            owner.owned(current, profile, request)
            if not self._identity_owner_current(generation) or cancel.is_set():
                raise HelperHeldError("account operation owner retired before send")
            async with asyncio.timeout(max(0, handshake_end - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(data)) + data
                )
            await session.ready()

        grant_task = asyncio.create_task(grant())
        session._ready_task = grant_task  # noqa: SLF001 - One factory-owned initial reader; terminal never races it.
        cancelling = asyncio.create_task(cancel.wait())
        try:
            done, _ = await asyncio.wait(
                (grant_task, cancelling), return_when=asyncio.FIRST_COMPLETED
            )
            if cancelling in done and cancel.is_set() and not grant_task.done():
                # Only this already-authenticated native channel; never wait a journal ACK.
                await session.send_cancel()
            await asyncio.shield(grant_task)
        except BaseException:
            self.hold()
            with suppress(BaseException):
                await session.aclose()
            raise
        else:
            return session
        finally:
            cancelling.cancel()
            await asyncio.gather(cancelling, return_exceptions=True)
            if not grant_task.done():
                grant_task.cancel()
                await asyncio.gather(grant_task, return_exceptions=True)

    async def start_call(
        self,
        call: BoundCall,
        rendered: RenderedPrompt | None,
        binding: AccountBinding | None = None,
        *,
        accounts: AccountBindingPort | None = None,
    ) -> HelperSession:
        data = _request(call, rendered, binding)
        duration = call.profile.outer_timeout_ms
        if duration is None:
            raise HelperHeldError("CLI outer timeout absent")
        if call.request.kind.value == "VERSION":
            return await self._start(data, HandoffKind.CALL, duration)
        if accounts is None:
            raise HelperHeldError("authenticated account owner unavailable")
        if await accounts.for_call(call) != binding:
            raise HelperHeldError("account call context changed before connect")

        async def revalidate() -> None:
            if (
                await accounts.revalidate(binding, call.profile, call=call) != binding
                or _request(call, rendered, binding) != data
            ):
                raise _LocalContextMismatchError("account call context changed before send")

        return await self._start(data, HandoffKind.CALL, duration, revalidate)

    async def start_login(
        self,
        profile: LaunchProfile,
        binding: AccountBinding | None = None,
        *,
        accounts: AccountBindingPort | None = None,
    ) -> HelperSession:
        if type(profile) is not LaunchProfile:
            raise HelperError("invalid login profile")
        profile.require_ready()
        row = profile.login
        if row is None or not row.url_hosts or not row.argv:
            raise HelperHeldError("captured frozen login command unavailable")
        row.__post_init__()
        context = validate_account_binding(binding, profile)
        if accounts is None or binding is None:
            raise HelperHeldError("authenticated account owner unavailable")
        data = _encode({"helper_mode": "LOGIN", "provider": profile.provider, **context})
        if await accounts.bind(profile, binding.account_id) != binding:
            raise HelperHeldError("account login context changed before connect")

        async def revalidate() -> None:
            current = await accounts.revalidate(binding, profile)
            profile.require_ready()
            row.__post_init__()
            if current != binding or validate_account_binding(binding, profile) != context:
                raise _LocalContextMismatchError("account login context changed before send")

        return await self._start(data, HandoffKind.PTY, row.ttl_ms, revalidate)

    async def start_status(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1,
        binding: StatusBinding,
        *,
        accounts: StatusBindingPort,
    ) -> HelperSession:
        # All preparation before _start is a known no-credential-request path.
        try:
            validate_status_binding(binding, profile, request)
            profile.frozen_command("STATUS")
            async with asyncio.timeout(self.frame_timeout_ms / 1000):
                current = await accounts.for_status(
                    profile,
                    request.account_id,
                    request.session_id,
                    request.operation_id,
                    request.context_sha256,
                )
            if current != binding:
                raise StatusNotStartedError("STATUS context changed before connect")
            remaining = (binding.expires_mono_ns - now(self.clock)) // _MILLISECONDS
            if profile.outer_timeout_ms is None or remaining <= 0:
                raise StatusNotStartedError("STATUS deadline unavailable")
            duration = min(profile.outer_timeout_ms, _MAX_TIMEOUT_MS, remaining)
            data = _encode(
                {
                    "helper_mode": "CALL",
                    "provider": profile.provider,
                    "kind": "STATUS",
                    "system": "",
                    "prompt": "",
                    "schema_id": "",
                    "schema": "",
                    "timeout_ms": duration,
                    "helper_version": 2,
                    "account_id": request.account_id,
                    "context_ref": binding.context_ref,
                    "context_sha256": request.context_sha256,
                }
            )
        except (ValueError, OSError):
            raise StatusNotStartedError(
                "STATUS preflight refused before credential request"
            ) from None

        async def revalidate() -> None:
            # _grant calls this only after native Root auth, BEFORE sock_sendall.
            try:
                checked = await accounts.revalidate_status(binding, profile)
                if checked != binding or now(self.clock) >= binding.expires_mono_ns:
                    raise StatusNotStartedError("STATUS context changed after authentication")
            except (ValueError, OSError):
                raise StatusNotStartedError("STATUS local no-write fence refused") from None

        return await self._start(data, HandoffKind.CALL, duration, revalidate)

    async def start_current_status(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV2,
        binding: StatusBindingV2,
        *,
        accounts: StatusBindingPortV2,
    ) -> HelperSession:
        # All preparation before _start is a known no-credential-request path.
        try:
            validate_status_binding_v2(binding, profile, request)
            profile.frozen_command("STATUS")
            async with asyncio.timeout(self.frame_timeout_ms / 1000):
                current = await accounts.for_current_status(profile, request)
            if current != binding:
                raise StatusNotStartedError("STATUS context changed before connect")
            remaining = (binding.expires_mono_ns - now(self.clock)) // _MILLISECONDS
            if profile.outer_timeout_ms is None or remaining <= 0:
                raise StatusNotStartedError("STATUS deadline unavailable")
            duration = min(profile.outer_timeout_ms, _MAX_TIMEOUT_MS, remaining)
            data = _encode(
                {
                    "helper_mode": "CALL",
                    "provider": profile.provider,
                    "kind": "STATUS",
                    "system": "",
                    "prompt": "",
                    "schema_id": "",
                    "schema": "",
                    "timeout_ms": duration,
                    "helper_version": 2,
                    "account_id": request.account_id,
                    "context_ref": binding.context_ref,
                    "context_sha256": request.context_sha256,
                }
            )
        except (ValueError, OSError):
            raise StatusNotStartedError(
                "STATUS preflight refused before credential request"
            ) from None

        async def revalidate() -> None:
            # _grant calls this only after native Root auth, BEFORE sock_sendall.
            try:
                checked = await accounts.revalidate_current_status(binding, profile)
                if checked != binding or now(self.clock) >= binding.expires_mono_ns:
                    raise StatusNotStartedError("STATUS context changed after authentication")
            except (ValueError, OSError):
                raise StatusNotStartedError("STATUS local no-write fence refused") from None

        return await self._start(data, HandoffKind.CALL, duration, revalidate)


@dataclass(frozen=True, slots=True)
class OwnedAccountOperationResult:
    """Immutable DATA; only its actual HelperClient registry grants completion provenance."""

    provider: str
    raw: bytes


@dataclass(frozen=True, slots=True)
class OwnedRetainedAccountOperationResult:
    """DATA only; private native LOOKUP registry never participates in clean completion."""

    request: account_wire.AccountOperationRequest
    claim_hash: str
    raw: bytes
    deadline_ns: int
    generation: int


class AccountOperationSession:
    """One native Root connection; no caller-created terminal can enter its result registry."""

    def __init__(self) -> None:
        raise HelperHeldError("actual account operation session factory required")

    def _initialize(
        self,
        client: HelperClient,
        connection: socket.socket,
        request: account_wire.AccountOperationRequest,
        claim_hash: str,
        deadline: int,
        generation: int,
        domain: tuple[str, str],
    ) -> None:
        self.client, self.connection, self.request = client, connection, request
        self._peer = _peer_credentials(connection)
        authenticate_root(connection)
        self._claim_hash, self._deadline, self._generation = claim_hash, deadline, generation
        self._domain = domain
        self._ready_deadline = min(
            deadline, now(client.clock) + client.frame_timeout_ms * _MILLISECONDS
        )
        self._last = now(client.clock)
        self._waiter: asyncio.Task[OwnedAccountOperationResult] | None = None
        self._ready_task: asyncio.Task[None] | None = None
        self._first: bytes | None = None
        self._cancel_sent = self._complete = False

    def _check(self, *, cleanup: bool = False) -> int:
        value = now(self.client.clock)
        end = (
            self._deadline + self.client.cleanup_timeout_ms * _MILLISECONDS
            if cleanup
            else self._ready_deadline
        )
        if value < self._last or value >= end or _peer_credentials(self.connection) != self._peer:
            raise HelperHeldError("account operation peer, rollback or deadline refused")
        self._last = value
        return end

    async def _body(self, *, cleanup: bool = False) -> bytes:
        end = self._check(cleanup=cleanup)
        size = _LENGTH.unpack(await _read_exact(self.connection, 4, end, self.client.clock))[0]
        if not 0 < size <= account_wire.MAX_BYTES:
            raise HelperHeldError("account operation Root frame bound refused")
        data = await _read_exact(self.connection, size, end, self.client.clock)
        self._check(cleanup=cleanup)
        account_wire.decode(data)
        return data

    async def ready(self) -> None:
        data = await self._body()
        row = account_wire.decode(data)
        if row.get("format") == "helper.account-operation.exit.v1":
            observed = account_wire.terminal(data, self.request, self._claim_hash)
            account_wire.require(
                condition=observed["disposition"] == "REFUSED"
                and observed["effect"] == "NONE_PROVEN"
                and observed["cleanup"] == "NOT_STARTED"
                and observed["root_claim_id"] is None
                and not observed["phases"]
            )
            self._first = data
            return
        account_wire.fields(row, {"format", "operation_id", "start_nonce"})
        if row != {
            "format": "helper.account-operation.ready.v1",
            "operation_id": self.request.operation_id,
            "start_nonce": self.request.start_nonce,
        }:
            raise HelperHeldError("account operation ready correlation refused")

    def _accept(
        self, data: bytes, row: dict[str, object], identity: ContextIdentity
    ) -> OwnedAccountOperationResult:
        if self not in self.client._account_sessions:  # noqa: SLF001 - Exact same-client factory identity, not caller DATA.
            raise HelperHeldError("actual account operation session owner required")
        if row["disposition"] == "COMPLETED" and self._last >= self._deadline:
            raise HelperHeldError("account operation completed beyond original deadline")
        if not self.client._identity_owner_current(self._generation):  # noqa: SLF001 - Same-module native client/session generation.
            raise HelperHeldError("account operation native owner retired")
        if (identity.boot_id, identity.time_namespace) != self._domain:
            raise HelperHeldError("account operation native Clock domain changed")
        public = {
            **row,
            "format": "brain.account-operation.result.v1",
            "root_terminal_sha256": hashlib.sha256(data).hexdigest(),
        }
        result = OwnedAccountOperationResult(
            self.request.provider_id, account_wire.canonical(public)
        )
        if self.request.provider_id in self.client._account_results:  # noqa: SLF001 - Same-module native result custody.
            raise HelperHeldError("account operation prior completion retained")
        self.client._account_results[self.request.provider_id] = result  # noqa: SLF001 - Only this native terminal+EOF path records provenance.
        self._complete = True  # Protocol terminal+EOF, not a clean physical-effect assertion.
        if row["cleanup"] == "UNCONFIRMED":
            self.client.hold()
        return result

    async def _terminal(self) -> OwnedAccountOperationResult:
        try:
            data = self._first if self._first is not None else await self._body(cleanup=True)
            row = account_wire.terminal(data, self.request, self._claim_hash)
            end = self._check(cleanup=True)
            await _closed(self.connection, self._peer, end, self.client.clock)
            self._check(cleanup=True)
            identity = await self.client.measure()
            self._check(cleanup=True)
            result = self._accept(data, row, identity)
        except BaseException:
            self.client.hold()
            raise
        else:
            return result

    async def wait_complete(self) -> OwnedAccountOperationResult:
        if self._ready_task is None:
            raise HelperHeldError("actual account operation initial reader required")
        await asyncio.shield(self._ready_task)
        if self._waiter is None:
            self._waiter = asyncio.create_task(self._terminal())
        return await asyncio.shield(self._waiter)

    async def send_cancel(self) -> None:
        if (
            self not in self.client._account_sessions  # noqa: SLF001 - Exact same-module native factory membership.
            or _peer_credentials(self.connection) != self._peer
        ):
            raise HelperHeldError("actual account operation cancellation channel required")
        authenticate_root(self.connection)
        if not self._complete and not self._cancel_sent:
            self._cancel_sent = True
            try:
                async with asyncio.timeout(self.client.cleanup_timeout_ms / 1000):
                    await asyncio.get_running_loop().sock_sendall(self.connection, b"C")
            except BrokenPipeError:
                pass  # Only actual terminal+EOF can confirm cleanup.

    async def cancel_and_wait(self) -> OwnedAccountOperationResult:
        await self.send_cancel()
        try:
            async with asyncio.timeout(self.client.cleanup_timeout_ms / 1000):
                return await self.wait_complete()
        except BaseException:
            self.client.hold()
            raise

    async def aclose(self) -> None:
        try:
            if not self._complete:
                await self.cancel_and_wait()
        finally:
            self.client._account_sessions.discard(self)  # noqa: SLF001 - Retire exactly this owned session.
            self.connection.close()
            if self._waiter is not None and not self._waiter.done():
                self._waiter.cancel()
                await asyncio.gather(self._waiter, return_exceptions=True)
