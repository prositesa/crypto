"""Standalone Linux L9 process supervisor kernel; IMAGE integration stays separate.

Only stdlib is imported. The caller supplies image-owned service declarations,
directories, build time, group IDs and the explicit watchdog polling interval.
L10 release discovery and L8 registry delivery are not invented here. No CLI
activates releases, grants trading authority or replaces the retained PID 1.

Key payloads are opaque FIFO bytes matching L6 transport. Only Core authenticates
them. Wiping owned buffers cannot erase interpreter temporaries or kernel memory.
"""

from __future__ import annotations

import base64
import ctypes
import fcntl
import json
import math
import os
import random
import re
import resource
import selectors
import signal
import socket
import stat
import struct
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Literal, Protocol, TextIO

NS: Final = 1_000_000_000
MINUTE: Final = 60
HOUR: Final = 60 * MINUTE
BACKOFF_MAX: Final = 300
RESET_AFTER: Final = 10 * MINUTE
CRASH_LIMIT: Final = 10
CRASH_RETRY: Final = 15 * MINUTE
CONFIG_RETRY: Final = 5 * MINUTE
EXIT_CONFIG: Final = 78
WATCHDOG_AGE: Final = 60
CLOCK_STABLE: Final = 30
CLOCK_TIMEOUT: Final = 10 * MINUTE
# Sampling tolerance is an engineering bound, not a new registry default.
CLOCK_OFFSET_TOLERANCE_NS: Final = NS
APPLICATION_GRACE: Final = 25
SSH_GRACE: Final = 3
STATUS_INTERVAL: Final = 5
LOG_BYTES: Final = 16 * 1024 * 1024
LOG_COPIES: Final = 8
STDOUT_LINES: Final = 20
KEY_LIMIT: Final = 1024
LINE_LIMIT: Final = 8192
CONTROL_LIMIT: Final = 1024
READ_BYTES: Final = 65536
CORE_UID: Final = 1001
PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
KEY_FD: Final = 3
_CHILD_FAILURE: Final = 127
_PR_SET_DUMPABLE: Final = 4
_PR_SET_CHILD_SUBREAPER: Final = 36
_SAFE_FD: Final = 10
_UIDS: Final = {"sshd": 0, "core": CORE_UID, "portal": PORTAL_UID}
_ENV: Final = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONUTF8": "1",
}
_Name = Literal["sshd", "core", "portal"]
_KEY_TEXT: Final = re.compile(r"tvk1\.[A-Za-z0-9_.-]+")
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f-\x9f]")


class SupervisorError(ValueError):
    """Closed refusal; foreign text and payloads never become diagnostics."""


class Clock(Protocol):
    def wall_ns(self) -> int: ...
    def mono_ns(self) -> int: ...


class NativeClock:
    """Explicit IMAGE clock boundary; this standalone file cannot import trader_domain."""

    @staticmethod
    def wall_ns() -> int:
        return time.time_ns()  # noqa: TID251 -- Explicit standalone IMAGE clock boundary.

    @staticmethod
    def mono_ns() -> int:
        return time.monotonic_ns()  # noqa: TID251 -- Explicit standalone IMAGE clock boundary.


class State(StrEnum):
    WAITING = "WAITING"
    RUNNING = "RUNNING"
    BACKOFF = "BACKOFF"
    CONFIGURATION = "CONFIGURATION"
    CRASH_LOOP = "CRASH_LOOP"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


@dataclass(slots=True)
class RestartPolicy:
    """Unexpected exit history uses monotonic time, including configuration exits."""

    failures: int = 0
    crashes: deque[int] = field(default_factory=deque)

    def exited(self, started: int, now: int, code: int, jitter: float) -> tuple[State, int]:
        if now < started or not math.isfinite(jitter) or not 0 <= jitter <= 1:
            raise SupervisorError("restart timing refused")
        if now - started >= RESET_AFTER * NS:
            self.failures = 0
        while self.crashes and now - self.crashes[0] >= HOUR * NS:
            self.crashes.popleft()
        self.crashes.append(now)
        self.failures += 1
        if len(self.crashes) > CRASH_LIMIT:
            return State.CRASH_LOOP, now + CRASH_RETRY * NS
        if code == EXIT_CONFIG:
            return State.CONFIGURATION, now + CONFIG_RETRY * NS
        base = min(BACKOFF_MAX, 2 ** min(self.failures - 1, CRASH_LIMIT))
        delay = max(1.0, base * (1 + jitter) / 2)
        return State.BACKOFF, now + int(delay * NS)


@dataclass(slots=True)
class ClockGate:
    """A backwards step resets stability; a timeout is visibly flagged."""

    floor_ns: int
    began_ns: int
    stable_since: int | None = None
    offset_ns: int | None = None
    last_wall: int | None = None
    last_mono: int | None = None
    timed_out: bool = False

    def ready(self, wall: int, mono: int) -> bool:
        if mono < self.began_ns or (self.last_mono is not None and mono < self.last_mono):
            raise SupervisorError("monotonic regression refused")
        offset = wall - mono
        regressed = self.last_wall is not None and wall < self.last_wall
        unstable = (
            self.offset_ns is None
            or abs(offset - self.offset_ns) > CLOCK_OFFSET_TOLERANCE_NS
            or regressed
        )
        if unstable or wall < self.floor_ns:
            self.stable_since = mono if wall >= self.floor_ns else None
            self.offset_ns = offset
        self.last_wall, self.last_mono = wall, mono
        if mono - self.began_ns >= CLOCK_TIMEOUT * NS:
            self.timed_out = True
            return True
        return (
            self.stable_since is not None
            and wall >= self.floor_ns
            and mono - self.stable_since >= CLOCK_STABLE * NS
        )


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    """Trusted IMAGE declaration, never an inferred manifest or socket command."""

    name: _Name
    argv: tuple[str, ...]
    cwd: Path
    supplementary_groups: tuple[int, ...] = ()
    nproc: int = 512

    def __post_init__(self) -> None:
        if self.name not in _UIDS or not self.argv or not Path(self.argv[0]).is_absolute():
            raise SupervisorError("service declaration refused")
        if not self.cwd.is_absolute() or any(
            type(word) is not str or not word or "\x00" in word for word in self.argv
        ):
            raise SupervisorError("service arguments refused")
        if type(self.nproc) is not int or self.nproc <= 0:
            raise SupervisorError("service limits refused")
        if len(set(self.supplementary_groups)) != len(self.supplementary_groups) or any(
            type(group) is not int or group < 0 for group in self.supplementary_groups
        ):
            raise SupervisorError("service groups refused")
        if self.name == "sshd" and self.supplementary_groups:
            raise SupervisorError("sshd groups refused")

    def environment(self) -> dict[str, str]:
        return _ENV | {"HOME": "/" if self.name == "sshd" else f"/home/{self.name}"}

    def command(self) -> tuple[str, ...]:
        if self.name == "sshd":
            return self.argv
        groups = (
            (f"--groups={','.join(str(group) for group in self.supplementary_groups)}",)
            if self.supplementary_groups
            else ("--clear-groups",)
        )
        uid = _UIDS[self.name]
        return (
            "/usr/bin/setpriv", f"--reuid={uid}", f"--regid={uid}", *groups,
            "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all",
            "--ambient-caps=-all", "--", "/usr/bin/prlimit", "--core=0",
            f"--nproc={self.nproc}", "--", *self.argv,
        )


def core_service(release: Path, bootstrap: Path, groups: tuple[int, ...]) -> ServiceSpec:
    """Use the actual guarded L8 entry; release selection belongs to the future caller."""
    return ServiceSpec(
        "core",
        (str(release / "venv/bin/python"), "-I", "-B", "-m", "trader.sys.service",
         "--bootstrap", str(bootstrap), "--vault-key-fd", str(KEY_FD)),
        release, groups,
    )


class KeyPayload:
    """Opaque FIFO custody; each Core launch gets a new owned pipe, never repr material."""

    def __init__(self, payload: bytearray) -> None:
        if len(payload) >= KEY_LIMIT:
            payload[:] = bytes(len(payload))
            raise SupervisorError("key payload limit refused")
        self._payload = payload
        self._closed = False

    @classmethod
    def take_fifo(cls, descriptor: int) -> KeyPayload:
        payload = bytearray()
        try:
            if not stat.S_ISFIFO(os.fstat(descriptor).st_mode):
                raise SupervisorError("key input is not a FIFO")
            while len(payload) < KEY_LIMIT:
                part = os.read(descriptor, KEY_LIMIT - len(payload))
                if not part:
                    break
                payload.extend(part)
                del part
            return cls(payload)
        except BaseException:
            payload[:] = bytes(len(payload))
            raise
        finally:
            os.close(descriptor)

    def pipe(self, *, uid: int) -> int:
        if self._closed:
            raise SupervisorError("key custody closed")
        reader, writer = os.pipe2(os.O_CLOEXEC)
        try:
            os.fchown(reader, uid, uid)
            os.fchmod(reader, 0o600)
            view = memoryview(self._payload)
            while view:
                count = os.write(writer, view)
                if count <= 0:
                    raise SupervisorError("key pipe write refused")
                view = view[count:]
        except BaseException:
            os.close(reader)
            raise
        finally:
            os.close(writer)
        return reader

    def patterns(self) -> tuple[str, ...]:
        variants: set[str] = set()
        if self._payload:
            variants.update((
                self._payload.hex(), self._payload.hex().upper(),
                base64.b64encode(self._payload).decode("ascii"),
                base64.urlsafe_b64encode(self._payload).decode("ascii"),
            ))
        for line in self._payload.splitlines():
            value = line.partition(b"=")[2]
            if value:
                variants.add(value.decode("ascii", errors="replace"))
            pieces = value.split(b".")
            if len(pieces) > 1:
                with suppress(ValueError):
                    raw = base64.urlsafe_b64decode(pieces[1] + b"=" * (-len(pieces[1]) % 4))
                    variants.update((
                        raw.hex(), raw.hex().upper(),
                        base64.b64encode(raw).decode("ascii"),
                        base64.urlsafe_b64encode(raw).decode("ascii"),
                        raw.decode("utf-8", errors="replace"),
                    ))
        variants.update(value.rstrip("=") for value in tuple(variants))
        return tuple(sorted((value for value in variants if value), key=len, reverse=True))

    def close(self) -> None:
        self._payload[:] = bytes(len(self._payload))
        self._payload.clear()
        self._closed = True

    def __repr__(self) -> str:
        return "<KeyPayload>"



class SafeDirectory:
    """Held no-follow directory; no creation or repair of IMAGE-owned paths."""

    def __init__(self, path: Path, uid: int) -> None:
        self.path, self.uid = path, uid
        if path.resolve(strict=True) != path:
            raise SupervisorError("directory must be canonical")
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(self.fd)
            if info.st_uid != uid or info.st_mode & 0o022:
                raise SupervisorError("directory ownership refused")
            self.identity = info.st_dev, info.st_ino
            self._sequence = 0
        except BaseException:
            os.close(self.fd)
            raise

    def check(self) -> None:
        info, held = self.path.lstat(), os.fstat(self.fd)
        if (
            (info.st_dev, info.st_ino) != self.identity
            or (held.st_dev, held.st_ino) != self.identity
            or info.st_uid != self.uid
            or info.st_mode & 0o022
            or not stat.S_ISDIR(info.st_mode)
            or self.path.resolve(strict=True) != self.path
        ):
            raise SupervisorError("directory identity refused")

    def target(self, name: str, *, mode: int) -> None:
        if not name or "/" in name or name in {".", ".."}:
            raise SupervisorError("file name refused")
        self.check()
        try:
            info = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != self.uid
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != mode
        ):
            raise SupervisorError("file ownership refused")

    def read(self, name: str, limit: int, *, mode: int = 0o600) -> bytes | None:
        self.target(name, mode=mode)
        try:
            descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=self.fd)
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(descriptor)
            current = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            self.target(name, mode=mode)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                raise SupervisorError("file identity refused")
            value = os.read(descriptor, limit + 1)
            if len(value) > limit:
                raise SupervisorError("file limit refused")
            return value
        finally:
            os.close(descriptor)

    def write(self, name: str, value: bytes, *, mode: int = 0o600) -> None:
        self.target(name, mode=mode)
        self._sequence += 1
        temporary = f".supervisor-{os.getpid()}-{self._sequence}"
        descriptor = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            mode, dir_fd=self.fd,
        )
        try:
            os.fchmod(descriptor, mode)
            os.fchown(descriptor, self.uid, -1)
            view = memoryview(value)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise SupervisorError("atomic write refused")
                view = view[written:]
            os.fsync(descriptor)
            self.target(name, mode=mode)
            os.replace(temporary, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            os.close(descriptor)
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=self.fd)

    def close(self) -> None:
        os.close(self.fd)


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SupervisorError("duplicate metadata key refused")
        result[key] = value
    return result


def _object(value: bytes) -> dict[str, object]:
    try:
        result: object = json.loads(value, object_pairs_hook=_json_object)
    except (ValueError, UnicodeDecodeError):
        raise SupervisorError("metadata format refused") from None
    if not isinstance(result, dict):
        raise SupervisorError("metadata object refused")
    return result


def heartbeat_fresh(directory: SafeDirectory, now: int, started: int) -> bool:
    """Read actual L8 monotonic timestamp only; no health/readiness verdict is claimed."""
    try:
        payload = directory.read("core.alive", LINE_LIMIT)
        if payload is None:
            return False
        stamp = _object(payload).get("ts_mono_ns")
        return (
            type(stamp) is int and started <= stamp <= now
            and now - stamp <= WATCHDOG_AGE * NS
        )
    except (OSError, SupervisorError):
        return False


class LogSink:
    """Eight total files; sanitized complete records and 20 stdout lines/min/service."""

    def __init__(self, directory: SafeDirectory, patterns: tuple[str, ...], stdout: TextIO) -> None:
        self.directory, self.stdout = directory, stdout
        self._patterns = tuple(
            sorted({_CONTROL.sub("", value) for value in patterns if value}, key=len, reverse=True)
        )
        self._window: dict[str, tuple[int, int]] = {}

    def clean(self, text: str) -> str:
        text = _CONTROL.sub("", text)
        for value in self._patterns:
            if value:
                text = text.replace(value, "***")
        return _KEY_TEXT.sub("***", text)

    def _rotate(self, name: str) -> None:
        for index in range(LOG_COPIES - 1, 0, -1):
            older = f"{name}.{index - 1}" if index > 1 else name
            newer = f"{name}.{index}"
            self.directory.target(older, mode=0o600)
            self.directory.target(newer, mode=0o600)
            if index == LOG_COPIES - 1:
                with suppress(FileNotFoundError):
                    os.unlink(newer, dir_fd=self.directory.fd)
            with suppress(FileNotFoundError):
                os.rename(older, newer, src_dir_fd=self.directory.fd, dst_dir_fd=self.directory.fd)

    def emit(self, name: _Name, text: str, now: int, *, transition: bool = False) -> None:
        cleaned = self.clean(text)
        line = (cleaned[:LINE_LIMIT] + "\n").encode("utf-8", errors="replace")
        filename = f"{name}.log"
        self.directory.target(filename, mode=0o600)
        try:
            size = os.stat(filename, dir_fd=self.directory.fd, follow_symlinks=False).st_size
        except FileNotFoundError:
            size = 0
        if size + len(line) > LOG_BYTES:
            self._rotate(filename)
        descriptor = os.open(
            filename, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600, dir_fd=self.directory.fd,
        )
        try:
            view = memoryview(line)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise SupervisorError("log write refused")
                view = view[written:]
        finally:
            os.close(descriptor)
        warning = bool(re.search(r"\b(?:WARNING|ERROR|CRITICAL|FATAL)\b", cleaned, re.IGNORECASE))
        if not transition and not warning:
            return
        began, count = self._window.get(name, (now, 0))
        if now - began >= MINUTE * NS:
            began, count = now, 0
        if count < STDOUT_LINES:
            self.stdout.write(f"supervisor {name}: {cleaned[:LINE_LIMIT]}\n")
            self.stdout.flush()
            count += 1
        self._window[name] = began, count

    def close(self) -> None:
        self._patterns = ()


@dataclass(slots=True)
class Child:
    pid: int
    log_fd: int


def _child_exec(
    argv: tuple[str, ...], cwd: Path, env: Mapping[str, str], fds: tuple[int, ...]
) -> None:
    incoming, outgoing, null = fds
    try:
        os.setsid()
        os.umask(0o077)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        os.chdir(cwd)
        os.dup2(null, 0)
        os.dup2(outgoing, 1)
        os.dup2(outgoing, 2)
        if incoming >= 0:
            os.dup2(incoming, KEY_FD, inheritable=True)
        else:
            with suppress(OSError):
                os.close(KEY_FD)
        for entry in Path("/proc/self/fd").iterdir():
            descriptor = int(entry.name)
            if descriptor > KEY_FD:
                with suppress(OSError):
                    os.close(descriptor)
        os.execve(argv[0], argv, env)  # noqa: S606 -- Explicit trusted IMAGE declaration.
    except BaseException:  # noqa: BLE001 -- Fork child must never render secrets or tracebacks.
        os._exit(_CHILD_FAILURE)


def _fork_exec(
    argv: tuple[str, ...], cwd: Path, env: Mapping[str, str], incoming: int | None
) -> Child:
    """Mechanics only; Supervisor.start selects the privileged production command."""
    reader, writer = os.pipe2(os.O_CLOEXEC)
    opened = [reader, writer]
    pid: int | None = None
    try:
        null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
        opened.append(null)
        safe: list[int] = []
        for descriptor in (-1 if incoming is None else incoming, writer, null):
            duplicate = (
                fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, _SAFE_FD) if descriptor >= 0 else -1
            )
            safe.append(duplicate)
            if duplicate >= 0:
                opened.append(duplicate)
        pid = os.fork()
        if pid == 0:
            _child_exec(argv, cwd, env, tuple(safe))
            os._exit(_CHILD_FAILURE)
        os.set_blocking(reader, False)
        opened.remove(reader)
        return Child(pid, reader)
    except BaseException:
        if pid is not None and pid > 0:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        raise
    finally:
        for descriptor in opened:
            os.close(descriptor)


def _signal_group(pid: int, number: int) -> None:
    with suppress(ProcessLookupError):
        os.killpg(pid, number)


def harden_root() -> None:
    """Call before taking key fd3 and before starting children or threads."""
    if os.geteuid() != 0:
        raise SupervisorError("supervisor root required")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(_PR_SET_DUMPABLE, 0, 0, 0, 0) or libc.prctl(
        _PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0
    ):
        raise SupervisorError("supervisor process hardening refused")


def _descendants(parent: int) -> dict[int, tuple[int, int]]:
    records: dict[int, tuple[int, int]] = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            text = (path / "stat").read_text(encoding="ascii")
            fields = text[text.rindex(")") + 2:].split()
            records[int(path.name)] = int(fields[1]), int(fields[19])
        except (OSError, ValueError, IndexError):
            continue
    owned: dict[int, tuple[int, int]] = {}
    frontier = {parent}
    while frontier:
        children = {pid for pid, (ppid, _) in records.items() if ppid in frontier} - owned.keys()
        for pid in children:
            owned[pid] = records[pid]
        frontier = children
    return owned


def _signal_descendants(number: int) -> None:
    """Pidfds bind signals to observed descendants, including detached SSH sessions."""
    for pid, identity in _descendants(os.getpid()).items():
        try:
            descriptor = os.pidfd_open(pid)
            try:
                if _descendants(os.getpid()).get(pid) == identity:
                    signal.pidfd_send_signal(descriptor, number)
            finally:
                os.close(descriptor)
        except ProcessLookupError:
            continue


def peer_allowed(connection: socket.socket) -> bool:
    credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _, uid, _ = struct.unpack("3i", credentials)
    return uid in {0, DEPLOY_UID}


@dataclass(slots=True)
class Runtime:
    spec: ServiceSpec
    policy: RestartPolicy = field(default_factory=RestartPolicy)
    child: Child | None = None
    state: State = State.WAITING
    started: int = 0
    retry_at: int = 0
    kill_at: int | None = None
    pending: bytearray = field(default_factory=bytearray, repr=False)
    dropping_line: bool = False
