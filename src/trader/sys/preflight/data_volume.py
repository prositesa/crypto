"""The data-volume anchor ``install.json`` and the mount options of the data path (FN23).

Owner document: the Phase 19 plan, task FN23 (data-volume anchor, exit 78
    WRONG_VOLUME_OR_KEY / DATA_VOLUME_MISSING, the /data mount rules); research/runtime.md
    DB-01, DB-09, DB-10 (which file systems hold a database).

A bounded, pure component: nothing here is wired into the service, the Store or an exit path.
One start at a time per data directory is the caller's precondition (its start-up lock); without
it the module still never replaces an anchor and ends every race in a closed refusal.

* ``InstallAnchor`` is the record ``{install_id, created_utc, release}``. Its file form is the
  canonical JSON of exactly those three members and nothing else (no newline); a file with any
  other bytes is refused. Every digit of ``created_utc`` is an ASCII digit.
* The install identifier is a public label of one installation (32 lowercase hex): it names the
  pair (volume, key), it authorizes nothing and it signs nothing. This module holds only its
  grammar and compares a read anchor with an EXPECTED identifier (``anchor_state``). It never
  derives the identifier and never touches key material: the derivation (the first 32 hex
  characters of HKDF-SHA256 over the vault key, no salt, info ``trader-install-id-v1``) belongs
  to the vault owner, which holds the key as a wipeable ``VaultKey`` and keeps the KDF library
  (AR-B-01-VAULT-PRIMITIVES, SCOPE-CRED, EXC-8). ``INSTALL_ID_INFO`` is the label it must use.
* ``write_install_anchor`` writes the record once and never over an existing name: a private
  temporary file (``O_EXCL``, mode 0600), one ``fsync``, a hard link onto ``install.json``
  (``linkat`` refuses an existing name, so even a concurrent start cannot replace an anchor:
  EEXIST is ``ALREADY_PRESENT``), the removal of the temporary name and then one ``fsync`` of
  the directory. An ``fsync`` is NEVER repeated on the same file: after a failed one nothing
  more is written (not even the removal of the temporary file) and ``FSYNC_FAILED`` is raised.
  A temporary file an earlier process left (a crash before the link, or that failed ``fsync``)
  is removed before the fresh write when it is a private single-name file of the owner; the
  fresh file is another inode, so no ``fsync`` is repeated on the old one. Anything else in its
  place is refused (``TEMP_PRESENT``) and left alone.
* ``read_install_anchor`` returns None only when ``install.json`` is absent; everything else
  that is not one stable, private, canonical record is refused. A crash between the link and
  the removal leaves the temporary name as the second of exactly two names of the anchor: the
  read removes exactly that name (same device and inode) and syncs the directory once.
* ``decide`` is the truth table of the anchor over explicit facts, the vault included. It
  creates nothing. Beside the plan's two refusals it names two more, both exit 78 as well:
  ``VAULT_MISSING`` (an anchor or a ``core.db`` without the vault) and ``INIT_INTERRUPTED``
  (the vault alone, without the first-run token).
* ``assess_data_mount`` judges the mount of the data path from ``/proc/self/mountinfo`` bytes
  that the caller supplies: ext4, xfs or btrfs only; never read-only; never ``nobarrier``,
  ``barrier=0`` (by its integer value: ``barrier=00`` is zero) or ``data=writeback``. An option
  is compared as a whole comma-separated word, so ``errors=remount-ro`` is not ``ro``. The
  Store's ``MountEntry`` carries no options, so the per-mount options (field 6 of proc(5)) and
  the super options (the third and last field after the hyphen) are read here from the same
  bytes, line by line beside ``parse_mount_table``. Shapes the kernel never writes refuse the
  whole table (``MOUNT_TABLE_MALFORMED``): a carriage return anywhere (a CRLF table; a CR the
  kernel would write raw inside a path is refused too rather than told apart), a field after
  the super options, an option field that does not start with ``rw`` or ``ro``, an option word
  that is empty or holds a raw control byte or blank, an upper-case option name, a ``barrier``
  value that is not ASCII decimal digits, and an octal escape above ``\\377``. The data path is
  judged only in its normalised absolute form (``PATH_NOT_NORMALISED`` otherwise).
"""

import contextlib
import os
import posixpath
import re
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from trader.store.constants import (
    LOCAL_DISK_FILE_SYSTEMS,
    MOUNTINFO_ESCAPE,
    MOUNTINFO_FIRST_SEPARATOR_FIELD,
    MOUNTINFO_SEPARATOR,
    OCTAL_BASE,
    ROOT_DIRECTORY,
)
from trader.store.errors import StoreError
from trader.store.volume import mount_of, parse_mount_table
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

ANCHOR_NAME: Final = "install.json"
ANCHOR_TEMP_NAME: Final = ".install.json.pending"
# The plan's exit value of every refusal of the anchor (sysexits EX_CONFIG; the service's
# EXIT_CONFIG).
EXIT_DATA_VOLUME: Final = 78

INSTALL_ID_INFO: Final = b"trader-install-id-v1"
INSTALL_ID_PATTERN: Final = r"^[0-9a-f]{32}$"
# [0-9], never \d: \d matches every Unicode decimal digit (Arabic-Indic digits included).
CREATED_UTC_PATTERN: Final = r"^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z$"
RELEASE_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$"
# A canonical anchor is about 110 bytes; anything larger is not this record.
MAX_ANCHOR_BYTES: Final = 512

_FILE_MODE: Final = 0o600
_FOREIGN_WRITABLE: Final = 0o022
_READ_CHUNK: Final = 4096
# Between the link and the removal of the temporary name the anchor has exactly two names.
_PUBLISHING_LINKS: Final = 2
# proc(5): "(6) mount options", zero-based; after the hyphen come exactly three fields: the file
# system type, the source and the super options.
_MOUNT_OPTIONS_FIELD: Final = 5
_TAIL_FIELDS: Final = 3
_SUPER_OPTIONS_TAIL_FIELD: Final = 2
_OPTION_SEPARATOR: Final = b","
_OPTION_VALUE: Final = b"="
_CARRIAGE_RETURN: Final = b"\r"
# A raw control byte or blank inside an option word: the kernel never writes one there.
_UNPRINTABLE_OPTION_BYTE: Final = re.compile(rb"[\x00-\x20\x7f]")
_UPPER_CASE: Final = re.compile(r"[A-Z]")
_ASCII_DECIMAL: Final = re.compile(rb"[0-9]+")
_READ_WRITE: Final = "rw"
_READ_ONLY: Final = "ro"
_ACCESS_MODES: Final = frozenset({_READ_WRITE, _READ_ONLY})
_NOBARRIER: Final = "nobarrier"
_BARRIER: Final = "barrier"
_DATA_WRITEBACK: Final = "data=writeback"
# POSIX lets a path that starts with exactly two slashes mean something else; normpath keeps it.
_DOUBLE_ROOT: Final = "//"
_ANCHOR_MEMBERS: Final = frozenset({"install_id", "created_utc", "release"})


class AnchorRefusal(StrEnum):
    """Why an anchor was not written or not accepted (closed)."""

    DIRECTORY_UNSAFE = "DIRECTORY_UNSAFE"
    ALREADY_PRESENT = "ALREADY_PRESENT"
    TEMP_PRESENT = "TEMP_PRESENT"
    WRITE_FAILED = "WRITE_FAILED"
    FSYNC_FAILED = "FSYNC_FAILED"
    RECORD_UNSAFE = "RECORD_UNSAFE"
    RECORD_TOO_LARGE = "RECORD_TOO_LARGE"
    RECORD_CHANGED = "RECORD_CHANGED"
    RECORD_MALFORMED = "RECORD_MALFORMED"


class AnchorError(ValueError):
    """The anchor cannot be written or trusted; ``reason`` is the closed cause."""

    def __init__(self, reason: AnchorRefusal) -> None:
        self.reason = reason
        super().__init__(f"install anchor refused: {reason.value}")


class InstallAnchor(BaseModel):
    """The identity of one installation on its data volume."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    install_id: str = Field(pattern=INSTALL_ID_PATTERN)
    created_utc: str = Field(pattern=CREATED_UTC_PATTERN)
    release: str = Field(pattern=RELEASE_PATTERN)

    @field_validator("created_utc")
    @classmethod
    def _a_real_utc_second(cls, value: str) -> str:
        match = re.fullmatch(CREATED_UTC_PATTERN, value)
        if match is None:
            raise ValueError("created_utc is not YYYY-MM-DDTHH:MM:SSZ in ASCII digits")
        year, month, day, hour, minute, second = (int(part) for part in match.groups())
        datetime(year, month, day, hour, minute, second, tzinfo=UTC)
        return value

    def canonical(self) -> bytes:
        """The exact bytes of ``install.json``."""
        return canonical_bytes(
            {
                "install_id": self.install_id,
                "created_utc": self.created_utc,
                "release": self.release,
            }
        )


def parse_install_anchor(raw: bytes) -> InstallAnchor:
    """The anchor held by ``raw``, which must be its canonical bytes exactly.

    Raises:
        AnchorError: ``RECORD_MALFORMED`` for anything else.
    """
    if type(raw) is not bytes:
        raise AnchorError(AnchorRefusal.RECORD_MALFORMED)
    try:
        value = loads_strict(raw)
        if not isinstance(value, dict) or set(value) != _ANCHOR_MEMBERS:
            raise AnchorError(AnchorRefusal.RECORD_MALFORMED)
        anchor = InstallAnchor.model_validate(value)
    except (CanonicalJsonError, ValidationError):
        raise AnchorError(AnchorRefusal.RECORD_MALFORMED) from None
    if anchor.canonical() != raw:
        raise AnchorError(AnchorRefusal.RECORD_MALFORMED)
    return anchor


# ---------------------------------------------------------------------------
# The file: one atomic first-run write and one strict read
# ---------------------------------------------------------------------------


def _owner(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("owner_uid must be a non-negative native integer")
    return value


def _open_directory(directory: Path, owner_uid: int) -> int:
    """The held data directory: a real directory of the owner that no one else can write."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(directory, flags)
    except OSError:
        raise AnchorError(AnchorRefusal.DIRECTORY_UNSAFE) from None
    try:
        info: os.stat_result | None = os.fstat(descriptor)
    except OSError:
        info = None
    if (
        info is None
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != owner_uid
        or info.st_mode & _FOREIGN_WRITABLE
    ):
        # The held descriptor is closed on every refusal, a failed fstat included.
        os.close(descriptor)
        raise AnchorError(AnchorRefusal.DIRECTORY_UNSAFE)
    return descriptor


def _is_private_file(info: os.stat_result, owner_uid: int) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == owner_uid
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
    )


def _is_private_record(info: os.stat_result, owner_uid: int) -> bool:
    return _is_private_file(info, owner_uid) and info.st_nlink == 1


def _identity(info: os.stat_result) -> tuple[int, int]:
    return (info.st_dev, info.st_ino)


def _entry(name: str, parent: int, refusal: AnchorRefusal) -> os.stat_result | None:
    """The name in the held directory, not followed; None ONLY when no such name exists.

    Raises:
        AnchorError: ``refusal`` for every other failure (a refusal word is never absence).
    """
    try:
        return os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError:
        raise AnchorError(refusal) from None


def _write_all(descriptor: int, payload: bytes) -> None:
    view = memoryview(payload)
    while view:
        written = os.write(descriptor, view)
        if written <= 0:
            raise OSError("short write")
        view = view[written:]


def _filled(descriptor: int, payload: bytes, owner_uid: int) -> tuple[int, int] | None:
    """The identity of the new temporary file once it is private and holds the whole payload;
    None when it is not private or the write failed."""
    try:
        info = os.fstat(descriptor)
        if not _is_private_record(info, owner_uid):
            return None
        _write_all(descriptor, payload)
    except OSError:
        return None
    return _identity(info)


def _fsync_once(descriptor: int) -> None:
    """One ``fsync``; a failure is final (FN23: never retry an fsync, write nothing more)."""
    try:
        os.fsync(descriptor)
    except OSError:
        raise AnchorError(AnchorRefusal.FSYNC_FAILED) from None


def _clear_stale_temp(parent: int, owner_uid: int) -> None:
    """Remove the temporary file an earlier process left; ``install.json`` is absent.

    Only what this writer can leave is removed: a private regular file of the owner with one
    name (a crash before the link, or a failed ``fsync``, whose file is never synced again).

    Raises:
        AnchorError: ``TEMP_PRESENT`` for anything else in its place (left alone), or when the
            name cannot be inspected or removed.
    """
    stale = _entry(ANCHOR_TEMP_NAME, parent, AnchorRefusal.TEMP_PRESENT)
    if stale is None:
        return
    if not _is_private_record(stale, owner_uid):
        raise AnchorError(AnchorRefusal.TEMP_PRESENT)
    try:
        os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
    except OSError:
        raise AnchorError(AnchorRefusal.TEMP_PRESENT) from None


def _write_temp(parent: int, payload: bytes, owner_uid: int) -> tuple[int, int]:
    """Create the private temporary file, fill it and make it durable; its identity."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(ANCHOR_TEMP_NAME, flags, _FILE_MODE, dir_fd=parent)
    except FileExistsError:
        # Created again after the stale file was cleared: another start is writing.
        raise AnchorError(AnchorRefusal.TEMP_PRESENT) from None
    except OSError:
        raise AnchorError(AnchorRefusal.WRITE_FAILED) from None
    try:
        identity = _filled(descriptor, payload, owner_uid)
        if identity is None:
            with contextlib.suppress(OSError):
                os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
            raise AnchorError(AnchorRefusal.WRITE_FAILED)
        _fsync_once(descriptor)
    finally:
        os.close(descriptor)
    return identity


def _remove_own_temp(parent: int, identity: tuple[int, int]) -> None:
    """Remove the temporary name when it still names this writer's file (best effort)."""
    with contextlib.suppress(AnchorError, OSError):
        current = _entry(ANCHOR_TEMP_NAME, parent, AnchorRefusal.WRITE_FAILED)
        if current is not None and _identity(current) == identity:
            os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)


def _publish(parent: int, identity: tuple[int, int]) -> None:
    """Name the synced temporary file ``install.json``, never over an existing name.

    Raises:
        AnchorError: ``ALREADY_PRESENT`` (EEXIST: an anchor appeared after the check; it is
            kept and the own temporary file is removed); ``WRITE_FAILED`` (the link failed, or
            the anchor is published but its temporary name could not be removed: the next read
            removes it, ``_settle_interrupted_publish``); ``RECORD_CHANGED`` (what the link
            named ``install.json`` is not this writer's file: nothing is removed).
    """
    try:
        os.link(
            ANCHOR_TEMP_NAME,
            ANCHOR_NAME,
            src_dir_fd=parent,
            dst_dir_fd=parent,
            follow_symlinks=False,
        )
    except FileExistsError:
        _remove_own_temp(parent, identity)
        raise AnchorError(AnchorRefusal.ALREADY_PRESENT) from None
    except OSError:
        _remove_own_temp(parent, identity)
        raise AnchorError(AnchorRefusal.WRITE_FAILED) from None
    published = _entry(ANCHOR_NAME, parent, AnchorRefusal.RECORD_CHANGED)
    if published is None or _identity(published) != identity:
        raise AnchorError(AnchorRefusal.RECORD_CHANGED)
    try:
        os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
    except OSError:
        raise AnchorError(AnchorRefusal.WRITE_FAILED) from None


def write_install_anchor(directory: Path, anchor: InstallAnchor, *, owner_uid: int) -> None:
    """Write ``install.json`` once, atomically and durably, never over an existing name.

    Raises:
        AnchorError: ``DIRECTORY_UNSAFE``; ``ALREADY_PRESENT`` (an anchor is never replaced,
            even when it appears during the write); ``RECORD_UNSAFE`` (the anchor name cannot
            be inspected); ``TEMP_PRESENT`` (a temporary name this writer did not leave, or one
            created again during the write: nothing of it is removed); ``WRITE_FAILED`` (the
            own temporary file is removed when it is still unpublished); ``RECORD_CHANGED``
            (the link named another file); ``FSYNC_FAILED`` (nothing more is written and no
            fsync is repeated; the durability of the anchor is then unknown).
    """
    owner = _owner(owner_uid)
    if type(anchor) is not InstallAnchor:
        raise TypeError("an InstallAnchor is required")
    payload = anchor.canonical()
    parent = _open_directory(directory, owner)
    try:
        if _entry(ANCHOR_NAME, parent, AnchorRefusal.RECORD_UNSAFE) is not None:
            raise AnchorError(AnchorRefusal.ALREADY_PRESENT)
        _clear_stale_temp(parent, owner)
        identity = _write_temp(parent, payload, owner)
        _publish(parent, identity)
        _fsync_once(parent)
    finally:
        os.close(parent)


def _read_bounded(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = os.read(descriptor, _READ_CHUNK)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        if size > MAX_ANCHOR_BYTES:
            raise AnchorError(AnchorRefusal.RECORD_TOO_LARGE)
        chunks.append(chunk)


def _settle_interrupted_publish(parent: int, record: os.stat_result, owner_uid: int) -> bool:
    """Remove the temporary name of a write that stopped between its link and its removal.

    The name is removed only when the private anchor has exactly two names and the temporary
    name is the other one (same device and inode); the directory is then synced once. False
    when there is nothing to settle (the caller then judges the record as it is).

    Raises:
        AnchorError: ``RECORD_UNSAFE`` when the temporary name cannot be inspected or removed;
            ``FSYNC_FAILED`` (the name is removed; the fsync is not repeated).
    """
    if not _is_private_file(record, owner_uid) or record.st_nlink != _PUBLISHING_LINKS:
        return False
    pending = _entry(ANCHOR_TEMP_NAME, parent, AnchorRefusal.RECORD_UNSAFE)
    if pending is None or _identity(pending) != _identity(record):
        return False
    try:
        os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
    except OSError:
        raise AnchorError(AnchorRefusal.RECORD_UNSAFE) from None
    _fsync_once(parent)
    return True


def _read_stable(descriptor: int, parent: int, owner_uid: int) -> bytes:
    before = os.fstat(descriptor)
    if _settle_interrupted_publish(parent, before, owner_uid):
        before = os.fstat(descriptor)
    if not _is_private_record(before, owner_uid):
        raise AnchorError(AnchorRefusal.RECORD_UNSAFE)
    payload = _read_bounded(descriptor)
    after = os.fstat(descriptor)
    try:
        current = os.stat(ANCHOR_NAME, dir_fd=parent, follow_symlinks=False)
    except OSError:
        raise AnchorError(AnchorRefusal.RECORD_CHANGED) from None
    if (before.st_dev, before.st_ino) != (current.st_dev, current.st_ino) or (
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise AnchorError(AnchorRefusal.RECORD_CHANGED)
    return payload


def _open_record(parent: int) -> int | None:
    """The opened ``install.json``; None only when no such name exists."""
    # O_NONBLOCK: a FIFO in place of the record is refused, never waited on.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        return os.open(ANCHOR_NAME, flags, dir_fd=parent)
    except FileNotFoundError:
        return None
    except OSError:
        raise AnchorError(AnchorRefusal.RECORD_UNSAFE) from None


def read_install_anchor(directory: Path, *, owner_uid: int) -> InstallAnchor | None:
    """The anchor of ``directory``; None ONLY when ``install.json`` does not exist.

    The one write it may make is the removal of the temporary name of an interrupted publish
    (``_settle_interrupted_publish``), followed by one directory fsync.

    Raises:
        AnchorError: ``DIRECTORY_UNSAFE``; ``RECORD_UNSAFE`` (a link, a FIFO, a foreign owner or
            mode, more than one name other than an interrupted publish, or unreadable);
            ``RECORD_TOO_LARGE``; ``RECORD_CHANGED`` (replaced or modified during the read);
            ``RECORD_MALFORMED``; ``FSYNC_FAILED`` (settling an interrupted publish).
    """
    owner = _owner(owner_uid)
    parent = _open_directory(directory, owner)
    try:
        descriptor = _open_record(parent)
        if descriptor is None:
            return None
        try:
            payload = _read_stable(descriptor, parent, owner)
        except OSError:
            raise AnchorError(AnchorRefusal.RECORD_UNSAFE) from None
        finally:
            os.close(descriptor)
    finally:
        os.close(parent)
    return parse_install_anchor(payload)


# ---------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------


class AnchorState(StrEnum):
    """What the volume says about the anchor, against the identifier of the supplied key."""

    ABSENT = "ABSENT"
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"


class VolumeDecision(StrEnum):
    """What start-up does about the anchor (closed)."""

    OK = "OK"
    WRITE_ANCHOR_FIRST_RUN = "WRITE_ANCHOR_FIRST_RUN"
    WRITE_ANCHOR_LEGACY = "WRITE_ANCHOR_LEGACY"
    WRONG_VOLUME_OR_KEY = "WRONG_VOLUME_OR_KEY"
    DATA_VOLUME_MISSING = "DATA_VOLUME_MISSING"
    # An anchor that matches, or a core.db, without the vault: the key of that data is absent.
    VAULT_MISSING = "VAULT_MISSING"
    # The vault alone, without a first-run token: an init that stopped before its anchor.
    INIT_INTERRUPTED = "INIT_INTERRUPTED"


# The decisions that end start-up with EXIT_DATA_VOLUME; nothing is created for any of them.
REFUSING_DECISIONS: Final = frozenset(
    {
        VolumeDecision.WRONG_VOLUME_OR_KEY,
        VolumeDecision.DATA_VOLUME_MISSING,
        VolumeDecision.VAULT_MISSING,
        VolumeDecision.INIT_INTERRUPTED,
    }
)
WRITING_DECISIONS: Final = frozenset(
    {VolumeDecision.WRITE_ANCHOR_FIRST_RUN, VolumeDecision.WRITE_ANCHOR_LEGACY}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class VolumeFacts:
    """What was observed on the data volume before anything is created."""

    anchor: AnchorState
    core_db_present: bool
    vault_present: bool
    first_run_token_present: bool

    def __post_init__(self) -> None:
        if type(self.anchor) is not AnchorState:
            raise TypeError("anchor must be an AnchorState")
        for name in ("core_db_present", "vault_present", "first_run_token_present"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be a native bool")


def anchor_state(anchor: InstallAnchor | None, expected_install_id: str) -> AnchorState:
    """Compare the anchor that was read with the identifier the vault owner derived."""
    if type(expected_install_id) is not str or not re.fullmatch(
        INSTALL_ID_PATTERN, expected_install_id
    ):
        raise ValueError("expected_install_id must be 32 lowercase hex characters")
    if anchor is None:
        return AnchorState.ABSENT
    if type(anchor) is not InstallAnchor:
        raise TypeError("an InstallAnchor or None is required")
    if anchor.install_id == expected_install_id:
        return AnchorState.MATCH
    return AnchorState.MISMATCH


def _keyed_data(facts: VolumeFacts) -> VolumeDecision:
    """A matching anchor or a core.db is data of one key: the vault must be there."""
    if not facts.vault_present:
        return VolumeDecision.VAULT_MISSING
    if facts.anchor is AnchorState.MATCH:
        return VolumeDecision.OK
    return VolumeDecision.WRITE_ANCHOR_LEGACY


def _no_keyed_data(facts: VolumeFacts) -> VolumeDecision:
    """No anchor and no core.db: only the first-run token lets init write the anchor."""
    if facts.first_run_token_present:
        return VolumeDecision.WRITE_ANCHOR_FIRST_RUN
    if facts.vault_present:
        return VolumeDecision.INIT_INTERRUPTED
    return VolumeDecision.DATA_VOLUME_MISSING


def decide(facts: VolumeFacts) -> VolumeDecision:
    """The anchor truth table (FN23). It reads nothing and creates nothing.

    * a mismatched anchor: ``WRONG_VOLUME_OR_KEY``, whatever else is there;
    * a matching anchor or a ``core.db`` without the vault: ``VAULT_MISSING`` (never ``OK``,
      never a legacy write: the key of that data is absent);
    * a matching anchor beside the vault: ``OK``;
    * no anchor beside a ``core.db`` and the vault: a legacy volume, the anchor is written once
      (``WRITE_ANCHOR_LEGACY``), with or without a token;
    * no anchor and no ``core.db``: ``WRITE_ANCHOR_FIRST_RUN`` only with the first-run token
      (whether or not init already created the vault); without it the vault alone is an init
      that stopped before its anchor (``INIT_INTERRUPTED``) and an empty volume is
      ``DATA_VOLUME_MISSING``. A vault alone is not a token.

    Every refusal (``REFUSING_DECISIONS``) ends start-up with ``EXIT_DATA_VOLUME``.
    """
    if type(facts) is not VolumeFacts:
        raise TypeError("VolumeFacts are required")
    if facts.anchor is AnchorState.MISMATCH:
        return VolumeDecision.WRONG_VOLUME_OR_KEY
    if facts.anchor is AnchorState.MATCH or facts.core_db_present:
        return _keyed_data(facts)
    return _no_keyed_data(facts)


# ---------------------------------------------------------------------------
# The mount of the data path
# ---------------------------------------------------------------------------


class MountRefusal(StrEnum):
    """Why the mount of the data path is refused (closed)."""

    PATH_NOT_ABSOLUTE = "PATH_NOT_ABSOLUTE"
    PATH_NOT_NORMALISED = "PATH_NOT_NORMALISED"
    MOUNT_TABLE_MALFORMED = "MOUNT_TABLE_MALFORMED"
    MOUNT_NOT_FOUND = "MOUNT_NOT_FOUND"
    FILE_SYSTEM_NOT_LOCAL_DISK = "FILE_SYSTEM_NOT_LOCAL_DISK"
    # Read-only is the HALTED reason STORE_READONLY of the plan.
    STORE_READONLY = "STORE_READONLY"
    NOBARRIER = "NOBARRIER"
    BARRIER_ZERO = "BARRIER_ZERO"
    DATA_WRITEBACK = "DATA_WRITEBACK"


def _is_nobarrier(word: str) -> bool:
    return word == _NOBARRIER


def _is_barrier_zero(word: str) -> bool:
    """``barrier=<n>`` whose integer value is zero (its digits are checked by ``_options``)."""
    name, separator, value = word.partition("=")
    return name == _BARRIER and bool(separator) and not value.lstrip("0")


def _is_data_writeback(word: str) -> bool:
    return word == _DATA_WRITEBACK


# A refused option of a writable local disk, in the order it is reported.
_REFUSED_OPTIONS: Final = (
    (_is_nobarrier, MountRefusal.NOBARRIER),
    (_is_barrier_zero, MountRefusal.BARRIER_ZERO),
    (_is_data_writeback, MountRefusal.DATA_WRITEBACK),
)


class DataMountAssessment(BaseModel):
    """The mount that holds the data path and why it is refused, if it is."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    path: str
    refusal: MountRefusal | None
    mount_point: str | None = None
    file_system: str | None = None
    mount_options: tuple[str, ...] = ()
    super_options: tuple[str, ...] = ()

    @property
    def accepted(self) -> bool:
        """True only when nothing is refused."""
        return self.refusal is None


class _MalformedOptionsError(ValueError):
    """A mount table line whose option fields do not have the proc(5) shape."""


def _unescaped(raw: bytes) -> str:
    """The kernel's octal escapes undone, then decoded like every path of this process.

    An escape above ``\\377`` is no byte: ``bytes`` raises ValueError, which refuses the table.
    """
    return os.fsdecode(MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), raw))


def _options(field: bytes) -> tuple[str, ...]:
    """The comma-separated words of an option field, the kernel's octal escapes undone.

    The kernel writes each word as a lower-case name, then optionally ``=`` and a value, with
    no raw control byte or blank in it; ``barrier`` takes ASCII decimal digits. Anything else
    makes the line malformed.
    """
    words: list[str] = []
    for raw in field.split(_OPTION_SEPARATOR):
        if not raw or _UNPRINTABLE_OPTION_BYTE.search(raw):
            raise _MalformedOptionsError
        raw_name, separator, raw_value = raw.partition(_OPTION_VALUE)
        name = _unescaped(raw_name)
        if not name or _UPPER_CASE.search(name):
            raise _MalformedOptionsError
        if name == _BARRIER and separator and not _ASCII_DECIMAL.fullmatch(raw_value):
            raise _MalformedOptionsError
        words.append(_unescaped(raw))
    return tuple(words)


def _line_options(line: bytes) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The per-mount options and the super options of one non-empty mount table line."""
    fields = line.split(b" ")
    try:
        separator = fields.index(MOUNTINFO_SEPARATOR, MOUNTINFO_FIRST_SEPARATOR_FIELD)
    except ValueError:
        raise _MalformedOptionsError from None
    tail = fields[separator + 1 :]
    # The super options are the last field the kernel writes: nothing follows them.
    if len(tail) != _TAIL_FIELDS:
        raise _MalformedOptionsError
    mount_options = _options(fields[_MOUNT_OPTIONS_FIELD])
    super_options = _options(tail[_SUPER_OPTIONS_TAIL_FIELD])
    # The kernel writes the access mode first in both fields: exactly one of rw and ro.
    if mount_options[0] not in _ACCESS_MODES or super_options[0] not in _ACCESS_MODES:
        raise _MalformedOptionsError
    return mount_options, super_options


def _option_refusal(
    file_system: str, mount_options: tuple[str, ...], super_options: tuple[str, ...]
) -> MountRefusal | None:
    if file_system not in LOCAL_DISK_FILE_SYSTEMS:
        return MountRefusal.FILE_SYSTEM_NOT_LOCAL_DISK
    words = frozenset(mount_options) | frozenset(super_options)
    if _READ_ONLY in words:
        return MountRefusal.STORE_READONLY
    for refused, refusal in _REFUSED_OPTIONS:
        if any(refused(word) for word in words):
            return refusal
    return None


def _path_refusal(path: str) -> MountRefusal | None:
    """The data path is judged only as a normalised absolute path (``realpath`` gives one)."""
    if type(path) is not str or not path.startswith(ROOT_DIRECTORY):
        return MountRefusal.PATH_NOT_ABSOLUTE
    if path != posixpath.normpath(path) or path.startswith(_DOUBLE_ROOT):
        return MountRefusal.PATH_NOT_NORMALISED
    return None


def assess_data_mount(path: str, mount_table: bytes) -> DataMountAssessment:
    """Judge the mount that holds ``path`` from the bytes of ``/proc/self/mountinfo``.

    ``path`` is the RESOLVED absolute data path (the caller applies ``os.path.realpath``; a
    path with ``.``, ``..``, a doubled or trailing slash is refused, never judged by its
    literal prefix); the mount is the longest mount-point prefix, the last listed of several on
    one point (``trader.store.volume.mount_of``). Nothing is read from the system here.
    """
    if type(mount_table) is not bytes:
        raise TypeError("the mount table must be bytes")
    path_refusal = _path_refusal(path)
    if path_refusal is not None:
        return DataMountAssessment(path=str(path), refusal=path_refusal)
    if _CARRIAGE_RETURN in mount_table:
        return DataMountAssessment(path=path, refusal=MountRefusal.MOUNT_TABLE_MALFORMED)
    try:
        entries = parse_mount_table(mount_table)
        options = tuple(_line_options(line) for line in mount_table.split(b"\n") if line)
    except (StoreError, ValueError):
        # ValueError: _MalformedOptionsError, or an octal escape above \377 in any field (the
        # Store's decoder and ``_unescaped`` both call bytes() on it).
        return DataMountAssessment(path=path, refusal=MountRefusal.MOUNT_TABLE_MALFORMED)
    if len(options) != len(entries):
        return DataMountAssessment(path=path, refusal=MountRefusal.MOUNT_TABLE_MALFORMED)
    found = mount_of(path, entries)
    if found is None:
        return DataMountAssessment(path=path, refusal=MountRefusal.MOUNT_NOT_FOUND)
    # Identity, not equality: two equal lines are two mounts and the last one is on top.
    index = next(number for number, entry in enumerate(entries) if entry is found)
    mount_options, super_options = options[index]
    return DataMountAssessment(
        path=path,
        refusal=_option_refusal(found.file_system, mount_options, super_options),
        mount_point=found.mount_point,
        file_system=found.file_system,
        mount_options=mount_options,
        super_options=super_options,
    )
