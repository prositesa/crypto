"""Where a database may live: a local internal disk (research/runtime.md DB-01, DB-09, DB-10).

WAL "does not work over network filesystems" (DB-01), copying or locking over NFS-style shares is
a corruption source (DB-09) and consumer removable media misreport sync (DB-10). The product runs
on Linux only (readme-answers "Windows dropped", 2026-10-15), in a container on the user's router,
so the Store judges the volume of a database from the kernel's own mount table before it touches
the file (``/proc/self/mountinfo``, proc(5)):

* the mount that holds the database is the one whose mount point is the longest path prefix of
  the RESOLVED path (``os.path.realpath``: a symbolic link into another mount is judged by that
  mount); of several mounts on one point the last one listed is the visible one. The kernel's
  octal escapes (``\\040`` for a space) are decoded;
* ext4, xfs and btrfs are local disk file systems; writers additionally reject ro, nobarrier,
  barrier=0 and data=writeback from either mount or super options (FN23);
* every other type is refused (``VOLUME_NOT_LOCAL_DISK``): network file systems (nfs, cifs,
  9p, ...), FUSE (``fuse``, ``fuseblk``, ``fuse.*``), memory file systems (tmpfs, ramfs), union
  file systems (overlay: a container's own writable layer) and read-only images (squashfs), and
  any type not named here. An unreadable or malformed mount table is refused too: fail closed;
* a database path that is itself a mount point is a file bind mount, which gives one file a
  second name with its own lock and WAL (SW-1); it is refused as ``PATH_INVALID``. The same holds
  for the ``-wal`` and ``-shm`` files SQLite keeps beside it (``mount_point_problems``, used by the
  Store with the writer lock held and by ``verify_handles``): a file bind mount there puts the WAL
  of one database into another file, on the same device or on a memory file system (review
  finding SA-2), which no ``stat`` of the file itself reveals when the devices are equal;
* a local disk file system on a block device attached through USB (its sysfs device path runs
  through a USB host controller) is refused as well (``VOLUME_NOT_LOCAL_DISK``): removable media
  misreport sync (DB-10), and the router's internal NVMe is the only disk of the program
  (readme-answers "USB HDD dropped", 2026-10-15, which withdrew decision D4 of the Linux port and
  its permanent warning for the user's USB HDD). There is no WARN grade for removable media;
* a device that cannot be identified (no sysfs entry, for example a btrfs mount whose source is
  not a ``/dev`` node) is graded WARN ``VOLUME_DEVICE_UNKNOWN``: unknown is never PASS. That is
  the only WARN grade of a volume; an identified device off USB passes.

The mount table and the sysfs links are read through ``MountSource`` (``SystemMounts`` in
production; the tests inject a fixed table). Sync-client folders cannot be recognised from the
mount table; that part of DP-HC03 belongs to the preflight and is not decided here.
"""

import os
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from trader.store.constants import (
    DEVICE_DIRECTORY,
    FUSE_FILE_SYSTEMS,
    FUSE_SUBTYPE_PREFIX,
    IMAGE_FILE_SYSTEMS,
    LOCAL_DISK_FILE_SYSTEMS,
    MEMORY_FILE_SYSTEMS,
    MOUNTINFO_DEVICE_FIELD,
    MOUNTINFO_ESCAPE,
    MOUNTINFO_FIRST_SEPARATOR_FIELD,
    MOUNTINFO_MOUNT_POINT_FIELD,
    MOUNTINFO_OPTIONS_FIELD,
    MOUNTINFO_PATH,
    MOUNTINFO_ROOT_FIELD,
    MOUNTINFO_SEPARATOR,
    MOUNTINFO_SUPER_OPTIONS_FIELD,
    MOUNTINFO_TAIL_FIELDS,
    NETWORK_FILE_SYSTEMS,
    OCTAL_BASE,
    ROOT_DIRECTORY,
    SYS_CLASS_BLOCK,
    SYS_DEV_BLOCK,
    UNION_FILE_SYSTEMS,
    USB_DEVICE_MARKER,
    VOLUME_DEVICE_UNKNOWN_LABEL,
)
from trader.store.errors import StoreError, StoreRefusal

_REFUSAL_CONTEXT = (
    "the database must live on a local disk (ext4, xfs or btrfs): WAL over a network, a memory "
    "or a container layer is unsafe (DB-01, DB-09, DB-10)"
)


class MountSource(Protocol):
    """Where the volume check reads the mount table and the sysfs device links (the seam)."""

    def read_mount_table(self) -> bytes:
        """The raw text of ``/proc/self/mountinfo``; ``OSError`` when it cannot be read."""
        ...

    def resolve_device_link(self, link: str) -> str | None:
        """The resolved target of a sysfs link such as ``/sys/dev/block/8:1``; None if absent."""
        ...


class SystemMounts:
    """The mount table and the sysfs links of the running kernel."""

    def read_mount_table(self) -> bytes:
        """Read ``/proc/self/mountinfo`` (proc(5))."""
        return Path(MOUNTINFO_PATH).read_bytes()

    def resolve_device_link(self, link: str) -> str | None:
        """``os.path.realpath`` of an existing sysfs link; None when it is absent or unreadable."""
        try:
            if not os.path.lexists(link):
                return None
            return os.path.realpath(link, strict=True)
        except OSError:
            return None


class MountEntry(BaseModel):
    """One line of the mount table, decoded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    device: str
    root: str
    mount_point: str
    file_system: str
    source: str
    mount_options: tuple[str, ...] = ()
    super_options: tuple[str, ...] = ()


class VolumeGrade(StrEnum):
    """The grade of an accepted volume (a refused one raises ``StoreError``)."""

    PASS = "PASS"  # noqa: S105 - a grade name, not a credential
    WARN = "WARN"


class VolumeAssessment(BaseModel):
    """Which mount holds a database and how the Store grades it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    mount_point: str
    file_system: str
    source: str
    device: str
    device_path: str | None
    grade: VolumeGrade
    label: str | None
    reason: str


def _decode(field: bytes) -> str:
    """A mount table field as text: the kernel's octal escapes undone, then the file system
    encoding applied the way ``os.fsdecode`` does for every path of this process."""
    raw = MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), field)
    return os.fsdecode(raw)


def _malformed(number: int, why: str) -> StoreError:
    return StoreError(
        StoreRefusal.VOLUME_NOT_LOCAL_DISK,
        f"the mount table ({MOUNTINFO_PATH}) line {number} is malformed ({why}); the volume of "
        "the database cannot be judged, so it is refused (fail closed)",
    )


def _options(field: bytes, number: int) -> tuple[str, ...]:
    """Decode each option after splitting the kernel's comma-delimited field."""
    parts = field.split(b",")
    if any(not part for part in parts):
        raise _malformed(number, "an empty mount option")
    options = tuple(_decode(part) for part in parts)
    if len({"ro", "rw"}.intersection(options)) != 1:
        raise _malformed(number, "mount options need exactly one ro or rw mode")
    return options


def parse_mount_table(text: bytes) -> tuple[MountEntry, ...]:
    """Every mount of a ``mountinfo`` text, in the kernel's order.

    Raises:
        StoreError: ``VOLUME_NOT_LOCAL_DISK`` for a line that does not have the proc(5) shape.
    """
    entries: list[MountEntry] = []
    # Lines end in a newline only: the kernel escapes a newline inside a path, not a carriage
    # return, so ``splitlines`` would cut a path that contains one.
    for number, line in enumerate(text.split(b"\n"), start=1):
        if not line:
            continue
        fields = line.split(b" ")
        try:
            separator = fields.index(MOUNTINFO_SEPARATOR, MOUNTINFO_FIRST_SEPARATOR_FIELD)
        except ValueError:
            raise _malformed(number, "no separator after the optional fields") from None
        tail = fields[separator + 1 :]
        if len(tail) != MOUNTINFO_TAIL_FIELDS:
            raise _malformed(number, "expected type, source and super options after the separator")
        major, colon, minor = fields[MOUNTINFO_DEVICE_FIELD].partition(b":")
        if not (colon and major.isdigit() and minor.isdigit()):
            raise _malformed(number, "the device is not major:minor")
        mount_point = _decode(fields[MOUNTINFO_MOUNT_POINT_FIELD])
        if not mount_point.startswith(ROOT_DIRECTORY) or not tail[0]:
            raise _malformed(number, "no absolute mount point or no file system type")
        entries.append(
            MountEntry(
                device=f"{int(major)}:{int(minor)}",
                root=_decode(fields[MOUNTINFO_ROOT_FIELD]),
                mount_point=mount_point,
                file_system=_decode(tail[0]),
                source=_decode(tail[1]),
                mount_options=_options(fields[MOUNTINFO_OPTIONS_FIELD], number),
                super_options=_options(tail[MOUNTINFO_SUPER_OPTIONS_FIELD], number),
            )
        )
    return tuple(entries)


def _holds(mount_point: str, path: str) -> bool:
    """True when ``path`` is ``mount_point`` or lies below it (whole path segments only)."""
    if mount_point == ROOT_DIRECTORY:
        return True
    return path == mount_point or path.startswith(mount_point.rstrip("/") + "/")


def mount_of(path: str, entries: Sequence[MountEntry]) -> MountEntry | None:
    """The mount that holds the absolute ``path``: the longest mount-point prefix; of several
    mounts on the same point the one listed last (mounted last, so on top)."""
    found: MountEntry | None = None
    for entry in entries:
        if _holds(entry.mount_point, path) and (
            found is None or len(entry.mount_point) >= len(found.mount_point)
        ):
            found = entry
    return found


_REFUSED_KINDS = (
    (NETWORK_FILE_SYSTEMS, "a network file system"),
    (FUSE_FILE_SYSTEMS, "a FUSE (user-space) file system"),
    (MEMORY_FILE_SYSTEMS, "a memory file system (its content is lost on restart)"),
    (UNION_FILE_SYSTEMS, "a union file system (a container's own layer)"),
    (IMAGE_FILE_SYSTEMS, "a read-only image file system"),
)


def _refusal_kind(file_system: str) -> str | None:
    """Why a file system type is refused, or None for a local disk file system."""
    if file_system in LOCAL_DISK_FILE_SYSTEMS:
        return None
    if file_system.startswith(FUSE_SUBTYPE_PREFIX):
        return "a FUSE (user-space) file system"
    for types, kind in _REFUSED_KINDS:
        if file_system in types:
            return kind
    return "not one of the local disk file systems ext4, xfs and btrfs"


def _device_links(entry: MountEntry) -> tuple[str, ...]:
    """The sysfs links that may name the block device of a mount: by number, then by the name of
    the ``/dev`` node the mount came from (btrfs reports an anonymous device number)."""
    links = [f"{SYS_DEV_BLOCK}/{entry.device}"]
    if entry.source.startswith(DEVICE_DIRECTORY):
        links.append(f"{SYS_CLASS_BLOCK}/{PurePosixPath(entry.source).name}")
    return tuple(links)


def _device_path(entry: MountEntry, mounts: MountSource) -> str | None:
    for link in _device_links(entry):
        target = mounts.resolve_device_link(link)
        if target is not None:
            return target
    return None


def _require_not_usb(path: Path, resolved: str, entry: MountEntry, device_path: str | None) -> None:
    """Refuse a database on a block device attached through USB (DB-10; readme-answers "USB HDD
    dropped", 2026-10-15). A device that cannot be identified is graded by ``_grade`` instead."""
    if device_path is None or USB_DEVICE_MARKER not in device_path:
        return
    raise StoreError(
        StoreRefusal.VOLUME_NOT_LOCAL_DISK,
        f"{path} resolves to {resolved} on {entry.file_system} {entry.source} (mounted at "
        f"{entry.mount_point}), whose block device {device_path} is attached through USB: "
        "removable media may misreport sync (DB-10), so a database there is refused. The "
        "router's internal NVMe is the only disk of the program "
        '(readme-answers "USB HDD dropped", 2026-10-15, which withdrew decision D4)',
    )


def _grade(
    resolved: str, entry: MountEntry, device_path: str | None
) -> tuple[VolumeGrade, str | None, str]:
    """PASS for an identified device, WARN ``VOLUME_DEVICE_UNKNOWN`` for one that is not (a USB
    device never gets here: ``_require_not_usb`` refuses it first)."""
    where = f"{resolved} is on {entry.file_system} {entry.source} (mounted at {entry.mount_point})"
    if device_path is None:
        unknown = (
            f"{where}; its block device {entry.device} cannot be identified, so it may be "
            "removable media that misreports sync (DB-10): unknown is never PASS"
        )
        return VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL, unknown
    return VolumeGrade.PASS, None, f"{where}; device {device_path}"


def _mount_entries(source: MountSource, path: Path) -> tuple[MountEntry, ...]:
    """The parsed mount table of ``source``; refused when it cannot be read (fail closed)."""
    try:
        table = source.read_mount_table()
    except OSError as exc:
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_DISK,
            f"cannot read the mount table {MOUNTINFO_PATH} ({exc}); the volume of {path} is "
            "unknown, so it is refused (fail closed)",
        ) from exc
    return parse_mount_table(table)


def mount_point_problems(paths: Sequence[Path], mounts: MountSource | None = None) -> list[str]:
    """Why each of ``paths`` that is a mount point of its own (a file bind mount) is refused;
    empty when none is. The paths are compared as given (the Store passes the ``-wal`` and
    ``-shm`` names beside the canonical path of a database; a symbolic link there is refused by
    database_file.py, never followed here).

    Raises:
        StoreError: ``VOLUME_NOT_LOCAL_DISK`` when the mount table cannot be read or parsed.
    """
    if not paths:
        return []
    source = SystemMounts() if mounts is None else mounts
    points = {entry.mount_point: entry for entry in _mount_entries(source, paths[0])}
    return [
        f"{path} is a mount point of its own (a file bind mount of {points[str(path)].source} "
        f"{points[str(path)].file_system}): SQLite would keep a file of this database in another "
        "file, possibly another database's or one off the disk (SW-1)"
        for path in paths
        if str(path) in points
    ]


def _require_write_options(entry: MountEntry) -> None:
    """FN23: writes require a writable mount with durable commit ordering."""
    options = set(entry.mount_options) | set(entry.super_options)
    if "ro" in options:
        raise StoreError(
            StoreRefusal.STORE_READONLY,
            f"{entry.mount_point} is mounted read-only; database writes are refused",
        )
    unsafe = options & {"nobarrier", "barrier=0", "data=writeback"}
    if unsafe:
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_DISK,
            f"{entry.mount_point} disables durable commit ordering ({', '.join(sorted(unsafe))}); "
            "database writes are refused (FN23)",
        )


def require_local_disk(
    path: Path, mounts: MountSource | None = None, *, for_write: bool = True
) -> VolumeAssessment:
    """Judge the database volume; writers also require writable, durable mount options.

    ``for_write=False`` is only a volume assessment for the Store's actual mode=ro
    reader. It does not open a connection or grant permission to write.

    Raises:
        StoreError: ``VOLUME_NOT_LOCAL_DISK`` when the file would not be on a local disk, would be
            on a block device attached through USB, or the mount table cannot be read;
            ``PATH_INVALID`` when the path is a mount point itself.
    """
    if type(for_write) is not bool:
        raise TypeError("for_write must be a native bool")
    source = SystemMounts() if mounts is None else mounts
    resolved = os.path.realpath(path)
    entry = mount_of(resolved, _mount_entries(source, path))
    if entry is None:
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_DISK,
            f"no mount in {MOUNTINFO_PATH} holds {resolved}; its volume is unknown (fail closed)",
        )
    if entry.mount_point == resolved:
        raise StoreError(
            StoreRefusal.PATH_INVALID,
            f"{resolved} is a mount point of its own (a file bind mount of {entry.source}): a "
            "second name of one file gets a second writer lock and its own -wal and -shm files "
            "(SW-1)",
        )
    refusal = _refusal_kind(entry.file_system)
    if refusal is not None:
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_DISK,
            f"{path} resolves to {resolved} on {entry.file_system} {entry.source} (mounted at "
            f"{entry.mount_point}), {refusal}; {_REFUSAL_CONTEXT}",
        )
    if for_write:
        _require_write_options(entry)
    device_path = _device_path(entry, source)
    _require_not_usb(path, resolved, entry, device_path)
    grade, label, reason = _grade(resolved, entry, device_path)
    return VolumeAssessment(
        path=resolved,
        mount_point=entry.mount_point,
        file_system=entry.file_system,
        source=entry.source,
        device=entry.device,
        device_path=device_path,
        grade=grade,
        label=label,
        reason=reason,
    )
