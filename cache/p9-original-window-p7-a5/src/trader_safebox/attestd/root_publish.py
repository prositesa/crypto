"""Root-only public step-8 publication; no signer, vault/key FD or arbitrary path.

Invoked by the original Root slot owner from its actual confirmed immutable venv.
Inputs are retained STATE/archive/MANIFEST FDs and one sealed public reply FD.
The native Root client already authenticated that reply's actual UID1010 child.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from trader_safebox.attestd.confirmed_slot import (
    RELEASES,
    STATE,
    _current,
    _directory,
    _held,
    _private_mount,
    _public,
    decode,
    snapshot,
    source_record,
    state_record,
)
from trader_safebox.attestd.export import (
    MAX_ARCHIVE_BYTES,
    MAX_MANIFEST_BYTES,
    SignedExport,
    _public_der,
    canonical_statement,
    publish_export,
)
from trader_safebox.attestd.export_owner import RESULT_FORMAT, ExportOwnerError

if TYPE_CHECKING:
    from collections.abc import Sequence

_MAX_REPLY: Final = 65536
_MOUNT_PREFIX: Final = 6
_CLI_WORDS: Final = 5
_HEX_SIGNATURE: Final = re.compile(r"[0-9a-f]{128}")
_PUBLIC: Final = (Path("/data/sb-active"), Path("/run/trader-sbrel"))
_FIELDS: Final = frozenset(
    {
        "format",
        "operation_id",
        "confirmation_sha256",
        "statement",
        "signature_hex",
        "approval_pub_pem",
        "approval_sha256",
    }
)
_SEALS: Final = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


def _reply(descriptor: int) -> dict[str, object]:
    info = os.fstat(descriptor)
    if (
        not stat.S_ISREG(info.st_mode)
        or not 0 < info.st_size <= _MAX_REPLY
        or fcntl.fcntl(descriptor, fcntl.F_GET_SEALS) & _SEALS != _SEALS
    ):
        raise ExportOwnerError("EXPORT_PUBLIC_REPLY_FD_REFUSED")
    raw = os.pread(descriptor, _MAX_REPLY + 1, 0)
    value = decode(raw)
    if (
        set(value) != _FIELDS
        or value["format"] != RESULT_FORMAT
        or any(type(value[name]) is not str for name in _FIELDS)
    ):
        raise ExportOwnerError("EXPORT_PUBLIC_REPLY_REFUSED")
    return value


def _mounts() -> None:
    raw = Path("/proc/self/mountinfo").read_bytes()
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ExportOwnerError("EXPORT_PUBLIC_MOUNT_REFUSED")
    for path in _PUBLIC:
        rows = [
            fields
            for fields in (line.split() for line in raw.splitlines())
            if len(fields) > _MOUNT_PREFIX and fields[4] == str(path).encode("ascii")
        ]
        if len(rows) != 1 or b"rw" not in rows[0][5].split(b","):
            raise ExportOwnerError("EXPORT_PUBLIC_RW_MOUNT_REQUIRED")
        _directory(path, frozenset({0o755}))


def publish(descriptors: tuple[int, int, int, int]) -> None:
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise ExportOwnerError("EXPORT_PUBLIC_ROOT_REQUIRED")
    _private_mount()
    _mounts()
    state_fd, archive_fd, manifest_fd, reply_fd = descriptors
    raw_state, state_identity = _held(state_fd, STATE, 0o400, _MAX_REPLY)
    state = state_record(raw_state)
    sv = state["confirmed"]
    if type(sv) is not str or state["pending"] is not None or state["tries"] != 0:
        raise ExportOwnerError("EXPORT_PUBLIC_CONFIRMED_REQUIRED")
    current = _current(sv)
    slot = RELEASES / sv
    _directory(slot, frozenset({0o755}))
    raw_source = _public(slot / "release.json")
    source = source_record(raw_source)
    if source["sv"] != sv:
        raise ExportOwnerError("EXPORT_PUBLIC_SOURCE_DIFFERS")
    archive, archive_identity = _held(archive_fd, slot / "release.tar", 0o444, MAX_ARCHIVE_BYTES)
    manifest, manifest_identity = _held(
        manifest_fd, slot / "MANIFEST.toml", 0o444, MAX_MANIFEST_BYTES
    )
    result = _reply(reply_fd)
    if result["confirmation_sha256"] != hashlib.sha256(raw_state).hexdigest():
        raise ExportOwnerError("EXPORT_PUBLIC_CONFIRMATION_DIFFERS")
    statement = cast("str", result["statement"]).encode("ascii")
    identity = decode(statement)
    sequence = identity.get("seq")
    if type(sequence) is not int or statement != canonical_statement(
        sv, cast("str", source["archive_sha256"]), sequence
    ):
        raise ExportOwnerError("EXPORT_PUBLIC_STATEMENT_DIFFERS")
    signature_hex = cast("str", result["signature_hex"])
    if _HEX_SIGNATURE.fullmatch(signature_hex) is None:
        raise ExportOwnerError("EXPORT_PUBLIC_SIGNATURE_REFUSED")
    signature = bytes.fromhex(signature_hex)
    pem = cast("str", result["approval_pub_pem"]).encode("ascii")
    der = _public_der(pem)
    if hashlib.sha256(der).hexdigest() != result["approval_sha256"]:
        raise ExportOwnerError("EXPORT_PUBLIC_KEY_DIFFERS")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415 -- Crypto loads only at the public signature operation boundary.

    Ed25519PublicKey.from_public_bytes(der[-32:]).verify(signature, statement)
    if (
        hashlib.sha256(archive).hexdigest() != source["archive_sha256"]
        or hashlib.sha256(manifest).hexdigest() != source["manifest_sha256"]
    ):
        raise ExportOwnerError("EXPORT_PUBLIC_MANIFEST_DIFFERS")
    if (
        _current(sv) != current
        or snapshot(os.fstat(state_fd)) != state_identity
        or snapshot(STATE.lstat()) != state_identity
        or snapshot(os.fstat(archive_fd)) != archive_identity
        or snapshot((slot / "release.tar").lstat()) != archive_identity
        or snapshot(os.fstat(manifest_fd)) != manifest_identity
        or snapshot((slot / "MANIFEST.toml").lstat()) != manifest_identity
        or _public(slot / "release.json") != raw_source
    ):
        raise ExportOwnerError("EXPORT_PUBLIC_SLOT_CHANGED")
    export = SignedExport(
        archive,
        manifest,
        statement,
        signature,
        pem,
        (result["approval_sha256"] + "\n").encode("ascii"),
    )
    nonce = cast("str", result["operation_id"])
    for folder in _PUBLIC:
        publish_export(folder, export, nonce=nonce, security_event=lambda _code: None)


def main(argv: Sequence[str] | None = None) -> int:
    words = tuple(sys.argv[1:] if argv is None else argv)
    if (
        len(words) != _CLI_WORDS
        or words[0] != "publish"
        or any(re.fullmatch(r"[0-9]{1,8}", value) is None for value in words[1:])
    ):
        return 78
    try:
        publish(cast("tuple[int, int, int, int]", tuple(int(value) for value in words[1:])))
    except Exception:  # noqa: BLE001 -- Never echo native/crypto/input bytes from this Root CLI.
        return 78
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
