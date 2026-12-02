"""Per-database external fsynced anchor, followed by its audited SQL receipt.

An external append can survive a later SQL failure: it is evidence, not an
installed/committed receipt. No cross-file/global sequence or remote anchoring
claim is made. One Store writer owns the fixed per-database file.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.admin.audit.audit import Audit, AuditContext, AuditIntegrityError, now
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_records import GENESIS_HASH, canonical_json, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

MAX_ANCHOR_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class AnchorReceipt:
    database_name: str
    sequence: int
    row_hash: str
    file_sha256: str


def _close_owned_after_failure(descriptor: int) -> None:
    """Only an already-owned fd; an OSError cannot replace the primary failure."""
    try:
        os.close(descriptor)
    except OSError:
        return


def _directory(path: Path) -> int:
    if not path.is_absolute() or ".." in path.parts:
        raise AuditIntegrityError("ANCHOR_DIRECTORY_REFUSED")
    descriptor = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    retained = False
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            previous, descriptor = descriptor, child
            os.close(previous)
        _check_directory(descriptor)
        retained = True
        return descriptor
    finally:
        if not retained:
            _close_owned_after_failure(descriptor)


def _check_directory(descriptor: int) -> None:
    info = os.fstat(descriptor)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise AuditIntegrityError("ANCHOR_DIRECTORY_OWNERSHIP_REFUSED")


def _close_append(descriptor: int | None, parent: int, *, completed: bool) -> None:
    if not completed:
        if descriptor is not None:
            _close_owned_after_failure(descriptor)
        _close_owned_after_failure(parent)
    else:
        try:
            if descriptor is not None:
                os.close(descriptor)
        finally:
            os.close(parent)


def _append(  # noqa: C901, PLR0912 - fixed native contract checks in one atomic operation
    directory: Path,
    database: str,
    sequence: int,
    digest: str,
    timestamp: int,
    observed_hash: Callable[[int], str | None],
) -> tuple[str, str]:
    parent = _directory(directory)
    name = database + ".audit-anchor.jsonl"
    descriptor = None
    completed = False
    try:
        descriptor = os.open(
            name,
            os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=parent,
        )
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise AuditIntegrityError("ANCHOR_FILE_REFUSED")
        if info.st_size > MAX_ANCHOR_BYTES:
            raise AuditIntegrityError("ANCHOR_SIZE_REFUSED")
        data = bytearray()
        while chunk := os.read(descriptor, min(65536, MAX_ANCHOR_BYTES + 1 - len(data))):
            data.extend(chunk)
            if len(data) > MAX_ANCHOR_BYTES:
                raise AuditIntegrityError("ANCHOR_SIZE_REFUSED")
        previous = GENESIS_HASH
        last_sequence = -1
        for line in bytes(data).splitlines(keepends=True):
            if not line.endswith(b"\n"):
                raise AuditIntegrityError("ANCHOR_PARTIAL_RECORD")
            carried = plain_object(loads_strict(line[:-1]))
            if canonical_json(carried).encode("ascii") != line[:-1] or set(carried) != {
                "database_name",
                "sequence",
                "row_hash",
                "ts_utc_ns",
                "prev_hash",
            }:
                raise AuditIntegrityError("ANCHOR_RECORD_REFUSED")
            current = carried["sequence"]
            if (
                carried["database_name"] != database
                or carried["prev_hash"] != previous
                or type(current) is not int
                or current < last_sequence
            ):
                raise AuditIntegrityError("ANCHOR_CHAIN_REFUSED")
            if carried["row_hash"] != observed_hash(current):
                raise AuditIntegrityError("ANCHOR_DATABASE_HISTORY_CHANGED")
            previous = hashlib.sha256(line).hexdigest()
            last_sequence = current
        if sequence < last_sequence:
            raise AuditIntegrityError("ANCHOR_DATABASE_REGRESSED")
        line = (
            canonical_json(
                {
                    "database_name": database,
                    "sequence": sequence,
                    "row_hash": digest,
                    "ts_utc_ns": timestamp,
                    "prev_hash": previous,
                }
            ).encode("ascii")
            + b"\n"
        )
        if len(data) + len(line) > MAX_ANCHOR_BYTES:
            raise AuditIntegrityError("ANCHOR_SIZE_REFUSED")
        view = memoryview(line)
        while view:
            count = os.write(descriptor, view)
            if count <= 0:
                raise OSError("anchor short write")
            view = view[count:]
        os.fsync(descriptor)
        os.fsync(parent)
        result = name, hashlib.sha256(bytes(data) + line).hexdigest()
        completed = True
        return result
    finally:
        _close_append(descriptor, parent, completed=completed)


class Anchor:
    def __init__(self, owner: WriterThread, directory: Path) -> None:
        self.owner, self.directory = owner, directory

    def save(self, *, full: bool = True) -> AnchorReceipt:
        if type(full) is not bool:
            raise AuditIntegrityError("ANCHOR_VERIFY_MODE_REFUSED")

        def write(writer: WriterConnection) -> AnchorReceipt:
            audit = Audit(writer, self.owner.clock)
            head = audit.verify() if full else audit.verify_new()
            timestamp = now(self.owner.clock)

            def observed_hash(sequence: int) -> str | None:
                if sequence == 0:
                    return GENESIS_HASH
                rows = writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (sequence,))
                return rows[0][0] if rows and type(rows[0][0]) is str else None

            name, digest = _append(
                self.directory,
                head.database_name,
                head.sequence,
                head.row_hash,
                timestamp,
                observed_hash,
            )
            receipt = AnchorReceipt(head.database_name, head.sequence, head.row_hash, digest)
            with writer.transaction():
                logged = audit.append_pending(
                    "AUDIT_ANCHOR",
                    {
                        "database_name": head.database_name,
                        "sequence": head.sequence,
                        "row_hash": head.row_hash,
                        "file_sha256": digest,
                    },
                    AuditContext("SYSTEM", "audit.anchor"),
                )
                writer.execute(
                    (
                        "INSERT INTO audit_anchor(anchor_id,database_name,anchored_seq,anc"
                        "hored_hash,file_name,file_sha256,ts_utc_ns,audit_seq) VALUES(?,?,"
                        "?,?,?,?,?,?)"
                    ),
                    (
                        hashlib.sha256(
                            canonical_json(
                                {
                                    "database": head.database_name,
                                    "sequence": head.sequence,
                                    "hash": head.row_hash,
                                }
                            ).encode("ascii")
                        ).hexdigest(),
                        head.database_name,
                        head.sequence,
                        head.row_hash,
                        name,
                        digest,
                        timestamp,
                        logged.sequence,
                    ),
                )
            return receipt

        return self.owner.call(write)
