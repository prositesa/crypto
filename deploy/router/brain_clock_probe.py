# IMAGE is a standalone stdlib-only namespace.
# ruff: noqa: INP001, SLF001
# SLF001: contract401bea explicitly reuses the exact pinned IMAGE native guard.
"""Native root clock/process observation for the private CLOCK2 dispatcher.

The caller supplies a fresh native SO_PEERCRED tuple, never request fields. A
pidfd plus held proc/start fences detects exit/reuse DURING this observation.
The tuple alone cannot pin connect-time generation if reuse preceded pidfd_open.
The client MUST also match fresh nonce/current own PID/start/proc/ns anchors;
an inherited socket does not make this certificate its receiver's identity.
No registry, verified flag, process launch, capability or namespace switch exists.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import select
import stat
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable

type Native = tuple[Callable[[int], int], Callable[[int, str, int], int]]
type Features = tuple[str | None, str | None, bytes | None]

_COORDINATOR: Final = Path("/usr/local/lib/trader-vps/brain_startup_coordinator.py")
_COORDINATOR_SHA: Final = "1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f"
_MODULE_CAP: Final = 1024 * 1024
_READ_CHUNK: Final = 8192
_MODULE_MODE: Final = 0o644
_PROC: Final = Path("/proc")
_CAP: Final = 1024 * 1024
_ATTESTD: Final = 1120
_MAX: Final = 2**63 - 1
_PID_MAX: Final = 2**31 - 1
_START_INDEX: Final = 19  # Field22 minus field3 at the first post-command position.
_CREDENTIAL_COUNT: Final = 4
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_DIR: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class ClockProbeHeldError(RuntimeError):
    """Fixed denial without foreign proc text, paths or host error details."""


def _require(*, condition: bool) -> None:
    if not condition:
        raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE")


def _root() -> None:
    _require(
        condition=sys.platform == "linux"
        and os.getresuid() == (0, 0, 0)
        and os.getresgid() == (0, 0, 0)
        and threading.current_thread() is threading.main_thread()
        and threading.active_count() == 1
        and tuple(path.name for path in (_PROC / "self/task").iterdir()) == (str(os.getpid()),)
    )


@dataclass(frozen=True, slots=True)
class ClockStamp:
    boot_id: str
    time_namespace: str
    monotonic_ns: int

    def __post_init__(self) -> None:
        _require(
            condition=type(self.boot_id) is str
            and _BOOT.fullmatch(self.boot_id) is not None
            and type(self.time_namespace) is str
            and _DOMAIN.fullmatch(self.time_namespace) is not None
            and type(self.monotonic_ns) is int
            and 0 <= self.monotonic_ns <= _MAX
        )


@dataclass(frozen=True, slots=True)
class PeerStamp(ClockStamp):
    peer_pid: int
    peer_uid: int
    peer_start_ticks: int
    peer_proc_dev: int
    peer_proc_ino: int
    peer_ns_dev: int
    peer_ns_ino: int

    def __post_init__(self) -> None:
        ClockStamp.__post_init__(self)
        _require(condition=type(self.peer_pid) is int and 0 < self.peer_pid <= _PID_MAX)
        _require(condition=type(self.peer_uid) is int and self.peer_uid == _ATTESTD)
        for value in (self.peer_start_ticks, self.peer_proc_ino, self.peer_ns_ino):
            _require(condition=type(value) is int and 0 < value <= _MAX)
        for value in (self.peer_proc_dev, self.peer_ns_dev):
            _require(condition=type(value) is int and 0 <= value <= _MAX)


class Guard(Protocol):
    """Exact fixed protected IMAGE coordinator2449 native guard, no product imports."""

    def _clock_native(self) -> Native: ...
    def _clock_domain(self) -> str: ...
    def _boot_id(self) -> str: ...
    def _mono(self) -> int: ...
    def _clock_identity(self, info: os.stat_result) -> tuple[int, ...]: ...
    def _clock_proc_fd(self, fd: int, fs_type: Callable[[int], int]) -> os.stat_result: ...
    def _clock_data(self, fd: int, name: str, cap: int, native: Native) -> bytes: ...
    def _clock_features(self, process: int, namespaces: int, native: Native) -> Features: ...
    def _clock_feature_domain(self, before: Features, after: Features) -> str: ...
    def _clock_mounts(self, data: bytes, pid: int, device: int) -> object: ...
    def _clock_status(self, data: bytes, pid: int) -> None: ...


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _guard_bytes() -> bytes:
    """Fixed protected file and held ancestor fences; atime alone may change."""
    descriptors: list[int] = []
    identities: list[tuple[int, ...]] = []
    paths = [Path("/")]
    try:
        descriptors.append(os.open("/", _DIR))
        for name in _COORDINATOR.parent.parts[1:]:
            descriptors.append(os.open(name, _DIR, dir_fd=descriptors[-1]))
            paths.append(paths[-1] / name)
        for descriptor, path in zip(descriptors, paths, strict=True):
            info = os.fstat(descriptor)
            _require(
                condition=stat.S_ISDIR(info.st_mode)
                and info.st_uid == info.st_gid == 0
                and not info.st_mode & 0o022
                and _directory_identity(info) == _directory_identity(path.lstat())
            )
            identities.append(_directory_identity(info))
        before = os.stat(_COORDINATOR.name, dir_fd=descriptors[-1], follow_symlinks=False)
        _require(
            condition=stat.S_ISREG(before.st_mode)
            and before.st_uid == before.st_gid == 0
            and stat.S_IMODE(before.st_mode) == _MODULE_MODE
            and before.st_nlink == 1
            and 0 < before.st_size <= _MODULE_CAP
        )
        fd = os.open(
            _COORDINATOR.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=descriptors[-1],
        )
        try:
            _require(condition=_file_identity(os.fstat(fd)) == _file_identity(before))
            data = bytearray()
            while len(data) <= _MODULE_CAP:
                part = os.read(fd, min(_READ_CHUNK, _MODULE_CAP + 1 - len(data)))
                if not part:
                    break
                data.extend(part)
            _require(
                condition=len(data) == before.st_size
                and _file_identity(os.fstat(fd))
                == _file_identity(before)
                == _file_identity(
                    os.stat(_COORDINATOR.name, dir_fd=descriptors[-1], follow_symlinks=False)
                )
            )
        finally:
            os.close(fd)
        for descriptor, path, identity in zip(descriptors, paths, identities, strict=True):
            _require(
                condition=_directory_identity(os.fstat(descriptor))
                == _directory_identity(path.lstat())
                == identity
            )
        return bytes(data)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _load_guard() -> Guard:
    data = _guard_bytes()
    _require(condition=hashlib.sha256(data).hexdigest() == _COORDINATOR_SHA)
    name = "_brain_native_clock_coordinator"
    spec = importlib.util.spec_from_file_location(name, _COORDINATOR)
    _require(condition=spec is not None and spec.loader is not None)
    if spec is None or spec.loader is None:
        raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(data, str(_COORDINATOR), "exec"), module.__dict__)  # noqa: S102 -- Pinned protected IMAGE bytes only.
    return cast("Guard", module)


def _credentials(data: bytes, pid: int, uid: int, gid: int) -> None:
    found: dict[bytes, list[bytes]] = {}
    for line in data.splitlines():
        name, separator, value = line.partition(b":")
        if name in {b"Uid", b"Gid", b"Pid", b"Tgid"}:
            _require(condition=bool(separator) and name not in found)
            found[name] = value.split()
    _require(
        condition=found
        == {
            b"Uid": [str(uid).encode("ascii")] * _CREDENTIAL_COUNT,
            b"Gid": [str(gid).encode("ascii")] * _CREDENTIAL_COUNT,
            b"Pid": [str(pid).encode("ascii")],
            b"Tgid": [str(pid).encode("ascii")],
        }
    )


def _start_ticks(data: bytes, pid: int) -> int:
    prefix = str(pid).encode("ascii") + b" ("
    _require(condition=data.startswith(prefix) and data.endswith(b"\n"))
    end = data.rfind(b") ")
    _require(condition=end >= len(prefix))
    fields = data[end + 2 :].split()
    _require(condition=len(fields) > _START_INDEX)
    _require(condition=fields[0] in {b"R", b"S", b"D", b"T", b"t", b"K", b"W", b"P", b"I"})
    value = fields[_START_INDEX]
    _require(condition=re.fullmatch(rb"[1-9][0-9]{0,18}", value) is not None)
    ticks = int(value)
    _require(condition=ticks <= _MAX)
    return ticks


def _alive(descriptor: int) -> None:
    poll = select.poll()
    poll.register(descriptor, select.POLLIN | select.POLLHUP | select.POLLERR | select.POLLNVAL)
    _require(condition=not poll.poll(0))


@dataclass(frozen=True, slots=True)
class _PeerSnapshot:
    identities: tuple[tuple[int, ...], ...]
    start_ticks: int
    domain: str
    features: Features
    mounts: bytes


class _PeerView:
    def __init__(self, guard: Guard, pid: int, uid: int, gid: int) -> None:
        self.guard, self.pid, self.uid, self.gid = guard, pid, uid, gid
        self.descriptors: list[int] = []
        try:
            self.pidfd = os.pidfd_open(pid, 0)
            self.descriptors.append(self.pidfd)
            _alive(self.pidfd)
            self.native = guard._clock_native()
            fs_type, open_at = self.native
            self.root = os.open(_PROC, _DIR)
            self.descriptors.append(self.root)
            guard._clock_proc_fd(self.root, fs_type)
            self.process = open_at(self.root, str(pid), _DIR)
            self.descriptors.append(self.process)
            self.namespaces = open_at(
                self.process, "ns", os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            self.descriptors.append(self.namespaces)
        except BaseException:
            self.close()
            raise

    def snapshot(self) -> _PeerSnapshot:
        _alive(self.pidfd)
        fs_type, _open_at = self.native
        fds = self.root, self.process, self.namespaces
        held = tuple(self.guard._clock_proc_fd(fd, fs_type) for fd in fds)
        _require(condition=all(stat.S_ISDIR(info.st_mode) for info in held))
        paths = (
            _PROC.lstat(),
            os.stat(str(self.pid), dir_fd=self.root, follow_symlinks=False),
            os.stat("ns", dir_fd=self.process, follow_symlinks=False),
        )
        identities = tuple(self.guard._clock_identity(info) for info in held)
        _require(condition=identities == tuple(self.guard._clock_identity(info) for info in paths))
        status = self.guard._clock_data(self.process, "status", _CAP, self.native)
        _credentials(status, self.pid, self.uid, self.gid)
        ticks = _start_ticks(
            self.guard._clock_data(self.process, "stat", _CAP, self.native), self.pid
        )
        mounts = self.guard._clock_data(self.root, f"{os.getpid()}/mountinfo", _CAP, self.native)
        self.guard._clock_mounts(mounts, self.pid, held[0].st_dev)
        # Only time features; peer mnt/user readlink can need unrelated ptrace rights.
        features = self.guard._clock_features(self.process, self.namespaces, self.native)
        domain = self.guard._clock_feature_domain(features, features)
        _alive(self.pidfd)
        return _PeerSnapshot(identities, ticks, domain, features, mounts)

    def close(self) -> None:
        for descriptor in reversed(self.descriptors):
            os.close(descriptor)
        self.descriptors.clear()


class ClockProbe:
    """Actual native IMAGE owner; no arguments may replace its source or authority."""

    def measure(self) -> ClockStamp:
        try:
            _root()
            guard = _load_guard()
            boot, domain = guard._boot_id(), guard._clock_domain()
            measured = guard._mono()
            _require(condition=(guard._boot_id(), guard._clock_domain()) == (boot, domain))
            _root()
            return ClockStamp(boot, domain, measured)
        except (
            OSError,
            ValueError,
            RuntimeError,
            TypeError,
            AttributeError,
            ImportError,
            OverflowError,
        ):
            raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE") from None

    def observe_peer(self, pid: int, uid: int, gid: int) -> PeerStamp:
        try:
            _root()
            _require(
                condition=type(pid) is int
                and 0 < pid <= _PID_MAX
                and type(uid) is int
                and uid == _ATTESTD
                and type(gid) is int
                and gid == _ATTESTD
            )
            guard = _load_guard()
            boot, domain = guard._boot_id(), guard._clock_domain()
            view = _PeerView(guard, pid, uid, gid)
            try:
                before = view.snapshot()
                _require(
                    condition=before.domain == domain
                    and (guard._boot_id(), guard._clock_domain()) == (boot, domain)
                )
                measured = guard._mono()
                _require(
                    condition=view.snapshot() == before
                    and (guard._boot_id(), guard._clock_domain()) == (boot, domain)
                )
                _root()
                process, namespaces = before.identities[1:]
                return PeerStamp(
                    boot,
                    domain,
                    measured,
                    pid,
                    uid,
                    before.start_ticks,
                    process[0],
                    process[1],
                    namespaces[0],
                    namespaces[1],
                )
            finally:
                view.close()
        except (
            OSError,
            ValueError,
            RuntimeError,
            TypeError,
            AttributeError,
            ImportError,
            OverflowError,
        ):
            raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE") from None
