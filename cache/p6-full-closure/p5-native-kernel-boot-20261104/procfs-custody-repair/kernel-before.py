"""Fixed native kernel boot identity; no caller UUID, Store or P6 dependency.

Protected-path custody is not privileged-mount authenticity, deployment identity,
Root authentication or permission. The caller owns composition and recovery.
"""

from __future__ import annotations

import os
import re
import stat
import sys

from trader_domain.exec_journal import SinkFailureError

_BOOT = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n")


_BOOT_BYTES = 37


_BOOT_MODE = 0o444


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
    """Native fixed no-follow root-owned proc path; no caller UUID or P6 import."""
    if sys.platform != "linux":
        raise SinkFailureError("SAFETY_LINUX_REQUIRED")
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    parent = os.open("/", flags | os.O_DIRECTORY)
    try:
        for part in ("proc", "sys", "kernel", "random"):
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
            info = os.fstat(parent)
            if info.st_uid != 0 or info.st_mode & 0o022:
                raise SinkFailureError("SAFETY_BOOT_CUSTODY")
        fd = os.open("boot_id", flags, dir_fd=parent)
        try:
            before = os.fstat(fd)
            raw = os.read(fd, _BOOT_BYTES + 1)
            current = os.stat("boot_id", dir_fd=parent, follow_symlinks=False)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != 0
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
