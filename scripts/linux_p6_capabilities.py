"""Fixed P6 test-only native capability observation; no product IMAGE is run here."""

from __future__ import annotations

import ctypes
import errno
import json
import os
import select
import stat
import sys
from pathlib import Path
from typing import Any

_CASE = "p6-native-capabilities"
_LIMIT = 16384
_PIPE_LIMIT = 4096
_CLONE_NEWNS = 0x00020000
_CLONE_NEWPID = 0x20000000
_MS_REC = 16384
_MS_PRIVATE = 1 << 18


def _result_error(error: OSError) -> dict[str, Any]:
    number = error.errno if type(error.errno) is int and error.errno > 0 else 0
    return {"status": "REFUSED", "errno": number, "name": errno.errorcode.get(number, "UNKNOWN")}


def _unshare(libc: Any, flag: int) -> dict[str, Any]:  # noqa: ANN401 -- Bound native libc.
    ctypes.set_errno(0)
    if libc.unshare(flag) != 0:
        return _result_error(OSError(ctypes.get_errno(), "unshare"))
    return {"status": "OK"}


def _mount(
    libc: Any,  # noqa: ANN401 -- Bound native libc.
    source: bytes | None,
    path: bytes,
    kind: bytes | None,
    flags: int,
    data: bytes | None,
) -> None:
    ctypes.set_errno(0)
    if libc.mount(source, path, kind, flags, data) != 0:
        raise OSError(ctypes.get_errno(), "mount")


def _child(path: Path, identity: tuple[int, int]) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One bounded namespace transaction.
    """Only the forked child changes its namespaces; no caller controls the mount path."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.unshare.argtypes = [ctypes.c_int]
    libc.unshare.restype = ctypes.c_int
    libc.mount.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_char_p,
    ]
    libc.mount.restype = ctypes.c_int
    libc.umount2.argtypes = [ctypes.c_char_p, ctypes.c_int]
    libc.umount2.restype = ctypes.c_int
    before = Path("/proc/self/ns/mnt").stat()
    result: dict[str, Any] = {"mount_namespace": _unshare(libc, _CLONE_NEWNS)}
    result["pid_namespace"] = {"status": "NOT_ATTEMPTED"}
    result["tmpfs"] = {"status": "NOT_ATTEMPTED"}
    result["cleanup"] = "COMPLETE"
    if result["mount_namespace"]["status"] == "OK":
        after = Path("/proc/self/ns/mnt").stat()
        if (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino):
            result["mount_namespace"] = {
                "status": "REFUSED",
                "errno": 0,
                "name": "IDENTITY_UNCHANGED",
            }
        else:
            result["mount_namespace"]["identity_changed"] = True
            try:
                _mount(libc, None, b"/", None, _MS_REC | _MS_PRIVATE, None)
                entry = path.lstat()
                if not stat.S_ISDIR(entry.st_mode) or (entry.st_dev, entry.st_ino) != identity:
                    raise OSError(errno.ESTALE, "mountpoint identity")  # noqa: TRY301 -- Refusal remains in diagnostic.
                _mount(libc, b"tmpfs", os.fsencode(path), b"tmpfs", 0, b"size=1048576,mode=0700")
            except OSError as error:
                result["tmpfs"] = _result_error(error)
            else:
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                    try:
                        probe = os.open(
                            "sentinel",
                            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                            0o600,
                            dir_fd=fd,
                        )
                        try:
                            if os.write(probe, b"P6 capability probe\n") != len(
                                b"P6 capability probe\n"
                            ):
                                raise OSError(errno.EIO, "sentinel short write")
                            os.fsync(probe)
                            os.lseek(probe, 0, os.SEEK_SET)
                            if os.read(probe, 64) != b"P6 capability probe\n":
                                raise OSError(errno.EIO, "sentinel read differs")
                        finally:
                            os.close(probe)
                        os.unlink("sentinel", dir_fd=fd)
                    finally:
                        os.close(fd)
                    result["tmpfs"] = {"status": "OK", "sentinel": "RW"}
                except OSError as error:
                    result["tmpfs"] = _result_error(error)
                finally:
                    ctypes.set_errno(0)
                    if libc.umount2(os.fsencode(path), 0) != 0:
                        result["cleanup"] = "DEBT"
                        result["unmount"] = _result_error(OSError(ctypes.get_errno(), "unmount"))
                    else:
                        result["unmount"] = {"status": "OK"}
    result["pid_namespace"] = _unshare(libc, _CLONE_NEWPID)
    if result["pid_namespace"]["status"] == "OK":
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                os.close(read_fd)
                os.write(write_fd, str(os.getpid()).encode("ascii"))
            finally:
                os._exit(0)
        os.close(write_fd)
        try:
            raw = os.read(read_fd, 32)
            found, status = os.waitpid(pid, 0)
            if found != pid or status != 0 or raw != b"1":
                result["pid_namespace"] = {
                    "status": "REFUSED",
                    "errno": 0,
                    "name": "CHILD_IDENTITY",
                }
            else:
                result["pid_namespace"]["child_pid"] = 1
        finally:
            os.close(read_fd)
    return result


def run(  # noqa: C901, PLR0912, PLR0915 -- One child and retirement lifetime.
    control: Any,  # noqa: ANN401 -- Existing protected Root control.
    timer: int,
    signals: Any,  # noqa: ANN401 -- Existing native owner and handlers.
) -> dict[str, Any]:
    """Run through the existing native subreaper and retain uncertainty on any failure."""
    owner = control._RoleChildren()  # noqa: SLF001 -- The original protected subreaper.
    base = Path(__file__).resolve().parent.parent.parent.parent
    path = base / "p6-capabilities-mount"
    made = False
    info = None
    read_fd = write_fd = -1
    failures: list[BaseException] = []
    value: dict[str, Any] | None = None
    try:
        path.mkdir(mode=0o700)
        made = True
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or (
            info.st_uid,
            info.st_gid,
            stat.S_IMODE(info.st_mode),
        ) != (0, 0, 0o700):
            raise RuntimeError("capability directory refused")
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        pid = os.fork()
        if pid == 0:
            try:
                os.close(read_fd)
                payload = json.dumps(
                    _child(path, (info.st_dev, info.st_ino)), sort_keys=True, separators=(",", ":")
                ).encode("ascii")
                if len(payload) > _PIPE_LIMIT:
                    os._exit(2)
                os.write(write_fd, payload)
                os.close(write_fd)
                os._exit(0)
            except BaseException:  # noqa: BLE001 -- Never return into the root parent in a child.
                os._exit(2)
        os.close(write_fd)
        write_fd = -1
        pidfd = os.pidfd_open(pid)
        try:
            ready, _, _ = select.select([timer, pidfd], [], [])
            if timer in ready:
                raise RuntimeError("capability deadline expired")
            found, status = os.waitpid(pid, 0)
            if found != pid or status != 0:
                raise RuntimeError("capability child failed")
            raw = os.read(read_fd, _LIMIT + 1)
            if len(raw) > _LIMIT or os.read(read_fd, 1):
                raise RuntimeError("capability result oversize")
            value = json.loads(raw)
            if type(value) is not dict:
                raise RuntimeError("capability result refused")
        finally:
            os.close(pidfd)
    finally:
        primary = sys.exception()
        signals.retiring = True
        for fd in (read_fd, write_fd):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError as error:
                    failures.append(error)
        retired = False
        try:
            owner.retire(timer)
            retired = True
        except BaseException as error:  # noqa: BLE001 -- Preserve cancellation and every cleanup failure.
            failures.append(error)
        if made and retired:
            try:
                now = path.lstat()
                if info is None or (now.st_dev, now.st_ino) != (info.st_dev, info.st_ino):
                    raise RuntimeError("capability directory ownership lost")  # noqa: TRY301 -- Preserve residue.
                path.rmdir()
            except BaseException as error:  # noqa: BLE001 -- Preserve the owned cleanup failure.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "capability cleanup debt", ([primary] if primary else []) + failures
            ) from None
    if value is None:
        raise RuntimeError("capability result unavailable")
    return value
