# IMAGE standalone namespace; no Core or SafeBox package import.
# ruff: noqa: INP001
"""Root-only SI9 import custody; ciphertext only, never vault keys or slot approval.

This IMAGE module has no Core/SafeBox package import. Its only operation is the
fixed explicit operator command. Ordinary startup never calls its preparation.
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
    info = os.fstat(fd)
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (uid, uid)
        or stat.S_IMODE(info.st_mode) != mode
        or snapshot(info) != snapshot(path.lstat())
    ):
        os.close(fd)
        raise ImportControlError("import directory refused")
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


def _publish_directory(parent: int, name: str, uid: int) -> None:
    """Publish an already-finalized owned directory, never a half-chowned target."""
    temporary = "." + name + "-" + os.urandom(16).hex()
    os.mkdir(temporary, MODE_DIRECTORY, dir_fd=parent)
    descriptor = -1
    identity = os.stat(temporary, dir_fd=parent, follow_symlinks=False)
    published = False
    try:
        descriptor = os.open(
            temporary,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
        held = os.fstat(descriptor)
        if (held.st_dev, held.st_ino) != (identity.st_dev, identity.st_ino):
            raise ImportControlError("import directory creation changed")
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
    finally:
        try:
            if not published:
                named = os.stat(temporary, dir_fd=parent, follow_symlinks=False)
                if (named.st_dev, named.st_ino) != (identity.st_dev, identity.st_ino):
                    raise ImportControlError("import directory cleanup unconfirmed")
                os.rmdir(temporary, dir_fd=parent)
                os.fsync(parent)
        finally:
            if descriptor >= 0:
                os.close(descriptor)


def _child_directory(parent: int, name: str, uid: int) -> int:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        _publish_directory(parent, name, uid)
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    info = os.fstat(fd)
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (uid, uid)
        or stat.S_IMODE(info.st_mode) != MODE_DIRECTORY
        or snapshot(info) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
    ):
        os.close(fd)
        raise ImportControlError("import directory refused")
    return fd


def _regular(parent: int, name: str, uid: int, mode: int, *, single: bool) -> int:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
    info = os.fstat(fd)
    if (
        not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid) != (uid, uid)
        or stat.S_IMODE(info.st_mode) != mode
        or (single and info.st_nlink != 1)
        or snapshot(info) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
    ):
        os.close(fd)
        raise ImportControlError("import file refused")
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
            os.close(old)
    temporary = "." + os.urandom(16).hex() + ".tmp"
    fd = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        MODE_RECORD,
        dir_fd=parent,
    )
    identity = os.fstat(fd)
    published = False
    try:
        offset = 0
        while offset < len(raw):
            count = os.write(fd, raw[offset:])
            if count <= 0:
                raise ImportControlError("import metadata write failed")
            offset += count
        os.fsync(fd)
        _rename_owned_entry(parent, temporary, name)
        published = True
        os.fsync(parent)
        held = os.fstat(fd)
        if snapshot(held) != snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)):
            raise ImportControlError("import metadata publication changed")
    finally:
        try:
            if not published:
                named = os.stat(temporary, dir_fd=parent, follow_symlinks=False)
                if (named.st_dev, named.st_ino) != (identity.st_dev, identity.st_ino):
                    raise ImportControlError("import metadata cleanup unconfirmed")
                os.unlink(temporary, dir_fd=parent)
                os.fsync(parent)
        finally:
            os.close(fd)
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
) -> dict[str, object]:
    body = canonical({"v": 1, "verb": "vault.import_legacy", "payload": dict(payload)})[:-1]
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
        or value["verb"] != "vault.import_legacy"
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
    failed = False
    for fd in reversed(descriptors):
        try:
            os.close(fd)
        except OSError:
            failed = True
    if failed:
        raise ImportControlError("legacy import cleanup unconfirmed")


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
