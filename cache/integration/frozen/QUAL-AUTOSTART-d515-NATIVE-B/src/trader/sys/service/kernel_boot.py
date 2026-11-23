"""Fixed native kernel boot identity; no caller UUID, Store or P6 dependency.

Protected-path custody is not privileged-mount authenticity, deployment identity,
Root authentication or permission. The caller owns composition and recovery.
"""

from __future__ import annotations

import ctypes
import os
import re
import stat
import sys

from trader_domain.exec_journal import SinkFailureError

_BOOT = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n")


_BOOT_BYTES = 37


_BOOT_MODE = 0o444


_PROC_SUPER_MAGIC = 0x9FA0
_NATIVE_WORD_BYTES = 8
_STATFS_BYTES = 120


class _Statfs(ctypes.Structure):
    # Linux glibc LP64 statfs ABI, both deployed arm64 and native x86_64.
    _fields_ = (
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
    )


def _require_procfs(fd: int) -> None:
    if (
        ctypes.sizeof(ctypes.c_long) != _NATIVE_WORD_BYTES
        or ctypes.sizeof(_Statfs) != _STATFS_BYTES
    ):
        raise SinkFailureError("SAFETY_PROCFS_ABI_REFUSED")
    details = _Statfs()
    call = ctypes.CDLL(None, use_errno=True).fstatfs
    call.argtypes = (ctypes.c_int, ctypes.POINTER(_Statfs))
    call.restype = ctypes.c_int
    if call(fd, ctypes.byref(details)) != 0 or details.f_type != _PROC_SUPER_MAGIC:
        raise SinkFailureError("SAFETY_NATIVE_PROCFS_REQUIRED")


def _boot_stamp(info: os.stat_result) -> tuple[int, ...]:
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


def kernel_boot_id() -> str:
    """Native procfs FD custody; kernel UID follows its user namespace, no caller UUID."""
    if sys.platform != "linux":
        raise SinkFailureError("SAFETY_LINUX_REQUIRED")
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    parent = os.open("/", flags | os.O_DIRECTORY)
    owner_uid: int | None = None
    try:
        for part in ("proc", "sys", "kernel", "random"):
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
            _require_procfs(parent)
            info = os.fstat(parent)
            if owner_uid is None:
                owner_uid = info.st_uid
            if info.st_uid != owner_uid or info.st_mode & 0o022:
                raise SinkFailureError("SAFETY_BOOT_CUSTODY")
        fd = os.open("boot_id", flags, dir_fd=parent)
        try:
            _require_procfs(fd)
            before = os.fstat(fd)
            raw = os.read(fd, _BOOT_BYTES + 1)
            current = os.stat("boot_id", dir_fd=parent, follow_symlinks=False)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != owner_uid
                or stat.S_IMODE(before.st_mode) != _BOOT_MODE
                or before.st_nlink != 1
                or _boot_stamp(before) != _boot_stamp(os.fstat(fd))
                or _boot_stamp(before) != _boot_stamp(current)
                or _BOOT.fullmatch(raw) is None
            ):
                raise SinkFailureError("SAFETY_BOOT_CUSTODY")
            return raw[:-1].decode("ascii")
        finally:
            os.close(fd)
    finally:
        os.close(parent)
