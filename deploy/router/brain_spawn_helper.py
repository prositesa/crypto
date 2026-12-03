# IMAGE is an existing standalone script namespace, not an importable product package.
# ruff: noqa: INP001
"""Root IMAGE process/pipe/PTY boundary (SI6A 4.7).

Owner: .cache/si-design/PLAN.md 4.7, SI6A; brain PLAN B10.
The entry point loads only a root-owned installed policy/release. The SF1 installer
and genuine approved CLI pins remain prerequisites; IPC never supplies that authority.
This component neither attests answers nor implements ExecutionPort/slots.

Only the main, single-threaded long-lived root process may call serve_connection.
The private child bridge requires a root-owned sealed descriptor inherited from
that parent; its argv alone cannot authorize an exec. It rechecks parent death
and credentials after setpriv's UID/GID changes, before the final absolute exec.
"""

from __future__ import annotations

import array
import ctypes
import fcntl
import importlib.util
import json
import os
import re
import select
import shutil
import signal
import socket
import stat
import struct
import sys
import tempfile
import termios
import threading
import time
from contextlib import suppress
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn, Protocol, cast

if TYPE_CHECKING:
    from types import FrameType

ATTESTD_UID: Final = 1120
MAX_ACCOUNT_ENTRIES: Final = 4
MAX_REQUEST_BYTES: Final = 524288
RSS_CAP_BYTES: Final = 1536 * 1024 * 1024
RSS_INTERVAL_NS: Final = 1_000_000_000
TERM_GRACE_NS: Final = 5 * RSS_INTERVAL_NS
CLOUD_CEILING_MS: Final = 300000
SIGN_IN_TTL_MS: Final = 900000
ARG_BYTES_LIMIT: Final = 126976
_FILE_MODE: Final = 0o640
_INPUT_MODE: Final = 0o750
_PRIVATE_MODE: Final = 0o700
_RUN_MODE: Final = 0o711
_OWNER_MODE: Final = 0o600
_CHILD_UMASK: Final = 0o077
_MAX_CONTEXT: Final = 2 * 1024 * 1024
_PIPE_COUNT: Final = 3
_PIN_LENGTH: Final = 64
_REQUEST_RIGHTS_BYTES: Final = 64
_CHILD_ARG_COUNT: Final = 4
_TIOCGPTN: Final = 0x80045430
_PTY_ROWS: Final = 50
_PTY_COLUMNS: Final = 500
_EXIT_BYTES: Final = 1024
_ACCOUNT_METADATA_BYTES: Final = 8192
_MAX_WORKERS: Final = 3
_REQUEST_TIMEOUT_MS: Final = 5000
_SOCKET_MODE: Final = 0o660
_WAIT_STATUS_MAX: Final = 65535
_STATUS_LOW_MASK: Final = 0xFF
_STATUS_SIGNAL_MASK: Final = 0x7F
_WORKER_GRACE_NS: Final = 3 * TERM_GRACE_NS + RSS_INTERVAL_NS
_UCRED: Final = struct.Struct("3i")
_LENGTH: Final = struct.Struct("!I")
_UID_NOTICE: Final = struct.Struct("=I")
_CLOCK_LIMIT_COUNT: Final = 2
_METADATA_NOTICE_BYTES: Final = 65
_CLOCK_VERSION: Final = 2
_CLOCK_NONCE: Final = re.compile(r"[0-9a-f]{64}")
_CLOCK_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_CLOCK_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_CLOCK_MAX_INTEGER: Final = 2**63 - 1
_READY: Final = b"R"
_PTY_READY: Final = b"P"
_REFUSAL: Final = b"F"
_ACK_UID: Final = b"A"
_FAILED: Final = b"E"
_EXEC_FAILED: Final = b"X"
_CANCEL: Final = b"C"
_NANOSECONDS: Final = 1_000_000_000
_MILLISECONDS: Final = 1_000_000
_PR_GET_PDEATHSIG: Final = 2
_PR_GET_NO_NEW_PRIVS: Final = 39
_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE
_UIDS: Final = {
    "claude_cli": 1101,
    "agy_cli": 1102,
    "codex_cli": 1103,
    "grok_cli": 1104,
    "copilot_cli": 1105,
    "kimi_cli": 1106,
    "vibe_cli": 1107,
    "ollama": 1109,
}
_TOOLS: Final = (Path("/usr/bin/setpriv"), Path("/usr/bin/prlimit"))


class HelperError(Exception):
    """Fixed, data-free refusal of the IMAGE boundary."""


class HeldError(HelperError):
    """Trusted root composition or an actual release prerequisite is absent."""


class NotSignedInError(HelperError):
    """The declared authentication file is absent; no sign-in fact is fabricated."""


class AccountMetadataRefusedError(HelperError):
    """Declared account metadata failed root custody admission."""


class CleanupFailedError(HelperError):
    """Typed marker whose cause preserves an actual owned cleanup failure."""


class WorkerShutdownError(HelperError):
    """A root daemon stop asks the worker to unwind its owned cleanup."""


class RefusalCode(StrEnum):
    NOT_SIGNED_IN = "NOT_SIGNED_IN"
    ACCOUNT_METADATA_REFUSED = "ACCOUNT_METADATA_REFUSED"
    PROFILE_HELD = "PROFILE_HELD"
    SPAWN_FAILED = "SPAWN_FAILED"
    FAILED = "FAILED"


class SpawnFailedError(HelperError):
    """Actual target execve failed after READY; the original owner still reaps it.

    The child reference grants no process authority to a caller. Its wait status
    remains None until the unchanged finish-stage owner confirms retirement.
    """

    def __init__(self, child: _Child) -> None:
        super().__init__("restricted target exec failed")
        self.child = child


class FailureCode(StrEnum):
    EXECUTION_FAILED = "EXECUTION_FAILED"
    CLEANUP_FAILED = "CLEANUP_FAILED"


class RemoteRefusalError(HelperError):
    def __init__(self, code: RefusalCode, cleanup: str) -> None:
        super().__init__("IMAGE refused the launch")
        self.code = code
        self.cleanup = cleanup


class RemoteFailureError(HelperError):
    def __init__(
        self, code: FailureCode, wait_status: int | None, peak_rss_bytes: int, cleanup: str
    ) -> None:
        super().__init__("IMAGE execution or cleanup failed")
        self.code = code
        self.wait_status = wait_status
        self.peak_rss_bytes = peak_rss_bytes
        self.cleanup = cleanup


class ClockPort(Protocol):
    def monotonic_ns(self) -> int:
        """Return actual monotonic nanoseconds; never caller request time."""


class MonotonicClock:
    def monotonic_ns(self) -> int:
        # IMAGE cannot import a mutable product package for root process authority.
        return time.monotonic_ns()  # noqa: TID251 - standalone IMAGE clock adapter.


class HomeCustody(Protocol):
    """Actual root-owned held directory/catalog proof, never an IPC trust flag."""

    home: Path
    cli_uid: int

    def check(self) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class Launch:
    """Root policy projection, never decoded from the untrusted IPC request."""

    provider: str
    cli_uid: int
    binary: Path
    home: Path
    tree_sha256: str | None
    timeout_ms: int | None
    account: tuple[AccountEntry, ...] = ()
    mode: str = "CALL"
    kind: str = "FINAL"
    model: str = ""
    system: bytes = b""
    prompt: bytes = b""
    schema: bytes = b""
    protocol_version: int = 0
    account_context: object | None = None
    home_custody: HomeCustody | None = None


@dataclass(frozen=True, slots=True)
class RunPaths:
    run: Path
    inputs: Path
    temporary: Path
    cwd: Path


@dataclass(frozen=True, slots=True)
class Invocation:
    """Rendered by the trusted table owner, with no inherited environment."""

    argv: tuple[str, ...]
    env: tuple[tuple[str, str], ...]
    system: bytes
    prompt: bytes
    schema: bytes


class RootPolicy(Protocol):
    """SF1/table port held by IMAGE root, not a remote trust flag.

    verify_tree must do the actual approved release/tree check on every launch;
    a populated Launch.tree_sha256 by itself is not verification. The sibling
    concrete policy requires the IMAGE installer's protected approved table.
    """

    def resolve(self, request: bytes) -> Launch: ...

    def verify_tree(self, launch: Launch) -> None: ...

    def render(self, launch: Launch, paths: RunPaths) -> Invocation: ...


@dataclass(frozen=True, slots=True)
class Exit:
    reason: str
    wait_status: int
    peak_rss_bytes: int
    cleanup: str = "COMPLETE"
    protocol_version: int = 0


@dataclass(frozen=True, slots=True)
class ClockObservation:
    """Metadata only: no child, wait status, cleanup assertion or descriptor rights."""

    nonce: str
    peer_pid: int
    peer_uid: int
    peer_start_ticks: int
    boot_id: str
    time_namespace: str
    measured_mono_ns: int
    peer_proc_dev: int
    peer_proc_ino: int
    peer_ns_dev: int
    peer_ns_ino: int

    def __post_init__(self) -> None:
        positive = (self.peer_pid, self.peer_start_ticks, self.peer_proc_ino, self.peer_ns_ino)
        nonnegative = (self.measured_mono_ns, self.peer_proc_dev, self.peer_ns_dev)
        if (
            type(self.nonce) is not str
            or _CLOCK_NONCE.fullmatch(self.nonce) is None
            or type(self.peer_uid) is not int
            or self.peer_uid != ATTESTD_UID
            or type(self.boot_id) is not str
            or _CLOCK_BOOT.fullmatch(self.boot_id) is None
            or type(self.time_namespace) is not str
            or _CLOCK_DOMAIN.fullmatch(self.time_namespace) is None
            or any(
                type(value) is not int or not 0 < value <= _CLOCK_MAX_INTEGER for value in positive
            )
            or any(
                type(value) is not int or not 0 <= value <= _CLOCK_MAX_INTEGER
                for value in nonnegative
            )
        ):
            raise HeldError("native IMAGE clock observation refused")

    def payload(self) -> dict[str, object]:
        self.__post_init__()
        return {
            "helper_reply": "CLOCK",
            "helper_version": _CLOCK_VERSION,
            "nonce": self.nonce,
            "peer_pid": self.peer_pid,
            "peer_uid": self.peer_uid,
            "peer_start_ticks": self.peer_start_ticks,
            "boot_id": self.boot_id,
            "time_namespace": self.time_namespace,
            "measured_mono_ns": self.measured_mono_ns,
            "peer_proc_dev": self.peer_proc_dev,
            "peer_proc_ino": self.peer_proc_ino,
            "peer_ns_dev": self.peer_ns_dev,
            "peer_ns_ino": self.peer_ns_ino,
        }


@dataclass(frozen=True, slots=True)
class Handoff:
    kind: str
    descriptors: tuple[int, ...]


@dataclass(slots=True)
class _Child:
    pid: int
    ready: int
    stdio: tuple[int, ...]
    deadline: int
    wait_status: int | None = None
    cli_uid: int | None = None
    peak_rss_bytes: int = 0
    control_consumed: bool = False


@dataclass(slots=True)
class _Exchange:
    version: int
    authenticated: bool = False
    granted: bool = False
    interactive: bool = False
    cleanup_failed: bool = False
    receipt_started: bool = False
    child: _Child | None = None
    metadata: bool = False
    request_received: bool = False


class ClockOperation(Protocol):
    @property
    def closed(self) -> bool: ...
    @property
    def descriptors(self) -> tuple[int, ...]: ...
    def abort(self) -> None: ...
    def poll(self) -> ClockObservation | None: ...


class _WorkerPhase(StrEnum):
    WAITING_UID = "WAITING_UID"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    NO_LAUNCH = "NO_LAUNCH"
    METADATA = "METADATA"


@dataclass(slots=True)
class _WorkerLease:
    control: socket.socket
    uid: int | None = None
    phase: _WorkerPhase = _WorkerPhase.WAITING_UID
    peer: tuple[int, int, int] | None = None
    deadline: int | None = None
    cleanup_deadline: int | None = None
    operation: ClockOperation | None = None
    nonce: str | None = None
    wait_status: int | None = None
    metadata_failed: bool = False
    metadata_sent: bool = False
    cleanup_timeout_ns: int | None = None
    cleanup_started: bool = False


def _policy_version(policy: RootPolicy | None) -> int:
    value = getattr(policy, "protocol_version", 0)
    if type(value) is not int or value not in {0, 1}:
        raise HelperError("unsupported IMAGE protocol version")
    return value


def _cleanup_group(primary: BaseException, cleanup: BaseException) -> BaseExceptionGroup:
    marker = CleanupFailedError("IMAGE owned cleanup failed")
    marker.__cause__ = cleanup
    return BaseExceptionGroup("IMAGE operation and cleanup failed", [primary, marker])


def _contains_cleanup_failure(error: BaseException) -> bool:
    if isinstance(error, CleanupFailedError):
        return True
    return isinstance(error, BaseExceptionGroup) and any(
        _contains_cleanup_failure(item) for item in error.exceptions
    )


def _now(clock: ClockPort) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or value < 0:
        raise HelperError("invalid root monotonic clock")
    return value


def _seconds(remaining: int) -> float:
    return max(0, remaining) / _NANOSECONDS


def _inherit(descriptor: int, *, enabled: bool) -> None:
    os.set_inheritable(descriptor, enabled)


def _close(fds: tuple[int, ...] | list[int]) -> None:
    for descriptor in fds:
        try:
            os.close(descriptor)
        except OSError:
            continue


def _root_main() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise HelperError("IMAGE root required")
    if signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
        raise HelperError("IMAGE owns child reaping; SIGCHLD default required")
    if (
        threading.active_count() != 1
        or threading.current_thread() is not threading.main_thread()
        or len(list(Path("/proc/self/task").iterdir())) != 1
    ):
        raise HelperError("IMAGE main single-threaded parent required")


def _peer(connection: socket.socket) -> tuple[int, int, int]:
    if connection.family != socket.AF_UNIX or connection.type != socket.SOCK_STREAM:
        raise HelperError("local stream required")
    pid, uid, gid = _UCRED.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    )
    if uid != ATTESTD_UID or pid <= 0:
        raise HelperError("attestd peer required")
    return pid, uid, gid


@dataclass(frozen=True, slots=True)
class AccountEntry:
    kind: str
    path: str
    modes: frozenset[int]

    def __post_init__(self) -> None:
        if self.kind not in {"dir", "file"}:
            raise HelperError("invalid account entry kind")
        if (
            type(self.path) is not str
            or not self.path
            or self.path == ".."
            or self.path.startswith(("/", "../"))
            or "/../" in self.path
            or self.path.endswith("/..")
            or "\x00" in self.path
        ):
            raise HelperError("account entry path must be plain and relative")
        if type(self.modes) is not frozenset or not self.modes:
            raise HelperError("invalid account entry modes")
        if self.kind == "dir":
            allowed = {0o700, 0o711, 0o755} if self.path == "." else {0o700}
        else:
            allowed = {0o400, 0o600}
        if any(type(mode) is not int for mode in self.modes) or not self.modes <= allowed:
            raise HelperError("account entry mode is wider than the custody modes")


def _entry_refusal(
    details: os.stat_result | None,
    entry: AccountEntry,
    uid: int,
    *,
    ancestor: bool = False,
) -> str | None:
    if type(uid) is not int or uid < 0 or (uid == 0 and not ancestor):
        return "account_uid"
    kind = "ancestor" if ancestor else "auth" if entry.kind == "file" else "account_dir"
    if details is None:
        reason = "missing"
    elif stat.S_ISLNK(details.st_mode):
        reason = "symlink"
    elif (ancestor or entry.kind == "dir") and not stat.S_ISDIR(details.st_mode):
        reason = "not_dir"
    elif entry.kind == "file" and not stat.S_ISREG(details.st_mode):
        reason = "not_file"
    else:
        owner = 0 if ancestor else uid
        # The pinned ancestor union rejects a foreign owner first. Private account
        # entries follow the provider oracle: kind, then mode, then ownership.
        if ancestor and details.st_uid != owner:
            reason = "owner"
        elif stat.S_IMODE(details.st_mode) not in entry.modes:
            reason = "mode"
        elif details.st_uid != owner:
            reason = "owner"
        else:
            return None
    return f"{kind}_{reason}"


def _ancestor_refusal(path: Path) -> str | None:
    entry = AccountEntry("dir", ".", frozenset({0o711, 0o755}))
    for parent in reversed(path.parents):
        try:
            details = parent.lstat()
        except FileNotFoundError:
            details = None
        except OSError:
            return "ancestor_read_error"
        refusal = _entry_refusal(details, entry, 0, ancestor=True)
        if refusal is not None:
            return refusal
    return None


def _root_parents(path: Path) -> None:
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise HelperError("absolute normalized path required")
    refusal = _ancestor_refusal(path)
    if refusal is not None:
        raise HelperError("unprotected IMAGE ancestor")


def _home_refusal(home: Path, uid: int) -> str | None:
    refusal = _ancestor_refusal(home)
    if refusal is not None:
        return refusal
    directory = AccountEntry("dir", ".", frozenset({0o700}))
    try:
        details = home.lstat()
    except FileNotFoundError:
        details = None
    except OSError:
        return "account_dir_read_error"
    return _entry_refusal(details, directory, uid)


def _custody_refusal(home: Path, uid: int, custody: HomeCustody) -> str | None:
    try:
        custody.check()
    except (ValueError, OSError):
        return "account_dir_custody_refused"
    return None if (custody.home, custody.cli_uid) == (home, uid) else "account_dir_custody_refused"


def _account_refusal(
    home: Path, entries: tuple[AccountEntry, ...], uid: int, *, custody: HomeCustody | None = None
) -> str | None:
    if len(entries) > MAX_ACCOUNT_ENTRIES:
        raise HelperError("invalid account entry list")
    if type(uid) is not int or uid <= 0:
        return "account_uid"
    if not home.is_absolute() or home != Path(os.path.normpath(str(home))):
        raise HelperError("absolute normalized account home required")
    refusal = _home_refusal(home, uid) if custody is None else _custody_refusal(home, uid, custody)
    if refusal is not None:
        return refusal
    parent = "."
    for index, entry in enumerate(entries):
        if type(entry) is not AccountEntry:
            raise HelperError("invalid account entry type")
        last = index == len(entries) - 1
        if (entry.kind == "file") != last:
            raise HelperError("the account auth file must be last")
        if str(Path(entry.path).parent) != parent:
            raise HelperError("account entries must form one chain")
        try:
            details = (home / entry.path).lstat()
        except FileNotFoundError:
            details = None
        except OSError:
            return "auth_read_error" if last else "account_dir_read_error"
        refusal = _entry_refusal(details, entry, uid)
        if refusal is not None:
            return refusal
        parent = entry.path
    return None


def _require_account(launch: Launch) -> None:
    if launch.account:
        refusal = _account_refusal(
            launch.home, launch.account, launch.cli_uid, custody=launch.home_custody
        )
        if refusal == "auth_missing":
            raise NotSignedInError(refusal)
        if refusal is not None:
            raise AccountMetadataRefusedError(refusal)


def _root_file(path: Path) -> None:
    _root_parents(path)
    details = path.lstat()
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or details.st_mode & 0o022
        or details.st_nlink != 1
    ):
        raise HelperError("unprotected IMAGE file")


_OLLAMA_CPU_BINARY: Final = Path("/data/bin/ollama/0.40.3/bin/ollama")
_OLLAMA_IMMUTABLE_MODE: Final = 0o555


def _ollama_cpu_launch(launch: Launch) -> bool:
    return (
        type(launch) is Launch
        and launch.provider == "ollama"
        and launch.binary == _OLLAMA_CPU_BINARY
    )


def _ollama_cli_file(launch: Launch, policy: RootPolicy | None) -> None:
    """Only an actual trusted installed-tree check admits immutable CPU ancestors."""
    if policy is None:
        raise HeldError("Ollama installed tree proof required")
    policy.verify_tree(launch)
    path = launch.binary
    if not path.is_absolute() or path != Path(os.path.normpath(str(path))):
        raise HelperError("absolute normalized path required")
    immutable = {path.parent, path.parent.parent}
    legacy = AccountEntry("dir", ".", frozenset({0o711, 0o755}))
    for parent in reversed(path.parents):
        details = parent.lstat()
        if parent in immutable:
            if (
                not stat.S_ISDIR(details.st_mode)
                or details.st_uid != 0
                or stat.S_IMODE(details.st_mode) != _OLLAMA_IMMUTABLE_MODE
            ):
                raise HelperError("unprotected immutable Ollama ancestor")
        elif _entry_refusal(details, legacy, 0, ancestor=True) is not None:
            raise HelperError("unprotected IMAGE ancestor")
    details = path.lstat()
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or stat.S_IMODE(details.st_mode) != _OLLAMA_IMMUTABLE_MODE
        or details.st_nlink != 1
    ):
        raise HelperError("unprotected IMAGE file")


def _directory(path: Path, uid: int, mode: int) -> None:
    _root_parents(path)
    details = path.lstat()
    if (
        not stat.S_ISDIR(details.st_mode)
        or details.st_uid != uid
        or stat.S_IMODE(details.st_mode) != mode
    ):
        raise HelperError("unprotected IMAGE directory")


def _require_home(launch: Launch) -> None:
    custody = launch.home_custody
    if custody is None:
        if launch.account_context is not None:
            raise HeldError("leased account HOME proof required")
        _directory(launch.home, launch.cli_uid, _PRIVATE_MODE)
        return
    if custody.home != launch.home or custody.cli_uid != launch.cli_uid:
        raise AccountMetadataRefusedError("account HOME proof differs from launch")
    try:
        custody.check()
    except (OSError, ValueError):
        raise AccountMetadataRefusedError("account HOME custody refused") from None


def _launch_selection(launch: Launch, *, policy: RootPolicy | None = None) -> int:
    if type(launch) is not Launch or _UIDS.get(launch.provider) != launch.cli_uid:
        raise HelperError("invalid trusted provider binding")
    pin = launch.tree_sha256
    timeout = launch.timeout_ms
    if pin is None or timeout is None:
        raise HeldError("release pin and timeout required")
    if (
        type(pin) is not str
        or len(pin) != _PIN_LENGTH
        or any(character not in "0123456789abcdef" for character in pin)
        or type(timeout) is not int
        or launch.mode not in {"CALL", "LOGIN", "LOGOUT", "REMOVE"}
        or not 0 < timeout <= (SIGN_IN_TTL_MS if launch.mode != "CALL" else CLOUD_CEILING_MS)
    ):
        raise HelperError("invalid trusted launch prerequisite")
    try:
        if _ollama_cpu_launch(launch):
            _ollama_cli_file(launch, policy)
        else:
            _root_file(launch.binary)
    except FileNotFoundError:
        raise HeldError("approved CLI is not installed") from None
    return timeout


def _launch(launch: Launch, *, policy: RootPolicy | None = None) -> int:
    timeout = (
        _launch_selection(launch, policy=policy)
        if _ollama_cpu_launch(launch)
        else _launch_selection(launch)
    )
    try:
        _require_home(launch)
    except (HelperError, OSError):
        raise AccountMetadataRefusedError("account directory custody refused") from None
    _require_account(launch)
    return timeout


def _receive_request(connection: socket.socket, clock: ClockPort, deadline: int) -> bytes:
    header = _receive_bytes(connection, _LENGTH.size, clock, deadline)
    length = _LENGTH.unpack(header)[0]
    if not 0 < length <= MAX_REQUEST_BYTES:
        raise HelperError("invalid request length")
    return _receive_bytes(connection, length, clock, deadline)


def _receive_bytes(connection: socket.socket, count: int, clock: ClockPort, deadline: int) -> bytes:
    result = bytearray()
    while len(result) < count:
        remaining = deadline - _now(clock)
        if remaining <= 0 or not select.select([connection], [], [], _seconds(remaining))[0]:
            raise HelperError("request deadline")
        data, ancillary, flags, _ = connection.recvmsg(
            count - len(result), socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
        )
        descriptors = _extract_rights(ancillary)
        _close(descriptors)
        if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC) or not data:
            raise HelperError("invalid request transport")
        result.extend(data)
    return bytes(result)


def _extract_rights(ancillary: list[tuple[int, int, bytes]]) -> list[int]:
    result: list[int] = []
    for level, kind, data in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            values = array.array("i")
            values.frombytes(data[: len(data) - len(data) % values.itemsize])
            result.extend(values)
    return result


def _pipe_directions(descriptors: tuple[int, ...]) -> None:
    if len(descriptors) != _PIPE_COUNT or len(set(descriptors)) != _PIPE_COUNT:
        raise HelperError("exactly three distinct pipes required")
    identities: set[tuple[int, int]] = set()
    for descriptor, mode in zip(descriptors, (os.O_WRONLY, os.O_RDONLY, os.O_RDONLY), strict=True):
        details = os.fstat(descriptor)
        identities.add((details.st_dev, details.st_ino))
        if (
            not stat.S_ISFIFO(details.st_mode)
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != mode
        ):
            raise HelperError("invalid pipe direction or type")
        _inherit(descriptor, enabled=False)
    if len(identities) != _PIPE_COUNT:
        raise HelperError("duplicate pipe identity")


def _rights_message(payload: bytes, ancillary: list[tuple[int, int, bytes]], flags: int) -> None:
    if (
        payload != _READY
        or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
        or len(ancillary) != 1
        or ancillary[0][:2] != (socket.SOL_SOCKET, socket.SCM_RIGHTS)
    ):
        raise HelperError("invalid descriptor message")


def receive_stdio(connection: socket.socket) -> tuple[int, int, int]:
    """Receive owned descriptors; every unexpected descriptor is closed.

    The future attestd adapter must authenticate the IMAGE server separately.
    This primitive validates descriptor custody, not the server's authority.
    """
    payload, ancillary, flags, _ = connection.recvmsg(
        1, socket.CMSG_SPACE(_PIPE_COUNT * array.array("i").itemsize), socket.MSG_CMSG_CLOEXEC
    )
    descriptors = _extract_rights(ancillary)
    try:
        _rights_message(payload, ancillary, flags)
        _pipe_directions(tuple(descriptors))
        return descriptors[0], descriptors[1], descriptors[2]
    except BaseException:
        _close(descriptors)
        raise


def _send_stdio(connection: socket.socket, descriptors: tuple[int, int, int]) -> None:
    _pipe_directions(descriptors)
    rights = array.array("i", descriptors)
    if connection.sendmsg([_READY], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) != 1:
        raise HelperError("descriptor handoff failed")


def _pty_descriptor(descriptor: int) -> None:
    # Linux TIOCGPTN succeeds only on a PTY master, not the slave or an arbitrary tty.
    if not stat.S_ISCHR(os.fstat(descriptor).st_mode) or not os.isatty(descriptor):
        raise HelperError("PTY master required")
    fcntl.ioctl(descriptor, _TIOCGPTN, struct.pack("I", 0))
    _inherit(descriptor, enabled=False)


def receive_pty(connection: socket.socket) -> int:
    """Receive one owned PTY master; close every descriptor on malformed custody."""
    payload, ancillary, flags, _ = connection.recvmsg(
        1, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
    )
    descriptors = _extract_rights(ancillary)
    try:
        _pty_message(payload, ancillary, flags, descriptors)
        _pty_descriptor(descriptors[0])
        return descriptors[0]
    except BaseException:
        _close(descriptors)
        raise


def _pty_message(
    payload: bytes,
    ancillary: list[tuple[int, int, bytes]],
    flags: int,
    descriptors: list[int],
) -> None:
    if (
        payload != _PTY_READY
        or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
        or len(ancillary) != 1
        or ancillary[0][:2] != (socket.SOL_SOCKET, socket.SCM_RIGHTS)
        or len(descriptors) != 1
    ):
        raise HelperError("invalid PTY descriptor message")


def _send_pty(connection: socket.socket, descriptor: int) -> None:
    _pty_descriptor(descriptor)
    rights = array.array("i", [descriptor])
    if connection.sendmsg([_PTY_READY], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) != 1:
        raise HelperError("PTY descriptor handoff failed")


def _stage(run_root: Path, uid: int) -> RunPaths:
    _directory(run_root, 0, _RUN_MODE)
    run = Path(tempfile.mkdtemp(prefix="call-", dir=run_root))
    try:
        run.chmod(_RUN_MODE)
        inputs, temporary, cwd = run / "in", run / "tmp", run / "cwd"
        for path in (inputs, temporary, cwd):
            path.mkdir(mode=_PRIVATE_MODE)
        os.chown(inputs, 0, uid)
        inputs.chmod(_INPUT_MODE)
        for path in (temporary, cwd):
            os.chown(path, uid, uid)
        return RunPaths(run, inputs, temporary, cwd)
    except BaseException as primary:
        try:
            shutil.rmtree(run)
        except BaseException as cleanup:  # noqa: BLE001 - preserve actual owned cleanup failure.
            raise _cleanup_group(primary, cleanup) from None
        raise


def _write_input(path: Path, data: bytes, gid: int) -> None:
    if type(data) is not bytes or len(data) > MAX_REQUEST_BYTES:
        raise HelperError("invalid rendered input")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, _FILE_MODE)
    try:
        os.fchown(descriptor, 0, gid)
        os.fchmod(descriptor, _FILE_MODE)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(data)
    finally:
        os.close(descriptor)


def _invocation(invocation: Invocation, launch: Launch, paths: RunPaths) -> None:
    if type(invocation) is not Invocation or type(invocation.argv) is not tuple:
        raise HelperError("invalid trusted invocation")
    for argument in invocation.argv:
        if (
            type(argument) is not str
            or "\x00" in argument
            or len(argument.encode("utf-8")) >= ARG_BYTES_LIMIT
        ):
            raise HelperError("invalid rendered argument")
    if type(invocation.env) is not tuple:
        raise HelperError("invalid trusted environment")
    environment: dict[str, str] = {}
    for name, value in invocation.env:
        if (
            type(name) is not str
            or type(value) is not str
            or not name
            or "=" in name
            or "\x00" in name + value
            or name in environment
            or (name.startswith(("LD_", "PYTHON")) and name != "PYTHONUTF8")
        ):
            raise HelperError("invalid trusted environment")
        environment[name] = value
    if environment.get("HOME") != str(launch.home) or environment.get("TMPDIR") != str(
        paths.temporary
    ):
        raise HelperError("trusted environment path mismatch")
    for name, data in (
        ("system.txt", invocation.system),
        ("prompt.txt", invocation.prompt),
        ("schema.json", invocation.schema),
    ):
        _write_input(paths.inputs / name, data, launch.cli_uid)


def _sealed_context(launch: Launch, paths: RunPaths, invocation: Invocation) -> int:
    data = json.dumps(
        {
            "parent": os.getpid(),
            "uid": launch.cli_uid,
            "binary": str(launch.binary),
            "argv": list(invocation.argv),
            "env": dict(invocation.env),
            "cwd": str(paths.cwd),
        },
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(data) > _MAX_CONTEXT:
        raise HelperError("rendered context exceeds bound")
    descriptor = os.memfd_create("image-exec", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.fchmod(descriptor, _OWNER_MODE)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
        os.lseek(descriptor, 0, os.SEEK_SET)
        fcntl.fcntl(descriptor, fcntl.F_ADD_SEALS, _SEALS)
    except BaseException:
        os.close(descriptor)
        raise
    else:
        return descriptor


def _close_except(retained: set[int]) -> None:
    for entry in Path("/proc/self/fd").iterdir():
        descriptor = int(entry.name)
        if descriptor not in retained:
            _close((descriptor,))


def _child_wrapper(launch: Launch, descriptors: tuple[int, ...], bridge: Path) -> None:
    _restricted_child(launch, descriptors, bridge, pty_mode=False)


def _restricted_child(
    launch: Launch, descriptors: tuple[int, ...], bridge: Path, *, pty_mode: bool = False
) -> None:
    stdin_read, stdout_write, stderr_write, context, notice = descriptors
    try:
        if pty_mode:
            os.setsid()
            fcntl.ioctl(stdin_read, termios.TIOCSCTTY, 0)
        else:
            os.setpgid(0, 0)
        os.umask(_CHILD_UMASK)
        for source, target in zip((stdin_read, stdout_write, stderr_write), (0, 1, 2), strict=True):
            os.dup2(source, target, inheritable=True)
        _close_except({0, 1, 2, context, notice})
        _inherit(context, enabled=True)
        _inherit(notice, enabled=True)
        uid = str(launch.cli_uid)
        argv = (
            str(_TOOLS[0]),
            "--reuid",
            uid,
            "--regid",
            uid,
            "--clear-groups",
            "--bounding-set=-all",
            "--inh-caps=-all",
            "--ambient-caps=-all",
            "--no-new-privs",
            "--pdeathsig",
            "KILL",
            "--",
            str(_TOOLS[1]),
            "--core=0",
            "--nofile=1024",
            "--nproc=512",
            "--fsize=67108864",
            "--",
            str(Path(sys.executable).resolve()),
            "-I",
            "-S",
            str(bridge),
            "--image-child",
            str(context),
            str(notice),
        )
        # Only fixed root-owned wrappers; the trusted invocation is sealed separately.
        os.execve(_TOOLS[0], argv, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})  # noqa: S606
    except BaseException:  # noqa: BLE001 - fork/exec child must exit without root traceback/data.
        try:
            os.write(notice, _FAILED)
        finally:
            os._exit(127)


def _spawn(launch: Launch, paths: RunPaths, invocation: Invocation, deadline: int) -> _Child:
    bridge = Path(__file__).absolute()
    _root_file(bridge)
    _root_file(Path(sys.executable).resolve())
    for tool in _TOOLS:
        _root_file(tool.resolve())
    context = _sealed_context(launch, paths, invocation)
    descriptors: list[int] = [context]
    pid: int | None = None
    try:
        stdin_read, stdin_write = os.pipe2(os.O_CLOEXEC)
        descriptors.extend((stdin_read, stdin_write))
        stdout_read, stdout_write = os.pipe2(os.O_CLOEXEC)
        descriptors.extend((stdout_read, stdout_write))
        stderr_read, stderr_write = os.pipe2(os.O_CLOEXEC)
        descriptors.extend((stderr_read, stderr_write))
        notice_read, notice_write = os.pipe2(os.O_CLOEXEC)
        descriptors.extend((notice_read, notice_write))
        # Recheck after trusted rendering: no threads or foreign automatic child reaper.
        _root_main()
        pid = os.fork()
        if pid == 0:
            _child_wrapper(
                launch, (stdin_read, stdout_write, stderr_write, context, notice_write), bridge
            )
            os._exit(127)
        _own_group(pid)
        _close((stdin_read, stdout_write, stderr_write, context, notice_write))
        return _Child(
            pid,
            notice_read,
            (stdin_write, stdout_read, stderr_read),
            deadline,
            cli_uid=launch.cli_uid,
        )
    except BaseException as primary_error:
        cleanup_errors: list[BaseException] = []
        if pid is not None and pid > 0:
            try:
                _rollback_fork(pid)
            except BaseException as error:  # noqa: BLE001 - retain and attempt all owned cleanup.
                cleanup_errors.append(error)
        try:
            _close(descriptors)
        except BaseException as error:  # noqa: BLE001 - retain alongside the original failure.
            cleanup_errors.append(error)
        if cleanup_errors:
            raise _cleanup_group(
                primary_error, BaseExceptionGroup("IMAGE fork rollback failed", cleanup_errors)
            ) from None
        raise


def _spawn_pty(launch: Launch, paths: RunPaths, invocation: Invocation, deadline: int) -> _Child:
    bridge = Path(__file__).absolute()
    for path in (bridge, Path(sys.executable).resolve(), *(tool.resolve() for tool in _TOOLS)):
        _root_file(path)
    context = _sealed_context(launch, paths, invocation)
    descriptors = [context]
    pid: int | None = None
    try:
        master, slave = os.openpty()
        descriptors.extend((master, slave))
        for descriptor in (master, slave):
            _inherit(descriptor, enabled=False)
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", _PTY_ROWS, _PTY_COLUMNS, 0, 0))
        notice_read, notice_write = os.pipe2(os.O_CLOEXEC)
        descriptors.extend((notice_read, notice_write))
        _root_main()
        pid = os.fork()
        if pid == 0:
            _restricted_child(
                launch, (slave, slave, slave, context, notice_write), bridge, pty_mode=True
            )
            os._exit(127)
        # setsid must run in the child before a group exists; parent setpgid would prevent it.
        _close((slave, context, notice_write))
        return _Child(pid, notice_read, (master,), deadline, cli_uid=launch.cli_uid)
    except BaseException as primary_error:
        try:
            if pid is not None and pid > 0:
                _rollback_fork(pid)
        except BaseException as cleanup_error:  # noqa: BLE001 - retain the owned rollback failure.
            raise _cleanup_group(primary_error, cleanup_error) from None
        finally:
            _close(descriptors)
        raise


def _rollback_fork(pid: int) -> None:
    """Abort only the positive, still-unreaped child created by this fork.

    A process group numbered by this allocated child PID cannot be the helper's
    or an unrelated group's ID. ESRCH means that group is not established yet.
    Kill that group, the direct child, then the group again to cover the setpgid
    transition. No clock/proc/group observations can bypass the final waitpid.
    """
    errors: list[BaseException] = []
    try:
        _kill_group(pid, signal.SIGKILL)
    except BaseException as error:  # noqa: BLE001 - retain while attempting direct kill/reap.
        errors.append(error)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except BaseException as error:  # noqa: BLE001 - preserve error, still attempt group/reap.
        errors.append(error)
    try:
        _kill_group(pid, signal.SIGKILL)
    except BaseException as error:  # noqa: BLE001 - reap must remain independent.
        errors.append(error)
    try:
        os.waitpid(pid, 0)
    except BaseException as error:  # noqa: BLE001 - retain every native rollback failure.
        errors.append(error)
    if errors:
        raise BaseExceptionGroup("IMAGE fork rollback failed", errors)


def _own_group(pid: int) -> None:
    # Both sides establish the group: cleanup is safe even before the child runs.
    try:
        os.setpgid(pid, pid)
    except OSError:
        if os.getpgid(pid) != pid:
            # The still-unreaped PID remains owned by _spawn until rollback finishes.
            raise HelperError("child process group not owned") from None


def _prctl(option: int) -> int:
    library = ctypes.CDLL(None, use_errno=True)
    result = library.prctl(
        ctypes.c_int(option),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
    )
    if result < 0:
        raise HelperError("native process restriction unavailable")
    return int(result)


def _death_signal() -> int:
    library = ctypes.CDLL(None, use_errno=True)
    value = ctypes.c_int()
    if library.prctl(_PR_GET_PDEATHSIG, ctypes.byref(value), 0, 0, 0) != 0:
        raise HelperError("parent death signal unavailable")
    return value.value


def _validate_dropped(parent: int, uid: int) -> None:
    if (
        type(parent) is not int
        or type(uid) is not int
        or parent <= 1
        or uid not in _UIDS.values()
        or os.getppid() != parent
        or os.getuid() != uid
        or os.geteuid() != uid
        or os.getgid() != uid
        or os.getegid() != uid
        or os.getgroups()
        or _death_signal() != signal.SIGKILL
        or _prctl(_PR_GET_NO_NEW_PRIVS) != 1
    ):
        raise HelperError("post-drop process identity mismatch")
    status = Path("/proc/self/status").read_bytes()
    values = dict(line.split(b":", 1) for line in status.splitlines() if b":" in line)
    for key in (b"CapInh", b"CapPrm", b"CapEff", b"CapBnd", b"CapAmb"):
        if int(values[key].strip(), 16) != 0:
            raise HelperError("post-drop capabilities remain")
    if os.getpgrp() != os.getpid() or os.getppid() != parent:
        raise HelperError("post-drop parent or process group changed")


@dataclass(frozen=True, slots=True)
class _ExecPlan:
    parent: int
    uid: int
    binary: str
    argv: tuple[str, ...]
    env: dict[str, str]
    cwd: str


def _context_text(value: object) -> str:
    if type(value) is not str or "\x00" in value:
        raise HelperError("private context text refused")
    return value


def _context_integer(value: object) -> int:
    if type(value) is not int or value <= 1:
        raise HelperError("private context integer refused")
    return value


def _context_arguments(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise HelperError("private context arguments refused")
    return tuple(_context_text(item) for item in value)


def _context_environment(value: object) -> dict[str, str]:
    if type(value) is not dict:
        raise HelperError("private context environment refused")
    return {_context_text(key): _context_text(item) for key, item in value.items()}


def _context_plan(context: int) -> _ExecPlan:
    details = os.fstat(context)
    if (
        details.st_uid != 0
        or stat.S_IMODE(details.st_mode) != _OWNER_MODE
        or not stat.S_ISREG(details.st_mode)
        or details.st_size > _MAX_CONTEXT
        or fcntl.fcntl(context, fcntl.F_GET_SEALS) & _SEALS != _SEALS
    ):
        raise HelperError("private execution context refused")
    with os.fdopen(context, "rb") as stream:
        value: object = json.loads(stream.read(_MAX_CONTEXT + 1))
    if type(value) is not dict or set(value) != {"parent", "uid", "binary", "argv", "env", "cwd"}:
        raise HelperError("private context shape refused")
    return _ExecPlan(
        _context_integer(value["parent"]),
        _context_integer(value["uid"]),
        _context_text(value["binary"]),
        _context_arguments(value["argv"]),
        _context_environment(value["env"]),
        _context_text(value["cwd"]),
    )


def _bridge_main(context: int, notice: int) -> None:
    """Only a root-owned sealed inherited context authorizes this private bridge."""
    try:
        _inherit(context, enabled=False)
        _inherit(notice, enabled=False)
        plan = _context_plan(context)
        _validate_dropped(plan.parent, plan.uid)
        os.chdir(plan.cwd)
        _close_except({0, 1, 2, notice})
        os.write(notice, _READY)
        # This exact plan came from the root-owned sealed descriptor, not request argv.
        try:
            os.execve(plan.binary, (plan.binary, *plan.argv), plan.env)  # noqa: S606
        except OSError:
            # Only an actual target execve syscall failure gets this private marker.
            # Identity/context/wrapper/clock/preparation failures retain _FAILED.
            os.write(notice, _EXEC_FAILED)
            os._exit(127)
    except BaseException:  # noqa: BLE001 - fork/exec child must exit without root traceback/data.
        try:
            os.write(notice, _FAILED)
        finally:
            os._exit(127)


def _ready(child: _Child, connection: socket.socket, clock: ClockPort) -> None:
    data = bytearray()
    while True:
        remaining = child.deadline - _now(clock)
        if remaining <= 0:
            raise HelperError("spawn deadline")
        readable = select.select([child.ready, connection.fileno()], [], [], _seconds(remaining))[0]
        if connection.fileno() in readable:
            _control_reason(connection)
            raise HelperError("spawn cancelled or peer disconnected")
        if child.ready not in readable:
            raise HelperError("spawn deadline")
        part = os.read(child.ready, len(_READY) + 1)
        if not part:
            break
        data.extend(part)
        if data == _READY + _EXEC_FAILED:
            raise SpawnFailedError(child)
        if len(data) > len(_READY):
            raise HelperError("restricted exec failed")
    if data != _READY:
        raise HelperError("restricted exec failed")


def _group_rss(pid: int) -> int:
    total = 0
    page_size = os.sysconf("SC_PAGE_SIZE")
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            fields = (entry / "stat").read_bytes().rsplit(b")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        if int(fields[2]) == pid:
            total += max(0, int(fields[21])) * page_size
    return total


def _exited(pid: int) -> bool:
    return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None


def _uid_rss(uid: int) -> int:
    total = 0
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            status = (entry / "status").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            continue
        fields = dict(line.split(b":", 1) for line in status.splitlines() if b":" in line)
        if int(fields[b"Uid"].split()[0]) == uid:
            total += int(fields.get(b"VmRSS", b"0").split()[0]) * 1024
    return total


def _kill_group(pid: int, kind: signal.Signals) -> None:
    try:
        os.killpg(pid, kind)
    except ProcessLookupError:
        return


def _proc_identity(pid: int) -> tuple[int, int] | None:
    try:
        fields = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b")", 1)[1].split()
        status = (Path("/proc") / str(pid) / "status").read_bytes()
    except (FileNotFoundError, ProcessLookupError):
        return None
    uid_line = next(line for line in status.splitlines() if line.startswith(b"Uid:"))
    return int(uid_line.split()[1]), int(fields[19])


def _signal_orphan(pid: int, uid: int, started: int, kind: signal.Signals) -> bool:
    if _proc_identity(pid) != (uid, started):
        return False
    try:
        os.kill(pid, kind)
    except ProcessLookupError:
        return False
    return True


def _ancestors() -> set[int]:
    found = {os.getpid()}
    current = os.getppid()
    while current > 1 and current not in found:
        found.add(current)
        status = (Path("/proc") / str(current) / "status").read_bytes()
        parent = next(line for line in status.splitlines() if line.startswith(b"PPid:"))
        current = int(parent.split()[1])
    return found


def _orphans(uid: int) -> list[tuple[int, int]]:
    found: list[tuple[int, int]] = []
    excluded = _ancestors()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        pid = int(entry.name)
        if pid in excluded:
            continue
        identity = _proc_identity(pid)
        if identity is not None and identity[0] == uid:
            found.append((pid, identity[1]))
    return found


def _sweep_orphans(uid: int, clock: ClockPort) -> None:
    if type(uid) is not int or uid <= 0 or uid == ATTESTD_UID:
        raise HelperError("invalid orphan-sweep uid")
    if not _orphans(uid):
        return
    try:
        for pid, started in _orphans(uid):
            _signal_orphan(pid, uid, started, signal.SIGTERM)
        _wait_uid(uid, clock)
    finally:
        # Even a clock/proc observation fault cannot bypass owned KILL/reap.
        _kill_uid(uid)
    if not _wait_uid(uid, clock):
        raise CleanupFailedError("uid orphan sweep incomplete")


def _wait_uid(uid: int, clock: ClockPort) -> bool:
    _reap_uid(uid)
    if not _orphans(uid):
        return True
    deadline = _now(clock) + TERM_GRACE_NS
    for _ in range(TERM_GRACE_NS // RSS_INTERVAL_NS):
        _reap_uid(uid)
        if not _orphans(uid):
            return True
        remaining = deadline - _now(clock)
        if remaining <= 0:
            break
        select.select([], [], [], _seconds(min(RSS_INTERVAL_NS, remaining)))
    _reap_uid(uid)
    return not _orphans(uid)


def _reap_uid(uid: int) -> None:
    for pid, _ in _orphans(uid):
        try:
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            continue


def _kill_uid(uid: int) -> None:
    killed = [
        pid for pid, started in _orphans(uid) if _signal_orphan(pid, uid, started, signal.SIGKILL)
    ]
    for pid in killed:
        try:
            # KILL can remain pending in the kernel. The caller's bounded poll confirms
            # reaping; never hang this root process in an unbounded waitpid.
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            # A previous helper's process may be owned by PID1; only that parent can reap it.
            continue


def _terminate(child: _Child, clock: ClockPort) -> int:
    # Observations can fail; they must never bypass the owned KILL/reap path.
    if child.wait_status is not None:
        return child.wait_status
    try:
        _kill_group(child.pid, signal.SIGTERM)
        deadline = _now(clock) + TERM_GRACE_NS
        while _group_rss(child.pid) and _now(clock) < deadline:
            select.select([], [], [], _seconds(min(RSS_INTERVAL_NS, deadline - _now(clock))))
    finally:
        # Retain the unreaped leader until group kill; never guess/reuse a PGID.
        try:
            _kill_group(child.pid, signal.SIGKILL)
        finally:
            child.wait_status = os.waitpid(child.pid, 0)[1]
    return child.wait_status


def _control_reason(connection: socket.socket) -> str:
    data, ancillary, flags, _ = connection.recvmsg(
        1, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
    )
    _close(_extract_rights(ancillary))
    if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        return "INVALID_CONTROL"
    if data == _CANCEL:
        return "CANCELLED"
    return "DISCONNECTED" if not data else "INVALID_CONTROL"


def _monitor(child: _Child, connection: socket.socket, clock: ClockPort) -> Exit:
    peak = 0
    while True:
        rss = _group_rss(child.pid) if child.cli_uid is None else _uid_rss(child.cli_uid)
        peak = max(peak, rss)
        child.peak_rss_bytes = peak
        if rss > RSS_CAP_BYTES:
            return Exit("RSS_LIMIT", _terminate(child, clock), peak)
        if _exited(child.pid):
            return Exit("EXITED", _terminate(child, clock), peak)
        remaining = child.deadline - _now(clock)
        if remaining <= 0:
            return Exit("TIMEOUT", _terminate(child, clock), peak)
        readable = select.select([connection], [], [], _seconds(min(remaining, RSS_INTERVAL_NS)))[0]
        if readable:
            # Only an explicit cancel or EOF is valid after descriptor handoff.
            reason = _control_reason(connection)
            child.control_consumed = True
            return Exit(reason, _terminate(child, clock), peak)


def _clock_request(request: bytes, exchange: _Exchange) -> str | None:
    # This first parse routes only. The second rejects duplicates/noncanonical
    # bytes before a native observer is called; no field here authorizes a PID.
    try:
        routed: object = json.loads(request)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if type(routed) is not dict or routed.get("helper_mode") != "CLOCK":
        return None
    exchange.metadata = True
    if len(request) > _EXIT_BYTES:
        raise HeldError("invalid IMAGE clock metadata request")
    try:
        value: object = json.loads(request, object_pairs_hook=_exit_pairs)
    except (ValueError, UnicodeError, RecursionError, HelperError):
        raise HeldError("invalid IMAGE clock metadata request") from None
    if (
        type(value) is not dict
        or set(value) != {"helper_mode", "helper_version", "nonce"}
        or value["helper_mode"] != "CLOCK"
        or type(value["helper_version"]) is not int
        or value["helper_version"] != _CLOCK_VERSION
        or type(value["nonce"]) is not str
        or _CLOCK_NONCE.fullmatch(value["nonce"]) is None
        or json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "ascii"
        )
        != request
    ):
        raise HeldError("invalid IMAGE clock metadata request")
    return value["nonce"]


def _clock_peer_quiet(connection: socket.socket) -> None:
    if select.select([connection], [], [], 0)[0]:
        _control_reason(connection)
        raise HeldError("IMAGE clock metadata peer closed or sent extra input")


def _clock_operation(
    connection: socket.socket,
    request: bytes,
    peer: tuple[int, int, int],
    policy: RootPolicy,
    exchange: _Exchange,
    *,
    deadline_ns: int | None = None,
) -> ClockObservation | None:
    nonce = _clock_request(request, exchange)
    if nonce is None:
        return None
    _clock_peer_quiet(connection)
    observe = getattr(policy, "clock_observation", None)
    if not callable(observe):
        raise HeldError("native IMAGE clock observation owner unavailable")
    result = (
        policy.clock_observation(peer, nonce, deadline_ns=deadline_ns)
        if isinstance(policy, _LeasedPolicy)
        else observe(peer, nonce)
    )
    if type(result) is not ClockObservation:
        raise HeldError("native IMAGE clock observation unavailable")
    result.__post_init__()
    if result.nonce != nonce or (result.peer_pid, result.peer_uid) != peer[:2]:
        raise HeldError("native IMAGE clock observation differs from peer")
    if _peer(connection) != peer:
        raise HeldError("IMAGE clock metadata socket peer changed")
    _clock_peer_quiet(connection)
    return result


def _authenticate_peer(connection: socket.socket, exchange: _Exchange) -> tuple[int, int, int]:
    _root_main()
    peer = _peer(connection)
    exchange.authenticated = True
    return peer


def _serve_connection(  # noqa: C901, PLR0912, PLR0915 -- Retain legacy supervision and its owned cleanup.
    connection: socket.socket,
    *,
    policy: RootPolicy | None = None,
    clock: ClockPort | None = None,
    run_root: Path | None = None,
    request_timeout_ms: int | None = None,
    exchange: _Exchange | None = None,
) -> Exit | ClockObservation | AccountOperationTerminal:
    """Serve one authenticated1120 call and supervise it through teardown.

    Root composition owns listening/accept and supplies the real SF1 policy/Clock.
    request_timeout_ms is explicit root configuration, not an incoming override.
    """
    if exchange is None:
        exchange = _Exchange(_policy_version(policy))
    peer = _authenticate_peer(connection, exchange)
    if policy is None or clock is None or run_root is None or request_timeout_ms is None:
        raise HeldError("verified root composition required")
    if type(request_timeout_ms) is not int or not 0 < request_timeout_ms <= CLOUD_CEILING_MS:
        raise HelperError("invalid root request deadline")
    deadline = _now(clock) + request_timeout_ms * _MILLISECONDS
    request, exchange.request_received = _receive_request(connection, clock, deadline), True
    observation = _clock_operation(
        connection, request, peer, policy, exchange, deadline_ns=deadline
    )
    if observation is not None:
        return observation
    lookup_result = _account_operation_lookup(
        request,
        policy,
        clock,
        connection,
        peer,
        exchange,
        frame_bounds=(deadline - request_timeout_ms * _MILLISECONDS, deadline),
    )
    if lookup_result is not None:
        return lookup_result
    account_result = _dispatch_account_operation(
        request, policy, clock, connection, peer, run_root, exchange
    )
    if account_result is not None:
        return account_result
    launch = policy.resolve(request)
    if launch.account_context is None:
        timeout = _prepare_launch(launch, policy, clock, exchange)
    else:
        launch, timeout = _prepare_bound_launch(launch, policy, clock, exchange, connection)
    paths = _stage(run_root, launch.cli_uid)
    child: _Child | None = None
    completed = False
    primary_error: BaseException | None = None
    try:
        invocation = policy.render(launch, paths)
        _invocation(invocation, launch, paths)
        # Revalidate immediately before fork; no caller supplied verification bit.
        _revalidate_launch(policy, launch, connection)
        spawn = _spawn if launch.mode == "CALL" else _spawn_pty
        child = spawn(
            launch,
            paths,
            invocation,
            _now(clock) + _status_launch_timeout(policy, launch, timeout) * _MILLISECONDS,
        )
        exchange.child = child
        _ready(child, connection, clock)
        _grant(connection, launch, child, exchange)
        result = _monitor(child, connection, clock)
        completed = True
    except BaseException as error:
        primary_error = error
        raise
    finally:
        try:
            _finish_stage(
                child=child,
                paths=paths,
                clock=clock,
                uid=launch.cli_uid,
                completed=completed,
                handed_off=exchange.granted,
            )
        except BaseException as cleanup_error:
            exchange.cleanup_failed = True
            if primary_error is not None:
                raise BaseExceptionGroup(
                    "IMAGE call and cleanup failed", [primary_error, cleanup_error]
                ) from None
            raise
    if launch.mode == "REMOVE" and result.reason == "EXITED" and result.wait_status == 0:
        try:
            _remove_home(launch)
        except BaseException:
            exchange.cleanup_failed = True
            raise
    return _status_result(policy, launch, result)


def _status_result(policy: RootPolicy, launch: Launch, result: Exit) -> Exit:
    if launch.mode == "CALL" and launch.kind == "STATUS" and result.reason == "EXITED":
        fence = getattr(policy, "status_fence", None)
        if not callable(fence):
            raise HeldError("STATUS post-run custody owner unavailable")
        fence(launch)
    return result


def _status_launch_timeout(policy: RootPolicy, launch: Launch, ceiling: int) -> int:
    if launch.mode == "CALL" and launch.kind == "STATUS":
        return _status_timeout(policy, launch, ceiling)
    return ceiling


def _status_timeout(policy: RootPolicy, launch: Launch, ceiling: int) -> int:
    narrow = getattr(policy, "status_timeout", None)
    if not callable(narrow):
        raise HeldError("STATUS context deadline owner unavailable")
    timeout = narrow(launch)
    if type(timeout) is not int or not 0 < timeout <= ceiling:
        raise HeldError("STATUS context deadline does not narrow the launch")
    return timeout


def _grant(connection: socket.socket, launch: Launch, child: _Child, exchange: _Exchange) -> None:
    if launch.mode == "CALL":
        _send_stdio(connection, (child.stdio[0], child.stdio[1], child.stdio[2]))
    else:
        _send_pty(connection, child.stdio[0])
    exchange.granted = True
    _close(child.stdio)


def _bind_exchange(launch: Launch, exchange: _Exchange) -> None:
    if (
        type(launch) is not Launch
        or type(launch.protocol_version) is not int
        or launch.protocol_version not in {0, 1}
        or (exchange.version == 1 and launch.protocol_version != 1)
    ):
        raise HelperError("launch protocol differs from IMAGE policy")
    exchange.version = launch.protocol_version
    exchange.interactive = launch.mode != "CALL"


def _bind_launch(launch: Launch, exchange: _Exchange, *, policy: RootPolicy | None = None) -> int:
    _bind_exchange(launch, exchange)
    return _launch(launch, policy=policy) if _ollama_cpu_launch(launch) else _launch(launch)


def _prelaunch_peer(connection: socket.socket) -> None:
    if select.select([connection], [], [], 0)[0]:
        _control_reason(connection)
        raise HelperError("account operation peer cancelled before spawn")


def _revalidate_launch(policy: RootPolicy, launch: Launch, connection: socket.socket) -> None:
    policy.verify_tree(launch)
    if launch.account_context is not None:
        _require_home(launch)
        _prelaunch_peer(connection)
    _require_account(launch)


def _prepare_bound_launch(
    launch: Launch,
    policy: RootPolicy,
    clock: ClockPort,
    exchange: _Exchange,
    connection: socket.socket,
) -> tuple[Launch, int]:
    _bind_exchange(launch, exchange)
    if launch.protocol_version != 1:
        raise HeldError("account operations require existing strict completion protocol")
    if _ollama_cpu_launch(launch):
        _launch_selection(launch, policy=policy)
    else:
        _launch_selection(launch)
        policy.verify_tree(launch)
    try:
        _sweep_orphans(launch.cli_uid, clock)
    except BaseException:
        exchange.cleanup_failed = True
        raise
    _prelaunch_peer(connection)
    prepare = getattr(policy, "prepare_account", None)
    if not callable(prepare):
        raise HeldError("leased account preparation owner unavailable")
    prepared = prepare(launch)
    if (
        type(prepared) is not Launch
        or prepared.account_context is not launch.account_context
        or prepared.home_custody is None
    ):
        raise HeldError("leased account preparation returned no actual custody")
    timeout = (
        _launch(prepared, policy=policy) if _ollama_cpu_launch(prepared) else _launch(prepared)
    )
    if not _ollama_cpu_launch(prepared):
        policy.verify_tree(prepared)
    _prelaunch_peer(connection)
    _require_account(prepared)
    return prepared, timeout


def _prepare_launch(
    launch: Launch, policy: RootPolicy, clock: ClockPort, exchange: _Exchange
) -> int:
    timeout = (
        _bind_launch(launch, exchange, policy=policy)
        if _ollama_cpu_launch(launch)
        else _bind_launch(launch, exchange)
    )
    if not _ollama_cpu_launch(launch):
        policy.verify_tree(launch)
    try:
        _sweep_orphans(launch.cli_uid, clock)
    except BaseException:
        exchange.cleanup_failed = True
        raise
    # The old CLI may have mutated its home while stopping. Recheck before root-owned
    # rendering can merge settings or create any other account-bound side effect.
    _require_account(launch)
    return timeout


def _remove_home(launch: Launch) -> None:
    """Only an actually successful frozen logout can reach this root cleanup."""
    _directory(launch.home, launch.cli_uid, _PRIVATE_MODE)
    parent = os.open(launch.home.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        shutil.rmtree(launch.home.name, dir_fd=parent)
    finally:
        os.close(parent)


def _send_frame(
    connection: socket.socket, value: dict[str, object], *, marker: bytes = b""
) -> None:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(data) <= _EXIT_BYTES:
        raise HelperError("IMAGE receipt exceeds its bound")
    connection.sendall(marker + _LENGTH.pack(len(data)) + data)


def _send_exit(connection: socket.socket, result: Exit, *, protocol_version: int = 0) -> None:
    if (
        type(protocol_version) is not int
        or protocol_version not in {0, 1}
        or result.cleanup != "COMPLETE"
    ):
        raise HelperError("invalid IMAGE completion outcome")
    _raw_status(result.wait_status)
    _peak_rss(result.peak_rss_bytes)
    value: dict[str, object] = {
        "reason": result.reason,
        "wait_status": result.wait_status,
        "peak_rss_bytes": result.peak_rss_bytes,
    }
    if protocol_version == 1:
        value.update({"type": "helper.exit", "version": 1, "cleanup": "COMPLETE"})
    elif protocol_version != 0:
        raise HelperError("unsupported IMAGE receipt version")
    _send_frame(connection, value)


def _refusal_code(error: BaseException, *, cleanup_failed: bool) -> RefusalCode:
    if cleanup_failed:
        return RefusalCode.FAILED
    if isinstance(error, NotSignedInError):
        return RefusalCode.NOT_SIGNED_IN
    if isinstance(error, AccountMetadataRefusedError):
        return RefusalCode.ACCOUNT_METADATA_REFUSED
    if isinstance(error, SpawnFailedError):
        return RefusalCode.SPAWN_FAILED
    if isinstance(error, HeldError):
        return RefusalCode.PROFILE_HELD
    return RefusalCode.FAILED


def _send_error(connection: socket.socket, exchange: _Exchange, error: BaseException) -> None:
    if (
        exchange.metadata
        or exchange.version != 1
        or not exchange.authenticated
        or exchange.receipt_started
    ):
        return
    exchange.cleanup_failed |= _contains_cleanup_failure(error)
    cleanup = "FAILED" if exchange.cleanup_failed else "COMPLETE"
    if not exchange.granted:
        value: dict[str, object] = {
            "type": "helper.refusal",
            "version": 1,
            "cleanup": cleanup,
            "code": _refusal_code(error, cleanup_failed=exchange.cleanup_failed).value,
        }
        marker = _REFUSAL
    else:
        child = exchange.child
        value = {
            "type": "helper.failure",
            "version": 1,
            "cleanup": cleanup,
            "code": (
                FailureCode.CLEANUP_FAILED
                if exchange.cleanup_failed
                else FailureCode.EXECUTION_FAILED
            ).value,
            "wait_status": None if child is None else child.wait_status,
            "peak_rss_bytes": 0 if child is None else child.peak_rss_bytes,
        }
        marker = b""
    # A partial send is never retried or replaced by a success-shaped packet.
    exchange.receipt_started = True
    _send_frame(connection, value, marker=marker)


def _receipt(connection: socket.socket, clock: ClockPort, deadline: int) -> dict[str, object]:
    length = _LENGTH.unpack(_receive_bytes(connection, _LENGTH.size, clock, deadline))[0]
    if not 0 < length <= _EXIT_BYTES:
        raise HelperError("invalid IMAGE receipt size")
    try:
        value: object = json.loads(
            _receive_bytes(connection, length, clock, deadline), object_pairs_hook=_exit_pairs
        )
    except (ValueError, UnicodeError, RecursionError):
        raise HelperError("invalid IMAGE receipt JSON") from None
    if type(value) is not dict:
        raise HelperError("invalid IMAGE receipt object")
    return value


def _v1_header(value: dict[str, object], kind: str, fields: set[str]) -> str:
    if (
        set(value) != fields
        or value["type"] != kind
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise HelperError("invalid versioned IMAGE receipt")
    cleanup = value["cleanup"]
    if type(cleanup) is not str or cleanup not in {"COMPLETE", "FAILED"}:
        raise HelperError("invalid IMAGE cleanup outcome")
    return cleanup


def _refused(value: dict[str, object]) -> RemoteRefusalError:
    cleanup = _v1_header(value, "helper.refusal", {"type", "version", "code", "cleanup"})
    if type(value["code"]) is not str:
        raise HelperError("invalid IMAGE refusal code")
    try:
        code = RefusalCode(value["code"])
    except ValueError:
        raise HelperError("unknown IMAGE refusal code") from None
    if cleanup == "FAILED" and code is not RefusalCode.FAILED:
        raise HelperError("failed cleanup cannot be an admission refusal")
    return RemoteRefusalError(code, cleanup)


def receive_handoff(
    connection: socket.socket, *, kind: str, clock: ClockPort, deadline: int
) -> Handoff:
    """V1 handoff or typed refusal; authenticate the IMAGE server before calling.

    The expected kind is CALL (three directional pipes) or PTY (one actual master).
    EOF, a wrong-kind descriptor and malformed/extra ancillary data always refuse.
    """
    if kind not in {"CALL", "PTY"}:
        raise HelperError("invalid expected handoff kind")
    remaining = deadline - _now(clock)
    if remaining <= 0 or not select.select([connection], [], [], _seconds(remaining))[0]:
        raise HelperError("IMAGE handoff deadline")
    payload, ancillary, flags, _ = connection.recvmsg(
        1, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
    )
    descriptors = _extract_rights(ancillary)
    try:
        return _handoff_message(
            connection, kind, clock, deadline, (payload, ancillary, flags, descriptors)
        )
    except BaseException:
        _close(descriptors)
        raise


def _handoff_message(
    connection: socket.socket,
    kind: str,
    clock: ClockPort,
    deadline: int,
    received: tuple[bytes, list[tuple[int, int, bytes]], int, list[int]],
) -> Handoff:
    payload, ancillary, flags, descriptors = received
    if payload == _REFUSAL:
        if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
            raise HelperError("refusal cannot carry authority descriptors")
        raise _refused(_receipt(connection, clock, deadline))
    if kind == "CALL":
        _rights_message(payload, ancillary, flags)
        _pipe_directions(tuple(descriptors))
    else:
        _pty_message(payload, ancillary, flags, descriptors)
        _pty_descriptor(descriptors[0])
    return Handoff(kind, tuple(descriptors))


def _raw_status(value: object, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if type(value) is not int or not 0 <= value <= _WAIT_STATUS_MAX:
        raise HelperError("invalid raw waitpid status")
    exited = value & _STATUS_LOW_MASK == 0
    signaled = value & ~_STATUS_LOW_MASK == 0 and 0 < value & _STATUS_SIGNAL_MASK < signal.NSIG
    if not exited and not signaled:
        raise HelperError("raw status is not a terminal waitpid fact")
    return value


def _peak_rss(value: object) -> int:
    if type(value) is not int or not 0 <= value < 2**63:
        raise HelperError("invalid IMAGE RSS observation")
    return value


def _failed(value: dict[str, object]) -> RemoteFailureError:
    cleanup = _v1_header(
        value,
        "helper.failure",
        {"type", "version", "code", "cleanup", "wait_status", "peak_rss_bytes"},
    )
    if type(value["code"]) is not str:
        raise HelperError("invalid IMAGE failure code")
    try:
        code = FailureCode(value["code"])
    except ValueError:
        raise HelperError("unknown IMAGE failure code") from None
    if (code is FailureCode.CLEANUP_FAILED) != (cleanup == "FAILED"):
        raise HelperError("failure code and cleanup outcome disagree")
    return RemoteFailureError(
        code,
        _raw_status(value["wait_status"], optional=True),
        _peak_rss(value["peak_rss_bytes"]),
        cleanup,
    )


def receive_exit(
    connection: socket.socket, *, clock: ClockPort, deadline: int, protocol_version: int = 0
) -> Exit:
    """Decode a bounded terminal receipt, after authenticated IMAGE descriptor custody."""
    if type(protocol_version) is not int or protocol_version not in {0, 1}:
        raise HelperError("invalid expected IMAGE receipt version")
    value = _receipt(connection, clock, deadline)
    fields = {"reason", "wait_status", "peak_rss_bytes"}
    if protocol_version == 1:
        if value.get("type") == "helper.failure":
            raise _failed(value)
        fields |= {"type", "version", "cleanup"}
        if _v1_header(value, "helper.exit", fields) != "COMPLETE":
            raise HelperError("an exit cannot claim failed cleanup")
    if set(value) != fields:
        raise HelperError("invalid exit receipt")
    if type(value["reason"]) is not str or value["reason"] not in {
        "EXITED",
        "RSS_LIMIT",
        "TIMEOUT",
        "CANCELLED",
        "DISCONNECTED",
        "INVALID_CONTROL",
    }:
        raise HelperError("invalid exit receipt fields")
    status = _raw_status(value["wait_status"])
    if status is None:
        raise HelperError("exit receipt lacks a raw waitpid status")
    return Exit(
        value["reason"], status, _peak_rss(value["peak_rss_bytes"]), "COMPLETE", protocol_version
    )


def _exit_pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in values:
        if name in result:
            raise HelperError("duplicate exit receipt field")
        result[name] = value
    return result


def _finish_stage(
    child: _Child | None,
    paths: RunPaths,
    clock: ClockPort,
    *,
    uid: int,
    completed: bool,
    handed_off: bool,
) -> None:
    errors: list[BaseException] = []
    try:
        if child is not None:
            _close((child.ready,))
            if not handed_off:
                _close(child.stdio)
            if not completed:
                _terminate(child, clock)
    except BaseException as error:  # noqa: BLE001 - every owned cleanup step must still run.
        errors.append(error)
    try:
        # Stop/reap every process of this dedicated uid before deleting its writable tree.
        _sweep_orphans(uid, clock)
    except BaseException as error:  # noqa: BLE001 - preserve sweep failure; still attempt stage cleanup.
        errors.append(error)
    try:
        shutil.rmtree(paths.run)
    except BaseException as error:  # noqa: BLE001 - retain removal failure alongside sweep/reap failures.
        errors.append(error)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("IMAGE owned cleanup failed", errors)


def _completed_control_input(connection: socket.socket, *, allow_cancel: bool) -> None:
    """Seal accepted input, validate it, then permit a terminal write.

    READ shutdown does not expose write EOF. Already queued Linux AF_UNIX data
    and rights must still be received/validated; future writes are rejected by
    the kernel. Never shutdown WRITE before validation. Late rejected C keeps
    the unchanged client's UNKNOWN behavior rather than becoming an ACK.
    """
    if type(allow_cancel) is not bool:
        raise HelperError("invalid completed control state")
    connection.shutdown(socket.SHUT_RD)
    for _ in range(2):
        data, ancillary, flags, _address = connection.recvmsg(
            2,
            socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES),
            socket.MSG_CMSG_CLOEXEC | socket.MSG_DONTWAIT,
        )
        _close(_extract_rights(ancillary))
        if ancillary or flags & ~int(socket.MSG_CMSG_CLOEXEC):
            raise HelperError("invalid completed control ancillary or flags")
        if not data:
            return
        if data != _CANCEL or not allow_cancel:
            raise HelperError("invalid or repeated completed control")
        allow_cancel = False
    raise HelperError("completed control input did not end")


def _completion_input(connection: socket.socket, exchange: _Exchange) -> None:
    if (
        exchange.metadata
        or not exchange.authenticated
        or not exchange.request_received
        or exchange.receipt_started
    ):
        return
    child = exchange.child
    _completed_control_input(
        connection,
        allow_cancel=exchange.granted and child is not None and not child.control_consumed,
    )


def serve_connection(
    connection: socket.socket,
    *,
    policy: RootPolicy | None = None,
    clock: ClockPort | None = None,
    run_root: Path | None = None,
    request_timeout_ms: int | None = None,
) -> Exit | ClockObservation | AccountOperationTerminal:
    """Consume/close one connection, including queued rights on every refusal.

    All keyword arguments are root composition only. No socket payload can
    supply them. Missing production SF1/policy/Clock wiring remains HELD.
    """
    exchange = _Exchange(0)
    try:
        exchange.version = _policy_version(policy)
        try:
            result = _serve_connection(
                connection,
                policy=policy,
                clock=clock,
                run_root=run_root,
                request_timeout_ms=request_timeout_ms,
                exchange=exchange,
            )
        except BaseException as error:
            try:
                _completion_input(connection, exchange)
                _send_error(connection, exchange, error)
            except (OSError, HelperError) as receipt_error:
                raise BaseExceptionGroup(
                    "IMAGE operation and receipt failed", [error, receipt_error]
                ) from None
            raise
        if isinstance(result, AccountOperationTerminal):
            return result
        if isinstance(result, ClockObservation):
            if type(result) is not ClockObservation:
                raise HeldError("native IMAGE clock observation type refused")
            exchange.receipt_started = True
            _send_frame(connection, result.payload())
            return result
        _completion_input(connection, exchange)
        if exchange.version == 1 or exchange.interactive:
            exchange.receipt_started = True
            _send_exit(connection, result, protocol_version=exchange.version)
        if exchange.version == 1:
            return Exit(result.reason, result.wait_status, result.peak_rss_bytes, "COMPLETE", 1)
        return result
    finally:
        connection.close()


_STARTUP_FD: Final = 4
_STARTUP_MARKER: Final = b"brain-helper-ready-v1\n"


class _StartupNotice:
    """One inherited IMAGE-owned anonymous writer, consumed before any worker fork."""

    def __init__(self, descriptor: int) -> None:
        self.descriptor: int | None = descriptor
        try:
            self.identity = self._check()
            _inherit(descriptor, enabled=False)
        except (OSError, ValueError, HelperError):
            self.close()
            raise HeldError("IMAGE startup pipe refused") from None

    def _check(self) -> tuple[int, int]:
        if self.descriptor != _STARTUP_FD:
            raise HeldError("IMAGE startup descriptor refused")
        info = os.fstat(self.descriptor)
        flags = fcntl.fcntl(self.descriptor, fcntl.F_GETFL)
        if (
            not stat.S_ISFIFO(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or flags & os.O_ACCMODE != os.O_WRONLY
            or not flags & os.O_NONBLOCK
            or str(Path(f"/proc/self/fd/{self.descriptor}").readlink()) != f"pipe:[{info.st_ino}]"
        ):
            raise HeldError("IMAGE startup pipe refused")
        return info.st_dev, info.st_ino

    def emit(self) -> None:
        _root_main()
        try:
            if self._check() != self.identity or self.descriptor is None:
                raise HeldError("IMAGE startup pipe changed")
            if os.write(self.descriptor, _STARTUP_MARKER) != len(_STARTUP_MARKER):
                raise HeldError("IMAGE startup acknowledgment incomplete")
        finally:
            self.close()

    def close(self) -> None:
        if self.descriptor is not None:
            descriptor, self.descriptor = self.descriptor, None
            _close([descriptor])


def _main() -> None:
    if (
        len(sys.argv) == _CHILD_ARG_COUNT
        and sys.argv[1] == "--image-child"
        and all(value.isdecimal() and len(value) <= _CHILD_ARG_COUNT for value in sys.argv[2:])
    ):
        _bridge_main(int(sys.argv[2]), int(sys.argv[3]))
    announced = len(sys.argv) == _CHILD_ARG_COUNT + 2 and sys.argv[-2:] == ["--ready-fd", "4"]
    if (len(sys.argv) != _CHILD_ARG_COUNT and not announced) or sys.argv[1:3] != [
        "--serve",
        "--trusted-release",
    ]:
        raise HeldError("installed approved IMAGE release required")
    notice = _StartupNotice(_STARTUP_FD) if announced else None
    try:
        _root_main()
        module_path = Path(__file__).absolute().with_name("brain_root_policy.py")
        _root_file(module_path)
        specification = importlib.util.spec_from_file_location("brain_root_policy", module_path)
        if specification is None or specification.loader is None:
            raise HeldError("IMAGE policy loader unavailable")
        sys.modules.setdefault("brain_spawn_helper", sys.modules[__name__])
        module = importlib.util.module_from_spec(specification)
        sys.modules[specification.name] = module
        specification.loader.exec_module(module)
        policy = module.RootPolicy.production_from_paths(Path(sys.argv[3]))
        if notice is None:
            serve_forever(policy=policy, clock=MonotonicClock())
        else:
            serve_forever(policy=policy, clock=MonotonicClock(), startup_notice=notice)
    finally:
        if notice is not None:
            notice.close()


class _LeasedPolicy:
    """Root per-provider lock; attestd's own slot admission remains independently required."""

    def __init__(
        self,
        policy: RootPolicy,
        root: Path,
        control: socket.socket | None = None,
        clock: ClockPort | None = None,
    ) -> None:
        self.policy = policy
        self.protocol_version = _policy_version(policy)
        self.root = root
        self.descriptor: int | None = None
        self.control = control
        self.clock = clock
        self.acknowledged_uid: int | None = None
        self.home_custody: HomeCustody | None = None

    def resolve(self, request: bytes) -> Launch:
        launch = self.policy.resolve(request)
        if _UIDS.get(launch.provider) != launch.cli_uid or self.descriptor is not None:
            raise HelperError("invalid provider lease")
        path = self.root / (launch.provider + ".lock")
        descriptor = os.open(
            path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, _OWNER_MODE
        )
        self.descriptor = descriptor
        _require_lock(descriptor)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise HelperError("provider already active") from None
        if self.control is not None:
            if self.clock is None:
                raise HeldError("worker UID acknowledgement clock missing")
            _announce_uid(self.control, launch.cli_uid, self.clock)
            self.acknowledged_uid = launch.cli_uid
            self.control.close()
            self.control = None
        return launch

    def resolve_account_operation(self, value: dict[str, object]) -> object:
        resolve = getattr(self.policy, "resolve_account_operation", None)
        if not callable(resolve):
            raise HeldError("Root account operation policy unavailable")
        launch = resolve(value)
        provider = launch.request["provider_id"]
        uid = _UIDS.get(provider)
        if uid is None or self.descriptor is not None:
            raise HelperError("invalid account operation provider lease")
        descriptor = os.open(
            self.root / (provider + ".lock"),
            os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW,
            _OWNER_MODE,
        )
        self.descriptor = descriptor
        _require_lock(descriptor)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AccountOperationBusyError("provider already active") from None
        if self.control is not None:
            if self.clock is None:
                raise HeldError("worker UID acknowledgement clock missing")
            _announce_uid(self.control, uid, self.clock)
            self.acknowledged_uid = uid
            self.control.close()
            self.control = None
        return replace(launch, provider_lease=descriptor, acknowledged_uid=self.acknowledged_uid)

    def account_operation_not_started(
        self, value: dict[str, object], reason: str
    ) -> dict[str, object]:
        refuse = getattr(self.policy, "account_operation_not_started", None)
        if not callable(refuse):
            raise HeldError("Root account refusal owner unavailable")
        return cast("dict[str, object]", refuse(value, reason))

    def verify_tree(self, launch: Launch) -> None:
        self.policy.verify_tree(launch)

    def render(self, launch: Launch, paths: RunPaths) -> Invocation:
        return self.policy.render(launch, paths)

    def _status_custody(self, launch: Launch) -> None:
        if (
            launch.mode != "CALL"
            or launch.kind != "STATUS"
            or self.descriptor is None
            or self.acknowledged_uid != launch.cli_uid
            or self.control is not None
            or self.home_custody is None
            or self.home_custody is not launch.home_custody
        ):
            raise HeldError("STATUS requires its acknowledged held UID and HOME lease")
        _require_lock(self.descriptor)

    def status_timeout(self, launch: Launch) -> int:
        self._status_custody(launch)
        ceiling = launch.timeout_ms
        if type(ceiling) is not int:
            raise HeldError("STATUS context timeout unavailable")
        return _status_timeout(self.policy, launch, ceiling)

    def status_fence(self, launch: Launch) -> None:
        self._status_custody(launch)
        fence = getattr(self.policy, "status_fence", None)
        if not callable(fence):
            raise HeldError("STATUS post-run custody owner unavailable")
        fence(launch)

    def clock_observation(
        self, peer: tuple[int, int, int], nonce: str, *, deadline_ns: int | None = None
    ) -> ClockObservation:
        if self.descriptor is not None or self.acknowledged_uid is not None:
            raise HeldError("clock metadata cannot use a CLI lease")
        if self.control is None:
            # Existing direct Root DATA/test seam; actual workers always own control.
            observe = getattr(self.policy, "clock_observation", None)
            if not callable(observe):
                raise HeldError("native IMAGE clock observation owner unavailable")
            result = observe(peer, nonce)
            if type(result) is not ClockObservation:
                raise HeldError("native IMAGE clock observation unavailable")
            return result
        if self.clock is None or type(deadline_ns) is not int:
            raise HeldError("clock metadata deadline unavailable")
        control = self.control
        remaining = deadline_ns - _now(self.clock)
        if remaining <= 0 or not select.select([], [control], [], _seconds(remaining))[1]:
            raise HeldError("clock metadata deadline")
        data = b"M" + nonce.encode("ascii")
        if len(data) != _METADATA_NOTICE_BYTES or control.send(data) != len(data):
            raise HeldError("clock metadata control unavailable")
        remaining = deadline_ns - _now(self.clock)
        if remaining <= 0 or not select.select([control], [], [], _seconds(remaining))[0]:
            raise HeldError("clock metadata deadline")
        raw, ancillary, flags, _ = control.recvmsg(
            _EXIT_BYTES + 1, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
        )
        _close(_extract_rights(ancillary))
        if (
            ancillary
            or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
            or _now(self.clock) >= deadline_ns
            or not raw.startswith(b"R")
        ):
            raise HeldError("clock metadata unavailable")
        try:
            value = json.loads(raw[1:], object_pairs_hook=_exit_pairs)
            if (
                type(value) is not dict
                or set(value)
                != {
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
                or value["helper_reply"] != "CLOCK"
                or type(value["helper_version"]) is not int
                or value["helper_version"] != _CLOCK_VERSION
            ):
                raise HeldError("clock metadata receipt refused")
            result = ClockObservation(
                **{
                    name: value[name]
                    for name in (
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
                    )
                }
            )
            if (
                json.dumps(
                    result.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
                ).encode("ascii")
                != raw[1:]
                or result.nonce != nonce
                or (result.peer_pid, result.peer_uid) != peer[:2]
            ):
                raise HeldError("clock metadata receipt differs")
            return result
        finally:
            control.close()
            self.control = None

    def prepare_account(self, launch: Launch) -> Launch:
        if (
            self.descriptor is None
            or self.acknowledged_uid != launch.cli_uid
            or self.control is not None
            or self.home_custody is not None
        ):
            raise HeldError("account preparation requires acknowledged root UID lease")
        prepare = getattr(self.policy, "prepare_account", None)
        if not callable(prepare):
            raise HeldError("native account preparation owner unavailable")
        prepared = prepare(launch, self.descriptor)
        if type(prepared) is not Launch or prepared.home_custody is None:
            raise HeldError("native account preparation custody unavailable")
        self.home_custody = prepared.home_custody
        return prepared

    def close(self) -> None:
        try:
            if self.home_custody is not None:
                self.home_custody.close()
                self.home_custody = None
        finally:
            if self.control is not None:
                self.control.close()
                self.control = None
            if self.descriptor is not None:
                os.close(self.descriptor)
                self.descriptor = None


def _worker(
    connection: socket.socket,
    policy: RootPolicy,
    clock: ClockPort,
    runs: Path,
    parent: int,
    control: socket.socket,
) -> NoReturn:
    _close_except({0, 1, 2, connection.fileno(), control.fileno()})
    lease = _LeasedPolicy(policy, runs, control, clock)
    try:
        _worker_identity(parent)
        serve_connection(
            connection,
            policy=lease,
            clock=clock,
            run_root=runs,
            request_timeout_ms=_REQUEST_TIMEOUT_MS,
        )
    except (HelperError, OSError, ValueError):
        # Fixed refusal at this isolated connection; no caller bytes are logged.
        os._exit(78)
    except BaseException:  # noqa: BLE001 - isolated worker exits without printing secret-bearing data.
        os._exit(70)
    finally:
        lease.close()
        connection.close()
    os._exit(0)


def _worker_identity(parent: int) -> None:
    os.setpgid(0, 0)
    signal.signal(signal.SIGTERM, _worker_shutdown)
    library = ctypes.CDLL(None, use_errno=True)
    if library.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
        raise HelperError("helper parent changed")
    if library.prctl(36, 1, 0, 0, 0) != 0:
        raise HelperError("helper subreaper unavailable")


def _worker_shutdown(_number: int, _frame: FrameType | None) -> NoReturn:
    raise WorkerShutdownError("IMAGE worker shutdown requested")


def _daemon_shutdown(_number: int, _frame: FrameType | None) -> NoReturn:
    raise SystemExit(0)


def _announce_uid(control: socket.socket, uid: int, clock: ClockPort) -> None:
    if type(uid) is not int or uid not in _UIDS.values():
        raise HeldError("invalid dedicated worker uid")
    if control.send(_UID_NOTICE.pack(uid)) != _UID_NOTICE.size:
        raise HeldError("worker UID notice failed")
    # A parent may be reaping another dedicated uid. This fixed control-only budget
    # does not alter any CLI/cloud deadline or the five-second TERM grace.
    deadline = _now(clock) + _WORKER_GRACE_NS
    remaining = deadline - _now(clock)
    if remaining <= 0 or not select.select([control], [], [], _seconds(remaining))[0]:
        raise HeldError("worker UID acknowledgement deadline")
    payload, ancillary, flags, _ = control.recvmsg(
        2, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
    )
    _close(_extract_rights(ancillary))
    if payload != _ACK_UID or ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        raise HeldError("invalid worker UID acknowledgement")


def _record_metadata_request(
    worker: _WorkerLease,
    packet: tuple[bytes, list[tuple[int, int, bytes]], int],
    *,
    acknowledge: bool,
    policy: RootPolicy | None,
    clock: ClockPort | None,
) -> None:
    payload, ancillary, flags = packet
    if (
        len(payload) != _METADATA_NOTICE_BYTES
        or ancillary
        or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
        or not _CLOCK_NONCE.fullmatch(payload[1:].decode("ascii", errors="replace"))
    ):
        raise HeldError("clock metadata control refused")
    worker.phase = _WorkerPhase.METADATA
    worker.nonce = payload[1:].decode("ascii")
    if (
        not acknowledge
        or policy is None
        or clock is None
        or worker.peer is None
        or worker.deadline is None
        or worker.cleanup_deadline is None
        or _now(clock) >= worker.deadline
    ):
        worker.metadata_failed = True
        return
    begin = getattr(policy, "begin_clock_observation", None)
    if not callable(begin):
        worker.metadata_failed = True
        return
    previous = signal.pthread_sigmask(
        signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT, signal.SIGQUIT}
    )
    try:
        # Operation owns no child until first poll, AFTER retention in this lease.
        worker.operation = begin(
            worker.peer,
            worker.nonce,
            deadline_ns=worker.deadline,
            cleanup_deadline_ns=worker.cleanup_deadline,
        )
    except (HelperError, OSError, ValueError, RuntimeError):
        worker.metadata_failed = True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)
    return


def _record_worker_uid(
    worker: _WorkerLease,
    *,
    acknowledge: bool,
    policy: RootPolicy | None = None,
    clock: ClockPort | None = None,
) -> None:
    if worker.phase is not _WorkerPhase.WAITING_UID:
        raise HeldError("worker UID notice already resolved")
    payload, ancillary, flags, _ = worker.control.recvmsg(
        _EXIT_BYTES + 1, socket.CMSG_SPACE(_REQUEST_RIGHTS_BYTES), socket.MSG_CMSG_CLOEXEC
    )
    _close(_extract_rights(ancillary))
    if len(payload) == _METADATA_NOTICE_BYTES and payload.startswith(b"M"):
        _record_metadata_request(
            worker, (payload, ancillary, flags), acknowledge=acknowledge, policy=policy, clock=clock
        )
        return
    if not payload and not ancillary and not flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
        # The sole root worker closed its private channel before any ACK. Its IMAGE
        # launch path cannot fork a CLI until that ACK, so this is explicit NO_LAUNCH.
        worker.phase = _WorkerPhase.NO_LAUNCH
        return
    if (
        len(payload) != _UID_NOTICE.size
        or ancillary
        or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
    ):
        raise HeldError("unconfirmed worker UID")
    uid = _UID_NOTICE.unpack(payload)[0]
    if uid not in _UIDS.values():
        raise HeldError("worker UID outside IMAGE table")
    worker.uid = uid
    worker.phase = _WorkerPhase.ACKNOWLEDGED
    if acknowledge:
        try:
            sent = worker.control.send(_ACK_UID)
        except (BrokenPipeError, ConnectionResetError):
            # Identity is already recorded. Reap/sweep only this dead worker's uid.
            return
        if sent != len(_ACK_UID):
            raise HeldError("worker UID acknowledgement failed")


def _metadata_closed(operation: ClockOperation) -> bool:
    return operation.closed


def _metadata_worker(worker: _WorkerLease) -> bool:
    return worker.phase is _WorkerPhase.METADATA


def _poll_metadata(worker: _WorkerLease, clock: ClockPort) -> None:
    operation = worker.operation
    if operation is not None and not _metadata_closed(operation):
        if (
            worker.wait_status is not None
            or worker.metadata_failed
            or worker.deadline is None
            or _now(clock) >= worker.deadline
        ):
            worker.metadata_failed = True
            if not worker.cleanup_started and worker.cleanup_timeout_ns is not None:
                worker.cleanup_deadline = min(
                    worker.cleanup_deadline or _now(clock), _now(clock) + worker.cleanup_timeout_ns
                )
                worker.cleanup_started = True
            operation.abort()
        try:
            result = operation.poll()
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
            worker.metadata_failed = True
            operation.abort()
            result = None
        if result is not None:
            if (
                type(result) is not ClockObservation
                or not _metadata_closed(operation)
                or worker.metadata_failed
                or worker.deadline is None
                or _now(clock) >= worker.deadline
            ):
                worker.metadata_failed = True
            else:
                raw = b"R" + json.dumps(
                    result.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
                ).encode("ascii")
                try:
                    if worker.control.send(raw) != len(raw):
                        worker.metadata_failed = True
                except (BlockingIOError, BrokenPipeError, ConnectionResetError):
                    worker.metadata_failed = True
                worker.metadata_sent = not worker.metadata_failed
    if (operation is None or _metadata_closed(operation)) and not worker.metadata_sent:
        with suppress(BlockingIOError, BrokenPipeError, ConnectionResetError):
            worker.control.send(b"H")
        worker.metadata_sent = True


def _reap_metadata_worker(pid: int, worker: _WorkerLease, clock: ClockPort) -> bool:
    if worker.wait_status is None:
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if reaped:
            worker.wait_status = status
    _poll_metadata(worker, clock)
    if worker.wait_status is not None and (worker.operation is None or worker.operation.closed):
        worker.control.close()
        return True
    return False


def _reap_workers(workers: dict[int, _WorkerLease], clock: ClockPort) -> None:
    for pid, worker in tuple(workers.items()):
        if _metadata_worker(worker):
            if _reap_metadata_worker(pid, worker, clock):
                del workers[pid]
            continue
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if not reaped:
            continue
        del workers[pid]
        try:
            if worker.phase is _WorkerPhase.WAITING_UID:
                _record_worker_uid(worker, acknowledge=False)
            if _metadata_worker(worker):
                worker.wait_status = status
                workers[pid] = worker
                continue
            if worker.phase is _WorkerPhase.NO_LAUNCH:
                continue
            if worker.uid is None:
                raise HeldError("worker cleanup identity missing")
            if status != 0:
                _sweep_orphans(worker.uid, clock)
        finally:
            if not _metadata_worker(worker):
                worker.control.close()


def _daemon_lock(root: Path) -> int:
    descriptor = os.open(
        root / "helper.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, _OWNER_MODE
    )
    try:
        _require_lock(descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _require_lock(descriptor: int) -> None:
    details = os.fstat(descriptor)
    if (
        not stat.S_ISREG(details.st_mode)
        or details.st_uid != 0
        or details.st_nlink != 1
        or stat.S_IMODE(details.st_mode) != _OWNER_MODE
    ):
        raise HelperError("helper lock custody refused")


def _stale_endpoint(endpoint: Path) -> None:
    try:
        details = endpoint.lstat()
    except FileNotFoundError:
        return
    if (
        not stat.S_ISSOCK(details.st_mode)
        or details.st_uid != 0
        or details.st_gid != ATTESTD_UID
        or stat.S_IMODE(details.st_mode) != _SOCKET_MODE
    ):
        raise HelperError("helper endpoint custody refused")
    endpoint.unlink()


def _signal_workers(workers: dict[int, _WorkerLease], kind: signal.Signals) -> None:
    for pid, worker in tuple(workers.items()):
        if worker.wait_status is not None:
            continue
        try:
            os.kill(pid, kind)
        except ProcessLookupError:
            continue


def _wait_workers(workers: dict[int, _WorkerLease], clock: ClockPort, budget: int) -> bool:
    if not workers:
        return True
    deadline = _now(clock) + budget
    for _ in range(budget // RSS_INTERVAL_NS + 1):
        _reap_workers(workers, clock)
        if not workers:
            return True
        remaining = deadline - _now(clock)
        if remaining <= 0:
            break
        select.select([], [], [], _seconds(min(RSS_INTERVAL_NS, remaining)))
    return not workers


def _remaining_worker_stop(workers: dict[int, _WorkerLease], clock: ClockPort, ceiling: int) -> int:
    now = _now(clock)
    remaining = [
        worker.cleanup_deadline - now
        for worker in workers.values()
        if worker.operation is not None
        and not _metadata_closed(worker.operation)
        and worker.cleanup_deadline is not None
    ]
    return max(0, min(ceiling, *remaining)) if remaining else ceiling


def _stop_workers(workers: dict[int, _WorkerLease], clock: ClockPort) -> None:
    errors: list[BaseException] = []
    for worker in workers.values():
        if worker.operation is not None and not _metadata_closed(worker.operation):
            worker.metadata_failed = True
            worker.cleanup_deadline = min(
                worker.cleanup_deadline or _now(clock), _now(clock) + _WORKER_GRACE_NS
            )
            worker.operation.abort()
    _signal_workers(workers, signal.SIGTERM)
    try:
        _wait_workers(workers, clock, _remaining_worker_stop(workers, clock, _WORKER_GRACE_NS))
    except BaseException as error:  # noqa: BLE001 - force cleanup after an observation failure.
        errors.append(error)
    finally:
        _signal_workers(workers, signal.SIGKILL)
    try:
        if not _wait_workers(workers, clock, _remaining_worker_stop(workers, clock, TERM_GRACE_NS)):
            errors.append(HeldError("worker stop not confirmed"))
    except BaseException as error:  # noqa: BLE001 - retain unknown reaping, never block indefinitely.
        errors.append(error)
    if errors:
        raise HeldError("IMAGE workers cleanup not confirmed") from BaseExceptionGroup(
            "worker cleanup failures", errors
        )


def _sweep_all_cli(clock: ClockPort) -> None:
    errors: list[BaseException] = []
    for uid in sorted(_UIDS.values()):
        try:
            _sweep_orphans(uid, clock)
        except BaseException as error:  # noqa: BLE001 - still attempt the other fixed dedicated uids.
            errors.append(error)
    if errors:
        raise HeldError("dedicated CLI cleanup not confirmed") from BaseExceptionGroup(
            "CLI cleanup failures", errors
        )


def _daemon_startup(clock: ClockPort) -> None:
    # Called only while holding the exclusive root helper.lock, before bind/listen.
    library = ctypes.CDLL(None, use_errno=True)
    if library.prctl(36, 1, 0, 0, 0) != 0:
        raise HeldError("daemon subreaper unavailable")
    _sweep_all_cli(clock)


def _daemon_cleanup(workers: dict[int, _WorkerLease], clock: ClockPort) -> None:
    errors: list[BaseException] = []
    try:
        _stop_workers(workers, clock)
    except BaseException as error:  # noqa: BLE001 - full uid cleanup must run even after worker errors.
        errors.append(error)
    try:
        _sweep_all_cli(clock)
    except BaseException as error:  # noqa: BLE001 - preserve both independent cleanup failures.
        errors.append(error)
    if errors:
        raise HeldError("daemon cleanup not confirmed") from BaseExceptionGroup(
            "daemon cleanup failures", errors
        )


def serve_forever(
    *, policy: RootPolicy, clock: ClockPort, startup_notice: _StartupNotice | None = None
) -> None:
    """Fixed root listener; uid1120 is the only accepted client and owns every call body."""
    _root_main()
    root = Path("/run/brain")
    _directory(root, 0, _RUN_MODE)
    runs = root / "calls"
    if not runs.exists():
        runs.mkdir(mode=_RUN_MODE)
        created = runs.lstat()
        directory = os.open(runs, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            held, named = os.fstat(directory), runs.lstat()
            before = (
                created.st_dev,
                created.st_ino,
                created.st_mode,
                created.st_uid,
                created.st_gid,
            )
            if (
                not stat.S_ISDIR(created.st_mode)
                or (created.st_uid, created.st_gid) != (0, 0)
                or before != (held.st_dev, held.st_ino, held.st_mode, held.st_uid, held.st_gid)
                or before != (named.st_dev, named.st_ino, named.st_mode, named.st_uid, named.st_gid)
            ):
                raise HelperError("unprotected IMAGE directory")
            os.fchmod(directory, _RUN_MODE)
            expected = (created.st_dev, created.st_ino, stat.S_IFDIR | _RUN_MODE, 0, 0)
            after, named = os.fstat(directory), runs.lstat()
            if expected != (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_uid,
                after.st_gid,
            ) or expected != (
                named.st_dev,
                named.st_ino,
                named.st_mode,
                named.st_uid,
                named.st_gid,
            ):
                raise HelperError("unprotected IMAGE directory")
        finally:
            os.close(directory)
    _directory(runs, 0, _RUN_MODE)
    endpoint = root / "helper.sock"
    lock = _daemon_lock(root)
    previous = signal.signal(signal.SIGTERM, _daemon_shutdown)
    try:
        if startup_notice is None:
            _accept_loop(endpoint, runs, lock, policy, clock)
        else:
            _accept_loop(endpoint, runs, lock, policy, clock, startup_notice=startup_notice)
    finally:
        if startup_notice is not None:
            startup_notice.close()
        signal.signal(signal.SIGTERM, previous)
        os.close(lock)


def _metadata_readers(
    workers: dict[int, _WorkerLease], clock: ClockPort, listener: socket.socket
) -> tuple[dict[int, _WorkerLease], list[int]]:
    for worker in workers.values():
        if _metadata_worker(worker):
            _poll_metadata(worker, clock)
    pending = {
        worker.control.fileno(): worker
        for worker in workers.values()
        if worker.phase is _WorkerPhase.WAITING_UID
    }
    metadata_fds = [
        fd
        for worker in workers.values()
        if worker.operation is not None and not _metadata_closed(worker.operation)
        for fd in worker.operation.descriptors
    ]
    return pending, [listener.fileno(), *pending, *metadata_fds]


def _accept_loop(
    endpoint: Path,
    runs: Path,
    lock: int,
    policy: RootPolicy,
    clock: ClockPort,
    *,
    startup_notice: _StartupNotice | None = None,
) -> None:
    # Exclusive root daemon lock proves no conforming live helper owns this protected socket.
    _daemon_startup(clock)
    _stale_endpoint(endpoint)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(endpoint))
        identity = endpoint.lstat()
        os.chown(endpoint, 0, ATTESTD_UID)
        endpoint.chmod(_SOCKET_MODE)
        listener.listen(_MAX_WORKERS)
        workers: dict[int, _WorkerLease] = {}
        try:
            if startup_notice is not None:
                _directory(endpoint.parent, 0, _RUN_MODE)
                current = endpoint.lstat()
                if (
                    not stat.S_ISSOCK(current.st_mode)
                    or (current.st_dev, current.st_ino) != (identity.st_dev, identity.st_ino)
                    or (current.st_uid, current.st_gid) != (0, ATTESTD_UID)
                    or stat.S_IMODE(current.st_mode) != _SOCKET_MODE
                    or current.st_nlink != 1
                    or listener.getsockname() != str(endpoint)
                    or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
                ):
                    raise HeldError("protected helper listener not ready")
                startup_notice.emit()
            while True:
                _reap_workers(workers, clock)
                pending, readers = _metadata_readers(workers, clock, listener)
                ready = select.select(readers, [], [], 1.0)[0]
                for control in ready:
                    if control in pending:
                        _record_worker_uid(
                            pending[control], acknowledge=True, policy=policy, clock=clock
                        )
                if listener.fileno() not in ready:
                    continue
                connection, _ = listener.accept()
                try:
                    _peer(connection)
                    if len(workers) >= _MAX_WORKERS or any(
                        worker.operation is not None
                        and not _metadata_closed(worker.operation)
                        and worker.cleanup_deadline is not None
                        and _now(clock) >= worker.cleanup_deadline
                        for worker in workers.values()
                    ):
                        continue
                    _fork_worker(connection, listener, lock, policy, clock, runs, workers)
                except HelperError:
                    continue
                finally:
                    connection.close()
        finally:
            listener.close()
            try:
                current = endpoint.lstat()
                if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                    endpoint.unlink()
            finally:
                _daemon_cleanup(workers, clock)


def _fork_worker(
    connection: socket.socket,
    listener: socket.socket,
    lock: int,
    policy: RootPolicy,
    clock: ClockPort,
    runs: Path,
    workers: dict[int, _WorkerLease],
) -> None:
    parent_control, child_control = socket.socketpair(
        socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC
    )
    try:
        parent = os.getpid()
        peer = _peer(connection)
        limits = getattr(policy, "clock_limits", None)
        frame_ms = (
            limits[0] if type(limits) is tuple and len(limits) == _CLOCK_LIMIT_COUNT else None
        )
        cleanup_ms = (
            limits[1] if type(limits) is tuple and len(limits) == _CLOCK_LIMIT_COUNT else None
        )
        accepted = _now(clock)
        deadline = (
            None
            if type(frame_ms) is not int or not 0 < frame_ms <= CLOUD_CEILING_MS
            else accepted + min(_REQUEST_TIMEOUT_MS, frame_ms) * _MILLISECONDS
        )
        cleanup_timeout_ns = (
            None
            if type(cleanup_ms) is not int or not 0 < cleanup_ms <= CLOUD_CEILING_MS
            else cleanup_ms * _MILLISECONDS
        )
        cleanup_deadline = (
            None
            if cleanup_timeout_ns is None or deadline is None
            else deadline + cleanup_timeout_ns
        )
        pid = os.fork()
        if pid == 0:
            parent_control.close()
            listener.close()
            os.close(lock)
            _worker(connection, policy, clock, runs, parent, child_control)
        parent_control.setblocking(False)  # noqa: FBT003 - native socket flag API.
        workers[pid] = _WorkerLease(
            parent_control,
            peer=peer,
            deadline=deadline,
            cleanup_deadline=cleanup_deadline,
            cleanup_timeout_ns=cleanup_timeout_ns,
        )
    except BaseException:
        parent_control.close()
        raise
    finally:
        child_control.close()


class AccountOperationBusyError(HelperError):
    """Actual nonblocking provider flock refused; no operation child was created."""


@dataclass(frozen=True)
class AccountOperationTerminal:
    value: dict[str, object]


_ACCOUNT_LOOKUP_BUDGET_FIELDS: Final = 2


def _account_operation_lookup(  # noqa: C901, PLR0912, PLR0915 - Keep bounded metadata dispatch and send on the same owned socket.
    request: bytes,
    policy: RootPolicy,
    clock: ClockPort,
    connection: socket.socket,
    peer: tuple[int, int, int],
    exchange: _Exchange,
    *,
    frame_bounds: tuple[int, int],
) -> AccountOperationTerminal | None:
    """Distinct read-only purpose; no provider lock/UID grant/RUN or current permit."""
    try:
        value = json.loads(request, object_pairs_hook=_exit_pairs)
    except (UnicodeError, ValueError, RecursionError):
        return None
    if (
        type(value) is not dict
        or value.get("format") != "helper.account-operation.lookup.request.v1"
    ):
        return None
    if (
        len(request) > _ACCOUNT_METADATA_BYTES
        or json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "ascii"
        )
        != request
    ):
        raise HelperError("noncanonical account metadata lookup")
    concrete = policy.policy if type(policy) is _LeasedPolicy else policy
    if not any(
        module is not None and type(concrete) is getattr(module, "RootPolicy", None)
        for module in (
            sys.modules.get("brain_root_policy"),
            sys.modules.get("deploy.router.brain_root_policy"),
        )
    ):
        raise HeldError("actual Root metadata policy owner required")
    module = getattr(concrete, "operation_module", None)
    if module is None:
        raise HeldError("Root retained metadata owner unavailable")
    original, core_claim, nonce = module.lookup_request(value)
    bounds_value: object = frame_bounds
    if (
        type(bounds_value) is not tuple
        or len(bounds_value) != _ACCOUNT_LOOKUP_BUDGET_FIELDS
        or any(type(v) is not int or v < 0 for v in bounds_value)
        or bounds_value[1] <= bounds_value[0]
    ):
        raise HeldError("actual Root metadata frame bounds required")
    started_ns, deadline_ns = frame_bounds
    limits = getattr(concrete, "clock_limits", None)
    if (
        type(limits) is not tuple
        or len(limits) != _ACCOUNT_LOOKUP_BUDGET_FIELDS
        or type(limits[0]) is not int
        or not 1 <= limits[0] <= CLOUD_CEILING_MS
        or type(started_ns) is not int
        or started_ns < 0
    ):
        raise HeldError("actual Root metadata frame budget required")
    deadline_ns = min(deadline_ns, started_ns + limits[0] * _MILLISECONDS)
    last_io = started_ns

    def io_now() -> int:
        nonlocal last_io
        observed = _now(clock)
        if observed < last_io or observed >= deadline_ns:
            raise HeldError("account metadata original frame deadline or rollback")
        last_io = observed
        return observed

    io_now()
    connection.settimeout(
        0.0
    )  # Lookup owns this connection; error teardown cannot block on a legacy sendall.
    operator = module.AccountOperationOperator(
        concrete, getattr(concrete, "account_homes", None), clock, concrete
    )
    if _peer(connection) != peer:
        raise HeldError("account metadata peer changed")
    reply = operator.lookup(
        original, core_claim, nonce, peer, _deadline_ns=deadline_ns, _started_ns=last_io
    )
    observed_last = getattr(operator, "_lookup_last_ns", None)
    if type(observed_last) is not int or observed_last < last_io:
        raise HeldError("account metadata owned Clock observation missing")
    last_io = observed_last
    io_now()
    if _peer(connection) != peer:
        raise HeldError("account metadata peer or deadline changed")
    _completed_control_input(connection, allow_cancel=False)
    exchange.receipt_started = True
    raw = json.dumps(reply, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(raw) <= _ACCOUNT_METADATA_BYTES:
        raise HelperError("account metadata reply exceeds existing cap")
    payload = _LENGTH.pack(len(raw)) + raw
    sent = 0
    while sent < len(payload):
        remaining = deadline_ns - io_now()
        if remaining <= 0 or not select.select([], [connection], [], _seconds(remaining))[1]:
            raise HeldError("account metadata reply deadline")
        if _peer(connection) != peer:
            raise HeldError("account metadata reply peer changed")
        try:
            count = connection.send(payload[sent:], socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL)
        except BlockingIOError:
            continue
        if count <= 0:
            raise HelperError("account metadata reply incomplete")
        sent += count
    io_now()
    return AccountOperationTerminal(reply)


def _dispatch_account_operation(
    request: bytes,
    policy: RootPolicy,
    clock: ClockPort,
    connection: socket.socket,
    peer: tuple[int, int, int],
    run_root: Path,
    exchange: _Exchange,
) -> AccountOperationTerminal | None:
    value = _operation_request(request)
    if value is not None:
        resolve = getattr(policy, "resolve_account_operation", None)
        if not callable(resolve):
            raise HeldError("Root account operation owner unavailable")
        try:
            launch = resolve(value)
        except (AccountOperationBusyError, HeldError) as error:
            refuse = getattr(policy, "account_operation_not_started", None)
            if not callable(refuse):
                raise
            reason = (
                "ACCOUNT_BUSY" if isinstance(error, AccountOperationBusyError) else "PROFILE_HELD"
            )
            terminal = refuse(value, reason)
            exchange.receipt_started = True
            _completed_control_input(connection, allow_cancel=True)
            _send_account_operation_frame(connection, terminal)
            return AccountOperationTerminal(terminal)
        concrete = launch.policy
        module = concrete.operation_module
        operator = module.AccountOperationOperator(
            concrete, concrete.account_homes, clock, concrete
        )
        terminal = operator.run(launch, peer, connection, run_root=run_root)
        exchange.receipt_started = True
        _completed_control_input(connection, allow_cancel=not operator.control_consumed)
        _send_account_operation_frame(connection, terminal)
        return AccountOperationTerminal(terminal)
    return None


def _operation_request(raw: bytes) -> dict[str, object] | None:
    try:
        value = json.loads(raw, object_pairs_hook=_exit_pairs)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if type(value) is not dict or value.get("format") != "helper.account-operation.request.v1":
        return None
    if (
        len(raw) > _ACCOUNT_METADATA_BYTES
        or json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "ascii"
        )
        != raw
    ):
        raise HelperError("noncanonical account operation request")
    return value


def _send_account_operation_frame(connection: socket.socket, terminal: dict[str, object]) -> None:
    raw = json.dumps(terminal, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(raw) <= _ACCOUNT_METADATA_BYTES:
        raise HelperError("account operation terminal exceeds existing metadata cap")
    connection.sendall(_LENGTH.pack(len(raw)) + raw)


if __name__ == "__main__":
    _main()
