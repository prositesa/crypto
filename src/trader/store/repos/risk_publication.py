"""E4/E11 actual FULL native financial publication before the memory-root swap.

The existing pending risk-record and H1 writers are used in one transaction.
The complete canonical native financial graph is append-only and audit-bound.
No SQL connection, risk calculation or LIVE authority is created here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from types import MethodType
from typing import TYPE_CHECKING

from trader.risk.durable_repository import NativeFinancialStore, _issue_native_financial_store
from trader.risk.durable_state import audit_records, decode_state
from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.migrate import require_full
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_data
from trader.store.repos.risk import append_pending
from trader.store.writer_thread import WriterThread
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import GENESIS_HASH

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection


@dataclass(frozen=True, slots=True)
class FinancialPublication:
    sequence: int
    snapshot: bytes
    sha256: str
    previous_sha256: str | None
    risk_head: str
    audit_sequence: int
    ts_utc_ns: int


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _payload(row: FinancialPublication) -> dict[str, object]:
    return {
        "table": "risk_publication",
        "sequence": row.sequence,
        "snapshot_sha256": row.sha256,
        "previous_snapshot_sha256": row.previous_sha256,
        "risk_head": row.risk_head,
    }


class RiskPublicationRepository:
    def __init__(self, owner: WriterThread) -> None:
        if type(owner) is not WriterThread or owner.schema.database_name != "core.db":
            raise AuditWriteError("DB_FINANCIAL_OWNER_REFUSED")
        self.owner = owner

    def _verify_native_owner(self) -> None:
        if type(self) is not RiskPublicationRepository or set(vars(self)) != {"owner"}:
            raise AuditWriteError("DB_FINANCIAL_NATIVE_REPOSITORY_REFUSED")
        if type(self.owner) is not WriterThread or self.owner.schema.database_name != "core.db":
            raise AuditWriteError("DB_FINANCIAL_NATIVE_OWNER_REFUSED")
        operation = self.owner.call
        if not isinstance(operation, MethodType) or operation.__self__ is not self.owner or operation.__func__ is not WriterThread.call:
            raise AuditWriteError("DB_FINANCIAL_NATIVE_WRITER_OPERATION_CHANGED")
        operation(require_full)

    def load_snapshot(self) -> bytes | None:
        current = self.load()
        return None if current is None else current.snapshot

    def native_binding(self) -> NativeFinancialStore:
        self._verify_native_owner()
        methods = (self.load_snapshot, self.publish, self._verify_native_owner)
        originals = (RiskPublicationRepository.load_snapshot, RiskPublicationRepository.publish, RiskPublicationRepository._verify_native_owner)
        for operation, original in zip(methods, originals, strict=True):
            if not isinstance(operation, MethodType) or operation.__self__ is not self or operation.__func__ is not original:
                raise AuditWriteError("DB_FINANCIAL_NATIVE_REPOSITORY_OPERATION_CHANGED")
        return _issue_native_financial_store(*methods)

    def _read(self, writer: WriterConnection) -> FinancialPublication | None:
        require_full(writer)
        rows = writer.query(
            "SELECT seq,snapshot_json,snapshot_sha256,previous_snapshot_sha256,"
            "risk_head,audit_seq,ts_utc_ns "
            "FROM risk_publication ORDER BY seq"
        )
        if not rows:
            return None
        AuditLog(writer, self.owner.clock).verify()
        previous = None
        result = None
        for index, values in enumerate(rows, start=1):
            seq, body, digest, prior, risk_head, audit_seq, timestamp = values
            if (
                type(seq) is not int
                or seq != index
                or type(body) is not str
                or type(digest) is not str
                or prior != previous
                or type(risk_head) is not str
                or type(audit_seq) is not int
                or audit_seq <= 0
                or type(timestamp) is not int
                or timestamp < 0
            ):
                raise AuditWriteError("DB_FINANCIAL_HISTORY_CHANGED")
            data = body.encode("ascii")
            if _digest(data) != digest:
                raise AuditWriteError("DB_FINANCIAL_BYTES_CHANGED")
            result = FinancialPublication(seq, data, digest, prior, risk_head, audit_seq, timestamp)
            if AuditLog(writer, self.owner.clock).payload(audit_seq) != _payload(result):
                raise AuditWriteError("DB_FINANCIAL_AUDIT_CHANGED")
            previous = digest
        if result is None:
            raise AuditWriteError("DB_FINANCIAL_HISTORY_MISSING")
        state = decode_state(result.snapshot)
        if state.head != result.risk_head or state.books[0].revision != result.sequence - 1:
            raise AuditWriteError("DB_FINANCIAL_RISK_COORDINATE_CHANGED")
        observation = last_snapshot(writer, RiskBook.LIVE)
        if observation is None or observation.get("ledger") != ledger_data(state.books[0].ledger):
            raise AuditWriteError("DB_FINANCIAL_LEDGER_CHANGED")
        return result

    def load(self) -> FinancialPublication | None:
        return self.owner.call(self._read)

    def publish(self, before: bytes | None, after: bytes) -> FinancialPublication:
        proposed = decode_state(after)
        prior = None if before is None else decode_state(before)
        if prior is not None and proposed.records[: len(prior.records)] != prior.records:
            raise AuditWriteError("DB_FINANCIAL_RECORD_PREFIX_CHANGED")
        if prior is None and (
            proposed.head != GENESIS_HASH or proposed.records or proposed.receipts
        ):
            raise AuditWriteError("DB_FINANCIAL_GENESIS_REQUIRED")
        if prior is None and proposed.books[0].revision != 0:
            raise AuditWriteError("DB_FINANCIAL_GENESIS_REVISION_REQUIRED")
        if (
            prior is not None
            and before != after
            and (proposed.books[0].revision != prior.books[0].revision + 1)
        ):
            raise AuditWriteError("DB_FINANCIAL_SUCCESSOR_REVISION_REQUIRED")
        records = audit_records(proposed)
        new_records = records if prior is None else records[len(prior.records) :]

        def write(writer: WriterConnection) -> FinancialPublication:
            with writer.transaction():
                current = self._read(writer)
                if current is not None and current.snapshot == after:
                    if before == after or current.previous_sha256 == (
                        None if before is None else _digest(before)
                    ):
                        return current
                    raise AuditWriteError("DB_FINANCIAL_REPLAY_PARENT_CHANGED")
                if (current is None) != (before is None) or (
                    current is not None and current.snapshot != before
                ):
                    raise AuditWriteError("DB_FINANCIAL_CAS_LOST")
                if current is None and writer.query(
                    "SELECT risk_record_hash FROM audit_log "
                    "WHERE risk_record_hash IS NOT NULL LIMIT 1"
                ):
                    raise AuditWriteError("DB_FINANCIAL_UNOWNED_HISTORY")
                for record in new_records:
                    append_pending(writer, self.owner, record)
                keep_pending(
                    writer,
                    self.owner,
                    proposed.books[0].ledger,
                    None if prior is None else prior.books[0].ledger.revision,
                )
                sequence = 1 if current is None else current.sequence + 1
                digest = _digest(after)
                prior_digest = None if current is None else current.sha256
                timestamp = now(self.owner.clock)
                row = FinancialPublication(
                    sequence, after, digest, prior_digest, proposed.head, 0, timestamp
                )
                audit = AuditLog(writer, self.owner.clock).append_pending(
                    "RISK_FINANCIAL_PUBLICATION",
                    _payload(row),
                    AuditContext("SYSTEM", "risk.financial.publication", RiskBook.LIVE),
                )
                writer.execute(
                    "INSERT INTO risk_publication(seq,book,snapshot_json,snapshot_sha256,"
                    "previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (
                        sequence,
                        RiskBook.LIVE.value,
                        after.decode("ascii"),
                        digest,
                        prior_digest,
                        proposed.head,
                        audit.sequence,
                        timestamp,
                    ),
                )
                return FinancialPublication(
                    sequence, after, digest, prior_digest, proposed.head, audit.sequence, timestamp
                )

        return self.owner.call(write)
