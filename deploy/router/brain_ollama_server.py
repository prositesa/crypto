# IMAGE is a standalone, stdlib-only script namespace.
# ruff: noqa: INP001
"""Owned Ollama process observations for IMAGE, never model or runner admission.

Root retains and reaps the actual Child. This owner duplicates its pidfd, holds the
original installed descriptor and observes only that process's native metadata.
There is no server spawn, caller PID/UID/READY flag, credential read or new profile.
"""

from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import re
import select
import socket
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol


def _load_image(name: str) -> None:
    path = Path(__file__).absolute().with_name(name + ".py")
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise RuntimeError("unprotected IMAGE server ancestor")
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or info.st_nlink != 1
    ):
        raise RuntimeError("unprotected IMAGE server sibling")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("IMAGE server loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)


if TYPE_CHECKING or __package__ == "deploy.router":
    from deploy.router import brain_root_policy as policy_module
    from deploy.router import brain_spawn_helper as helper
else:
    for _name in ("brain_spawn_helper", "brain_root_policy"):
        if _name not in sys.modules:
            _load_image(_name)
    helper = sys.modules["brain_spawn_helper"]
    policy_module = sys.modules["brain_root_policy"]

_HOST: Final = "127.0.0.1"
_PORT: Final = 11434
_PROC: Final = Path("/proc")
_CGROUP: Final = Path("/sys/fs/cgroup")
_PROC_MAGIC: Final = 0x9FA0
_CGROUP_MAGIC: Final = 0x63677270
_META_CAP: Final = 64 * 1024
_NET_CAP: Final = 4 * 1024 * 1024
_VERSION_CAP: Final = 4096
_HEADER_CAP: Final = 8192
_NS_PER_MS: Final = 1_000_000
_NS_PER_SECOND: Final = 1_000_000_000
_STAT_START: Final = 19
_UID_FIELDS: Final = 4
_TCP_FIELDS: Final = 10
_MAX_INT64: Final = 2**63 - 1
_READ_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_DIRECTORY_FLAGS: Final = _READ_FLAGS | os.O_DIRECTORY
_VERSION_REQUEST: Final = (
    b"GET /api/version HTTP/1.1\r\nHost: 127.0.0.1:11434\r\n"
    b"Accept: application/json\r\nConnection: keep-alive\r\n\r\n"
)


class ServerHeldError(RuntimeError):
    """Closed source/lifetime reason; foreign metadata and payloads stay private."""


class Clock(Protocol):
    def mono_ns(self) -> int: ...


class LocalLimits5(Protocol):
    @property
    def num_thread(self) -> int: ...

    @property
    def num_ctx(self) -> int: ...

    @property
    def num_predict(self) -> int: ...

    @property
    def timeout_s(self) -> int: ...

    @property
    def max_response_bytes(self) -> int: ...


class RetainedChild(Protocol):
    @property
    def pid(self) -> int: ...

    @property
    def pid_fd(self) -> int | None: ...


class InstalledDescriptor(Protocol):
    """An actual public-policy or retained private-Run resource owner, never a pin row."""

    @property
    def binary(self) -> Path: ...

    @property
    def version(self) -> str: ...

    @property
    def tree_sha256(self) -> str | None: ...

    @property
    def uid(self) -> int: ...

    @property
    def binary_identity(self) -> tuple[int, ...]: ...

    def check(self) -> None: ...

    def close(self) -> None: ...

    def command(self) -> tuple[str, str]: ...


def _root() -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise ServerHeldError("SERVER_ROOT_REQUIRED")


def _identity(info: os.stat_result) -> tuple[int, ...]:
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


def _custody(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _close_fds(owned: list[int]) -> None:
    errors: list[BaseException] = []
    for descriptor in tuple(owned):
        try:
            os.close(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Every independent close is attempted.
            errors.append(error)
        else:
            owned.remove(descriptor)
    if errors:
        failure = BaseExceptionGroup("Ollama descriptor retirement", errors)
        vars(failure)["retained_descriptors"] = tuple(owned)
        raise failure


def _rollback(primary: BaseException, owned: list[int]) -> None:
    try:
        _close_fds(owned)
    except BaseException as cleanup:  # noqa: BLE001 -- Preserve both original and cleanup errors.
        raise BaseExceptionGroup("Ollama construction", [primary, cleanup]) from primary


def _filesystem(descriptor: int, expected: int) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    function = library.fstatfs
    function.argtypes = [ctypes.c_int, ctypes.c_void_p]
    function.restype = ctypes.c_int
    words = (ctypes.c_long * 32)()
    if function(descriptor, ctypes.byref(words)) != 0 or words[0] != expected:
        raise ServerHeldError("SERVER_NATIVE_FILESYSTEM_REQUIRED")


def _budget(clock: Clock | None, deadline_ns: int | None) -> None:
    if deadline_ns is not None:
        if clock is None:
            raise ServerHeldError("SERVER_CLOCK_INVALID")
        _remaining(clock, deadline_ns)


def _read(
    path: Path,
    maximum: int = _META_CAP,
    *,
    clock: Clock | None = None,
    deadline_ns: int | None = None,
) -> bytes:
    _budget(clock, deadline_ns)
    descriptor = os.open(path, _READ_FLAGS)
    try:
        _filesystem(descriptor, _PROC_MAGIC)
        chunks = bytearray()
        while len(chunks) <= maximum:
            _budget(clock, deadline_ns)
            part = os.read(descriptor, min(maximum + 1 - len(chunks), _META_CAP))
            if not part:
                break
            chunks.extend(part)
        if len(chunks) > maximum:
            raise ServerHeldError("SERVER_METADATA_BOUND")
        _budget(clock, deadline_ns)
        return bytes(chunks)
    finally:
        os.close(descriptor)


def _birth(data: bytes, pid: int, parent: int) -> int:
    first, separator, rest = data.rpartition(b") ")
    fields = rest.split()
    if (
        not separator
        or first.partition(b" (")[0] != str(pid).encode("ascii")
        or len(fields) <= _STAT_START
        or fields[1] != str(parent).encode("ascii")
        or not fields[_STAT_START].isdigit()
    ):
        raise ServerHeldError("SERVER_CHILD_IDENTITY")
    return int(fields[_STAT_START])


def _uids(data: bytes, expected: int) -> None:
    rows = [
        line.partition(b":")[2].split() for line in data.splitlines() if line.startswith(b"Uid:")
    ]
    if (
        len(rows) != 1
        or len(rows[0]) != _UID_FIELDS
        or any(word != str(expected).encode("ascii") for word in rows[0])
    ):
        raise ServerHeldError("SERVER_CHILD_UID")


def _pidfd_owner(
    descriptor: int, pid: int, *, clock: Clock | None = None, deadline_ns: int | None = None
) -> None:
    _budget(clock, deadline_ns)
    if os.get_inheritable(descriptor) or select.select([descriptor], [], [], 0)[0]:
        raise ServerHeldError("SERVER_CHILD_EXITED_OR_CHANGED")
    data = _read(_PROC / "self/fdinfo" / str(descriptor), clock=clock, deadline_ns=deadline_ns)
    rows = [line.split() for line in data.splitlines() if line.startswith(b"Pid:")]
    if rows != [[b"Pid:", str(pid).encode("ascii")]]:
        raise ServerHeldError("SERVER_CHILD_EXITED_OR_CHANGED")


def _cgroup_path(data: bytes) -> tuple[str, ...]:
    lines = data.splitlines()
    if len(lines) != 1 or not lines[0].startswith(b"0::/"):
        raise ServerHeldError("SERVER_CGROUP_V2_REQUIRED")
    try:
        path = lines[0][3:].decode("utf-8", errors="strict")
    except UnicodeError:
        raise ServerHeldError("SERVER_CGROUP_PATH") from None
    parts = path.split("/")[1:]
    if parts == [""]:
        return ()
    if any(not part or part in {".", ".."} or "\x00" in part for part in parts):
        raise ServerHeldError("SERVER_CGROUP_PATH")
    return tuple(parts)


def _open_cgroup(
    parts: tuple[str, ...], *, clock: Clock | None = None, deadline_ns: int | None = None
) -> tuple[int, tuple[int, ...]]:
    _budget(clock, deadline_ns)
    descriptor = os.open(_CGROUP, _DIRECTORY_FLAGS)
    owned = [descriptor]
    try:
        _filesystem(descriptor, _CGROUP_MAGIC)
        root = _custody(os.fstat(descriptor))
        _cgroup_root(root)
        for part in parts:
            _budget(clock, deadline_ns)
            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptor)
            owned.append(child)
            _filesystem(child, _CGROUP_MAGIC)
            descriptor = child
        _budget(clock, deadline_ns)
    except BaseException as primary:
        _rollback(primary, owned)
        raise
    owned.remove(descriptor)
    try:
        _close_fds(owned)
    except BaseException as primary:
        _rollback(primary, [descriptor])
        raise
    return descriptor, root


def _cgroup_root(identity: tuple[int, ...]) -> None:
    if identity[3] != 0 or identity != _custody(_CGROUP.lstat()):
        raise ServerHeldError("SERVER_CGROUP_ROOT")


def _json_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ServerHeldError("SERVER_VERSION_ENVELOPE")
        result[key] = value
    return result


def parse_server_version(data: bytes, expected_installed_version: str) -> str:
    """Observed server value only. This never manufactures a CLI --version result."""
    if type(data) is not bytes or not 0 < len(data) <= _VERSION_CAP:
        raise ServerHeldError("SERVER_VERSION_ENVELOPE")
    try:
        value: object = json.loads(data.decode("utf-8"), object_pairs_hook=_json_pairs)
    except (UnicodeError, ValueError, RecursionError):
        raise ServerHeldError("SERVER_VERSION_ENVELOPE") from None
    if type(value) is not dict or set(value) != {"version"} or type(value["version"]) is not str:
        raise ServerHeldError("SERVER_VERSION_ENVELOPE")
    version = value["version"]
    if version != expected_installed_version:
        raise ServerHeldError("SERVER_VERSION_MISMATCH")
    return version


def _address(host: str, port: int) -> str:
    return f"{int.from_bytes(socket.inet_aton(host), sys.byteorder):08X}:{port:04X}"


def _socket_inode(
    pid: int,
    uid: int,
    local: str,
    remote: str,
    state: bytes,
    *,
    clock: Clock | None = None,
    deadline_ns: int | None = None,
) -> int:
    _budget(clock, deadline_ns)
    owned: set[int] = set()
    for path in (_PROC / str(pid) / "fd").iterdir():
        _budget(clock, deadline_ns)
        try:
            target = str(path.readlink())
        except FileNotFoundError:
            continue
        if re.fullmatch(r"socket:\[[0-9]+\]", target):
            owned.add(int(target[8:-1]))
    found: list[int] = []
    for line in _read(
        _PROC / str(pid) / "net/tcp", _NET_CAP, clock=clock, deadline_ns=deadline_ns
    ).splitlines()[1:]:
        _budget(clock, deadline_ns)
        words = line.split()
        if len(words) >= _TCP_FIELDS and (words[1], words[2], words[3]) == (
            local.encode("ascii"),
            remote.encode("ascii"),
            state,
        ):
            if not words[7].isdigit() or not words[9].isdigit():
                raise ServerHeldError("SERVER_SOCKET_METADATA")
            inode = int(words[9])
            if int(words[7]) == uid and inode in owned:
                found.append(inode)
    if len(found) != 1:
        raise ServerHeldError("SERVER_SOCKET_OWNER")
    _budget(clock, deadline_ns)
    return found[0]


def _remaining(clock: Clock, deadline: int) -> float:
    now = clock.mono_ns()
    if type(now) is not int or not 0 <= now <= _MAX_INT64 or not 0 <= deadline <= _MAX_INT64:
        raise ServerHeldError("SERVER_CLOCK_INVALID")
    remaining = deadline - now
    if remaining <= 0:
        raise ServerHeldError("SERVER_VERSION_DEADLINE")
    return remaining / _NS_PER_SECOND


def _observation_deadline(started: int, timeout_ms: int, deadline_ns: object) -> int:
    if type(started) is not int or not 0 <= started <= _MAX_INT64:
        raise ServerHeldError("SERVER_CLOCK_INVALID")
    deadline = started + timeout_ms * _NS_PER_MS
    if deadline_ns is not None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= _MAX_INT64:
            raise ServerHeldError("SERVER_CLOCK_INVALID")
        deadline = min(deadline, deadline_ns)
    if not 0 <= deadline <= _MAX_INT64:
        raise ServerHeldError("SERVER_CLOCK_INVALID")
    if deadline <= started:
        raise ServerHeldError("SERVER_VERSION_DEADLINE")
    return deadline


def _receive_version(connection: socket.socket, clock: Clock, deadline: int) -> bytes:
    incoming = bytearray()
    while b"\r\n\r\n" not in incoming:
        connection.settimeout(_remaining(clock, deadline))
        part = connection.recv(min(_VERSION_CAP, _HEADER_CAP + 1 - len(incoming)))
        if not part or len(incoming) + len(part) > _HEADER_CAP:
            raise ServerHeldError("SERVER_HTTP_ENVELOPE")
        incoming.extend(part)
    header, _separator, body = bytes(incoming).partition(b"\r\n\r\n")
    lines = header.split(b"\r\n")
    if lines[0].split(b" ", 2)[:2] != [b"HTTP/1.1", b"200"]:
        raise ServerHeldError("SERVER_HTTP_STATUS")
    headers: dict[bytes, bytes] = {}
    for line in lines[1:]:
        name, separator, value = line.partition(b":")
        if not separator or name.lower() in headers:
            raise ServerHeldError("SERVER_HTTP_ENVELOPE")
        headers[name.lower()] = value.strip().lower()
    count = headers.get(b"content-length", b"")
    if (
        not count.isdigit()
        or not 0 < int(count) <= _VERSION_CAP
        or b"transfer-encoding" in headers
        or headers.get(b"connection") == b"close"
        or headers.get(b"content-type", b"").split(b";", 1)[0] != b"application/json"
    ):
        raise ServerHeldError("SERVER_HTTP_ENVELOPE")
    while len(body) < int(count):
        connection.settimeout(_remaining(clock, deadline))
        part = connection.recv(int(count) + 1 - len(body))
        if not part:
            raise ServerHeldError("SERVER_HTTP_ENVELOPE")
        body += part
    if len(body) != int(count):
        raise ServerHeldError("SERVER_HTTP_ENVELOPE")
    return body


class InstalledOllamaDescriptor:
    """Original approved profile/tree reader owns all selection, never caller paths/pins."""

    def __init__(self, policy: policy_module.RootPolicy) -> None:
        _root()
        if "ollama" not in policy.installed_providers():
            raise ServerHeldError("SERVER_INSTALLED_DESCRIPTOR_REQUIRED")
        rows = [row for row in policy.profiles if row.provider == "ollama"]
        if len(rows) != 1:
            raise ServerHeldError("SERVER_INSTALLED_DESCRIPTOR_REQUIRED")
        row = rows[0]
        self._policy = policy
        self._launch = helper.Launch(
            row.provider,
            row.uid,
            row.binary,
            Path("/home/ai/ollama"),
            row.pin,
            row.timeout,
            kind="VERSION",
            protocol_version=policy.protocol_version,
        )
        policy.verify_tree(self._launch)
        self.binary, self.version, self.tree_sha256, self.uid = (
            row.binary,
            row.version,
            row.pin,
            row.uid,
        )
        self._owned: list[int] = []
        self._cleanup_error: BaseException | None = None
        self._closed = False
        try:
            self._directory = os.open(row.binary.parent.parent, _DIRECTORY_FLAGS)
            self._owned.append(self._directory)
            self._binary = os.open(row.binary, _READ_FLAGS)
            self._owned.append(self._binary)
            self._directory_identity = _identity(os.fstat(self._directory))
            self._binary_identity = _identity(os.fstat(self._binary))
            self.check()
        except BaseException as primary:
            _rollback(primary, self._owned)
            raise

    @classmethod
    def open(cls, policy: policy_module.RootPolicy) -> InstalledOllamaDescriptor:
        return cls(policy)

    def command(self) -> tuple[str, str]:
        self.check()
        return str(self.binary), "serve"

    def check(self) -> None:
        if self._cleanup_error is not None:
            raise self._cleanup_error
        if self._closed:
            raise ServerHeldError("SERVER_DESCRIPTOR_CLOSED")
        self._policy.verify_tree(self._launch)
        if (
            self._directory_identity != _identity(os.fstat(self._directory))
            or self._directory_identity != _identity(self.binary.parent.parent.lstat())
            or self._binary_identity != _identity(os.fstat(self._binary))
            or self._binary_identity != _identity(self.binary.lstat())
        ):
            raise ServerHeldError("SERVER_INSTALLED_DESCRIPTOR_CHANGED")

    def close(self) -> None:
        if self._cleanup_error is not None:
            raise self._cleanup_error
        if not self._closed:
            try:
                _close_fds(self._owned)
            except BaseException as error:
                self._cleanup_error = error
                raise
            self._closed = True

    @property
    def binary_identity(self) -> tuple[int, ...]:
        return self._binary_identity


@dataclass(frozen=True, slots=True)
class ServerObservation:
    pid: int
    start_ticks: int
    uid: int
    binary_identity: tuple[int, ...]
    tree_sha256: str
    expected_installed_version: str
    observed_server_version: str
    listener_inode: int
    connection_inode: int
    cgroup_membership: tuple[str, ...]
    cgroup_identity: tuple[int, ...]
    measured_mono_ns: int


class OwnedOllamaServer:
    """Native process/resource owner. Root must stop/reap its Child before close.

    Cgroup membership is observed, not a claim of private/exclusive DATA or a
    delegated controller. Observations grant neither model readiness nor a runner spec.
    """

    def __init__(
        self,
        child: RetainedChild,
        installed: InstalledDescriptor,
        limits: LocalLimits5,
        clock: Clock,
        *,
        observation_max_age_ms: int,
        version_timeout_ms: int,
        cleanup_timeout_ms: int,
    ) -> None:
        _root()
        if type(child.pid) is not int or child.pid <= 0 or child.pid_fd is None:
            raise ServerHeldError("SERVER_RETAINED_CHILD_REQUIRED")
        for value in (observation_max_age_ms, version_timeout_ms, cleanup_timeout_ms):
            if type(value) is not int or not 0 < value <= _MAX_INT64 // _NS_PER_MS:
                raise ServerHeldError("SERVER_EXPLICIT_BOUND_REQUIRED")
        values = (
            limits.num_thread,
            limits.num_ctx,
            limits.num_predict,
            limits.timeout_s,
            limits.max_response_bytes,
        )
        if any(type(value) is not int or value <= 0 for value in values):
            raise ServerHeldError("SERVER_LOCAL_LIMITS_REQUIRED")
        installed.check()
        self.child, self.installed, self.clock, self.limits = child, installed, clock, values
        self.observation_max_age_ms = observation_max_age_ms
        self.version_timeout_ms, self.cleanup_timeout_ms = version_timeout_ms, cleanup_timeout_ms
        self._owned: list[int] = []
        try:
            self._parent_pid, self._parent_ppid = os.getpid(), os.getppid()
            self._parent_start = _birth(
                _read(_PROC / str(self._parent_pid) / "stat"),
                self._parent_pid,
                self._parent_ppid,
            )
            self._parent_pidfd = os.pidfd_open(self._parent_pid, 0)
            self._owned.append(self._parent_pidfd)
            _pidfd_owner(self._parent_pidfd, self._parent_pid)
            self._pidfd = os.dup(child.pid_fd)
            self._owned.append(self._pidfd)
            _pidfd_owner(self._pidfd, child.pid)
            self._start = _birth(_read(_PROC / str(child.pid) / "stat"), child.pid, os.getpid())
            self._cgroup_parts = _cgroup_path(_read(_PROC / str(child.pid) / "cgroup"))
            self._cgroup_fd, self._cgroup_root = _open_cgroup(self._cgroup_parts)
            self._owned.append(self._cgroup_fd)
            self._cgroup_identity = _custody(os.fstat(self._cgroup_fd))
        except BaseException as primary:
            _rollback(primary, self._owned)
            raise
        self._probe: socket.socket | None = None
        self._last: ServerObservation | None = None
        self._observation_current = False
        self._closed = False
        self._cleanup_error: BaseException | None = None
        self._retirement_attempted = False
        self._installed_retirement_attempted = False

    def _process(self, *, deadline_ns: int | None = None) -> None:
        _budget(self.clock, deadline_ns)
        if os.getpid() != self._parent_pid and os.getppid() != self._parent_pid:
            raise ServerHeldError("SERVER_ORIGINAL_ROOT_PARENT_REQUIRED")
        _pidfd_owner(
            self._parent_pidfd, self._parent_pid, clock=self.clock, deadline_ns=deadline_ns
        )
        if (
            _birth(
                _read(
                    _PROC / str(self._parent_pid) / "stat",
                    clock=self.clock,
                    deadline_ns=deadline_ns,
                ),
                self._parent_pid,
                self._parent_ppid,
            )
            != self._parent_start
        ):
            raise ServerHeldError("SERVER_ROOT_PARENT_IDENTITY")
        _uids(
            _read(
                _PROC / str(self._parent_pid) / "status", clock=self.clock, deadline_ns=deadline_ns
            ),
            0,
        )
        pid = self.child.pid
        _pidfd_owner(self._pidfd, pid, clock=self.clock, deadline_ns=deadline_ns)
        if (
            _birth(
                _read(_PROC / str(pid) / "stat", clock=self.clock, deadline_ns=deadline_ns),
                pid,
                self._parent_pid,
            )
            != self._start
        ):
            raise ServerHeldError("SERVER_CHILD_IDENTITY")
        _uids(
            _read(_PROC / str(pid) / "status", clock=self.clock, deadline_ns=deadline_ns),
            self.installed.uid,
        )
        _budget(self.clock, deadline_ns)
        if _identity((_PROC / str(pid) / "exe").stat()) != self.installed.binary_identity:
            raise ServerHeldError("SERVER_CHILD_EXECUTABLE")
        if (
            _cgroup_path(
                _read(_PROC / str(pid) / "cgroup", clock=self.clock, deadline_ns=deadline_ns)
            )
            != self._cgroup_parts
        ):
            raise ServerHeldError("SERVER_CGROUP_CHANGED")
        descriptor, root = _open_cgroup(
            self._cgroup_parts, clock=self.clock, deadline_ns=deadline_ns
        )
        try:
            _budget(self.clock, deadline_ns)
            if root != self._cgroup_root or _custody(os.fstat(descriptor)) != self._cgroup_identity:
                raise ServerHeldError("SERVER_CGROUP_CHANGED")
            _budget(self.clock, deadline_ns)
        finally:
            os.close(descriptor)

    @property
    def root_parent_pid(self) -> int:
        return self._parent_pid

    @property
    def root_parent_start_ticks(self) -> int:
        return self._parent_start

    def publication_fds(self, installed: InstalledOllamaDescriptor) -> tuple[int, ...]:
        """Same original native graph; this is NOT a fork/acceptance capability."""
        if self.installed is not installed or self._probe is not None:
            raise ServerHeldError("SERVER_ORIGINAL_DESCRIPTOR_REQUIRED")
        self._process()
        descriptors = (*self._owned, *installed._owned)  # noqa: SLF001 -- Same concrete public installed-descriptor owner, not a caller FD list.
        if self.child.pid_fd is None:
            raise ServerHeldError("SERVER_RETAINED_CHILD_REQUIRED")
        descriptors = (*descriptors, self.child.pid_fd)
        for descriptor in descriptors:
            if os.get_inheritable(descriptor):
                raise ServerHeldError("SERVER_PUBLICATION_FD_CHANGED")
            os.fstat(descriptor)
        return tuple(sorted(set(descriptors)))

    def observe(self, *, deadline_ns: int | None = None) -> ServerObservation:
        if self._closed or self._cleanup_error is not None:
            raise ServerHeldError("SERVER_OWNER_RETIRED_OR_DEBT")
        if self._probe is not None:
            raise ServerHeldError("SERVER_PROBE_STILL_OWNED")
        self._observation_current = False
        started = self.clock.mono_ns()
        deadline = _observation_deadline(started, self.version_timeout_ms, deadline_ns)
        _budget(self.clock, deadline)
        self.installed.check()
        _budget(self.clock, deadline)
        self._process(deadline_ns=deadline)
        local = _address(_HOST, _PORT)
        listener = _socket_inode(
            self.child.pid,
            self.installed.uid,
            local,
            "00000000:0000",
            b"0A",
            clock=self.clock,
            deadline_ns=deadline,
        )
        _budget(self.clock, deadline)
        connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        self._probe = connection
        primary: BaseException | None = None
        try:
            connection.settimeout(_remaining(self.clock, deadline))
            connection.connect((_HOST, _PORT))
            connection.settimeout(_remaining(self.clock, deadline))
            connection.sendall(_VERSION_REQUEST)
            observation = self._version_fact(connection, started, deadline, listener)
        except BaseException as error:
            primary = error
            raise
        else:
            self._last = observation
            self._observation_current = True
            return observation
        finally:
            try:
                connection.close()
            except BaseException as error:
                self._cleanup_error = error
                if primary is not None:
                    raise BaseExceptionGroup(
                        "Ollama probe retirement", [primary, error]
                    ) from primary
                raise
            self._probe = None

    def _version_fact(
        self, connection: socket.socket, started: int, deadline: int, listener: int
    ) -> ServerObservation:
        version = parse_server_version(
            _receive_version(connection, self.clock, deadline), self.installed.version
        )
        _budget(self.clock, deadline)
        host, port = connection.getsockname()
        local = _address(_HOST, _PORT)
        peer = _socket_inode(
            self.child.pid,
            self.installed.uid,
            local,
            _address(host, port),
            b"01",
            clock=self.clock,
            deadline_ns=deadline,
        )
        self._process(deadline_ns=deadline)
        _budget(self.clock, deadline)
        self.installed.check()
        _budget(self.clock, deadline)
        if listener != _socket_inode(
            self.child.pid,
            self.installed.uid,
            local,
            "00000000:0000",
            b"0A",
            clock=self.clock,
            deadline_ns=deadline,
        ):
            raise ServerHeldError("SERVER_LISTENER_CHANGED")
        measured = self.clock.mono_ns()
        if not started <= measured < deadline or self.installed.tree_sha256 is None:
            raise ServerHeldError("SERVER_VERSION_DEADLINE")
        return ServerObservation(
            self.child.pid,
            self._start,
            self.installed.uid,
            self.installed.binary_identity,
            self.installed.tree_sha256,
            self.installed.version,
            version,
            listener,
            peer,
            self._cgroup_parts,
            self._cgroup_identity,
            measured,
        )

    def check(self) -> ServerObservation:
        try:
            observation = self._check_observation()
        except BaseException:
            self._observation_current = False
            raise
        else:
            return observation

    def _check_observation(self) -> ServerObservation:
        if (
            self._closed
            or self._cleanup_error is not None
            or self._last is None
            or not self._observation_current
        ):
            raise ServerHeldError("SERVER_OBSERVATION_UNAVAILABLE")
        age = self.clock.mono_ns() - self._last.measured_mono_ns
        if not 0 <= age <= self.observation_max_age_ms * _NS_PER_MS:
            raise ServerHeldError("SERVER_OBSERVATION_STALE")
        self.installed.check()
        self._process()
        if self._last.listener_inode != _socket_inode(
            self.child.pid, self.installed.uid, _address(_HOST, _PORT), "00000000:0000", b"0A"
        ):
            raise ServerHeldError("SERVER_LISTENER_CHANGED")
        age = self.clock.mono_ns() - self._last.measured_mono_ns
        if not 0 <= age <= self.observation_max_age_ms * _NS_PER_MS:
            raise ServerHeldError("SERVER_OBSERVATION_STALE")
        return self._last

    @property
    def last_observation(self) -> ServerObservation | None:
        """Retained completed DATA, including after failed retirement; call check for reuse."""
        return self._last

    def close(self) -> None:
        """Final private owner disposal, including its original installed descriptor."""
        if self._installed_retirement_attempted:
            if self._cleanup_error is not None:
                raise self._cleanup_error
            return
        try:
            self.retire_process_graph()
        except BaseException as primary:
            if not self._retirement_attempted:
                raise  # The original physical terminal precondition was not met.
            self._retain_cleanup(primary)
        self._installed_retirement_attempted = True
        try:
            self.installed.close()
        except BaseException as error:  # noqa: BLE001 -- Independent original descriptor cleanup.
            self._retain_cleanup(error)
        if self._cleanup_error is not None:
            raise self._cleanup_error
        self._closed = True

    def retire_process_graph(self) -> None:
        """Retire this server's native graph; Root retains its installed owner."""
        if self._retirement_attempted:
            if self._cleanup_error is not None:
                raise self._cleanup_error
            return
        if not select.select([self._pidfd], [], [], 0)[0]:
            raise ServerHeldError("SERVER_CHILD_STILL_OWNED")
        if self._probe is not None and self._cleanup_error is None:
            raise ServerHeldError("SERVER_PROBE_STILL_OWNED")
        if self._probe is not None:
            try:
                self._probe.close()
            except BaseException as error:  # noqa: BLE001 -- Continue all original owned cleanup.
                self._retain_cleanup(error)
            else:
                self._probe = None
        try:
            _close_fds(self._owned)
        except BaseException as error:  # noqa: BLE001 -- Retain actual FD/debt without numeric retry.
            self._retain_cleanup(error)
        self._retirement_attempted = True
        if self._cleanup_error is not None:
            raise self._cleanup_error
        self._closed = True

    def _retain_cleanup(self, error: BaseException) -> None:
        if self._cleanup_error is not error:
            self._cleanup_error = (
                error
                if self._cleanup_error is None
                else BaseExceptionGroup("Ollama owner retirement", [self._cleanup_error, error])
            )
