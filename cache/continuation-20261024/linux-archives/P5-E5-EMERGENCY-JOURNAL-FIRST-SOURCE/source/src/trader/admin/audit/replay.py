"""Actual E5 FULL SQL replay, audit fences and idempotent historical stages.

The accepted L0 merge supplies validation and coalescing. Unknown/broken facts
stay fenced, never NOT_SENT or an invented native result. No send is replayed.
Recovery owns verification queries, archive retention and the entry gate.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from trader.admin.audit.audit import Audit, AuditContext, now
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import (
    DispatchRecord,
    EjReplayRow,
    ej_chain_verify,
    ej_merge,
    ej_replay,
)
from trader_domain.risk_records import canonical_json, plain_object

if TYPE_CHECKING:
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
