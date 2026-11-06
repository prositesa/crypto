# IMAGE is a standalone stdlib-only namespace.
# ruff: noqa: INP001, SLF001
# SLF001: contract401bea explicitly reuses the exact pinned IMAGE native guard.
"""Native root clock/process observation for the private CLOCK2 dispatcher.

The caller supplies a fresh native SO_PEERCRED tuple, never request fields. A
pidfd plus held proc/start fences detects exit/reuse DURING this observation.
The tuple alone cannot pin connect-time generation if reuse preceded pidfd_open.
The client MUST also match fresh nonce/current own PID/start/proc/ns anchors;
an inherited socket does not make this certificate its receiver's identity.
No caller registry/verified flag, capability gain or namespace switch exists.
The additive daemon operation owns one protected noexec observer and actual reap.
"""

from __future__ import annotations

import array
import ctypes
import errno
import hashlib
import importlib.util
import json
import os
import re
import resource
import select
import signal
import socket
import stat
import struct
import sys
import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn, Protocol, cast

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

    def begin_peer(
        self, pid: int, uid: int, gid: int, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> PeerOperation:
        return PeerOperation(
            pid, uid, gid, deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
        )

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


# Private IMAGE operation only. No public CLOCK fields or credential access.
_FEATURE_COUNT: Final = 3
_CREDENTIALS = struct.Struct("3i")
_OBSERVER_SIGNALS: Final = (signal.SIGTERM, signal.SIGINT, signal.SIGQUIT)


def _schedule_now() -> int:
    # IMAGE scheduling is native; the separately guarded Root stamp remains _mono().
    return time.monotonic_ns()  # noqa: TID251 -- Standalone IMAGE cannot import product Clock.


def _packet_pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        _require(condition=name not in result)
        result[name] = value
    return result


def _private_receive(channel: socket.socket, peer: tuple[int, int, int]) -> bytes:
    data, ancillary, flags, _ = channel.recvmsg(
        _CAP + 1, socket.CMSG_SPACE(_CREDENTIALS.size), socket.MSG_CMSG_CLOEXEC
    )
    rights = False
    for level, kind, payload in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            rights = True
            descriptors = array.array("i")
            descriptors.frombytes(payload[: len(payload) - len(payload) % descriptors.itemsize])
            for descriptor in descriptors:
                os.close(descriptor)
    _require(
        condition=bool(data)
        and len(data) <= _CAP
        and not rights
        and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC)
    )
    _require(condition=len(ancillary) == 1)
    level, kind, credentials = ancillary[0]
    _require(
        condition=level == socket.SOL_SOCKET
        and kind == socket.SCM_CREDENTIALS
        and len(credentials) == _CREDENTIALS.size
        and _CREDENTIALS.unpack(credentials) == peer
    )
    return data


def _peer_stat_identities(
    guard: Guard, infos: tuple[os.stat_result, ...]
) -> tuple[tuple[int, ...], ...]:
    identities = tuple(guard._clock_identity(info) for info in infos)
    width = len(("dev", "ino", "mode", "uid", "gid", "nlink"))
    _require(
        condition=len(identities) == _FEATURE_COUNT and all(len(row) == width for row in identities)
    )
    # proc-root nlink tracks process-count changes, including the observer's birth.
    # Its stable structural identity still fences the held FD against the path.
    # Peer and namespace directory link counts remain part of their identities.
    return identities[0][:5], identities[1], identities[2]


def _base_peer(view: _PeerView, mounts: bytes) -> tuple[tuple[tuple[int, ...], ...], int]:
    _alive(view.pidfd)
    fs_type, _open_at = view.native
    fds = view.root, view.process, view.namespaces
    held = tuple(view.guard._clock_proc_fd(fd, fs_type) for fd in fds)
    _require(condition=all(stat.S_ISDIR(info.st_mode) for info in held))
    paths = (
        _PROC.lstat(),
        os.stat(str(view.pid), dir_fd=view.root, follow_symlinks=False),
        os.stat("ns", dir_fd=view.process, follow_symlinks=False),
    )
    identities = _peer_stat_identities(view.guard, held)
    _require(condition=identities == _peer_stat_identities(view.guard, paths))
    _credentials(
        view.guard._clock_data(view.process, "status", _CAP, view.native),
        view.pid,
        view.uid,
        view.gid,
    )
    ticks = _start_ticks(view.guard._clock_data(view.process, "stat", _CAP, view.native), view.pid)
    view.guard._clock_mounts(mounts, view.pid, held[0].st_dev)
    _alive(view.pidfd)
    return identities, ticks


def _root_mounts(view: _PeerView) -> bytes:
    return view.guard._clock_data(view.root, f"{os.getpid()}/mountinfo", _CAP, view.native)


def _observer_packet(view: _PeerView, mounts: bytes, stage: str) -> bytes:
    identities, ticks = _base_peer(view, mounts)
    features = view.guard._clock_features(view.process, view.namespaces, view.native)
    view.guard._clock_feature_domain(features, features)
    data = {
        "stage": stage,
        "identities": identities,
        "ticks": ticks,
        "features": [features[0], features[1], None if features[2] is None else features[2].hex()],
        "mounts_sha256": hashlib.sha256(mounts).hexdigest(),
    }
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    _require(condition=len(raw) <= _CAP)
    return raw


def _decode_observer(raw: bytes, guard: Guard, mounts: bytes, stage: str) -> _PeerSnapshot:
    value = json.loads(raw, object_pairs_hook=_packet_pairs)
    _require(
        condition=type(value) is dict
        and set(value) == {"stage", "identities", "ticks", "features", "mounts_sha256"}
    )
    _require(
        condition=json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")
        == raw
    )
    _require(
        condition=value["stage"] == stage
        and value["mounts_sha256"] == hashlib.sha256(mounts).hexdigest()
    )
    identities = value["identities"]
    _require(condition=type(identities) is list and len(identities) == _FEATURE_COUNT)
    _require(
        condition=all(
            type(row) is list and row and all(type(n) is int and 0 <= n <= _MAX for n in row)
            for row in identities
        )
    )
    ticks = value["ticks"]
    _require(condition=type(ticks) is int and 0 < ticks <= _MAX)
    fields = value["features"]
    _require(condition=type(fields) is list and len(fields) == _FEATURE_COUNT)
    for name in fields[:2]:
        _require(
            condition=name is None
            or (type(name) is str and re.fullmatch(r"time:\[[1-9][0-9]{0,19}\]", name) is not None)
        )
    offsets = fields[2]
    _require(
        condition=offsets is None
        or (
            type(offsets) is str
            and len(offsets) <= _READ_CHUNK
            and re.fullmatch(r"(?:[0-9a-f]{2})*", offsets) is not None
        )
    )
    features = (fields[0], fields[1], None if offsets is None else bytes.fromhex(offsets))
    domain = guard._clock_feature_domain(features, features)
    return _PeerSnapshot(tuple(tuple(row) for row in identities), ticks, domain, features, mounts)


def _drop_observer(parent: int, parent_fd: int) -> None:
    """Only a fork child decreases its own credentials. No exec or dumpable setter."""
    library = ctypes.CDLL(None, use_errno=True)
    library.prctl.argtypes = [
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
    ]
    library.prctl.restype = ctypes.c_int
    for capability in range(64):
        present = library.prctl(23, capability, 0, 0, 0)  # PR_CAPBSET_READ
        if present < 0:
            _require(condition=ctypes.get_errno() == errno.EINVAL)
            break
        _require(condition=present in (0, 1) and library.prctl(24, capability, 0, 0, 0) == 0)
    else:
        raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE")
    _require(condition=library.prctl(47, 4, 0, 0, 0) == 0)  # AMBIENT_CLEAR_ALL
    _require(condition=library.prctl(38, 1, 0, 0, 0) == 0)  # NO_NEW_PRIVS
    os.setgroups([])
    os.setresgid(_ATTESTD, _ATTESTD, _ATTESTD)
    os.setresuid(_ATTESTD, _ATTESTD, _ATTESTD)

    # Inheritable bits also become zero; this never adds a capability.
    class Header(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]

    class Capability(ctypes.Structure):
        _fields_ = [
            ("effective", ctypes.c_uint32),
            ("permitted", ctypes.c_uint32),
            ("inheritable", ctypes.c_uint32),
        ]

    header = Header(0x20080522, 0)
    capabilities = (Capability * 2)()
    _require(condition=library.capset(ctypes.byref(header), ctypes.byref(capabilities)) == 0)
    _require(condition=library.prctl(1, signal.SIGKILL, 0, 0, 0) == 0 and os.getppid() == parent)
    _alive(parent_fd)
    _require(condition=library.prctl(3, 0, 0, 0, 0) == 0 and library.prctl(39, 0, 0, 0, 0) == 1)
    fields = dict(
        line.split(":", 1)
        for line in (_PROC / "self/status").read_text(encoding="ascii").splitlines()
        if ":" in line
    )
    _require(
        condition=[int(n) for n in fields["Uid"].split()]
        == [int(n) for n in fields["Gid"].split()]
        == [_ATTESTD] * 4
    )
    _require(
        condition=not os.getgroups()
        and all(
            int(fields[n].strip(), 16) == 0
            for n in ("CapEff", "CapPrm", "CapInh", "CapBnd", "CapAmb")
        )
    )
    _require(condition=os.getresuid() == os.getresgid() == (_ATTESTD,) * 3)


def _observer_child(
    view: _PeerView,
    mounts: bytes,
    channel: socket.socket,
    parent: int,
    parent_fd: int,
    inherited_mask: set[int | signal.Signals],
) -> NoReturn:
    try:
        keep = {channel.fileno(), parent_fd, *view.descriptors}
        for name in (_PROC / "self/fd").iterdir():
            descriptor = int(name.name)
            if descriptor not in keep:
                with suppress(OSError):
                    os.close(descriptor)
        os.umask(0o077)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        _require(condition=os.getpgrp() == os.getsid(0) == parent)
        _drop_observer(parent, parent_fd)
        for number in _OBSERVER_SIGNALS:
            signal.signal(number, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_SETMASK, inherited_mask)
        _require(condition=_private_receive(channel, (parent, 0, 0)) == b"S")
        channel.sendall(_observer_packet(view, mounts, "PRE"))
        _require(condition=_private_receive(channel, (parent, 0, 0)) == b"P")
        channel.sendall(_observer_packet(view, mounts, "POST"))
        channel.close()
        view.close()
        os.close(parent_fd)
    except BaseException:  # noqa: BLE001 -- Fork child never renders foreign/native exception data.
        os._exit(78)
    os._exit(0)


class PeerOperation:
    """Daemon-owned finite operation; the daemon is the sole native waiter."""

    def __init__(
        self, pid: int, uid: int, gid: int, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> None:
        _root()
        _require(condition=type(pid) is int and 0 < pid <= _PID_MAX and uid == gid == _ATTESTD)
        _require(
            condition=all(
                type(n) is int and 0 < n <= _MAX for n in (deadline_ns, cleanup_deadline_ns)
            )
        )
        _require(condition=_schedule_now() < deadline_ns <= cleanup_deadline_ns)
        _require(condition=os.getpid() == os.getpgrp() == os.getsid(0))
        self.guard = _load_guard()
        self.boot, self.domain = self.guard._boot_id(), self.guard._clock_domain()
        self.view = _PeerView(self.guard, pid, uid, gid)
        try:
            self.mounts = _root_mounts(self.view)
            self.base = _base_peer(self.view, self.mounts)
        except BaseException:
            self.view.close()
            raise
        self.deadline_ns, self.cleanup_deadline_ns = deadline_ns, cleanup_deadline_ns
        self.pid: int | None = None
        self.pidfd: int | None = None
        self.channel: socket.socket | None = None
        self.stage = "FORK"
        self.before: _PeerSnapshot | None = None
        self.measured: int | None = None
        self.failed = False
        self.closed = False
        self.wait_status: int | None = None
        self.result: PeerStamp | None = None

    def _start_child(self) -> None:
        # Caller has already retained this operation in the daemon lease.
        parent_fd: int | None = None
        first: socket.socket | None = None
        second: socket.socket | None = None
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, _OBSERVER_SIGNALS)
        try:
            parent_fd = os.pidfd_open(os.getpid(), 0)
            first, second = socket.socketpair(
                socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC
            )
            first.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            second.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            parent = os.getpid()
            self.pid = os.fork()
            if self.pid == 0:
                first.close()
                _observer_child(self.view, self.mounts, second, parent, parent_fd, previous)
            self.channel = first
            first.setblocking(False)  # noqa: FBT003 -- Native socket flag API.
            self.pidfd = os.pidfd_open(self.pid, 0)
        except BaseException:  # noqa: BLE001 -- Retain native child ownership on every setup fault.
            self.failed = True
            if self.pid is None:
                if first is not None:
                    first.close()
                self._close_owned()
                return
            # Native child ownership survives setup failure; daemon must poll/reap it.
            self.channel = first
            self.abort()
        finally:
            if second is not None:
                second.close()
            if parent_fd is not None:
                os.close(parent_fd)
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)

    @property
    def descriptors(self) -> tuple[int, ...]:
        return tuple(
            n
            for n in (None if self.channel is None else self.channel.fileno(), self.pidfd)
            if n is not None
        )

    def abort(self) -> None:
        self.failed = True
        self.result = None
        if self.pid is not None and self.wait_status is None:
            try:
                if self.pidfd is not None:
                    signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
                else:
                    os.kill(self.pid, signal.SIGKILL)  # Still-unreaped native fork child only.
            except ProcessLookupError:
                pass

    def _terminal(self) -> bool:
        if self.pid is None:
            return True
        if self.wait_status is None:
            observed, status = os.waitpid(self.pid, os.WNOHANG)
            if observed:
                _require(condition=observed == self.pid)
                self.wait_status = status
        return self.wait_status is not None

    def _step(self) -> None:
        if self.channel is None or self.pidfd is None:
            raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE")
        if self.stage == "START":
            self.channel.send(b"S")
            self.stage = "PRE"
        elif self.stage in {"PRE", "POST"} and select.select([self.channel], [], [], 0)[0]:
            packet = _private_receive(self.channel, (cast("int", self.pid), _ATTESTD, _ATTESTD))
            snapshot = _decode_observer(packet, self.guard, self.mounts, self.stage)
            _require(condition=(snapshot.identities, snapshot.start_ticks) == self.base)
            _require(
                condition=self.guard._clock_feature_domain(snapshot.features, snapshot.features)
                == self.domain
            )
            _require(
                condition=(self.guard._boot_id(), self.guard._clock_domain())
                == (self.boot, self.domain)
            )
            if self.stage == "PRE":
                self.before = snapshot
                self.measured = self.guard._mono()
                self.channel.send(b"P")
                self.stage = "POST"
            else:
                _require(condition=snapshot == self.before)
                self.stage = "REAP"
        if self.stage not in {"POST", "REAP"} and self._terminal():
            self.failed = True

    def poll(self) -> PeerStamp | None:
        _root()
        if self.closed:
            return self.result
        try:
            if _schedule_now() >= self.deadline_ns:
                self.abort()
            if not self.failed and self.stage == "FORK":
                self._start_child()
                self.stage = "START"
                return None
            if not self.failed:
                _require(condition=self.channel is not None and self.pidfd is not None)
                if self.channel is None or self.pidfd is None:
                    raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE")
                self._step()
            if self.failed or self.stage == "REAP":
                if not self._terminal():
                    return None
                _require(
                    condition=not self.failed
                    and self.wait_status == 0
                    and self.before is not None
                    and self.measured is not None
                )
                _require(condition=_schedule_now() < self.deadline_ns)
                _require(
                    condition=_root_mounts(self.view) == self.mounts
                    and _base_peer(self.view, self.mounts) == self.base
                )
                _require(
                    condition=(self.guard._boot_id(), self.guard._clock_domain())
                    == (self.boot, self.domain)
                )
                _require(condition=hashlib.sha256(_guard_bytes()).hexdigest() == _COORDINATOR_SHA)
                process, namespaces = self.base[0][1:]
                self.result = PeerStamp(
                    self.boot,
                    self.domain,
                    cast("int", self.measured),
                    self.view.pid,
                    self.view.uid,
                    self.base[1],
                    process[0],
                    process[1],
                    namespaces[0],
                    namespaces[1],
                )
                self._close_owned()
                return self.result
        except (
            OSError,
            ValueError,
            RuntimeError,
            TypeError,
            AttributeError,
            ImportError,
            OverflowError,
        ):
            self.abort()
            if self._terminal():
                self._close_owned()
            raise ClockProbeHeldError("CLOCK_NATIVE_OBSERVATION_UNAVAILABLE") from None
        return None

    def _close_owned(self) -> None:
        _require(condition=self.pid is None or self.wait_status is not None)
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, _OBSERVER_SIGNALS)
        try:
            if self.channel is not None:
                channel, self.channel = self.channel, None
                channel.close()
            if self.pidfd is not None:
                descriptor, self.pidfd = self.pidfd, None
                os.close(descriptor)
            # Retire each exact descriptor BEFORE close, never retry an old FD number.
            while self.view.descriptors:
                descriptor = self.view.descriptors.pop()
                os.close(descriptor)
            self.closed = True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)
