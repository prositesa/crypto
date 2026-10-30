"""E4/E11 actual FULL native financial publication before the memory-root swap.

The existing pending risk-record and H1 writers are used in one transaction.
The complete canonical native financial graph is append-only and audit-bound.
No SQL connection, risk calculation or LIVE authority is created here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import Final
from weakref import WeakKeyDictionary

from trader.risk.durable_repository import (
    NativeFinancialStore,
    _issue_native_financial_store,
    native_method_matches,
)
from trader.risk.durable_state import NativeFinancialState, audit_records, decode_state
from trader.risk.memory_store import DecisionReceipt, EvaluationRequest
from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.connection import WriterConnection
from trader.store.journal_db import key_text
from trader.store.migrate import require_full
from trader.store.repos.execution import IntentRepository
from trader.store.repos.native import intent_copy
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_data
from trader.store.repos.risk import append_pending
from trader.store.writer_thread import WriterThread
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_publication import FillPublicationData, OrderOutcomeData
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    confirm_terminal,
    mark_dispatched,
)
from trader_domain.risk_reservations import apply_fill as native_apply_fill
from trader_domain.risk_reservations import mark_unknown as native_mark_unknown


@dataclass(frozen=True, slots=True)
class FinancialPublication:
    sequence: int
    snapshot: bytes
    sha256: str
    previous_sha256: str | None
    risk_head: str
    audit_sequence: int
    ts_utc_ns: int


_COLUMNS: Final = (
    "seq,snapshot_json,snapshot_sha256,previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns"
)
# The publication head each single-writer connection last verified (this process only). A
# work bound for the writer's hot path, never authority: the head row must still hold the
# same bytes, otherwise the whole history is verified again from seq 1.
_VERIFIED: Final[WeakKeyDictionary[WriterConnection, FinancialPublication]] = WeakKeyDictionary()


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
        if not native_method_matches(operation, self.owner, WriterThread.call):
            raise AuditWriteError("DB_FINANCIAL_NATIVE_WRITER_OPERATION_CHANGED")
        operation(require_full)

    def load_snapshot(self) -> bytes | None:
        current = self.load()
        return None if current is None else current.snapshot

    def native_binding(self) -> NativeFinancialStore:
        self._verify_native_owner()
        methods = (self.load_snapshot, self.publish, self._verify_native_owner, self.publish_entry)
        originals = (
            RiskPublicationRepository.load_snapshot,
            RiskPublicationRepository.publish,
            RiskPublicationRepository._verify_native_owner,
            RiskPublicationRepository.publish_entry,
        )
        for operation, original in zip(methods, originals, strict=True):
            if not native_method_matches(operation, self, original):
                raise AuditWriteError("DB_FINANCIAL_NATIVE_REPOSITORY_OPERATION_CHANGED")
        return _issue_native_financial_store(*methods)

    def _verified_head(self, writer: WriterConnection) -> FinancialPublication | None:
        """This writer's last verified head, only while its committed row is unchanged."""
        cached = _VERIFIED.get(writer)
        if cached is None:
            return None
        rows = writer.query(
            "SELECT " + _COLUMNS + " FROM risk_publication WHERE seq=?",  # noqa: S608 - fixed columns
            (cached.sequence,),
        )
        expected = (
            cached.sequence,
            cached.snapshot.decode("ascii"),
            cached.sha256,
            cached.previous_sha256,
            cached.risk_head,
            cached.audit_sequence,
            cached.ts_utc_ns,
        )
        return cached if rows == [expected] else None

    def _history(self, writer: WriterConnection) -> FinancialPublication | None:
        """The verified head of the append-only history.

        The first read of a writer (startup) verifies every row and the whole audit chain.
        Later reads verify only the rows and audit rows after the head this writer already
        verified, so the single writer's hot path does not grow with the history; any
        change of that head row falls back to the full verification.
        """
        require_full(writer)
        cacheable = type(writer) is WriterConnection
        start = self._verified_head(writer) if cacheable else None
        rows = writer.query(
            "SELECT " + _COLUMNS + " FROM risk_publication WHERE seq>? ORDER BY seq",  # noqa: S608 - fixed columns
            (0 if start is None else start.sequence,),
        )
        if start is None and not rows:
            return None
        audit = AuditLog(writer, self.owner.clock)
        if start is None:
            audit.verify()
        else:
            audit.verify_new()
        previous = None if start is None else start.sha256
        result = start
        first = 1 if start is None else start.sequence + 1
        for index, values in enumerate(rows, start=first):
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
            if audit.payload(audit_seq) != _payload(result):
                raise AuditWriteError("DB_FINANCIAL_AUDIT_CHANGED")
            previous = digest
        if result is None:
            raise AuditWriteError("DB_FINANCIAL_HISTORY_MISSING")
        if cacheable:
            _VERIFIED[writer] = result
        return result

    def _read(self, writer: WriterConnection) -> FinancialPublication | None:
        result = self._history(writer)
        if result is None:
            return None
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

    def _publish_pending(
        self, writer: WriterConnection, before: bytes | None, after: bytes
    ) -> FinancialPublication:
        """The original complete native publication body inside one caller transaction."""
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
            "SELECT risk_record_hash FROM audit_log WHERE risk_record_hash IS NOT NULL LIMIT 1"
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

    def _dispatch_checkpoint_pending(
        self, writer: WriterConnection, previous: FinancialPublication, after: bytes
    ) -> FinancialPublication:
        """Close the actual TX1 ledger step, with its entire native history still pinned."""
        current = self._history(writer)
        if current != previous:
            raise AuditWriteError("DB_FINANCIAL_TX1_PARENT_CHANGED")
        prior = decode_state(previous.snapshot)
        state = decode_state(after)
        if (
            state.head != prior.head
            or state.records != prior.records
            or state.books[0].revision != previous.sequence
            or prior.books[0].revision != previous.sequence - 1
        ):
            raise AuditWriteError("DB_FINANCIAL_TX1_COORDINATE_CHANGED")
        observed = last_snapshot(writer, RiskBook.LIVE)
        if observed is None or observed.get("ledger") != ledger_data(state.books[0].ledger):
            raise AuditWriteError("DB_FINANCIAL_TX1_LEDGER_CHANGED")
        sequence = previous.sequence + 1
        digest = _digest(after)
        timestamp = now(self.owner.clock)
        row = FinancialPublication(
            sequence, after, digest, previous.sha256, state.head, 0, timestamp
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
                previous.sha256,
                state.head,
                audit.sequence,
                timestamp,
            ),
        )
        return FinancialPublication(
            sequence, after, digest, previous.sha256, state.head, audit.sequence, timestamp
        )

    def _entry_data(
        self,
        intent: TradeIntent,
        decision: bytes,
        after: bytes,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
    ) -> tuple[NativeFinancialState, NativeFinancialState, DecisionReceipt]:
        proposed = decode_state(decision)
        final = decode_state(after)
        if record is not None and type(record) is not DispatchRecord:
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECORD_REQUIRED")
        intent = intent_copy(intent)
        receipts = [
            receipt
            for _, receipt in proposed.receipts
            if type(receipt.request) is EvaluationRequest and receipt.request.intent == intent
        ]
        if len(receipts) != 1 or type(receipts[0].records[-1]) is not RiskCheckRecord:
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECEIPT_REQUIRED")
        receipt = receipts[0]
        intent = receipt.request.intent
        approval = receipt.answer.approval
        if approval is None:
            if record is not None or event is not None or after != decision:
                raise AuditWriteError("DB_FINANCIAL_TX1_REFUSED_ENTRY")
        else:
            if (
                record is None
                or type(event) is not ReservationEvent
                or event.kind is not ReservationEventKind.DISPATCH
                or approval.reservation_id is None
            ):
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_DISPATCH_REQUIRED")
            step = mark_dispatched(proposed.books[0].ledger, approval.reservation_id, event)
            if step.faults or not (step.changed or step.duplicate):
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_DISPATCH_REFUSED")
            expected = (
                proposed
                if step.duplicate
                else replace(
                    proposed,
                    books=(
                        replace(
                            proposed.books[0],
                            revision=proposed.books[0].revision + 1,
                            ledger=step.ledger,
                        ),
                    ),
                )
            )
            if final != expected:
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_SUCCESSOR_CHANGED")

        return proposed, final, receipt

    def publish_entry(  # noqa: C901 - fixed native transaction guards stay together
        self,
        original_writer: object,
        before: bytes,
        decision: bytes,
        after: bytes,
        intent: TradeIntent,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
    ) -> None:
        """Commit actual native decision, intent and TX1 in ONE FULL writer transaction."""
        if type(original_writer) is not WriterThread or self.owner is not original_writer:
            raise AuditWriteError("DB_FINANCIAL_TX1_ORIGINAL_WRITER_CHANGED")
        self._verify_native_owner()
        bound = RiskPublicationRepository(original_writer)
        proposed, final, receipt = self._entry_data(intent, decision, after, record, event)
        intent = receipt.request.intent
        approval = receipt.answer.approval

        def write(writer: WriterConnection) -> None:
            require_full(writer)
            with writer.transaction():
                if self.owner is not original_writer:
                    raise AuditWriteError("DB_FINANCIAL_TX1_ORIGINAL_WRITER_CHANGED")
                previous = bound._read(writer)
                if previous is None or previous.snapshot != before:
                    raise AuditWriteError("DB_FINANCIAL_CAS_LOST")
                if decision != before:
                    previous = bound._publish_pending(writer, before, decision)
                intents = IntentRepository(original_writer, timeout_ms=500)
                if record is not None and writer.query(
                    "SELECT dk FROM dispatch WHERE dk=?", (key_text(record.key),)
                ):
                    if before != decision or after != decision or approval is None or event is None:
                        raise AuditWriteError("DB_FINANCIAL_TX1_REPLAY_CHANGED")
                    replay = intents.tx1_pending(
                        writer,
                        intent=intent,
                        approval=approval,
                        verdict=receipt.answer.verdict,
                        dispatch=record,
                        ledger=proposed.books[0].ledger,
                        event=event,
                    )
                    if not replay.duplicate or replay.ledger != final.books[0].ledger:
                        raise AuditWriteError("DB_FINANCIAL_TX1_REPLAY_LEDGER_CHANGED")
                    return
                intents.receive_pending(writer, intent)
                check = receipt.records[-1]
                if type(check) is not RiskCheckRecord:
                    raise AuditWriteError("DB_FINANCIAL_TX1_RISK_CHECK_REQUIRED")
                intents.verdict_pending(writer, check)
                if approval is None:
                    return
                if record is None or event is None:
                    raise AuditWriteError("DB_FINANCIAL_TX1_DISPATCH_DISAPPEARED")
                committed = intents.tx1_pending(
                    writer,
                    intent=intent,
                    approval=approval,
                    verdict=receipt.answer.verdict,
                    dispatch=record,
                    ledger=proposed.books[0].ledger,
                    event=event,
                )
                if committed.duplicate or committed.ledger != final.books[0].ledger:
                    raise AuditWriteError("DB_FINANCIAL_TX1_COMMITTED_LEDGER_CHANGED")
                bound._dispatch_checkpoint_pending(writer, previous, after)
                actual = bound._read(writer)
                if actual is None or actual.snapshot != after:
                    raise AuditWriteError("DB_FINANCIAL_TX1_FINAL_SNAPSHOT_CHANGED")

        original_writer.call(write)

    def complete_fill_pending(
        self,
        writer: WriterConnection,
        before: bytes,
        candidates: tuple[bytes, ...],
        data: FillPublicationData,
    ) -> None:
        """Close original OMS SQL effects with the complete native financial checkpoint chain."""
        require_full(writer)
        if type(data) is not FillPublicationData:
            raise AuditWriteError("DB_FINANCIAL_OMS_NATIVE_DATA_REQUIRED")
        previous = self._history(writer)
        if previous is None or previous.snapshot != before:
            raise AuditWriteError("DB_FINANCIAL_OMS_PARENT_CHANGED")
        prior = decode_state(before)
        if prior.books[0].ledger != data.ledger_before or len(candidates) != len(data.events):
            raise AuditWriteError("DB_FINANCIAL_OMS_PREPARED_LEDGER_CHANGED")
        for raw, event in zip(candidates, data.events, strict=True):
            state = decode_state(raw)
            if event.kind is ReservationEventKind.FILL:
                step = native_apply_fill(prior.books[0].ledger, data.reservation_id, event)
            elif event.kind is ReservationEventKind.TERMINAL:
                step = confirm_terminal(prior.books[0].ledger, data.reservation_id, event)
            else:
                raise AuditWriteError("DB_FINANCIAL_OMS_LIFECYCLE_KIND_REFUSED")
            if step.duplicate or step.faults or not step.changed:
                raise AuditWriteError("DB_FINANCIAL_OMS_LIFECYCLE_NOT_FRESH")
            expected = replace(
                prior,
                books=(
                    replace(
                        prior.books[0], revision=prior.books[0].revision + 1, ledger=step.ledger
                    ),
                ),
            )
            if state != expected or state.books[0].revision != previous.sequence:
                raise AuditWriteError("DB_FINANCIAL_OMS_COMPLETE_SUCCESSOR_CHANGED")
            sequence = previous.sequence + 1
            digest = _digest(raw)
            timestamp = now(self.owner.clock)
            row = FinancialPublication(
                sequence, raw, digest, previous.sha256, state.head, 0, timestamp
            )
            audit = AuditLog(writer, self.owner.clock).append_pending(
                "RISK_FINANCIAL_PUBLICATION",
                _payload(row),
                AuditContext("SYSTEM", "risk.financial.publication", RiskBook.LIVE),
            )
            writer.execute(
                "INSERT INTO risk_publication(seq,book,snapshot_json,snapshot_sha256,"
                "previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns) VALUES(?,?,?,?,?,?,?,?)",
                (
                    sequence,
                    RiskBook.LIVE.value,
                    raw.decode("ascii"),
                    digest,
                    previous.sha256,
                    state.head,
                    audit.sequence,
                    timestamp,
                ),
            )
            previous = FinancialPublication(
                sequence, raw, digest, previous.sha256, state.head, audit.sequence, timestamp
            )
            prior = state
        observed = last_snapshot(writer, RiskBook.LIVE)
        if (
            prior.books[0].ledger != data.ledger_after
            or observed is None
            or observed.get("ledger") != ledger_data(data.ledger_after)
        ):
            raise AuditWriteError("DB_FINANCIAL_OMS_FINAL_LEDGER_CHANGED")
        actual = self._read(writer)
        expected_snapshot = candidates[-1] if candidates else before
        if actual is None or actual.snapshot != expected_snapshot:
            raise AuditWriteError("DB_FINANCIAL_OMS_FINAL_CHECKPOINT_CHANGED")

    def complete_order_outcome_pending(
        self,
        writer: WriterConnection,
        before: bytes,
        candidates: tuple[bytes, ...],
        data: OrderOutcomeData,
    ) -> None:
        """Close original OMS SQL effects with the complete native financial checkpoint chain."""
        require_full(writer)
        if type(data) is not OrderOutcomeData:
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_NATIVE_DATA_REQUIRED")
        events = () if data.lifecycle is None else (data.lifecycle,)
        previous = self._history(writer)
        if previous is None or previous.snapshot != before:
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_PARENT_CHANGED")
        prior = decode_state(before)
        if prior.books[0].ledger != data.ledger_before or len(candidates) != len(events):
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_PREPARED_LEDGER_CHANGED")
        for raw, event in zip(candidates, events, strict=True):
            state = decode_state(raw)
            if event.kind is ReservationEventKind.UNKNOWN:
                step = native_mark_unknown(prior.books[0].ledger, data.reservation_id, event)
            elif event.kind is ReservationEventKind.TERMINAL:
                step = confirm_terminal(prior.books[0].ledger, data.reservation_id, event)
            else:
                raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_LIFECYCLE_KIND_REFUSED")
            if step.duplicate or step.faults or not step.changed:
                raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_LIFECYCLE_NOT_FRESH")
            expected = replace(
                prior,
                books=(
                    replace(
                        prior.books[0], revision=prior.books[0].revision + 1, ledger=step.ledger
                    ),
                ),
            )
            if state != expected or state.books[0].revision != previous.sequence:
                raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_COMPLETE_SUCCESSOR_CHANGED")
            sequence = previous.sequence + 1
            digest = _digest(raw)
            timestamp = now(self.owner.clock)
            row = FinancialPublication(
                sequence, raw, digest, previous.sha256, state.head, 0, timestamp
            )
            audit = AuditLog(writer, self.owner.clock).append_pending(
                "RISK_FINANCIAL_PUBLICATION",
                _payload(row),
                AuditContext("SYSTEM", "risk.financial.publication", RiskBook.LIVE),
            )
            writer.execute(
                "INSERT INTO risk_publication(seq,book,snapshot_json,snapshot_sha256,"
                "previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns) VALUES(?,?,?,?,?,?,?,?)",
                (
                    sequence,
                    RiskBook.LIVE.value,
                    raw.decode("ascii"),
                    digest,
                    previous.sha256,
                    state.head,
                    audit.sequence,
                    timestamp,
                ),
            )
            previous = FinancialPublication(
                sequence, raw, digest, previous.sha256, state.head, audit.sequence, timestamp
            )
            prior = state
        observed = last_snapshot(writer, RiskBook.LIVE)
        if (
            prior.books[0].ledger != data.ledger_after
            or observed is None
            or observed.get("ledger") != ledger_data(data.ledger_after)
        ):
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_FINAL_LEDGER_CHANGED")
        actual = self._read(writer)
        expected_snapshot = candidates[-1] if candidates else before
        if actual is None or actual.snapshot != expected_snapshot:
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_FINAL_CHECKPOINT_CHANGED")
