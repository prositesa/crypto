"""E4/E11 actual FULL native financial publication before the memory-root swap.

The existing pending risk-record and H1 writers are used in one transaction.
The complete canonical native financial graph is append-only and audit-bound.
No SQL connection, risk calculation or LIVE authority is created here.

Bounded rows (P5 lane RiskDelta, P4 R8 rules): row 1 holds the complete genesis graph; every
later row holds ONE canonical step (``durable_state.FinancialStep``) that names its parent row
by digest. ``snapshot_sha256`` stays the SHA-256 of the stored body and the audit payload keeps
its original shape, so a step is bound exactly as a snapshot was. Each writer keeps the graph of
the head it verified; a publication checks and appends only its own step, and a changed head row
falls back to verifying and replaying the whole history from row 1. A complete row written
before this change (any row whose body is a snapshot) still reads back.

The head's whole-ledger digest (compared with the latest RESERVATION_LEDGER observation) is
computed once per installed ledger and kept on the head, and a TX1 dispatch step is checked
once. Verification debt outside this lane: ``keep_pending`` still loads/updates every H1 row and
writes the whole ledger into the RESERVATION_LEDGER payload, and ``last_snapshot`` parses that
whole payload, so those costs still grow with the retained H1 items (see ``durable_state``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final
from weakref import WeakKeyDictionary

from trader.risk.durable_repository import (
    NativeCapitalPublication,
    NativeFinancialStore,
    _issue_native_financial_store,
)
from trader.risk.durable_state import (
    FinancialHead,
    FinancialStep,
    PreparedStep,
    ReservationIndex,
    StepBase,
    audit_records,
    decode_state,
    decode_step,
    durable_state,
    is_step_body,
    prepare_step,
)
from trader.risk.memory_store import (
    AdmissionStamp,
    DecisionReceipt,
    EvaluationRequest,
    RecheckRequest,
    _Book,
    _recheck_key,
    _state_audit,
    _states,
    _trip_events,
)
from trader.risk.prepared import PreparedEntry
from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.connection import WriterConnection
from trader.store.journal_db import key_text
from trader.store.migrate import require_full
from trader.store.repos.execution import IntentRepository
from trader.store.repos.native import intent_copy
from trader.store.repos.order_machine import (
    OrderMachineRepository,
    _bind_machine,
    peek_machine,
    registered_machine,
)
from trader.store.repos.reservations import keep_pending, last_snapshot, ledger_data
from trader.store.repos.risk import append_pending
from trader.store.writer_thread import WriterThread
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_publication import (
    FillPublicationData,
    OrderOutcomeData,
    ReconPublicationData,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import (
    GENESIS_HASH,
    RiskCheckRecord,
    RiskEventRecord,
    RiskStateRecord,
    canonical_json,
)
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    confirm_terminal,
    mark_dispatched,
)
from trader_domain.risk_reservations import apply_fill as native_apply_fill
from trader_domain.risk_reservations import mark_unknown as native_mark_unknown
from trader_domain.risk_state import RiskState

if TYPE_CHECKING:
    from trader_domain.exec_machine import OrderRecord


@dataclass(frozen=True, slots=True)
class FinancialPublication:
    """The complete committed graph at the head (``load``): restart and inspection only."""

    sequence: int
    snapshot: bytes
    sha256: str
    previous_sha256: str | None
    risk_head: str
    audit_sequence: int
    ts_utc_ns: int


@dataclass(frozen=True, slots=True)
class PublicationRow:
    """One verified stored row: its body is the genesis snapshot or one step."""

    sequence: int
    body: bytes
    sha256: str
    previous_sha256: str | None
    risk_head: str
    audit_sequence: int
    ts_utc_ns: int


@dataclass(frozen=True, slots=True)
class _Verified:
    row: PublicationRow
    head: FinancialHead


_COLUMNS: Final = (
    "seq,snapshot_json,snapshot_sha256,previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns"
)
# The publication head each single-writer connection last verified (this process only), with
# the complete graph of that head. A work bound for the writer's hot path, never authority: the
# head row must still hold the same bytes, otherwise the whole history is verified again from
# seq 1. An entry is removed BEFORE its graph is advanced and stored again only after the row
# is written, so a failed publication never leaves a half-advanced graph behind.
_VERIFIED: Final[WeakKeyDictionary[WriterConnection, _Verified]] = WeakKeyDictionary()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ledger_hash(ledger: ReservationLedger) -> str:
    """The digest ``keep_pending`` records for exactly this ledger."""
    return hashlib.sha256(canonical_json(ledger_data(ledger)).encode("ascii")).hexdigest()


def _payload(row: PublicationRow) -> dict[str, object]:
    return {
        "table": "risk_publication",
        "sequence": row.sequence,
        "snapshot_sha256": row.sha256,
        "previous_snapshot_sha256": row.previous_sha256,
        "risk_head": row.risk_head,
    }


def _head_ledger_hash(head: FinancialHead) -> str:
    """``_ledger_hash`` of the head's ledger, computed once per installed ledger object."""
    known = head.ledger_hash
    if known is not None and known[0] is head.ledger:
        return known[1]
    digest = _ledger_hash(head.ledger)
    head.ledger_hash = (head.ledger, digest)
    return digest


def _observed_ledger(
    writer: WriterConnection, ledger: ReservationLedger, digest: str, reason: str
) -> None:
    """The latest H1 observation records exactly ``ledger`` (``digest`` is its ledger hash)."""
    observation = last_snapshot(writer, RiskBook.LIVE)
    if (
        observation is None
        or observation.get("ledger_revision") != ledger.revision
        or observation.get("ledger_hash") != digest
    ):
        raise AuditWriteError(reason)


def _observed_head(writer: WriterConnection, head: FinancialHead, reason: str) -> None:
    _observed_ledger(writer, head.ledger, _head_ledger_hash(head), reason)


def _successor_base(prepared: PreparedStep, parent: FinancialHead) -> StepBase:
    """The coordinates after ``prepared`` for a following pure H1 step of the same entry."""
    return StepBase(
        prepared.head,
        prepared.revision,
        prepared.states,
        prepared.ledger,
        parent.receipts,
        parent.contexts,
        ReservationIndex(prepared.appended, parent.reservations),
    )


def _same_coordinates(head: FinancialHead, base: StepBase) -> bool:
    """``head`` is exactly the parent ``base`` a pure H1 step was checked against."""
    return (
        head.head == base.head
        and head.revision == base.revision
        and head.states == base.states
        and head.ledger == base.ledger
    )


class RiskPublicationRepository:
    def __init__(self, owner: WriterThread) -> None:
        if type(owner) is not WriterThread or owner.schema.database_name != "core.db":
            raise AuditWriteError("DB_FINANCIAL_OWNER_REFUSED")
        self.owner = owner
        self._machine: OrderMachineRepository | None = peek_machine(owner)
        self._original_machine: OrderMachineRepository | None = self._machine

    def bind_order_machine(self, machine: OrderMachineRepository) -> None:
        """Bind once to the actual PRIMARY owner, never a per-call policy flag."""
        self._verify_native_owner()
        if type(machine) is not OrderMachineRepository or machine.owner is not self.owner:
            raise AuditWriteError("DB_FINANCIAL_MACHINE_OWNER_REFUSED")
        if self._original_machine is not None and self._original_machine is not machine:
            raise AuditWriteError("DB_FINANCIAL_MACHINE_OWNER_CHANGED")
        _bind_machine(self.owner, machine)
        self._machine = self._original_machine = machine

    def _verify_native_owner(self) -> None:
        if type(self) is not RiskPublicationRepository:
            raise AuditWriteError("DB_FINANCIAL_NATIVE_REPOSITORY_REFUSED")
        if type(self.owner) is not WriterThread or self.owner.schema.database_name != "core.db":
            raise AuditWriteError("DB_FINANCIAL_NATIVE_OWNER_REFUSED")
        if self._machine is not self._original_machine or (
            self._machine is not None
            and (
                type(self._machine) is not OrderMachineRepository
                or self._machine.owner is not self.owner
                or self._machine.clock is not self.owner.clock
            )
        ):
            raise AuditWriteError("DB_FINANCIAL_MACHINE_OWNER_CHANGED")
        self.owner.call(require_full)

    def load_snapshot(self) -> bytes | None:
        current = self.load()
        return None if current is None else current.snapshot

    def head_digest(self, *, wait_timeout_ms: int | None = None) -> str | None:
        """The verified head's digest: the bounded identity a native owner compares."""
        if wait_timeout_ms is None:
            row = self.owner.call(self._read)
        else:
            row = self.owner.call(self._read, wait_timeout_ms=wait_timeout_ms)
        return None if row is None else row.sha256

    def native_binding(self) -> NativeFinancialStore:
        self._verify_native_owner()
        methods = (
            self.load_snapshot,
            self.publish,
            self._verify_native_owner,
            self.publish_entry,
            self.head_digest,
        )
        return _issue_native_financial_store(
            *methods, source=self, writer=self.owner, capital=self.publish_capital
        )

    def _cached(self, writer: WriterConnection) -> _Verified | None:
        """This writer's last verified head, only while its committed row is unchanged."""
        cached = _VERIFIED.get(writer)
        if cached is None:
            return None
        row = cached.row
        rows = writer.query(
            "SELECT " + _COLUMNS + " FROM risk_publication WHERE seq=?",  # noqa: S608 - fixed columns
            (row.sequence,),
        )
        expected = (
            row.sequence,
            row.body.decode("ascii"),
            row.sha256,
            row.previous_sha256,
            row.risk_head,
            row.audit_sequence,
            row.ts_utc_ns,
        )
        return cached if rows == [expected] else None

    @staticmethod
    def _row(values: tuple[object, ...], index: int, previous: str | None) -> PublicationRow:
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
        return PublicationRow(seq, data, digest, prior, risk_head, audit_seq, timestamp)

    @staticmethod
    def _advance(head: FinancialHead | None, row: PublicationRow) -> FinancialHead:
        if is_step_body(row.body):
            if head is None:
                raise AuditWriteError("DB_FINANCIAL_GENESIS_REQUIRED")
            step = decode_step(row.body)
            head.commit(head.prepare(step), row.sha256)
            result = head
        else:
            # The genesis graph, or a complete row written before bounded steps existed.
            state = decode_state(row.body)
            if head is not None and (
                state.books[0].revision != head.revision + 1
                or state.records[: len(head.records)] != tuple(head.records)
            ):
                raise AuditWriteError("DB_FINANCIAL_RISK_COORDINATE_CHANGED")
            result = FinancialHead(state, row.sha256)
        if result.head != row.risk_head or result.revision != row.sequence - 1:
            raise AuditWriteError("DB_FINANCIAL_RISK_COORDINATE_CHANGED")
        return result

    def _history(self, writer: WriterConnection) -> _Verified | None:
        """The verified head of the append-only history and its complete graph.

        The first read of a writer (startup) verifies every row and the whole audit chain and
        replays every step from the genesis snapshot. Later reads verify and apply only the
        rows after the head this writer already verified, so the single writer's hot path does
        not grow with the history; any change of that head row falls back to the full one.
        """
        require_full(writer)
        cacheable = type(writer) is WriterConnection
        start = self._cached(writer) if cacheable else None
        rows = writer.query(
            "SELECT " + _COLUMNS + " FROM risk_publication WHERE seq>? ORDER BY seq",  # noqa: S608 - fixed columns
            (0 if start is None else start.row.sequence,),
        )
        if start is None and not rows:
            return None
        audit = AuditLog(writer, self.owner.clock)
        if start is None:
            audit.verify()
        else:
            audit.verify_new()
        if not rows and start is not None:
            return start
        if cacheable:
            _VERIFIED.pop(writer, None)
        result = start
        first = 1 if start is None else start.row.sequence + 1
        for index, values in enumerate(rows, start=first):
            row = self._row(values, index, None if result is None else result.row.sha256)
            if audit.payload(row.audit_sequence) != _payload(row):
                raise AuditWriteError("DB_FINANCIAL_AUDIT_CHANGED")
            result = _Verified(row, self._advance(None if result is None else result.head, row))
        if result is None:
            raise AuditWriteError("DB_FINANCIAL_HISTORY_MISSING")
        if cacheable:
            _VERIFIED[writer] = result
        return result

    def _verified(self, writer: WriterConnection) -> _Verified | None:
        result = self._history(writer)
        if result is not None:
            _observed_head(writer, result.head, "DB_FINANCIAL_LEDGER_CHANGED")
        return result

    def _read(self, writer: WriterConnection) -> PublicationRow | None:
        result = self._verified(writer)
        return None if result is None else result.row

    def load(self, *, wait_timeout_ms: int | None = None) -> FinancialPublication | None:
        def read(writer: WriterConnection) -> FinancialPublication | None:
            result = self._verified(writer)
            if result is None:
                return None
            row = result.row
            return FinancialPublication(
                row.sequence,
                result.head.snapshot(),
                row.sha256,
                row.previous_sha256,
                row.risk_head,
                row.audit_sequence,
                row.ts_utc_ns,
            )

        if wait_timeout_ms is None:
            return self.owner.call(read)
        return self.owner.call(read, wait_timeout_ms=wait_timeout_ms)

    def _append(
        self,
        writer: WriterConnection,
        current: _Verified | None,
        body: bytes,
        prepared: PreparedStep | None,
        *,
        owner: WriterThread | None = None,
    ) -> _Verified:
        """Write one verified row and advance the cached graph (pop first, store after)."""
        actual_owner = self.owner if owner is None else owner
        cacheable = type(writer) is WriterConnection
        if cacheable:
            _VERIFIED.pop(writer, None)
        sequence = 1 if current is None else current.row.sequence + 1
        digest = _digest(body)
        prior_digest = None if current is None else current.row.sha256
        if current is None or prepared is None:
            if current is not None:
                raise AuditWriteError("DB_FINANCIAL_STEP_REQUIRED")
            head = FinancialHead(decode_state(body), digest)
        else:
            head = current.head
            head.commit(prepared, digest)
        if head.revision != sequence - 1:
            raise AuditWriteError("DB_FINANCIAL_RISK_COORDINATE_CHANGED")
        timestamp = now(actual_owner.clock)
        draft = PublicationRow(sequence, body, digest, prior_digest, head.head, 0, timestamp)
        audit = AuditLog(writer, actual_owner.clock).append_pending(
            "RISK_FINANCIAL_PUBLICATION",
            _payload(draft),
            AuditContext("SYSTEM", "risk.financial.publication", RiskBook.LIVE),
        )
        writer.execute(
            "INSERT INTO risk_publication(seq,book,snapshot_json,snapshot_sha256,"
            "previous_snapshot_sha256,risk_head,audit_seq,ts_utc_ns) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                sequence,
                RiskBook.LIVE.value,
                body.decode("ascii"),
                digest,
                prior_digest,
                head.head,
                audit.sequence,
                timestamp,
            ),
        )
        result = _Verified(
            PublicationRow(
                sequence, body, digest, prior_digest, head.head, audit.sequence, timestamp
            ),
            head,
        )
        if cacheable:
            _VERIFIED[writer] = result
        return result

    @staticmethod
    def _proposal(parent: str | None, body: bytes) -> FinancialStep | None:
        if type(body) is not bytes:
            raise AuditWriteError("DB_FINANCIAL_BODY_REQUIRED")
        if parent is None:
            proposed = decode_state(body)
            if proposed.head != GENESIS_HASH or proposed.records or proposed.receipts:
                raise AuditWriteError("DB_FINANCIAL_GENESIS_REQUIRED")
            if proposed.books[0].revision != 0:
                raise AuditWriteError("DB_FINANCIAL_GENESIS_REVISION_REQUIRED")
            return None
        if type(parent) is not str:
            raise AuditWriteError("DB_FINANCIAL_PARENT_REQUIRED")
        step = decode_step(body)
        if step.parent != parent:
            raise AuditWriteError("DB_FINANCIAL_STEP_PARENT_CHANGED")
        return step

    def publish(self, parent: str | None, body: bytes) -> PublicationRow:
        """Append the genesis snapshot (``parent`` None) or ONE step on the head ``parent``."""
        step = self._proposal(parent, body)

        def write(writer: WriterConnection) -> PublicationRow:
            with writer.transaction():
                return self._publish_pending(writer, parent, body, step).row

        return self.owner.call(write)

    async def publish_capital(
        self, expected_owner: object, parent: str, body: bytes, deadline_ns: int
    ) -> NativeCapitalPublication | None:
        """One capital state unit through the SAME original FULL transaction and CAS."""
        owner = self.owner
        if expected_owner is not owner:
            raise AuditWriteError("DB_CAPITAL_ORIGINAL_WRITER_CHANGED")
        clock = owner.clock
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original absolute capital deadline required")

        def check() -> None:
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("capital publication deadline expired")

        check()
        step = self._proposal(parent, body)
        if step is None:
            raise AuditWriteError("DB_CAPITAL_EXISTING_FINANCIAL_PARENT_REQUIRED")
        check()

        def write(writer: WriterConnection) -> NativeCapitalPublication | None:
            if self.owner is not owner or not owner.audit_connection_is_owned(writer):
                raise AuditWriteError("DB_CAPITAL_ORIGINAL_WRITER_REQUIRED")
            require_full(writer)
            try:
                with writer.transaction():
                    with writer.read_budget(check):
                        current = self._verified(writer)
                        if current is None or current.row.sha256 != parent:
                            return None
                        prepared = current.head.prepare(step)
                        self._capital_state(current.head, prepared)
                        check()
                    result = self._write_step(writer, current, body, prepared, owner=owner).row
                    check()
                # No late deadline refusal after the original COMMIT succeeds.
                return NativeCapitalPublication(
                    result.sequence,
                    result.sha256,
                    result.risk_head,
                    result.audit_sequence,
                    result.ts_utc_ns,
                )
            except BaseException:
                # _append advances the original hot-path cache before COMMIT;
                # rollback must make the next read replay the real stored head.
                _VERIFIED.pop(writer, None)
                raise

        return await owner.run(write)

    @staticmethod
    def _capital_state(head: FinancialHead, prepared: PreparedStep) -> None:
        """Reuse original state-event semantics against the ACTUAL Store parent."""
        if any(not isinstance(row, RiskEventRecord | RiskStateRecord) for row in prepared.audit):
            raise AuditWriteError("DB_CAPITAL_STATE_EVENTS_REQUIRED")
        records = tuple(
            row for row in prepared.audit if isinstance(row, RiskEventRecord | RiskStateRecord)
        )
        stamp = AdmissionStamp(RiskBook.LIVE, head.revision, head.head)
        checked = _state_audit(records, stamp)
        updates = tuple(
            RiskState.model_validate(row.state)
            for row in checked
            if isinstance(row, RiskStateRecord)
        )
        book = _Book(head.revision, head.states, head.ledger, tuple(head.cash_holds), None)
        states = _states(book, updates, checked, state_copy=durable_state)
        _trip_events(head.states, states, checked)
        if (
            states != prepared.states
            or prepared.ledger != head.ledger
            or prepared.receipts
            or prepared.contexts
            or prepared.cash_holds
        ):
            raise AuditWriteError("DB_CAPITAL_CHANGED_OTHER_FINANCIAL_FACTS")

    def _publish_pending(
        self,
        writer: WriterConnection,
        parent: str | None,
        body: bytes,
        step: FinancialStep | None,
    ) -> _Verified:
        """The complete native publication of one step inside one caller transaction."""
        current = self._verified(writer)
        if current is not None and current.row.body == body:
            if current.row.previous_sha256 == parent:
                return current
            raise AuditWriteError("DB_FINANCIAL_REPLAY_PARENT_CHANGED")
        if (current is None) != (parent is None) or (
            current is not None and current.row.sha256 != parent
        ):
            raise AuditWriteError("DB_FINANCIAL_CAS_LOST")
        if current is None:
            if writer.query(
                "SELECT risk_record_hash FROM audit_log WHERE risk_record_hash IS NOT NULL LIMIT 1"
            ):
                raise AuditWriteError("DB_FINANCIAL_UNOWNED_HISTORY")
            genesis = decode_state(body)
            for record in audit_records(genesis):
                append_pending(writer, self.owner, record)
            keep_pending(writer, self.owner, genesis.books[0].ledger, None)
            return self._append(writer, None, body, None)
        if step is None:
            raise AuditWriteError("DB_FINANCIAL_STEP_REQUIRED")
        return self._write_step(writer, current, body, current.head.prepare(step))

    def _write_step(
        self,
        writer: WriterConnection,
        current: _Verified,
        body: bytes,
        prepared: PreparedStep,
        *,
        owner: WriterThread | None = None,
    ) -> _Verified:
        """The step's own records and H1 ledger through the original writers, then its row."""
        actual_owner = self.owner if owner is None else owner
        for record in prepared.audit:
            append_pending(writer, actual_owner, record)
        if prepared.ledger is not current.head.ledger:
            keep_pending(writer, actual_owner, prepared.ledger, current.head.ledger.revision)
        return self._append(writer, current, body, prepared, owner=actual_owner)

    def _dispatch_checkpoint_pending(
        self,
        writer: WriterConnection,
        previous: _Verified,
        body: bytes | None,
        step: FinancialStep | None,
        prepared: PreparedStep | None,
        base: StepBase,
    ) -> _Verified:
        """Close the actual TX1 ledger step on its exact verified parent.

        ``prepared`` is the check of ``step`` (decoded from ``body``) that ``_entry_final`` made
        against ``base``; it is reused only while the verified head is exactly that parent.
        """
        current = self._history(writer)
        if current is None or current.row != previous.row:
            raise AuditWriteError("DB_FINANCIAL_TX1_PARENT_CHANGED")
        if (
            body is None
            or step is None
            or prepared is None
            or step.parent != current.row.sha256
            or not _same_coordinates(current.head, base)
            or not prepared.ledger_only
            or prepared.revision != current.row.sequence
        ):
            raise AuditWriteError("DB_FINANCIAL_TX1_COORDINATE_CHANGED")
        digest = _ledger_hash(prepared.ledger)
        _observed_ledger(writer, prepared.ledger, digest, "DB_FINANCIAL_TX1_LEDGER_CHANGED")
        result = self._append(writer, current, body, prepared)
        result.head.ledger_hash = (prepared.ledger, digest)
        return result

    @staticmethod
    def _entry_receipt(
        intent: TradeIntent,
        decided: PreparedStep | None,
        head: FinancialHead,
    ) -> DecisionReceipt:
        key = (intent.book, intent.intent_id)
        pending = dict(decided.receipts) if decided is not None else {}
        receipt = pending.get(key)
        if receipt is None:
            receipt = head.receipts.get(key)
        if (
            receipt is None
            or type(receipt.request) is not EvaluationRequest
            or receipt.request.intent != intent
            or type(receipt.records[-1]) is not RiskCheckRecord
        ):
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECEIPT_REQUIRED")
        seen: set[str] = set()
        while True:
            parent = receipt.records[-1].record_hash
            if parent in seen:
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECEIPT_REQUIRED")
            seen.add(parent)
            key = _recheck_key(intent, parent)
            following = pending.get(key)
            if following is None:
                following = head.receipts.get(key)
            if following is None:
                return receipt
            if (
                type(following.request) is not RecheckRequest
                or following.request.intent != intent
                or following.request.prior_record_hash != parent
                or following.request_content != receipt.request_content
                or type(following.records[-1]) is not RiskCheckRecord
            ):
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECEIPT_REQUIRED")
            receipt = following

    @staticmethod
    def _entry_final(
        receipt: DecisionReceipt,
        proposed: StepBase,
        dispatch: FinancialStep | None,
        parent: str,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
    ) -> tuple[ReservationLedger, PreparedStep | None]:
        """The ledger after the dispatch fact (the original H1 transition, step-checked) and
        that check of the dispatch step against ``proposed`` (None: no dispatch step)."""
        approval = receipt.answer.approval
        if approval is None:
            if record is not None or event is not None or dispatch is not None:
                raise AuditWriteError("DB_FINANCIAL_TX1_REFUSED_ENTRY")
            return proposed.ledger, None
        if (
            record is None
            or type(event) is not ReservationEvent
            or event.kind is not ReservationEventKind.DISPATCH
            or approval.reservation_id is None
        ):
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_DISPATCH_REQUIRED")
        step = mark_dispatched(proposed.ledger, approval.reservation_id, event)
        if step.faults or not (step.changed or step.duplicate):
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_DISPATCH_REFUSED")
        if step.duplicate:
            if dispatch is not None:
                raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_SUCCESSOR_CHANGED")
            return proposed.ledger, None
        if dispatch is None or dispatch.parent != parent:
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_SUCCESSOR_CHANGED")
        final = prepare_step(proposed, dispatch)
        if not final.ledger_only or final.ledger != step.ledger:
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_SUCCESSOR_CHANGED")
        return final.ledger, final

    def publish_entry(  # noqa: C901, PLR0913, PLR0915, PLR0917 -- Fixed native transaction and actual snapshot lease stay together
        self,
        original_writer: object,
        parent: str,
        decision: bytes | None,
        dispatch: bytes | None,
        intent: TradeIntent,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
        order: OrderRecord | None = None,
        prepared: PreparedEntry | None = None,
    ) -> None:
        """Commit actual native decision, intent and TX1 in ONE FULL writer transaction.

        ``decision`` is the decision step on ``parent`` (None: the decision was committed
        before); ``dispatch`` is the dispatch step after it (None: nothing to dispatch).
        """
        if type(original_writer) is not WriterThread or self.owner is not original_writer:
            raise AuditWriteError("DB_FINANCIAL_TX1_ORIGINAL_WRITER_CHANGED")
        self._verify_native_owner()
        bound = RiskPublicationRepository(original_writer)
        if record is not None and type(record) is not DispatchRecord:
            raise AuditWriteError("DB_FINANCIAL_TX1_NATIVE_RECORD_REQUIRED")
        if type(parent) is not str:
            raise AuditWriteError("DB_FINANCIAL_CAS_LOST")
        intent = intent_copy(intent)
        decision_step = None if decision is None else self._proposal(parent, decision)
        dispatch_step = None if dispatch is None else decode_step(dispatch)

        binding = self._machine
        machine = None
        if (
            record is not None
            and record.key.purpose is DispatchPurpose.PRIMARY
            and record.scope.book is RiskBook.LIVE
        ):
            machine = registered_machine(original_writer)
            if binding is not machine or self._original_machine is not machine:
                raise AuditWriteError("DB_FINANCIAL_MACHINE_OWNER_CHANGED")
        command = None
        if machine is not None and record is not None:
            if (
                record.key.purpose is not DispatchPurpose.PRIMARY
                or type(prepared) is not PreparedEntry
            ):
                raise AuditWriteError("DB_FINANCIAL_MACHINE_PRIMARY_OWNER_REQUIRED")
            command = machine.prepare_primary(prepared, record, order)
        elif order is not None:
            raise AuditWriteError("DB_FINANCIAL_MACHINE_BINDING_REQUIRED")

        def write(writer: WriterConnection) -> None:  # noqa: C901, PLR0912 -- Fresh and retained native TX1 must share the same transaction.
            require_full(writer)
            if machine is not None and command is not None:
                machine.before_primary_pending(writer, command.record.key)
            with writer.transaction():
                if self.owner is not original_writer or self._machine is not binding:
                    raise AuditWriteError("DB_FINANCIAL_TX1_ORIGINAL_WRITER_CHANGED")
                previous = bound._verified(writer)
                if previous is None or previous.row.sha256 != parent:
                    raise AuditWriteError("DB_FINANCIAL_CAS_LOST")
                head = previous.head
                decided = None if decision_step is None else head.prepare(decision_step)
                receipt = self._entry_receipt(intent, decided, head)
                proposed = head.base() if decided is None else _successor_base(decided, head)
                step_parent = parent if decision is None else _digest(decision)
                final, dispatched = self._entry_final(
                    receipt, proposed, dispatch_step, step_parent, record, event
                )
                approval = receipt.answer.approval
                if decision is not None and decided is not None:
                    previous = bound._write_step(writer, previous, decision, decided)
                intents = IntentRepository(original_writer, timeout_ms=500)
                if record is not None and writer.query(
                    "SELECT dk FROM dispatch WHERE dk=?", (key_text(record.key),)
                ):
                    if (
                        decision is not None
                        or dispatch is not None
                        or approval is None
                        or event is None
                    ):
                        raise AuditWriteError("DB_FINANCIAL_TX1_REPLAY_CHANGED")
                    replay = intents.tx1_pending(
                        writer,
                        intent=receipt.request.intent,
                        approval=approval,
                        verdict=receipt.answer.verdict,
                        dispatch=record,
                        ledger=proposed.ledger,
                        event=event,
                    )
                    if not replay.duplicate or replay.ledger != final:
                        raise AuditWriteError("DB_FINANCIAL_TX1_REPLAY_LEDGER_CHANGED")
                    if machine is not None and command is not None:
                        machine.retained_pending(writer, command)
                    return
                intents.receive_pending(writer, receipt.request.intent)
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
                    intent=receipt.request.intent,
                    approval=approval,
                    verdict=receipt.answer.verdict,
                    dispatch=record,
                    ledger=proposed.ledger,
                    event=event,
                )
                if committed.duplicate or committed.ledger != final:
                    raise AuditWriteError("DB_FINANCIAL_TX1_COMMITTED_LEDGER_CHANGED")
                if machine is not None and command is not None:
                    if dispatch is None:
                        raise AuditWriteError("DB_FINANCIAL_MACHINE_DISPATCH_REQUIRED")
                    machine.create_pending(writer, command, _digest(dispatch))
                bound._dispatch_checkpoint_pending(
                    writer, previous, dispatch, dispatch_step, dispatched, proposed
                )
                actual = bound._read(writer)
                if actual is None or dispatch is None or actual.sha256 != _digest(dispatch):
                    raise AuditWriteError("DB_FINANCIAL_TX1_FINAL_SNAPSHOT_CHANGED")
                if machine is not None and command is not None:
                    machine.current_pending(writer, record.key)

        try:
            original_writer.call(write)
        finally:
            # Original complete native call has returned; never retire an in-flight
            # actor/Writer operation merely because an async observer left.
            if machine is not None and command is not None:
                machine.retire_primary(command)

    def _lifecycle_pending(  # noqa: PLR0913 - the fixed native OMS facts
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        events: tuple[ReservationEvent, ...],
        *,
        reservation_id: str,
        ledgers: tuple[ReservationLedger, ReservationLedger],
        fresh: ReservationEventKind,
        prefix: str,
    ) -> None:
        """Close original OMS SQL effects with one pure H1 step per lifecycle fact."""
        current = self._history(writer)
        if current is None or current.row.sha256 != before:
            raise AuditWriteError(prefix + "_PARENT_CHANGED")
        prior = current.head.ledger
        if prior != ledgers[0] or len(candidates) != len(events):
            raise AuditWriteError(prefix + "_PREPARED_LEDGER_CHANGED")
        for raw, event in zip(candidates, events, strict=True):
            if event.kind is fresh is ReservationEventKind.FILL:
                step = native_apply_fill(prior, reservation_id, event)
            elif event.kind is fresh is ReservationEventKind.UNKNOWN:
                step = native_mark_unknown(prior, reservation_id, event)
            elif event.kind is ReservationEventKind.TERMINAL:
                step = confirm_terminal(prior, reservation_id, event)
            else:
                raise AuditWriteError(prefix + "_LIFECYCLE_KIND_REFUSED")
            if step.duplicate or step.faults or not step.changed:
                raise AuditWriteError(prefix + "_LIFECYCLE_NOT_FRESH")
            proposal = decode_step(raw)
            if proposal.parent != current.row.sha256:
                raise AuditWriteError(prefix + "_COMPLETE_SUCCESSOR_CHANGED")
            prepared = current.head.prepare(proposal)
            if (
                not prepared.ledger_only
                or prepared.ledger != step.ledger
                or prepared.revision != current.row.sequence
            ):
                raise AuditWriteError(prefix + "_COMPLETE_SUCCESSOR_CHANGED")
            current = self._append(writer, current, raw, prepared)
            prior = prepared.ledger
        if prior != ledgers[1]:
            raise AuditWriteError(prefix + "_FINAL_LEDGER_CHANGED")
        # The head's ledger equals ``ledgers[1]``; its digest is computed once and kept.
        _observed_head(writer, current.head, prefix + "_FINAL_LEDGER_CHANGED")
        actual = self._read(writer)
        expected = _digest(candidates[-1]) if candidates else before
        if actual is None or actual.sha256 != expected:
            raise AuditWriteError(prefix + "_FINAL_CHECKPOINT_CHANGED")

    def complete_reconciliation_pending(
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        data: ReconPublicationData,
    ) -> None:
        """Verify every original lifecycle step in the SAME native FULL transaction."""
        require_full(writer)
        if (
            type(data) is not ReconPublicationData
            or data.financial_before != before
            or len(candidates) != len(data.lifecycle)
        ):
            raise AuditWriteError("DB_FINANCIAL_RECON_DATA_CHANGED")
        current = self._history(writer)
        if (
            current is None
            or current.row.sha256 != before
            or current.head.ledger != data.ledger_before
        ):
            raise AuditWriteError("DB_FINANCIAL_RECON_PARENT_CHANGED")
        ledger = data.ledger_before
        cursor = before
        for raw, item in zip(candidates, data.lifecycle, strict=True):
            event = item.event
            if event.kind is ReservationEventKind.FILL:
                step = native_apply_fill(ledger, item.reservation_id, event)
            elif event.kind is ReservationEventKind.TERMINAL:
                step = confirm_terminal(ledger, item.reservation_id, event)
            elif event.kind is ReservationEventKind.UNKNOWN:
                step = native_mark_unknown(ledger, item.reservation_id, event)
            else:
                raise AuditWriteError("DB_FINANCIAL_RECON_LIFECYCLE_REFUSED")
            # Each financial step verifies its matching physical reservation
            # revision. All steps still share the caller's ONE FULL transaction;
            # a later failure rolls back every intermediate ledger and order.
            keep_pending(writer, self.owner, step.ledger, ledger.revision)
            self._lifecycle_pending(
                writer,
                cursor,
                (raw,),
                (event,),
                reservation_id=item.reservation_id,
                ledgers=(ledger, step.ledger),
                fresh=event.kind,
                prefix="DB_FINANCIAL_RECON",
            )
            ledger, cursor = step.ledger, _digest(raw)
        if ledger != data.ledger_after:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_LEDGER_CHANGED")
        # An ACK/position adoption with no financial event keeps the complete
        # existing ledger and original cash holds; it never fabricates a release.
        actual = self._read(writer)
        if actual is None or actual.sha256 != cursor:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_HEAD_CHANGED")
        completed = self._history(writer)
        if completed is None or completed.row.sha256 != cursor:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_HEAD_CHANGED")
        _observed_head(writer, completed.head, "DB_FINANCIAL_RECON_FINAL_LEDGER_CHANGED")

    def complete_fill_pending(
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        data: FillPublicationData,
    ) -> None:
        """Close original OMS SQL effects with the native financial step chain."""
        require_full(writer)
        if type(data) is not FillPublicationData:
            raise AuditWriteError("DB_FINANCIAL_OMS_NATIVE_DATA_REQUIRED")
        self._lifecycle_pending(
            writer,
            before,
            candidates,
            data.events,
            reservation_id=data.reservation_id,
            ledgers=(data.ledger_before, data.ledger_after),
            fresh=ReservationEventKind.FILL,
            prefix="DB_FINANCIAL_OMS",
        )

    def complete_order_outcome_pending(
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        data: OrderOutcomeData,
    ) -> None:
        """Close original OMS SQL effects with the native financial step chain."""
        require_full(writer)
        if type(data) is not OrderOutcomeData:
            raise AuditWriteError("DB_FINANCIAL_OMS_OUTCOME_NATIVE_DATA_REQUIRED")
        events = () if data.lifecycle is None else (data.lifecycle,)
        self._lifecycle_pending(
            writer,
            before,
            candidates,
            events,
            reservation_id=data.reservation_id,
            ledgers=(data.ledger_before, data.ledger_after),
            fresh=ReservationEventKind.UNKNOWN,
            prefix="DB_FINANCIAL_OMS_OUTCOME",
        )
