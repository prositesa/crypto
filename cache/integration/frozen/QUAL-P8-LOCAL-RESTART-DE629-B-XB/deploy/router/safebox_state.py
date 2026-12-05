# IMAGE standalone namespace; no Core or SafeBox package import.
# ruff: noqa: INP001
"""Root-only SI9 import and init custody; never vault keys, READY or slot approval.

This IMAGE module has no Core/SafeBox package import. Its operations are the fixed
explicit operator commands (ciphertext import, ``trader-safebox init``). Ordinary
startup never calls their preparation; it only opens the Root-finalized init records
read-only for the uid1010 child's metadata slots (``open_init_metadata``).

SI9 init custody (ROOT_SI9_ENGINEERING_ACK c49baf55, supplement 1c5aa56b C4/C5):
/data/sb/releases (root 0700) holds INIT_BASIS (the exact authenticated IMAGE
source census bytes, written once), INIT_INTENT (format trader.sbox-init-intent.v1:
state_id, basis_sha256, pins_sha256; written once, no replace) and, after the
daemon's BOUND correlation receipt and Root's own rechecks, INIT_RESULT (Root's
durable completion record: the exact receipt). Root publishes the empty PA-1
table at /data/sb/trust/pins.json (root 0400) before the explicit init. Every record
is a single-link root 0400 file published atomically with no replace; a crash or an
unknown outcome stays STUCK and only the identical held records may resume it.
"""

from __future__ import annotations

import array
import ctypes
import fcntl
import hashlib
import json
import os
import re
import socket
import stat
import struct
import sys
import threading
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

SOURCE = Path("/mnt/oldvault")
TARGET = Path("/data/sb/state")
MOUNT = Path("/data/sb")
CONTROL = MOUNT / "root-control/import-legacy"
ADDRESS = "/run/sbox-local/root.sock"
LIMIT = 1024 * 1024
FRAME_LIMIT = 65536
FRAME_NS = 1_000_000_000
IDLE_SECONDS = 300
LOCK_NS = 5_000_000_000
ROOT_UID = 0
SBOX_UID = 1010
LEGACY_UID = 1001
MODE_DIRECTORY = 0o700
MODE_FILE = 0o600
MODE_RECORD = 0o400
RELEASES = MOUNT / "releases"
TRUST = MOUNT / "trust"
INIT_INTENT = "INIT_INTENT"
INIT_BASIS = "INIT_BASIS"
INIT_RESULT = "INIT_RESULT"
INIT_LOCK = ".init.lock"
INIT_FINALIZED_WORD = "FINALIZED"
INIT_FINALIZED_EXIT = 78
PINS = "pins.json"
INTENT_LIMIT = 1024
PINS_LIMIT = 16384
BASIS_LIMIT = 65536
_INIT_INTENT = "trader.sbox-init-intent.v1"
_INIT_REQUEST = "trader.sbox-init-request.v1"
_INIT_ANSWER = "trader.sbox-init-result.v1"
_INIT_ANSWER_FIELDS = frozenset(
    {
        "format",
        "result",
        "state_id",
        "intent_sha256",
        "sbox_db_genesis_sha256",
        "pins_sha256",
        "vault_generation",
    }
)
_BASIS_FORMAT = "trader.sbox-bootstrap-source.v1"
# Root's standalone mirror of the closed PA-2 offer rows. PA-1 uses no peer key rows.
_PA2_PINS = {
    "core": "trader-vps",
    "portal": "trader-vps",
    "deploy": "trader-vps",
    "sictl": "trader-vps",
    "root": "trader-vps",
    "attestd": "trader-brain",
}
_ZERO_KEY = "0" * 64
_INTENT = "trader.sbox.vault-import-intent.v1"
_ATTEMPT = "trader.sbox.vault-import-attempt.v1"
_RESULT = "trader.sbox.vault-import-result.v1"
_PROC_MAGIC = 0x9FA0
_PROC_STAT_FIELDS = 20
_MOUNT_PREFIX_FIELDS = 6
_IDENTITY_FIELDS = 9
_MOUNT_IDENTITY_FIELDS = 4

_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")

_PAIR_DISPLAY = re.compile(
    r"[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{3}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{3}\Z"
)
_PAIR_REFERENCE = re.compile(r"prq_[0-9a-f]{16}\Z")
_PAIR_SOURCES = frozenset({"10.77.0.2", "192.168.0.100"})
_PAIR_DECISION_WORDS = 3
_PAIR_DEVICE_MAX = 40
_PAIR_PENDING_MAX = 3


class ImportControlError(ValueError):
    """Fixed local refusal; no key, payload or native error text escapes."""


class Clock(Protocol):
    def mono_ns(self) -> int: ...


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        + "\n"
    ).encode("ascii")


def snapshot(info: os.stat_result) -> list[int]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in values:
        if name in result:
            raise ImportControlError("import metadata refused")
        result[name] = value
    return result


def _non_integer(_text: str) -> object:
    raise ImportControlError("import metadata refused")


def parse(data: bytes) -> dict[str, object]:
    value = json.loads(
        data, object_pairs_hook=_pairs, parse_float=_non_integer, parse_constant=_non_integer
    )
    if type(value) is not dict or canonical(value) != data:
        raise ImportControlError("import metadata refused")
    return value


def _now(clock: Clock, previous: int | None = None) -> int:
    value = clock.mono_ns()
    if type(value) is not int or value < 0 or (previous is not None and value < previous):
        raise ImportControlError("import native clock refused")
    return value


def _flock(fd: int, operation: int, clock: Clock) -> None:
    previous = _now(clock)
    deadline = previous + LOCK_NS
    pause = threading.Event()
    while True:
        now = _now(clock, previous)
        previous = now
        if now >= deadline:
            raise ImportControlError("import lock unavailable")
        try:
            fcntl.flock(fd, operation | fcntl.LOCK_NB)
        except BlockingIOError:
            pause.wait(min(0.01, (deadline - now) / 1_000_000_000))
        else:
            if _now(clock, previous) >= deadline:
                raise ImportControlError("import lock deadline")
            return


def _mounts() -> dict[str, object]:
    descriptor = os.open(
        "/proc/self/mountinfo", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    try:
        _native_proc(descriptor)
        before = os.fstat(descriptor)
        observed = bytearray()
        while len(observed) <= LIMIT:
            chunk = os.read(descriptor, min(65536, LIMIT + 1 - len(observed)))
            if not chunk:
                break
            observed.extend(chunk)
        data = bytes(observed)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            raise ImportControlError("import mount observation changed")
    finally:
        os.close(descriptor)
    if len(data) > 1024 * 1024:
        raise ImportControlError("import mounts unavailable")
    entries: dict[str, list[bytes]] = {}
    for line in data.splitlines():
        fields = line.split()
        if len(fields) >= _MOUNT_PREFIX_FIELDS and fields[4] in (b"/data/sb", b"/mnt/oldvault"):
            name = fields[4].decode("ascii")
            if name in entries:
                raise ImportControlError("import mount ambiguous")
            entries[name] = fields
    if (
        set(entries) != {str(MOUNT), str(SOURCE)}
        or b"ro" not in entries[str(SOURCE)][5].split(b",")
        or b"rw" not in entries[str(MOUNT)][5].split(b",")
    ):
        raise ImportControlError("import private readonly mount unavailable")
    return {
        name: [
            row[0].decode("ascii"),
            row[2].decode("ascii"),
            row[3].decode("ascii"),
            row[5].decode("ascii"),
        ]
        for name, row in entries.items()
    }


def _directory(path: Path, uid: int, mode: int) -> int:
    if path.resolve(strict=True) != path:
        raise ImportControlError("import directory refused")
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (uid, uid)
            or stat.S_IMODE(info.st_mode) != mode
            or snapshot(info) != snapshot(path.lstat())
        ):
            raise ImportControlError("import directory refused")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
    except BaseException:
        _close_owned([fd])
        raise
    return fd


def _rename_owned_entry(parent: int, source: str, target: str) -> None:
    """Native Linux no-replace publication, without a crash-time second hardlink."""
    library = ctypes.CDLL(None, use_errno=True)
    library.renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    library.renameat2.restype = ctypes.c_int
    if library.renameat2(parent, source.encode("ascii"), parent, target.encode("ascii"), 1):
        raise OSError(ctypes.get_errno(), "import owned publication refused")


def _retire_temporary(
    parent: int,
    name: str,
    identity: os.stat_result | None,
    descriptor: int,
    *,
    published: bool,
    directory: bool,
    primary: BaseException | None,
) -> None:
    """Keep uncertain residue; retire only the captured entry and each owned FD once."""
    failures: list[BaseException] = []
    if not published:
        try:
            if identity is None:
                raise ImportControlError("import temporary ownership unconfirmed")  # noqa: TRY301 -- Preserve residue with the original failure and still close the FD.
            named = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (named.st_dev, named.st_ino) != (identity.st_dev, identity.st_ino):
                raise ImportControlError("import temporary cleanup unconfirmed")  # noqa: TRY301 -- A foreign replacement is never deleted; FD retirement still runs.
            if directory:
                os.rmdir(name, dir_fd=parent)
            else:
                os.unlink(name, dir_fd=parent)
            os.fsync(parent)
        except BaseException as cleanup:  # noqa: BLE001 -- Preserve every cleanup failure, including cancellation.
            failures.append(cleanup)
    if descriptor >= 0:
        try:
            os.close(descriptor)
        except BaseException as cleanup:  # noqa: BLE001 -- No retry of a possibly closed numeric FD.
            failures.append(cleanup)
    if failures:
        if primary is not None:
            failures.insert(0, primary)
        raise BaseExceptionGroup("owned publication cleanup failed", failures) from None


def _publish_directory(parent: int, name: str, uid: int) -> None:
    """Publish an already-finalized owned directory, never a half-chowned target."""
    temporary = "." + name + "-" + os.urandom(16).hex()
    os.mkdir(temporary, MODE_DIRECTORY, dir_fd=parent)
    descriptor = -1
    identity: os.stat_result | None = None
    published = False
    primary: BaseException | None = None
    try:
        identity = os.stat(temporary, dir_fd=parent, follow_symlinks=False)
        descriptor = os.open(
            temporary,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
        held = os.fstat(descriptor)
        if (held.st_dev, held.st_ino) != (identity.st_dev, identity.st_ino):
            raise ImportControlError("import directory creation changed")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
        os.fchown(descriptor, uid, uid)
        os.fchmod(descriptor, MODE_DIRECTORY)
        os.fsync(descriptor)
        try:
            _rename_owned_entry(parent, temporary, name)
        except FileExistsError:
            pass
        else:
            published = True
            os.fsync(parent)
    except BaseException as failure:
        primary = failure
        raise
    finally:
        _retire_temporary(
            parent,
            temporary,
            identity,
            descriptor,
            published=published,
            directory=True,
            primary=primary,
        )


def _child_directory(parent: int, name: str, uid: int) -> int:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        _publish_directory(parent, name, uid)
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (uid, uid)
            or stat.S_IMODE(info.st_mode) != MODE_DIRECTORY
            or snapshot(info) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
        ):
            raise ImportControlError("import directory refused")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
    except BaseException:
        _close_owned([fd])
        raise
    return fd


def _release_directory(parent: int) -> int:
    try:
        os.stat("releases", dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        _publish_directory(parent, "releases", ROOT_UID)
    descriptor = os.open(
        "releases", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
            or stat.S_IMODE(info.st_mode) not in {MODE_DIRECTORY, 0o711}
            or snapshot(info) != snapshot(os.stat("releases", dir_fd=parent, follow_symlinks=False))
        ):
            raise InitControlError("init release directory refused")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
    except BaseException:
        _close_owned([descriptor])
        raise
    return descriptor


def _regular(parent: int, name: str, uid: int, mode: int, *, single: bool) -> int:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (uid, uid)
            or stat.S_IMODE(info.st_mode) != mode
            or (single and info.st_nlink != 1)
            or snapshot(info) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
        ):
            raise ImportControlError("import file refused")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
    except BaseException:
        _close_owned([fd])
        raise
    return fd


def _read(fd: int, limit: int) -> bytes:
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode) or not 0 <= before.st_size <= limit:
        raise ImportControlError("import file refused")
    data = bytearray()
    while len(data) <= limit:
        piece = os.pread(fd, min(65536, limit + 1 - len(data)), len(data))
        if not piece:
            break
        data.extend(piece)
    if len(data) != before.st_size or snapshot(before) != snapshot(os.fstat(fd)):
        raise ImportControlError("import file changed")
    return bytes(data)


def _record(parent: int, name: str, value: Mapping[str, object]) -> bytes:
    raw = canonical(dict(value))
    if len(raw) > FRAME_LIMIT:
        raise ImportControlError("import metadata oversized")
    return _immutable(parent, name, raw)


def _immutable(parent: int, name: str, raw: bytes) -> bytes:
    """Publish exact bytes once as a single-link root 0400 file; an existing one must equal."""
    if type(raw) is not bytes or not 0 < len(raw) <= FRAME_LIMIT:
        raise ImportControlError("import metadata oversized")
    try:
        old = _regular(parent, name, ROOT_UID, MODE_RECORD, single=True)
    except FileNotFoundError:
        pass
    else:
        try:
            if _read(old, FRAME_LIMIT) != raw:
                raise ImportControlError("import immutable metadata differs")
            return raw
        finally:
            _close_owned([old])
    temporary = "." + os.urandom(16).hex() + ".tmp"
    fd = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        MODE_RECORD,
        dir_fd=parent,
    )
    identity: os.stat_result | None = None
    published = False
    primary: BaseException | None = None
    try:
        identity = os.fstat(fd)
        offset = 0
        while offset < len(raw):
            count = os.write(fd, raw[offset:])
            if count <= 0:
                raise ImportControlError("import metadata write failed")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
            offset += count
        os.fsync(fd)
        _rename_owned_entry(parent, temporary, name)
        published = True
        os.fsync(parent)
        held = os.fstat(fd)
        if snapshot(held) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)):
            raise ImportControlError("import metadata publication changed")  # noqa: TRY301 -- Preserve this validation failure while retiring its owned resources.
    except BaseException as failure:
        primary = failure
        raise
    finally:
        _retire_temporary(
            parent, temporary, identity, fd, published=published, directory=False, primary=primary
        )
    return raw


def _native_proc(fd: int) -> None:
    # Linux statfs has a leading native long f_type. Oversized native storage
    # retains the entire platform structure without assuming its tail layout.
    storage = (ctypes.c_long * 32)()
    library = ctypes.CDLL(None, use_errno=True)
    library.fstatfs.argtypes = [ctypes.c_int, ctypes.c_void_p]
    library.fstatfs.restype = ctypes.c_int
    if library.fstatfs(fd, ctypes.byref(storage)) != 0 or storage[0] != _PROC_MAGIC:
        raise ImportControlError("import native procfs unavailable")


def _process_bytes(directory: int, name: str) -> bytes:
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        _native_proc(descriptor)
        data = os.read(descriptor, FRAME_LIMIT + 1)
        if len(data) > FRAME_LIMIT:
            raise ImportControlError("import native process oversized")
        return data
    finally:
        os.close(descriptor)


def _process_namespace(data: bytes, pid: int) -> None:
    # Same exact native namespace relation as supervisor._proc_namespace.
    required = {b"Pid", b"Tgid", b"NSpid", b"NStgid"}
    values: dict[bytes, bytes] = {}
    for line in data.splitlines():
        key, separator, value = line.partition(b":")
        if key in required:
            if not separator or key in values:
                raise ImportControlError("import process namespace ambiguous")
            values[key] = value.strip()
    if values != dict.fromkeys(required, str(pid).encode("ascii")):
        raise ImportControlError("import process namespace differs")


def _process_generation(data: bytes, pid: int) -> tuple[int, int, int, int]:
    if not data.startswith(str(pid).encode("ascii") + b" (") or b") " not in data:
        raise ImportControlError("import native process refused")
    parts = data.rsplit(b") ", 1)[1].split()
    if len(parts) < _PROC_STAT_FIELDS or parts[0] in (b"Z", b"X"):
        raise ImportControlError("import native process refused")
    selected = (parts[1], parts[2], parts[3], parts[19])
    if any(not field.isdigit() for field in selected):
        raise ImportControlError("import native process refused")
    parent, group, session, birth = (int(field) for field in selected)
    if birth <= 0:
        raise ImportControlError("import native process refused")
    return parent, group, session, birth


_KERNEL_PUBLIC_MODE = 0o444


def _kernel_proc_identity(info: os.stat_result) -> tuple[int, ...]:
    """Stable native kernel metadata, distinct from local process/file custody."""
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _kernel_proc_directory(descriptor: int) -> tuple[int, ...]:
    _native_proc(descriptor)
    info = os.fstat(descriptor)
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
        raise ImportControlError("import kernel proc directory refused")
    return _kernel_proc_identity(info)


def _boot_identity(root: int) -> str:  # noqa: C901, PLR0912 -- One fixed native capture and shared descriptor retirement.
    owned: list[int] = []
    directories: list[tuple[int, int, str, tuple[int, ...]]] = []
    parent = root
    try:
        proc_identity = _kernel_proc_directory(root)
        if proc_identity != _kernel_proc_identity(Path("/proc").lstat()):
            raise ImportControlError("import native proc changed")
        for component in ("sys", "kernel", "random"):
            descriptor = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent,
            )
            owned.append(descriptor)
            identity = _kernel_proc_directory(descriptor)
            named = os.stat(component, dir_fd=parent, follow_symlinks=False)
            if identity != _kernel_proc_identity(named):
                raise ImportControlError("import boot ancestry changed")
            directories.append((descriptor, parent, component, identity))
            parent = descriptor
        boot = os.open(
            "boot_id",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=parent,
        )
        owned.append(boot)
        _native_proc(boot)
        info = os.fstat(boot)
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != _KERNEL_PUBLIC_MODE
            or info.st_nlink != 1
        ):
            raise ImportControlError("import boot file refused")
        before = snapshot(info)
        data = os.read(boot, 129)
        if before != snapshot(os.fstat(boot)) or before != snapshot(
            os.stat("boot_id", dir_fd=parent, follow_symlinks=False)
        ):
            raise ImportControlError("import boot file changed")
        if re.fullmatch(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\n", data) is None:
            raise ImportControlError("import boot identity refused")
        for descriptor, ancestor, name, identity in directories:
            if identity != _kernel_proc_directory(descriptor) or identity != _kernel_proc_identity(
                os.stat(name, dir_fd=ancestor, follow_symlinks=False)
            ):
                raise ImportControlError("import boot ancestry changed")
        if proc_identity != _kernel_proc_directory(root) or proc_identity != _kernel_proc_identity(
            Path("/proc").lstat()
        ):
            raise ImportControlError("import native proc changed")
        return data[:-1].decode("ascii")
    finally:
        failed = False
        for descriptor in reversed(owned):
            try:
                os.close(descriptor)
            except OSError:
                failed = True
        if failed:
            raise ImportControlError("import native proc cleanup unconfirmed")


def _stamp(pid: int, uid: int) -> dict[str, object]:
    if type(pid) is not int or pid <= 0:
        raise ImportControlError("import native process refused")
    root = process = -1
    try:
        root = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        proc_identity = _kernel_proc_directory(root)
        if proc_identity != _kernel_proc_identity(Path("/proc").lstat()):
            raise ImportControlError("import native proc changed")
        own = os.open(
            str(os.getpid()),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=root,
        )
        try:
            _native_proc(own)
            if os.fstat(own).st_uid != ROOT_UID:
                raise ImportControlError("import own process refused")
            _process_namespace(_process_bytes(own, "status"), os.getpid())
        finally:
            os.close(own)
        process = os.open(
            str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root
        )
        _native_proc(process)
        identity = os.fstat(process)
        if identity.st_uid != uid:
            raise ImportControlError("import native process owner refused")
        _process_namespace(_process_bytes(process, "status"), pid)
        first = _process_bytes(process, "stat")
        generation = _process_generation(first, pid)
        boot = _boot_identity(root)
        namespace = Path("/proc/self/ns/pid").readlink().as_posix()
        if (
            re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", boot) is None
            or re.fullmatch(r"pid:\[[0-9]+\]", namespace) is None
            or _process_generation(_process_bytes(process, "stat"), pid) != generation
        ):
            raise ImportControlError("import native process changed")
        _process_namespace(_process_bytes(process, "status"), pid)
        named = os.stat(str(pid), dir_fd=root, follow_symlinks=False)
        after = os.fstat(process)
        if (identity.st_dev, identity.st_ino, identity.st_uid) != (
            named.st_dev,
            named.st_ino,
            named.st_uid,
        ) or (identity.st_dev, identity.st_ino, identity.st_uid) != (
            after.st_dev,
            after.st_ino,
            after.st_uid,
        ):
            raise ImportControlError("import native process changed")
        if proc_identity != _kernel_proc_directory(root) or proc_identity != _kernel_proc_identity(
            Path("/proc").lstat()
        ):
            raise ImportControlError("import native proc changed")
        return {"pid": pid, "start_ticks": generation[3], "boot_id": boot, "namespace": namespace}
    finally:
        try:
            if process >= 0:
                os.close(process)
        finally:
            if root >= 0:
                os.close(root)


def _peer(channel: socket.socket, role: Mapping[str, object]) -> dict[str, object]:
    pid, uid, gid = struct.unpack(
        "3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    )
    if pid <= 0 or (uid, gid) != (SBOX_UID, SBOX_UID):
        raise ImportControlError("import native daemon refused")
    stamp = _stamp(pid, SBOX_UID)
    with Path(f"/proc/{pid}/stat").open("rb") as stream:
        data = stream.read(FRAME_LIMIT + 1)
    if len(data) > FRAME_LIMIT or _process_generation(data, pid)[0] != role["pid"]:
        raise ImportControlError("import daemon owner differs")
    if (
        stamp["namespace"] != Path("/proc/self/ns/pid").readlink().as_posix()
        or _stamp(pid, SBOX_UID) != stamp
    ):
        raise ImportControlError("import daemon namespace differs")
    return stamp


def _identity_data(value: object) -> bool:
    return (
        type(value) is list
        and len(value) == _IDENTITY_FIELDS
        and all(type(number) is int and number >= 0 for number in value)
    )


def _source_identity_data(value: object, size: int, *, single: bool) -> bool:
    if type(value) is not list or not _identity_data(value):
        return False
    return (
        stat.S_ISREG(value[2])
        and stat.S_IMODE(value[2]) == MODE_FILE
        and value[3] == LEGACY_UID
        and value[4] == LEGACY_UID
        and value[5] >= 1
        and (not single or value[5] == 1)
        and value[6] == size
    )


def _process_data(value: object) -> bool:
    if type(value) is not dict or set(value) != {"pid", "start_ticks", "boot_id", "namespace"}:
        return False
    return (
        type(value["pid"]) is int
        and value["pid"] > 0
        and type(value["start_ticks"]) is int
        and value["start_ticks"] > 0
        and type(value["boot_id"]) is str
        and re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", value["boot_id"])
        is not None
        and type(value["namespace"]) is str
        and re.fullmatch(r"pid:\[[0-9]+\]", value["namespace"]) is not None
    )


def _original_intent(raw: bytes, import_id: str, digest: str, size: int) -> dict[str, object]:
    value = parse(raw)
    fields = {
        "format",
        "import_id",
        "source",
        "target",
        "cipher_sha256",
        "cipher_size",
        "mounts",
        "primary",
        "lock",
        "root",
        "daemon",
    }
    if (
        set(value) != fields
        or value["format"] != _INTENT
        or value["import_id"] != import_id
        or value["source"] != str(SOURCE)
        or value["target"] != str(TARGET)
        or value["cipher_sha256"] != digest
        or type(value["cipher_size"]) is not int
        or value["cipher_size"] != size
        or not _source_identity_data(value["primary"], size, single=False)
        or not _source_identity_data(value["lock"], 0, single=True)
        or not _process_data(value["root"])
        or not _process_data(value["daemon"])
        or type(value["mounts"]) is not dict
        or set(value["mounts"]) != {str(MOUNT), str(SOURCE)}
    ):
        raise ImportControlError("import original identity differs")
    root_record, daemon_record = value["root"], value["daemon"]
    if type(root_record) is not dict or type(daemon_record) is not dict:
        raise ImportControlError("import original process shape refused")
    if (
        root_record["boot_id"] != daemon_record["boot_id"]
        or root_record["namespace"] != daemon_record["namespace"]
    ):
        raise ImportControlError("import original process domain differs")
    for row in value["mounts"].values():
        if (
            type(row) is not list
            or len(row) != _MOUNT_IDENTITY_FIELDS
            or any(type(item) is not str for item in row)
        ):
            raise ImportControlError("import original mount identity refused")
    return value


def _reply_piece(channel: socket.socket, size: int) -> bytes:
    """Reply data never carries descriptor custody; close every received FD."""
    width = array.array("i").itemsize
    data, controls, flags, _ = channel.recvmsg(
        size, socket.CMSG_SPACE(3 * width), socket.MSG_CMSG_CLOEXEC
    )
    received: list[int] = []
    try:
        for level, kind, raw in controls:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                items = array.array("i")
                items.frombytes(raw[: len(raw) - len(raw) % width])
                received.extend(items)
        if controls or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
            raise ImportControlError("import reply ancillary refused")
        return data
    finally:
        close_failed = False
        for descriptor in set(received):
            try:
                os.close(descriptor)
            except OSError:
                close_failed = True
        if close_failed:
            raise ImportControlError("import reply custody unconfirmed")


class _ReplyReader:
    """One captured reply-frame deadline across prefix, body and mandatory EOF."""

    def __init__(self, channel: socket.socket, clock: Clock, first_byte_ns: int) -> None:
        self._channel = channel
        self._clock = clock
        self._previous = first_byte_ns
        self._deadline = first_byte_ns + FRAME_NS

    def _remaining(self) -> int:
        now = _now(self._clock, self._previous)
        if now >= self._deadline:
            raise ImportControlError("import reply deadline")
        self._previous = now
        return self._deadline - now

    def _finished(self) -> None:
        now = _now(self._clock, self._previous)
        if now >= self._deadline:
            raise ImportControlError("import reply deadline")
        self._previous = now

    def exact(self, size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            self._channel.settimeout(self._remaining() / 1_000_000_000)
            chunk = _reply_piece(self._channel, size - len(data))
            self._finished()
            if not chunk:
                raise ImportControlError("import reply incomplete")
            data.extend(chunk)
        return bytes(data)

    def eof(self) -> None:
        self._channel.settimeout(self._remaining() / 1_000_000_000)
        if _reply_piece(self._channel, 1):
            raise ImportControlError("import trailing bytes")
        self._finished()


def _exchange(
    channel: socket.socket,
    payload: Mapping[str, object],
    descriptors: tuple[int, int, int],
    clock: Clock,
    verb: str = "vault.import_legacy",
) -> dict[str, object]:
    if verb not in {"vault.import_legacy", "init"}:
        raise ImportControlError("root exchange verb refused")
    body = canonical({"v": 1, "verb": verb, "payload": dict(payload)})[:-1]
    frame = len(body).to_bytes(4, "big") + body
    before = _now(clock)
    deadline = before + FRAME_NS
    channel.settimeout(FRAME_NS / 1_000_000_000)
    count = channel.sendmsg(
        [frame], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", descriptors))]
    )
    while count < len(frame):
        now = _now(clock, before)
        if now >= deadline:
            raise ImportControlError("import frame deadline")
        before = now
        channel.settimeout((deadline - now) / 1_000_000_000)
        sent = channel.send(frame[count:])
        if sent <= 0:
            raise ImportControlError("import frame incomplete")
        count += sent
    if _now(clock, before) >= deadline:
        raise ImportControlError("import frame deadline")
    channel.settimeout(IDLE_SECONDS)
    first = _reply_piece(channel, 1)
    if not first:
        raise ImportControlError("import outcome unknown")
    previous = _now(clock)
    reader = _ReplyReader(channel, clock, previous)
    size = int.from_bytes(first + reader.exact(3), "big")
    if not 0 < size <= FRAME_LIMIT:
        raise ImportControlError("import reply refused")
    value = parse(reader.exact(size) + b"\n")
    if (
        set(value) != {"v", "verb", "payload"}
        or type(value["v"]) is not int
        or value["v"] != 1
        or value["verb"] != verb
        or type(value["payload"]) is not dict
    ):
        raise ImportControlError("import reply refused")
    reader.eof()
    return value["payload"]


def _source_unchanged(
    directory: int, primary: int, lock: int, primary_before: list[int], lock_before: list[int]
) -> None:
    if (
        snapshot(os.fstat(primary)) != primary_before
        or snapshot(os.fstat(lock)) != lock_before
        or snapshot(os.stat("vault.tv1", dir_fd=directory, follow_symlinks=False)) != primary_before
        or snapshot(os.stat("vault.lock", dir_fd=directory, follow_symlinks=False)) != lock_before
    ):
        raise ImportControlError("import source custody changed")


def _prepare_source(
    clock: Clock, descriptors: list[int]
) -> tuple[int, int, int, list[int], list[int], bytes, str]:
    """Hold the actual readonly primary and original cooperative source flock."""
    source_dir = _directory(SOURCE, LEGACY_UID, MODE_DIRECTORY)
    descriptors.append(source_dir)
    primary = _regular(source_dir, "vault.tv1", LEGACY_UID, MODE_FILE, single=True)
    descriptors.append(primary)
    lock = _regular(source_dir, "vault.lock", LEGACY_UID, MODE_FILE, single=True)
    descriptors.append(lock)
    if os.fstat(lock).st_size or not os.fstatvfs(primary).f_flag & os.ST_RDONLY:
        raise ImportControlError("import readonly source refused")
    _flock(lock, fcntl.LOCK_SH, clock)
    primary_before, lock_before = snapshot(os.fstat(primary)), snapshot(os.fstat(lock))
    image = _read(primary, LIMIT)
    if not image:
        raise ImportControlError("import source empty")
    cipher_sha = hashlib.sha256(image).hexdigest()
    return source_dir, primary, lock, primary_before, lock_before, image, cipher_sha


def _prepare_control(clock: Clock, descriptors: list[int]) -> tuple[int, int, str]:
    """Own protected metadata before selecting the immutable import identity."""
    mounted = _directory(MOUNT, ROOT_UID, 0o755)
    descriptors.append(mounted)
    state = _child_directory(mounted, "state", SBOX_UID)
    descriptors.append(state)
    root_control = _child_directory(mounted, "root-control", ROOT_UID)
    descriptors.append(root_control)
    store = _child_directory(root_control, "import-legacy", ROOT_UID)
    descriptors.append(store)
    control_lock = os.open(
        "control.lock",
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        MODE_FILE,
        dir_fd=store,
    )
    descriptors.append(control_lock)
    info = os.fstat(control_lock)
    if (
        snapshot(info) != snapshot(os.stat("control.lock", dir_fd=store, follow_symlinks=False))
        or not stat.S_ISREG(info.st_mode)
        or (
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            stat.S_IMODE(info.st_mode),
        )
        != (0, 0, 1, 0, MODE_FILE)
    ):
        raise ImportControlError("import control lock refused")
    _flock(control_lock, fcntl.LOCK_EX, clock)
    try:
        index = _regular(store, "current.json", ROOT_UID, MODE_RECORD, single=True)
    except FileNotFoundError:
        import_id = os.urandom(16).hex()
        _record(
            store,
            "current.json",
            {"format": "trader.sbox.vault-import-current.v1", "import_id": import_id},
        )
    else:
        descriptors.append(index)
        current = parse(_read(index, FRAME_LIMIT))
        if (
            set(current) != {"format", "import_id"}
            or current["format"] != "trader.sbox.vault-import-current.v1"
            or type(current["import_id"]) is not str
            or _HEX32.fullmatch(current["import_id"]) is None
        ):
            raise ImportControlError("import current refused")
        import_id = current["import_id"]
    operation = _child_directory(store, import_id, ROOT_UID)
    descriptors.append(operation)
    return state, operation, import_id


def _prepare_attempt(
    operation: int,
    descriptors: list[int],
    *,
    import_id: str,
    cipher_identity: tuple[str, int],
    mounts: dict[str, object],
    source_identities: tuple[list[int], list[int]],
    process_identities: tuple[dict[str, object], dict[str, object]],
) -> tuple[int, str, str]:
    """Persist original intent and this actual native generation before sending FDs."""
    cipher_sha, cipher_size = cipher_identity
    primary_before, lock_before = source_identities
    root, daemon = process_identities
    try:
        old = _regular(operation, "intent.json", ROOT_UID, MODE_RECORD, single=True)
    except FileNotFoundError:
        intent = {
            "format": _INTENT,
            "import_id": import_id,
            "source": str(SOURCE),
            "target": str(TARGET),
            "cipher_sha256": cipher_sha,
            "cipher_size": cipher_size,
            "mounts": mounts,
            "primary": primary_before,
            "lock": lock_before,
            "root": root,
            "daemon": daemon,
        }
        raw_intent = _record(operation, "intent.json", intent)
    else:
        descriptors.append(old)
        raw_intent = _read(old, FRAME_LIMIT)
        intent = _original_intent(raw_intent, import_id, cipher_sha, cipher_size)
    intent_hash = hashlib.sha256(raw_intent).hexdigest()
    attempt = {
        "format": _ATTEMPT,
        "import_id": import_id,
        "intent_sha256": intent_hash,
        "source": str(SOURCE),
        "target": str(TARGET),
        "cipher_sha256": cipher_sha,
        "cipher_size": cipher_size,
        "primary": primary_before,
        "lock": lock_before,
        "root": root,
        "daemon": daemon,
    }
    attempt_id = hashlib.sha256(canonical(attempt)).hexdigest()[:32]
    attempt["attempt_id"] = attempt_id
    _record(operation, attempt_id + ".attempt.json", attempt)
    proof = _regular(operation, attempt_id + ".attempt.json", ROOT_UID, MODE_RECORD, single=True)
    descriptors.append(proof)
    return proof, attempt_id, intent_hash


def _close_owned(descriptors: list[int]) -> None:
    """Attempt each invocation-owned descriptor once; no foreign lease is closed."""
    original = sys.exception()
    failures: list[BaseException] = []
    for fd in reversed(descriptors):
        try:
            os.close(fd)
        except BaseException as cleanup:  # noqa: BLE001 -- Retire every owned descriptor, then raise all failures.
            failures.append(cleanup)
    if failures:
        if original is not None:
            failures.insert(0, original)
        raise BaseExceptionGroup("owned descriptor cleanup unconfirmed", failures) from None


def _record_unknown(operation: int | None, attempt_id: str | None, intent_hash: str | None) -> None:
    """Best-effort uncertainty evidence never changes the unconfirmed exit."""
    if operation is not None and attempt_id is not None and intent_hash is not None:
        with suppress(OSError, ValueError):
            _record(
                operation,
                attempt_id + ".unknown.json",
                {
                    "format": _RESULT,
                    "status": "UNKNOWN",
                    "attempt_id": attempt_id,
                    "intent_sha256": intent_hash,
                },
            )


def run(
    arguments: Sequence[str], *, clock: Clock, live_role: Callable[[], Mapping[str, object]]
) -> int:
    """Closed explicit Root wrapper; all FDs and transport belong to this invocation."""
    if (
        sys.platform != "linux"
        or os.getresuid() != (0, 0, 0)
        or os.getresgid() != (0, 0, 0)
        or tuple(arguments) != ("import-legacy", str(SOURCE))
    ):
        raise ImportControlError("import operator refused")
    mounts = _mounts()  # Before any source/target/Root metadata IO.
    role = live_role()
    descriptors: list[int] = []
    operation = None
    attempt_id = None
    intent_hash = None
    try:
        source_dir, primary, lock, primary_before, lock_before, image, cipher_sha = _prepare_source(
            clock, descriptors
        )
        state, operation, import_id = _prepare_control(clock, descriptors)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
            channel.settimeout(IDLE_SECONDS)
            channel.connect(ADDRESS)
            daemon = _peer(channel, role)
            root = _stamp(os.getpid(), ROOT_UID)
            if root["namespace"] != daemon["namespace"]:
                raise ImportControlError("import namespace differs")
            proof, attempt_id, intent_hash = _prepare_attempt(
                operation,
                descriptors,
                import_id=import_id,
                cipher_identity=(cipher_sha, len(image)),
                mounts=mounts,
                source_identities=(primary_before, lock_before),
                process_identities=(root, daemon),
            )
            answer = _exchange(
                channel,
                {
                    "format": "sbox.vault.import-legacy.v1",
                    "source": str(SOURCE),
                    "import_id": import_id,
                },
                (primary, lock, proof),
                clock,
            )
            if _peer(channel, live_role()) != daemon:
                raise ImportControlError("import daemon generation changed")
        if answer.get("status") == "REFUSED_DIFFERENT":
            if (
                set(answer) != {"format", "import_id", "attempt_id", "intent_sha256", "status"}
                or answer["format"] != "sbox.vault.import-legacy.result.v1"
                or answer["import_id"] != import_id
                or answer["attempt_id"] != attempt_id
                or answer["intent_sha256"] != intent_hash
            ):
                raise ImportControlError("import refusal correlation differs")
            _source_unchanged(source_dir, primary, lock, primary_before, lock_before)
            if _mounts() != mounts:
                raise ImportControlError("import custody changed")
            live_role()
            _record(
                operation,
                attempt_id + ".refused.json",
                {
                    "format": _RESULT,
                    "status": "REFUSED_DIFFERENT",
                    "attempt_id": attempt_id,
                    "intent_sha256": intent_hash,
                    "control_cleanup": "NOT_ASSERTED",
                },
            )
            return 78
        fields = {
            "format",
            "import_id",
            "attempt_id",
            "intent_sha256",
            "status",
            "generation",
            "entry_count",
            "cipher_sha256",
            "target",
        }
        if (
            set(answer) != fields
            or answer["format"] != "sbox.vault.import-legacy.result.v1"
            or answer["import_id"] != import_id
            or answer["attempt_id"] != attempt_id
            or answer["intent_sha256"] != intent_hash
            or answer["status"] not in ("IMPORTED", "IDENTICAL")
            or type(answer["generation"]) is not int
            or answer["generation"] < 0
            or type(answer["entry_count"]) is not int
            or answer["entry_count"] < 0
            or answer["cipher_sha256"] != cipher_sha
            or not _identity_data(answer["target"])
        ):
            raise ImportControlError("import result refused")
        target = _regular(state, "vault.tv1", SBOX_UID, MODE_FILE, single=False)
        descriptors.append(target)
        if _read(target, LIMIT) != image or snapshot(os.fstat(target)) != answer["target"]:
            raise ImportControlError("import target attestation differs")
        _source_unchanged(source_dir, primary, lock, primary_before, lock_before)
        if _mounts() != mounts or _stamp(os.getpid(), ROOT_UID) != root:
            raise ImportControlError("import custody changed")
        live_role()
        _record(
            operation,
            attempt_id + ".result.json",
            {
                "format": _RESULT,
                "status": "COMMITTED",
                "control_cleanup": "NOT_ASSERTED",
                "attempt_id": attempt_id,
                "intent_sha256": intent_hash,
                "answer": answer,
            },
        )
        sys.stdout.write("entries: " + str(answer["entry_count"]) + "\n")
    except (OSError, ValueError, RuntimeError):
        _record_unknown(operation, attempt_id, intent_hash)
        raise ImportControlError("legacy import unconfirmed") from None
    finally:
        _close_owned(descriptors)
    return 0


# --- SI9 explicit init (``trader-safebox init``) and the ordinary-start metadata ----------------


class InitControlError(ImportControlError):
    """Fixed init refusal; no key, record bytes, native error or completion claim escapes."""


def _hex(value: object, size: int) -> bool:
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % size, value) is not None  # noqa: UP031 -- Fixed width.


def _compact(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def parse_init_pins(raw: bytes) -> dict[str, tuple[str, str]]:
    """Root's held format 1 pin table; an empty PA-1 table is valid."""
    if type(raw) is not bytes or not 0 < len(raw) <= PINS_LIMIT:
        raise InitControlError("init pins refused")
    try:
        value = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_non_integer, parse_constant=_non_integer
        )
        same = type(value) is dict and _compact(value) == raw
    except (ValueError, TypeError, RecursionError):
        raise InitControlError("init pins refused") from None
    if (
        not same
        or set(value) != {"format", "pins", "seq"}
        or type(value["format"]) is not int
        or value["format"] != 1
        or type(value["seq"]) is not int
        or value["seq"] < 0
        or type(value["pins"]) is not dict
    ):
        raise InitControlError("init pins refused")
    pins: dict[str, tuple[str, str]] = {}
    for peer, row in value["pins"].items():
        if (
            type(row) is not dict
            or set(row) != {"container", "key"}
            or _PA2_PINS.get(peer) != row["container"]
            or not _hex(row["key"], 64)
        ):
            raise InitControlError("init pins refused")
        pins[peer] = (row["container"], row["key"])
    return pins


def parse_init_intent(raw: bytes) -> dict[str, str]:
    """The canonical INIT_INTENT record (one trailing newline, exactly four fields)."""
    if type(raw) is not bytes or not 0 < len(raw) <= INTENT_LIMIT:
        raise InitControlError("init intent refused")
    try:
        value = parse(raw)
    except (ValueError, TypeError, RecursionError):
        raise InitControlError("init intent refused") from None
    if (
        set(value) != {"format", "state_id", "basis_sha256", "pins_sha256"}
        or value["format"] != _INIT_INTENT
        or not _hex(value["state_id"], 32)
        or value["state_id"] == "0" * 32
        or not _hex(value["basis_sha256"], 64)
        or not _hex(value["pins_sha256"], 64)
    ):
        raise InitControlError("init intent refused")
    return {name: str(item) for name, item in value.items()}


def _basis_bytes(raw: object) -> bytes:
    """The authenticated IMAGE source census (format unchanged, at most 64 KiB)."""
    if type(raw) is not bytes or not 0 < len(raw) <= BASIS_LIMIT:
        raise InitControlError("init basis refused")
    try:
        value = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_non_integer, parse_constant=_non_integer
        )
    except (ValueError, TypeError, RecursionError):
        raise InitControlError("init basis refused") from None
    if (
        type(value) is not dict
        or set(value) != {"format", "files", "source_files", "source_bytes"}
        or value["format"] != _BASIS_FORMAT
    ):
        raise InitControlError("init basis refused")
    return raw


def init_answer(
    raw: Mapping[str, object], intent: Mapping[str, str], intent_sha256: str
) -> dict[str, object]:
    """The exact BOUND correlation receipt of this held intent, else a refusal."""
    if (
        type(raw) is not dict
        or set(raw) != _INIT_ANSWER_FIELDS
        or len(_compact(raw)) > INTENT_LIMIT
        or raw["format"] != _INIT_ANSWER
        or raw["result"] != "BOUND"
        or raw["state_id"] != intent["state_id"]
        or raw["intent_sha256"] != intent_sha256
        or raw["pins_sha256"] != intent["pins_sha256"]
        or not _hex(raw["sbox_db_genesis_sha256"], 64)
        or raw["sbox_db_genesis_sha256"] == _ZERO_KEY
        or type(raw["vault_generation"]) is not int
        or raw["vault_generation"] < 1
    ):
        raise InitControlError("init answer refused")
    return dict(raw)


def _existing_directory(parent: int, name: str, uid: int, mode: int) -> int:
    """An already existing private directory; never created here."""
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    info = os.fstat(fd)
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (uid, uid)
        or stat.S_IMODE(info.st_mode) != mode
        or snapshot(info) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
    ):
        os.close(fd)
        raise InitControlError("init directory refused")
    return fd


def _state_mount() -> list[str]:
    """Exactly one read-write /data/sb mount (the import's source mount is not required)."""
    descriptor = os.open(
        "/proc/self/mountinfo", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    try:
        _native_proc(descriptor)
        observed = bytearray()
        while len(observed) <= LIMIT:
            chunk = os.read(descriptor, min(65536, LIMIT + 1 - len(observed)))
            if not chunk:
                break
            observed.extend(chunk)
    finally:
        os.close(descriptor)
    if len(observed) > LIMIT:
        raise InitControlError("init mounts unavailable")
    rows = [
        fields
        for fields in (line.split() for line in bytes(observed).splitlines())
        if len(fields) >= _MOUNT_PREFIX_FIELDS and fields[4] == b"/data/sb"
    ]
    if len(rows) != 1 or b"rw" not in rows[0][5].split(b","):
        raise InitControlError("init private mount unavailable")
    row = rows[0]
    return [
        row[0].decode("ascii"),
        row[2].decode("ascii"),
        row[3].decode("ascii"),
        row[5].decode("ascii"),
    ]


def publish_init_pins() -> None:
    """Publish the fixed PA-1 table once; preserve every different existing table."""
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise InitControlError("init pin publisher refused")
    mount = _state_mount()
    descriptors: list[int] = []
    try:
        mounted = _directory(MOUNT, ROOT_UID, 0o755)
        descriptors.append(mounted)
        trust = _child_directory(mounted, "trust", ROOT_UID)
        descriptors.append(trust)
        raw = _compact({"format": 1, "pins": {}, "seq": 1})
        try:
            os.stat(PINS, dir_fd=trust, follow_symlinks=False)
        except FileNotFoundError:
            releases = _release_directory(mounted)
            descriptors.append(releases)
            for name in (INIT_BASIS, INIT_INTENT, INIT_RESULT):
                try:
                    os.stat(name, dir_fd=releases, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise InitControlError("init pins lost after initialization started") from None
        _immutable(trust, PINS, raw)
        held = _regular(trust, PINS, ROOT_UID, MODE_RECORD, single=True)
        descriptors.append(held)
        if _read(held, PINS_LIMIT) != raw:
            raise InitControlError("init pin publication changed")
        # Complete the same durable publication after an interrupted directory fsync.
        os.fsync(held)
        os.fsync(trust)
        os.fsync(mounted)
        if _state_mount() != mount:
            raise InitControlError("init pin mount changed")
        _held_unchanged([(held, trust, PINS, snapshot(os.fstat(held)))])
    finally:
        _close_owned(descriptors)


def _held_unchanged(held: list[tuple[int, int, str, list[int]]]) -> None:
    for fd, parent, name, before in held:
        if (
            snapshot(os.fstat(fd)) != before
            or snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)) != before
        ):
            raise InitControlError("init held record changed")


def _hold(
    parent: int, name: str, limit: int, descriptors: list[int]
) -> tuple[int, bytes, list[int]]:
    fd = _regular(parent, name, ROOT_UID, MODE_RECORD, single=True)
    descriptors.append(fd)
    raw = _read(fd, limit)
    if not raw:
        raise InitControlError("init record empty")
    return fd, raw, snapshot(os.fstat(fd))


def _hold_init_vault(state: int, descriptors: list[int]) -> bool:
    try:
        vault = _regular(state, "vault.tv1", SBOX_UID, MODE_FILE, single=False)
    except FileNotFoundError:
        with os.scandir(state) as entries:
            has_history = next(entries, None) is not None
        if has_history:
            raise InitControlError("init absent vault has state history") from None
        return True
    descriptors.append(vault)
    if not os.fstat(vault).st_size:
        raise InitControlError("init vault refused")
    return False


def _hold_init_lock(releases: int, clock: Clock, descriptors: list[int]) -> bool:
    try:
        os.stat(INIT_LOCK, dir_fd=releases, follow_symlinks=False)
    except FileNotFoundError:
        lock_existed = False
    else:
        lock_existed = True
    lock = os.open(
        INIT_LOCK,
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        MODE_FILE,
        dir_fd=releases,
    )
    descriptors.append(lock)
    info = os.fstat(lock)
    if (
        snapshot(info) != snapshot(os.stat(INIT_LOCK, dir_fd=releases, follow_symlinks=False))
        or not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid, info.st_nlink, info.st_size, stat.S_IMODE(info.st_mode))
        != (ROOT_UID, ROOT_UID, 1, 0, MODE_FILE)
    ):
        raise InitControlError("init lock refused")
    _flock(lock, fcntl.LOCK_EX, clock)
    return lock_existed


def _require_first_init_records(releases: int, *, lock_existed: bool) -> None:
    if lock_existed:
        raise InitControlError("init absent vault has prior attempt")
    for name in (INIT_BASIS, INIT_INTENT, INIT_RESULT):
        try:
            os.stat(name, dir_fd=releases, follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise InitControlError("init absent vault has prior records")


def _prepare_init(
    basis: bytes, clock: Clock, descriptors: list[int]
) -> tuple[int, int, int, list[tuple[int, int, str, list[int]]], dict[str, str], str, bytes | None]:
    """Hold the first-empty or existing target and the original immutable init records."""
    mounted = _directory(MOUNT, ROOT_UID, 0o755)
    descriptors.append(mounted)
    state = _existing_directory(mounted, "state", SBOX_UID, MODE_DIRECTORY)
    descriptors.append(state)
    vault_missing = _hold_init_vault(state, descriptors)
    releases = _release_directory(mounted)
    descriptors.append(releases)
    trust = _existing_directory(mounted, "trust", ROOT_UID, MODE_DIRECTORY)
    descriptors.append(trust)
    lock_existed = _hold_init_lock(releases, clock, descriptors)
    if vault_missing:
        _require_first_init_records(releases, lock_existed=lock_existed)
    pins_fd, pins, pins_before = _hold(trust, PINS, PINS_LIMIT, descriptors)
    parse_init_pins(pins)  # A missing or malformed record refuses; PA-1's empty table is valid.
    try:
        os.stat(INIT_BASIS, dir_fd=releases, follow_symlinks=False)
    except FileNotFoundError:
        _immutable(releases, INIT_BASIS, _basis_bytes(basis))
    basis_fd, held_basis, basis_before = _hold(releases, INIT_BASIS, BASIS_LIMIT, descriptors)
    _basis_bytes(held_basis)  # The original initial provenance stays, even after image updates.
    expected = {
        "basis_sha256": hashlib.sha256(held_basis).hexdigest(),
        "pins_sha256": hashlib.sha256(pins).hexdigest(),
    }
    try:
        os.stat(INIT_INTENT, dir_fd=releases, follow_symlinks=False)
    except FileNotFoundError:
        state_id = os.urandom(16).hex()
        if state_id == "0" * 32:
            raise InitControlError("init identity refused") from None
        _immutable(
            releases,
            INIT_INTENT,
            canonical({"format": _INIT_INTENT, "state_id": state_id, **expected}),
        )
    intent_fd, raw_intent, intent_before = _hold(releases, INIT_INTENT, INTENT_LIMIT, descriptors)
    intent = parse_init_intent(raw_intent)
    if {name: intent[name] for name in expected} != expected:
        raise InitControlError("init intent differs")  # Changed pins or basis freeze the init.
    try:
        finished_fd, finished, _finished_before = _hold(
            releases, INIT_RESULT, INTENT_LIMIT, descriptors
        )
    except FileNotFoundError:
        finished = None
    else:
        del finished_fd
    held = [
        (intent_fd, releases, INIT_INTENT, intent_before),
        (pins_fd, trust, PINS, pins_before),
        (basis_fd, releases, INIT_BASIS, basis_before),
    ]
    return releases, mounted, state, held, intent, hashlib.sha256(raw_intent).hexdigest(), finished


def run_init(
    arguments: Sequence[str],
    *,
    clock: Clock,
    live_role: Callable[[], Mapping[str, object]],
    basis: bytes,
) -> int:
    """Closed explicit Root init; every FD, the lock and the transport belong to this call.

    ``basis`` is the exact /opt/sbox-bootstrap/source.json bytes the IMAGE launcher has just
    authenticated (full census, ancestry, member hashes); it is written once as INIT_BASIS.
    """
    if (
        sys.platform != "linux"
        or os.getresuid() != (0, 0, 0)
        or os.getresgid() != (0, 0, 0)
        or tuple(arguments) != ("init",)
    ):
        raise InitControlError("init operator refused")
    _basis_bytes(basis)
    mount = _state_mount()  # Before any Root metadata IO.
    role = live_role()
    descriptors: list[int] = []
    try:
        releases, mounted, state, held, intent, intent_hash, finished = _prepare_init(
            basis, clock, descriptors
        )
        if finished is not None:
            # Root finalization already happened: its record must still be the identical
            # receipt of these held records, but the daemon is never re-run (an init exchange is
            # the effectful transaction) and its binding is proven only by the ordinary start's
            # verifier. So this reports Root's exact state, never BOUND, and is no success exit.
            init_answer(parse(finished), intent, intent_hash)
            sys.stdout.write(INIT_FINALIZED_WORD + "\n")
            return INIT_FINALIZED_EXIT
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
            channel.settimeout(IDLE_SECONDS)
            channel.connect(ADDRESS)
            daemon = _peer(channel, role)
            root = _stamp(os.getpid(), ROOT_UID)
            if root["namespace"] != daemon["namespace"]:
                raise InitControlError("init namespace differs")
            raw = _exchange(
                channel,
                {
                    "format": _INIT_REQUEST,
                    "intent_sha256": intent_hash,
                    "state_id": intent["state_id"],
                },
                (held[0][0], held[1][0], held[2][0]),
                clock,
                verb="init",
            )
            if _peer(channel, live_role()) != daemon:
                raise InitControlError("init daemon generation changed")
        answer = init_answer(raw, intent, intent_hash)
        # Root's own rechecks before its durable completion: held records, mount, session, role.
        _held_unchanged(held)
        if _state_mount() != mount or _stamp(os.getpid(), ROOT_UID) != root:
            raise InitControlError("init custody changed")
        live_role()
        held_state = os.fstat(state)
        named_state = os.stat("state", dir_fd=mounted, follow_symlinks=False)
        if snapshot(held_state) != snapshot(named_state):
            raise InitControlError("init state directory changed")
        try:
            vault = _regular(state, "vault.tv1", SBOX_UID, MODE_FILE, single=False)
        except FileNotFoundError:
            raise InitControlError("init vault completion refused") from None
        descriptors.append(vault)
        if not os.fstat(vault).st_size:
            raise InitControlError("init vault completion refused")
        _record(releases, INIT_RESULT, answer)
        sys.stdout.write("BOUND\n")
    except (OSError, ValueError, RuntimeError):
        raise InitControlError("sbox init unconfirmed") from None
    finally:
        _close_owned(descriptors)
    return 0


def open_init_metadata() -> tuple[int, int, int] | None:
    """Ordinary start: the Root-finalized INIT_INTENT, pins.json and INIT_BASIS, read-only.

    None when no init was finalized (the no-binding IMAGE start). Records that disagree with
    Root's INIT_RESULT are a refusal (the caller keeps the existing maintenance start). The
    returned descriptors belong to the caller, who hands them to the child as 4/5/6.
    """
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise InitControlError("init metadata operator refused")
    descriptors: list[int] = []
    returned: tuple[int, int, int] | None = None
    try:
        try:
            mounted = _directory(MOUNT, ROOT_UID, 0o755)
            descriptors.append(mounted)
            releases = _release_directory(mounted)
            descriptors.append(releases)
            _result_fd, finished, _ = _hold(releases, INIT_RESULT, INTENT_LIMIT, descriptors)
        except FileNotFoundError:
            return None
        intent_fd, raw_intent, _ = _hold(releases, INIT_INTENT, INTENT_LIMIT, descriptors)
        intent = parse_init_intent(raw_intent)
        basis_fd, basis, _ = _hold(releases, INIT_BASIS, BASIS_LIMIT, descriptors)
        trust = _existing_directory(mounted, "trust", ROOT_UID, MODE_DIRECTORY)
        descriptors.append(trust)
        pins_fd, pins, _ = _hold(trust, PINS, PINS_LIMIT, descriptors)
        parse_init_pins(pins)
        init_answer(parse(finished), intent, hashlib.sha256(raw_intent).hexdigest())
        if (
            hashlib.sha256(pins).hexdigest() != intent["pins_sha256"]
            or hashlib.sha256(_basis_bytes(basis)).hexdigest() != intent["basis_sha256"]
        ):
            raise InitControlError("init metadata differs")
        returned = (intent_fd, pins_fd, basis_fd)
    except (OSError, ValueError, RuntimeError):
        raise InitControlError("init metadata refused") from None
    finally:
        _close_owned([fd for fd in descriptors if returned is None or fd not in returned])
    return returned


class PairControlError(ValueError):
    """A fixed Root pairing client refusal; never a raw frame or private value."""


def _pair_arguments(arguments: Sequence[str]) -> tuple[str, str | None]:
    words = tuple(arguments)
    if any(type(word) is not str for word in words):
        raise PairControlError("pair arguments refused")
    if words == ("pair", "list"):
        return "pair.list", None
    if (
        len(words) == _PAIR_DECISION_WORDS
        and words[0] == "pair"
        and words[1] in {"approve", "reject"}
        and _PAIR_DISPLAY.fullmatch(words[2]) is not None
    ):
        return "pair." + words[1], words[2]
    raise PairControlError("pair arguments refused")


def _pair_public_row(row: Mapping[str, object]) -> dict[str, object]:
    display_id, source, device = row.get("display_id"), row.get("source"), row.get("device")
    if (
        type(display_id) is not str
        or _PAIR_DISPLAY.fullmatch(display_id) is None
        or type(source) is not str
        or source not in _PAIR_SOURCES
        or type(device) is not str
        or not 0 < len(device) <= _PAIR_DEVICE_MAX
        or not device.isascii()
        or not device.isprintable()
    ):
        raise PairControlError("pair public reply refused")
    return {"display_id": display_id, "source": source, "device": device}


def _pair_rows(payload: Mapping[str, object]) -> tuple[dict[str, object], ...]:
    if type(payload) is not dict or set(payload) != {"pending"}:
        raise PairControlError("pair list refused")
    pending = payload["pending"]
    if type(pending) is not list or len(pending) > _PAIR_PENDING_MAX:
        raise PairControlError("pair list refused")
    result: list[dict[str, object]] = []
    codes: set[str] = set()
    references: set[str] = set()
    for row in pending:
        if type(row) is not dict or set(row) != {
            "display_id",
            "source",
            "device",
            "age_s",
            "expected_ref",
        }:
            raise PairControlError("pair list fields refused")
        public = _pair_public_row(row)
        age, reference, code = row["age_s"], row["expected_ref"], row["display_id"]
        if (
            type(age) is not int
            or age < 0
            or type(reference) is not str
            or _PAIR_REFERENCE.fullmatch(reference) is None
            or type(code) is not str
            or code in codes
            or reference in references
        ):
            raise PairControlError("pair list identity refused")
        codes.add(code)
        references.add(reference)
        result.append({**public, "age_s": age, "expected_ref": reference})
    return tuple(result)


def _pair_decision(
    payload: Mapping[str, object], verb: str, preview: Mapping[str, object]
) -> dict[str, object]:
    if (
        type(payload) is not dict
        or type(verb) is not str
        or verb not in {"pair.approve", "pair.reject"}
    ):
        raise PairControlError("pair decision refused")
    if set(payload) == {"refused"}:
        if type(payload["refused"]) is not str or payload["refused"] not in {"UNKNOWN", "ARGS"}:
            raise PairControlError("pair refusal refused")
        return dict(payload)
    if set(payload) != {"decision", "display_id", "source", "device"}:
        raise PairControlError("pair decision fields refused")
    public = _pair_public_row(payload)
    expected = "APPROVED" if verb == "pair.approve" else "REJECTED"
    if (
        type(payload["decision"]) is not str
        or payload["decision"] != expected
        or any(public[name] != preview[name] for name in public)
    ):
        raise PairControlError("pair decision identity refused")
    return {"decision": expected, **public}


def _pair_exchange(
    channel: socket.socket, payload: Mapping[str, object], clock: Clock, verb: str
) -> dict[str, object]:
    """One plain Root frame: no descriptor transfer, retry or EOF wait on the persistent server."""
    if (
        type(payload) is not dict
        or type(verb) is not str
        or verb not in {"pair.list", "pair.approve", "pair.reject"}
    ):
        raise PairControlError("pair exchange refused")
    if (verb == "pair.list" and payload) or (
        verb != "pair.list"
        and (
            set(payload) != {"display_id", "expected_ref"}
            or type(payload["display_id"]) is not str
            or _PAIR_DISPLAY.fullmatch(payload["display_id"]) is None
            or type(payload["expected_ref"]) is not str
            or _PAIR_REFERENCE.fullmatch(payload["expected_ref"]) is None
        )
    ):
        raise PairControlError("pair decision arguments refused")
    body = canonical({"v": 1, "verb": verb, "payload": payload})[:-1]
    if not 0 < len(body) <= FRAME_LIMIT:
        raise PairControlError("pair frame refused")
    frame = len(body).to_bytes(4, "big") + body
    previous = _now(clock)
    deadline = previous + FRAME_NS
    sent = 0
    while sent < len(frame):
        now = _now(clock, previous)
        if now >= deadline:
            raise PairControlError("pair frame deadline")
        previous = now
        channel.settimeout((deadline - now) / 1_000_000_000)
        count = channel.send(frame[sent:])
        if count <= 0:
            raise PairControlError("pair frame incomplete")
        sent += count
    if _now(clock, previous) >= deadline:
        raise PairControlError("pair frame deadline")
    channel.settimeout(IDLE_SECONDS)
    first = _reply_piece(channel, 1)
    if not first:
        raise PairControlError("pair outcome unconfirmed")
    reader = _ReplyReader(channel, clock, _now(clock))
    size = int.from_bytes(first + reader.exact(3), "big")
    if not 0 < size <= FRAME_LIMIT:
        raise PairControlError("pair reply size refused")
    value = parse(reader.exact(size) + b"\n")
    if (
        set(value) != {"v", "verb", "payload"}
        or type(value["v"]) is not int
        or value["v"] != 1
        or type(value["verb"]) is not str
        or value["verb"] != verb
        or type(value["payload"]) is not dict
    ):
        raise PairControlError("pair reply refused")
    return value["payload"]


def _pair_current(
    live_role: Callable[[], Mapping[str, object]],
    role: Mapping[str, object],
    root: Mapping[str, object],
    mount: list[str],
) -> None:
    if (
        dict(live_role()) != role
        or _stamp(os.getpid(), ROOT_UID) != root
        or _state_mount() != mount
    ):
        raise PairControlError("pair owner changed")


def _pair_call(
    verb: str,
    payload: dict[str, object],
    *,
    clock: Clock,
    live_role: Callable[[], Mapping[str, object]],
    role: Mapping[str, object],
    custody: tuple[Mapping[str, object], list[str]],
    daemon: Mapping[str, object] | None,
) -> tuple[dict[str, object], dict[str, object]]:
    root, mount = custody
    _pair_current(live_role, role, root, mount)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(IDLE_SECONDS)
        channel.connect(ADDRESS)
        observed = _peer(channel, role)
        if root["namespace"] != observed["namespace"] or (
            daemon is not None and observed != daemon
        ):
            raise PairControlError("pair daemon changed")
        answer = _pair_exchange(channel, payload, clock, verb)
        _pair_current(live_role, role, root, mount)
        if _peer(channel, role) != observed:
            raise PairControlError("pair daemon changed")
    return answer, observed


def run_pair(
    arguments: Sequence[str],
    *,
    clock: Clock,
    live_role: Callable[[], Mapping[str, object]],
    basis: bytes,
) -> int:
    """Preview public pairing DATA, then decide only that original request after Root's y/n."""
    verb, display_id = _pair_arguments(arguments)
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise PairControlError("pair operator refused")
    _basis_bytes(basis)
    role, root, mount = dict(live_role()), _stamp(os.getpid(), ROOT_UID), _state_mount()
    try:
        raw, daemon = _pair_call(
            "pair.list",
            {},
            clock=clock,
            live_role=live_role,
            role=role,
            custody=(root, mount),
            daemon=None,
        )
        rows = _pair_rows(raw)
        if verb == "pair.list":
            public = [
                {key: value for key, value in row.items() if key != "expected_ref"} for row in rows
            ]
            sys.stdout.write(canonical({"pending": public}).decode("ascii"))
            return 0
        found = [row for row in rows if row["display_id"] == display_id]
        if len(found) != 1:
            sys.stderr.write("PAIR_REQUEST_UNAVAILABLE\n")
            return 78
        preview = found[0]
        sys.stdout.write(canonical(_pair_public_row(preview)).decode("ascii"))
        sys.stdout.write("Confirm [y/n]: ")
        sys.stdout.flush()
        if sys.stdin.readline(3) not in {"y\n", "Y\n", "y\r\n", "Y\r\n"}:
            sys.stdout.write("CANCELLED\n")
            return 1
        raw, _same = _pair_call(
            verb,
            {"display_id": preview["display_id"], "expected_ref": preview["expected_ref"]},
            clock=clock,
            live_role=live_role,
            role=role,
            custody=(root, mount),
            daemon=daemon,
        )
        answer = _pair_decision(raw, verb, preview)
        if "refused" in answer:
            sys.stderr.write("PAIR_REQUEST_UNAVAILABLE\n")
            return 78
        sys.stdout.write(canonical(answer).decode("ascii"))
    except (OSError, ValueError, RuntimeError):
        sys.stderr.write("PAIR_RESULT_UNCONFIRMED\n")
        return 78
    return 0
