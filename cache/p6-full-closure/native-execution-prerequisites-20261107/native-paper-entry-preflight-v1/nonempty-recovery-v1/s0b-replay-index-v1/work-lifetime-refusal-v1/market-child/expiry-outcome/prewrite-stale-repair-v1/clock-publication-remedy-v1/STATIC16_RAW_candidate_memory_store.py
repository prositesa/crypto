"""Phase 4 memory repository; durable recovery belongs to Phase 5.

One injected instance owns the book admission locks and the shared audit head.
It publishes one private root after all validation and copying. An evaluation
commit only reserves. A recheck commit (RecheckRequest, task R11-C8) names its
intent's latest committed record and revokes exactly that prior's own never-
dispatched reservation in the same unit that reserves its replacement. Supplied
lifecycle facts (dispatch, fill, UNKNOWN, terminal, revoke) and TTL expiry change
the stored ledger by the same CAS, with no audit row: those rows, their producer
and the dispatch caller are Phase 5 (E8, H5-08). It does not implement
settlement or source authority.
Every novel ENTRY also needs its full opening cash at captured original financial
facts, held atomically with H1. A decision at another epoch (a later read) charges
each retained hold the larger of its original amount and its re-derivation at the
decision's own facts. This is no proof those facts remain fresh at final
publication: the internal owned clock is a prerequisite; governing producer
composition and final temporal evidence are still missing.
An optional audit tap (an AuditSink) sees each record of a decision unit before its
publication; its failure publishes nothing (INV-20, task R11-C7).
A state unit (PreparedStateEvents, task P4-15) publishes one audited risk-state
transition outside a decision, a resume: its kill-switch events, then its state
records, by the same CAS and tap; no trip leaves or joins a state slot without its event,
and the tap must stand at the store's head (a refusal is AuditTapRefused).
It grants no runtime allocation, dispatch or durable restoration authority.
"""

import copyreg
import sys
from _thread import LockType
from asyncio import Lock as AdmissionLock
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Decimal
from fractions import Fraction
from math import gcd
from threading import Lock
from types import FunctionType, MappingProxyType, MemberDescriptorType, MethodType, ModuleType
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, TypeGuard
from weakref import WeakKeyDictionary, ref

from pydantic import BaseModel, TypeAdapter

from trader.risk.cash import (
    NativePendingOverlap,
    OpeningCashRequirement,
    PayingPool,
    native_paper_pending_overlap,
    opening_cash_requirement_from_context,
    rederived_native_amount,
)
from trader.risk.clock_source import (
    ClockInstallStale,
    ClockProbeInstalled,
    ClockSourceView,
    OwnedClockConfig,
    _copy_clock_config,
    _copy_clock_policy,
    _copy_clock_sample,
    _new_clock_snapshot,
)
from trader.risk.market_source import OwnedMarketController, _OwnedMarket
from trader.risk.paper_config import (
    NativePaperConfigurationOwner,
    PaperConfigurationOwner,
    _ConfigActive,
    _NativeIdentityLink,
    _NativeStorage,
    _RiskSlotSnapshot,
)
from trader.risk.reservations import (
    Dispatch,
    End,
    Fill,
    LifecycleEvent,
    Revoke,
    Slice,
    Terminal,
    Unknown,
    lifecycle_transition,
    reservation_spec_from_context,
)
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisUnavailable,
    _OwnedVirtual,
    _PendingVirtual,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ClockOffsetEstimator, ClockOffsetSnapshot, OffsetEstimate
from trader_domain.exchange_models import PositionDirection
from trader_domain.exchange_models import Side as OrderSide
from trader_domain.guard_wire import GuardFacts
from trader_domain.paper_config import PaperFeeSelection
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    Count,
    FeeRates,
    PaperPoolBalance,
    ReservationView,
    pool_fraction,
)
from trader_domain.risk_intent import NEW_TRADE, IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import (
    AuditSink,
    AuditWriteError,
    GateAnswer,
    GuardUnavailable,
    RiskStoreError,
)
from trader_domain.risk_records import (
    GENESIS_HASH,
    KillSwitchEngaged,
    KillSwitchReleased,
    RiskCheckRecord,
    RiskEventRecord,
    RiskStateRecord,
    Sha256Hex,
    canonical_json,
    plain_object,
    verify_chain,
)
from trader_domain.risk_replay import (
    DecisionContextV2,
    DecisionContextV3,
    decode_decision_context,
)
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationConflict,
    ReservationEvent,
    ReservationItem,
    ReservationLedger,
    ReservationSpec,
    ReservationTransition,
    expire,
    reservation_views,
    reserve,
    revoke,
)
from trader_domain.risk_state import RiskState, StateStatus
from trader_domain.risk_verdict import check_record
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import VirtualAccountConfig, copy_virtual_account_config

if TYPE_CHECKING:
    from trader.risk.paper_guard import (
        PaperGuardOwner,
        _GuardActive,
        _GuardCommitCutset,
        _GuardCommitSlots,
    )
    from trader_domain.guard_wire import CeilingView
    from trader_domain.risk_evaluate import EvaluationPolicy
    from trader_domain.risk_inputs import GuardOrigin
    from trader_domain.risk_limits import RiskLimitSet


type AuditItem = RiskEventRecord | RiskStateRecord | RiskCheckRecord
type StateItem = RiskEventRecord | RiskStateRecord
type RequestKey = tuple[RiskBook, str]
type DecisionRequest = EvaluationRequest | RecheckRequest

_COUNT = TypeAdapter(Count)
_HASH = TypeAdapter(Sha256Hex)
_EXPIRY_ATTEMPTS: Final = 8
"""Engineering work bound on lost publication races, not a risk limit or a time."""


class InvalidCommit(RiskStoreError):  # noqa: N818 - adopted repository contract name
    """A proposed memory unit is malformed or inconsistent; nothing is published."""


class RequestConflict(RiskStoreError):  # noqa: N818 - adopted repository contract name
    """An existing intent key was supplied with different original request bytes."""


class AuditTapRefused(AuditWriteError):  # noqa: N818 - named like the store's other refusals
    """The audit tap did not take a state unit (task P4-15): its head was unreadable or was not
    the store's head (an earlier unit was partly written), or it refused a record. Nothing of the
    unit is published. Any other AuditWriteError of commit_state_events is the store's own
    refusal of an inconsistent unit, before the tap runs."""


@dataclass(frozen=True, slots=True)
class EvaluationRequest:
    """One initial EVALUATE request; its existing intent ID supplies the key."""

    intent: TradeIntent


@dataclass(frozen=True, slots=True)
class RecheckRequest:
    """One RECHECK of an intent's committed answer, named by that answer's final record hash.

    Its key is the intent id and the prior record hash, so each committed answer is rechecked
    into at most one successor and a retry answers that successor (RK-13, task R11-C8).
    """

    intent: TradeIntent
    prior_record_hash: str


@dataclass(frozen=True, slots=True)
class AdmissionStamp:
    """Book-wide admission revision and all-books audit head, not H1 revision."""

    book: RiskBook
    revision: int
    audit_head: str


@dataclass(frozen=True, slots=True)
class CashHoldView:
    """Detached summary of an owned positive hold; never a way to import authority."""

    reservation_id: str
    record_hash: str
    context_hash: str
    release_sha256: str
    paying_pool: PayingPool
    native_amount: Decimal


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    """One detached ledger and owned cash views; missing positive IDs are unproven."""

    stamp: AdmissionStamp
    states: tuple[RiskState, ...]
    ledger: ReservationLedger
    cash_holds: tuple[CashHoldView, ...]


@dataclass(frozen=True, slots=True)
class ContextBinding:
    """Supplied references, atomically associated with the final record on commit."""

    context_bytes: bytes
    context_hash: str
    release_sha256: str
    record_hash: str


@dataclass(frozen=True, slots=True)
class PreparedDecision:
    """An uncommitted candidate; a caller's proposed ledger is never trusted.

    A RecheckRequest supersedes its prior's own reservation, found by the store from the
    prior's committed receipt (a unit cannot name another): the commit revokes it at the
    final record's moment before it reserves the replacement.
    """

    request: DecisionRequest
    expected: AdmissionStamp
    answer: GateAnswer
    state_updates: tuple[RiskState, ...]
    records: tuple[AuditItem, ...]
    context: ContextBinding | None
    reservation_spec: ReservationSpec | None
    proposed_ledger: ReservationLedger


@dataclass(frozen=True, slots=True)
class CashPublication:
    """Supplemental captured-budget evidence, not part of baseline v2 replay.

    prior_holds carry the native amount this decision charged each proven hold:
    its original amount, or the larger re-derivation at this decision's epoch.
    """

    before: AdmissionStamp
    baseline_record_hash: str
    requirement: OpeningCashRequirement
    prior_holds: tuple[CashHoldView, ...]
    available_native: Decimal
    held_native: Fraction
    total_native: Fraction


@dataclass(frozen=True, slots=True)
class PaperCashPublication:
    """Native PAPER exact cash calculation evidence, never publication authority.

    Raw available cash remains intact. Credits cite uniquely matched pending IM;
    comparing total against raw plus credits charges max(IM,H) exactly once.
    """

    before: AdmissionStamp
    baseline_record_hash: str
    requirement: OpeningCashRequirement
    prior_holds: tuple[CashHoldView, ...]
    available_native: Fraction
    held_native: Fraction
    total_native: Fraction
    pending_overlaps: tuple[NativePendingOverlap, ...]


@dataclass(frozen=True, slots=True)
class DecisionReceipt:
    """The original committed result. Retry never renews its TTL or coordinates."""

    request: DecisionRequest
    request_content: bytes
    before: AdmissionStamp
    after: AdmissionStamp
    answer: GateAnswer
    records: tuple[AuditItem, ...]
    context: ContextBinding | None
    states_after: tuple[RiskState, ...]
    ledger_after: ReservationLedger
    cash: CashPublication | PaperCashPublication | None


@dataclass(frozen=True, slots=True)
class Committed:
    """A novel publication or the detached original exact-request receipt."""

    receipt: DecisionReceipt
    duplicate: bool


@dataclass(frozen=True, slots=True)
class Stale:
    """The expected local snapshot changed; this call published no new unit."""

    current: AdmissionStamp


@dataclass(frozen=True, slots=True)
class LifecycleApplied:
    """One published H1 transition, or an exact retry that published nothing.

    The audit head never moves: lifecycle audit rows are Phase 5's (H5-08). A
    retry has before == after. Faults are the contradictions this fact raised,
    repeated on its exact retry as reserve does; each keeps the whole commitment
    and blocks new increases, and a caller never sends past one. Faults raised by
    other facts of the item stay in reservation_views(ledger).conflict_ids.
    """

    before: AdmissionStamp
    after: AdmissionStamp
    ledger: ReservationLedger
    duplicate: bool
    faults: tuple[ReservationConflict, ...]


@dataclass(frozen=True, slots=True)
class PreparedStateEvents:
    """One audited risk-state transition outside a decision (an automatic or safe-box resume,
    task P4-15): its event records first, then one state record per updated scope, chained from
    ``expected``'s audit head as risk_state.transition_records seals them (KS-03).

    The store publishes it by the same CAS as a decision, and only when every trip that leaves
    or joins a stored state slot of the book is released or engaged by its own event in the
    unit: one event per slot (an AGGREGATE stop standing in two venue states under one id
    leaves both by two release events).
    """

    expected: AdmissionStamp
    state_updates: tuple[RiskState, ...]
    records: tuple[StateItem, ...]


@dataclass(frozen=True, slots=True)
class StateEventsCommitted:
    """A published state unit: its stamps, its detached records and the book's states after it.

    The book revision moves by one and the audit head becomes the unit's last record; the
    ledger, cash holds, receipts and contexts stay the same objects.
    """

    before: AdmissionStamp
    after: AdmissionStamp
    records: tuple[StateItem, ...]
    states_after: tuple[RiskState, ...]


@dataclass(frozen=True, slots=True)
class CashBudgetRejected:
    """No publication or executable payload; future engine owns honest refusal audit.

    SOURCE_CHANGED denotes a retained hold that cannot be re-derived at this
    decision's epoch (another release, a missing source) or missing owner
    history, not a RiskCode. Refusals are not cached as committed decisions.
    """

    request: DecisionRequest
    current: AdmissionStamp
    reason: RiskCode | Literal["SOURCE_CHANGED"]
    detail: str
    paying_pool: PayingPool | None
    available_native: Decimal | Fraction | None
    held_native: Fraction | None
    new_native: Decimal | None
    baseline_record_hash: str


@dataclass(frozen=True, slots=True)
class AnchoredDecision:
    """Independent references read from the committed index, not the context."""

    context_hash: str
    release_sha256: str
    context_bytes: bytes
    record_bytes: bytes


@dataclass(frozen=True, slots=True)
class _CashHold:
    record_hash: str
    requirement: OpeningCashRequirement
    after: AdmissionStamp
    key: RequestKey  # the receipt that holds it: its evaluation or the recheck that replaced it


@dataclass(frozen=True, slots=True)
class _Book:
    revision: int
    states: tuple[RiskState, ...]
    ledger: ReservationLedger
    cash_holds: tuple[_CashHold, ...]
    virtual: _PendingVirtual | _OwnedVirtual | None


@dataclass(frozen=True, slots=True)
class _OwnedClock:
    source: VenueId
    snapshot: ClockOffsetSnapshot


@dataclass(frozen=True, slots=True)
class _Root:
    head: str
    books: Mapping[RiskBook, _Book]
    receipts: Mapping[RequestKey, DecisionReceipt]
    contexts: Mapping[str, AnchoredDecision]
    records: tuple[bytes, ...]
    clock: _OwnedClock
    market: _OwnedMarket | None


class NativeRiskRepository(Protocol):
    """Existing native repository ABI, admitted by exact owner kind at composition."""

    _root: _Root
    _publication: LockType

    @property
    def _paper_configurations(
        self,
    ) -> Mapping[RiskBook, PaperConfigurationOwner | NativePaperConfigurationOwner]: ...
    @property
    def _clock_controller(self) -> "OwnedClockController": ...
    def clock_source(self) -> "OwnedClockController": ...
    def market_source(self) -> OwnedMarketController: ...
    def virtual_account(self, book: RiskBook) -> VirtualAccount | None: ...
    def paper_configuration(
        self, book: RiskBook
    ) -> PaperConfigurationOwner | NativePaperConfigurationOwner | None: ...
    def paper_guard(self, book: RiskBook) -> "PaperGuardOwner | None": ...
    def is_durable(self) -> bool: ...
    def admission(self, book: RiskBook) -> AbstractAsyncContextManager[None]: ...
    def _capture_root(self) -> _Root: ...
    @staticmethod
    def _current(root: _Root, book: RiskBook) -> AdmissionStamp: ...
    def read(self, book: RiskBook) -> BookSnapshot | None: ...
    def lookup(self, request: DecisionRequest) -> DecisionReceipt | None: ...
    def load_context(self, record_hash: str) -> AnchoredDecision | None: ...
    def commit(self, unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected: ...
    def apply_lifecycle(
        self, book: RiskBook, expected: AdmissionStamp, event: LifecycleEvent
    ) -> LifecycleApplied | Stale: ...
    def commit_state_events(self, unit: PreparedStateEvents) -> StateEventsCommitted | Stale: ...
    def expire_due(self, book: RiskBook, now_utc_ns: int) -> LifecycleApplied | None: ...


def _same_shape(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, BaseModel) and isinstance(right, BaseModel):
        return _same_shape(vars(left), vars(right))
    if is_dataclass(left) and not isinstance(left, type):
        return all(
            _same_shape(getattr(left, field.name), getattr(right, field.name))
            for field in fields(left)
        )
    if isinstance(left, dict) and isinstance(right, dict):
        # StrEnum keys compare/hash equal to strings; JSON reconstruction must
        # not silently turn a forged non-string key into a legitimate JSON key.
        return {(type(key), key) for key in left} == {(type(key), key) for key in right} and all(
            _same_shape(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, tuple | list) and isinstance(right, tuple | list):
        return len(left) == len(right) and all(
            _same_shape(first, second) for first, second in zip(left, right, strict=True)
        )
    return bool(left == right)


def _model[ModelT: BaseModel](kind: type[ModelT], value: ModelT) -> ModelT:
    if type(value) is not kind:
        raise InvalidCommit("an exact domain model is required")
    try:
        # Canonical JSON renders valid typed Decimal exponent/negative zeros as
        # plain decimal text; the parser's strict input grammar stays unchanged.
        # In particular TradeIntent's PriceText input deliberately needs strings.
        # Comparing the original raw graph still rejects omitted forged extras,
        # type coercion or other normalization; H1 Fractions never use this path.
        copied = kind.model_validate_json(canonical_json(value.model_dump(warnings="error")))
        if not _same_shape(value, copied):
            raise InvalidCommit("domain fields need structural revalidation")
    except (ValueError, TypeError, RecursionError) as exc:
        raise InvalidCommit("invalid nested domain fields") from exc
    return copied


def _tuple(value: object) -> None:
    if type(value) is not tuple:
        raise InvalidCommit("an exact tuple is required")


def _scope(value: RiskScope) -> RiskScope:
    if type(value) is not RiskScope:
        raise InvalidCommit("an exact scope is required")
    return RiskScope(value.kind, value.venue)


def _state(value: RiskState) -> RiskState:
    copied = _model(RiskState, value)
    if copied.durable and copied.status is not StateStatus.UNRESTORED:
        raise InvalidCommit("memory cannot establish a restored durable baseline")
    return copied


def _fraction(value: Fraction | None) -> Fraction | None:
    # The public H1 ledger constructor validates its existing work bound on the
    # original graph BEFORE cloning. Check original canonical fields before a
    # fresh Fraction constructor could normalize a forged pair.
    if value is None:
        return None
    if type(value) is not Fraction:
        raise InvalidCommit("exact Fraction required")
    numerator, denominator = value.numerator, value.denominator
    if (
        type(numerator) is not int
        or type(denominator) is not int
        or numerator < 0
        or denominator <= 0
        or gcd(numerator, denominator) != 1
    ):
        raise InvalidCommit("invalid original Fraction fields")
    return Fraction(numerator, denominator)


def _spec(value: ReservationSpec) -> ReservationSpec:
    if type(value) is not ReservationSpec:
        raise InvalidCommit("exact ReservationSpec required")
    ReservationSpec(value.original, value.scope)
    return ReservationSpec(_model(ReservationView, value.original), _scope(value.scope))


def _binding(value: OrderBinding) -> OrderBinding:
    if type(value) is not OrderBinding:
        raise InvalidCommit("exact order binding required")
    return OrderBinding(
        value.book,
        InstrumentKey(value.key.segment, value.key.symbol),
        value.trade_ref,
        value.client_order_id,
    )


def _event(value: ReservationEvent) -> ReservationEvent:
    return ReservationEvent(
        value.kind,
        value.event_id,
        _binding(value.binding),
        _fraction(value.units),
        value.evidence_sha256,
    )


def _conflict(value: ReservationConflict) -> ReservationConflict:
    return ReservationConflict(
        value.reservation_id,
        value.code,
        None if value.event is None else _event(value.event),
        None if value.proposed_spec is None else _spec(value.proposed_spec),
        _fraction(value.witnessed_lower_bound),
        value.accepted_prefix_count,
    )


def _ledger(value: ReservationLedger) -> ReservationLedger:
    if type(value) is not ReservationLedger:
        raise InvalidCommit("exact book ledger required")
    try:
        # Revalidate every original event/witness, including H1's arithmetic
        # bound, before any constructor could normalize its native quantity.
        ReservationLedger(value.book, value.revision, value.items)
        return ReservationLedger(
            value.book,
            value.revision,
            tuple(
                ReservationItem(
                    _spec(item.spec),
                    None if item.binding is None else _binding(item.binding),
                    tuple(_event(event) for event in item.events),
                    item.expired_at_ns,
                    tuple(_conflict(conflict) for conflict in item.conflicts),
                )
                for item in value.items
            ),
        )
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidCommit("invalid original H1 ledger") from exc


def _fact(value: ReservationEvent) -> ReservationEvent:
    if type(value) is not ReservationEvent:
        raise InvalidCommit("exact reservation event required")
    try:
        # As in _ledger: check the original fields, H1's work bound included,
        # before a fresh Fraction constructor could normalize a forged pair.
        ReservationEvent(
            value.kind, value.event_id, value.binding, value.units, value.evidence_sha256
        )
        return _event(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidCommit("invalid original lifecycle event") from exc


def _lifecycle(value: LifecycleEvent) -> LifecycleEvent:
    """Detach one exact supplied event; L0 checks its identity, time and kind."""
    if type(value) is Dispatch:
        return Dispatch(value.reservation_id, _fact(value.event))
    if type(value) is Fill:
        return Fill(value.reservation_id, _fact(value.event))
    if type(value) is Unknown:
        return Unknown(value.reservation_id, _fact(value.event))
    if type(value) is Terminal:
        return Terminal(value.reservation_id, _fact(value.event))
    if type(value) is Revoke:
        return Revoke(value.reservation_id, value.now_utc_ns)
    return _schedule_lifecycle(value)


def _schedule_lifecycle(value: LifecycleEvent) -> LifecycleEvent:
    """Detach a TWAP schedule's Slice or End (P5 E14) like every other exact event."""
    if type(value) is Slice:
        return Slice(value.reservation_id, _fact(value.event))
    if type(value) is End:
        return End(value.reservation_id, _fact(value.event))
    raise InvalidCommit("exact lifecycle event required")


def _transition(ledger: ReservationLedger, event: LifecycleEvent) -> ReservationTransition:
    try:
        return lifecycle_transition(ledger, event)
    except ValueError as exc:
        raise InvalidCommit(f"lifecycle event refused: {exc}") from exc


def _raised(ledger: ReservationLedger, event: LifecycleEvent) -> tuple[ReservationConflict, ...]:
    """Detached faults the same fact recorded; L0 answers its exact retry without them."""
    if isinstance(event, Revoke):
        return ()  # a revoke records no fault, and a revived tombstone is refused
    return tuple(
        _conflict(fault)
        for item in ledger.items
        if item.spec.original.reservation_id == event.reservation_id
        for fault in item.conflicts
        if fault.event == event.event
    )


def _stamp(value: AdmissionStamp) -> AdmissionStamp:
    if type(value) is not AdmissionStamp or type(value.book) is not RiskBook:
        raise InvalidCommit("exact admission stamp required")
    try:
        revision = _COUNT.validate_python(value.revision, strict=True)
        head = _HASH.validate_python(value.audit_head, strict=True)
    except ValueError as exc:
        raise InvalidCommit("invalid admission coordinates") from exc
    return AdmissionStamp(value.book, revision, head)


def _recheck_key(intent: TradeIntent, prior_record_hash: str) -> RequestKey:
    """An intent id never holds ``@`` (``ti_`` and Crockford base32), so no key collides."""
    return intent.book, f"{intent.intent_id}@{prior_record_hash}"


def _request(value: DecisionRequest) -> tuple[DecisionRequest, RequestKey, bytes]:
    if type(value) is EvaluationRequest:
        intent = _model(TradeIntent, value.intent)
        return (
            EvaluationRequest(intent),
            (intent.book, intent.intent_id),
            canonical_bytes(plain_object(intent)),
        )
    if type(value) is not RecheckRequest:
        raise InvalidCommit("exact evaluation or recheck request required")
    intent = _model(TradeIntent, value.intent)
    try:
        prior = _HASH.validate_python(value.prior_record_hash, strict=True)
    except ValueError as exc:
        raise InvalidCommit("invalid prior record reference") from exc
    return (
        RecheckRequest(intent, prior),
        _recheck_key(intent, prior),
        canonical_bytes(plain_object(intent)),
    )


def _prior_receipt(root: _Root, request: RecheckRequest, content: bytes) -> DecisionReceipt | None:
    """The committed receipt a recheck names: along its intent's chain (the evaluation, then the
    recheck of each latest answer) the one whose final record is the prior; None when no
    committed answer of exactly this request content has it."""
    intent = request.intent
    receipt = root.receipts.get((intent.book, intent.intent_id))
    while receipt is not None and receipt.request_content == content:
        final = receipt.records[-1].record_hash
        if final == request.prior_record_hash:
            return receipt
        receipt = root.receipts.get(_recheck_key(intent, final))
    return None


def _supersession(
    base: _Root, request: DecisionRequest, content: bytes, at_utc_ns: int
) -> ReservationLedger:
    """The ledger a decision builds on. An evaluation builds on the stored ledger. A recheck
    supersedes exactly its prior's own reservation, revoked at the decision record's moment; a
    DISPATCHED, UNKNOWN or terminal one is refused and keeps every unit (D10). Its key is
    novel (commit answered an existing one), so its prior is the intent's latest answer."""
    ledger = base.books[request.intent.book].ledger
    if not isinstance(request, RecheckRequest):  # an exact EvaluationRequest (_request)
        return ledger
    prior = _prior_receipt(base, request, content)
    if prior is None:
        raise InvalidCommit("a recheck names a committed answer of its own intent")
    approval = prior.answer.approval
    if approval is None or approval.reservation_id is None:
        return ledger
    try:
        return revoke(ledger, approval.reservation_id, at_utc_ns).ledger
    except ValueError as exc:
        raise InvalidCommit(f"the prior's reservation cannot be revoked: {exc}") from exc


def _context(value: ContextBinding | None) -> ContextBinding | None:
    if value is None:
        return None
    if type(value) is not ContextBinding or type(value.context_bytes) is not bytes:
        raise InvalidCommit("exact context binding/bytes required")
    try:
        return ContextBinding(
            value.context_bytes,
            _HASH.validate_python(value.context_hash, strict=True),
            _HASH.validate_python(value.release_sha256, strict=True),
            _HASH.validate_python(value.record_hash, strict=True),
        )
    except ValueError as exc:
        raise InvalidCommit("invalid context reference") from exc


def _record(value: AuditItem) -> AuditItem:
    if type(value) is RiskCheckRecord:
        return _model(RiskCheckRecord, value)
    if type(value) is RiskStateRecord:
        return _model(RiskStateRecord, value)
    if type(value) is RiskEventRecord:
        return _model(RiskEventRecord, value)
    raise AuditWriteError("unsupported memory audit record")


def _pool(value: PayingPool) -> PayingPool:
    return PayingPool(value.book, value.venue, value.segment, value.asset)


def _hold_view(value: _CashHold) -> CashHoldView:
    requirement = value.requirement
    return CashHoldView(
        requirement.reservation_spec.original.reservation_id,
        value.record_hash,
        requirement.expected_context_hash,
        requirement.expected_release_sha256,
        _pool(requirement.paying_pool),
        requirement.native_amount,
    )


def _cash_views(book: _Book) -> tuple[CashHoldView, ...]:
    positive = {
        item.spec.original.reservation_id for item in book.ledger.items if item.retained_units > 0
    }
    return tuple(
        _hold_view(hold)
        for hold in book.cash_holds
        if hold.requirement.reservation_spec.original.reservation_id in positive
    )


def _cash_copy(
    value: CashPublication | PaperCashPublication | None,
) -> CashPublication | PaperCashPublication | None:
    if value is None:
        return None
    original = value.requirement
    # Validate originals before installing a distinct replay-owned graph. Neither
    # Fraction(existing) nor a frozen outer wrapper detaches nested model fields.
    requirement = OpeningCashRequirement(
        original.reservation_spec,
        original.paying_pool,
        original.e_usd,
        original.v_usd,
        original.collateral_usd_price,
        original.native_amount,
        original.financial_projection,
        original.context_bytes,
        original.expected_context_hash,
        original.expected_release_sha256,
        original.expected_record_bytes,
    )
    held, total = _fraction(value.held_native), _fraction(value.total_native)
    if held is None or total is None:
        raise InvalidCommit("cash publication requires exact nonnegative amounts")
    if isinstance(value, PaperCashPublication):
        available = _fraction(value.available_native)
        if available is None or requirement.paying_pool.book is not RiskBook.PAPER:
            raise InvalidCommit("native cash requires exact nonnegative PAPER cash")
        context = decode_decision_context(
            requirement.context_bytes, expected_context_hash=requirement.expected_context_hash
        )
        if type(context) is not DecisionContextV3:
            raise InvalidCommit("native cash requires its original v3 evidence")
        cut = native_paper_projection(context.payload.native_paper).cut
        if available != _available_native(
            context, requirement.paying_pool
        ) or total != held + Fraction(requirement.native_amount):
            raise InvalidCommit("native cash budget changed its exact captured operands")
        identities = [row.reservation_id for row in value.pending_overlaps]
        if len(set(identities)) != len(identities):
            raise InvalidCommit("native pending margin cannot be credited twice")
        copied = []
        for overlap in value.pending_overlaps:
            charged = tuple(
                hold.native_amount
                for hold in value.prior_holds
                if hold.reservation_id == overlap.reservation_id
                and hold.paying_pool == requirement.paying_pool
            )
            if charged != (overlap.charged_hold,):
                raise InvalidCommit("native cash overlap changed its independently proved hold")
            items = tuple(
                item
                for item in cut.inputs.reservation_ledger.items
                if item.spec.original.reservation_id == overlap.reservation_id
            )
            if len(items) != 1:
                raise InvalidCommit("native cash credit lost its original reservation")
            credit = native_paper_pending_overlap(
                context, requirement.paying_pool, items[0], overlap.charged_hold
            )
            if credit is None or credit != overlap:
                raise InvalidCommit("native cash credit changed its original source")
            copied.append(credit)
        return PaperCashPublication(
            _stamp(value.before),
            value.baseline_record_hash,
            requirement,
            tuple(
                CashHoldView(
                    hold.reservation_id,
                    hold.record_hash,
                    hold.context_hash,
                    hold.release_sha256,
                    _pool(hold.paying_pool),
                    hold.native_amount,
                )
                for hold in value.prior_holds
            ),
            available,
            held,
            total,
            tuple(copied),
        )
    return CashPublication(
        _stamp(value.before),
        value.baseline_record_hash,
        requirement,
        tuple(
            CashHoldView(
                hold.reservation_id,
                hold.record_hash,
                hold.context_hash,
                hold.release_sha256,
                _pool(hold.paying_pool),
                hold.native_amount,
            )
            for hold in value.prior_holds
        ),
        value.available_native,
        held,
        total,
    )


def _receipt(
    value: DecisionReceipt, *, state_copy: Callable[[RiskState], RiskState] | None = None
) -> DecisionReceipt:
    request, _, content = _request(value.request)
    return DecisionReceipt(
        request,
        content,
        _stamp(value.before),
        _stamp(value.after),
        _model(GateAnswer, value.answer),
        tuple(_record(record) for record in value.records),
        _context(value.context),
        tuple(
            _state(state) if state_copy is None else state_copy(state)
            for state in value.states_after
        ),
        _ledger(value.ledger_after),
        _cash_copy(value.cash),
    )


def _audit(
    proposed: tuple[AuditItem, ...],
    request: DecisionRequest,
    expected: AdmissionStamp,
    content: bytes,
    answer: GateAnswer,
    book: _Book,
) -> tuple[AuditItem, ...]:
    try:
        _tuple(proposed)
        records = tuple(_record(record) for record in proposed)
        if not records or type(records[-1]) is not RiskCheckRecord:
            raise AuditWriteError("a decision batch ends in its check record")
        verify_chain(records, start=expected.audit_head)
        scopes = {
            state.scope.kind.value
            if state.scope.venue is None
            else f"{state.scope.kind.value}:{state.scope.venue.value}"
            for state in book.states
        }
        for record in records[:-1]:
            if isinstance(record, RiskCheckRecord):
                raise AuditWriteError("only the final record is a decision check")
            if isinstance(record, RiskStateRecord):
                if record.book is not request.intent.book:
                    raise AuditWriteError("state record belongs to another book")
            else:
                event = record.event
                if (
                    not isinstance(event, KillSwitchEngaged | KillSwitchReleased)
                    or event.book is not request.intent.book
                    or event.scope not in scopes
                ):
                    raise AuditWriteError("unsupported or foreign scoped state event")
        final = records[-1]
        rebuilt = check_record(
            request.intent,
            answer.verdict,
            prev_hash=final.prev_hash,
            at_utc_ns=final.at_utc_ns,
            ceiling_set_sha256=final.ceiling_set_sha256,
            guard_facts_sha256=final.guard_facts_sha256,
            facts_seq=final.facts_seq,
            decision_context_sha256=final.decision_context_sha256,
        )
        if (
            canonical_bytes(final.intent) != content
            or final.book is not request.intent.book
            or final.intent_id != request.intent.intent_id
            or canonical_bytes(final.verdict) != canonical_bytes(answer.verdict.to_record())
            or final.to_json() != rebuilt.to_json()
        ):
            raise AuditWriteError("final record differs from request or answer")
    except (ValueError, TypeError, InvalidCommit) as exc:
        raise AuditWriteError("invalid decision audit batch") from exc
    return records


def _states(
    book: _Book,
    updates: tuple[RiskState, ...],
    audited: tuple[AuditItem, ...],
    *,
    state_copy: Callable[[RiskState], RiskState] | None = None,
) -> tuple[RiskState, ...]:
    """The book's states with ``updates`` applied, each paired with its one state record among
    ``audited``: a decision's records before its check record, or a state unit's records."""
    _tuple(updates)
    copied = tuple(_state(state) if state_copy is None else state_copy(state) for state in updates)
    old = {state.scope: state for state in book.states}
    if len({state.scope for state in copied}) != len(copied):
        raise InvalidCommit("duplicate updated scope")
    state_records: dict[RiskScope, RiskStateRecord] = {}
    for record in audited:
        if isinstance(record, RiskStateRecord):
            try:
                parsed = RiskState.model_validate(record.state)
                recorded = _state(parsed) if state_copy is None else state_copy(parsed)
            except (ValueError, TypeError, InvalidCommit) as exc:
                raise AuditWriteError("invalid recorded state") from exc
            if recorded.scope in state_records:
                raise AuditWriteError("duplicate state record")
            state_records[recorded.scope] = record
    if set(state_records) != {state.scope for state in copied}:
        raise AuditWriteError("state records and declared updates must be a bijection")
    for state in copied:
        if state.book is not book.ledger.book or state.scope not in old:
            raise InvalidCommit("foreign or unconfigured state slot")
        matches = tuple(
            record
            for record in audited
            if isinstance(record, RiskStateRecord)
            and record.book is state.book
            and canonical_bytes(record.state) == canonical_bytes(plain_object(state))
        )
        if len(matches) != 1:
            raise AuditWriteError("state update lacks its exact single state record")
        old[state.scope] = state
    return tuple(old.values())


def _state_items(records: tuple[AuditItem, ...]) -> tuple[StateItem, ...]:
    """Detached copies of a state unit's records; a decision check record is not one."""
    items: list[StateItem] = []
    for record in records:
        copied = _record(record)
        if isinstance(copied, RiskCheckRecord):
            raise AuditWriteError("a state unit holds no decision check")
        items.append(copied)
    return tuple(items)


def _state_audit(
    proposed: tuple[StateItem, ...], expected: AdmissionStamp
) -> tuple[StateItem, ...]:
    """The unit's records, chained from the expected head: kill-switch events of this book
    first, then at least one state record of this book (audit events before state, KS-03)."""
    try:
        _tuple(proposed)
        records = _state_items(proposed)
        verify_chain(records, start=expected.audit_head)
        first = next(
            (index for index, record in enumerate(records) if type(record) is RiskStateRecord),
            len(records),
        )
        if first == len(records):
            raise AuditWriteError("a state unit ends in its state records")
        for record in records[:first]:
            if not isinstance(record, RiskEventRecord):
                raise AuditWriteError("a state unit's events precede its state records")
            event = record.event
            if (
                not isinstance(event, KillSwitchEngaged | KillSwitchReleased)
                or event.book is not expected.book
            ):
                raise AuditWriteError("unsupported or foreign state event")
        for record in records[first:]:
            if not isinstance(record, RiskStateRecord) or record.book is not expected.book:
                raise AuditWriteError("a state unit ends in this book's state records")
    except (ValueError, TypeError, InvalidCommit) as exc:
        raise AuditWriteError("invalid state audit batch") from exc
    return records


def _trip_events(
    old: tuple[RiskState, ...], new: tuple[RiskState, ...], records: tuple[StateItem, ...]
) -> None:
    """Refuse a silent change of the trips, slot by slot: a HUMAN-only stop is AGGREGATE-scoped,
    so one engagement in two venue states stands under one id in both. Each slot a trip leaves
    has its own release event and each slot it joins its own engage event, and no event is left
    over: none names a trip that stays or never stood (released), already stood or is absent
    (engaged), or repeats. No L0 transition engages and releases one trip at once."""
    before = {(state.scope, trip.trip_id) for state in old for trip in state.trips}
    after = {(state.scope, trip.trip_id) for state in new for trip in state.trips}
    left = Counter(trip_id for _scope, trip_id in before - after)
    joined = Counter(trip_id for _scope, trip_id in after - before)
    engaged: Counter[str] = Counter()
    released: Counter[str] = Counter()
    for record in records:
        if isinstance(record, RiskEventRecord):
            event = record.event
            if isinstance(event, KillSwitchEngaged):
                engaged[event.trip_id] += 1
            elif isinstance(event, KillSwitchReleased):
                released[event.trip_id] += 1
    if engaged != joined or released != left:
        raise AuditWriteError("every trip that leaves or joins a state has its own audited event")


def _reserve_for(
    unit: PreparedDecision,
    ledger: ReservationLedger,
    answer: GateAnswer,
    request: DecisionRequest,
) -> ReservationLedger:
    """Reserve on ``ledger``: the stored one, or a recheck's after its prior's revocation."""
    proposed = _ledger(unit.proposed_ledger)
    if answer.verdict.dry_run:
        raise InvalidCommit("dry runs never commit")
    approval, spec = answer.approval, unit.reservation_spec
    if (approval is None) != (spec is None):
        raise InvalidCommit("an entry payload has exactly one reservation specification")
    if spec is None:
        result = ledger
    else:
        checked = _spec(spec)
        original = checked.original
        intent = request.intent
        if approval is None:
            raise InvalidCommit("no entry approval")
        if (
            approval.entry_price is None
            or approval.provenance is None
            or intent.protection is None
            or intent.protection.stop is None
        ):
            raise InvalidCommit("entry-price/spec binding requires its explicit approved price")
        identity = (
            original.book is intent.book,
            original.intent_id == intent.intent_id,
            original.reservation_id == approval.reservation_id,
            original.key == intent.instrument_key,
            original.direction
            is (
                PositionDirection.LONG
                if approval.side is OrderSide.BUY
                else PositionDirection.SHORT
            ),
            original.quantity == approval.quantity,
            original.entry_price == approval.entry_price,
            original.stop_price == approval.provenance.declared_stop,
            original.stop_price == intent.protection.stop.trigger_price,
            original.margin_asset == approval.margin_asset,
            original.valid_until_utc_ns == approval.valid_until_utc_ns,
            original.trade_ref == (None if intent.trade_ref == NEW_TRADE else intent.trade_ref),
        )
        if not all(identity):
            raise InvalidCommit("reservation identity differs from the approved entry")
        transition = reserve(ledger, checked)
        if transition.duplicate or transition.faults or not transition.changed:
            raise InvalidCommit("a novel decision requires a novel nonfaulted reservation")
        result = transition.ledger
    if result != proposed:
        raise InvalidCommit("proposed ledger differs from the exact reserve-only transition")
    return _ledger(result)


def _lifecycle_unit(
    base: _Root, before: AdmissionStamp, transition: ReservationTransition
) -> tuple[_Root, LifecycleApplied]:
    """Prepare the candidate root and its detached answer before linearization.

    Only this book's revision and ledger change. The audit head, records,
    receipts, contexts, states, cash holds and virtual owner stay the same objects.
    """
    current = base.books[before.book]
    after = AdmissionStamp(before.book, before.revision + 1, base.head)
    applied = LifecycleApplied(
        before,
        after,
        _ledger(transition.ledger),
        duplicate=False,
        faults=tuple(_conflict(fault) for fault in transition.faults),
    )
    books = dict(base.books)
    books[before.book] = _Book(
        after.revision, current.states, transition.ledger, current.cash_holds, current.virtual
    )
    candidate = _Root(
        base.head,
        MappingProxyType(books),
        base.receipts,
        base.contexts,
        base.records,
        base.clock,
        base.market,
    )
    return candidate, applied


def _check_context(
    binding: ContextBinding | None,
    records: tuple[AuditItem, ...],
    answer: GateAnswer,
    states: tuple[RiskState, ...],
    ledger: ReservationLedger,
    installed: ReservationLedger,
) -> None:
    executable = answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        answer.approval is not None or answer.protection_approval is not None
    )
    if binding is None:
        if executable:
            raise InvalidCommit("executable risk increases require full v2 evidence")
        return
    final = records[-1]
    if binding.record_hash != final.record_hash:
        raise InvalidCommit("context association names another final record")
    try:
        context = _replayed_context(binding, final, answer)
        if executable:
            _check_executable_context(context, binding, final, answer, states, ledger, installed)
    except (ValueError, TypeError) as exc:
        raise InvalidCommit("invalid full context association or local binding") from exc


def _replayed_context(
    binding: ContextBinding, final: AuditItem, answer: GateAnswer
) -> DecisionContextV2 | DecisionContextV3:
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    replayed = context.replay(
        expected_context_hash=binding.context_hash,
        expected_release_sha256=binding.release_sha256,
        expected_record_bytes=final.to_json().encode("ascii"),
    )
    if canonical_bytes(plain_object(replayed.answer)) != canonical_bytes(plain_object(answer)):
        raise InvalidCommit("context answer differs from candidate")
    return context


def _check_executable_context(
    context: DecisionContextV2 | DecisionContextV3,
    binding: ContextBinding,
    final: AuditItem,
    answer: GateAnswer,
    states: tuple[RiskState, ...],
    ledger: ReservationLedger,
    installed: ReservationLedger,
) -> None:
    if isinstance(context, DecisionContextV3):
        # Structural, so it precedes every state-dependent rule (pre-state, Phase 4 H1,
        # reservations): no executable native PAPER context publishes until its native
        # publication owner exists (the later source-binding refusal stays as well).
        raise InvalidCommit("native PAPER publication owner is not installed")
    _executable_context_kernel(context, binding, final, answer, states, ledger, installed)


def _executable_context_kernel(
    context: DecisionContextV2 | DecisionContextV3,
    binding: ContextBinding,
    final: AuditItem,
    answer: GateAnswer,
    states: tuple[RiskState, ...],
    ledger: ReservationLedger,
    installed: ReservationLedger,
) -> None:
    data = context.payload.decision
    local = next((state for state in states if state.scope == data.pre_state.scope), None)
    if local is None or canonical_bytes(plain_object(local)) != canonical_bytes(
        plain_object(data.pre_state)
    ):
        raise InvalidCommit("context pre-state differs from its local CAS state slot")
    projection = reservation_views(ledger)
    if projection.blocks_new_increases:
        raise InvalidCommit("unresolved H1 commitments block a new risk increase")
    expected = data.inputs.model_copy(update={"reservations": projection.views})
    if canonical_bytes(plain_object(data.inputs.canonical_snapshot())) != canonical_bytes(
        plain_object(expected.canonical_snapshot())
    ):
        raise InvalidCommit("context omits or changes the complete base book reservations")
    if answer.approval is not None:
        produced = reservation_spec_from_context(
            binding.context_bytes,
            expected_context_hash=binding.context_hash,
            expected_release_sha256=binding.release_sha256,
            expected_record_bytes=final.to_json().encode("ascii"),
        )
        # Inspect the detached graph actually prepared for publication;
        # never re-read the caller's mutable specification after reserve.
        specs = tuple(
            item.spec
            for item in installed.items
            if item.spec.original.reservation_id == answer.approval.reservation_id
        )
        if len(specs) != 1 or specs[0] != produced:
            raise InvalidCommit("installed reservation differs from full verified entry spec")


def _owned_requirement(
    base: _Root, hold: _CashHold, item: ReservationItem
) -> OpeningCashRequirement | None:
    """Reconstruct from actual independent owner indexes, never a summary/hash alone."""
    original = item.spec.original
    # The hold's own receipt: its intent's evaluation, or the recheck that reserved it.
    previous = base.receipts.get(hold.key)
    anchor = base.contexts.get(hold.record_hash)
    if (
        previous is None
        or hold.key[0] is not original.book
        or previous.request.intent.intent_id != original.intent_id
        or previous.cash is None
        or previous.context is None
        or anchor is None
        or previous.after != hold.after
        or previous.after.audit_head != hold.record_hash
        or previous.cash.before != previous.before
        or previous.cash.baseline_record_hash != hold.record_hash
        or previous.context.record_hash != hold.record_hash
        or previous.records[-1].record_hash != hold.record_hash
        or previous.records[-1].to_json().encode("ascii") != anchor.record_bytes
        or anchor.record_bytes not in base.records
        or previous.context.context_bytes != anchor.context_bytes
        or previous.context.context_hash != anchor.context_hash
        or previous.context.release_sha256 != anchor.release_sha256
    ):
        return None
    try:
        actual = opening_cash_requirement_from_context(
            anchor.context_bytes,
            expected_context_hash=anchor.context_hash,
            expected_release_sha256=anchor.release_sha256,
            expected_record_bytes=anchor.record_bytes,
        )
    except (ValueError, TypeError):
        return None
    if (
        actual.reservation_spec != item.spec
        or actual != hold.requirement
        or actual != previous.cash.requirement
    ):
        return None
    return actual


def _available_native(
    context: DecisionContextV2 | DecisionContextV3, pool: PayingPool
) -> Decimal | Fraction:
    account = context.payload.decision.inputs.account(pool.venue)
    if account is None:
        raise InvalidCommit("cash evidence has no original account")
    pools = tuple(
        row for row in account.pools if row.venue is pool.segment and row.asset == pool.asset
    )
    if len(pools) != 1:
        raise InvalidCommit("cash evidence has no unique original paying pool")
    selected = pools[0]
    if isinstance(context, DecisionContextV3):
        if type(selected) is not PaperPoolBalance or pool.book is not RiskBook.PAPER:
            raise InvalidCommit("native PAPER cash requires its exact original pool graph")
        return pool_fraction(selected, "available_balance")
    if type(selected.available_balance) is not Decimal:
        raise InvalidCommit("legacy cash requires original native Decimal balance")
    return selected.available_balance


def _cash_for(
    base: _Root,
    request: DecisionRequest,
    expected: AdmissionStamp,
    binding: ContextBinding,
    final: AuditItem,
    installed: ReservationLedger,
    *,
    prior: ReservationLedger | None = None,
) -> CashPublication | PaperCashPublication | CashBudgetRejected:
    """Mandatory supplemental budget at captured facts; final freshness is NOT proved.

    The retained holds are those of ``prior``, the ledger the decision builds on (the stored
    one when omitted): a recheck's revoked prior holds nothing, so its replacement is not
    charged twice.
    """
    try:
        requirement = opening_cash_requirement_from_context(
            binding.context_bytes,
            expected_context_hash=binding.context_hash,
            expected_release_sha256=binding.release_sha256,
            expected_record_bytes=final.to_json().encode("ascii"),
        )
        context = decode_decision_context(
            binding.context_bytes, expected_context_hash=binding.context_hash
        )
    except (ValueError, TypeError) as exc:
        raise InvalidCommit("invalid actual opening cash evidence") from exc
    identifier = requirement.reservation_spec.original.reservation_id
    matching = tuple(
        item.spec for item in installed.items if item.spec.original.reservation_id == identifier
    )
    if matching != (requirement.reservation_spec,):
        raise InvalidCommit("cash requirement differs from installed complete reservation")
    pool = requirement.paying_pool
    available = _available_native(context, pool)

    def incompatible(detail: str) -> CashBudgetRejected:
        return CashBudgetRejected(
            request,
            expected,
            "SOURCE_CHANGED",
            detail,
            _pool(pool),
            available,
            None,
            requirement.native_amount,
            final.record_hash,
        )

    book = base.books[expected.book]
    retained = book.ledger if prior is None else prior
    try:
        proven, held, overlaps = _proved_cash_holds(base, retained, requirement, context)
    except (ValueError, TypeError) as exc:
        return incompatible(str(exc))
    total = held + Fraction(requirement.native_amount)
    credited = sum((row.credited_native for row in overlaps), Fraction(0))
    if total > Fraction(available) + credited:
        return CashBudgetRejected(
            request,
            expected,
            RiskCode.INSUFFICIENT_MARGIN,
            "retained cash holds (each the larger of its original and its re-derived amount) "
            "plus new opening cost exceed raw available balance",
            _pool(pool),
            available,
            held,
            requirement.native_amount,
            final.record_hash,
        )
    if isinstance(context, DecisionContextV3):
        return PaperCashPublication(
            expected,
            final.record_hash,
            requirement,
            tuple(proven),
            Fraction(available),
            held,
            total,
            tuple(overlaps),
        )
    if type(available) is not Decimal:
        raise InvalidCommit("legacy cash balance type changed")
    return CashPublication(
        expected, final.record_hash, requirement, tuple(proven), available, held, total
    )


def _proved_cash_holds(
    base: _Root,
    retained: ReservationLedger,
    requirement: OpeningCashRequirement,
    context: DecisionContextV2 | DecisionContextV3,
) -> tuple[tuple[CashHoldView, ...], Fraction, tuple[NativePendingOverlap, ...]]:
    book = base.books[requirement.paying_pool.book]
    pool = requirement.paying_pool
    proven: list[CashHoldView] = []
    overlaps: list[NativePendingOverlap] = []
    held = Fraction(0)
    for item in retained.items:
        if item.retained_units == 0:
            continue
        holds = tuple(
            hold
            for hold in book.cash_holds
            if hold.requirement.reservation_spec.original.reservation_id
            == item.spec.original.reservation_id
        )
        if len(holds) != 1:
            raise ValueError("positive reservation lacks unique actual owner cash history")
        actual = _owned_requirement(base, holds[0], item)
        if actual is None:
            raise ValueError("positive reservation lacks its full independently bound originals")
        charged = actual.native_amount
        if actual.financial_projection != requirement.financial_projection:
            # Every later read is another epoch (D3). The hold is derived again
            # at this decision's sources and charged the larger amount, once: a
            # new read never lowers it. The stored hold itself never changes.
            try:
                charged = max(charged, rederived_native_amount(actual, requirement))
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"retained hold cannot be re-derived at this epoch: {exc}"
                ) from exc
        proven.append(replace(_hold_view(holds[0]), native_amount=charged))
        if actual.paying_pool == pool:
            # H stays whole while ANY retained native units remain. Native IM
            # is a separate baseline check and is never charged again here.
            held += Fraction(charged)
            if isinstance(context, DecisionContextV3):
                try:
                    overlap = native_paper_pending_overlap(context, pool, item, charged)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"native pending cash overlap refused: {exc}") from exc
                if overlap is not None:
                    overlaps.append(overlap)
    return tuple(proven), held, tuple(overlaps)


type _GuardAssociation = tuple[_GuardActive, _GuardCommitCutset, _GuardCommitSlots]
type _GuardMatch = Callable[
    [PaperGuardOwner, _Root, CeilingView | None, GuardFacts | None, GuardOrigin | None],
    _GuardAssociation,
]
type _GuardCurrent = Callable[
    [PaperGuardOwner, _Root, _GuardActive, _GuardCommitCutset, _GuardCommitSlots], bool
]
type _GuardOperations = tuple[type[PaperGuardOwner], _GuardMatch, _GuardCurrent]


def _make_guard_operation_binding() -> tuple[
    Callable[[type["PaperGuardOwner"], _GuardMatch, _GuardCurrent], None],
    Callable[[], _GuardOperations],
]:
    """Resolve original metadata at runtime owner construction, before source callbacks.

    Imports construct only this empty private cell. Actual guard owners install
    the same original tuple; repeated identical identities are harmless. A
    different pre-seeded tuple blocks native owner construction without invoking
    donor functions. This holds metadata, never guard data or source authority.
    """
    binding_lock = Lock()
    operations: _GuardOperations | None = None

    def bind(kind: type["PaperGuardOwner"], check: _GuardMatch, current: _GuardCurrent) -> None:
        nonlocal operations
        with binding_lock:
            if operations is not None:
                if operations[0] is kind and operations[1] is check and operations[2] is current:
                    return
                raise TypeError("original guard operation metadata is already installed")
            if type(check) is not FunctionType or type(current) is not FunctionType:
                raise TypeError("guard operation metadata needs original functions")
            operations = kind, check, current

    def read() -> _GuardOperations:
        with binding_lock:
            if operations is None:
                raise InvalidCommit("original guard operation metadata is not installed")
            return operations

    return bind, read


_BIND_GUARD_COMMIT_OPERATIONS, _READ_GUARD_COMMIT_OPERATIONS = _make_guard_operation_binding()


type _RiskAssociation = tuple[
    _ConfigActive,
    tuple[_RiskSlotSnapshot, ...],
    tuple[_NativeStorage, ...],
    tuple[_NativeIdentityLink, ...],
]

type _RiskMatch = Callable[
    [PaperConfigurationOwner, _Root, RiskLimitSet, EvaluationPolicy], _RiskAssociation
]

type _FeeMatch = Callable[
    [PaperConfigurationOwner, _Root, PaperFeeSelection, int, tuple[FeeRates, ...]],
    tuple[_ConfigActive, tuple[_RiskSlotSnapshot, ...]],
]
type _FeeCurrent = Callable[
    [
        PaperConfigurationOwner,
        _Root,
        _ConfigActive,
        tuple[_RiskSlotSnapshot, ...],
        _RiskAssociation,
        PaperGuardOwner,
        _GuardAssociation,
    ],
    bool,
]
type _FeeAssociate = Callable[
    [NativeRiskRepository, _Root, _Root | None, RequestKey],
    tuple[
        PaperConfigurationOwner,
        _ConfigActive,
        tuple[_RiskSlotSnapshot, ...],
        _RiskAssociation,
        PaperGuardOwner,
        _GuardAssociation,
    ]
    | None,
]
type _FeeOperation[RepositoryT, Result] = Callable[
    [RepositoryT, _FeeAssociate, _FeeCurrent, PreparedDecision], Result
]


def _fee_association(
    repository: "NativeRiskRepository",
    base: _Root,
    candidate: _Root | None,
    key: RequestKey,
    check_fees: _FeeMatch,
    check_risk: _RiskMatch,
    read_guards: Callable[[], _GuardOperations],
) -> (
    tuple[
        PaperConfigurationOwner,
        _ConfigActive,
        tuple[_RiskSlotSnapshot, ...],
        _RiskAssociation,
        "PaperGuardOwner",
        _GuardAssociation,
    ]
    | None
):
    """After full context validation, bind every virtual positive to the actual source."""
    if candidate is None or repository._capture_root() is not base:  # noqa: SLF001 - winner retained
        return None
    receipt = candidate.receipts[key]
    answer = receipt.answer
    executable = answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        answer.approval is not None or answer.protection_approval is not None
    )
    if not executable:
        return None
    binding = receipt.context
    if binding is None:
        raise InvalidCommit("executable source binding requires its checked v2 context")
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    if isinstance(context, DecisionContextV3):
        raise InvalidCommit("native PAPER publication owner is not installed")
    policy = context.evaluation_policy()
    legacy_guard = policy.guard
    if legacy_guard is not None and not isinstance(legacy_guard, GuardFacts):
        raise InvalidCommit("legacy virtual publication requires its original wire guard")
    selection, effective = policy.paper_fee_selection, policy.paper_fee_effective_at_utc_ns
    book = base.books[key[0]]
    if key[0] not in (RiskBook.PAPER, RiskBook.SIMULATION) or book.virtual is None:
        if selection is not None or effective is not None:
            raise InvalidCommit("public configured fees cannot supply a native source")
        return None
    # Pending/lost/closed/unavailable sources never fall back to legacy.
    owner = repository._paper_configurations.get(key[0])  # noqa: SLF001 - fixed owner index
    if (
        type(owner) is not PaperConfigurationOwner
        or owner._repository is not repository  # noqa: SLF001 - exact fixed owner
        or owner._book is not key[0]  # noqa: SLF001 - exact fixed book
        or selection is None
        or effective is None
    ):
        raise InvalidCommit("virtual risk increase needs its actual configured fees")
    try:
        risk_association = check_risk(owner, base, context.payload.decision.limits, policy)
        guard_kind, guard_check, _guard_current = read_guards()
        guard_owner = repository._paper_guards.get(key[0])  # noqa: SLF001 - fixed actual owner
        if type(guard_owner) is not guard_kind:
            raise InvalidCommit("virtual risk increase needs its actual initial guard")
        guard_association = guard_check(
            guard_owner, base, policy.ceiling, legacy_guard, policy.guard_origin
        )
        active, slots = check_fees(
            owner, base, selection, effective, context.payload.decision.inputs.fees
        )
    except (ValueError, TypeError, RiskStoreError, GuardUnavailable) as exc:
        if repository._capture_root() is not base:  # noqa: SLF001 - existing final CAS decides Stale
            return None
        raise InvalidCommit("configured fees are not this actual source") from exc
    return owner, active, slots, risk_association, guard_owner, guard_association


def _hold_fee_operations[RepositoryT, Result](
    operation: _FeeOperation[RepositoryT, Result],
) -> "Callable[[RepositoryT, PreparedDecision], Result]":
    """Retain original private operations before callbacks; public commit ABI stays one unit."""
    check = PaperConfigurationOwner._check_fee_model  # noqa: SLF001 - original private operation
    fee_current = PaperConfigurationOwner._fee_current  # noqa: SLF001 - original bounded identity check
    risk_check = PaperConfigurationOwner._check_risk_model  # noqa: SLF001 - held configured matcher
    risk_current = PaperConfigurationOwner._risk_current  # noqa: SLF001 - held bounded model check
    original_association = _fee_association
    read_guards = _READ_GUARD_COMMIT_OPERATIONS

    def associate(
        repository: "NativeRiskRepository", base: _Root, candidate: _Root | None, key: RequestKey
    ) -> (
        tuple[
            PaperConfigurationOwner,
            _ConfigActive,
            tuple[_RiskSlotSnapshot, ...],
            _RiskAssociation,
            "PaperGuardOwner",
            _GuardAssociation,
        ]
        | None
    ):
        return original_association(
            repository, base, candidate, key, check, risk_check, read_guards
        )

    def current(
        owner: PaperConfigurationOwner,
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
        risk: _RiskAssociation,
        guard_owner: "PaperGuardOwner",
        guard: _GuardAssociation,
    ) -> bool:
        guard_current = read_guards()[2]
        return (
            fee_current(owner, root, active, slots)
            and risk_current(owner, root, *risk)
            and guard_current(guard_owner, root, *guard)
        )

    def invoke(repository: RepositoryT, unit: PreparedDecision) -> Result:
        return operation(repository, associate, current, unit)

    return invoke


@dataclass(frozen=True, slots=True)
class _DecisionParts:
    """Original calculated DATA components; never a prepared lease or permission."""

    book: _Book
    answer: GateAnswer
    records: tuple[AuditItem, ...]
    states: tuple[RiskState, ...]
    prior: ReservationLedger
    ledger: ReservationLedger
    binding: ContextBinding | None
    request: DecisionRequest
    key: RequestKey
    content: bytes
    expected: AdmissionStamp


def _decision_parts(
    base: _Root,
    unit: PreparedDecision,
    request: DecisionRequest,
    key: RequestKey,
    content: bytes,
    expected: AdmissionStamp,
    *,
    state_copy: Callable[[RiskState], RiskState] | None = None,
) -> _DecisionParts:
    book = base.books[key[0]]
    answer = _model(GateAnswer, unit.answer)
    records = _audit(unit.records, request, expected, content, answer, book)
    states = (
        _states(book, unit.state_updates, records[:-1])
        if state_copy is None
        else _states(book, unit.state_updates, records[:-1], state_copy=state_copy)
    )
    prior = _supersession(base, request, content, records[-1].at_utc_ns)
    ledger = _reserve_for(unit, prior, answer, request)
    binding = _context(unit.context)
    return _DecisionParts(
        book, answer, records, states, prior, ledger, binding, request, key, content, expected
    )


def _decision_candidate(
    base: _Root,
    parts: _DecisionParts,
    *,
    state_copy: Callable[[RiskState], RiskState] | None = None,
) -> tuple[_Root | None, Committed | CashBudgetRejected]:
    book = parts.book
    answer = parts.answer
    records = parts.records
    states = parts.states
    prior = parts.prior
    ledger = parts.ledger
    binding = parts.binding
    request = parts.request
    key = parts.key
    content = parts.content
    expected = parts.expected
    after = AdmissionStamp(key[0], expected.revision + 1, records[-1].record_hash)
    cash = None
    holds = book.cash_holds
    if answer.approval is not None:
        if binding is None:
            raise InvalidCommit("entry cash requires its full actual context")
        prepared = _cash_for(base, request, expected, binding, records[-1], ledger, prior=prior)
        if isinstance(prepared, CashBudgetRejected):
            return None, prepared
        cash = prepared
        holds = (*holds, _CashHold(records[-1].record_hash, cash.requirement, after, key))
    receipt = DecisionReceipt(
        request, content, expected, after, answer, records, binding, states, ledger, cash
    )
    # Prepare a distinct public copy BEFORE linearization. Returning it
    # performs no model construction that could fail after publication.
    returned = Committed(
        _receipt(receipt) if state_copy is None else _receipt(receipt, state_copy=state_copy),
        duplicate=False,
    )
    books, receipts, contexts = dict(base.books), dict(base.receipts), dict(base.contexts)
    books[key[0]] = _Book(after.revision, states, ledger, holds, book.virtual)
    receipts[key] = receipt
    if binding is not None:
        if binding.record_hash in contexts:
            raise InvalidCommit("context association cannot be overwritten")
        contexts[binding.record_hash] = AnchoredDecision(
            binding.context_hash,
            binding.release_sha256,
            binding.context_bytes,
            records[-1].to_json().encode("ascii"),
        )
    candidate = _Root(
        after.audit_head,
        MappingProxyType(books),
        MappingProxyType(receipts),
        MappingProxyType(contexts),
        (*base.records, *(record.to_json().encode("ascii") for record in records)),
        base.clock,
        base.market,
    )
    return candidate, returned


class MemoryRiskRepository:
    """Phase 4 memory sink, not durable RiskStore recovery or a complete engine."""

    def __init__(
        self,
        *,
        states: tuple[RiskState, ...],
        ledgers: tuple[ReservationLedger, ...],
        clock_config: OwnedClockConfig,
        pending_virtual: tuple[VirtualAccountConfig, ...] = (),
        audit_tap: AuditSink | None = None,
    ) -> None:
        """Configure explicit scopes and one ledger per book; never invent history.

        ``audit_tap`` (task R11-C7) is handed each record of a decision unit, in order, inside
        the publication section after the CAS check and before the swap; its AuditWriteError
        (any other error is raised as one) aborts the swap and propagates, so nothing of the
        unit is published. A tap may keep the records it accepted before it raised. It runs
        under the publication lock: it must not call back into this repository.
        """
        from trader.risk.paper_guard import PaperGuardOwner  # noqa: PLC0415 - circular owned source types

        if hasattr(self, "_root"):
            raise InvalidCommit("an existing memory repository cannot be reinitialized")
        if audit_tap is not None and not isinstance(audit_tap, AuditSink):
            raise InvalidCommit("the audit tap is an AuditSink")
        configured = _copy_clock_config(clock_config)
        _tuple(states)
        _tuple(ledgers)
        _tuple(pending_virtual)
        declarations = tuple(copy_virtual_account_config(value) for value in pending_virtual)
        pending = {value.book: _PendingVirtual(value) for value in declarations}
        if len(pending) != len(declarations):
            raise InvalidCommit("one virtual genesis declaration per book")
        copied = tuple(_state(state) for state in states)
        books: dict[RiskBook, _Book] = {}
        if len({(state.book, state.scope) for state in copied}) != len(copied):
            raise InvalidCommit("duplicate configured state slot")
        for value in ledgers:
            ledger = _ledger(value)
            if ledger.book in books:
                raise InvalidCommit("one ledger per configured book")
            scoped = tuple(state for state in copied if state.book is ledger.book)
            virtual = pending.get(ledger.book)
            if virtual is not None:
                if scoped or ledger.revision != 0 or ledger.items:
                    raise InvalidCommit("a pending virtual book requires an empty original ledger")
            elif not scoped:
                raise InvalidCommit("configured ledger needs explicit scope state")
            books[ledger.book] = _Book(0, scoped, ledger, (), virtual)
        if {state.book for state in copied} | set(pending) != set(books):
            raise InvalidCommit("every state needs its explicit book ledger")
        self._root = _Root(
            GENESIS_HASH,
            MappingProxyType(books),
            MappingProxyType({}),
            MappingProxyType({}),
            (),
            _OwnedClock(
                configured.source,
                _new_clock_snapshot(policy=configured.policy, samples=(), invalidated=False),
            ),
            None,
        )
        self._publication = Lock()
        self._audit_tap = audit_tap
        self._admissions = {book: AdmissionLock() for book in books}
        self._clock_controller: OwnedClockController = OwnedClockController(self, configured)
        self._market_controller: OwnedMarketController = OwnedMarketController(self)
        self._virtual_accounts: Mapping[RiskBook, VirtualAccount] = MappingProxyType(
            {book: VirtualAccount(self, book) for book in pending}
        )
        self._paper_configurations: Mapping[RiskBook, PaperConfigurationOwner] = MappingProxyType(
            {
                book: PaperConfigurationOwner(self, book)
                for book in pending
                if book in (RiskBook.PAPER, RiskBook.SIMULATION)
            }
        )
        self._paper_guards: Mapping[RiskBook, PaperGuardOwner] = MappingProxyType(
            {
                book: PaperGuardOwner(self, book)
                for book in pending
                if book in (RiskBook.PAPER, RiskBook.SIMULATION)
            }
        )

    def clock_source(self) -> "OwnedClockController":
        """Return this repository's one fixed internal clock controller."""
        return self._clock_controller

    def market_source(self) -> OwnedMarketController:
        """Return the same repository's one fixed native market controller."""
        return self._market_controller

    def virtual_account(self, book: RiskBook) -> VirtualAccount | None:
        """Read the fixed ephemeral owner of an explicitly declared book, if any."""
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        return self._virtual_accounts.get(book)

    def paper_configuration(self, book: RiskBook) -> PaperConfigurationOwner | None:
        """Expose only actual native registration on this book's owned genesis."""
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        owner = self._paper_configurations.get(book)
        if owner is None:
            return None
        root = self._capture_root()
        return owner if owner._registered_in(root) else None  # noqa: SLF001 - fixed same-root owner

    def paper_guard(self, book: RiskBook) -> "PaperGuardOwner | None":
        """Expose only actual native registration on this book's owned genesis."""
        if type(book) is not RiskBook:
            raise InvalidCommit("exact RiskBook required")
        owner = self._paper_guards.get(book)
        if owner is None:
            return None
        root = self._capture_root()
        return owner if owner._registered_in(root) else None  # noqa: SLF001 - fixed same-root owner

    def is_durable(self) -> Literal[False]:
        """Memory never survives process loss or establishes durable restoration."""
        return False

    def admission(self, book: RiskBook) -> AbstractAsyncContextManager[None]:
        """The same book lease serves every related facade; reductions need not take it."""
        if type(book) is not RiskBook or book not in self._admissions:
            raise InvalidCommit("book is not configured")
        return self._admissions[book]

    def _capture_root(self) -> _Root:
        """Capture only the pointer under the same lock used for publication."""
        with self._publication:
            return self._root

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
            tuple(_state(state) for state in current.states),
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
        return None if receipt is None else _receipt(receipt)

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

    @staticmethod
    def _find(root: _Root, key: RequestKey, content: bytes) -> DecisionReceipt | None:
        previous = root.receipts.get(key)
        if previous is not None and previous.request_content != content:
            raise RequestConflict("intent key already has different original request content")
        return previous

    @staticmethod
    def _current(root: _Root, book: RiskBook) -> AdmissionStamp:
        current = root.books.get(book)
        if current is None:
            raise InvalidCommit("book is not configured")
        return AdmissionStamp(book, current.revision, root.head)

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
            return Committed(_receipt(previous), duplicate=True)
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
        candidate, returned = self._prepare(base, unit, request, key, content, expected)
        fee_association = associate(self, base, candidate, key)
        # Separate copies for the tap, made before the lock: it never holds the stored graph.
        tapped = (
            None
            if candidate is None or self._audit_tap is None
            else tuple(_record(record) for record in candidate.receipts[key].records)
        )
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
                    if tapped is not None:
                        self._write_tap(tapped)  # an AuditWriteError aborts the swap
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
            return Committed(_receipt(previous), duplicate=True)
        return Stale(self._current(latest, key[0]))

    def _write_tap(self, records: tuple[AuditItem, ...]) -> None:
        """Hand the unit's records to the tap in order; any failure is an AuditWriteError."""
        tap = self._audit_tap
        if tap is None:
            return
        try:
            for record in records:
                tap.append(record)
        except AuditWriteError:
            raise
        except Exception as exc:
            raise AuditWriteError("the audit tap could not write the unit") from exc

    @staticmethod
    def _prepare(
        base: _Root,
        unit: PreparedDecision,
        request: DecisionRequest,
        key: RequestKey,
        content: bytes,
        expected: AdmissionStamp,
        *,
        state_copy: Callable[[RiskState], RiskState] | None = None,
    ) -> tuple[_Root | None, Committed | CashBudgetRejected]:
        parts = _decision_parts(base, unit, request, key, content, expected, state_copy=state_copy)
        _check_context(
            parts.binding, parts.records, parts.answer, parts.states, parts.prior, parts.ledger
        )
        return _decision_candidate(base, parts, state_copy=state_copy)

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
                self._root = candidate
        return applied if published else Stale(self._current(latest, book))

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
        states = _states(book, unit.state_updates, records)
        _trip_events(book.states, states, records)
        after = AdmissionStamp(expected.book, expected.revision + 1, records[-1].record_hash)
        # Distinct copies for the caller and the tap, made before the lock.
        returned = StateEventsCommitted(
            expected, after, _state_items(records), tuple(_state(state) for state in states)
        )
        tapped = None if self._audit_tap is None else _state_items(records)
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
                if tapped is not None:
                    self._tap_state_unit(tapped, expected.audit_head)  # a refusal aborts the swap
                self._root = candidate
        return returned if published else Stale(self._current(latest, expected.book))

    def _tap_state_unit(self, records: tuple[StateItem, ...], head: str) -> None:
        """Hand a state unit to the tap when the tap stands at ``head``; else AuditTapRefused."""
        tap = self._audit_tap
        if tap is None:
            return
        try:
            tapped_head = tap.head_hash()
        except Exception as exc:
            raise AuditTapRefused("the audit tap head is unreadable") from exc
        if tapped_head != head:
            raise AuditTapRefused("the audit tap does not stand at the store's head")
        try:
            self._write_tap(records)
        except AuditWriteError as exc:
            raise AuditTapRefused("the audit tap could not write the unit") from exc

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
                    self._root = candidate
            if swapped:
                return applied
        raise InvalidCommit("expiry lost every bounded publication race; nothing published")


class OwnedClockController:
    """Private-root clock producer, not runtime source or ENTRY composition.

    Obtain the fixed controller from the repository. There is no supported
    standalone construction, imported sample/history or source replacement API.
    """

    def __init__(self, repository: NativeRiskRepository, config: OwnedClockConfig) -> None:
        if not is_native_repository(repository) or hasattr(repository, "_clock_controller"):
            raise TypeError("the repository constructs its one fixed clock controller")
        configured = _copy_clock_config(config)
        self._repository = repository
        self._source = configured.source
        self._clock = configured.clock
        self._time_source = configured.time_source
        self._policy = _copy_clock_policy(configured.policy)
        self._prober = ClockOffsetEstimator(self._clock, _copy_clock_policy(self._policy))

    def capture(self) -> ClockSourceView:
        """Copy a past root capture outside the publication lock, without time reads."""
        owned = self._repository._capture_root().clock  # noqa: SLF001 - same-root controller
        return ClockSourceView(owned.source, owned.snapshot)

    def estimate(self) -> OffsetEstimate:
        """Project captured history using the existing mono-then-UTC read order."""
        owned = self._repository._capture_root().clock  # noqa: SLF001 - same-root controller
        mono_now = self._clock.monotonic_ns()
        utc_now = self._clock.now_utc_ns()
        return owned.snapshot.project(host_utc_ns=utc_now, monotonic_ns=mono_now).estimate

    async def probe_once(self) -> ClockProbeInstalled | ClockInstallStale:
        """Measure off-lock and install only against the actual whole predecessor."""
        repository = self._repository
        base = repository._capture_root()  # noqa: SLF001 - same-root controller
        sample = _copy_clock_sample(await self._prober.probe_once_async(self._time_source))
        retained = (*base.clock.snapshot.samples, sample)[-self._policy.sample_count :]
        owned = _OwnedClock(
            self._source,
            _new_clock_snapshot(policy=self._policy, samples=retained, invalidated=False),
        )
        candidate = _Root(
            base.head, base.books, base.receipts, base.contexts, base.records, owned, base.market
        )
        installed = ClockProbeInstalled(sample, ClockSourceView(owned.source, owned.snapshot))
        stale = ClockInstallStale(sample)
        with repository._publication:  # noqa: SLF001 - same-root controller
            if repository._root is base:  # noqa: SLF001 - same-root controller
                repository._root = candidate  # noqa: SLF001 - same-root controller
                published = True
            else:
                published = False
        return installed if published else stale

    def invalidate(self) -> ClockSourceView:
        """Publish invalidation over latest financial references; never drop control."""
        repository = self._repository
        owned = _OwnedClock(
            self._source,
            _new_clock_snapshot(policy=self._policy, samples=(), invalidated=True),
        )
        returned = ClockSourceView(owned.source, owned.snapshot)
        with repository._publication:  # noqa: SLF001 - same-root controller
            latest = repository._root  # noqa: SLF001 - same-root controller
            # The only new work here is a fixed-field native root shell. All
            # graph validation, copying and return construction happened above.
            repository._root = _Root(  # noqa: SLF001 - same-root controller
                latest.head,
                latest.books,
                latest.receipts,
                latest.contexts,
                latest.records,
                owned,
                latest.market,
            )
        return returned


def is_native_repository(value: object) -> TypeGuard[NativeRiskRepository]:
    if type(value) is MemoryRiskRepository:
        return True
    from trader.risk.durable_repository import DurableRiskRepository  # noqa: PLC0415 - exact native owner cycle
    from trader.risk.native_paper import NativePaperRiskRepository  # noqa: PLC0415 - exact original paper.db owner cycle

    return type(value) in (DurableRiskRepository, NativePaperRiskRepository)


def _owned_clock_callback_functions(values: tuple[object, ...]) -> tuple[FunctionType, ...]:
    """Definition metadata DATA only; it never registers a producer or publication."""
    functions: list[FunctionType] = []
    for original_value in values:
        value = original_value
        if type(value) is MethodType:
            value = value.__func__
        elif type(value) is staticmethod:
            value = value.__func__
        elif type(value) is classmethod:
            value = value.__func__
        if type(value) is FunctionType:
            functions.append(value)
        elif type(value) is property:
            functions.extend(
                fn for fn in (value.fget, value.fset, value.fdel) if type(fn) is FunctionType
            )
        else:
            for base in type.__getattribute__(type(value), "__mro__"):
                namespace = type.__getattribute__(base, "__dict__")
                functions.extend(
                    fn
                    for name in ("__call__", "__get__")
                    if type(fn := namespace.get(name)) is FunctionType
                )
    return tuple(functions)


def _capture_owned_clock_callbacks(value: object, names: tuple[str, ...]) -> tuple[Any, ...]:
    """Capture fixed injected callback lookup; ordinary mutable clock DATA stays free.

    This tuple has no issuance authority. Only a real original constructor/bind
    can retain it inside that producer's private weakly registered origin.
    """
    kind = type(value)
    mro = type.__getattribute__(kind, "__mro__")
    lookup = (*names, "__getattribute__", "__getattr__", "__dict__")
    roots = tuple(
        (base, tuple((name, name in scope, scope.get(name)) for name in lookup))
        for base in mro
        for scope in (type.__getattribute__(base, "__dict__"),)
    )
    descriptor = next(
        (
            entry
            for _base, entries in roots
            for name, present, entry in entries
            if name == "__dict__" and present
        ),
        None,
    )
    storage = None if descriptor is None else descriptor.__get__(value, kind)
    if storage is not None and (
        type(storage) is not dict or any(type(key) is not str for key in storage)
    ):
        raise InvalidCommit("owned Clock exact supplier storage required")
    own = tuple(
        (
            name,
            storage is not None and name in storage,
            None if storage is None else storage.get(name),
        )
        for name in names
    )
    slots = tuple(
        (name, entry, entry.__get__(value, kind))
        for _base, entries in roots
        for name, present, entry in entries
        if name in names and present and type(entry) is MemberDescriptorType
    )
    callbacks = tuple(original for _name, present, original in own if present) + tuple(
        original for _name, _slot, original in slots
    )
    declarations = tuple(
        entry for _base, entries in roots for _name, present, entry in entries if present
    )
    functions = _owned_clock_callback_functions((*callbacks, *declarations))
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    operands = tuple(
        (
            fn.__globals__,
            fn.__builtins__,
            name,
            name in fn.__globals__,
            fn.__globals__.get(name) if name in fn.__globals__ else fn.__builtins__.get(name),
        )
        for fn in functions
        for name in fn.__code__.co_names
    )
    modules = tuple(
        (
            module,
            type(module),
            vars(module),
            tuple(
                (name, name in vars(module), vars(module).get(name))
                for name in fn.__code__.co_names
            ),
        )
        for fn in functions
        for name in fn.__code__.co_names
        for module in (fn.__globals__.get(name),)
        if type(module) is ModuleType
    )
    return value, kind, mro, roots, descriptor, storage, own, slots, roles, operands, modules


def _require_owned_clock_callbacks(snapshot: tuple[Any, ...]) -> None:
    """Read callback metadata only; no getter is invoked before its definition fence."""
    value, kind, mro, roots, descriptor, storage, own, slots, roles, operands, modules = snapshot
    if (
        type(value) is not kind
        or type.__getattribute__(kind, "__mro__") is not mro
        or any(
            (name in scope) is not present or scope.get(name) is not original
            for base, entries in roots
            for scope in (type.__getattribute__(base, "__dict__"),)
            for name, present, original in entries
        )
        or any(
            fn.__code__ is not code
            or fn.__globals__ is not namespace
            or fn.__closure__ is not closure
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or any(
                cell.cell_contents is not original
                for cell, original in zip(closure or (), cells, strict=True)
            )
            for fn, code, namespace, closure, cells, defaults, keywords in roles
        )
        or any(
            (name in namespace) is not present
            or (
                namespace.get(name) is not original
                if present
                else builtin.get(name) is not original
            )
            for namespace, builtin, name, present, original in operands
        )
        or any(
            type(module) is not expected
            or vars(module) is not namespace
            or any(
                (name in namespace) is not present or namespace.get(name) is not original
                for name, present, original in entries
            )
            for module, expected, namespace, entries in modules
        )
    ):
        raise InvalidCommit("owned Clock original supplier callbacks required")
    if descriptor is not None and descriptor.__get__(value, kind) is not storage:
        raise InvalidCommit("owned Clock original supplier storage changed")
    if (
        (storage is not None and any(type(key) is not str for key in storage))
        or any(
            (storage is not None and name in storage) is not present
            or (storage is not None and storage.get(name) is not original)
            for name, present, original in own
        )
        or any(slot.__get__(value, kind) is not original for _name, slot, original in slots)
    ):
        raise InvalidCommit("owned Clock original supplier operation shadowed")


def _build_owned_clock_issued(values: tuple[Any, ...]) -> Callable[[object], tuple[Any, Any]]:
    (
        carrier,
        error,
        expected_fields,
        kind,
        method_type,
        raw_any,
        raw_dict,
        raw_get,
        raw_set,
        raw_str,
        raw_tuple,
        raw_type,
        raw_vars,
        raw_zip,
        records,
        prober_fields,
        _require_callbacks,
    ) = values

    def issued(controller: object) -> tuple[Any, Any]:
        if raw_type(controller) is not kind:
            raise error("owned Clock exact original controller required")
        storage = raw_get(controller, "__dict__")
        if (
            raw_type(storage) is not raw_dict
            or raw_any(raw_type(name) is not raw_str for name in storage)
            or raw_set(storage) != expected_fields
        ):
            raise error("owned Clock original controller storage changed")
        row = records.get(controller)
        origin = storage.get("_publication_origin")
        if (
            row is None
            or row[0]() is not origin
            or raw_type(origin) is not method_type
            or (origin.__func__ is not carrier)
        ):
            raise error("owned Clock original controller issuance required")
        captured = origin.__self__
        if (
            raw_type(captured) is not raw_tuple
            or raw_any(
                (
                    storage.get(name) is not value
                    for name, value in raw_zip(
                        ("_repository", "_source", "_clock", "_time_source", "_policy", "_prober"),
                        captured[:6],
                        strict=True,
                    )
                )
            )
            or raw_type(captured[0]) is not captured[8]
            or (raw_vars(captured[8]).get("__dict__") is not captured[9])
            or (captured[9].__get__(captured[0], captured[8]) is not captured[7])
            or (captured[7].get("_publication") is not captured[6])
            or (raw_get(captured[5], "__dict__") is not captured[10])
            or raw_any(raw_type(name) is not raw_str for name in captured[10])
            or (raw_set(captured[10]) != prober_fields)
            or (captured[10].get("_clock") is not captured[2])
            or (captured[10].get("_policy") is not captured[11])
        ):
            raise error("owned Clock original producer collaborators changed")
        _require_callbacks(captured[12])
        _require_callbacks(captured[13])
        return (captured, row)

    return issued


def _build_owned_clock_capture(values: tuple[Any, ...]) -> Callable[[object], _Root]:
    error, issued, raw_get, raw_type, records, root_type = values

    def capture(controller: object) -> _Root:
        captured, _row = issued(controller)
        with captured[6]:
            base: _Root = captured[7]["_root"]
            row = records.get(controller)
            if (
                raw_type(base) is not root_type
                or row is None
                or row[0]() is not raw_get(controller, "_publication_origin")
                or (row[1] is not base.clock)
            ):
                raise error("owned Clock genuine current producer publication required")
            return base

    return capture


def _build_owned_clock_require(values: tuple[Any, ...]) -> Callable[[object, object, object], bool]:
    error, issued, originals, originals_code, owned_type, raw_type, records, root_type, scope = (
        values
    )

    def require(controller: object, repository: object, owned: object) -> bool:
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        captured, _row = issued(controller)
        if captured[0] is not repository or raw_type(owned) is not owned_type:
            raise error("owned Clock exact original publication required")
        with captured[6]:
            current = captured[7]["_root"]
            row = records.get(controller)
            if raw_type(current) is not root_type or row is None:
                raise error("owned Clock exact original root required")
            return row[1] is owned and current.clock is owned

    return require


def _build_owned_clock_constructor(
    values: tuple[Any, ...],
) -> Callable[[OwnedClockController, NativeRiskRepository, OwnedClockConfig], None]:
    (
        _copy_config,
        _copy_policy,
        _estimator,
        _native,
        carrier,
        error,
        kind,
        method_type,
        originals,
        originals_code,
        owned_type,
        raw_hasattr,
        raw_type,
        raw_vars,
        records,
        root_type,
        scope,
        raw_setattr,
        type_error,
        weak_ref,
        raw_get,
        _capture_callbacks,
    ) = values

    def construct(
        self: OwnedClockController, repository: NativeRiskRepository, config: OwnedClockConfig
    ) -> None:
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        if raw_type(self) is not kind or self in records:
            raise type_error("the repository constructs its one fixed clock controller")
        if not _native(repository) or raw_hasattr(repository, "_clock_controller"):
            raise type_error("the repository constructs its one fixed clock controller")
        configured = _copy_config(config)
        self._repository = repository
        self._source = configured.source
        self._clock = configured.clock
        self._time_source = configured.time_source
        self._policy = _copy_policy(configured.policy)
        self._prober = _estimator(self._clock, _copy_policy(self._policy))
        repository_type = raw_type(repository)
        descriptor = raw_vars(repository_type)["__dict__"]
        repository_storage = descriptor.__get__(repository, repository_type)
        prober_storage = raw_get(self._prober, "__dict__")
        origin = method_type(
            carrier,
            (
                repository,
                self._source,
                self._clock,
                self._time_source,
                self._policy,
                self._prober,
                repository_storage["_publication"],
                repository_storage,
                repository_type,
                descriptor,
                prober_storage,
                prober_storage["_policy"],
                _capture_callbacks(self._clock, ("monotonic_ns", "now_utc_ns", "now_utc")),
                _capture_callbacks(self._time_source, ("server_time_ms",)),
            ),
        )
        raw_setattr(self, "_publication_origin", origin)
        with repository_storage["_publication"]:
            initial = repository_storage["_root"]
            if raw_type(initial) is not root_type or raw_type(initial.clock) is not owned_type:
                raise error("owned Clock exact original initial root required")
            records[self] = (weak_ref(origin), initial.clock)

    return construct


def _build_owned_clock_probe_once(
    values: tuple[Any, ...],
) -> Callable[[OwnedClockController], Awaitable[ClockProbeInstalled | ClockInstallStale]]:
    _installed: type[ClockProbeInstalled]
    _stale: type[ClockInstallStale]
    (
        _copy_sample,
        _installed,
        _owned,
        _root,
        _snapshot,
        _stale,
        _view,
        capture,
        error,
        issued,
        originals,
        originals_code,
        records,
        scope,
        _probe_start,
        _probe_finish,
    ) = values

    async def probe_once(self: OwnedClockController) -> ClockProbeInstalled | ClockInstallStale:
        """Measure off-lock and install only against the actual whole predecessor."""
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        captured, _row = issued(self)
        base = capture(self)
        probe_start = _probe_start(captured[5])
        server_time_ms = await captured[3].server_time_ms()
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        issued(self)
        measured = _probe_finish(captured[5], probe_start, server_time_ms)
        sample = _copy_sample(measured)
        retained = (*base.clock.snapshot.samples, sample)[-captured[4].sample_count :]
        owned = _owned(
            captured[1], _snapshot(policy=captured[4], samples=retained, invalidated=False)
        )
        candidate = _root(
            base.head, base.books, base.receipts, base.contexts, base.records, owned, base.market
        )
        installed = _installed(sample, _view(owned.source, owned.snapshot))
        stale = _stale(sample)
        with captured[6]:
            if captured[7]["_root"] is base:
                issued(self)
                captured[7]["_root"] = candidate
                records[self] = (_row[0], owned)
                published = True
            else:
                published = False
        return installed if published else stale

    return probe_once


def _build_owned_clock_invalidate(
    values: tuple[Any, ...],
) -> Callable[[OwnedClockController], ClockSourceView]:
    _view: type[ClockSourceView]
    (
        _owned,
        _root,
        _snapshot,
        _view,
        error,
        issued,
        originals,
        originals_code,
        raw_type,
        records,
        root_type,
        scope,
    ) = values

    def invalidate(self: OwnedClockController) -> ClockSourceView:
        """Publish invalidation over latest financial references; never drop control."""
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        captured, _row = issued(self)
        owned = _owned(captured[1], _snapshot(policy=captured[4], samples=(), invalidated=True))
        returned = _view(owned.source, owned.snapshot)
        with captured[6]:
            latest = captured[7]["_root"]
            row = records.get(self)
            if raw_type(latest) is not root_type or row is None or row[1] is not latest.clock:
                raise error("owned Clock genuine current producer publication required")
            captured[7]["_root"] = _root(
                latest.head,
                latest.books,
                latest.receipts,
                latest.contexts,
                latest.records,
                owned,
                latest.market,
            )
            records[self] = (_row[0], owned)
        return returned

    return invalidate


def _build_owned_clock_controller_check(
    values: tuple[Any, ...],
) -> Callable[[object, object], None]:
    error, issued, originals, originals_code, scope = values

    def require_controller(controller: object, repository: object) -> None:
        if originals.__code__ is not originals_code or originals.__globals__ is not scope:
            raise error("owned Clock original provenance checker changed")
        originals()
        captured, _row = issued(controller)
        if captured[0] is not repository:
            raise error("owned Clock original controller owner required")

    return require_controller


def _complete_owned_clock_publications(
    _builders: tuple[Callable[[tuple[Any, ...]], Any], ...] = (
        _build_owned_clock_issued,
        _build_owned_clock_capture,
        _build_owned_clock_require,
        _build_owned_clock_constructor,
        _build_owned_clock_probe_once,
        _build_owned_clock_invalidate,
        _build_owned_clock_controller_check,
    ),
) -> tuple[Callable[[object, object, object], bool], Callable[[object, object], None]]:
    require_controller: Callable[[object, object], None]
    require: Callable[[object, object, object], bool]
    raw_setattr = setattr
    "Close the original producers over private weak publication provenance."
    scope = globals()
    modules, sys_scope = (sys.modules, vars(sys))
    module, module_type = (modules[__name__], type(sys))
    clock_module, clock_scope = (
        modules["trader_domain.clock"],
        ClockOffsetEstimator.__init__.__globals__,
    )
    kind, raw_type, raw_vars, raw_get = (OwnedClockController, type, vars, object.__getattribute__)
    (
        (raw_any, raw_dict, raw_tuple, raw_zip),
        (raw_len, raw_hasattr, type_error),
        (raw_set, raw_str, function_type),
        (method_type, weak_ref),
        error,
    ) = (
        (any, dict, tuple, zip),
        (len, hasattr, TypeError),
        (frozenset, str, FunctionType),
        (MethodType, ref),
        InvalidCommit,
    )
    root_type, owned_type = (_Root, _OwnedClock)
    _owned, _root = (_OwnedClock, _Root)
    _capture_callbacks, _require_callbacks = (
        _capture_owned_clock_callbacks,
        _require_owned_clock_callbacks,
    )
    _copy_config, _copy_policy = (_copy_clock_config, _copy_clock_policy)
    _copy_sample, _snapshot = (_copy_clock_sample, _new_clock_snapshot)
    _estimator, _view, _probe_start, _probe_finish = (
        ClockOffsetEstimator,
        ClockSourceView,
        vars(ClockOffsetEstimator)["_probe_start"],
        vars(ClockOffsetEstimator)["_probe_finish"],
    )
    _installed, _stale, _native = (ClockProbeInstalled, ClockInstallStale, is_native_repository)
    records: WeakKeyDictionary[Any, tuple[ref[MethodType], _OwnedClock]] = WeakKeyDictionary()
    prober_fields = raw_set(("_clock", "_policy", "_samples", "_invalidated"))
    expected_fields = raw_set(
        (
            "_repository",
            "_source",
            "_clock",
            "_time_source",
            "_policy",
            "_prober",
            "_publication_origin",
        )
    )

    def carrier(_originals: object) -> None:
        raise error("owned Clock publication origin is not a callable operation")

    def originals() -> None:
        if (
            scope.get("_require_owned_clock_controller") is not require_controller
            or modules.get("trader_domain.clock") is not clock_module
            or raw_type(clock_module) is not module_type
            or (raw_vars(clock_module) is not clock_scope)
            or (raw_type(module) is not module_type)
            or (sys_scope.get("modules") is not modules)
            or (modules.get("trader.risk.memory_store") is not module)
            or (raw_vars(module) is not scope)
            or (scope.get("OwnedClockController") is not kind)
            or (scope.get("_require_owned_clock_publication") is not require)
            or raw_any((scope.get(name) is not value for name, value in aliases))
            or raw_any(
                (
                    raw_len(raw_vars(owner)) != raw_len(layout)
                    or raw_any((raw_vars(owner).get(name) is not value for name, value in layout))
                    or owner.__mro__ is not mro
                    for owner, layout, mro in classes
                )
            )
            or raw_any(
                (
                    fn.__code__ is not code
                    or fn.__globals__ is not namespace
                    or fn.__closure__ is not closure
                    or (fn.__defaults__ is not defaults)
                    or (fn.__kwdefaults__ is not keywords)
                    or raw_any(
                        (
                            cell.cell_contents is not value
                            for cell, value in raw_zip(closure or (), cells, strict=True)
                        )
                    )
                    for fn, code, namespace, closure, cells, defaults, keywords in functions
                )
            )
            or raw_any(
                (
                    (name in namespace) is not present
                    or (
                        namespace.get(name) is not value
                        if present
                        else builtin.get(name) is not value
                    )
                    for namespace, builtin, name, present, value in operands
                )
            )
        ):
            raise error("owned Clock original publication definitions required")

    originals_code = originals.__code__
    issued = _builders[0](
        (
            carrier,
            error,
            expected_fields,
            kind,
            method_type,
            raw_any,
            raw_dict,
            raw_get,
            raw_set,
            raw_str,
            raw_tuple,
            raw_type,
            raw_vars,
            raw_zip,
            records,
            prober_fields,
            _require_callbacks,
        )
    )
    capture = _builders[1]((error, issued, raw_get, raw_type, records, root_type))
    require = _builders[2](
        (error, issued, originals, originals_code, owned_type, raw_type, records, root_type, scope)
    )
    require_controller = _builders[6]((error, issued, originals, originals_code, scope))
    construct = _builders[3](
        (
            _copy_config,
            _copy_policy,
            _estimator,
            _native,
            carrier,
            error,
            kind,
            method_type,
            originals,
            originals_code,
            owned_type,
            raw_hasattr,
            raw_type,
            raw_vars,
            records,
            root_type,
            scope,
            raw_setattr,
            type_error,
            weak_ref,
            raw_get,
            _capture_callbacks,
        )
    )
    probe_once = _builders[4](
        (
            _copy_sample,
            _installed,
            _owned,
            _root,
            _snapshot,
            _stale,
            _view,
            capture,
            error,
            issued,
            originals,
            originals_code,
            records,
            scope,
            _probe_start,
            _probe_finish,
        )
    )
    invalidate = _builders[5](
        (
            _owned,
            _root,
            _snapshot,
            _view,
            error,
            issued,
            originals,
            originals_code,
            raw_type,
            records,
            root_type,
            scope,
        )
    )
    for name, fn in (
        ("__init__", construct),
        ("probe_once", probe_once),
        ("invalidate", invalidate),
    ):
        fn.__name__, fn.__qualname__ = (name, "OwnedClockController." + name)
        setattr(kind, name, fn)
    dependencies = (
        _copy_config,
        _copy_policy,
        _copy_sample,
        _snapshot,
        _native,
        clock_scope["_offset_allowance_ns"],
        _capture_owned_clock_callbacks,
        _require_owned_clock_callbacks,
        _owned_clock_callback_functions,
    )
    inspected = (
        kind,
        root_type,
        owned_type,
        OwnedClockConfig,
        ClockOffsetSnapshot,
        ClockSourceView,
        ClockProbeInstalled,
        ClockInstallStale,
        ClockOffsetEstimator,
        clock_scope["_ProbeStart"],
        clock_scope["OffsetSample"],
        clock_scope["ClockOffsetPolicy"],
        clock_scope["SampleRejectedError"],
        clock_scope["OffsetReason"],
    )
    for owner in inspected:
        vars(copyreg)["_slotnames"](owner)
    classes = raw_tuple(
        (owner, raw_tuple(raw_vars(owner).items()), owner.__mro__) for owner in inspected
    )
    functions: list[Any] = []
    operations: list[Any] = [
        require_controller,
        carrier,
        construct,
        probe_once,
        invalidate,
        issued,
        capture,
        require,
        originals,
        *dependencies,
    ]
    for owner in inspected:
        for value in raw_vars(owner).values():
            if raw_type(value) is function_type:
                operations.append(value)
            elif raw_type(value) in (staticmethod, classmethod):
                operations.append(value.__func__)
            elif raw_type(value) is property:
                operations.extend(
                    fn for fn in (value.fget, value.fset, value.fdel) if fn is not None
                )
    operands = raw_tuple(
        (
            fn.__globals__,
            fn.__builtins__,
            name,
            name in fn.__globals__,
            fn.__globals__.get(name) if name in fn.__globals__ else fn.__builtins__.get(name),
        )
        for fn in operations
        for name in fn.__code__.co_names
    )
    aliases = raw_tuple(
        (name, scope[name])
        for name in (
            "_Root",
            "_OwnedClock",
            "OwnedClockConfig",
            "ClockOffsetSnapshot",
            "ClockSourceView",
            "ClockProbeInstalled",
            "ClockInstallStale",
            "ClockOffsetEstimator",
            "_copy_clock_config",
            "_copy_clock_policy",
            "_copy_clock_sample",
            "_new_clock_snapshot",
            "is_native_repository",
            "InvalidCommit",
            "_capture_owned_clock_callbacks",
            "_require_owned_clock_callbacks",
            "_owned_clock_callback_functions",
        )
    )
    functions.extend(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            raw_tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in operations
    )
    return (require, require_controller)


_require_owned_clock_publication, _require_owned_clock_controller = (
    _complete_owned_clock_publications()
)
del _complete_owned_clock_publications
del (
    _build_owned_clock_issued,
    _build_owned_clock_capture,
    _build_owned_clock_require,
    _build_owned_clock_constructor,
    _build_owned_clock_probe_once,
    _build_owned_clock_invalidate,
    _build_owned_clock_controller_check,
)
