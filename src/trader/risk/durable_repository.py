"""E4/E11 separate native durable financial owner over the actual FULL Store binding.

MemoryRiskRepository keeps its original policy and remains nondurable. This
owner reuses the same native preparation, H1, cash, context and audit algorithms;
only native durable-state copying and the actual pre-publication commit differ.
"""

from __future__ import annotations

import asyncio
from asyncio import Lock as AdmissionLock
from dataclasses import dataclass
from threading import Lock
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from trader.risk.clock_source import OwnedClockConfig, _copy_clock_config, _new_clock_snapshot
from trader.risk.durable_state import (
    body_digest,
    durable_state,
    encode_root,
    encode_step,
    restore_root,
)
from trader.risk.market_source import OwnedMarketController
from trader.risk.memory_store import (
    _EXPIRY_ATTEMPTS,
    _HASH,
    AdmissionStamp,
    AnchoredDecision,
    BookSnapshot,
    CashBudgetRejected,
    Committed,
    DecisionReceipt,
    DecisionRequest,
    InvalidCommit,
    LifecycleApplied,
    MemoryRiskRepository,
    OwnedClockController,
    PreparedDecision,
    PreparedStateEvents,
    RecheckRequest,
    RequestConflict,
    Stale,
    StateEventsCommitted,
    _Book,
    _cash_views,
    _FeeAssociate,
    _FeeCurrent,
    _hold_fee_operations,
    _ledger,
    _lifecycle,
    _lifecycle_unit,
    _model,
    _OwnedClock,
    _raised,
    _receipt,
    _request,
    _Root,
    _stamp,
    _state_audit,
    _state_items,
    _states,
    _transition,
    _trip_events,
    _tuple,
)
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.risk.reservations import Dispatch, Fill, Terminal, Unknown
from trader.risk.virtual_account import VirtualGenesisUnavailable, _owned_reading, _PendingVirtual
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord
from trader_domain.exec_publication import (
    PreparedFill,
    PreparedOrderOutcome,
    PreparedReconPublication,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError, GateAnswer
from trader_domain.risk_records import (
    GENESIS_HASH,
    CapitalAllocationChanged,
    EventKind,
    RecordKind,
    RiskEventRecord,
    RiskStateRecord,
    content_hash,
    plain_object,
)
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    expire,
)
from trader_domain.risk_state import LiveCapitalState, StateStatus
from trader_domain.risk_verdict import ApprovedProtectionIntent
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager
    from decimal import Decimal

    from trader.risk.paper_config import PaperConfigurationOwner
    from trader.risk.paper_guard import PaperGuardOwner
    from trader.risk.reservations import LifecycleEvent
    from trader.risk.virtual_account import VirtualAccount
    from trader_domain.risk_state import RiskState


@dataclass(frozen=True, slots=True, kw_only=True)
class CapitalValues:
    """Target DATA only; the original Core creates the journal reference and revision."""

    mode: Literal["SMALL", "LADDER"]
    rung: Decimal
    ai_share: Decimal | None
    ai_source_ref: str | None
    step_started_exchange_ms: int
    drawdown_trip_id: str | None
    drawdown_resume_ref: str | None
    step_facts_ref: str | None

    def state(self, *, source_ref: str, revision: int) -> LiveCapitalState:
        return LiveCapitalState(
            mode=self.mode,
            rung=self.rung,
            ai_share=self.ai_share,
            ai_source_ref=self.ai_source_ref,
            step_started_exchange_ms=self.step_started_exchange_ms,
            drawdown_trip_id=self.drawdown_trip_id,
            drawdown_resume_ref=self.drawdown_resume_ref,
            step_facts_ref=self.step_facts_ref,
            source_ref=source_ref,
            revision=revision,
        )


@dataclass(frozen=True, slots=True)
class NativeCapitalPublication:
    """Coordinates returned by the SAME original financial FULL transaction."""

    sequence: int
    body_sha256: str
    risk_head: str
    audit_sequence: int
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class CapitalCommitted:
    change: StateEventsCommitted
    capital: LiveCapitalState
    publication: NativeCapitalPublication


type _CapitalPublisher = Callable[
    [object, str, bytes, int], Awaitable[NativeCapitalPublication | None]
]

type _EntryPublisher = Callable[
    [
        object,
        str,
        bytes | None,
        bytes | None,
        TradeIntent,
        DispatchRecord | None,
        ReservationEvent | None,
        OrderRecord | None,
        PreparedEntry | None,
    ],
    object,
]


@dataclass(frozen=True, slots=True, init=False)
class NativeFinancialStore:
    """Actual durable publication operations and their physical Store/Writer.

    ``publish``/``publish_entry`` take the parent publication digest and canonical bounded
    steps (``durable_state.encode_step``); ``head`` is that bounded digest of the Store head.
    ``load_snapshot`` returns the complete graph and is read at restart only.
    """

    _load: Callable[[], bytes | None]
    _publish: Callable[[str | None, bytes], object]
    _verify: Callable[[], None]
    _publish_entry: _EntryPublisher
    _head: Callable[[], str | None]
    _source: object
    _writer: object
    _capital: _CapitalPublisher | None

    def __init__(  # noqa: PLR0913 -- Existing native operations plus the optional capital operation.
        self,
        load: Callable[[], bytes | None],
        publish: Callable[[str | None, bytes], object],
        verify: Callable[[], None],
        publish_entry: _EntryPublisher,
        head: Callable[[], str | None],
        *,
        source: object,
        writer: object,
        capital: _CapitalPublisher | None = None,
    ) -> None:
        for name, value in (
            ("_load", load),
            ("_publish", publish),
            ("_verify", verify),
            ("_publish_entry", publish_entry),
            ("_head", head),
            ("_source", source),
            ("_writer", writer),
            ("_capital", capital),
        ):
            object.__setattr__(self, name, value)

    def _check(self) -> None:
        if self._writer is None or getattr(self._source, "owner", None) is not self._writer:
            raise InvalidCommit("native financial Store writer changed")
        self._verify()

    def load_snapshot(self) -> bytes | None:
        self._check()
        value = self._load()
        if value is not None and type(value) is not bytes:
            raise InvalidCommit("native financial Store returned foreign data")
        return value

    def head(self) -> str | None:
        self._check()
        value = self._head()
        if value is not None and type(value) is not str:
            raise InvalidCommit("native financial Store returned foreign data")
        return value

    def publish(self, parent: str | None, body: bytes) -> None:
        self._check()
        self._publish(parent, body)
        self._check()

    async def publish_capital(
        self, parent: str, body: bytes, deadline_ns: int
    ) -> NativeCapitalPublication | None:
        """The original physical owner performs the bounded FULL/CAS operation."""
        operation = self._capital
        if operation is None:
            raise InvalidCommit("native capital FULL operation is unavailable")
        return await operation(self._writer, parent, body, deadline_ns)

    def publish_entry(  # noqa: PLR0913, PLR0917 -- Fixed native DATA plus actual lease, never a transaction callback.
        self,
        parent: str,
        decision: bytes | None,
        dispatch: bytes | None,
        intent: TradeIntent,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
        order: OrderRecord | None = None,
        prepared: PreparedEntry | None = None,
    ) -> None:
        self._check()
        try:
            self._publish_entry(
                self._writer, parent, decision, dispatch, intent, record, event, order, prepared
            )
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("native FULL entry Store did not commit") from exc
        self._check()


def native_method_matches(value: object, owner: object, original: object) -> bool:
    """Temporary callable-shape compatibility for service consumers, without origin checks."""
    del owner, original
    return callable(value)


def _issue_native_financial_store(  # noqa: PLR0913 -- Preserve native constructor operands and add the capital port.
    load: Callable[[], bytes | None],
    publish: Callable[[str | None, bytes], object],
    verify: Callable[[], None],
    publish_entry: _EntryPublisher,
    head: Callable[[], str | None],
    *,
    source: object,
    writer: object,
    capital: _CapitalPublisher | None = None,
) -> NativeFinancialStore:
    verify()
    return NativeFinancialStore(
        load, publish, verify, publish_entry, head, source=source, writer=writer, capital=capital
    )


@_hold_fee_operations
def _entry_fee_operations(
    _repository: DurableRiskRepository,
    associate: _FeeAssociate,
    fees_current: _FeeCurrent,
    _unit: PreparedDecision,
) -> tuple[_FeeAssociate, _FeeCurrent]:
    """Hold the original operations at module load, before any provider callback."""
    return associate, fees_current


type _OutcomePublisher = Callable[[object, str, tuple[bytes, ...], PreparedFill], object]


@dataclass(frozen=True, slots=True, init=False)
class NativeOutcomeStore:
    """Fixed actual OMS outcome operation, bound to the SAME original financial writer."""

    _publish: _OutcomePublisher
    _verify: Callable[[], None]
    _writer: object
    _source: object

    def __init__(
        self,
        publish: _OutcomePublisher,
        verify: Callable[[], None],
        writer: object,
        *,
        source: object,
    ) -> None:
        object.__setattr__(self, "_publish", publish)
        object.__setattr__(self, "_verify", verify)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_source", source)
        self.check(writer)

    def check(self, writer: object) -> None:
        if (
            self._writer is not writer
            or getattr(self._source, "_owner", None) is not writer
            or getattr(getattr(self._source, "_journal", None), "owner", None) is not writer
        ):
            raise InvalidCommit("native durable outcome writer or Clock binding changed")
        self._verify()

    def publish(self, before: str, candidates: tuple[bytes, ...], prepared: PreparedFill) -> None:
        self.check(self._writer)
        prepared.check(self._writer)
        try:
            self._publish(self._writer, before, candidates, prepared)
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("native FULL OMS outcome Store did not commit") from exc
        self.check(self._writer)


def _issue_native_outcome_store(
    publish: _OutcomePublisher,
    verify: Callable[[], None],
    writer: object,
    *,
    source: object,
) -> NativeOutcomeStore:
    return NativeOutcomeStore(publish, verify, writer, source=source)


type _OrderOutcomePublisher = Callable[
    [object, str, tuple[bytes, ...], PreparedOrderOutcome], object
]


@dataclass(frozen=True, slots=True, init=False)
class NativeOrderOutcomeStore:
    """Fixed actual OMS outcome operation, bound to the SAME original financial writer."""

    _publish: _OrderOutcomePublisher
    _verify: Callable[[], None]
    _writer: object
    _source: object

    def __init__(
        self,
        publish: _OrderOutcomePublisher,
        verify: Callable[[], None],
        writer: object,
        *,
        source: object,
    ) -> None:
        object.__setattr__(self, "_publish", publish)
        object.__setattr__(self, "_verify", verify)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_source", source)
        self.check(writer)

    def check(self, writer: object) -> None:
        if (
            self._writer is not writer
            or getattr(self._source, "_owner", None) is not writer
            or getattr(getattr(self._source, "_journal", None), "owner", None) is not writer
        ):
            raise InvalidCommit("native durable outcome writer or Clock binding changed")
        self._verify()

    def publish(
        self, before: str, candidates: tuple[bytes, ...], prepared: PreparedOrderOutcome
    ) -> None:
        self.check(self._writer)
        prepared.check(self._writer)
        try:
            self._publish(self._writer, before, candidates, prepared)
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("native FULL OMS order outcome Store did not commit") from exc
        self.check(self._writer)


def _issue_native_order_outcome_store(
    publish: _OrderOutcomePublisher,
    verify: Callable[[], None],
    writer: object,
    *,
    source: object,
) -> NativeOrderOutcomeStore:
    return NativeOrderOutcomeStore(publish, verify, writer, source=source)


@dataclass(frozen=True, slots=True, init=False)
class NativeReconOutcomeStore:
    """One genuine native publisher plus its still-owned captured-pass lease.

    Every effect checks the actual Store/Writer and validator Clock association,
    then revalidates its live captured-pass lease and durable parent.
    """

    _publish: Callable[[object, str, tuple[bytes, ...], PreparedReconPublication], object]
    _verify: Callable[[], None]
    _validate: Callable[[object, PreparedReconPublication], None]
    _lease: object
    _writer: object
    _source: object
    _validator_source: object

    def __init__(
        self,
        publish: Callable[[object, str, tuple[bytes, ...], PreparedReconPublication], object],
        verify: Callable[[], None],
        validate: Callable[[object, PreparedReconPublication], None],
        lease: object,
        writer: object,
        *,
        source: object,
        validator_source: object,
    ) -> None:
        for name, value in (
            ("_publish", publish),
            ("_verify", verify),
            ("_validate", validate),
            ("_lease", lease),
            ("_writer", writer),
            ("_source", source),
            ("_validator_source", validator_source),
        ):
            object.__setattr__(self, name, value)
        self._check_binding(writer)

    def _check_binding(self, writer: object) -> None:
        if (
            self._writer is not writer
            or getattr(self._source, "_owner", None) is not writer
            or getattr(getattr(self._source, "_journal", None), "owner", None) is not writer
            or getattr(self._validator_source, "_writer", None) is not writer
            or getattr(self._validator_source, "_clock", None) is not getattr(writer, "clock", None)
        ):
            raise InvalidCommit("native durable outcome writer or Clock binding changed")

    def check(self, writer: object, prepared: PreparedReconPublication) -> None:
        self._check_binding(writer)
        prepared.check(writer)
        self._validate(self._lease, prepared)
        self._verify()  # Original zero-argument native write fence, not a report timeout.
        self._validate(self._lease, prepared)

    def publish(
        self, before: str, candidates: tuple[bytes, ...], prepared: PreparedReconPublication
    ) -> None:
        self.check(self._writer, prepared)
        try:
            self._publish(self._writer, before, candidates, prepared)
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("native FULL reconciliation Store did not commit") from exc
        self.check(self._writer, prepared)


def _issue_native_recon_store(
    publish: Callable[[object, str, tuple[bytes, ...], PreparedReconPublication], object],
    verify: Callable[[], None],
    validate: Callable[[object, PreparedReconPublication], None],
    lease: object,
    writer: object,
    *,
    source: object,
    validator_source: object,
) -> NativeReconOutcomeStore:
    return NativeReconOutcomeStore(
        publish, verify, validate, lease, writer, source=source, validator_source=validator_source
    )


class DurableRiskRepository:
    """Native LIVE calculation state published only after actual FULL Store commit."""

    @staticmethod
    def _current(root: _Root, book: RiskBook) -> AdmissionStamp:
        return MemoryRiskRepository._current(root, book)  # noqa: SLF001 - same native metadata operation

    @staticmethod
    def _find(root: _Root, key: tuple[RiskBook, str], content: bytes) -> DecisionReceipt | None:
        return MemoryRiskRepository._find(root, key, content)  # noqa: SLF001 - same native request identity

    def __init__(
        self,
        store: object,
        *,
        states: tuple[RiskState, ...],
        ledgers: tuple[ReservationLedger, ...],
        clock_config: OwnedClockConfig,
    ) -> None:
        if type(store) is not NativeFinancialStore:
            raise InvalidCommit("actual native FULL financial Store binding required")
        _tuple(states)
        _tuple(ledgers)
        if len(ledgers) != 1 or ledgers[0].book is not RiskBook.LIVE:
            raise InvalidCommit("durable native owner requires exactly its LIVE ledger")
        copied = tuple(durable_state(value) for value in states)
        if not copied or any(value.book is not RiskBook.LIVE for value in copied):
            raise InvalidCommit("durable native owner requires its explicit LIVE states")
        if len({value.scope for value in copied}) != len(copied):
            raise InvalidCommit("durable native state slots repeated")
        configured = _copy_clock_config(clock_config)
        initial = _Root(
            GENESIS_HASH,
            MappingProxyType({RiskBook.LIVE: _Book(0, copied, _ledger(ledgers[0]), (), None)}),
            MappingProxyType({}),
            MappingProxyType({}),
            (),
            _OwnedClock(
                configured.source,
                _new_clock_snapshot(policy=configured.policy, samples=(), invalidated=False),
            ),
            None,
        )
        self._store = store
        self._capital_clock = configured.clock
        self._last_capital: CapitalCommitted | None = None
        current = store.load_snapshot()
        if current is None and any(value.status is not StateStatus.UNRESTORED for value in copied):
            raise InvalidCommit("new durable Store requires an UNRESTORED native baseline")
        self._root = initial if current is None else restore_root(initial, current)
        self._publication = Lock()
        self._admissions = {RiskBook.LIVE: AdmissionLock()}
        self._entry_leases: set[object] = set()
        self._entry_lease_lock = Lock()
        self._paper_configurations: Mapping[RiskBook, PaperConfigurationOwner] = MappingProxyType(
            {}
        )
        self._clock_controller = OwnedClockController(self, configured)
        self._market_controller = OwnedMarketController(self)
        actual = self.financial_snapshot()
        if current is None:
            store.publish(None, actual)
            digest: str | None = body_digest(actual)
        elif actual != current:
            raise AuditWriteError("native financial restoration changed")
        else:
            digest = store.head()
        if digest is None or store.head() != digest:
            raise AuditWriteError("native financial restoration changed")
        # The bounded identity of the published root: the digest of the Store head row. It
        # changes only together with ``_root``, under ``_publication``.
        self._digest: str = digest

    def _capture_root(self) -> _Root:
        with self._publication:
            return self._root

    def _capture_published(self) -> tuple[_Root, str]:
        with self._publication:
            return self._root, self._digest

    def financial_snapshot(self) -> bytes:
        """The complete canonical graph (O(history)): restart checks and inspection only."""
        return encode_root(self._capture_root())

    def financial_digest(self) -> str:
        """The bounded identity of the current published root (its Store head digest)."""
        with self._publication:
            return self._digest

    def is_durable(self) -> bool:
        with self._publication:
            actual = self._store.head()
            if actual is None or actual != self._digest:
                raise AuditWriteError("actual FULL financial Store is not current")
        return True

    def _persist(self, before: _Root, after: _Root) -> None:
        """Publish ONE bounded step; the caller holds ``_publication`` with ``before`` current."""
        try:
            body = encode_step(before, after, self._digest)
            self._store.publish(self._digest, body)
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("native financial Store did not commit") from exc
        self._digest = body_digest(body)

    def clock_source(self) -> OwnedClockController:
        return self._clock_controller

    def market_source(self) -> OwnedMarketController:
        return self._market_controller

    def virtual_account(self, book: RiskBook) -> VirtualAccount | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native book required")
        return None

    def paper_configuration(self, book: RiskBook) -> PaperConfigurationOwner | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native book required")
        return None

    def paper_guard(self, book: RiskBook) -> PaperGuardOwner | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native book required")
        return None

    def admission(self, book: RiskBook) -> AbstractAsyncContextManager[None]:
        if type(book) is not RiskBook or book not in self._admissions:
            raise InvalidCommit("native durable book is not configured")
        return self._admissions[book]

    def read(self, book: RiskBook) -> BookSnapshot | None:
        """Return a detached coherent view without changing status or consuming IDs."""
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        root = self._capture_root()
        current = root.books.get(book)
        if current is None:
            return None
        return BookSnapshot(
            AdmissionStamp(book, current.revision, root.head),
            tuple(durable_state(state) for state in current.states),
            _ledger(current.ledger),
            _cash_views(current),
        )

    def lookup(self, request: DecisionRequest) -> DecisionReceipt | None:
        """Return the original exact-request result, never a refreshed approval.

        A RecheckRequest answers the recheck committed for that prior record, if any.
        """
        _, key, content = _request(request)
        root = self._capture_root()
        receipt = self._find(root, key, content)
        return (
            None
            if receipt is None
            else _receipt(receipt, state_copy=durable_state, shared_cash=True)
        )

    def protection_receipt(self, approval: ApprovedProtectionIntent) -> DecisionReceipt | None:
        """Return actual retained management provenance, never a fresh approval.

        Management has no entry TX1 or reservation. Its original request is
        retained here, not reconstructed from execution order rows. A caller's
        sealed-looking DATA has no receipt unless this native root committed it.
        """
        if type(approval) is not ApprovedProtectionIntent:
            raise InvalidCommit("actual protection approval model required")
        approval.verify()
        root = self._capture_root()
        receipt = root.receipts.get((approval.book, approval.intent_id))
        matched = None
        seen: set[str] = set()
        while receipt is not None:
            if receipt.answer.protection_approval == approval:
                matched = receipt
            parent = receipt.records[-1].record_hash
            if parent in seen:
                raise InvalidCommit("native management receipt chain repeats")
            seen.add(parent)
            _, key, _ = _request(RecheckRequest(receipt.request.intent, parent))
            receipt = root.receipts.get(key)
        if matched is None:
            return None
        # A same-content recheck may retain the same sealed answer. Preserve the
        # most recent actual committed coordinates; never renew their TTL.
        return _receipt(matched, state_copy=durable_state)

    def load_context(self, record_hash: str) -> AnchoredDecision | None:
        """Read references retained independently in the committed association index."""
        try:
            key = _HASH.validate_python(record_hash, strict=True)
        except ValueError as exc:
            raise InvalidCommit("invalid record reference") from exc
        root = self._capture_root()
        value = root.contexts.get(key)
        return (
            None
            if value is None
            else AnchoredDecision(
                value.context_hash, value.release_sha256, value.context_bytes, value.record_bytes
            )
        )

    @_hold_fee_operations
    def commit(
        self, associate: _FeeAssociate, fees_current: _FeeCurrent, unit: PreparedDecision
    ) -> Committed | Stale | CashBudgetRejected:
        """Validate outside the tiny lock, then publish one complete private root."""
        if type(unit) is not PreparedDecision:
            raise InvalidCommit("exact prepared decision required")
        request, key, content = _request(unit.request)
        base = self._capture_root()
        previous = self._find(base, key, content)
        if previous is not None:
            return Committed(_receipt(previous, state_copy=durable_state), duplicate=True)
        expected = _stamp(unit.expected)
        if expected.book is not key[0]:
            raise InvalidCommit("stamp belongs to another book")
        current = self._current(base, key[0])
        if expected != current:
            return Stale(current)
        if (
            isinstance(base.books[key[0]].virtual, _PendingVirtual)
            and _model(GateAnswer, unit.answer).verdict.effect is IntentEffect.RISK_INCREASING
        ):
            raise VirtualGenesisUnavailable("the virtual account has not been initialized")
        candidate, returned = MemoryRiskRepository._prepare(  # noqa: SLF001 - original native preparation
            base, unit, request, key, content, expected, state_copy=durable_state
        )
        fee_association = associate(self, base, candidate, key)
        with self._publication:
            latest = self._root
            previous = latest.receipts.get(key)
            if (
                latest is base
                and previous is None
                and latest.books[key[0]].revision == expected.revision
                and latest.head == expected.audit_head
                and (
                    fee_association is None
                    or fees_current(
                        fee_association[0],
                        base,
                        fee_association[1],
                        fee_association[2],
                        fee_association[3],
                        fee_association[4],
                        fee_association[5],
                    )
                )
            ):
                if candidate is not None:
                    self._persist(base, candidate)
                    self._root = candidate
                decided = True
            else:
                decided = False
        if decided:
            return returned
        # A competing identical request may have committed during preparation.
        # Capture that index under the lock; compare/copy only after releasing it.
        if previous is not None:
            if previous.request_content != content:
                raise RequestConflict("concurrent intent key has different original content")
            return Committed(_receipt(previous, state_copy=durable_state), duplicate=True)
        return Stale(self._current(latest, key[0]))

    def _entry_successor(
        self,
        root: _Root,
        receipt: DecisionReceipt,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
    ) -> tuple[_Root, bool]:
        approval = receipt.answer.approval
        if approval is None:
            if record is not None or event is not None:
                raise InvalidCommit("a refused native entry cannot have a dispatch")
            return root, False
        if (
            type(record) is not DispatchRecord
            or type(event) is not ReservationEvent
            or event.kind is not ReservationEventKind.DISPATCH
            or approval.reservation_id is None
        ):
            raise InvalidCommit("native approved entry requires its exact dispatch fact")
        copied = _lifecycle(Dispatch(approval.reservation_id, event))
        transition = _transition(root.books[approval.book].ledger, copied)
        if transition.faults:
            raise InvalidCommit("native entry dispatch raised a reservation conflict")
        if transition.duplicate:
            return root, True
        if not transition.changed:
            raise InvalidCommit("native entry dispatch did not advance its reservation")
        after, _ = _lifecycle_unit(root, self._current(root, approval.book), transition)
        return after, False

    def _commit_known_entry(
        self,
        prepared: PreparedEntry,
        base: _Root,
        copied_record: DispatchRecord | None,
        event: ReservationEvent | None,
        order: OrderRecord | None,
    ) -> EntryCommitted | Stale:
        known = prepared._known  # noqa: SLF001 - original native owner/lease pins
        if known is None:
            raise InvalidCommit("native prepared retry lost its retained decision")
        _request_value, key, content = _request(known.request)
        held = self._find(base, key, content)
        if held is None or held != known:
            raise InvalidCommit("native prepared retry lost its committed receipt")
        final, duplicate = self._entry_successor(base, held, copied_record, event)
        returned = EntryCommitted(
            _receipt(held, state_copy=durable_state),
            _ledger(final.books[key[0]].ledger),
            copied_record,
            duplicate if copied_record is not None else True,
        )
        with self._publication:
            if self._root is not base:
                return Stale(self._current(self._root, key[0]))
            parent = self._digest
            dispatch = None if final is base else encode_step(base, final, parent)
            self._store.publish_entry(
                parent,
                None,
                dispatch,
                prepared._intent,  # noqa: SLF001 - original native owner/lease pins
                copied_record,
                event,
                order,
                prepared,
            )
            self._root = final
            if dispatch is not None:
                self._digest = body_digest(dispatch)
        return returned

    @staticmethod
    def _entry_record(record: DispatchRecord | None) -> DispatchRecord | None:
        if record is not None and type(record) is not DispatchRecord:
            raise InvalidCommit("an exact native dispatch record is required")
        return None if record is None else DispatchRecord.from_body(record.body())

    def commit_entry(
        self,
        prepared: PreparedEntry,
        record: DispatchRecord | None,
        event: ReservationEvent | None,
        *,
        order: OrderRecord | None = None,
    ) -> EntryCommitted | Stale | CashBudgetRejected:
        """Publish actual decision + dispatch in the native Store's single FULL transaction."""
        if type(prepared) is not PreparedEntry:
            raise InvalidCommit("an exact native prepared entry is required")
        prepared._check(self)  # noqa: SLF001 - original native owner/lease pins
        copied_record = self._entry_record(record)
        base = self._capture_root()
        if base is not prepared._root:  # noqa: SLF001 - original native owner/lease pins
            return Stale(self._current(base, prepared._intent.book))  # noqa: SLF001 - original native owner/lease pins
        if prepared._known is not None:  # noqa: SLF001 - original native owner/lease pins
            return self._commit_known_entry(prepared, base, copied_record, event, order)
        unit = prepared._unit  # noqa: SLF001 - original native owner/lease pins
        if type(unit) is not PreparedDecision:
            raise InvalidCommit("native prepared entry lost its original unit")

        def publish(
            repository: DurableRiskRepository,
            associate: _FeeAssociate,
            fees_current: _FeeCurrent,
            candidate_unit: PreparedDecision,
        ) -> EntryCommitted | Stale | CashBudgetRejected:
            request, key, content = _request(candidate_unit.request)
            expected = _stamp(candidate_unit.expected)
            if expected != repository._current(base, key[0]):
                return Stale(repository._current(base, key[0]))
            candidate, outcome = MemoryRiskRepository._prepare(  # noqa: SLF001 - original native owner/lease pins
                base, candidate_unit, request, key, content, expected, state_copy=durable_state
            )
            if candidate is None:
                if not isinstance(outcome, CashBudgetRejected):
                    raise InvalidCommit("native cash rejection lost its original result")
                return outcome
            if not isinstance(outcome, Committed):
                raise InvalidCommit("native preparation did not return its complete receipt")
            final, duplicate = repository._entry_successor(
                candidate, outcome.receipt, copied_record, event
            )
            association = associate(repository, base, candidate, key)
            returned = EntryCommitted(
                outcome.receipt, _ledger(final.books[key[0]].ledger), copied_record, duplicate
            )
            with repository._publication:
                if repository._root is not base:
                    return Stale(repository._current(repository._root, key[0]))
                if association is not None and not fees_current(
                    association[0],
                    base,
                    association[1],
                    association[2],
                    association[3],
                    association[4],
                    association[5],
                ):
                    return Stale(repository._current(repository._root, key[0]))
                parent = repository._digest
                decision = encode_step(base, candidate, parent)
                decided = body_digest(decision)
                dispatch = None if final is candidate else encode_step(candidate, final, decided)
                repository._store.publish_entry(
                    parent,
                    decision,
                    dispatch,
                    prepared._intent,  # noqa: SLF001 - original native owner/lease pins
                    copied_record,
                    event,
                    order,
                    prepared,
                )
                repository._root = final
                repository._digest = decided if dispatch is None else body_digest(dispatch)
            return returned

        associate, fees_current = _entry_fee_operations(self, unit)
        return publish(self, associate, fees_current, unit)

    def commit_fill(self, prepared: PreparedFill, outcome: NativeOutcomeStore) -> Stale | None:
        """Publish actual Store-prepared fills with the complete native financial root."""
        if type(prepared) is not PreparedFill or type(outcome) is not NativeOutcomeStore:
            raise InvalidCommit("exact native OMS preparation and outcome binding required")
        writer = self._store._writer  # noqa: SLF001 - same native writer/publication boundary
        outcome.check(writer)
        prepared.check(writer)
        data = prepared.data
        base, before = self._capture_published()
        book = data.ledger_before.book
        if book not in base.books:
            raise InvalidCommit("native OMS fill belongs to an unconfigured financial book")
        if base.books[book].ledger != _ledger(data.ledger_before):
            return Stale(self._current(base, book))
        final = base
        candidates: list[bytes] = []
        digest = before
        for event in data.events:
            if event.kind is ReservationEventKind.FILL:
                lifecycle = _lifecycle(Fill(data.reservation_id, event))
            elif event.kind is ReservationEventKind.TERMINAL:
                lifecycle = _lifecycle(Terminal(data.reservation_id, event))
            else:
                raise InvalidCommit("native OMS cannot publish another lifecycle kind")
            step = _transition(final.books[book].ledger, lifecycle)
            if step.duplicate or step.faults or not step.changed:
                raise InvalidCommit("native OMS lifecycle was not one fresh unfaulted step")
            previous = final
            final, _ = _lifecycle_unit(final, self._current(final, book), step)
            candidates.append(encode_step(previous, final, digest))
            digest = body_digest(candidates[-1])
        if final.books[book].ledger != _ledger(data.ledger_after):
            raise InvalidCommit("native OMS prepared ledger differs from original lifecycle math")
        with self._publication:
            if self._root is not base:
                return Stale(self._current(self._root, book))
            if self._store._writer is not writer:  # noqa: SLF001 - same native writer/publication boundary
                raise InvalidCommit("native OMS financial writer changed during preparation")
            if self._digest != before or self._store.head() != before:
                raise AuditWriteError("native OMS actual financial Store is not current")
            outcome.publish(before, tuple(candidates), prepared)
            self._root = final
            self._digest = digest
        return None

    def commit_order_outcome(
        self, prepared: PreparedOrderOutcome, outcome: NativeOrderOutcomeStore
    ) -> Stale | None:
        """Publish exact terminal/UNKNOWN facts, never aggregate fills or authority."""
        if (
            type(prepared) is not PreparedOrderOutcome
            or type(outcome) is not NativeOrderOutcomeStore
        ):
            raise InvalidCommit("exact native OMS order outcome preparation and binding required")
        writer = self._store._writer  # noqa: SLF001 - same native writer/publication boundary
        outcome.check(writer)
        prepared.check(writer)
        data = prepared.data
        base, before = self._capture_published()
        book = data.ledger_before.book
        if book not in base.books:
            raise InvalidCommit("native OMS outcome belongs to an unconfigured financial book")
        if base.books[book].ledger != _ledger(data.ledger_before):
            return Stale(self._current(base, book))
        final = base
        candidates: tuple[bytes, ...] = ()
        digest = before
        event = data.lifecycle
        if event is not None:
            if event.kind is ReservationEventKind.UNKNOWN:
                lifecycle = _lifecycle(Unknown(data.reservation_id, event))
            elif event.kind is ReservationEventKind.TERMINAL:
                lifecycle = _lifecycle(Terminal(data.reservation_id, event))
            else:
                raise InvalidCommit("native OMS outcome lifecycle kind refused")
            step = _transition(final.books[book].ledger, lifecycle)
            if step.duplicate or step.faults or not step.changed:
                raise InvalidCommit("native OMS order outcome needs one fresh unfaulted step")
            final, _ = _lifecycle_unit(base, self._current(base, book), step)
            candidates = (encode_step(base, final, before),)
            digest = body_digest(candidates[0])
        if final.books[book].ledger != _ledger(data.ledger_after):
            raise InvalidCommit("native OMS order outcome differs from original lifecycle math")
        with self._publication:
            if self._root is not base:
                return Stale(self._current(self._root, book))
            if self._store._writer is not writer:  # noqa: SLF001 - same native writer/publication boundary
                raise InvalidCommit("native OMS order outcome writer changed during preparation")
            if self._digest != before or self._store.head() != before:
                raise AuditWriteError("native OMS order outcome financial Store is not current")
            outcome.publish(before, candidates, prepared)
            self._root = final
            self._digest = digest
        return None

    def commit_reconciliation(
        self, prepared: PreparedReconPublication, outcome: NativeReconOutcomeStore
    ) -> Stale | None:
        """Publish captured exchange facts with original lifecycle math, never RESTORED."""
        if (
            type(prepared) is not PreparedReconPublication
            or type(outcome) is not NativeReconOutcomeStore
        ):
            raise InvalidCommit("exact native reconciliation preparation and binding required")
        writer = self._store._writer  # noqa: SLF001 -- The original native FULL owner.
        outcome.check(writer, prepared)
        data = prepared.data
        base, before = self._capture_published()
        book = data.read.book
        if book not in base.books:
            raise InvalidCommit("native reconciliation book is not configured")
        if before != data.financial_before or base.books[book].ledger != _ledger(
            data.ledger_before
        ):
            return Stale(self._current(base, book))
        final = base
        candidates: list[bytes] = []
        digest = before
        constructors: dict[ReservationEventKind, type[Fill | Terminal | Unknown]] = {
            ReservationEventKind.FILL: Fill,
            ReservationEventKind.TERMINAL: Terminal,
            ReservationEventKind.UNKNOWN: Unknown,
        }
        for item in data.lifecycle:
            event = item.event
            constructor = constructors.get(event.kind)
            if constructor is None:
                raise InvalidCommit("native reconciliation lifecycle kind refused")
            lifecycle = _lifecycle(constructor(item.reservation_id, event))
            step = _transition(final.books[book].ledger, lifecycle)
            if step.duplicate or step.faults or not step.changed:
                raise InvalidCommit("native reconciliation needs fresh unfaulted lifecycle facts")
            previous = final
            final, _ = _lifecycle_unit(previous, self._current(previous, book), step)
            candidates.append(encode_step(previous, final, digest))
            digest = body_digest(candidates[-1])
        if final.books[book].ledger != _ledger(data.ledger_after):
            raise InvalidCommit("native reconciliation differs from original lifecycle math")
        with self._publication:
            if self._root is not base:
                return Stale(self._current(self._root, book))
            if self._store._writer is not writer:  # noqa: SLF001 -- Same writer before effects.
                raise InvalidCommit("native reconciliation writer changed")
            if self._digest != before or self._store.head() != before:
                raise AuditWriteError("native reconciliation financial Store is not current")
            outcome.publish(before, tuple(candidates), prepared)
            self._root, self._digest = final, digest
        return None

    def apply_lifecycle(
        self, book: RiskBook, expected: AdmissionStamp, event: LifecycleEvent
    ) -> LifecycleApplied | Stale:
        """Apply one supplied lifecycle fact to the stored ledger by CAS, like commit.

        The book revision moves by one; the audit head stays. An exact retry is
        answered before the stale check, publishes nothing and repeats the faults
        its fact raised. Dispatch sends nothing and reads no clock, so its Phase 5
        caller expires or rechecks first under the same stamp. A refused or
        malformed event raises InvalidCommit.
        """
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        stamp = _stamp(expected)
        if stamp.book is not book:
            raise InvalidCommit("stamp belongs to another book")
        copied = _lifecycle(event)
        base = self._capture_root()
        before = self._current(base, book)
        stored = base.books[book].ledger
        transition = _transition(stored, copied)
        if transition.duplicate:
            return LifecycleApplied(
                before,
                before,
                _ledger(stored),
                duplicate=True,
                faults=_raised(stored, copied),
            )
        if stamp != before:
            return Stale(before)
        candidate, applied = _lifecycle_unit(base, before, transition)
        with self._publication:
            latest = self._root
            published = latest is base
            if published:
                self._persist(base, candidate)
                self._root = candidate
        return applied if published else Stale(self._current(latest, book))

    @property
    def last_capital(self) -> CapitalCommitted | None:
        """The last actual FULL acknowledgement, including one settled after cancellation."""
        with self._publication:
            return self._last_capital

    def _capital_unit(
        self, base: _Root, expected: AdmissionStamp, venue: VenueId, values: CapitalValues
    ) -> tuple[_Root, StateEventsCommitted, LiveCapitalState]:
        book = base.books[RiskBook.LIVE]
        scope = RiskScope.of_venue(venue)
        before = next((state for state in book.states if state.scope == scope), None)
        if (
            before is None
            or not before.durable
            or before.status is not StateStatus.RESTORED
            or before.equity_estimated
            or before.ledger.estimated
        ):
            raise InvalidCommit("capital change requires the restored native venue ledger")
        previous = before.capital_ladder
        revision = 1 if previous is None else previous.revision + 1
        source_ref = "capital:" + content_hash(
            {"head": expected.audit_head, "revision": expected.revision, "venue": venue}
        )
        capital = values.state(source_ref=source_ref, revision=revision)
        if (
            previous is not None
            and previous.ai_share is not None
            and (capital.ai_share is None or capital.ai_share > previous.ai_share)
        ):
            raise InvalidCommit("AI share may only tighten its acknowledged predecessor")
        updated = durable_state(before.model_copy(update={"capital_ladder": capital}))
        try:
            at_utc_ns = _owned_reading(base, self._capital_clock)[3]
        except VirtualGenesisUnavailable as error:
            raise InvalidCommit("capital change requires the original corrected clock") from error
        event = RiskEventRecord(
            record_kind=RecordKind.RISK_EVENT,
            prev_hash=expected.audit_head,
            at_utc_ns=at_utc_ns,
            event=CapitalAllocationChanged(
                event_kind=EventKind.CAPITAL_ALLOCATION_CHANGED,
                book=RiskBook.LIVE,
                actor="SYSTEM",
                venue=venue,
                prior_unit_ref=None if previous is None else previous.source_ref,
                prior_revision=0 if previous is None else previous.revision,
                capital=plain_object(capital),
            ),
        ).sealed()
        state_record = RiskStateRecord(
            record_kind=RecordKind.RISK_STATE,
            prev_hash=event.record_hash,
            at_utc_ns=at_utc_ns,
            book=RiskBook.LIVE,
            state=plain_object(updated),
        ).sealed()
        records = _state_audit((event, state_record), expected)
        states = _states(book, (updated,), records, state_copy=durable_state)
        _trip_events(book.states, states, records)
        after = AdmissionStamp(RiskBook.LIVE, expected.revision + 1, state_record.record_hash)
        result = StateEventsCommitted(expected, after, _state_items(records), states)
        books = dict(base.books)
        books[RiskBook.LIVE] = _Book(
            after.revision, states, book.ledger, book.cash_holds, book.virtual
        )
        candidate = _Root(
            after.audit_head,
            MappingProxyType(books),
            base.receipts,
            base.contexts,
            (*base.records, *(record.to_json().encode("ascii") for record in records)),
            base.clock,
            base.market,
        )
        return candidate, result, capital

    async def _commit_capital(
        self, expected: AdmissionStamp, venue: VenueId, values: CapitalValues, deadline_ns: int
    ) -> CapitalCommitted | Stale:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original absolute capital deadline required")
        if self._capital_clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("capital change deadline expired")
        expected = _stamp(expected)
        if expected.book is not RiskBook.LIVE or type(venue) is not VenueId:
            raise InvalidCommit("capital change names its native LIVE venue")
        base, digest = self._capture_published()
        current = self._current(base, RiskBook.LIVE)
        if expected != current:
            return Stale(current)
        candidate, change, capital = self._capital_unit(base, expected, venue, values)
        body = encode_step(base, candidate, digest)
        with self._publication:
            if self._digest != digest:
                return Stale(self._current(self._root, RiskBook.LIVE))
        # Neither the threading publication lock nor an admission lock spans I/O.
        publication = await self._store.publish_capital(digest, body, deadline_ns)
        if publication is None:
            return Stale(self._current(self._capture_root(), RiskBook.LIVE))
        committed = CapitalCommitted(change, capital, publication)
        with self._publication:
            latest = self._root
            self._last_capital = committed
            if self._digest != digest:
                raise AuditWriteError("capital FULL completed across a different financial root")
            # Clock/market publications alone neither refuse nor retry capital.
            self._root = _Root(
                candidate.head,
                candidate.books,
                candidate.receipts,
                candidate.contexts,
                candidate.records,
                latest.clock,
                latest.market,
            )
            self._digest = publication.body_sha256
        return committed

    async def commit_capital_change(
        self,
        expected: AdmissionStamp,
        venue: VenueId,
        values: CapitalValues,
        *,
        deadline_ns: int,
    ) -> CapitalCommitted | Stale:
        """Own one original SYSTEM state/FULL unit through cancellation and installation."""
        task = asyncio.create_task(self._commit_capital(expected, venue, values, deadline_ns))
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                cancelled = error if cancelled is None else cancelled
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "capital cancellation and original FULL failure", [cancelled, error]
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return result

    def commit_state_events(self, unit: PreparedStateEvents) -> StateEventsCommitted | Stale:
        """Publish one audited state transition of a book by CAS, like commit (task P4-15).

        Validated off-lock: the records chain from the expected head, events first; each update
        has its one exact state record; every trip that leaves or joins a state slot of the book
        has its own event (an AuditWriteError otherwise). The audit tap gets the records inside
        the publication section, before the swap, only while its own head is the store's: a
        refusal raises AuditTapRefused and publishes nothing, so a partly written earlier unit
        never forks the chain. A moved book revision, audit head or root answers Stale and
        publishes nothing; a replayed unit is therefore always Stale.
        """
        if type(unit) is not PreparedStateEvents:
            raise InvalidCommit("exact prepared state events required")
        expected = _stamp(unit.expected)
        base = self._capture_root()
        current = self._current(base, expected.book)
        if expected != current:
            return Stale(current)
        book = base.books[expected.book]
        records = _state_audit(unit.records, expected)
        states = _states(book, unit.state_updates, records, state_copy=durable_state)
        _trip_events(book.states, states, records)
        after = AdmissionStamp(expected.book, expected.revision + 1, records[-1].record_hash)
        # Distinct copies for the caller and the tap, made before the lock.
        returned = StateEventsCommitted(
            expected, after, _state_items(records), tuple(durable_state(state) for state in states)
        )
        books = dict(base.books)
        books[expected.book] = _Book(
            after.revision, states, book.ledger, book.cash_holds, book.virtual
        )
        candidate = _Root(
            after.audit_head,
            MappingProxyType(books),
            base.receipts,
            base.contexts,
            (*base.records, *(record.to_json().encode("ascii") for record in records)),
            base.clock,
            base.market,
        )
        with self._publication:
            latest = self._root
            published = latest is base
            if published:
                self._persist(base, candidate)
                self._root = candidate
        return returned if published else Stale(self._current(latest, expected.book))

    def expire_due(self, book: RiskBook, now_utc_ns: int) -> LifecycleApplied | None:
        """Tombstone each never-dispatched approval at or past its TTL; None: none due.

        now_utc_ns is the owned exchange-corrected time of the caller; no clock is
        read here. DISPATCHED and UNKNOWN reservations never expire. A lost race
        is recomputed on the latest root, at most _EXPIRY_ATTEMPTS times.
        """
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        for _attempt in range(_EXPIRY_ATTEMPTS):
            base = self._capture_root()
            before = self._current(base, book)
            try:
                transition = expire(base.books[book].ledger, now_utc_ns)
            except ValueError as exc:
                raise InvalidCommit(f"expiry refused: {exc}") from exc
            if not transition.changed:
                return None
            candidate, applied = _lifecycle_unit(base, before, transition)
            with self._publication:
                swapped = self._root is base
                if swapped:
                    self._persist(base, candidate)
                    self._root = candidate
            if swapped:
                return applied
        raise InvalidCommit("expiry lost every bounded publication race; nothing published")
