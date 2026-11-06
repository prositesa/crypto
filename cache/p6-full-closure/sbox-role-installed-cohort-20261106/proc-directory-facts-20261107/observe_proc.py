"""Public native /proc directory facts only. No candidate code or acceptance."""

import ctypes
import json
import os
import stat
import sys

FIELDS = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_mtime_ns",
    "st_ctime_ns",
)


def capture():
    if sys.argv != ["-c"] or sys.version_info[:3] != (3, 14, 8):
        raise RuntimeError("PUBLIC_DIRECTORY_ADMISSION_REFUSED")
    if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise RuntimeError("PUBLIC_DIRECTORY_ADMISSION_REFUSED")
    owned = []
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        root = os.open("/", flags)
        owned.append(root)
        proc = os.open("proc", flags, dir_fd=root)
        owned.append(proc)
        root_stat = os.fstat(root)
        before = os.fstat(proc)
        named = os.stat("proc", dir_fd=root, follow_symlinks=False)
        libc = ctypes.CDLL(None, use_errno=True)
        fstatfs = libc.fstatfs
        fstatfs.argtypes = (ctypes.c_int, ctypes.c_void_p)
        fstatfs.restype = ctypes.c_int
        buffer = ctypes.create_string_buffer(256)
        rc = fstatfs(proc, buffer)
        error_number = ctypes.get_errno() if rc != 0 else 0
        magic = ctypes.c_long.from_buffer(buffer).value if rc == 0 else None
        after = os.fstat(proc)
        named_after = os.stat("proc", dir_fd=root, follow_symlinks=False)

        def values(meta):
            return [getattr(meta, key) for key in FIELDS]

        result = {
            "format": "public-proc-directory-facts.v1",
            "fields": list(FIELDS),
            "root": values(root_stat),
            "proc_open": values(before),
            "proc_named_before": values(named),
            "proc_fd_after": values(after),
            "proc_named_after": values(named_after),
            "fstatfs_return": rc,
            "fstatfs_errno": error_number,
            "fstatfs_type": magic,
            "open_named_equal": [getattr(before, key) == getattr(named, key) for key in FIELDS],
            "open_after_equal": [getattr(before, key) == getattr(after, key) for key in FIELDS],
            "proc_is_dir": stat.S_ISDIR(before.st_mode),
            "proc_root_owned": (before.st_uid, before.st_gid) == (0, 0),
            "proc_group_world_nonwritable": before.st_mode & 0o022 == 0,
            "is_procfs": rc == 0 and magic == 0x9FA0,
            "uids": list(os.getresuid()),
            "gids": list(os.getresgid()),
            "accepted": False,
            "phase_accepted": False,
        }
    finally:
        failures = []
        for fd in reversed(owned):
            try:
                os.close(fd)
            except BaseException as error:
                failures.append(type(error).__name__)
        if failures:
            raise RuntimeError("PUBLIC_DIRECTORY_FD_CLOSE_UNCONFIRMED")
    return result


if __name__ == "__main__":
    print(json.dumps(capture(), sort_keys=True, separators=(",", ":")))
