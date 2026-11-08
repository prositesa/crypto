# Standalone IMAGE source, not an installed application package.
# ruff: noqa: INP001
"""B10 installed-provider projection from actual protected VERSION observations.

The separate brain-RW/Core-RO mount must exist before this operation. It is not
the Core-owned brain.sock folder. Native mount/UID-map (P0) qualification remains
required integration work. Model-free code observation supplies neither a model
default nor approval or runtime readiness. The legacy selected API is separate.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import struct
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from types import ModuleType

PUBLIC_PATH: Final = Path("/run/trader-brain-installed/providers.json")
OBSERVATIONS: Final = Path("/run/brain/startup")
CALL_LEASES: Final = Path("/run/brain/calls")
BOOT_ID: Final = Path("/proc/sys/kernel/random/boot_id")
TIME_NAMESPACE: Final = Path("/proc/self/ns/time")
MOUNTINFO: Final = Path("/proc/self/mountinfo")
LIB: Final = Path("/usr/local/lib/trader-vps")
FORMAT: Final = "brain.installation.v1"
MAX_BYTES: Final = 64 * 1024
_OBSERVATION_CAP: Final = 4096
_MODULE_CAP: Final = 1024 * 1024
_MAX_INT: Final = 2**63 - 1
_WAIT_STATUS_MAX: Final = 65535
_MS_NS: Final = 1_000_000
_MOUNT_FIELDS: Final = 10
_RENAME_NOREPLACE: Final = 1
_DIR_MODE: Final = 0o755
_FILE_MODE: Final = 0o444
_LEASE_UID: Final = 0
_LEASE_MODE: Final = 0o600
_SUPPORTED: Final = frozenset({"claude_cli", "agy_cli", "codex_cli", "grok_cli"})
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_TIME_NAMESPACE: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_OBS_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "cli_uid",
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
        "tree_pin_sha256",
        "tree_sha256",
        "cli_version",
        "stdout_sha256",
        "stderr_sha256",
        "measured_mono_ns",
    }
)
_FIELDS: Final = frozenset(
    {
        "format",
        "boot_id",
        "time_namespace",
        "published_mono_ns",
        "observation_max_age_ms",
        "release",
        "observations",
    }
)
_RELEASE_FIELDS: Final = frozenset(
    {
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
    }
)
_UIDS: Final = {"claude_cli": 1101, "agy_cli": 1102, "codex_cli": 1103, "grok_cli": 1104}


class InstallationHeldError(RuntimeError):
    """Closed IMAGE diagnostic without foreign bytes, paths or process output."""


class NoQualifiedProviderError(InstallationHeldError):
    """A completed clean operation has no qualifying row; never a projection proof."""


class BrainRelease(Protocol):
    path: Path
    sv: str
    sequence: int
    bundle_sha256: str
    table_sha256: str


class Profile(Protocol):
    provider: str
    uid: int
    pin: str | None
    version: str
    model_pattern: str


class InstalledPolicy(Protocol):
    profiles: tuple[Profile, ...]

    def installed_providers(self) -> tuple[str, ...]: ...


class PolicyClass(Protocol):
    def from_paths(self, release: Path) -> InstalledPolicy: ...


class PolicyModule(Protocol):
    RootPolicy: PolicyClass


class TransportSettings(Protocol):
    observation_max_age_ms: int
    version_timeout_ms: int
    version_frame_timeout_ms: int
    version_cleanup_timeout_ms: int


class TransportModule(Protocol):
    load: Callable[[], TransportSettings]


class ImageModule(Protocol):
    BRAIN_POLICY: Path
    _RUNTIME_POLICY: TransportModule
    _image_module: Callable[[Path, str], ModuleType]
    verified_brain_release: Callable[[], BrainRelease]
    observe_brain_startup: Callable[[BrainRelease, str, str], Path]
    observe_brain_version: Callable[[BrainRelease, str], Path]
    VersionOperationalError: type[RuntimeError]


def _root() -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise InstallationHeldError("INSTALLATION_IMAGE_ROOT_REQUIRED")


def _mono() -> int:
    return time.monotonic_ns()  # noqa: TID251 -- Native IMAGE clock boundary only.


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
        result[name] = value
    return result


def _object(data: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(data.decode("ascii"), object_pairs_hook=_pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED") from None
    if type(value) is not dict:
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    return cast("dict[str, object]", value)


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _dir_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _directory(info: os.stat_result) -> None:
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or info.st_mode & 0o022
    ):
        raise InstallationHeldError("INSTALLATION_CUSTODY_REFUSED")


def _check_parents(
    fds: list[int], names: tuple[str, ...], identities: list[tuple[int, ...]]
) -> None:
    for index, descriptor in enumerate(fds):
        held = os.fstat(descriptor)
        current = (
            Path("/").lstat()
            if index == 0
            else os.stat(names[index - 1], dir_fd=fds[index - 1], follow_symlinks=False)
        )
        _directory(held)
        if _dir_identity(held) != identities[index] or _dir_identity(current) != identities[index]:
            raise InstallationHeldError("INSTALLATION_PARENT_CHANGED")


@contextmanager
def _parent(path: Path) -> Iterator[int]:
    if not path.is_absolute() or ".." in path.parts:
        raise InstallationHeldError("INSTALLATION_PATH_REFUSED")
    names = path.parent.parts[1:]
    fds: list[int] = []
    identities: list[tuple[int, ...]] = []
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fds.append(os.open("/", flags))
        identities.append(_dir_identity(os.fstat(fds[-1])))
        for name in names:
            _directory(os.fstat(fds[-1]))
            fds.append(os.open(name, flags, dir_fd=fds[-1]))
            identities.append(_dir_identity(os.fstat(fds[-1])))
        _check_parents(fds, names, identities)
        yield fds[-1]
        _check_parents(fds, names, identities)
    finally:
        for descriptor in reversed(fds):
            os.close(descriptor)


def _file(info: os.stat_result, limit: int, mode: int) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != mode
        or info.st_nlink != 1
        or not 0 < info.st_size <= limit
    ):
        raise InstallationHeldError("INSTALLATION_CUSTODY_REFUSED")


def _read_entry(directory: int, name: str, limit: int, mode: int) -> tuple[bytes, os.stat_result]:
    prior = os.stat(name, dir_fd=directory, follow_symlinks=False)
    _file(prior, limit, mode)
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        before = os.fstat(descriptor)
        _file(before, limit, mode)
        if _file_identity(prior) != _file_identity(before):
            raise InstallationHeldError("INSTALLATION_FILE_CHANGED")
        data = bytearray()
        while len(data) <= limit:
            part = os.read(descriptor, limit + 1 - len(data))
            if not part:
                break
            data.extend(part)
        current = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            _file_identity(before) != _file_identity(os.fstat(descriptor))
            or _file_identity(before) != _file_identity(current)
            or len(data) != before.st_size
        ):
            raise InstallationHeldError("INSTALLATION_FILE_CHANGED")
        return bytes(data), current
    finally:
        os.close(descriptor)


def _read(path: Path, limit: int = _OBSERVATION_CAP, mode: int = _FILE_MODE) -> bytes:
    with _parent(path) as directory:
        return _read_entry(directory, path.name, limit, mode)[0]


def _image() -> ImageModule:
    if __package__ == "deploy.router":
        from deploy.router import supervisor_image  # noqa: PLC0415 -- Namespace development seam.

        return cast("ImageModule", supervisor_image)
    path = LIB / "supervisor_image.py"
    data = _read(path, _MODULE_CAP, 0o644)
    name = "_brain_coordinator_image"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InstallationHeldError("INSTALLATION_IMAGE_MODULE_REFUSED")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(data, str(path), "exec"), module.__dict__)  # noqa: S102 -- Held root IMAGE bytes.
    return cast("ImageModule", module)


# Kernel-global is a conditional native-proc inference, never a CONFIG read.
_CLOCK_PROC: Final = Path("/proc")
_CLOCK_GLOBAL: Final = "kernel-global"
_CLOCK_PROC_MAGIC: Final = 0x9FA0
_CLOCK_DATA_CAP: Final = 1024 * 1024
_CLOCK_OFFSET_CAP: Final = 4096
_CLOCK_READ_CHUNK: Final = 8192
_CLOCK_OPENAT2: Final = 437  # Linux5.6 x86_64 and asm-generic/aarch64 syscall tables.
_CLOCK_RESOLVE: Final = 0x01 | 0x04 | 0x08  # NO_XDEV | NO_SYMLINKS | BENEATH.
_CLOCK_STATFS_SIZE: Final = 120  # Supported LP64 Linux statfs ABI only.
_CLOCK_HOW_SIZE: Final = 24
_CLOCK_WORD_BYTES: Final = 8
_CLOCK_MOUNT_PREFIX: Final = 6
_CLOCK_MOUNT_TAIL: Final = 4
_CLOCK_OFFSET_LINES: Final = 2
_CLOCK_OFFSET_FIELDS: Final = 3
_CLOCK_NS_PER_SECOND: Final = 1_000_000_000
_CLOCK_INODE: Final = r"[1-9][0-9]{0,19}"
_CLOCK_ESCAPES: Final = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


class _ClockDomainError(ValueError):
    """A fixed refusal; no foreign path, kernel text or errno is exposed."""


class _ClockNativeCall(Protocol):
    argtypes: list[object]
    restype: object

    def __call__(self, *args: object) -> int: ...


def _clock_native() -> tuple[Callable[[int], int], Callable[[int, str, int], int]]:
    """Load libc only at the checked Linux operation boundary; never at import.

    Sources: Linuxv5.6 asm-generic/statfs.h, openat2.h, syscall_64.tbl and
    asm-generic/unistd.h. Unknown ABI or unavailable/denied calls stay HELD.
    """
    import ctypes  # noqa: PLC0415 -- No ctypes/libc operation at application import.

    if (
        sys.platform != "linux"
        or os.uname().machine not in {"x86_64", "aarch64"}
        or ctypes.sizeof(ctypes.c_void_p) != _CLOCK_WORD_BYTES
        or ctypes.sizeof(ctypes.c_long) != _CLOCK_WORD_BYTES
    ):
        raise _ClockDomainError

    class StatFS(ctypes.Structure):
        f_type: int
        _fields_ = [
            ("f_type", ctypes.c_long),
            ("f_bsize", ctypes.c_long),
            ("f_blocks", ctypes.c_ulong),
            ("f_bfree", ctypes.c_ulong),
            ("f_bavail", ctypes.c_ulong),
            ("f_files", ctypes.c_ulong),
            ("f_ffree", ctypes.c_ulong),
            ("f_fsid", ctypes.c_int * 2),
            ("f_namelen", ctypes.c_long),
            ("f_frsize", ctypes.c_long),
            ("f_flags", ctypes.c_long),
            ("f_spare", ctypes.c_long * 4),
        ]

    class OpenHow(ctypes.Structure):
        _fields_ = [
            ("flags", ctypes.c_uint64),
            ("mode", ctypes.c_uint64),
            ("resolve", ctypes.c_uint64),
        ]

    if ctypes.sizeof(StatFS) != _CLOCK_STATFS_SIZE or ctypes.sizeof(OpenHow) != _CLOCK_HOW_SIZE:
        raise _ClockDomainError
    library = ctypes.CDLL(None, use_errno=True)
    fstatfs = cast("_ClockNativeCall", library.fstatfs)
    fstatfs.argtypes = [ctypes.c_int, ctypes.POINTER(StatFS)]
    fstatfs.restype = ctypes.c_int
    syscall = cast("_ClockNativeCall", library.syscall)
    syscall.argtypes = [
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.POINTER(OpenHow),
        ctypes.c_size_t,
    ]
    syscall.restype = ctypes.c_long

    def fs_type(descriptor: int) -> int:
        value = StatFS()
        if fstatfs(descriptor, ctypes.byref(value)) != 0:
            raise OSError(ctypes.get_errno(), "native proc filesystem unavailable")
        return value.f_type

    def open_at(directory: int, name: str, flags: int) -> int:
        how = OpenHow(flags, 0, _CLOCK_RESOLVE)
        result = syscall(
            _CLOCK_OPENAT2, directory, name.encode("ascii"), ctypes.byref(how), ctypes.sizeof(how)
        )
        if result < 0:
            raise OSError(ctypes.get_errno(), "native proc path unavailable")
        return result

    return fs_type, open_at


def _clock_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink


def _clock_proc_fd(descriptor: int, fs_type: Callable[[int], int]) -> os.stat_result:
    info = os.fstat(descriptor)
    if fs_type(descriptor) != _CLOCK_PROC_MAGIC:
        raise _ClockDomainError
    return info


def _clock_read_fd(descriptor: int, cap: int) -> bytes:
    data = bytearray()
    while len(data) <= cap:
        part = os.read(descriptor, min(_CLOCK_READ_CHUNK, cap + 1 - len(data)))
        if not part:
            return bytes(data)
        data.extend(part)
    raise _ClockDomainError


def _clock_data_fd(descriptor: int, cap: int, fs_type: Callable[[int], int]) -> bytes:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISREG(before.st_mode):
        raise _ClockDomainError
    value = _clock_read_fd(descriptor, cap)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_data(
    directory: int,
    name: str,
    cap: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> bytes:
    fs_type, open_at = native
    descriptor = open_at(
        directory, name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    )
    try:
        return _clock_data_fd(descriptor, cap, fs_type)
    finally:
        os.close(descriptor)


def _clock_link_fd(descriptor: int, fs_type: Callable[[int], int]) -> str:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISLNK(before.st_mode):
        raise _ClockDomainError
    # Empty-path readlinkat reads this held proc symlink, not a new pathname.
    value = os.readlink("", dir_fd=descriptor)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_link(
    directory: int,
    name: str,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> str:
    fs_type, open_at = native
    descriptor = open_at(directory, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        return _clock_link_fd(descriptor, fs_type)
    finally:
        os.close(descriptor)


def _clock_open_feature(
    directory: int, name: str, flags: int, open_at: Callable[[int, str, int], int]
) -> int | None:
    # Only failed native LOOKUP may establish absence; readlink/read failures
    # after a successful open (including ENOENT) must remain refusals.
    try:
        return open_at(directory, name, flags)
    except OSError as error:
        if error.errno != errno.ENOENT:
            raise
        return None


def _clock_ns_value(value: str, kind: str) -> str:
    if re.fullmatch(re.escape(kind) + r":\[" + _CLOCK_INODE + r"\]", value) is None:
        raise _ClockDomainError
    return value


def _clock_path(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\":
            code = value[index + 1 : index + 4]
            if code not in _CLOCK_ESCAPES:
                raise _ClockDomainError
            output.append(_CLOCK_ESCAPES[code])
            index += 4
        else:
            output.append(value[index])
            index += 1
    result = "".join(output)
    if (
        not result.startswith("/")
        or "\x00" in result
        or (result != "/" and any(part in {"", ".", ".."} for part in result.split("/")[1:]))
    ):
        raise _ClockDomainError
    return result


def _clock_mount_row(line: str) -> tuple[int, int, tuple[int, int], str, str, str]:
    fields = line.split()
    if len(fields) < _MOUNT_FIELDS or fields.count("-") != 1:
        raise _ClockDomainError
    separator = fields.index("-")
    if separator < _CLOCK_MOUNT_PREFIX or len(fields) != separator + _CLOCK_MOUNT_TAIL:
        raise _ClockDomainError
    if (
        re.fullmatch(r"[1-9][0-9]*", fields[0]) is None
        or re.fullmatch(r"[0-9]+", fields[1]) is None
    ):
        raise _ClockDomainError
    if re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None:
        raise _ClockDomainError
    major, minor = fields[2].split(":")
    return (
        int(fields[0]),
        int(fields[1]),
        (int(major), int(minor)),
        _clock_path(fields[3]),
        _clock_path(fields[4]),
        fields[separator + 1],
    )


def _clock_under(path: str, ancestor: str) -> bool:
    return path == ancestor or path.startswith(ancestor.rstrip("/") + "/")


def _clock_mounts(
    data: bytes, pid: int, device: int
) -> tuple[int, int, tuple[int, int], str, str, str]:
    """Pure mount DATA; only the descriptor-guarded caller establishes authority."""
    text = data.decode("utf-8")
    if not text or not text.endswith("\n"):
        raise _ClockDomainError
    rows = [_clock_mount_row(line) for line in text.splitlines()]
    if len({row[0] for row in rows}) != len(rows):
        raise _ClockDomainError
    proc = [row for row in rows if row[4] == "/proc"]
    if len(proc) != 1 or proc[0][3] != "/" or proc[0][5] != "proc":
        raise _ClockDomainError
    if proc[0][2] != (os.major(device), os.minor(device)):
        raise _ClockDomainError
    targets = (f"/proc/{pid}", "/proc/self")
    for row in rows:
        if any(_clock_under(row[4], target) for target in targets):
            raise _ClockDomainError
        if any(_clock_under(target, row[4]) for target in targets) and row[4] not in {"/", "/proc"}:
            raise _ClockDomainError
    return proc[0]


def _clock_status(data: bytes, pid: int) -> None:
    found: dict[bytes, bytes] = {}
    for line in data.splitlines():
        name, separator, value = line.partition(b":")
        if name in {b"Pid", b"Tgid"}:
            if not separator or name in found:
                raise _ClockDomainError
            found[name] = value.strip()
    if found != {b"Pid": str(pid).encode("ascii"), b"Tgid": str(pid).encode("ascii")}:
        raise _ClockDomainError


def _clock_offsets(data: bytes) -> bytes:
    lines = [line.split() for line in data.splitlines()]
    if len(lines) != _CLOCK_OFFSET_LINES or {line[0] for line in lines if line} != {
        b"monotonic",
        b"boottime",
    }:
        raise _ClockDomainError
    for line in lines:
        if (
            len(line) != _CLOCK_OFFSET_FIELDS
            or re.fullmatch(rb"-?[0-9]+", line[1]) is None
            or (
                re.fullmatch(rb"[0-9]+", line[2]) is None
                or not 0 <= int(line[2]) < _CLOCK_NS_PER_SECOND
            )
        ):
            raise _ClockDomainError
    return data


def _clock_features(
    process: int,
    namespaces: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[str | None, str | None, bytes | None]:
    fs_type, open_at = native
    links: list[str | None] = []
    for name in ("time", "time_for_children"):
        descriptor = _clock_open_feature(
            namespaces, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, open_at
        )
        if descriptor is None:
            links.append(None)
        else:
            try:
                links.append(_clock_ns_value(_clock_link_fd(descriptor, fs_type), "time"))
            finally:
                os.close(descriptor)
    descriptor = _clock_open_feature(
        process,
        "timens_offsets",
        os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
        open_at,
    )
    offsets = None
    if descriptor is not None:
        try:
            offsets = _clock_offsets(_clock_data_fd(descriptor, _CLOCK_OFFSET_CAP, fs_type))
        finally:
            os.close(descriptor)
    return links[0], links[1], offsets


def _clock_feature_domain(
    before: tuple[str | None, str | None, bytes | None],
    after: tuple[str | None, str | None, bytes | None],
) -> str:
    """Pure snapshot DATA; not a way to skip native proc or mint a domain token."""
    if before != after:
        raise _ClockDomainError
    if before == (None, None, None):
        return _CLOCK_GLOBAL
    current, child, offsets = before
    if current is None or child is None or offsets is None:
        raise _ClockDomainError
    _clock_ns_value(child, "time")  # A legitimate child namespace may differ.
    _clock_offsets(offsets)
    return _clock_ns_value(current, "time")


def _clock_proc_identities(
    infos: tuple[os.stat_result, ...],
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    # proc-root nlink is its fixed entries plus the KERNEL-WIDE process count: any
    # process birth or exit on this kernel (any container) changes it. Its stable
    # structural identity still fences the held FD against the path; /proc/<pid>
    # and its ns directory keep their link counts (brain_clock_probe projection).
    proc, process, namespaces = infos
    return _clock_identity(proc)[:5], _clock_identity(process), _clock_identity(namespaces)


def _clock_context(
    descriptors: tuple[int, int, int],
    pid: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[object, ...]:
    root, process, namespaces = descriptors
    fs_type, _open_at = native
    identities = _clock_proc_identities(tuple(_clock_proc_fd(fd, fs_type) for fd in descriptors))
    if any(not stat.S_ISDIR(os.fstat(fd).st_mode) for fd in descriptors):
        raise _ClockDomainError
    paths = (
        _CLOCK_PROC.lstat(),
        os.stat(str(pid), dir_fd=root, follow_symlinks=False),
        os.stat("ns", dir_fd=process, follow_symlinks=False),
    )
    if _clock_proc_identities(paths) != identities:
        raise _ClockDomainError
    if _clock_link(root, "self", native) != str(pid) or os.getpid() != pid:
        raise _ClockDomainError
    _clock_status(_clock_data(process, "status", _CLOCK_DATA_CAP, native), pid)
    return (
        *identities,
        str(pid),
        _clock_ns_value(_clock_link(namespaces, "mnt", native), "mnt"),
        _clock_ns_value(_clock_link(namespaces, "user", native), "user"),
    )


def _clock_domain() -> str:
    """Actual native context or HELD; no uname/version-based unsupported fallback."""
    if sys.platform != "linux":
        raise _ClockDomainError
    native = _clock_native()
    fs_type, open_at = native
    descriptors: list[int] = []
    try:
        root = os.open(_CLOCK_PROC, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        descriptors.append(root)
        _clock_proc_fd(root, fs_type)
        pid = os.getpid()
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        process = open_at(root, str(pid), flags)
        descriptors.append(process)
        namespaces = open_at(process, "ns", flags | os.O_PATH)
        descriptors.append(namespaces)
        held = root, process, namespaces
        before = _clock_context(held, pid, native)
        mounts_before = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_before, pid, os.fstat(root).st_dev)
        features_before = _clock_features(process, namespaces, native)
        features_after = _clock_features(process, namespaces, native)
        mounts_after = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_after, pid, os.fstat(root).st_dev)
        if mounts_before != mounts_after or _clock_context(held, pid, native) != before:
            raise _ClockDomainError
        return _clock_feature_domain(features_before, features_after)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _time_namespace() -> str:
    try:
        return _clock_domain()
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, ImportError):
        raise InstallationHeldError("INSTALLATION_TIME_NAMESPACE_REFUSED") from None


def _boot_id() -> str:
    value = BOOT_ID.read_text(encoding="utf-8")
    if not value.endswith("\n") or _BOOT.fullmatch(value[:-1]) is None:
        raise InstallationHeldError("INSTALLATION_BOOT_ID_REFUSED")
    return value[:-1]


def shared_mount(mountinfo: str, *, readonly: bool) -> bool:
    """Pure mount DATA parser; callers still read the actual kernel mountinfo."""
    matches = []
    for line in mountinfo.splitlines():
        fields = line.split()
        if (
            len(fields) >= _MOUNT_FIELDS
            and fields[4] == str(PUBLIC_PATH.parent)
            and "-" in fields[6:]
        ):
            flags = set(fields[5].split(","))
            matches.append(
                ("ro" in flags and "rw" not in flags)
                if readonly
                else ("rw" in flags and "ro" not in flags)
            )
    return matches == [True]


def _identity(release: BrainRelease) -> tuple[object, ...]:
    return release.path, release.sv, release.sequence, release.bundle_sha256, release.table_sha256


def _release_record(release: BrainRelease) -> tuple[dict[str, object], bytes]:
    receipt = _read(release.path / "root.trust.json")
    expected = {
        "format": 1,
        "sv": release.sv,
        "seq": release.sequence,
        "bundle_sha256": release.bundle_sha256,
        "table_sha256": release.table_sha256,
    }
    if _object(receipt) != expected:
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
    return {
        **{key: value for key, value in expected.items() if key != "format"},
        "receipt_sha256": hashlib.sha256(receipt).hexdigest(),
    }, receipt


def _observation(
    data: bytes, row: Profile, release: dict[str, object], started: int
) -> dict[str, object]:
    value = _object(data)
    if (
        len(data) > _OBSERVATION_CAP
        or set(value) != _OBS_FIELDS
        or _canonical(value) != data
        or value["format"] != "brain.startup.v1"
        or value["provider_id"] != row.provider
        or type(value["cli_uid"]) is not int
        or value["cli_uid"] != row.uid
        or type(value["runner_uid"]) is not int
        or value["runner_uid"] != row.uid + 30
        or value["cli_version"] != row.version
        or row.pin is None
        or value["tree_pin_sha256"] != row.pin
        or value["tree_sha256"] != row.pin
        or any(
            type(value[name]) is not type(expected) or value[name] != expected
            for name, expected in release.items()
        )
    ):
        raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
    for name in ("tree_pin_sha256", "tree_sha256", "stdout_sha256", "stderr_sha256"):
        if type(value[name]) is not str or _DIGEST.fullmatch(cast("str", value[name])) is None:
            raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
    measured = value["measured_mono_ns"]
    if type(measured) is not int or not started <= measured <= _MAX_INT:
        raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
    return value


def _projection_structure(value: dict[str, object]) -> None:
    if (
        set(value) != _FIELDS
        or value["format"] != FORMAT
        or type(value["boot_id"]) is not str
        or _BOOT.fullmatch(value["boot_id"]) is None
        or type(value["time_namespace"]) is not str
        or _TIME_NAMESPACE.fullmatch(value["time_namespace"]) is None
        or type(value["published_mono_ns"]) is not int
        or not 0 <= value["published_mono_ns"] <= _MAX_INT
        or type(value["observation_max_age_ms"]) is not int
        or not 0 < value["observation_max_age_ms"] <= _MAX_INT
    ):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    release = value["release"]
    if (
        type(release) is not dict
        or set(release) != _RELEASE_FIELDS
        or type(release["sv"]) is not str
        or not release["sv"]
        or type(release["seq"]) is not int
        or not 0 < release["seq"] <= _MAX_INT
    ):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    for name in _RELEASE_FIELDS - {"sv", "seq"}:
        if type(release[name]) is not str or _DIGEST.fullmatch(release[name]) is None:
            raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    rows = value["observations"]
    if type(rows) is not list or not 0 < len(rows) <= len(_SUPPORTED):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    providers = [_row_structure(row, release, value["published_mono_ns"]) for row in rows]
    if providers != sorted(set(providers)):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")


def _row_structure(row: object, release: dict[str, object], published: int) -> str:
    if (
        type(row) is not dict
        or set(row) != _OBS_FIELDS
        or row["format"] != "brain.startup.v1"
        or type(row["provider_id"]) is not str
        or row["provider_id"] not in _SUPPORTED
        or any(
            type(row[name]) is not type(expected) or row[name] != expected
            for name, expected in release.items()
        )
        or type(row["cli_version"]) is not str
        or not row["cli_version"]
        or type(row["measured_mono_ns"]) is not int
        or not 0 <= row["measured_mono_ns"] <= published
        or len(_canonical(row)) > _OBSERVATION_CAP
    ):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    provider = row["provider_id"]
    if (
        type(row["cli_uid"]) is not int
        or row["cli_uid"] != _UIDS[provider]
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != _UIDS[provider] + 30
    ):
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    for name in ("tree_pin_sha256", "tree_sha256", "stdout_sha256", "stderr_sha256"):
        if type(row[name]) is not str or _DIGEST.fullmatch(row[name]) is None:
            raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    if row["tree_sha256"] != row["tree_pin_sha256"]:
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    return provider


def _write_all(descriptor: int, data: bytes) -> None:
    remaining = memoryview(data)
    while remaining:
        count = os.write(descriptor, remaining)
        if count <= 0:
            raise InstallationHeldError("INSTALLATION_WRITE_FAILED")
        remaining = remaining[count:]


def _rename_new(directory: int, name: str) -> None:
    """Linux atomic no-replace; never expose a linked public temporary alias."""
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise InstallationHeldError("INSTALLATION_ATOMIC_PUBLISH_UNAVAILABLE") from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if (
        rename(
            directory,
            name.encode("ascii"),
            directory,
            PUBLIC_PATH.name.encode("ascii"),
            _RENAME_NOREPLACE,
        )
        != 0
    ):
        if ctypes.get_errno() == errno.EEXIST:
            raise FileExistsError(errno.EEXIST, "INSTALLATION_TARGET_EXISTS")
        raise InstallationHeldError("INSTALLATION_ATOMIC_PUBLISH_REFUSED")


def _replace_entry(directory: int, name: str, prior: os.stat_result | None) -> str:
    try:
        current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        current = None
    if (None if prior is None else _file_identity(prior)) != (
        None if current is None else _file_identity(current)
    ):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    if prior is None:
        _rename_new(directory, name)
        return ""
    os.replace(name, PUBLIC_PATH.name, src_dir_fd=directory, dst_dir_fd=directory)
    return ""


def _remove_temp(directory: int, name: str, descriptor: int) -> None:
    current = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if _file_identity(current) != _file_identity(os.fstat(descriptor)):
        raise InstallationHeldError("INSTALLATION_TEMP_CHANGED")
    os.unlink(name, dir_fd=directory)


def _publication_directory(directory: int, identity: tuple[int, ...]) -> None:
    held = os.fstat(directory)
    _directory(held)
    current = PUBLIC_PATH.parent.lstat()
    if (
        stat.S_IMODE(held.st_mode) != _DIR_MODE
        or _dir_identity(held) != identity
        or _dir_identity(current) != identity
    ):
        raise InstallationHeldError("INSTALLATION_PARENT_CHANGED")


@contextmanager
def _publication_parent() -> Iterator[int]:
    """Serialize all sanctioned writers on the same protected parent inode.

    Root-only directory custody and the Kernel's one operation complement this
    shared nonblocking flock. This is not protection from an uncooperative Root
    writer ignoring the lock, nor a kernel conditional compare/delete syscall.
    """
    _root()
    with _parent(PUBLIC_PATH) as directory:
        identity = _dir_identity(os.fstat(directory))
        _publication_directory(directory, identity)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise InstallationHeldError("INSTALLATION_PUBLICATION_BUSY") from None
        try:
            _publication_directory(directory, identity)
            yield directory
        finally:
            try:
                _publication_directory(directory, identity)
            finally:
                fcntl.flock(directory, fcntl.LOCK_UN)


def _projection_absent(directory: int) -> None:
    try:
        os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise InstallationHeldError("INSTALLATION_TARGET_PRESENT")


def verify_installed_projection_absence() -> None:
    """Independently verify the fixed protected public leaf is actually absent."""
    with _publication_parent() as directory:
        _projection_absent(directory)


def _projection_bytes(descriptor: int) -> bytes:
    os.lseek(descriptor, 0, os.SEEK_SET)
    data = bytearray()
    while len(data) <= MAX_BYTES:
        part = os.read(descriptor, MAX_BYTES + 1 - len(data))
        if not part:
            break
        data.extend(part)
    return bytes(data)


def _withdraw_expected(
    directory: int, descriptor: int, prior: os.stat_result, retained: bytes
) -> os.stat_result:
    before = os.fstat(descriptor)
    _file(before, MAX_BYTES, _FILE_MODE)
    if _file_identity(prior) != _file_identity(before):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    data = _projection_bytes(descriptor)
    current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
    if (
        data != retained
        or _file_identity(before) != _file_identity(os.fstat(descriptor))
        or _file_identity(before) != _file_identity(current)
    ):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    return before


def _withdraw_removed(descriptor: int, before: os.stat_result, retained: bytes) -> None:
    # Own unlink changes nlink/ctime. Establish a NEW actual snapshot, preserving
    # all other stable fields; full ctime identity remains checked during reread.
    after = os.fstat(descriptor)
    before_stable = _file_identity(before)[:-1]
    after_stable = _file_identity(after)[:-1]
    if after.st_nlink != 0 or after_stable != (*before_stable[:5], 0, *before_stable[6:]):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    if _projection_bytes(descriptor) != retained or _file_identity(after) != _file_identity(
        os.fstat(descriptor)
    ):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")


def _withdraw_installed_projection(retained: bytes | None) -> None:
    """Compare/delete only genuine retained bytes under Root writer serialization.

    The private native owner supplied these same-generation bytes, not a path or
    caller verification flag. Missing is idempotent; any unexpected leaf is held.
    """
    with _publication_parent() as directory:
        if retained is not None:
            if type(retained) is not bytes or not 0 < len(retained) <= MAX_BYTES:
                raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
            value = _object(retained)
            _projection_structure(value)
            if _canonical(value) + b"\n" != retained:
                raise InstallationHeldError("INSTALLATION_EXISTING_REFUSED")
        try:
            prior = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            os.fsync(directory)
            _projection_absent(directory)
            return
        _file(prior, MAX_BYTES, _FILE_MODE)
        if retained is None:
            raise InstallationHeldError("INSTALLATION_RETAINED_REQUIRED")
        descriptor = os.open(
            PUBLIC_PATH.name,
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        try:
            before = _withdraw_expected(directory, descriptor, prior, retained)
            # Final full pre-unlink fence; a newer target after the expected-byte
            # read is preserved. Root writer serialization covers this operation.
            identity = _file_identity(before)
            current = os.stat(PUBLIC_PATH.name, dir_fd=directory, follow_symlinks=False)
            if identity != _file_identity(os.fstat(descriptor)) or identity != _file_identity(
                current
            ):
                raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
            os.unlink(PUBLIC_PATH.name, dir_fd=directory)
            _withdraw_removed(descriptor, before, retained)
            os.fsync(directory)
            _projection_absent(directory)
        finally:
            os.close(descriptor)


def _publish(value: dict[str, object]) -> Path:
    _projection_structure(value)
    data = _canonical(value) + b"\n"
    if len(data) > MAX_BYTES:
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    with _publication_parent() as directory:
        if stat.S_IMODE(os.fstat(directory).st_mode) != _DIR_MODE:
            raise InstallationHeldError("INSTALLATION_CUSTODY_REFUSED")
        try:
            prior_data, prior = _read_entry(directory, PUBLIC_PATH.name, MAX_BYTES, _FILE_MODE)
        except FileNotFoundError:
            prior = None
        else:
            previous = _object(prior_data)
            _projection_structure(previous)
            if _canonical(previous) + b"\n" != prior_data:
                raise InstallationHeldError("INSTALLATION_EXISTING_REFUSED")
        name = ".providers-" + os.urandom(16).hex()
        descriptor = os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=directory,
        )
        try:
            os.fchown(descriptor, 0, 0)
            _write_all(descriptor, data)
            os.fchmod(descriptor, _FILE_MODE)
            os.fsync(descriptor)
            held = os.fstat(descriptor)
            _file(held, MAX_BYTES, _FILE_MODE)
            if _file_identity(held) != _file_identity(
                os.stat(name, dir_fd=directory, follow_symlinks=False)
            ):
                raise InstallationHeldError("INSTALLATION_TEMP_CHANGED")
            name = _replace_entry(directory, name, prior)
        finally:
            try:
                if name:
                    _remove_temp(directory, name, descriptor)
            finally:
                os.close(descriptor)
        os.fsync(directory)
        if _read_entry(directory, PUBLIC_PATH.name, MAX_BYTES, _FILE_MODE)[0] != data:
            raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    return PUBLIC_PATH


def coordinate(trusted_release: BrainRelease, selections: Mapping[str, str]) -> Path:
    """Observe every explicitly selected provider, then publish one atomic projection.

    The fixed actual signed-export verifier is rechecked before and after. A
    constructed release record/old observation is never accepted as verification.
    Failures preserve any previous projection and never return a success path.
    """
    _root()
    try:
        if not shared_mount(MOUNTINFO.read_text(encoding="utf-8"), readonly=False):
            raise InstallationHeldError("INSTALLATION_SHARED_RW_MOUNT_REQUIRED")
        image = _image()
        if _identity(image.verified_brain_release()) != _identity(trusted_release):
            raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
        approved = cast(
            "PolicyModule",
            image._image_module(image.BRAIN_POLICY, "_brain_root_policy"),  # noqa: SLF001 -- Fixed IMAGE owner seam.
        )
        policy = approved.RootPolicy.from_paths(trusted_release.path)
        installed = policy.installed_providers()
        chosen = tuple(sorted(selections.items()))
        if (
            not chosen
            or len(chosen) != len({provider for provider, _model in chosen})
            or any(
                type(provider) is not str
                or provider not in _SUPPORTED
                or provider not in installed
                or type(model) is not str
                or not model
                for provider, model in chosen
            )
        ):
            raise InstallationHeldError("INSTALLATION_EXPLICIT_MODEL_SELECTION_REQUIRED")
        release, receipt = _release_record(trusted_release)
        settings = image._RUNTIME_POLICY.load()  # noqa: SLF001 -- Same protected IMAGE policy.
        age = settings.observation_max_age_ms
        if type(age) is not int or not 0 < age <= _MAX_INT:
            raise InstallationHeldError("INSTALLATION_FRESHNESS_REQUIRED")
        boot = _boot_id()
        time_namespace = _time_namespace()
        observations = []
        for provider, model in chosen:
            row = next(row for row in policy.profiles if row.provider == provider)
            if re.fullmatch(row.model_pattern, model) is None:
                raise InstallationHeldError("INSTALLATION_EXPLICIT_MODEL_SELECTION_REQUIRED")
            started = _mono()
            path = image.observe_brain_startup(trusted_release, provider, model)
            if path != OBSERVATIONS / (provider + ".json"):
                raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
            observations.append(_observation(_read(path), row, release, started))
        published = _mono()
        if any(
            not 0 <= published - cast("int", row["measured_mono_ns"]) <= age * _MS_NS
            for row in observations
        ):
            raise InstallationHeldError("INSTALLATION_OBSERVATION_STALE")
        if (
            _identity(image.verified_brain_release()) != _identity(trusted_release)
            or _release_record(trusted_release)[1] != receipt
            or _boot_id() != boot
            or _time_namespace() != time_namespace
        ):
            raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
        policy.installed_providers()  # Actual table/tree/current checks after all VERSION probes.
        return _publish(
            {
                "format": FORMAT,
                "boot_id": boot,
                "time_namespace": time_namespace,
                "published_mono_ns": published,
                "observation_max_age_ms": age,
                "release": release,
                "observations": observations,
            }
        )
    except (OSError, ValueError, TypeError, StopIteration):
        raise InstallationHeldError("INSTALLATION_INPUT_UNAVAILABLE") from None


@dataclass(frozen=True, slots=True)
class _InstalledInputs:
    image: ImageModule
    policy: InstalledPolicy
    release: dict[str, object]
    receipt: bytes
    age_ms: int
    lead_ms: int
    margin_ms: int
    boot: str
    domain: str


def _installed_inputs(release: BrainRelease) -> _InstalledInputs:
    """Bounded current anchors; signature authority belongs to the real IMAGE verifier."""
    _root()
    if not shared_mount(MOUNTINFO.read_text(encoding="utf-8"), readonly=False):
        raise InstallationHeldError("INSTALLATION_SHARED_RW_MOUNT_REQUIRED")
    image = _image()
    module = cast(
        "PolicyModule",
        image._image_module(image.BRAIN_POLICY, "_brain_root_policy"),  # noqa: SLF001 -- Fixed IMAGE source.
    )
    policy = module.RootPolicy.from_paths(release.path)
    record, receipt = _release_record(release)
    settings = image._RUNTIME_POLICY.load()  # noqa: SLF001 -- Fixed protected IMAGE policy.
    limits = (
        settings.observation_max_age_ms,
        settings.version_timeout_ms,
        settings.version_frame_timeout_ms,
        settings.version_cleanup_timeout_ms,
    )
    if any(type(value) is not int or not 0 < value <= _MAX_INT for value in limits):
        raise InstallationHeldError("INSTALLATION_FRESHNESS_REQUIRED")
    age, timeout, frame, cleanup = limits
    lead = max(1, min(age // 2, timeout + frame + cleanup))
    return _InstalledInputs(
        image,
        policy,
        record,
        receipt,
        age,
        lead,
        # Kernel accept/retry bound; never above the lead, so a not-yet-due row keeps its place.
        min(frame, lead),
        _boot_id(),
        _time_namespace(),
    )


def _same_inputs(before: _InstalledInputs, after: _InstalledInputs) -> None:
    if (
        before.release != after.release
        or before.receipt != after.receipt
        or before.age_ms != after.age_ms
        or before.lead_ms != after.lead_ms
        or before.margin_ms != after.margin_ms
        or before.boot != after.boot
        or before.domain != after.domain
    ):
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")


def _bounds(generation: int, started: int, now: int) -> None:
    if (
        any(type(value) is not int for value in (generation, started, now))
        or not 0 <= generation <= started <= now <= _MAX_INT
    ):
        raise InstallationHeldError("INSTALLATION_GENERATION_REFUSED")


def _projection_rows(
    data: bytes, inputs: _InstalledInputs, generation: int, now: int
) -> dict[str, dict[str, object]]:
    """Validate retained genuine bytes; this never reads/adopts an arbitrary old file."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise InstallationHeldError("INSTALLATION_SCHEMA_REFUSED")
    value = _object(data)
    _projection_structure(value)
    if (
        _canonical(value) + b"\n" != data
        or value["boot_id"] != inputs.boot
        or value["time_namespace"] != inputs.domain
        or value["release"] != inputs.release
        or cast("int", value["published_mono_ns"]) > now
    ):
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
    age = min(inputs.age_ms, cast("int", value["observation_max_age_ms"])) * _MS_NS
    profiles = {row.provider: row for row in inputs.policy.profiles}
    result: dict[str, dict[str, object]] = {}
    for raw in cast("list[dict[str, object]]", value["observations"]):
        provider = cast("str", raw["provider_id"])
        if provider not in profiles:
            raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
        row = _observation(_canonical(raw), profiles[provider], inputs.release, generation)
        measured = cast("int", row["measured_mono_ns"])
        if measured > now:
            raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
        if now - measured <= age:
            result[provider] = row
    return result


def read_installed_projection(
    trusted_release: BrainRelease,
    *,
    generation_mono_ns: int,
    started_mono_ns: int,
    retained: bytes | None = None,
    expected_sha256: str | None = None,
) -> tuple[bytes, tuple[tuple[str, int], ...]]:
    """Independent protected fixed-path reader for the actual IMAGE observation owner.

    The concrete owner must retain actual verifier-backed immutable release and
    IMAGE source anchors. This bounded reader is not an installer/signature API.
    New measurements must follow this operation's start. Older rows must match
    EXACT native-parent-retained bytes from this same helper generation.
    """
    inputs = _installed_inputs(trusted_release)
    now = _mono()
    _bounds(generation_mono_ns, started_mono_ns, now)
    previous = (
        {} if retained is None else _projection_rows(retained, inputs, generation_mono_ns, now)
    )
    data = _read(PUBLIC_PATH, MAX_BYTES)
    if expected_sha256 is not None and (
        type(expected_sha256) is not str
        or _DIGEST.fullmatch(expected_sha256) is None
        or hashlib.sha256(data).hexdigest() != expected_sha256
    ):
        raise InstallationHeldError("INSTALLATION_TARGET_CHANGED")
    rows = _projection_rows(data, inputs, generation_mono_ns, now)
    value = _object(data)
    if len(rows) != len(cast("list[object]", value["observations"])):
        raise InstallationHeldError("INSTALLATION_OBSERVATION_STALE")
    for provider, row in rows.items():
        if cast("int", row["measured_mono_ns"]) < started_mono_ns and previous.get(provider) != row:
            raise InstallationHeldError("INSTALLATION_GENERATION_REFUSED")
    _same_inputs(inputs, _installed_inputs(trusted_release))
    return data, tuple(
        (provider, cast("int", row["measured_mono_ns"])) for provider, row in sorted(rows.items())
    )


def _operational_row_failure(error: RuntimeError) -> None:
    """Only the stable IMAGE class may carry genuine completed CLI failure facts."""
    code = getattr(error, "code", None)
    status = getattr(error, "wait_status", None)
    if (
        type(code) is not str
        or getattr(error, "cleanup", None) != "COMPLETE"
        or type(status) is not int
        or not 0 <= status <= _WAIT_STATUS_MAX
    ):
        raise InstallationHeldError("INSTALLATION_COMPLETION_UNKNOWN")
    if code == "CLI_EXIT_NONZERO" and os.WIFEXITED(status) and os.WEXITSTATUS(status) != 0:
        return
    if code in {"CLI_VERSION_UNOBSERVED", "CLI_VERSION_MISMATCH"} and status == 0:
        return
    # PROFILE_HELD includes common policy/custody failures even when prelaunch
    # cleanup is complete. It is never assumed to mean just a busy CLI slot.
    raise InstallationHeldError("INSTALLATION_COMPLETION_UNKNOWN")


def _lease_file(info: os.stat_result) -> None:
    """The Root helper's own provider-lease custody rule (brain_spawn_helper._require_lock)."""
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != _LEASE_UID
        or stat.S_IMODE(info.st_mode) != _LEASE_MODE
        or info.st_nlink != 1
    ):
        raise InstallationHeldError("INSTALLATION_CUSTODY_REFUSED")


def _provider_busy(provider: str) -> bool:
    """True only while the Root helper actually holds this provider's lease now.

    The helper holds LOCK_EX|LOCK_NB on calls/<provider>.lock for a whole leased
    connection (an attestd CALL or sign-in), so a VERSION probe would only be
    refused and abort every provider. This never creates the lease file and
    releases a free lease before the probe. A lease taken in between still fails
    that probe, which stays a global abort; an unprotected lease is refused.
    """
    path = CALL_LEASES / (provider + ".lock")
    try:
        path.lstat()
    except FileNotFoundError:
        return False  # The helper creates the file before any lease is held.
    with _parent(path) as directory:
        prior = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        _lease_file(prior)
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        try:
            held = os.fstat(descriptor)
            _lease_file(held)
            if (prior.st_dev, prior.st_ino) != (held.st_dev, held.st_ino):
                raise InstallationHeldError("INSTALLATION_FILE_CHANGED")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            return False
        finally:
            os.close(descriptor)


def _installed_due(
    installed: tuple[str, ...],
    rows: dict[str, dict[str, object]],
    inputs: _InstalledInputs,
    now: int,
    due: tuple[str, ...] | None,
) -> tuple[str, ...]:
    supported = tuple(sorted(provider for provider in installed if provider in _SUPPORTED))
    if due is not None:
        if (
            type(due) is not tuple
            or any(type(provider) is not str or provider not in supported for provider in due)
            or len(set(due)) != len(due)
        ):
            raise InstallationHeldError("INSTALLATION_GENERATION_REFUSED")
        return tuple(sorted(due))
    return tuple(
        provider
        for provider in supported
        if provider not in rows
        or now
        >= cast("int", rows[provider]["measured_mono_ns"])
        + (inputs.age_ms - inputs.lead_ms) * _MS_NS
    )


def _renew_provider(
    inputs: _InstalledInputs,
    trusted_release: BrainRelease,
    provider: str,
    profiles: dict[str, Profile],
    rows: dict[str, dict[str, object]],
    probe_started: int,
) -> None:
    """One due provider; a busy helper lease keeps only its exact retained row."""
    if _provider_busy(provider):
        return  # Nothing invented; the publication age filter still applies to that row.
    try:
        path = inputs.image.observe_brain_version(trusted_release, provider)
    except inputs.image.VersionOperationalError as error:
        _operational_row_failure(error)
        rows.pop(provider, None)
        return
    if path != OBSERVATIONS / (provider + ".json"):
        raise InstallationHeldError("INSTALLATION_OBSERVATION_REFUSED")
    rows[provider] = _observation(_read(path), profiles[provider], inputs.release, probe_started)


def _publishable(
    row: dict[str, object], inputs: _InstalledInputs, started: int, published: int
) -> bool:
    """Exact age; a retained row this run did not renew also needs the accept margin left.

    Root's parent reader re-filters by its own later clock and refuses the WHOLE
    projection when a row is gone, so a retained (for example busy) row with less
    than margin_ms left is dropped here: that provider is UNKNOWN, never extended.
    """
    measured = cast("int", row["measured_mono_ns"])
    limit = inputs.age_ms - (inputs.margin_ms if measured < started else 0)
    return 0 <= published - measured <= limit * _MS_NS


def coordinate_installed(
    trusted_release: BrainRelease,
    *,
    generation_mono_ns: int,
    retained: bytes | None = None,
    due: tuple[str, ...] | None = None,
    deadline_mono_ns: int | None = None,
) -> Path:
    """Observe actual signed installed code, preserving only qualifying fresh rows.

    Retained bytes/due/deadline are private native Root owner state, never caller
    IPC/model/path/UID authority. The legacy selected-model API above is exact.
    Common uncertainty aborts globally; only authentic completed CLI operational
    failures are isolated. A provider whose actual Root helper lease is held now
    (a busy CALL/sign-in) is not probed: it keeps only its exact retained row, which
    still ages normally and is published only while the accept margin remains before
    its actual expiry, and gets no new observation. Unsupported/failed providers
    remain unpinned UNKNOWN.
    """
    inputs = _installed_inputs(trusted_release)
    if _identity(inputs.image.verified_brain_release()) != _identity(trusted_release):
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
    started = _mono()
    _bounds(generation_mono_ns, started, started)
    deadline = started + inputs.age_ms * _MS_NS
    if deadline_mono_ns is not None:
        if type(deadline_mono_ns) is not int or not started < deadline_mono_ns <= deadline:
            raise InstallationHeldError("INSTALLATION_DEADLINE_REFUSED")
        deadline = deadline_mono_ns
    installed = inputs.policy.installed_providers()
    rows = (
        {} if retained is None else _projection_rows(retained, inputs, generation_mono_ns, started)
    )
    rows = {provider: row for provider, row in rows.items() if provider in installed}
    profiles = {row.provider: row for row in inputs.policy.profiles}
    for provider in _installed_due(installed, rows, inputs, started, due):
        probe_started = _mono()
        if probe_started >= deadline:
            raise InstallationHeldError("INSTALLATION_OPERATION_DEADLINE")
        _renew_provider(inputs, trusted_release, provider, profiles, rows, probe_started)
    if _identity(inputs.image.verified_brain_release()) != _identity(trusted_release):
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
    after = _installed_inputs(trusted_release)
    _same_inputs(inputs, after)
    if after.policy.installed_providers() != installed:
        raise InstallationHeldError("INSTALLATION_RELEASE_CHANGED")
    published = _mono()
    if published >= deadline:
        raise InstallationHeldError("INSTALLATION_OPERATION_DEADLINE")
    rows = {
        provider: row
        for provider, row in rows.items()
        if _publishable(row, inputs, started, published)
    }
    if not rows:
        _withdraw_installed_projection(retained)
        raise NoQualifiedProviderError("INSTALLATION_NO_QUALIFIED_PROVIDER")
    return _publish(
        {
            "format": FORMAT,
            "boot_id": inputs.boot,
            "time_namespace": inputs.domain,
            "published_mono_ns": published,
            "observation_max_age_ms": inputs.age_ms,
            "release": inputs.release,
            "observations": [rows[provider] for provider in sorted(rows)],
        }
    )


_CONTEXT: Final = struct.Struct("!QQQI")
_CONTEXT_FD: Final = 3
_CONTEXT_MODE: Final = 0o600
_PUBLISHED: Final = b"brain-installed-v1 "
_EMPTY: Final = b"brain-installed-empty-v1\n"


def _operation_context() -> tuple[int, int, int, bytes | None]:
    _root()
    descriptor = _CONTEXT_FD
    os.set_inheritable(descriptor, False)  # noqa: FBT003 -- Native descriptor API is positional.
    try:
        before = os.fstat(descriptor)
        seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != 0
            or stat.S_IMODE(before.st_mode) != _CONTEXT_MODE
            or before.st_nlink != 0
            or not _CONTEXT.size <= before.st_size <= _CONTEXT.size + MAX_BYTES
            or fcntl.fcntl(descriptor, fcntl.F_GET_SEALS) & seals != seals
        ):
            raise InstallationHeldError("INSTALLATION_CONTEXT_REFUSED")
        data = os.pread(descriptor, _CONTEXT.size + MAX_BYTES + 1, 0)
        if len(data) != before.st_size or _file_identity(before) != _file_identity(
            os.fstat(descriptor)
        ):
            raise InstallationHeldError("INSTALLATION_CONTEXT_REFUSED")
        generation, started, deadline, size = _CONTEXT.unpack(data[: _CONTEXT.size])
        if size != len(data) - _CONTEXT.size:
            raise InstallationHeldError("INSTALLATION_CONTEXT_REFUSED")
        _bounds(generation, started, _mono())
        if deadline <= started:
            raise InstallationHeldError("INSTALLATION_DEADLINE_REFUSED")
        return generation, started, deadline, data[_CONTEXT.size :] if size else None
    finally:
        os.close(descriptor)


def _operation_main() -> int:
    if sys.argv[1:] != ["--coordinate-installed"]:
        raise InstallationHeldError("INSTALLATION_OPERATION_REFUSED")
    generation, _started, deadline, retained = _operation_context()
    release = _image().verified_brain_release()
    try:
        path = coordinate_installed(
            release,
            generation_mono_ns=generation,
            retained=retained,
            deadline_mono_ns=deadline,
        )
    except NoQualifiedProviderError:
        _write_all(1, _EMPTY)
    else:
        data = _read(path, MAX_BYTES)
        _write_all(1, _PUBLISHED + hashlib.sha256(data).hexdigest().encode("ascii") + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(_operation_main())
