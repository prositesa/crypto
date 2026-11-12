"""The data-volume anchor ``install.json`` and the mount options of the data path (FN23).

Owner document: the Phase 19 plan, task FN23 (data-volume anchor, exit 78
    WRONG_VOLUME_OR_KEY / DATA_VOLUME_MISSING, the /data mount rules); research/runtime.md
    DB-01, DB-09, DB-10 (which file systems hold a database).

A bounded, pure component: nothing here is wired into the service, the Store or an exit path.

* ``InstallAnchor`` is the record ``{install_id, created_utc, release}``. Its file form is the
  canonical JSON of exactly those three members and nothing else (no newline); a file with any
  other bytes is refused.
* ``derive_install_id`` is the first 32 hex characters of HKDF-SHA256 (RFC 5869, no salt, info
  ``trader-install-id-v1``) over key material that the CALLER supplies as bytes. This module
  never opens a vault or a key file. The identifier is a public label of one installation: it
  names the pair (volume, key), it authorizes nothing and it signs nothing. The import contracts
  keep the KDF library inside ``trader.admin`` (AR-B-01-VAULT-PRIMITIVES, SCOPE-CRED), so the
  two RFC 5869 steps are written here over ``hashlib.sha256`` and pinned by the RFC vectors.
* ``write_install_anchor`` writes the record once: a private temporary file (``O_EXCL``, mode
  0600), one ``fsync``, a rename onto ``install.json`` and one ``fsync`` of the directory. An
  ``fsync`` is NEVER repeated: after a failed one nothing more is written (not even the removal
  of the temporary file) and ``FSYNC_FAILED`` is raised. An existing anchor is never replaced.
* ``read_install_anchor`` returns None only when ``install.json`` is absent; everything else
  that is not one stable, private, canonical record is refused.
* ``decide`` is the truth table of the anchor over explicit facts. It creates nothing.
* ``assess_data_mount`` judges the mount of the data path from ``/proc/self/mountinfo`` bytes
  that the caller supplies: ext4, xfs or btrfs only; never read-only; never ``nobarrier``,
  ``barrier=0`` or ``data=writeback``. An option is compared as a whole comma-separated word, so
  ``errors=remount-ro`` is not ``ro``. The Store's ``MountEntry`` carries no options, so the
  per-mount options (field 6 of proc(5)) and the super options (the third field after the
  hyphen) are read here from the same bytes, line by line beside ``parse_mount_table``.
"""

import contextlib
import hashlib
import os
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
# The plan's exit value of the two refusals (sysexits EX_CONFIG; the service's EXIT_CONFIG).
EXIT_DATA_VOLUME: Final = 78

INSTALL_ID_INFO: Final = b"trader-install-id-v1"
INSTALL_ID_HEX_CHARS: Final = 32
INSTALL_ID_PATTERN: Final = r"^[0-9a-f]{32}$"
# The vault key of the program (trader.admin.vault.vaultkey.KEY_BYTES).
KEY_MATERIAL_BYTES: Final = 32
CREATED_UTC_PATTERN: Final = r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z$"
RELEASE_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$"
# A canonical anchor is about 110 bytes; anything larger is not this record.
MAX_ANCHOR_BYTES: Final = 512

_SHA256_BLOCK_BYTES: Final = 64
_SHA256_DIGEST_BYTES: Final = 32
_INNER_PAD: Final = 0x36
_OUTER_PAD: Final = 0x5C
_FILE_MODE: Final = 0o600
_FOREIGN_WRITABLE: Final = 0o022
_READ_CHUNK: Final = 4096
# proc(5): "(6) mount options", zero-based; the super options are the third field after the hyphen.
_MOUNT_OPTIONS_FIELD: Final = 5
_SUPER_OPTIONS_TAIL_FIELD: Final = 2
_OPTION_SEPARATOR: Final = b","
_READ_WRITE: Final = "rw"
_READ_ONLY: Final = "ro"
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
            raise ValueError("created_utc is not YYYY-MM-DDTHH:MM:SSZ")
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
# The install identifier (RFC 5869 over SHA-256; RFC 2104 for the keyed hash)
# ---------------------------------------------------------------------------


def _keyed_sha256(key: bytes, message: bytes) -> bytes:
    """RFC 2104 with SHA-256 (pinned by the RFC 4231 vectors in the tests)."""
    if len(key) > _SHA256_BLOCK_BYTES:
        key = hashlib.sha256(key).digest()
    block = key.ljust(_SHA256_BLOCK_BYTES, b"\x00")
    inner = hashlib.sha256(bytes(byte ^ _INNER_PAD for byte in block) + message).digest()
    return hashlib.sha256(bytes(byte ^ _OUTER_PAD for byte in block) + inner).digest()


def _hkdf_sha256_first_block(key_material: bytes, info: bytes) -> bytes:
    """RFC 5869 without a salt: extract, then the first expand block T(1) (32 bytes)."""
    pseudo_random = _keyed_sha256(bytes(_SHA256_DIGEST_BYTES), key_material)
    return _keyed_sha256(pseudo_random, info + b"\x01")


def derive_install_id(key_material: bytes) -> str:
    """The first 32 hex characters of HKDF-SHA256(key material, info ``trader-install-id-v1``).

    The caller supplies the 32 bytes; nothing is read from a file and nothing is kept.

    Raises:
        TypeError: ``key_material`` is not ``bytes``.
        ValueError: it is not exactly 32 bytes.
    """
    if type(key_material) is not bytes:
        raise TypeError("key material must be bytes")
    if len(key_material) != KEY_MATERIAL_BYTES:
        raise ValueError("key material must be exactly 32 bytes")
    return _hkdf_sha256_first_block(key_material, INSTALL_ID_INFO).hex()[:INSTALL_ID_HEX_CHARS]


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
    info = os.fstat(descriptor)
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != owner_uid
        or info.st_mode & _FOREIGN_WRITABLE
    ):
        os.close(descriptor)
        raise AnchorError(AnchorRefusal.DIRECTORY_UNSAFE)
    return descriptor


def _is_private_record(info: os.stat_result, owner_uid: int) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == owner_uid
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
        and info.st_nlink == 1
    )


def _present(name: str, parent: int) -> bool:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _write_all(descriptor: int, payload: bytes) -> None:
    view = memoryview(payload)
    while view:
        written = os.write(descriptor, view)
        if written <= 0:
            raise OSError("short write")
        view = view[written:]


def _filled(descriptor: int, payload: bytes, owner_uid: int) -> bool:
    """True when the new temporary file is private and holds the whole payload."""
    try:
        if not _is_private_record(os.fstat(descriptor), owner_uid):
            return False
        _write_all(descriptor, payload)
    except OSError:
        return False
    return True


def _fsync_once(descriptor: int) -> None:
    """One ``fsync``; a failure is final (FN23: never retry an fsync, write nothing more)."""
    try:
        os.fsync(descriptor)
    except OSError:
        raise AnchorError(AnchorRefusal.FSYNC_FAILED) from None


def _write_temp(parent: int, payload: bytes, owner_uid: int) -> None:
    """Create the private temporary file, fill it and make it durable."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(ANCHOR_TEMP_NAME, flags, _FILE_MODE, dir_fd=parent)
    except FileExistsError:
        raise AnchorError(AnchorRefusal.TEMP_PRESENT) from None
    except OSError:
        raise AnchorError(AnchorRefusal.WRITE_FAILED) from None
    try:
        if not _filled(descriptor, payload, owner_uid):
            with contextlib.suppress(OSError):
                os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
            raise AnchorError(AnchorRefusal.WRITE_FAILED)
        _fsync_once(descriptor)
    finally:
        os.close(descriptor)


def write_install_anchor(directory: Path, anchor: InstallAnchor, *, owner_uid: int) -> None:
    """Write ``install.json`` once, atomically and durably.

    Raises:
        AnchorError: ``DIRECTORY_UNSAFE``; ``ALREADY_PRESENT`` (an anchor is never replaced);
            ``TEMP_PRESENT`` (an earlier write did not finish: nothing is removed or reused);
            ``WRITE_FAILED`` (the own temporary file is removed); ``FSYNC_FAILED`` (nothing more
            is written and no fsync is repeated; the durability of the anchor is then unknown).
    """
    owner = _owner(owner_uid)
    if type(anchor) is not InstallAnchor:
        raise TypeError("an InstallAnchor is required")
    payload = anchor.canonical()
    parent = _open_directory(directory, owner)
    try:
        if _present(ANCHOR_NAME, parent):
            raise AnchorError(AnchorRefusal.ALREADY_PRESENT)
        _write_temp(parent, payload, owner)
        try:
            os.replace(ANCHOR_TEMP_NAME, ANCHOR_NAME, src_dir_fd=parent, dst_dir_fd=parent)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(ANCHOR_TEMP_NAME, dir_fd=parent)
            raise AnchorError(AnchorRefusal.WRITE_FAILED) from None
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


def _read_stable(descriptor: int, parent: int, owner_uid: int) -> bytes:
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

    Raises:
        AnchorError: ``DIRECTORY_UNSAFE``; ``RECORD_UNSAFE`` (a link, a FIFO, a foreign owner or
            mode, more than one name, or unreadable); ``RECORD_TOO_LARGE``; ``RECORD_CHANGED``
            (replaced or modified during the read); ``RECORD_MALFORMED``.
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


# The two decisions that end start-up with EXIT_DATA_VOLUME; nothing is created for either.
REFUSING_DECISIONS: Final = frozenset(
    {VolumeDecision.WRONG_VOLUME_OR_KEY, VolumeDecision.DATA_VOLUME_MISSING}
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
    """Compare the anchor that was read with the identifier derived from the supplied key."""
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


def decide(facts: VolumeFacts) -> VolumeDecision:
    """The anchor truth table (FN23). It reads nothing and creates nothing.

    * a mismatched anchor: ``WRONG_VOLUME_OR_KEY``, whatever else is there;
    * a matching anchor: ``OK``;
    * no anchor beside a ``core.db``: a legacy volume, the anchor is written once
      (``WRITE_ANCHOR_LEGACY``), with or without a token;
    * no anchor and no ``core.db``: ``WRITE_ANCHOR_FIRST_RUN`` only with the first-run token;
      without it ``DATA_VOLUME_MISSING`` and nothing is created. A vault alone is not a token.
    """
    if type(facts) is not VolumeFacts:
        raise TypeError("VolumeFacts are required")
    if facts.anchor is AnchorState.MISMATCH:
        return VolumeDecision.WRONG_VOLUME_OR_KEY
    if facts.anchor is AnchorState.MATCH:
        return VolumeDecision.OK
    if facts.core_db_present:
        return VolumeDecision.WRITE_ANCHOR_LEGACY
    if facts.first_run_token_present:
        return VolumeDecision.WRITE_ANCHOR_FIRST_RUN
    return VolumeDecision.DATA_VOLUME_MISSING


# ---------------------------------------------------------------------------
# The mount of the data path
# ---------------------------------------------------------------------------


class MountRefusal(StrEnum):
    """Why the mount of the data path is refused (closed)."""

    PATH_NOT_ABSOLUTE = "PATH_NOT_ABSOLUTE"
    MOUNT_TABLE_MALFORMED = "MOUNT_TABLE_MALFORMED"
    MOUNT_NOT_FOUND = "MOUNT_NOT_FOUND"
    FILE_SYSTEM_NOT_LOCAL_DISK = "FILE_SYSTEM_NOT_LOCAL_DISK"
    # Read-only is the HALTED reason STORE_READONLY of the plan.
    STORE_READONLY = "STORE_READONLY"
    NOBARRIER = "NOBARRIER"
    BARRIER_ZERO = "BARRIER_ZERO"
    DATA_WRITEBACK = "DATA_WRITEBACK"


# A refused option of a writable local disk, in the order it is reported.
_REFUSED_OPTIONS: Final = (
    ("nobarrier", MountRefusal.NOBARRIER),
    ("barrier=0", MountRefusal.BARRIER_ZERO),
    ("data=writeback", MountRefusal.DATA_WRITEBACK),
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


def _options(field: bytes) -> tuple[str, ...]:
    """The comma-separated words of an option field, the kernel's octal escapes undone."""
    words = field.split(_OPTION_SEPARATOR)
    if not all(words):
        raise _MalformedOptionsError
    return tuple(
        os.fsdecode(MOUNTINFO_ESCAPE.sub(lambda match: bytes([int(match[1], OCTAL_BASE)]), word))
        for word in words
    )


def _line_options(line: bytes) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The per-mount options and the super options of one non-empty mount table line."""
    fields = line.split(b" ")
    try:
        separator = fields.index(MOUNTINFO_SEPARATOR, MOUNTINFO_FIRST_SEPARATOR_FIELD)
    except ValueError:
        raise _MalformedOptionsError from None
    tail = fields[separator + 1 :]
    if len(tail) <= _SUPER_OPTIONS_TAIL_FIELD:
        raise _MalformedOptionsError
    mount_options = _options(fields[_MOUNT_OPTIONS_FIELD])
    # The kernel writes the access mode first: exactly one of rw and ro.
    if mount_options[0] not in {_READ_WRITE, _READ_ONLY}:
        raise _MalformedOptionsError
    return mount_options, _options(tail[_SUPER_OPTIONS_TAIL_FIELD])


def _option_refusal(
    file_system: str, mount_options: tuple[str, ...], super_options: tuple[str, ...]
) -> MountRefusal | None:
    if file_system not in LOCAL_DISK_FILE_SYSTEMS:
        return MountRefusal.FILE_SYSTEM_NOT_LOCAL_DISK
    words = frozenset(mount_options) | frozenset(super_options)
    if _READ_ONLY in words:
        return MountRefusal.STORE_READONLY
    for word, refusal in _REFUSED_OPTIONS:
        if word in words:
            return refusal
    return None


def assess_data_mount(path: str, mount_table: bytes) -> DataMountAssessment:
    """Judge the mount that holds ``path`` from the bytes of ``/proc/self/mountinfo``.

    ``path`` is the RESOLVED absolute data path (the caller applies ``os.path.realpath``); the
    mount is the longest mount-point prefix, the last listed of several on one point
    (``trader.store.volume.mount_of``). Nothing is read from the system here.
    """
    if type(mount_table) is not bytes:
        raise TypeError("the mount table must be bytes")
    if type(path) is not str or not path.startswith(ROOT_DIRECTORY):
        return DataMountAssessment(path=str(path), refusal=MountRefusal.PATH_NOT_ABSOLUTE)
    try:
        entries = parse_mount_table(mount_table)
        options = tuple(_line_options(line) for line in mount_table.split(b"\n") if line)
    except (StoreError, _MalformedOptionsError):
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
