"""Where a database may live: a local fixed disk (research/runtime.md DB-01, DB-09, DB-10).

WAL "does not work over network filesystems" (DB-01), copying or locking over NFS-style shares is
a corruption source (DB-09) and consumer removable media misreport sync (DB-10). GL 1.10 therefore
puts the files on the internal SSD. The Store refuses any other volume class before it touches the
file. Sync-client folders (OneDrive and the like) cannot be recognised from the drive type; that
part of DP-HC03 belongs to the preflight and is not decided here.
"""

import ctypes
import os
import sys
from pathlib import Path

from trader.store.constants import (
    DRIVE_FIXED,
    DRIVE_KIND_NAMES,
    DRIVE_UNKNOWN,
    EXTENDED_PATH_PREFIX,
    EXTENDED_UNC_PREFIX,
    PATH_SEPARATOR,
    UNC_PREFIX,
)
from trader.store.errors import StoreError, StoreRefusal


def strip_extended_prefix(text: str) -> str:
    """Drop the extended-length prefix: ``\\\\?\\C:\\x`` becomes ``C:\\x``, and
    ``\\\\?\\UNC\\server\\share`` becomes ``\\\\server\\share``."""
    if text.startswith(EXTENDED_UNC_PREFIX):
        return UNC_PREFIX + text[len(EXTENDED_UNC_PREFIX) :]
    if text.startswith(EXTENDED_PATH_PREFIX):
        return text[len(EXTENDED_PATH_PREFIX) :]
    return text


def volume_root_of(path: Path) -> str:
    """Root of the volume holding ``path``: ``C:\\`` or ``\\\\server\\share\\``.

    Junctions and symlinks are resolved first (``os.path.realpath``), so the root names the volume
    that really stores the file, not the one the spelled path starts with: a junction on ``C:``
    that points at a network or removable drive must be judged by that drive. The extended-length
    prefixes ``\\\\?\\`` and ``\\\\?\\UNC\\`` are understood.
    """
    drive, _ = os.path.splitdrive(strip_extended_prefix(os.path.realpath(path)))
    return drive + PATH_SEPARATOR


def _get_drive_type(root: str) -> int:
    """Win32 ``GetDriveTypeW`` of ``root``. Replaced by tests that simulate other volumes."""
    if sys.platform != "win32":
        return DRIVE_UNKNOWN
    return int(ctypes.windll.kernel32.GetDriveTypeW(root))


def require_local_fixed_volume(path: Path) -> None:
    """Raise ``StoreError(VOLUME_NOT_LOCAL_FIXED)`` unless ``path`` is on a local fixed disk.

    Unknown counts as not fixed: fail closed.
    """
    root = volume_root_of(path)
    kind = _get_drive_type(root)
    if kind != DRIVE_FIXED:
        name = DRIVE_KIND_NAMES.get(kind, f"code {kind}")
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_FIXED,
            f"{path} is on volume {root} of kind {name}; the database must live on a local "
            "fixed disk (WAL over network or removable media is unsafe, DB-01, DB-09, DB-10)",
        )
