"""Actual Root-confirmed slot inputs from fixed protected paths and held public FDs.

Root writes STATE only after its owned installed child and local start check.
INIT/BoundState and IMAGE bootstrap census are never confirmation substitutes.
This reader owns no key/socket/FD: the native transport closes its received FDs.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from trader_safebox.attestd.export import MAX_ARCHIVE_BYTES, MAX_MANIFEST_BYTES
from trader_safebox.attestd.export_owner import ConfirmedSlot, ExportOwnerError

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from trader_safebox.gate.admission import AcceptedConnection

RELEASES: Final = Path("/data/sb/releases")
STATE: Final = RELEASES / "STATE"
_SV: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_HEAD: Final = re.compile(r"[0-9a-f]{40}")
_SMALL: Final = 65536
_MOUNT_PREFIX: Final = 6
_HELD_FILES: Final = 3
_STATE_FIELDS: Final = frozenset({"confirmed", "previous", "pending", "tries"})
_SOURCE_FIELDS: Final = frozenset(
    {"format", "sv", "source_head", "source_sha256", "archive_sha256", "manifest_sha256"}
)


def canonical(value: Mapping[str, object]) -> bytes:
    return (
        json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise ExportOwnerError("EXPORT_SLOT_JSON_REFUSED")
        result[name] = value
    return result


def _number(_value: str) -> object:
    raise ExportOwnerError("EXPORT_SLOT_JSON_REFUSED")


def decode(raw: bytes) -> dict[str, object]:
    if not 0 < len(raw) <= _SMALL:
        raise ExportOwnerError("EXPORT_SLOT_JSON_REFUSED")
    try:
        value = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ExportOwnerError("EXPORT_SLOT_JSON_REFUSED") from None
    if type(value) is not dict or canonical(value) != raw:
        raise ExportOwnerError("EXPORT_SLOT_JSON_REFUSED")
    return cast("dict[str, object]", value)


def state_record(raw: bytes) -> dict[str, object]:
    value = decode(raw)
    if set(value) != _STATE_FIELDS or type(value["tries"]) is not int or value["tries"] < 0:
        raise ExportOwnerError("EXPORT_SLOT_STATE_REFUSED")
    for name in ("confirmed", "previous", "pending"):
        item = value[name]
        if item is not None and (type(item) is not str or _SV.fullmatch(item) is None):
            raise ExportOwnerError("EXPORT_SLOT_STATE_REFUSED")
    return value


def source_record(raw: bytes) -> dict[str, object]:
    value = decode(raw)
    if (
        set(value) != _SOURCE_FIELDS
        or value["format"] != "trader.sbox-bootstrap-release.v1"
        or type(value["sv"]) is not str
        or _SV.fullmatch(value["sv"]) is None
        or type(value["source_head"]) is not str
        or _HEAD.fullmatch(value["source_head"]) is None
        or any(
            type(value[name]) is not str or _SHA.fullmatch(cast("str", value[name])) is None
            for name in ("source_sha256", "archive_sha256", "manifest_sha256")
        )
    ):
        raise ExportOwnerError("EXPORT_SLOT_SOURCE_REFUSED")
    return value


def snapshot(info: os.stat_result) -> tuple[int, ...]:
    # Read access time is not a write/custody change.
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory(path: Path, modes: frozenset[int]) -> None:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) not in modes
    ):
        raise ExportOwnerError("EXPORT_SLOT_DIRECTORY_REFUSED")


def _private_mount() -> None:
    raw = Path("/proc/self/mountinfo").read_bytes()
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ExportOwnerError("EXPORT_SLOT_MOUNT_REFUSED")
    rows = [
        fields
        for fields in (line.split() for line in raw.splitlines())
        if len(fields) > _MOUNT_PREFIX and fields[4] == b"/data/sb"
    ]
    if len(rows) != 1 or b"rw" not in rows[0][5].split(b","):
        raise ExportOwnerError("EXPORT_SLOT_MOUNT_REFUSED")
    _directory(Path("/data/sb"), frozenset({0o755}))
    _directory(RELEASES, frozenset({0o711}))


def _held(descriptor: int, path: Path, mode: int, maximum: int) -> tuple[bytes, tuple[int, ...]]:
    before = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_uid, before.st_gid, before.st_nlink) != (0, 0, 1)
        or stat.S_IMODE(before.st_mode) != mode
        or flags & os.O_ACCMODE != os.O_RDONLY
        or flags & getattr(os, "O_PATH", 0)
        or not 0 < before.st_size <= maximum
        or Path(f"/proc/self/fd/{descriptor}").readlink() != path
        or snapshot(path.lstat()) != snapshot(before)
    ):
        raise ExportOwnerError("EXPORT_SLOT_FD_REFUSED")
    data = bytearray()
    while len(data) <= maximum:
        piece = os.pread(descriptor, min(65536, maximum + 1 - len(data)), len(data))
        if not piece:
            break
        data.extend(piece)
    identity = snapshot(before)
    if (
        len(data) != before.st_size
        or snapshot(os.fstat(descriptor)) != identity
        or snapshot(path.lstat()) != identity
    ):
        raise ExportOwnerError("EXPORT_SLOT_FD_CHANGED")
    return bytes(data), identity


def _public(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        return _held(descriptor, path, 0o444, _SMALL)[0]
    finally:
        os.close(descriptor)


def _current(sv: str) -> tuple[int, ...]:
    path = RELEASES / "current"
    info = path.lstat()
    if not stat.S_ISLNK(info.st_mode) or info.st_uid != 0 or path.readlink() != Path(sv):
        raise ExportOwnerError("EXPORT_SLOT_CURRENT_REFUSED")
    return snapshot(info)


class RootConfirmedSlotReader:
    """The concrete native fixed-path reader used by the normal bound SafeBox."""

    def __init__(self) -> None:
        self._charter_identity: (
            tuple[str, tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]] | None
        ) = None

    def charter_current(self) -> bool:
        """Recheck the same actual protected slot after the confirmation exchange."""
        identity = self._charter_identity
        if identity is None:
            return False
        sv, state, current, archive, manifest = identity
        try:
            return (
                snapshot(STATE.lstat()) == state
                and _current(sv) == current
                and snapshot((RELEASES / sv / "release.tar").lstat()) == archive
                and snapshot((RELEASES / sv / "MANIFEST.toml").lstat()) == manifest
            )
        except (OSError, ExportOwnerError):
            return False

    @contextmanager
    def confirmed(
        self,
        lease: AcceptedConnection,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
    ) -> Iterator[ConfirmedSlot]:
        with self._confirmed(lease, payload, descriptors, verb="release.export") as slot:
            yield slot

    @contextmanager
    def confirmed_charter(
        self,
        lease: AcceptedConnection,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
    ) -> Iterator[ConfirmedSlot]:
        """The same actual confirmed slot for the distinct charter read owner."""
        with self._confirmed(lease, payload, descriptors, verb="charter.confirm") as slot:
            yield slot

    @contextmanager
    def _confirmed(
        self,
        lease: AcceptedConnection,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
        *,
        verb: str,
    ) -> Iterator[ConfirmedSlot]:
        del payload  # Correlation is checked by ExportOwner; never source eligibility.
        lease.require_verb(verb)
        if lease.uid != 0 or lease.pid <= 0 or len(descriptors) != _HELD_FILES:
            raise ExportOwnerError("EXPORT_SLOT_ROOT_REFUSED")
        _private_mount()
        raw_state, state_identity = _held(descriptors[0], STATE, 0o400, _SMALL)
        state = state_record(raw_state)
        sv = state["confirmed"]
        if type(sv) is not str or state["pending"] is not None or state["tries"] != 0:
            raise ExportOwnerError("EXPORT_SLOT_NOT_CONFIRMED")
        slot = RELEASES / sv
        _directory(slot, frozenset({0o755}))
        current = _current(sv)
        archive_path, manifest_path = slot / "release.tar", slot / "MANIFEST.toml"
        archive, archive_identity = _held(descriptors[1], archive_path, 0o444, MAX_ARCHIVE_BYTES)
        manifest, manifest_identity = _held(
            descriptors[2], manifest_path, 0o444, MAX_MANIFEST_BYTES
        )
        raw_source = _public(slot / "release.json")
        source = source_record(raw_source)
        if source["sv"] != sv or hashlib.sha256(manifest).hexdigest() != source["manifest_sha256"]:
            raise ExportOwnerError("EXPORT_SLOT_SOURCE_DIFFERS")
        # Inner archive validation and its physical digest are produced once by
        # the unchanged signer. It compares that signed digest to this distinct
        # Root-confirmed protected source record before returning public metadata.
        yield ConfirmedSlot(
            sv,
            archive,
            manifest,
            cast("str", source["archive_sha256"]),
            hashlib.sha256(raw_state).hexdigest(),
        )
        lease.require_verb(verb)
        if (
            snapshot(os.fstat(descriptors[0])) != state_identity
            or snapshot(STATE.lstat()) != state_identity
            or snapshot(os.fstat(descriptors[1])) != archive_identity
            or snapshot(archive_path.lstat()) != archive_identity
            or snapshot(os.fstat(descriptors[2])) != manifest_identity
            or snapshot(manifest_path.lstat()) != manifest_identity
            or _current(sv) != current
            or _public(slot / "release.json") != raw_source
        ):
            raise ExportOwnerError("EXPORT_SLOT_CHANGED_DURING_JOB")
        if verb == "charter.confirm":
            self._charter_identity = (
                sv,
                state_identity,
                current,
                archive_identity,
                manifest_identity,
            )
