"""P5 E5 actual idempotent EJ_REPLAY transaction, never replaying network sends.

The accepted L0 merge/replay supplies semantics. Broken/torn sources preserve
readable identities as durable audit fences; missing facts never become a fake
DispatchRecord or NOT_SENT. Recovery owns subsequent native queries and gates.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.admin.audit.audit import Audit, AuditContext, now
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row, replace_pending
from trader.store.repos.models import DispatchRow
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey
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
            body = plain_object(loads_strict(str(row[1]).encode("ascii")))
            payload = plain_object(body["replay"])
            result.append(
                EjReplayRow(
                    body["ej_file"],
                    body["ej_seq"],
                    row[0],
                    body["original_ts_utc_ns"],
                    body["ej_row_hash"],
                    body["verified"],
                    canonical_json(payload).encode("ascii"),
                )
            )
        return tuple(result)

    def merge(self, ej_file: str, data: bytes) -> ReplayResult:
        # The pure owner validates file ID, every complete row and all replay identities.
        if type(data) is not bytes:
            raise ValueError("native journal bytes required")
        checked = ej_chain_verify(data)

        def write(writer: WriterConnection) -> ReplayResult:
            with writer.transaction():
                audit = Audit(writer, self.owner.clock)
                audit.verify()
                prior = self._existing(writer)
                merged = ej_merge(ej_file, data, prior, merge_ts_utc_ns=now(self.owner.clock))
                known = {(row.ej_file, row.ej_seq) for row in prior}
                records = []
                for key_row in writer.query("SELECT dk FROM dispatch ORDER BY dk"):
                    stored = load_row(writer, DispatchRow, (key_row[0],), self.owner.clock)
                    if stored is None:
                        raise ValueError("persisted dispatch disappeared")
                    records.append(
                        DispatchRecord.from_body(loads_strict(stored.record_json.encode("ascii")))
                    )
                replay = ej_replay(data, tuple(records))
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
                imported = 0
                if checked.verified and not replay.halted:
                    for entry in replay.dispatches:
                        if entry.record is None:
                            continue
                        key = key_text(entry.key)
                        stored = load_row(writer, DispatchRow, (key,), self.owner.clock)
                        if stored is None:
                            self.journal.reserve_pending(writer, entry.record)
                            imported += 1
                            stored = load_row(writer, DispatchRow, (key,), self.owner.clock)
                        if stored is None:
                            raise ValueError("replay reservation disappeared")
                        if entry.marked_sent and stored.state == "CREATED":
                            row = DispatchRow.model_validate(
                                {
                                    **vars(stored),
                                    "state": "SENT",
                                    "sent_utc_ns": now(self.owner.clock),
                                    "revision": stored.revision + 1,
                                    "ts_utc_ns": now(self.owner.clock),
                                },
                                strict=True,
                            )
                            replace_pending(
                                writer,
                                row,
                                stored,
                                self.owner.clock,
                                AuditContext("SYSTEM", "execution.ej_replay", row.book),
                                "EJ_REPLAY_MARK_SENT",
                            )
                file_hash = hashlib.sha256(data).hexdigest()
                source_id = hashlib.sha256(
                    canonical_json((ej_file, file_hash)).encode("ascii")
                ).hexdigest()
                if not writer.query(
                    "SELECT seq FROM audit_log WHERE action='EJ_SOURCE_FENCE' AND input_ref=?",
                    (source_id,),
                ):
                    payload = {
                        "v": 1,
                        "ej_file": ej_file,
                        "source_sha256": file_hash,
                        "verified": checked.verified,
                        "torn_tail": checked.torn_tail,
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
                        input_ref=source_id,
                    )
                resolved = {entry.key for entry in replay.dispatches if entry.record is not None}
                unresolved = (
                    replay.keys - resolved
                    if checked.verified and not replay.halted
                    else replay.keys
                )
                return ReplayResult(
                    added,
                    imported,
                    replay.keys,
                    replay.client_ids,
                    checked.verified and not replay.halted,
                    checked.torn_tail,
                    frozenset(unresolved),
                )

        return self.owner.call(write)
