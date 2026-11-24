"""Actual E5 FULL SQL replay, audit fences and idempotent historical stages.

The accepted L0 merge supplies validation and coalescing. Unknown/broken facts
stay fenced, never NOT_SENT or an invented native result. No send is replayed.
Recovery owns verification queries and the entry gate. JournalArchive below
closes only verified filesystem history; it grants no dispatch or readiness.
"""

from __future__ import annotations

import hashlib
import os
import stat
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from trader.admin.audit.audit import Audit, AuditContext, now
from trader.execution.ejournal import (
    BOOT,
    MERGED_RESERVE_BYTES,
    MIB,
    EmergencyJournal,
    JournalCustody,
    StateDirectory,
)
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import (
    DispatchRecord,
    EjKind,
    EjReplayRow,
    EjRow,
    SinkFailureError,
    ej_chain_verify,
    ej_merge,
    ej_replay,
)
from trader_domain.risk_records import GENESIS_HASH, canonical_json, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_journal import JournalReplay


@dataclass(frozen=True, slots=True)
class ReplayResult:
    audit_rows_added: int
    dispatches_imported: int
    readable_keys: frozenset[DispatchKey]
    readable_client_ids: frozenset[str]
    verified: bool
    torn_tail: bool
    unresolved_keys: frozenset[DispatchKey]


class EmergencyReplay:
    def __init__(self, owner: WriterThread, *, db_timeout_ms: int) -> None:
        self.owner = owner
        self.journal = DbJournal(owner, timeout_ms=db_timeout_ms)

    @staticmethod
    def _existing(writer: WriterConnection) -> tuple[EjReplayRow, ...]:
        result = []
        for row in writer.query(
            "SELECT ts_utc_ns,payload_json FROM audit_log WHERE action='EJ_REPLAY' ORDER BY seq"
        ):
            if type(row[1]) is not str:
                raise ValueError("replay audit native text required")
            body = plain_object(loads_strict(row[1].encode("ascii")))
            payload = plain_object(body["replay"])
            # EjReplayRow revalidates native field kinds and immutable payload binding.
            result.append(
                EjReplayRow(
                    cast("str", body["ej_file"]),
                    cast("int", body["ej_seq"]),
                    cast("int", row[0]),
                    cast("int", body["original_ts_utc_ns"]),
                    cast("str", body["ej_row_hash"]),
                    cast("bool", body["verified"]),
                    canonical_json(payload).encode("ascii"),
                )
            )
        return tuple(result)

    def _records(self, writer: WriterConnection) -> tuple[DispatchRecord, ...]:
        result = []
        for key_row in writer.query("SELECT dk FROM dispatch ORDER BY dk"):
            stored = load_row(writer, DispatchRow, (key_row[0],), self.owner.clock)
            if stored is None:
                raise ValueError("persisted dispatch disappeared")
            result.append(
                DispatchRecord.from_body(loads_strict(stored.record_json.encode("ascii")))
            )
        return tuple(result)

    def _import(self, writer: WriterConnection, replay: JournalReplay) -> int:
        imported = 0
        for entry in replay.dispatches:
            if entry.record is None:
                continue
            stored = load_row(writer, DispatchRow, (key_text(entry.key),), self.owner.clock)
            if stored is None:
                self.journal.reserve_pending(writer, entry.record)
                imported += 1
            if entry.marked_sent:
                self.journal.mark_sent_pending(writer, entry.key)
        return imported

    @staticmethod
    def _audit_rows(
        audit: Audit, merged: tuple[EjReplayRow, ...], prior: tuple[EjReplayRow, ...]
    ) -> int:
        known = {(row.ej_file, row.ej_seq) for row in prior}
        added = 0
        for row in merged:
            if (row.ej_file, row.ej_seq) in known:
                continue
            payload = {
                "ej_file": row.ej_file,
                "ej_seq": row.ej_seq,
                "ej_row_hash": row.ej_row_hash,
                "original_ts_utc_ns": row.original_ts_utc_ns,
                "verified": row.verified,
                "replay": loads_strict(row.payload),
            }
            audit.append_pending(
                "EJ_REPLAY", payload, AuditContext("SYSTEM", "execution.ej_replay")
            )
            added += 1
        return added

    @staticmethod
    def _fence(
        writer: WriterConnection,
        audit: Audit,
        ej_file: str,
        data: bytes,
        replay: JournalReplay,
        *,
        verified: bool,
        torn: bool,
    ) -> None:
        file_hash = hashlib.sha256(data).hexdigest()
        identity = hashlib.sha256(canonical_json((ej_file, file_hash)).encode("ascii")).hexdigest()
        if writer.query(
            "SELECT seq FROM audit_log WHERE action='EJ_SOURCE_FENCE' AND input_ref=?", (identity,)
        ):
            return
        payload = {
            "v": 1,
            "ej_file": ej_file,
            "source_sha256": file_hash,
            "chain_verified": verified,
            "replay_compatible": not replay.halted,
            "torn_tail": torn,
            "readable_keys": [
                (key.intent_id, key.purpose.value, key.attempt, key.slice)
                for key in sorted(replay.keys, key=key_text)
            ],
            "readable_client_ids": sorted(replay.client_ids),
            "problems": replay.problems,
        }
        audit.append_pending(
            "EJ_SOURCE_FENCE",
            payload,
            AuditContext("SYSTEM", "execution.ej_replay"),
            input_ref=identity,
        )

    def merge(self, ej_file: str, data: bytes) -> ReplayResult:
        if type(data) is not bytes:
            raise ValueError("native journal bytes required")
        checked = ej_chain_verify(data)

        def write(writer: WriterConnection) -> ReplayResult:
            with writer.transaction():
                audit = Audit(writer, self.owner.clock)
                audit.verify()
                prior = self._existing(writer)
                merged = ej_merge(ej_file, data, prior, merge_ts_utc_ns=now(self.owner.clock))
                replay = ej_replay(data, self._records(writer))
                added = self._audit_rows(audit, merged, prior)
                verified = checked.verified and not replay.halted
                imported = self._import(writer, replay) if verified else 0
                self._fence(
                    writer,
                    audit,
                    ej_file,
                    data,
                    replay,
                    verified=checked.verified,
                    torn=checked.torn_tail,
                )
                resolved = {entry.key for entry in replay.dispatches if entry.record is not None}
                unresolved = replay.keys - resolved if verified else replay.keys
                return ReplayResult(
                    added,
                    imported,
                    replay.keys,
                    replay.client_ids,
                    verified,
                    checked.torn_tail,
                    frozenset(unresolved),
                )

        return self.owner.call(write)


DAY_NS = 86_400_000_000_000
COPY_ALIAS_COUNT = 2
COPY_NAME_PARTS = 2
SHA256_TEXT_CHARS = 64
READONLY_MODE = 0o400
PRIVATE_MODE = 0o600
PRIVATE_DIRECTORY_MODE = 0o700


@dataclass(frozen=True, slots=True)
class ArchiveReceipt:
    """Observed per-file archive facts, never exchange state or an entry-gate licence."""

    ej_file: str
    archive_name: str
    source_sha256: str
    archive_sha256: str
    ej_row_hash: str
    audit_sequence: int
    audit_hash: str
    archived_utc_ns: int
    torn_bytes: int
    raw_artifact: str | None


@dataclass(frozen=True, slots=True)
class _Prepared:
    sequence: int
    row_hash: str
    ts_utc_ns: int


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _source_id(ej_file: str, digest: str) -> str:
    return _digest(canonical_json((ej_file, digest)).encode("ascii"))


def _archive_name(name: str, *, suffix: str = ".ejl") -> str:
    if type(name) is not str or not name.endswith(suffix):
        raise SinkFailureError("ARCHIVE_NAME_REFUSED")
    boot = name.removesuffix(suffix)
    if BOOT.fullmatch(boot) is None or ".." in boot:
        raise SinkFailureError("ARCHIVE_NAME_REFUSED")
    return boot


class JournalArchive:
    """SQL-verified MERGED -> readonly archive; exact owned resources only.

    The exclusive existing journal lock prevents archival racing a dispatching
    writer. Core arranges this startup/quiescent checkpoint; success grants no
    permission to reopen entry. A torn raw image is durable before replacing
    only its explicitly incomplete nondurable tail. Every valid prefix stays
    byte-exact. Unknown files, malformed lineage and I/O failures refuse.
    """

    def __init__(
        self,
        directory: Path | JournalCustody,
        owner: WriterThread,
        *,
        owner_uid: int,
        prealloc_mb: int,
        current_boot_id: str,
        retain_days: int,
        db_timeout_ms: int,
    ) -> None:
        _archive_name(current_boot_id + ".ejl")
        if type(prealloc_mb) is not int or prealloc_mb <= 0 or prealloc_mb * MIB > (1 << 63) - 1:
            raise ValueError("archive native capacity required")
        if type(retain_days) is not int or retain_days <= 0:
            raise ValueError("archive native retention required")
        self.capacity = prealloc_mb * MIB
        self.owner, self.current_boot_id, self.retain_days = owner, current_boot_id, retain_days
        self.replay = EmergencyReplay(owner, db_timeout_ms=db_timeout_ms)
        if type(directory) is JournalCustody:
            self._root, self._lock = directory.take(owner_uid)
        else:
            if not isinstance(directory, Path):
                raise ValueError("archive native path or custody required")
            self._root, self._lock = StateDirectory(directory, owner_uid), -1
        directory = self._root.path
        self._archive: StateDirectory | None = None
        self._counter = 0
        self._merged_run: set[str] = set()
        self._mutex = threading.RLock()
        try:
            if self._lock < 0:
                self._lock = self._root.acquire(".journal.lock")
            try:
                os.mkdir("archive", PRIVATE_DIRECTORY_MODE, dir_fd=self._root.fd)
                os.fsync(self._root.fd)
            except FileExistsError:
                pass
            self._archive = StateDirectory(directory / "archive", owner_uid)
        except (OSError, ValueError, SinkFailureError):
            self.close()
            raise

    @property
    def directory(self) -> StateDirectory:
        if self._archive is None:
            raise SinkFailureError("ARCHIVE_CLOSED")
        return self._archive

    def _boot_inventory(self, spare_files: int) -> tuple[set[str], set[str]]:
        if type(spare_files) is not int or spare_files < 0:
            raise ValueError("native spare count required")
        self._root.check()
        self._root.file_check(".journal.lock", self._lock)
        fixed = {
            ".journal.lock",
            "archive",
            "control-notes.ejc",
            ".control-notes.head",
            ".control-notes.lock",
            *(f".spare-{i}.ejl" for i in range(spare_files)),
        }
        names = set(os.listdir(self._root.fd))  # noqa: PTH208 -- Pinned native FD.
        if not fixed <= names:
            raise SinkFailureError("BOOT_EXISTING_INVENTORY_REQUIRED")
        journals = names - fixed
        for name in journals:
            _archive_name(name)
        historical = {name for name in journals if name != self.current_boot_id + ".ejl"}
        for name in os.listdir(self.directory.fd):  # noqa: PTH208 -- Pinned native FD.
            if name.endswith(".merged.ejl"):
                historical.add(_archive_name(name, suffix=".merged.ejl") + ".ejl")
            elif ".raw-" not in name and not (
                name.startswith(".copy-") and name.endswith(".pending")
            ):
                raise SinkFailureError("BOOT_ARCHIVE_INVENTORY_REFUSED")
        if not journals and not historical:
            raise SinkFailureError("BOOT_HISTORY_REQUIRED")
        for i in range(spare_files):
            name = f".spare-{i}.ejl"
            fd = self._root.file(name, os.O_RDONLY)
            try:
                data = os.pread(fd, self.capacity + 1, 0)
                self._root.file_check(name, fd)
                if len(data) != self.capacity or any(data):
                    raise SinkFailureError("BOOT_SPARE_REFUSED")
            finally:
                os.close(fd)
        return journals, historical

    def _verify_boot_sources(self, journals: set[str]) -> None:
        for name in sorted(journals):
            fd = self._open(self._root, name, writing=False)
            if fd is None:
                raise SinkFailureError("BOOT_HISTORY_CHANGED")
            try:
                data = self._read(self._root, name, fd, readonly=False, links=(1, 2))
                original, _marker = self._original(name, data)
                if not ej_chain_verify(original).verified:
                    raise SinkFailureError("BOOT_CHAIN_REFUSED")
                replay = self.replay.merge(name, original)
                if not replay.verified or replay.unresolved_keys:
                    raise SinkFailureError("BOOT_REPLAY_REFUSED")
            finally:
                os.close(fd)

    def recover_existing(
        self,
        *,
        spare_files: int,
        validate_companions: Callable[[StateDirectory], None],
    ) -> tuple[ArchiveReceipt, ...]:
        """Whole existing inventory/replay checkpoint; no current creation or pruning.

        The mandatory callback only aborts on actual companion custody/codec failure;
        it supplies no permission. Unknown artifacts stay preserved and refuse.
        """
        with self._mutex:
            journals, historical = self._boot_inventory(spare_files)
            validate_companions(self._root)
            self._verify_boot_sources(journals)
            receipts = []
            for name in sorted(historical):
                self._root.file_check(".journal.lock", self._lock)
                receipts.append(self.finish(name))
            expected = {receipt.archive_name for receipt in receipts}
            expected.update(receipt.raw_artifact for receipt in receipts if receipt.raw_artifact)
            if set(os.listdir(self.directory.fd)) != expected:  # noqa: PTH208 -- Held native FD.
                raise SinkFailureError("BOOT_UNRECEIPTED_ARTIFACT")
            validate_companions(self._root)
            self._root.file_check(".journal.lock", self._lock)
            return tuple(receipts)

    def prepare_current(
        self,
        *,
        spare_files: int,
        validate_companions: Callable[[StateDirectory], None],
    ) -> EmergencyJournal:
        """Verify/recover and allocate while retaining the same kernel flock."""
        with self._mutex:
            clock = self.owner.clock
            self.recover_existing(spare_files=spare_files, validate_companions=validate_companions)
            if self.owner.clock is not clock:
                raise SinkFailureError("BOOT_CLOCK_CHANGED")
            custody = JournalCustody.duplicate(self._root, self._lock)
            try:
                return EmergencyJournal(
                    custody,
                    self.current_boot_id,
                    clock,
                    owner_uid=self._root.owner_uid,
                    prealloc_mb=self.capacity // MIB,
                    spare_files=spare_files,
                )
            finally:
                custody.close()

    def _check(
        self,
        directory: StateDirectory,
        name: str,
        fd: int,
        *,
        readonly: bool,
        links: tuple[int, ...] = (1,),
    ) -> os.stat_result:
        directory.check()
        info = os.fstat(fd)
        visible = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
        modes = {READONLY_MODE} if readonly else {PRIVATE_MODE, READONLY_MODE}
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != directory.owner_uid
            or stat.S_IMODE(info.st_mode) not in modes
            or info.st_nlink not in links
            or (info.st_dev, info.st_ino) != (visible.st_dev, visible.st_ino)
        ):
            raise SinkFailureError("ARCHIVE_FILE_REFUSED")
        return info

    def _read(
        self,
        directory: StateDirectory,
        name: str,
        fd: int,
        *,
        readonly: bool,
        links: tuple[int, ...] = (1,),
    ) -> bytes:
        before = self._check(directory, name, fd, readonly=readonly, links=links)
        if before.st_size != self.capacity:
            raise SinkFailureError("ARCHIVE_PREALLOCATION_REFUSED")
        data = os.pread(fd, self.capacity + 1, 0)
        after = self._check(directory, name, fd, readonly=readonly, links=links)
        if len(data) != self.capacity or (
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise SinkFailureError("ARCHIVE_READ_CHANGED")
        return data

    def _open(self, directory: StateDirectory, name: str, *, writing: bool) -> int | None:
        directory.check()
        try:
            return os.open(
                name,
                (os.O_RDWR if writing else os.O_RDONLY)
                | os.O_NOFOLLOW
                | os.O_NONBLOCK
                | os.O_CLOEXEC,
                dir_fd=directory.fd,
            )
        except FileNotFoundError:
            return None

    @staticmethod
    def _same_inode(left: int, right: int) -> None:
        a, b = os.fstat(left), os.fstat(right)
        if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
            raise SinkFailureError("ARCHIVE_COLLISION")

    @staticmethod
    def _write(fd: int, data: bytes, offset: int) -> None:
        written = 0
        while written < len(data):
            count = os.pwrite(fd, data[written:], offset + written)
            if count <= 0:
                raise OSError("archive short write")
            written += count

    def _audit_once(self, action: str, identity: str, payload: dict[str, object]) -> _Prepared:
        def write(writer: WriterConnection) -> _Prepared:
            with writer.transaction():
                audit = Audit(writer, self.owner.clock)
                audit.verify()
                rows = writer.query(
                    "SELECT seq,row_hash,ts_utc_ns,payload_json FROM audit_log "
                    "WHERE action=? AND input_ref=?",
                    (action, identity),
                )
                if rows:
                    if (
                        len(rows) != 1
                        or type(rows[0][3]) is not str
                        or plain_object(loads_strict(rows[0][3].encode("ascii")))
                        != plain_object(payload)
                    ):
                        raise SinkFailureError("ARCHIVE_AUDIT_CONFLICT")
                    sequence, row_hash, timestamp = rows[0][:3]
                    if (
                        type(sequence) is not int
                        or type(row_hash) is not str
                        or type(timestamp) is not int
                    ):
                        raise SinkFailureError("ARCHIVE_AUDIT_KIND_REFUSED")
                    return _Prepared(sequence, row_hash, timestamp)
                head = audit.append_pending(
                    action,
                    payload,
                    AuditContext("SYSTEM", "execution.ej_archive"),
                    input_ref=identity,
                )
                row = writer.query("SELECT ts_utc_ns FROM audit_log WHERE seq=?", (head.sequence,))[
                    0
                ][0]
                if type(row) is not int:
                    raise SinkFailureError("ARCHIVE_AUDIT_KIND_REFUSED")
                return _Prepared(head.sequence, head.row_hash, row)

        return self.owner.call(write)

    def _capture(self, ej_file: str, original: bytes, torn: bytes) -> str:
        source_hash = _digest(original)
        name = _archive_name(ej_file) + ".raw-" + source_hash[:32] + ".ejl"
        existing = self._open(self.directory, name, writing=False)
        if existing is not None:
            try:
                if (
                    self._read(self.directory, name, existing, readonly=True, links=(1, 2))
                    != original
                ):
                    raise SinkFailureError("ARCHIVE_RAW_COLLISION")
                if os.fstat(existing).st_nlink == COPY_ALIAS_COUNT:
                    self._recover_copy_link(ej_file, name, existing, original)
            finally:
                os.close(existing)
        else:
            self._copy_raw(name, original)
        # The full bytes and parent are already fsynced before this audited receipt.
        self._audit_once(
            "EJ_TORN_CAPTURE",
            _source_id(ej_file, source_hash),
            {
                "v": 1,
                "ej_file": ej_file,
                "raw_artifact": name,
                "source_sha256": source_hash,
                "bytes": len(original),
                "torn_bytes": len(torn),
                "torn_sha256": _digest(torn),
            },
        )
        return name

    def _recover_copy_link(self, ej_file: str, name: str, fd: int, original: bytes) -> None:
        held = os.fstat(fd)
        prefix = ".copy-" + _digest(original)[:16] + "-"
        matches = []
        with os.scandir(self.directory.fd) as entries:
            candidates = tuple(entry.name for entry in entries)
        for candidate in candidates:
            if not candidate.startswith(prefix) or not candidate.endswith(".pending"):
                continue
            middle = candidate.removeprefix(prefix).removesuffix(".pending").split("-")
            if len(middle) != COPY_NAME_PARTS or any(
                not piece or any(c not in "0123456789abcdef" for c in piece) for piece in middle
            ):
                continue
            info = os.stat(candidate, dir_fd=self.directory.fd, follow_symlinks=False)
            if (info.st_dev, info.st_ino) == (held.st_dev, held.st_ino):
                matches.append(candidate)
        if len(matches) != 1:
            raise SinkFailureError("ARCHIVE_RAW_LINK_REFUSED")
        pending = matches[0]
        self._check(self.directory, pending, fd, readonly=True, links=(2,))
        self._audit_once(
            "EJ_TORN_COPY_LINK_RECOVERY",
            _source_id(ej_file, _digest(original)),
            {
                "v": 1,
                "ej_file": ej_file,
                "raw_artifact": name,
                "pending_alias": pending,
                "source_sha256": _digest(original),
                "device": held.st_dev,
                "inode": held.st_ino,
            },
        )
        # Exact full original bytes, readonly Core inode, closed generated-name
        # grammar and the two observed aliases prove this is our interrupted copy.
        os.unlink(pending, dir_fd=self.directory.fd)
        os.fsync(self.directory.fd)
        self._check(self.directory, name, fd, readonly=True)

    def _new_copy(self, original: bytes, mono: int) -> tuple[str, int]:
        # An unreceipted orphan is preserved, never removed or treated as empty.
        # Try a fresh operation-owned name; all opens remain atomic O_EXCL.
        for _ in range(16):
            self._counter += 1
            name = ".copy-" + _digest(original)[:16] + f"-{mono:x}-{self._counter:x}.pending"
            try:
                fd = self.directory.file(name, os.O_RDWR | os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                continue
            return name, fd
        raise SinkFailureError("ARCHIVE_FRESH_COPY_NAMES_UNAVAILABLE")

    def _copy_raw(self, name: str, original: bytes) -> None:
        mono = self.owner.clock.monotonic_ns()
        if type(mono) is not int or mono < 0:
            raise SinkFailureError("ARCHIVE_CLOCK_REFUSED")
        pending, fd = self._new_copy(original, mono)
        linked = False
        try:
            self._write(fd, original, 0)
            os.fsync(fd)
            self.directory.file_check(pending, fd)
            os.fchmod(fd, READONLY_MODE)
            os.fsync(fd)
            self._check(self.directory, pending, fd, readonly=True)
            os.link(
                pending,
                name,
                src_dir_fd=self.directory.fd,
                dst_dir_fd=self.directory.fd,
                follow_symlinks=False,
            )
            linked = True
            self._check(self.directory, name, fd, readonly=True, links=(2,))
            os.unlink(pending, dir_fd=self.directory.fd)
            os.fsync(self.directory.fd)
        finally:
            try:
                if not linked:
                    # Only this O_EXCL-created operation's still-held exact inode.
                    self._check(self.directory, pending, fd, readonly=False)
                    os.unlink(pending, dir_fd=self.directory.fd)
                    os.fsync(self.directory.fd)
            finally:
                os.close(fd)

    def _original(self, ej_file: str, data: bytes) -> tuple[bytes, dict[str, object] | None]:
        checked = ej_chain_verify(data)
        if not checked.verified:
            raise SinkFailureError("ARCHIVE_CHAIN_REFUSED")
        if not checked.rows or checked.rows[-1].kind is not EjKind.STATE:
            return data, None
        marker: dict[str, object] = dict(plain_object(loads_strict(checked.rows[-1].payload)))
        if marker.get("state") != "MERGED":
            return data, None
        required = {
            "v",
            "state",
            "source_sha256",
            "source_end",
            "valid_end",
            "audit_seq",
            "audit_hash",
            "torn_bytes",
            "torn_sha256",
            "raw_artifact",
        }
        if set(marker) != required or type(marker["v"]) is not int or marker["v"] != 1:
            raise SinkFailureError("ARCHIVE_MARKER_REFUSED")
        source_end, valid_end = marker["source_end"], marker["valid_end"]
        if (
            type(source_end) is not int
            or type(valid_end) is not int
            or not 0 <= valid_end <= source_end <= len(data)
        ):
            raise SinkFailureError("ARCHIVE_MARKER_REFUSED")
        raw = marker["raw_artifact"]
        if raw is None:
            original = data[:source_end] + bytes(len(data) - source_end)
        else:
            digest = marker["source_sha256"]
            if (
                type(digest) is not str
                or len(digest) != SHA256_TEXT_CHARS
                or any(c not in "0123456789abcdef" for c in digest)
            ):
                raise SinkFailureError("ARCHIVE_MARKER_REFUSED")
            expected_raw = _archive_name(ej_file) + ".raw-" + digest[:32] + ".ejl"
            if type(raw) is not str or raw != expected_raw:
                raise SinkFailureError("ARCHIVE_MARKER_REFUSED")
            fd = self._open(self.directory, raw, writing=False)
            if fd is None:
                raise SinkFailureError("ARCHIVE_RAW_MISSING")
            try:
                original = self._read(self.directory, raw, fd, readonly=True)
            finally:
                os.close(fd)
        if _digest(original) != marker["source_sha256"] or original[:valid_end] != data[:valid_end]:
            raise SinkFailureError("ARCHIVE_PREFIX_CHANGED")
        return original, marker

    def _prepare(self, ej_file: str, original: bytes) -> tuple[_Prepared, dict[str, object]]:
        checked = ej_chain_verify(original)
        result = self.replay.merge(ej_file, original)
        if not result.verified:
            raise SinkFailureError("ARCHIVE_REPLAY_REFUSED")
        end = original.find(b"\0")
        if end < 0:
            end = len(original)
        meaningful = original[:end]
        valid_end = len(meaningful)
        if checked.torn_tail:
            valid_end -= len(meaningful.splitlines(keepends=True)[-1])
        torn = meaningful[valid_end:]
        raw = self._capture(ej_file, original, torn) if torn else None
        payload = {
            "v": 1,
            "ej_file": ej_file,
            "source_sha256": _digest(original),
            "source_end": end,
            "valid_end": valid_end,
            "last_ej_seq": len(checked.rows),
            "last_ej_hash": checked.rows[-1].row_hash if checked.rows else GENESIS_HASH,
            "torn_bytes": len(torn),
            "torn_sha256": _digest(torn) if torn else None,
            "raw_artifact": raw,
        }
        stamp = self._audit_once(
            "EJ_ARCHIVE_PREPARE", _source_id(ej_file, _digest(original)), payload
        )
        return stamp, payload

    def _marker(self, stamp: _Prepared, payload: dict[str, object]) -> bytes:
        marker = {
            key: value
            for key, value in payload.items()
            if key not in {"ej_file", "last_ej_seq", "last_ej_hash"}
        }
        marker.update(
            {"state": "MERGED", "audit_seq": stamp.sequence, "audit_hash": stamp.row_hash}
        )
        row = EjRow.seal(
            ej_seq=cast("int", payload["last_ej_seq"]) + 1,
            ts_utc_ns=stamp.ts_utc_ns,
            kind=EjKind.STATE,
            actor="SYSTEM",
            ref=cast("str", payload["ej_file"]),
            payload=canonical_json(marker).encode("ascii"),
            prev_hash=cast("str", payload["last_ej_hash"]),
        )
        encoded = row.encode() + b"\n"
        if len(encoded) > MERGED_RESERVE_BYTES:
            raise SinkFailureError("ARCHIVE_MARKER_SIZE_REFUSED")
        return encoded

    def _seal(
        self, ej_file: str, fd: int, data: bytes
    ) -> tuple[bytes, dict[str, object], _Prepared]:
        original, marker = self._original(ej_file, data)
        stamp, payload = self._prepare(ej_file, original)
        encoded = self._marker(stamp, payload)
        start = cast("int", payload["valid_end"])
        separator = b"" if not start or original[:start].endswith(b"\n") else b"\n"
        final_end = start + len(separator) + len(encoded)
        if final_end > self.capacity:
            raise SinkFailureError("ARCHIVE_MARKER_NO_SPACE")
        expected = original[:start] + separator + encoded + bytes(self.capacity - final_end)
        if marker is not None and data != expected:
            raise SinkFailureError("ARCHIVE_MARKER_AUDIT_BINDING_REFUSED")
        if marker is None:
            self._check(self._root, ej_file, fd, readonly=False)
            if self._read(self._root, ej_file, fd, readonly=False) != original:
                raise SinkFailureError("ARCHIVE_SOURCE_CHANGED")
            # For torn input _capture completed fsync(file), fsync(parent), audit
            # before this exact nondurable-tail replacement. No valid row changes.
            self._write(fd, separator + encoded + bytes(self.capacity - final_end), start)
        os.fsync(fd)
        self.replay.merge(ej_file, expected)  # Includes the final STATE in EJ_REPLAY.
        return expected, payload, stamp

    def _move(self, ej_file: str, target: str, source_fd: int, target_fd: int | None) -> None:
        if target_fd is None:
            os.link(
                ej_file,
                target,
                src_dir_fd=self._root.fd,
                dst_dir_fd=self.directory.fd,
                follow_symlinks=False,
            )
        else:
            self._same_inode(source_fd, target_fd)
        self._check(self._root, ej_file, source_fd, readonly=False, links=(2,))
        self._check(self.directory, target, source_fd, readonly=False, links=(2,))
        os.unlink(ej_file, dir_fd=self._root.fd)
        os.fsync(self._root.fd)
        os.fchmod(source_fd, READONLY_MODE)
        os.fsync(source_fd)
        os.fsync(self.directory.fd)
        self._check(self.directory, target, source_fd, readonly=True)

    def finish(self, ej_file: str) -> ArchiveReceipt:
        boot = _archive_name(ej_file)
        if boot == self.current_boot_id:
            raise SinkFailureError("ARCHIVE_CURRENT_BOOT_REFUSED")
        target = boot + ".merged.ejl"
        with self._mutex:
            source_fd = self._open(self._root, ej_file, writing=True)
            target_fd = None
            try:
                target_fd = self._open(self.directory, target, writing=False)
                return self._finish(ej_file, target, source_fd, target_fd)
            finally:
                if source_fd is not None:
                    os.close(source_fd)
                if target_fd is not None:
                    os.close(target_fd)

    def _finish(
        self, ej_file: str, target: str, source_fd: int | None, target_fd: int | None
    ) -> ArchiveReceipt:
        if source_fd is None and target_fd is None:
            raise SinkFailureError("ARCHIVE_SOURCE_MISSING")
        if source_fd is not None and target_fd is not None:
            self._same_inode(source_fd, target_fd)
        directory, name = (
            (self._root, ej_file) if source_fd is not None else (self.directory, target)
        )
        fd = source_fd if source_fd is not None else target_fd
        if fd is None:
            raise SinkFailureError("ARCHIVE_SOURCE_MISSING")
        links = (2,) if source_fd is not None and target_fd is not None else (1,)
        data = self._read(directory, name, fd, readonly=False, links=links)
        if source_fd is not None and target_fd is None:
            sealed, payload, stamp = self._seal(ej_file, source_fd, data)
        else:
            original, marker = self._original(ej_file, data)
            if marker is None:
                raise SinkFailureError("ARCHIVE_UNSEALED_TARGET")
            stamp, payload = self._prepare(ej_file, original)
            # No write to an archived/linked inode: compare its complete marker.
            start = cast("int", payload["valid_end"])
            separator = b"" if not start or original[:start].endswith(b"\n") else b"\n"
            prefix = original[:start] + separator + self._marker(stamp, payload)
            sealed = prefix + bytes(self.capacity - len(prefix))
            if data != sealed:
                raise SinkFailureError("ARCHIVE_MARKER_AUDIT_BINDING_REFUSED")
            self.replay.merge(ej_file, sealed)
        if source_fd is not None:
            self._move(ej_file, target, source_fd, target_fd)
        else:
            # Resume an unlink-before-chmod interruption only after the complete
            # marker and SQL lineage were observed and compared above.
            os.fchmod(fd, READONLY_MODE)
            os.fsync(fd)
            os.fsync(self.directory.fd)
            self._check(self.directory, target, fd, readonly=True)
        archived = {
            "v": 1,
            "ej_file": ej_file,
            "archive_name": target,
            "source_sha256": payload["source_sha256"],
            "archive_sha256": _digest(sealed),
            "ej_row_hash": ej_chain_verify(sealed).rows[-1].row_hash,
            "torn_bytes": payload["torn_bytes"],
            "raw_artifact": payload["raw_artifact"],
            "prepare_seq": stamp.sequence,
            "prepare_hash": stamp.row_hash,
        }
        completed = self._audit_once(
            "EJ_ARCHIVED", _source_id(ej_file, cast("str", payload["source_sha256"])), archived
        )
        self._merged_run.add(target)
        return ArchiveReceipt(
            ej_file,
            target,
            cast("str", payload["source_sha256"]),
            _digest(sealed),
            cast("str", archived["ej_row_hash"]),
            completed.sequence,
            completed.row_hash,
            completed.ts_utc_ns,
            cast("int", payload["torn_bytes"]),
            cast("str | None", payload["raw_artifact"]),
        )

    def _archive_rows(self) -> tuple[tuple[_Prepared, dict[str, object]], ...]:
        def read(writer: WriterConnection) -> tuple[tuple[_Prepared, dict[str, object]], ...]:
            Audit(writer, self.owner.clock).verify()
            rows: list[tuple[_Prepared, dict[str, object]]] = []
            for sequence, row_hash, timestamp, payload in writer.query(
                "SELECT seq,row_hash,ts_utc_ns,payload_json FROM audit_log "
                "WHERE action='EJ_ARCHIVED' ORDER BY seq"
            ):
                if (
                    type(sequence) is not int
                    or type(row_hash) is not str
                    or type(timestamp) is not int
                    or type(payload) is not str
                ):
                    raise SinkFailureError("ARCHIVE_RECEIPT_KIND_REFUSED")
                rows.append(
                    (
                        _Prepared(sequence, row_hash, timestamp),
                        dict(plain_object(loads_strict(payload.encode("ascii")))),
                    )
                )
            return tuple(rows)

        return self.owner.call(read)

    def _pruned(self, identity: str) -> bool:
        return self.owner.call(
            lambda writer: bool(
                writer.query(
                    "SELECT seq FROM audit_log WHERE action='EJ_ARCHIVE_PRUNED' AND input_ref=?",
                    (identity,),
                )
            )
        )

    def _prune_raw(self, payload: dict[str, object]) -> None:
        raw = payload["raw_artifact"]
        if raw is None:
            return
        source_hash = payload["source_sha256"]
        ej_file = payload["ej_file"]
        if (
            type(raw) is not str
            or type(source_hash) is not str
            or type(ej_file) is not str
            or raw != _archive_name(ej_file) + ".raw-" + source_hash[:32] + ".ejl"
        ):
            raise SinkFailureError("ARCHIVE_RAW_NAME_REFUSED")
        fd = self._open(self.directory, raw, writing=False)
        if fd is None:
            return  # Interrupted pruning; no foreign resource is assumed.
        try:
            data = self._read(self.directory, raw, fd, readonly=True)
            if _digest(data) != source_hash:
                raise SinkFailureError("ARCHIVE_RAW_CHANGED")
            self._check(self.directory, raw, fd, readonly=True)
            os.unlink(raw, dir_fd=self.directory.fd)
            os.fsync(self.directory.fd)
        finally:
            os.close(fd)

    def _expired(self, stamp: _Prepared) -> bool:
        observed = now(self.owner.clock)
        if observed < stamp.ts_utc_ns:
            raise SinkFailureError("ARCHIVE_CLOCK_REGRESSION")
        return observed - stamp.ts_utc_ns >= self.retain_days * DAY_NS

    @staticmethod
    def _prune_identity(payload: dict[str, object]) -> tuple[str, str, str]:
        required = {
            "v",
            "ej_file",
            "archive_name",
            "source_sha256",
            "archive_sha256",
            "ej_row_hash",
            "torn_bytes",
            "raw_artifact",
            "prepare_seq",
            "prepare_hash",
        }
        if set(payload) != required or type(payload["v"]) is not int or payload["v"] != 1:
            raise SinkFailureError("ARCHIVE_RECEIPT_REFUSED")
        ej_file, name, source_hash = (
            payload["ej_file"],
            payload["archive_name"],
            payload["source_sha256"],
        )
        if (
            type(ej_file) is not str
            or type(name) is not str
            or type(source_hash) is not str
            or name != _archive_name(ej_file) + ".merged.ejl"
        ):
            raise SinkFailureError("ARCHIVE_RECEIPT_REFUSED")
        return ej_file, name, source_hash

    def _prune_one(self, stamp: _Prepared, payload: dict[str, object]) -> str | None:
        ej_file, name, source_hash = self._prune_identity(payload)
        if name in self._merged_run or _archive_name(ej_file) == self.current_boot_id:
            return None
        if not self._expired(stamp):
            return None
        identity = _source_id(ej_file, source_hash)
        if self._pruned(identity):
            return None
        fd = self._open(self.directory, name, writing=False)
        observed_absent = fd is None
        planned = {
            "v": 1,
            "ej_file": ej_file,
            "archive_name": name,
            "archive_sha256": payload["archive_sha256"],
            "source_sha256": source_hash,
            "archived_audit_seq": stamp.sequence,
            "archived_audit_hash": stamp.row_hash,
        }
        try:
            if fd is not None:
                data = self._read(self.directory, name, fd, readonly=True)
                if _digest(data) != payload["archive_sha256"]:
                    raise SinkFailureError("ARCHIVE_HASH_CHANGED")
                original, marker = self._original(ej_file, data)
                if (
                    marker is None
                    or _digest(original) != source_hash
                    or ej_chain_verify(data).rows[-1].row_hash != payload["ej_row_hash"]
                ):
                    raise SinkFailureError("ARCHIVE_LINEAGE_REFUSED")
            else:
                # A previous prune must already have durably authorized this
                # exact archive identity before an interrupted unlink can resume.
                found = self.owner.call(
                    lambda writer: writer.query(
                        "SELECT payload_json FROM audit_log "
                        "WHERE action='EJ_ARCHIVE_PRUNE_PREPARE' AND input_ref=?",
                        (identity,),
                    )
                )
                if (
                    len(found) != 1
                    or type(found[0][0]) is not str
                    or plain_object(loads_strict(found[0][0].encode("ascii")))
                    != plain_object(planned)
                ):
                    raise SinkFailureError("ARCHIVE_UNEXPLAINED_ABSENCE")
            self._audit_once("EJ_ARCHIVE_PRUNE_PREPARE", identity, planned)
            if fd is not None:
                self._check(self.directory, name, fd, readonly=True)
                os.unlink(name, dir_fd=self.directory.fd)
                os.fsync(self.directory.fd)
            self._prune_raw(payload)
            self._audit_once(
                "EJ_ARCHIVE_PRUNED",
                identity,
                {**planned, "observed_absent_on_retry": observed_absent},
            )
            return None if observed_absent else name
        finally:
            if fd is not None:
                os.close(fd)

    def prune(self) -> tuple[str, ...]:
        """Prune only expired audited archives, never unknown files or this run's merges."""
        with self._mutex:
            removed = []
            for stamp, payload in self._archive_rows():
                name = self._prune_one(stamp, payload)
                if name is not None:
                    removed.append(name)
            return tuple(removed)

    def close(self) -> None:
        with self._mutex:
            if self._archive is not None:
                self._archive.close()
                self._archive = None
            if self._lock >= 0:
                os.close(self._lock)
                self._lock = -1
            self._root.close()
