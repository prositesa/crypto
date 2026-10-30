"""Pure normal-order machine, P5 table 5.1 O1-O19 and AMENDMENT4.

Only a future OMS applies these immutable state/effect values. This module reads
no clock, opens no store or connection, submits nothing and makes no transaction
true. Local evidence reports the named committed journal step; adapters/queries
supply existing E1 facts. Neither native status nor a success-shaped body alone
is a dispatch authority. Algo/intent/trade machines and runtime consumers are
separate E2/E11 work, with no placeholder implementation here.

Exchange milliseconds order facts about the SAME order. Receiver monotonic
nanoseconds bound provisional verification and acceptance; the domains are never
compared or substituted. Missing native quantities/times stay missing. Family
is carried from the bound original instrument, never inferred from its symbol.
"""

from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from enum import Enum, StrEnum
from typing import Final

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    AlgoStatus,
    OrderStatus,
    PositionDirection,
    Side,
)
from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchKey, DispatchPurpose, Ownership
from trader_domain.guard_wire import GateEffect, GateOrigin
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect as RiskIntentEffect
from trader_domain.risk_intent import OrderKind, RiskBook, TimeInForce
from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    ApprovedProtectionIntent,
    GateReport,
    LimitUse,
    RiskVerdict,
    StopPlan,
    VerdictDecision,
)
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import (
    AckSemantics,
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    Tif,
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey, require_binance_segment

NS_PER_SECOND: Final = 1_000_000_000
_ARITHMETIC: Final = Context(prec=2 * (DECIMAL_MAX_DIGITS + DECIMAL_MAX_EXPONENT) + 10)
_NOT_FOUND: Final = -2013
_CANCEL_UNKNOWN: Final = frozenset({-2011, -2013})
_CLOCK_REFUSED: Final = -1021
_ENTRY_ROLES: Final = frozenset({"ent", "add", "rpl", "man"})
_BOOK_LETTER: Final = {
    RiskBook.LIVE: "L",
    RiskBook.PAPER: "P",
    RiskBook.SIMULATION: "S",
    RiskBook.BACKTEST: "B",
}


class OrderState(StrEnum):
    CREATED = "CREATED"
    SENT = "SENT"
    ACKED = "ACKED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    ABSENT = "ABSENT"
    ACCEPTED_PENDING = "ACCEPTED_PENDING"


TERMINAL: Final = frozenset(
    {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
        OrderState.ABSENT,
    }
)


class EvidenceSource(StrEnum):
    REST = "R"
    STREAM = "S"
    QUERY = "Q"
    LOCAL = "L"
    TIMER = "T"


_PRIORITY: Final = {EvidenceSource.STREAM: 0, EvidenceSource.REST: 1, EvidenceSource.QUERY: 2}


class LocalAction(StrEnum):
    TX1_COMMITTED = "TX1_COMMITTED"
    NOT_SENT = "NOT_SENT"
    TX2_COMMITTED = "TX2_COMMITTED"
    CANCEL_SENT = "CANCEL_SENT"
    RESTART_NO_TX2 = "RESTART_NO_TX2"
    RESTART_UNRESOLVED = "RESTART_UNRESOLVED"


class PendingOp(StrEnum):
    NONE = "NONE"
    CANCEL = "CANCEL"


class EffectKind(StrEnum):
    HOLD_SYMBOL_LOCK = "HOLD_SYMBOL_LOCK"
    RELEASE_RESERVATION = "RELEASE_RESERVATION"
    RELEASE_UNFILLED = "RELEASE_UNFILLED"
    KEEP_RESERVATION = "KEEP_RESERVATION"
    FREEZE_ENTRY = "FREEZE_ENTRY"
    PROTECT_FILL = "PROTECT_FILL"
    VERIFY_ORDER = "VERIFY_ORDER"
    TWO_STABLE_READS = "TWO_STABLE_READS"
    ADOPT = "ADOPT"
    INCIDENT = "INCIDENT"
    INTENT_FAILED = "INTENT_FAILED"
    QUARANTINE_ENTRY = "QUARANTINE_ENTRY"
    CLOCK_RESYNC = "CLOCK_RESYNC"
    CHECK_EXCESS = "CHECK_EXCESS"


@dataclass(frozen=True, slots=True)
class OrderEffect:
    kind: EffectKind
    quantity: Decimal | None = None


def _uint(value: object) -> bool:
    return type(value) is int and value >= 0


def _decimal(value: object) -> bool:
    return type(value) is Decimal and value.is_finite() and value >= 0


def _difference(left: Decimal, right: Decimal) -> Decimal:
    with localcontext(_ARITHMETIC):
        return left - right


def _time(value: object) -> None:
    if not _uint(value):
        raise ValueError("E2_INVALID_TIME")


def _position(value: VenuePosition) -> VenuePosition:
    if type(value) is not VenuePosition:
        raise ValueError("E2_INVALID_POSITION")
    return VenuePosition.model_validate(value, strict=True)


@dataclass(frozen=True, slots=True)
class OrderRecord:
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    quantity: Decimal
    settle_window_ns: int
    fills_cursor: str | None
    pre_dispatch_position: VenuePosition | None
    state: OrderState | None = None
    cumulative_quantity: Decimal = Decimal(0)
    order_id: str | None = None
    pending_op: PendingOp = PendingOp.NONE
    sent_mono_ns: int | None = None
    sent_exchange_ms: int | None = None
    acceptance_horizon_mono_ns: int | None = None
    last_source: EvidenceSource | None = None
    last_exchange_ms: int | None = None
    last_observed_mono_ns: int | None = None
    verification_due_mono_ns: int | None = None
    expiry_reason_raw: str | None = None

    def __post_init__(self) -> None:
        if (
            type(self.scope) is not VenueScope
            or type(self.key) is not InstrumentKey
            or type(self.family) is not ContractFamily
            or self.key.segment is not self.scope.segment
            or type(self.client_id) is not str
            or OWN_CLIENT_ID_RE.fullmatch(self.client_id) is None
            or self.client_id[3] != _BOOK_LETTER[self.scope.book]
            or not _decimal(self.quantity)
            or self.quantity <= 0
            or not _decimal(self.cumulative_quantity)
            or not _uint(self.settle_window_ns)
            or (self.state is not None and type(self.state) is not OrderState)
            or type(self.pending_op) is not PendingOp
        ):
            raise ValueError("E2_INVALID_ORDER")
        object.__setattr__(self, "scope", VenueScope.model_validate(self.scope, strict=True))
        object.__setattr__(self, "key", InstrumentKey(self.key.segment, self.key.symbol))
        for value in (
            self.sent_mono_ns,
            self.sent_exchange_ms,
            self.acceptance_horizon_mono_ns,
            self.last_exchange_ms,
            self.last_observed_mono_ns,
            self.verification_due_mono_ns,
        ):
            if value is not None:
                _time(value)
        if (
            (self.state is OrderState.ACKED and self.cumulative_quantity != 0)
            or (self.state is OrderState.FILLED and self.cumulative_quantity != self.quantity)
            or (
                self.state is OrderState.PARTIALLY_FILLED
                and not 0 < self.cumulative_quantity < self.quantity
            )
        ):
            raise ValueError("E2_INCONSISTENT_STATE")
        if self.last_source is not None and type(self.last_source) is not EvidenceSource:
            raise ValueError("E2_INVALID_SOURCE")
        for label in (self.order_id, self.fills_cursor, self.expiry_reason_raw):
            if label is not None and (type(label) is not str or not label or "\x00" in label):
                raise ValueError("E2_INVALID_ORDER_TEXT")
        if self.pre_dispatch_position is not None:
            position = _position(self.pre_dispatch_position)
            if (position.scope, position.key, position.family) != (
                self.scope,
                self.key,
                self.family,
            ):
                raise ValueError("E2_SCOPE_MISMATCH")
            object.__setattr__(self, "pre_dispatch_position", position)
        if self.state in {None, OrderState.CREATED} and (
            self.sent_mono_ns is not None
            or self.sent_exchange_ms is not None
            or self.acceptance_horizon_mono_ns is not None
            or self.cumulative_quantity != 0
        ):
            raise ValueError("E2_PRE_SEND_FACTS")
        if self.acceptance_horizon_mono_ns is not None and (
            self.sent_mono_ns is None or self.acceptance_horizon_mono_ns < self.sent_mono_ns
        ):
            raise ValueError("E2_INVALID_HORIZON")


@dataclass(frozen=True, slots=True)
class LocalEvidence:
    action: LocalAction
    observed_mono_ns: int
    sent_exchange_ms: int | None = None
    acceptance_horizon_mono_ns: int | None = None


@dataclass(frozen=True, slots=True)
class OrderEvidence:
    source: EvidenceSource
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[VenueOrder] | None = None
    event: OrderEvent | None = None
    ack_semantics: AckSemantics | None = None


@dataclass(frozen=True, slots=True)
class ReadObservation[T]:
    """One scoped completed read; provenance is supplied by the future collector."""

    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[T]


@dataclass(frozen=True, slots=True)
class AbsenceFacts:
    not_found_first: ReadObservation[VenueOrder]
    not_found_second: ReadObservation[VenueOrder]
    open_orders: ReadObservation[tuple[VenueOrder, ...]]
    all_orders: ReadObservation[tuple[VenueOrder, ...]]
    trades: ReadObservation[tuple[VenueFill, ...]]
    position: ReadObservation[VenuePosition]
    all_orders_since_exchange_ms: int | None
    fills_cursor: str | None
    observed_mono_ns: int


@dataclass(frozen=True, slots=True)
class TimerEvidence:
    observed_mono_ns: int


Evidence = LocalEvidence | OrderEvidence | AbsenceFacts | TimerEvidence


def _effect(*kinds: EffectKind) -> tuple[OrderEffect, ...]:
    return tuple(OrderEffect(kind) for kind in kinds)


def _watermark(order: OrderRecord, observed_mono_ns: int) -> int:
    previous = order.last_observed_mono_ns
    return observed_mono_ns if previous is None else max(previous, observed_mono_ns)


def _uncertain(
    order: OrderRecord,
    *,
    quantity: Decimal | None = None,
    observed_mono_ns: int | None = None,
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    cumulative = order.cumulative_quantity if quantity is None else quantity
    watermark = (
        order.last_observed_mono_ns
        if observed_mono_ns is None
        else _watermark(order, observed_mono_ns)
    )
    return replace(
        order,
        state=OrderState.UNKNOWN,
        cumulative_quantity=cumulative,
        last_observed_mono_ns=watermark,
    ), _effect(EffectKind.FREEZE_ENTRY, EffectKind.KEEP_RESERVATION, EffectKind.VERIFY_ORDER)


def _local(
    order: OrderRecord, evidence: LocalEvidence
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    _time(evidence.observed_mono_ns)
    if type(evidence.action) is not LocalAction:
        raise ValueError("E2_INVALID_LOCAL_ACTION")
    action = evidence.action
    if action is LocalAction.TX1_COMMITTED and order.state is None:
        return replace(order, state=OrderState.CREATED), _effect(EffectKind.HOLD_SYMBOL_LOCK)
    if (
        action in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
        and order.state is OrderState.CREATED
    ):
        return replace(order, state=OrderState.REJECTED), _effect(
            EffectKind.INTENT_FAILED, EffectKind.RELEASE_RESERVATION
        )
    if action is LocalAction.TX2_COMMITTED and order.state is OrderState.CREATED:
        if evidence.sent_exchange_ms is None or evidence.acceptance_horizon_mono_ns is None:
            raise ValueError("E2_MISSING_DISPATCH_TIMING")
        _time(evidence.sent_exchange_ms)
        _time(evidence.acceptance_horizon_mono_ns)
        return replace(
            order,
            state=OrderState.SENT,
            sent_mono_ns=evidence.observed_mono_ns,
            sent_exchange_ms=evidence.sent_exchange_ms,
            acceptance_horizon_mono_ns=evidence.acceptance_horizon_mono_ns,
        ), ()
    if action is LocalAction.CANCEL_SENT and order.state in {
        OrderState.ACKED,
        OrderState.PARTIALLY_FILLED,
    }:
        return replace(order, pending_op=PendingOp.CANCEL), ()
    if action is LocalAction.RESTART_UNRESOLVED and order.state in {
        OrderState.SENT,
        OrderState.ACCEPTED_PENDING,
        OrderState.ACKED,
        OrderState.PARTIALLY_FILLED,
        OrderState.UNKNOWN,
    }:
        return _uncertain(order)
    raise ValueError("E2_ILLEGAL_LOCAL_TRANSITION")


def _scope[T](order: OrderRecord, evidence: OrderEvidence | ReadObservation[T]) -> None:
    if (
        type(evidence.scope) is not VenueScope
        or type(evidence.key) is not InstrumentKey
        or type(evidence.family) is not ContractFamily
        or type(evidence.client_id) is not str
    ):
        raise ValueError("E2_SCOPE_MISMATCH")
    if (evidence.scope, evidence.key, evidence.family, evidence.client_id) != (
        order.scope,
        order.key,
        order.family,
        order.client_id,
    ):
        raise ValueError("E2_SCOPE_MISMATCH")
    _time(evidence.observed_mono_ns)


def _result[T](value: VenueResult[T]) -> VenueResult[T]:
    if type(value) is not VenueResult:
        raise ValueError("E2_INVALID_RESULT")
    return VenueResult(value.outcome, value.snapshot, native_code=value.native_code)


def _order_snapshot(order: OrderRecord, snapshot: VenueOrder) -> VenueOrder:
    if type(snapshot) is not VenueOrder:
        raise ValueError("E2_INVALID_SNAPSHOT")
    snapshot = VenueOrder.model_validate(snapshot, strict=True)
    if (snapshot.scope, snapshot.key, snapshot.family) != (order.scope, order.key, order.family):
        raise ValueError("E2_SCOPE_MISMATCH")
    if snapshot.client_id is not None and snapshot.client_id != order.client_id:
        raise ValueError("E2_ORDER_IDENTITY_MISMATCH")
    if order.order_id is not None and snapshot.order_id != order.order_id:
        raise ValueError("E2_ORDER_IDENTITY_MISMATCH")
    if snapshot.client_id is None and order.order_id != snapshot.order_id:
        raise ValueError("E2_UNBOUND_ORDER")
    if snapshot.quantity != order.quantity:
        raise ValueError("E2_QUANTITY_MISMATCH")
    return snapshot


@dataclass(frozen=True, slots=True)
class _Native:
    status: OrderStatus
    quantity: Decimal | None
    order_id: str
    exchange_ms: int | None
    expiry_reason: str | None


def _native(order: OrderRecord, evidence: OrderEvidence) -> _Native | None:
    if evidence.source is EvidenceSource.STREAM:
        if type(evidence.event) is not OrderEvent or evidence.result is not None:
            raise ValueError("E2_INVALID_STREAM_EVIDENCE")
        event = OrderEvent.model_validate(evidence.event, strict=True)
        if event.stamp.received_mono_ns != evidence.observed_mono_ns:
            raise ValueError("E2_RECEIVER_TIME_MISMATCH")
        if (event.stamp.scope, event.key) != (order.scope, order.key):
            raise ValueError("E2_SCOPE_MISMATCH")
        if event.client_id is not None and event.client_id != order.client_id:
            raise ValueError("E2_ORDER_IDENTITY_MISMATCH")
        if order.order_id is not None and event.order_id != order.order_id:
            raise ValueError("E2_ORDER_IDENTITY_MISMATCH")
        if event.client_id is None and event.order_id != order.order_id:
            raise ValueError("E2_UNBOUND_ORDER")
        if event.original_quantity is not None and event.original_quantity != order.quantity:
            raise ValueError("E2_QUANTITY_MISMATCH")
        return _Native(
            event.status,
            event.cumulative_quantity,
            event.order_id,
            event.order_trade_time_ms,
            event.expiry_reason_raw,
        )
    if evidence.event is not None or evidence.result is None:
        raise ValueError("E2_INVALID_READ_EVIDENCE")
    result = _result(evidence.result)
    if result.snapshot is None:
        return None
    snapshot = _order_snapshot(order, result.snapshot)
    return _Native(
        snapshot.status,
        snapshot.executed_quantity,
        snapshot.order_id,
        snapshot.update_time_ms,
        None,
    )


_STATE_OF: Final = {
    OrderStatus.NEW: OrderState.ACKED,
    OrderStatus.PARTIALLY_FILLED: OrderState.PARTIALLY_FILLED,
    OrderStatus.FILLED: OrderState.FILLED,
    OrderStatus.CANCELED: OrderState.CANCELED,
    OrderStatus.EXPIRED: OrderState.EXPIRED,
    OrderStatus.EXPIRED_IN_MATCH: OrderState.EXPIRED,
    OrderStatus.REJECTED: OrderState.REJECTED,
    OrderStatus.UNKNOWN: OrderState.UNKNOWN,
}


def _candidate(order: OrderRecord, native: _Native) -> OrderState:
    candidate = _STATE_OF[native.status]
    quantity = native.quantity
    if (quantity is not None and quantity > order.quantity) or (
        candidate in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}
        and order.cumulative_quantity >= order.quantity
        and quantity != order.quantity
    ):
        return OrderState.UNKNOWN
    if candidate is OrderState.FILLED:
        return candidate if quantity == order.quantity else OrderState.UNKNOWN
    if candidate in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}:
        if quantity is not None and quantity == order.quantity:
            return OrderState.FILLED
        if (quantity is not None and quantity > 0) or order.cumulative_quantity > 0:
            return OrderState.PARTIALLY_FILLED
        if candidate is OrderState.PARTIALLY_FILLED:
            return OrderState.UNKNOWN
    return candidate


def _fills(order: OrderRecord, native: _Native) -> tuple[Decimal, tuple[OrderEffect, ...]]:
    quantity = order.cumulative_quantity
    if native.quantity is not None and native.quantity > quantity:
        return native.quantity, (
            OrderEffect(EffectKind.PROTECT_FILL, _difference(native.quantity, quantity)),
        )
    return quantity, ()


def _older(order: OrderRecord, evidence: OrderEvidence, native: _Native) -> bool:
    previous, incoming = order.last_exchange_ms, native.exchange_ms
    if previous is not None and incoming is not None:
        if incoming != previous:
            return incoming < previous
        if order.last_source in _PRIORITY:
            return _PRIORITY[evidence.source] < _PRIORITY[order.last_source]
    return False


def _conflict(order: OrderRecord, candidate: OrderState, native: _Native) -> bool:
    return (native.quantity is not None and native.quantity < order.cumulative_quantity) or (
        order.state is OrderState.PARTIALLY_FILLED and candidate is OrderState.ACKED
    )


def _remember(
    order: OrderRecord,
    evidence: OrderEvidence,
    native: _Native,
    candidate: OrderState,
    quantity: Decimal,
) -> OrderRecord:
    source, exchange_ms = order.last_source, order.last_exchange_ms
    if native.exchange_ms is not None:
        source, exchange_ms = evidence.source, native.exchange_ms
    elif exchange_ms is None and (
        source not in _PRIORITY or _PRIORITY[evidence.source] >= _PRIORITY[source]
    ):
        source = evidence.source
    due = order.verification_due_mono_ns
    if evidence.source is EvidenceSource.STREAM:
        if due is None:
            due = evidence.observed_mono_ns + order.settle_window_ns
    else:
        due = None
    return replace(
        order,
        state=candidate,
        cumulative_quantity=quantity,
        order_id=native.order_id,
        last_source=source,
        last_exchange_ms=exchange_ms,
        last_observed_mono_ns=_watermark(order, evidence.observed_mono_ns),
        verification_due_mono_ns=due,
        expiry_reason_raw=native.expiry_reason or order.expiry_reason_raw,
        pending_op=PendingOp.NONE if candidate in TERMINAL else order.pending_op,
    )


def _terminal_step(
    order: OrderRecord,
    quantity: Decimal,
    evidence: OrderEvidence,
    native: _Native,
    candidate: OrderState,
    effects: tuple[OrderEffect, ...],
) -> tuple[OrderRecord, tuple[OrderEffect, ...]] | None:
    if order.state not in TERMINAL:
        return None
    if order.state is not OrderState.ABSENT:
        conflict = candidate is not order.state or quantity != order.cumulative_quantity
        return replace(
            order,
            cumulative_quantity=quantity,
            last_observed_mono_ns=_watermark(order, evidence.observed_mono_ns),
        ), effects + (_effect(EffectKind.INCIDENT) if conflict else ())
    if (
        evidence.source not in {EvidenceSource.STREAM, EvidenceSource.QUERY}
        or candidate is OrderState.UNKNOWN
    ):
        return replace(
            order,
            cumulative_quantity=quantity,
            last_observed_mono_ns=_watermark(order, evidence.observed_mono_ns),
        ), effects + _effect(EffectKind.INCIDENT, EffectKind.VERIFY_ORDER)
    return _remember(order, evidence, native, candidate, quantity), effects + _effect(
        EffectKind.ADOPT, EffectKind.INCIDENT, EffectKind.CHECK_EXCESS, EffectKind.TWO_STABLE_READS
    )


def _conflicting_step(
    order: OrderRecord,
    quantity: Decimal,
    evidence: OrderEvidence,
    native: _Native,
    candidate: OrderState,
    effects: tuple[OrderEffect, ...],
) -> tuple[OrderRecord, tuple[OrderEffect, ...]] | None:
    if candidate is OrderState.UNKNOWN:
        uncertain, requests = _uncertain(
            order, quantity=quantity, observed_mono_ns=evidence.observed_mono_ns
        )
        return uncertain, effects + requests
    older = _older(order, evidence, native)
    conflict = _conflict(order, candidate, native)
    timeless_priority = (
        order.last_source in _PRIORITY
        and _PRIORITY[evidence.source] < _PRIORITY[order.last_source]
        and (native.exchange_ms is None or order.last_exchange_ms is None)
        and candidate is not order.state
    )
    if not (older or conflict or timeless_priority):
        return None
    if quantity > order.cumulative_quantity and (older or timeless_priority):
        # Never leave ACKED/zero-fill semantics attached to a newly observed
        # positive fill that conflicts with a stronger/newer native watermark.
        # Protect the delta immediately; a query resolves the contradictory state.
        uncertain, requests = _uncertain(
            order, quantity=quantity, observed_mono_ns=evidence.observed_mono_ns
        )
        return uncertain, effects + requests + _effect(EffectKind.INCIDENT)
    if (conflict or timeless_priority) and _settled(order, evidence.observed_mono_ns):
        uncertain, requests = _uncertain(
            order, quantity=quantity, observed_mono_ns=evidence.observed_mono_ns
        )
        return uncertain, effects + requests + _effect(EffectKind.INCIDENT)
    return replace(
        order,
        cumulative_quantity=quantity,
        last_observed_mono_ns=_watermark(order, evidence.observed_mono_ns),
    ), effects + _effect(EffectKind.VERIFY_ORDER)


def _native_step(
    order: OrderRecord, evidence: OrderEvidence, native: _Native
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    if (
        order.state is OrderState.FILLED
        and native.quantity is not None
        and native.quantity > order.quantity
    ):
        # O19: an inconsistent cumulative report is a reconciliation incident,
        # not a confirmed extra fill or permission to change the terminal record.
        return order, _effect(EffectKind.INCIDENT, EffectKind.VERIFY_ORDER)
    quantity, effects = _fills(order, native)
    candidate = _candidate(order, native)
    # Keep the cumulative candidate as data until its final state is known.
    # Every constructed OrderRecord still enforces the public state/quantity invariant.
    terminal = _terminal_step(order, quantity, evidence, native, candidate, effects)
    if terminal is not None:
        return terminal
    conflicting = _conflicting_step(order, quantity, evidence, native, candidate, effects)
    if conflicting is not None:
        return conflicting
    result = _remember(order, evidence, native, candidate, quantity)
    if order.state is OrderState.UNKNOWN:
        effects += _effect(EffectKind.ADOPT, EffectKind.TWO_STABLE_READS)
    if candidate in {OrderState.CANCELED, OrderState.EXPIRED, OrderState.REJECTED}:
        if native.quantity is None:
            effects += _effect(EffectKind.KEEP_RESERVATION, EffectKind.VERIFY_ORDER)
        else:
            unfilled = max(Decimal(0), _difference(order.quantity, quantity))
            effects += (OrderEffect(EffectKind.RELEASE_UNFILLED, unfilled),)
    if evidence.source is EvidenceSource.STREAM:
        effects += _effect(EffectKind.VERIFY_ORDER)
    return result, effects


def _settled(order: OrderRecord, now: int) -> bool:
    due = order.verification_due_mono_ns
    if due is None and order.last_observed_mono_ns is not None:
        due = order.last_observed_mono_ns + order.settle_window_ns
    return due is not None and now >= due


def _without_snapshot(
    order: OrderRecord, evidence: OrderEvidence
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    if evidence.result is None:
        raise ValueError("E2_MISSING_RESULT")
    result = _result(evidence.result)
    if order.state in TERMINAL:
        return order, _effect(EffectKind.INCIDENT, EffectKind.VERIFY_ORDER)
    if order.pending_op is PendingOp.CANCEL or evidence.source is EvidenceSource.QUERY:
        return order, _effect(EffectKind.VERIFY_ORDER)
    outcome = result.outcome.outcome_class
    if outcome is OutcomeClass.ACCEPTED and evidence.ack_semantics is AckSemantics.ASYNC_ACCEPT:
        if order.state in {OrderState.SENT, OrderState.ACCEPTED_PENDING}:
            return replace(order, state=OrderState.ACCEPTED_PENDING), _effect(
                EffectKind.VERIFY_ORDER
            )
        return order, _effect(EffectKind.VERIFY_ORDER)
    if outcome in {
        OutcomeClass.REJECTED,
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.AUTH_OR_CLOCK,
        OutcomeClass.NOT_SENT,
    } and order.state in {OrderState.SENT, OrderState.ACCEPTED_PENDING}:
        effects = _effect(EffectKind.RELEASE_RESERVATION, EffectKind.INTENT_FAILED)
        if result.outcome.exchange_code == _CLOCK_REFUSED:
            effects += _effect(EffectKind.CLOCK_RESYNC)
        return replace(order, state=OrderState.REJECTED), effects
    return _uncertain(order)


def _order_evidence(
    order: OrderRecord, evidence: OrderEvidence
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    _scope(order, evidence)
    if evidence.source not in _PRIORITY or type(evidence.source) is not EvidenceSource:
        raise ValueError("E2_INVALID_NATIVE_SOURCE")
    if evidence.ack_semantics is not None and type(evidence.ack_semantics) is not AckSemantics:
        raise ValueError("E2_INVALID_ACK_SEMANTICS")
    if order.state in {None, OrderState.CREATED}:
        raise ValueError("E2_ILLEGAL_EVIDENCE_TRANSITION")
    native = _native(order, evidence)
    return (
        _without_snapshot(order, evidence)
        if native is None
        else _native_step(order, evidence, native)
    )


def _matching_read[T](
    order: OrderRecord, read: ReadObservation[T], cutoff: int, now: int
) -> VenueResult[T]:
    if type(read) is not ReadObservation:
        raise ValueError("E2_INVALID_ABSENCE_READ")
    _scope(order, read)
    if not cutoff <= read.observed_mono_ns <= now:
        raise ValueError("E2_STALE_ABSENCE_READ")
    return _result(read.result)


def _clear_orders(order: OrderRecord, rows: tuple[VenueOrder, ...]) -> bool:
    if type(rows) is not tuple:
        return False
    for raw in rows:
        if type(raw) is not VenueOrder:
            return False
        row = VenueOrder.model_validate(raw, strict=True)
        if (row.scope, row.key, row.family) != (order.scope, order.key, order.family):
            return False
        if row.client_id == order.client_id or (
            order.order_id is not None and row.order_id == order.order_id
        ):
            return False
        if order.order_id is None and row.client_id is None:
            return False
    return True


def _clear_trades(order: OrderRecord, rows: tuple[VenueFill, ...]) -> bool:
    if type(rows) is not tuple:
        return False
    for raw in rows:
        if type(raw) is not VenueFill:
            return False
        row = VenueFill.model_validate(raw, strict=True)
        if (row.scope, row.key) != (order.scope, order.key):
            return False
        if row.client_id == order.client_id or (
            order.order_id is not None and row.order_id == order.order_id
        ):
            return False
        if order.order_id is None and row.client_id is None:
            return False
    return True


def _position_unchanged(order: OrderRecord, after: VenuePosition) -> bool:
    before = order.pre_dispatch_position
    if before is None:
        return False
    after = _position(after)
    if (after.scope, after.key, after.family) != (order.scope, order.key, order.family):
        return False
    # Mark price, unrealized PnL and observation time naturally change while the
    # position itself is unchanged. These are native exposure/configuration facts.
    fields = (
        "signed_quantity",
        "entry_price",
        "qty_unit",
        "margin_type",
        "margin_asset",
        "leverage",
    )
    return all(getattr(before, field) == getattr(after, field) for field in fields)


def _absence_cutoff(order: OrderRecord, facts: AbsenceFacts) -> int | None:
    if order.scope.segment not in BINANCE_SEGMENTS:
        return None
    if order.cumulative_quantity > 0:
        return None
    if (
        order.sent_mono_ns is None
        or order.acceptance_horizon_mono_ns is None
        or order.sent_exchange_ms is None
        or order.fills_cursor is None
        or facts.fills_cursor != order.fills_cursor
        or facts.all_orders_since_exchange_ms is None
        or not _uint(facts.all_orders_since_exchange_ms)
        or facts.all_orders_since_exchange_ms > order.sent_exchange_ms
    ):
        return None
    cutoff = max(order.acceptance_horizon_mono_ns, order.sent_mono_ns + order.settle_window_ns)
    if order.last_observed_mono_ns is not None:
        cutoff = max(cutoff, order.last_observed_mono_ns)
    return cutoff if facts.observed_mono_ns >= cutoff else None


def _two_not_found(order: OrderRecord, facts: AbsenceFacts, cutoff: int) -> bool:
    first = _matching_read(order, facts.not_found_first, cutoff, facts.observed_mono_ns)
    second = _matching_read(order, facts.not_found_second, cutoff, facts.observed_mono_ns)
    return (
        facts.not_found_second.observed_mono_ns - facts.not_found_first.observed_mono_ns
        >= NS_PER_SECOND
        and first.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        and second.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        and first.outcome.exchange_code == _NOT_FOUND
        and second.outcome.exchange_code == _NOT_FOUND
        and first.snapshot is None
        and second.snapshot is None
    )


def _absence_reads(order: OrderRecord, facts: AbsenceFacts, cutoff: int) -> bool:
    open_orders = _matching_read(order, facts.open_orders, cutoff, facts.observed_mono_ns)
    all_orders = _matching_read(order, facts.all_orders, cutoff, facts.observed_mono_ns)
    trades = _matching_read(order, facts.trades, cutoff, facts.observed_mono_ns)
    position = _matching_read(order, facts.position, cutoff, facts.observed_mono_ns)
    if any(
        not read.outcome.data_trustworthy for read in (open_orders, all_orders, trades, position)
    ):
        return False
    open_rows, all_rows = open_orders.snapshot, all_orders.snapshot
    trade_rows, position_row = trades.snapshot, position.snapshot
    if open_rows is None or all_rows is None or trade_rows is None or position_row is None:
        return False
    return (
        _clear_orders(order, open_rows)
        and _clear_orders(order, all_rows)
        and _clear_trades(order, trade_rows)
        and _position_unchanged(order, position_row)
    )


def _absence(
    order: OrderRecord, facts: AbsenceFacts
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    _time(facts.observed_mono_ns)
    if order.state is not OrderState.UNKNOWN:
        raise ValueError("E2_ABSENCE_REQUIRES_UNKNOWN")
    cutoff = _absence_cutoff(order, facts)
    if (
        cutoff is None
        or not _two_not_found(order, facts, cutoff)
        or not _absence_reads(order, facts, cutoff)
    ):
        return order, _effect(EffectKind.VERIFY_ORDER)
    effects = _effect(EffectKind.INTENT_FAILED)
    if order.client_id[:3] in _ENTRY_ROLES:
        effects += _effect(
            EffectKind.FREEZE_ENTRY, EffectKind.KEEP_RESERVATION, EffectKind.QUARANTINE_ENTRY
        )
    else:
        effects += _effect(EffectKind.RELEASE_RESERVATION)
    return replace(order, state=OrderState.ABSENT, pending_op=PendingOp.NONE), effects


def apply_evidence(
    order: OrderRecord, evidence: Evidence
) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    """Apply one table-derived fact and return DATA effects; never send or mutate.

    UNKNOWN enum/data uncertainty never becomes a successful native fact. O17
    requires every structured observation; the Binance negative code is not an
    absence policy for other venues. Only O18 may leave terminal ABSENT. Terminal
    conflicts still preserve a newly observed positive fill delta for protection.
    """
    if type(order) is not OrderRecord:
        raise ValueError("E2_INVALID_ORDER")
    try:
        order = replace(order)
        if type(evidence) is LocalEvidence:
            return _local(order, evidence)
        if type(evidence) is OrderEvidence:
            return _order_evidence(order, evidence)
        if type(evidence) is AbsenceFacts:
            return _absence(order, evidence)
        if type(evidence) is TimerEvidence:
            _time(evidence.observed_mono_ns)
            if (
                order.state not in TERMINAL
                and order.verification_due_mono_ns is not None
                and evidence.observed_mono_ns >= order.verification_due_mono_ns
            ):
                return _uncertain(order)
            return order, ()
    except ValueError as error:
        if type(error) is ValueError:
            raise
        # Domain validators may expose a ValueError subtype; E2 imports no validator library.
        raise ValueError("E2_INVALID_EVIDENCE") from None
    except (TypeError, AttributeError):
        raise ValueError("E2_INVALID_EVIDENCE") from None
    raise ValueError("E2_INVALID_EVIDENCE")


# Conditional ALGO additions, P5 5.2 A1-A13. Normal-order definitions above remain exact.
# Effects request future owner work; none sends, commits, reads time or verifies a release.


class AlgoState(StrEnum):
    CREATED = "CREATED"
    SENT = "SENT"
    ACKED = "ACKED"
    TRIGGERED = "TRIGGERED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    ACCEPTED_PENDING = "ACCEPTED_PENDING"


class AlgoEffectKind(StrEnum):
    START_PROTECTION_CHECK = "START_PROTECTION_CHECK"
    VERIFY_ALGO = "VERIFY_ALGO"
    FOLLOW_ENGINE_ORDER = "FOLLOW_ENGINE_ORDER"
    VERIFY_POSITION = "VERIFY_POSITION"
    VERIFY_ENTRY_FILLS = "VERIFY_ENTRY_FILLS"
    PROTECTION_MISSING = "PROTECTION_MISSING"
    EMERGENCY_REDUCE_ONLY_MARKET = "EMERGENCY_REDUCE_ONLY_MARKET"
    REPLACE_PROTECTION = "REPLACE_PROTECTION"
    FALLBACK_QUANTITY_COVER = "FALLBACK_QUANTITY_COVER"
    PERSIST_WHOLE_POSITION_REFUSAL = "PERSIST_WHOLE_POSITION_REFUSAL"
    ENGINE_FAULT = "ENGINE_FAULT"
    QUERY_USDM_ALGO_BY_CLIENT_ID = "QUERY_USDM_ALGO_BY_CLIENT_ID"
    QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS = "QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS"


@dataclass(frozen=True, slots=True)
class AlgoEffect:
    kind: AlgoEffectKind | EffectKind
    order_id: str | None = None
    due_mono_ns: int | None = None
    quantity: Decimal | None = None


def _algo_effect(*kinds: AlgoEffectKind | EffectKind) -> tuple[AlgoEffect, ...]:
    return tuple(AlgoEffect(kind) for kind in kinds)


_ALGO_TERMINAL: Final = frozenset(
    {AlgoState.FILLED, AlgoState.CANCELED, AlgoState.EXPIRED, AlgoState.REJECTED}
)
_ALGO_CANCEL_READ_NS: Final = NS_PER_SECOND // 2
_ALGO_CANCEL_PENDING: Final = -4117
_ALGO_WRONG_ROUTE: Final = -4120


@dataclass(frozen=True, slots=True)
class AlgoRecord:
    """Original conditional request and explicit trusted config; no inferred cover.

    The protection deadline belongs to the original fill/attempt, so ACK/fallback
    never moves it. Native child IDs are opaque strings, never derived from cids.
    """

    request: AlgoRequest
    family: ContractFamily
    protection_deadline_mono_ns: int
    trigger_stall_ns: int
    settle_window_ns: int
    entry_client_id: str | None = None
    state: AlgoState | None = None
    algo_id: str | None = None
    child_order_id: str | None = None
    pending_op: PendingOp = PendingOp.NONE
    sent_mono_ns: int | None = None
    last_source: EvidenceSource | None = None
    last_timed_source: EvidenceSource | None = None
    last_exchange_ms: int | None = None
    last_observed_mono_ns: int | None = None
    verification_due_mono_ns: int | None = None
    triggering_since_mono_ns: int | None = None
    cancel_read_due_mono_ns: int | None = None
    expired_observed_mono_ns: int | None = None
    rejection_reason_raw: str | None = None
    engine_cumulative_quantity: Decimal = Decimal(0)
    engine_last_source: EvidenceSource | None = None
    engine_last_exchange_ms: int | None = None
    engine_last_observed_mono_ns: int | None = None
    position: VenuePosition | None = None
    position_observed_mono_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.request) is not AlgoRequest or type(self.family) is not ContractFamily:
            raise ValueError("E2_INVALID_ALGO")
        object.__setattr__(self, "request", AlgoRequest.model_validate(self.request, strict=True))
        if (
            (self.state is not None and type(self.state) is not AlgoState)
            or type(self.pending_op) is not PendingOp
            or not _uint(self.protection_deadline_mono_ns)
            or not _uint(self.trigger_stall_ns)
            or self.trigger_stall_ns == 0
            or not _uint(self.settle_window_ns)
            or not _decimal(self.engine_cumulative_quantity)
        ):
            raise ValueError("E2_INVALID_ALGO")
        self._check_stamps()
        self._check_identity()
        self._copy_position()

    def _check_stamps(self) -> None:
        for value in (
            self.sent_mono_ns,
            self.last_exchange_ms,
            self.last_observed_mono_ns,
            self.verification_due_mono_ns,
            self.triggering_since_mono_ns,
            self.cancel_read_due_mono_ns,
            self.expired_observed_mono_ns,
            self.engine_last_exchange_ms,
            self.engine_last_observed_mono_ns,
            self.position_observed_mono_ns,
        ):
            if value is not None:
                _time(value)
        for source in (self.last_source, self.engine_last_source):
            if source is not None and (
                type(source) is not EvidenceSource or source not in _PRIORITY
            ):
                raise ValueError("E2_INVALID_ALGO_SOURCE")
        if self.last_timed_source is not None and (
            type(self.last_timed_source) is not EvidenceSource
            or self.last_timed_source not in {EvidenceSource.REST, EvidenceSource.QUERY}
        ):
            raise ValueError("E2_INVALID_ALGO_SOURCE")

    def _check_identity(self) -> None:
        for label in (self.algo_id, self.child_order_id, self.rejection_reason_raw):
            if label is not None and (type(label) is not str or not label or "\x00" in label):
                raise ValueError("E2_INVALID_ALGO_TEXT")
        if self.entry_client_id is not None and (
            type(self.entry_client_id) is not str
            or OWN_CLIENT_ID_RE.fullmatch(self.entry_client_id) is None
            or self.entry_client_id[3] != _BOOK_LETTER[self.scope.book]
        ):
            raise ValueError("E2_INVALID_ENTRY_BINDING")
        if self.state is AlgoState.TRIGGERED and self.child_order_id is None:
            raise ValueError("E2_MISSING_ENGINE_ID")

    def _copy_position(self) -> None:
        if (self.position is None) != (self.position_observed_mono_ns is None):
            raise ValueError("E2_MISSING_POSITION_TIME")
        if self.position is not None:
            checked = _position(self.position)
            if (checked.scope, checked.key, checked.family) != (self.scope, self.key, self.family):
                raise ValueError("E2_SCOPE_MISMATCH")
            object.__setattr__(self, "position", checked)

    @property
    def scope(self) -> VenueScope:
        return self.request.scope

    @property
    def key(self) -> InstrumentKey:
        return self.request.key

    @property
    def client_id(self) -> str:
        return self.request.client_id


@dataclass(frozen=True, slots=True)
class AlgoEvidence:
    """A native observation bundle accepted at explicit receiver time.

    A stream keeps its own receiver stamp; fresh position/fill reads may be
    collected after that stamp but never after this bundle's observed time.
    No stream E/T/triggerTime is substituted for an algo updateTime.
    """

    source: EvidenceSource
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[VenueAlgo] | None = None
    event: AlgoEvent | None = None
    position: ReadObservation[VenuePosition] | None = None
    cover_fills: ReadObservation[tuple[VenueFill, ...]] | None = None
    ack_semantics: AckSemantics | None = None


@dataclass(frozen=True, slots=True)
class AlgoEngineEvidence:
    source: EvidenceSource
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    client_id: str
    observed_mono_ns: int
    result: VenueResult[VenueOrder] | None = None
    event: OrderEvent | None = None


@dataclass(frozen=True, slots=True)
class AlgoPositionEvidence:
    observation: ReadObservation[VenuePosition]
    observed_mono_ns: int


AlgoEvidenceInput = (
    LocalEvidence | AlgoEvidence | AlgoEngineEvidence | AlgoPositionEvidence | TimerEvidence
)


@dataclass(frozen=True, slots=True)
class _AlgoNative:
    status: AlgoStatus
    algo_id: str
    child_order_id: str | None
    exchange_ms: int | None
    received_mono_ns: int
    rejection_reason_raw: str | None


def _algo_bound(
    record: AlgoRecord,
    scope: VenueScope,
    key: InstrumentKey,
    family: ContractFamily,
    client_id: str,
) -> None:
    if (
        type(scope) is not VenueScope
        or type(key) is not InstrumentKey
        or type(family) is not ContractFamily
        or type(client_id) is not str
        or (scope, key, family, client_id)
        != (record.scope, record.key, record.family, record.client_id)
    ):
        raise ValueError("E2_SCOPE_MISMATCH")


def _algo_read[T](
    record: AlgoRecord, read: ReadObservation[T], minimum: int, now: int
) -> VenueResult[T]:
    if type(read) is not ReadObservation:
        raise ValueError("E2_INVALID_ALGO_READ")
    _algo_bound(record, read.scope, read.key, read.family, read.client_id)
    _time(read.observed_mono_ns)
    if not minimum <= read.observed_mono_ns <= now:
        raise ValueError("E2_STALE_ALGO_READ")
    return _result(read.result)


def _algo_seen(record: AlgoRecord, observed: int) -> int:
    previous = record.last_observed_mono_ns
    return observed if previous is None else max(previous, observed)


def _algo_pending(record: AlgoRecord, observed: int) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    return replace(
        record, state=AlgoState.UNKNOWN, last_observed_mono_ns=_algo_seen(record, observed)
    ), _algo_effect(EffectKind.FREEZE_ENTRY, AlgoEffectKind.VERIFY_ALGO)


def _algo_binance_queries(segment: ContractVenue) -> tuple[AlgoEffect, ...]:
    segment = require_binance_segment(segment)
    kind = (
        AlgoEffectKind.QUERY_USDM_ALGO_BY_CLIENT_ID
        if segment is ContractVenue.USD_M
        else AlgoEffectKind.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS
    )
    return _algo_effect(kind)


def _algo_queries(record: AlgoRecord) -> tuple[AlgoEffect, ...]:
    if record.scope.segment in BINANCE_SEGMENTS:
        return _algo_binance_queries(record.scope.segment)
    return _algo_effect(AlgoEffectKind.VERIFY_ALGO)


def _algo_stream_native(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[_AlgoNative, str | None]:
    if type(evidence.event) is not AlgoEvent or evidence.result is not None:
        raise ValueError("E2_INVALID_ALGO_EVENT")
    event = AlgoEvent.model_validate(evidence.event, strict=True)
    if event.stamp.received_mono_ns > evidence.observed_mono_ns:
        raise ValueError("E2_RECEIVER_TIME_MISMATCH")
    if (event.stamp.scope, event.key) != (record.scope, record.key):
        raise ValueError("E2_SCOPE_MISMATCH")
    return _AlgoNative(
        event.status,
        event.algo_id,
        event.child_order_id,
        None,
        event.stamp.received_mono_ns,
        event.rejection_reason_raw,
    ), event.client_algo_id


def _algo_result_native(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[_AlgoNative, str | None] | None:
    if evidence.event is not None or evidence.result is None:
        raise ValueError("E2_INVALID_ALGO_RESULT")
    result = _result(evidence.result)
    if result.snapshot is None:
        return None
    if type(result.snapshot) is not VenueAlgo:
        raise ValueError("E2_INVALID_ALGO_SNAPSHOT")
    row = VenueAlgo.model_validate(result.snapshot, strict=True)
    if (row.scope, row.key, row.family) != (record.scope, record.key, record.family):
        raise ValueError("E2_SCOPE_MISMATCH")
    return _AlgoNative(
        row.status,
        row.algo_id,
        row.child_order_id,
        row.update_time_ms,
        evidence.observed_mono_ns,
        None,
    ), row.client_id


def _algo_native(record: AlgoRecord, evidence: AlgoEvidence) -> _AlgoNative | None:
    _algo_bound(record, evidence.scope, evidence.key, evidence.family, evidence.client_id)
    _time(evidence.observed_mono_ns)
    if type(evidence.source) is not EvidenceSource or evidence.source not in _PRIORITY:
        raise ValueError("E2_INVALID_ALGO_SOURCE")
    packed = (
        _algo_stream_native(record, evidence)
        if evidence.source is EvidenceSource.STREAM
        else _algo_result_native(record, evidence)
    )
    if packed is None:
        return None
    native, cid = packed
    if cid is not None and cid != record.client_id:
        raise ValueError("E2_ALGO_IDENTITY_MISMATCH")
    if record.algo_id is not None and native.algo_id != record.algo_id:
        raise ValueError("E2_ALGO_IDENTITY_MISMATCH")
    if cid is None and record.algo_id != native.algo_id:
        raise ValueError("E2_UNBOUND_ALGO")
    if record.child_order_id is not None and native.child_order_id not in {
        None,
        record.child_order_id,
    }:
        raise ValueError("E2_ENGINE_IDENTITY_MISMATCH")
    return native


def _algo_position(
    record: AlgoRecord, read: ReadObservation[VenuePosition] | None, minimum: int, now: int
) -> AlgoRecord:
    if read is None:
        return record
    if record.position_observed_mono_ns is not None:
        minimum = max(minimum, record.position_observed_mono_ns)
    result = _algo_read(record, read, minimum, now)
    if not result.outcome.data_trustworthy or result.snapshot is None:
        return replace(record, position=None, position_observed_mono_ns=None)
    position = _position(result.snapshot)
    if (position.scope, position.key, position.family) != (record.scope, record.key, record.family):
        raise ValueError("E2_SCOPE_MISMATCH")
    return replace(record, position=position, position_observed_mono_ns=read.observed_mono_ns)


def _algo_replace_or_close(record: AlgoRecord, now: int) -> AlgoEffectKind:
    return (
        AlgoEffectKind.REPLACE_PROTECTION
        if now < record.protection_deadline_mono_ns
        else AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
    )


def _algo_expiry(record: AlgoRecord, now: int) -> tuple[AlgoEffect, ...]:
    position = record.position
    if (
        position is None
        or record.position_observed_mono_ns is None
        or record.expired_observed_mono_ns is None
        or record.position_observed_mono_ns < record.expired_observed_mono_ns
    ):
        if record.child_order_id is None:
            return _algo_effect(AlgoEffectKind.VERIFY_POSITION)
        # A triggered stop whose engine order ended short of its cover no longer
        # protects; it is never the benign GTE-after-flat expiry (RC-P05, RC-D08, N5).
        return _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING,
            AlgoEffectKind.VERIFY_POSITION,
            _algo_replace_or_close(record, now),
        )
    if position.signed_quantity == 0:
        return ()
    return _algo_effect(AlgoEffectKind.PROTECTION_MISSING, _algo_replace_or_close(record, now))


def _algo_lost(record: AlgoRecord) -> bool:
    """A terminal algo whose protection ended without a cover fill or our own cancel.

    A7 marks a native algo expiry with its observation time; an engine order that ended
    short of its cover (A4) does the same. An engine expiry during our own cancel does not.
    """
    if record.state not in {AlgoState.EXPIRED, AlgoState.CANCELED}:
        return False
    return record.expired_observed_mono_ns is not None or (
        record.state is AlgoState.EXPIRED and record.child_order_id is None
    )


def _algo_cover_quantity(record: AlgoRecord, evidence: AlgoEvidence) -> Decimal | None:
    if evidence.cover_fills is None or record.entry_client_id is None:
        return None
    result = _algo_read(record, evidence.cover_fills, 0, evidence.observed_mono_ns)
    if not result.outcome.data_trustworthy or type(result.snapshot) is not tuple:
        return None
    seen: set[tuple[str, str]] = set()
    quantity = Decimal(0)
    for raw in result.snapshot:
        if type(raw) is not VenueFill:
            raise ValueError("E2_INVALID_COVER_FILL")
        fill = VenueFill.model_validate(raw, strict=True)
        identity = (fill.order_id, fill.trade_id)
        if (
            (fill.scope, fill.key) != (record.scope, record.key)
            or fill.client_id != record.entry_client_id
            or fill.ownership is not Ownership.OWN
            or identity in seen
        ):
            raise ValueError("E2_UNBOUND_COVER_FILL")
        seen.add(identity)
        with localcontext(_ARITHMETIC):
            quantity += fill.quantity
    return quantity if quantity > 0 else None


def _algo_cancel_wait(
    record: AlgoRecord, evidence: AlgoEvidence, code: int | None
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if (
        evidence.source is EvidenceSource.REST
        and record.scope.segment in BINANCE_SEGMENTS
        and code == _ALGO_CANCEL_PENDING
    ):
        require_binance_segment(record.scope.segment)
        due = evidence.observed_mono_ns + _ALGO_CANCEL_READ_NS
        return replace(record, cancel_read_due_mono_ns=due), (
            AlgoEffect(AlgoEffectKind.VERIFY_ALGO, due_mono_ns=due),
        )
    return record, _algo_effect(AlgoEffectKind.VERIFY_ALGO)


def _algo_whole_fallback(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    rejected = replace(record, state=AlgoState.REJECTED)
    effects = _algo_effect(AlgoEffectKind.PERSIST_WHOLE_POSITION_REFUSAL)
    if evidence.observed_mono_ns >= record.protection_deadline_mono_ns:
        return rejected, effects + _algo_effect(AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET)
    quantity = _algo_cover_quantity(record, evidence)
    return rejected, effects + (
        (AlgoEffect(AlgoEffectKind.FALLBACK_QUANTITY_COVER, quantity=quantity),)
        if quantity is not None
        else _algo_effect(AlgoEffectKind.VERIFY_ENTRY_FILLS)
    )


def _algo_binance_rejection(
    record: AlgoRecord, evidence: AlgoEvidence, result: VenueResult[VenueAlgo]
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]] | None:
    if not (
        record.scope.segment in BINANCE_SEGMENTS
        and evidence.source is EvidenceSource.REST
        and result.outcome.outcome_class is OutcomeClass.REJECTED
    ):
        return None
    require_binance_segment(record.scope.segment)
    code = result.outcome.exchange_code
    rejected = replace(record, state=AlgoState.REJECTED)
    if code in {-2021, -4142}:
        return rejected, _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
        )
    if code in {-4137, -4138} and record.request.close_position:
        return _algo_whole_fallback(record, evidence)
    if code in {-4045, _ALGO_WRONG_ROUTE}:
        effects = _algo_effect(AlgoEffectKind.PROTECTION_MISSING)
        if code == _ALGO_WRONG_ROUTE:
            effects += _algo_effect(AlgoEffectKind.ENGINE_FAULT)
        return rejected, effects
    return None


def _algo_submit_reply(
    record: AlgoRecord, evidence: AlgoEvidence, result: VenueResult[VenueAlgo]
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if record.state not in {AlgoState.SENT, AlgoState.ACCEPTED_PENDING}:
        return _algo_pending(record, evidence.observed_mono_ns)
    if (
        result.outcome.outcome_class is OutcomeClass.ACCEPTED
        and evidence.ack_semantics is AckSemantics.ASYNC_ACCEPT
    ):
        return replace(record, state=AlgoState.ACCEPTED_PENDING), _algo_effect(
            AlgoEffectKind.VERIFY_ALGO
        )
    rejected = _algo_binance_rejection(record, evidence, result)
    if rejected is not None:
        return rejected
    if result.outcome.outcome_class in {
        OutcomeClass.REJECTED,
        OutcomeClass.AUTH_OR_CLOCK,
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.NOT_SENT,
    }:
        return replace(record, state=AlgoState.REJECTED), _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.VERIFY_ALGO
        )
    updated, effects = _algo_pending(record, evidence.observed_mono_ns)
    return updated, effects + _algo_queries(record)


def _algo_without_snapshot(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if evidence.result is None:
        raise ValueError("E2_MISSING_ALGO_RESULT")
    result = _result(evidence.result)
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    if record.pending_op is PendingOp.CANCEL:
        return _algo_cancel_wait(record, evidence, result.outcome.exchange_code)
    if evidence.source is EvidenceSource.QUERY:
        return record, _algo_queries(record)
    return _algo_submit_reply(record, evidence, result)


def _algo_remember(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative, state: AlgoState
) -> AlgoRecord:
    due = record.verification_due_mono_ns
    if evidence.source is EvidenceSource.STREAM:
        if due is None:
            due = native.received_mono_ns + record.settle_window_ns
    else:
        due = None
    return replace(
        record,
        state=state,
        algo_id=native.algo_id,
        child_order_id=native.child_order_id or record.child_order_id,
        last_source=evidence.source,
        last_timed_source=evidence.source
        if native.exchange_ms is not None
        else record.last_timed_source,
        last_exchange_ms=native.exchange_ms
        if native.exchange_ms is not None
        else record.last_exchange_ms,
        last_observed_mono_ns=_algo_seen(record, evidence.observed_mono_ns),
        verification_due_mono_ns=due,
        rejection_reason_raw=native.rejection_reason_raw or record.rejection_reason_raw,
        pending_op=PendingOp.NONE if state in _ALGO_TERMINAL else record.pending_op,
        cancel_read_due_mono_ns=None if state in _ALGO_TERMINAL else record.cancel_read_due_mono_ns,
    )


def _algo_stale(record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative) -> bool:
    if (
        evidence.source is not EvidenceSource.STREAM
        and native.exchange_ms is None
        and record.last_timed_source in _PRIORITY
        and _PRIORITY[evidence.source] < _PRIORITY[record.last_timed_source]
    ):
        return True
    if native.exchange_ms is not None and record.last_exchange_ms is not None:
        if native.exchange_ms < record.last_exchange_ms:
            return True
        if native.exchange_ms == record.last_exchange_ms and record.last_timed_source in _PRIORITY:
            return _PRIORITY[evidence.source] < _PRIORITY[record.last_timed_source]
    return (
        evidence.source is EvidenceSource.STREAM
        and record.last_observed_mono_ns is not None
        and native.received_mono_ns < record.last_observed_mono_ns
    )


def _algo_new(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if native.child_order_id is not None:
        result = _algo_remember(record, evidence, native, AlgoState.TRIGGERED)
        return result, (
            AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=native.child_order_id),
        )
    if record.state is AlgoState.TRIGGERED:
        return _algo_pending(record, evidence.observed_mono_ns)
    result = _algo_remember(record, evidence, native, AlgoState.ACKED)
    return result, (
        AlgoEffect(
            AlgoEffectKind.START_PROTECTION_CHECK, due_mono_ns=record.protection_deadline_mono_ns
        ),
    )


def _algo_trigger(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    child = native.child_order_id or record.child_order_id
    state = AlgoState.TRIGGERED if child is not None else record.state
    if state is None:
        raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")
    result = _algo_remember(record, evidence, native, state)
    if native.status is AlgoStatus.TRIGGERING:
        since = record.triggering_since_mono_ns
        if since is None:
            since = native.received_mono_ns
        result = replace(result, triggering_since_mono_ns=since)
        if (
            evidence.source is EvidenceSource.QUERY
            and evidence.observed_mono_ns - since > record.trigger_stall_ns
        ):
            return result, _algo_effect(
                AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
            )
    elif native.status is AlgoStatus.TRIGGERED:
        result = replace(result, triggering_since_mono_ns=None)
    if child is not None:
        return result, (AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=child),)
    if native.status is AlgoStatus.FINISHED:
        result, effects = _algo_pending(result, evidence.observed_mono_ns)
        return result, effects + _algo_queries(record)
    return result, _algo_effect(AlgoEffectKind.VERIFY_ALGO)


def _algo_status(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    status = native.status
    if status is AlgoStatus.UNKNOWN:
        updated = _algo_remember(record, evidence, native, AlgoState.UNKNOWN)
        return _algo_pending(updated, evidence.observed_mono_ns)
    if status is AlgoStatus.NEW:
        return _algo_new(record, evidence, native)
    if status in {AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED, AlgoStatus.FINISHED}:
        return _algo_trigger(record, evidence, native)
    if status is AlgoStatus.REJECTED:
        return _algo_remember(record, evidence, native, AlgoState.REJECTED), _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET
        )
    if status is AlgoStatus.EXPIRED:
        result = _algo_remember(record, evidence, native, AlgoState.EXPIRED)
        result = replace(result, expired_observed_mono_ns=native.received_mono_ns)
        return result, _algo_expiry(result, evidence.observed_mono_ns)
    if status is AlgoStatus.CANCELED:
        return _algo_canceled(record, evidence, native)
    raise ValueError("E2_UNSUPPORTED_ALGO_STATUS")


def _algo_canceled(
    record: AlgoRecord, evidence: AlgoEvidence, native: _AlgoNative
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if record.pending_op is not PendingOp.CANCEL:
        result, effects = _algo_pending(record, evidence.observed_mono_ns)
        return result, effects + _algo_effect(EffectKind.INCIDENT)
    return _algo_remember(record, evidence, native, AlgoState.CANCELED), ()


def _algo_observation(
    record: AlgoRecord, evidence: AlgoEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    if record.state in {None, AlgoState.CREATED}:
        raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")
    if evidence.ack_semantics is not None and type(evidence.ack_semantics) is not AckSemantics:
        raise ValueError("E2_INVALID_ACK_SEMANTICS")
    native = _algo_native(record, evidence)
    if native is None:
        return _algo_without_snapshot(record, evidence)
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    if _algo_stale(record, evidence, native):
        return record, _algo_effect(AlgoEffectKind.VERIFY_ALGO)
    updated = _algo_position(
        record, evidence.position, native.received_mono_ns, evidence.observed_mono_ns
    )
    return _algo_status(updated, evidence, native)


@dataclass(frozen=True, slots=True)
class _AlgoEngineNative:
    order_id: str
    status: OrderStatus
    cumulative: Decimal | None
    original: Decimal | None
    exchange_ms: int | None


def _algo_engine_native(
    record: AlgoRecord, evidence: AlgoEngineEvidence
) -> _AlgoEngineNative | None:
    if evidence.source is EvidenceSource.STREAM:
        if type(evidence.event) is not OrderEvent or evidence.result is not None:
            raise ValueError("E2_INVALID_ENGINE_EVENT")
        event = OrderEvent.model_validate(evidence.event, strict=True)
        if event.stamp.received_mono_ns != evidence.observed_mono_ns:
            raise ValueError("E2_RECEIVER_TIME_MISMATCH")
        if (event.stamp.scope, event.key) != (record.scope, record.key):
            raise ValueError("E2_SCOPE_MISMATCH")
        identity, status, cumulative = event.order_id, event.status, event.cumulative_quantity
        original, exchange_ms = event.original_quantity, event.order_trade_time_ms
    else:
        if evidence.event is not None or evidence.result is None:
            raise ValueError("E2_INVALID_ENGINE_RESULT")
        result = _result(evidence.result)
        if result.snapshot is None:
            return None
        if type(result.snapshot) is not VenueOrder:
            raise ValueError("E2_INVALID_ENGINE_SNAPSHOT")
        row = VenueOrder.model_validate(result.snapshot, strict=True)
        if (row.scope, row.key, row.family) != (record.scope, record.key, record.family):
            raise ValueError("E2_SCOPE_MISMATCH")
        identity, status, cumulative = row.order_id, row.status, row.executed_quantity
        original, exchange_ms = row.quantity, row.update_time_ms
    return _AlgoEngineNative(identity, status, cumulative, original, exchange_ms)


def _algo_engine(
    record: AlgoRecord, evidence: AlgoEngineEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    _algo_bound(record, evidence.scope, evidence.key, evidence.family, evidence.client_id)
    _time(evidence.observed_mono_ns)
    if (
        type(evidence.source) is not EvidenceSource
        or evidence.source not in {EvidenceSource.QUERY, EvidenceSource.STREAM}
        or record.child_order_id is None
    ):
        raise ValueError("E2_UNBOUND_ENGINE_EVIDENCE")
    native = _algo_engine_native(record, evidence)
    follow = (AlgoEffect(AlgoEffectKind.FOLLOW_ENGINE_ORDER, order_id=record.child_order_id),)
    if native is None:
        return record, follow
    if native.order_id != record.child_order_id:
        raise ValueError("E2_ENGINE_IDENTITY_MISMATCH")
    if record.state in _ALGO_TERMINAL:
        return record, _algo_effect(EffectKind.INCIDENT)
    if record.state is not AlgoState.TRIGGERED:
        raise ValueError("E2_ILLEGAL_ENGINE_TRANSITION")
    cumulative, original = native.cumulative, native.original
    if (
        cumulative is None
        or cumulative < record.engine_cumulative_quantity
        or (original is not None and cumulative > original)
        or (native.status is OrderStatus.FILLED and (original is None or cumulative != original))
    ):
        return record, _algo_effect(EffectKind.INCIDENT, AlgoEffectKind.VERIFY_ALGO)
    exchange_ms, previous = native.exchange_ms, record.engine_last_exchange_ms
    older = (
        exchange_ms is not None
        and previous is not None
        and (
            exchange_ms < previous
            or (
                exchange_ms == previous
                and record.engine_last_source in _PRIORITY
                and _PRIORITY[evidence.source] < _PRIORITY[record.engine_last_source]
            )
        )
    )
    timeless_weaker = (
        record.engine_last_source in _PRIORITY
        and _PRIORITY[evidence.source] < _PRIORITY[record.engine_last_source]
        and (exchange_ms is None or previous is None)
    )
    untimed_after_timed = exchange_ms is None and previous is not None
    authoritative_fill = (
        evidence.source is EvidenceSource.QUERY and native.status is OrderStatus.FILLED
    )
    if older or timeless_weaker or (untimed_after_timed and not authoritative_fill):
        return replace(record, engine_cumulative_quantity=cumulative), follow
    updated = replace(
        record,
        engine_cumulative_quantity=cumulative,
        engine_last_source=record.engine_last_source if untimed_after_timed else evidence.source,
        engine_last_exchange_ms=previous if untimed_after_timed else exchange_ms,
        engine_last_observed_mono_ns=evidence.observed_mono_ns,
    )
    state = {
        OrderStatus.FILLED: AlgoState.FILLED,
        OrderStatus.CANCELED: AlgoState.CANCELED,
        OrderStatus.EXPIRED: AlgoState.EXPIRED,
    }.get(native.status)
    if state is None:
        return updated, follow
    cover = original if original is not None else record.request.quantity
    lost = (
        state is not AlgoState.FILLED
        and record.pending_op is not PendingOp.CANCEL
        and (cover is None or cumulative < cover)
    )
    finished = replace(
        updated,
        state=state,
        pending_op=PendingOp.NONE,
        cancel_read_due_mono_ns=None,
        last_observed_mono_ns=_algo_seen(record, evidence.observed_mono_ns),
        expired_observed_mono_ns=evidence.observed_mono_ns
        if lost
        else record.expired_observed_mono_ns,
    )
    # A4/RC-P05: an engine order that ended short of its cover, without our own cancel,
    # leaves the position unprotected; only a later fresh flat read clears the alarm.
    return finished, _algo_expiry(finished, evidence.observed_mono_ns) if lost else ()


def _algo_local(
    record: AlgoRecord, evidence: LocalEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    _time(evidence.observed_mono_ns)
    if type(evidence.action) is not LocalAction:
        raise ValueError("E2_INVALID_LOCAL_ACTION")
    if evidence.action is LocalAction.TX1_COMMITTED and record.state is None:
        return replace(record, state=AlgoState.CREATED), _algo_effect(EffectKind.HOLD_SYMBOL_LOCK)
    if (
        evidence.action in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
        and record.state is AlgoState.CREATED
    ):
        # The conditional never left, so its cover is missing just as after a REST
        # rejection: re-place inside the original deadline, else close (RC-P01, N5).
        return replace(record, state=AlgoState.REJECTED), _algo_effect(
            EffectKind.RELEASE_RESERVATION,
            AlgoEffectKind.PROTECTION_MISSING,
            _algo_replace_or_close(record, evidence.observed_mono_ns),
        )
    if evidence.action is LocalAction.TX2_COMMITTED and record.state is AlgoState.CREATED:
        return replace(record, state=AlgoState.SENT, sent_mono_ns=evidence.observed_mono_ns), ()
    if evidence.action is LocalAction.CANCEL_SENT and record.state in {
        AlgoState.ACKED,
        AlgoState.TRIGGERED,
    }:
        return replace(record, pending_op=PendingOp.CANCEL), ()
    if (
        evidence.action is LocalAction.RESTART_UNRESOLVED
        and record.state not in _ALGO_TERMINAL
        and record.state is not None
    ):
        updated, effects = _algo_pending(record, evidence.observed_mono_ns)
        return updated, effects + _algo_queries(record)
    raise ValueError("E2_ILLEGAL_ALGO_TRANSITION")


def _algo_cancel_timer(record: AlgoRecord, now: int) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    due = record.cancel_read_due_mono_ns
    if due is None or now < due:
        return record, ()
    return replace(record, cancel_read_due_mono_ns=None), _algo_effect(AlgoEffectKind.VERIFY_ALGO)


def _algo_timer(
    record: AlgoRecord, evidence: TimerEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    now = evidence.observed_mono_ns
    _time(now)
    if record.cancel_read_due_mono_ns is not None:
        return _algo_cancel_timer(record, now)
    if _algo_lost(record):
        return record, _algo_expiry(record, now)
    if record.state is AlgoState.UNKNOWN and now >= record.protection_deadline_mono_ns:
        return record, _algo_effect(
            AlgoEffectKind.PROTECTION_MISSING, AlgoEffectKind.REPLACE_PROTECTION
        )
    if record.state is AlgoState.REJECTED and now >= record.protection_deadline_mono_ns:
        # Whole-position and quantity covers alike: a refused cover still unverified at
        # the original deadline is closed reduce-only (RC-P01).
        return record, _algo_effect(AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET)
    if (
        record.state not in _ALGO_TERMINAL
        and record.verification_due_mono_ns is not None
        and now >= record.verification_due_mono_ns
    ):
        return record, _algo_queries(record)
    return record, ()


def _algo_position_evidence(
    record: AlgoRecord, evidence: AlgoPositionEvidence
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    _time(evidence.observed_mono_ns)
    if not _algo_lost(record) or record.expired_observed_mono_ns is None:
        raise ValueError("E2_POSITION_REQUIRES_EXPIRED_ALGO")
    updated = _algo_position(
        record, evidence.observation, record.expired_observed_mono_ns, evidence.observed_mono_ns
    )
    return updated, _algo_expiry(updated, evidence.observed_mono_ns)


def apply_algo_evidence(
    record: AlgoRecord, evidence: AlgoEvidenceInput
) -> tuple[AlgoRecord, tuple[AlgoEffect, ...]]:
    """A1-A13 immutable observations/effects only, never an exchange operation.

    Native FINISHED does not identify a successful child outcome. Expiry needs
    fresh actual position facts, and whole-position fallback needs bound native
    entry fills. Numeric Binance faults stay confined to Binance segments.
    """
    if type(record) is not AlgoRecord:
        raise ValueError("E2_INVALID_ALGO")
    try:
        record = replace(record)
        if type(evidence) is LocalEvidence:
            return _algo_local(record, evidence)
        if type(evidence) is AlgoEvidence:
            return _algo_observation(record, evidence)
        if type(evidence) is AlgoEngineEvidence:
            return _algo_engine(record, evidence)
        if type(evidence) is AlgoPositionEvidence:
            return _algo_position_evidence(record, evidence)
        if type(evidence) is TimerEvidence:
            return _algo_timer(record, evidence)
    except ValueError as error:
        if type(error) is ValueError:
            raise
        raise ValueError("E2_INVALID_ALGO_EVIDENCE") from None
    except (TypeError, AttributeError):
        raise ValueError("E2_INVALID_ALGO_EVIDENCE") from None
    raise ValueError("E2_INVALID_ALGO_EVIDENCE")


# P5 E2 tables 5.4/5.5. These immutable models neither commit nor send.


class IntentState(StrEnum):
    RECEIVED = "RECEIVED"
    REJECTED = "REJECTED"
    APPROVED = "APPROVED"
    DISPATCHED = "DISPATCHED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class IntentEffectKind(StrEnum):
    RELEASE_RESERVATION = "RELEASE_RESERVATION"
    DISPATCH_RECORDED = "DISPATCH_RECORDED"
    VERIFY_PROTECTION = "VERIFY_PROTECTION"
    KEEP_FROZEN_RESERVATION = "KEEP_FROZEN_RESERVATION"


type IntentApproval = ApprovedOrderIntent | ApprovedProtectionIntent
type PlannedRequest = OrderRequest | AlgoRequest | CancelRequest
_INTENT_TERMINAL: Final = frozenset(
    {IntentState.REJECTED, IntentState.COMPLETED, IntentState.FAILED, IntentState.EXPIRED}
)


def _intent_request(request: PlannedRequest) -> PlannedRequest:
    if type(request) not in {OrderRequest, AlgoRequest, CancelRequest}:
        raise ValueError("E2_INVALID_REQUEST")
    return type(request).model_validate(request, strict=True)


def _verdict_fields(value: RiskVerdict | LimitUse | GateReport) -> dict[str, object]:
    if type(value) not in {RiskVerdict, LimitUse, GateReport}:
        raise ValueError("E2_INVALID_VERDICT")
    fields = type(value).model_fields
    raw = value.__dict__
    supplied = value.__pydantic_fields_set__
    if (
        type(raw) is not dict
        or any(type(name) is not str for name in raw)
        or raw.keys() != fields.keys()
    ):
        raise ValueError("E2_INVALID_VERDICT")
    if (
        type(supplied) is not set
        or any(type(name) is not str for name in supplied)
        or not supplied <= fields.keys()
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise ValueError("E2_INVALID_VERDICT")
    return dict(raw)


def _native_verdict_leaf(item: object) -> bool:
    return item is None or type(item) in {bool, int, str, Decimal} or isinstance(item, Enum)


def _verdict_leaf(value: object) -> object:
    native = _native_verdict_leaf
    if native(value):
        return value
    if type(value) is tuple and all(native(item) for item in value):
        return value
    raise ValueError("E2_INVALID_VERDICT")


def _verdict_payload(value: RiskVerdict | LimitUse | GateReport) -> dict[str, object]:
    """Snapshot declared native data without serializing a possibly corrupt model."""
    payload = _verdict_fields(value)
    for name, item in payload.items():
        if type(value) is RiskVerdict and name == "utilization":
            if type(item) is not tuple:
                raise ValueError("E2_INVALID_VERDICT")
            uses = []
            for use in item:
                if not isinstance(use, LimitUse) or type(use) is not LimitUse:
                    raise ValueError("E2_INVALID_VERDICT")
                uses.append(_verdict_payload(use))
            payload[name] = tuple(uses)
        elif type(value) is RiskVerdict and name == "gates" and item is not None:
            if not isinstance(item, GateReport) or type(item) is not GateReport:
                raise ValueError("E2_INVALID_VERDICT")
            payload[name] = _verdict_payload(item)
        else:
            payload[name] = _verdict_leaf(item)
    return payload


def _same_verdict_values(original: object, validated: object) -> bool:
    if type(original) is not type(validated):
        return False
    if isinstance(original, dict) and isinstance(validated, dict):
        return original.keys() == validated.keys() and all(
            _same_verdict_values(item, validated[name]) for name, item in original.items()
        )
    if isinstance(original, tuple) and isinstance(validated, tuple):
        return len(original) == len(validated) and all(
            _same_verdict_values(left, right)
            for left, right in zip(original, validated, strict=True)
        )
    return original == validated


def _intent_verdict(value: object) -> RiskVerdict:
    """Revalidate a fresh native snapshot; schema coercion never repairs E2 evidence."""
    if not isinstance(value, RiskVerdict) or type(value) is not RiskVerdict:
        raise ValueError("E2_INVALID_VERDICT")
    payload = _verdict_payload(value)
    copied = RiskVerdict.model_validate(payload, strict=True)
    if not _same_verdict_values(payload, _verdict_payload(copied)):
        raise ValueError("E2_INVALID_VERDICT")
    return copied


def _safety_request(request: PlannedRequest) -> bool:
    if type(request) is CancelRequest:
        return True
    if type(request) is OrderRequest:
        return request.reduce_only
    if isinstance(request, AlgoRequest):
        return request.reduce_only or request.close_position
    raise ValueError("E2_INVALID_REQUEST")


@dataclass(frozen=True, slots=True, kw_only=True)
class IntentRecord:
    intent_id: str
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    origin: GateOrigin
    created_utc_ns: int
    ttl_ns: int
    state: IntentState
    verdict: RiskVerdict | None
    approval: IntentApproval | None
    dispatch_keys: tuple[DispatchKey, ...]
    request: PlannedRequest | None
    protected_quantity: Decimal

    def __post_init__(self) -> None:
        DispatchKey(self.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        if (
            type(self.scope) is not VenueScope
            or type(self.key) is not InstrumentKey
            or self.key.segment is not self.scope.segment
            or type(self.family) is not ContractFamily
            or not self.family.is_known
            or type(self.origin) is not GateOrigin
            or type(self.state) is not IntentState
            or not _uint(self.created_utc_ns)
            or not _uint(self.ttl_ns)
            or self.ttl_ns == 0
            or type(self.dispatch_keys) is not tuple
            or not _decimal(self.protected_quantity)
        ):
            raise ValueError("E2_INVALID_INTENT")
        if len(set(self.dispatch_keys)) != len(self.dispatch_keys):
            raise ValueError("E2_DUPLICATE_DISPATCH_KEY")
        for key in self.dispatch_keys:
            if type(key) is not DispatchKey or key.intent_id != self.intent_id:
                raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
        self._copy_verdict()
        self._copy_request()
        self._check_origin()

    def _copy_verdict(self) -> None:
        if self.verdict is not None:
            verdict = _intent_verdict(self.verdict)
            if (verdict.intent_id, verdict.book, verdict.venue) != (
                self.intent_id,
                self.scope.book,
                self.scope.segment,
            ):
                raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
            object.__setattr__(self, "verdict", verdict)
        if self.approval is not None:
            self.approval.verify()
            if (
                (
                    self.approval.intent_id,
                    self.approval.book,
                    self.approval.key,
                    self.approval.family,
                )
                != (self.intent_id, self.scope.book, self.key, self.family)
                or self.verdict is None
                or self.approval.verdict_hash != self.verdict.verdict_hash
            ):
                raise ValueError("E2_APPROVAL_BINDING_MISMATCH")

    def _copy_request(self) -> None:
        if self.request is not None:
            request = _intent_request(self.request)
            if (request.scope, request.key, request.dispatch_key.intent_id) != (
                self.scope,
                self.key,
                self.intent_id,
            ):
                raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
            object.__setattr__(self, "request", request)

    def _check_origin(self) -> None:
        if self.origin is GateOrigin.SYSTEM:
            if self.request is None or not _safety_request(self.request):
                raise ValueError("E2_SYSTEM_RISK_INCREASE")
            if self.state is IntentState.RECEIVED:
                raise ValueError("E2_SYSTEM_STARTS_APPROVED")
        elif self.state in {IntentState.APPROVED, IntentState.DISPATCHED, IntentState.COMPLETED}:
            if self.verdict is None or self.verdict.decision is VerdictDecision.REJECTED:
                raise ValueError("E2_MISSING_RISK_VERDICT")
            if self.verdict.effect is RiskIntentEffect.RISK_INCREASING and self.approval is None:
                raise ValueError("E2_MISSING_APPROVAL")


@dataclass(frozen=True, slots=True)
class IntentDecisionEvidence:
    observed_utc_ns: int
    verdict: RiskVerdict
    approval: IntentApproval | None


@dataclass(frozen=True, slots=True)
class IntentDispatchEvidence:
    observed_utc_ns: int
    verdict_observed_utc_ns: int
    max_verdict_age_ns: int
    recheck: RiskVerdict | None
    request: PlannedRequest


@dataclass(frozen=True, slots=True)
class IntentTimeEvidence:
    observed_utc_ns: int


@dataclass(frozen=True, slots=True)
class IntentOrderEvidence:
    primary: OrderRecord | AlgoRecord
    protection: "ProtectionEvidence | None"
    required_stop: StopPlan
    primary_query: ReadObservation[VenueOrder | VenueAlgo] | None


type IntentEvidence = (
    IntentDecisionEvidence | IntentDispatchEvidence | IntentTimeEvidence | IntentOrderEvidence
)


def _intent_expired(record: IntentRecord, now: int) -> bool:
    _time(now)
    return (
        now < record.created_utc_ns
        or now - record.created_utc_ns >= record.ttl_ns
        or (record.approval is not None and now > record.approval.valid_until_utc_ns)
    )


def _approved_protection_request(
    approval: ApprovedProtectionIntent, request: PlannedRequest
) -> bool:
    if not isinstance(request, AlgoRequest) or not _safety_request(request):
        return False
    side = Side.SELL if approval.position_side is PositionDirection.LONG else Side.BUY
    if request.side is not side or request.price_protect:
        return False
    if request.algo_type.value == approval.stop.order_type:
        return (
            request.trigger_price == approval.stop.trigger_price
            and request.working_type is approval.stop.working_type
            and request.close_position is approval.stop.close_position
            and request.quantity == approval.stop.quantity
            and request.reduce_only is not approval.stop.close_position
        )
    return (
        request.algo_type.value == "TAKE_PROFIT_MARKET"
        and request.reduce_only
        and not request.close_position
        and request.working_type is approval.stop.working_type
        and any(
            request.trigger_price == level.trigger_price and request.quantity == level.quantity
            for level in approval.take_profits
        )
    )


_ENTRY_RESTING_TIFS: Final = {
    ContractVenue.USD_M: frozenset({Tif.GTD, Tif.GTX}),
    ContractVenue.COIN_M: frozenset(),
    ContractVenue.BYBIT_LINEAR: frozenset({Tif.GTX}),
    ContractVenue.OKX_SWAP: frozenset({Tif.GTX}),
    ContractVenue.KRAKEN_PF: frozenset({Tif.GTX}),
}


def _approved_entry_envelope_matches(approval: ApprovedOrderIntent, request: OrderRequest) -> bool:
    provenance, envelope = approval.provenance, request.envelope
    if provenance is None or envelope is None:
        return False
    return (
        envelope.origin.value,
        envelope.effect,
        envelope.reference_symbol,
        envelope.authority_ref,
        None if envelope.authority_kind is None else envelope.authority_kind.value,
        envelope.declared_stop,
        envelope.worst_entry_price,
        envelope.target_leverage,
        None if envelope.margin_type is None else envelope.margin_type.value,
        envelope.ceiling_set_sha256,
        envelope.guard_facts_sha256,
        envelope.facts_seq,
        envelope.mark_event_ms,
        envelope.bracket_sha256,
    ) == (
        provenance.origin.value,
        GateEffect.RISK_INCREASING,
        provenance.reference_symbol,
        provenance.authority_ref,
        None if provenance.authority_kind is None else provenance.authority_kind.value,
        provenance.declared_stop,
        provenance.worst_entry_price,
        approval.target_leverage,
        approval.target_margin_type.value,
        provenance.ceiling_set_sha256,
        provenance.guard_snapshot_sha256,
        provenance.guard_facts_seq,
        provenance.mark_event_ms,
        provenance.bracket_sha256,
    )


def _approved_entry_tif_matches(
    approval: ApprovedOrderIntent, request: OrderRequest, observed_utc_ns: int
) -> bool:
    expected = (
        {
            TimeInForce.IOC: Tif.IOC,
            TimeInForce.FOK: Tif.FOK,
            TimeInForce.GTC: Tif.GTD,
            TimeInForce.GTX: Tif.GTX,
        }.get(approval.time_in_force)
        if approval.time_in_force is not None
        else None
    )
    if expected is None or request.tif is not expected:
        return False
    if expected in {Tif.GTD, Tif.GTX} and expected not in _ENTRY_RESTING_TIFS[approval.venue]:
        return False
    return expected is not Tif.GTD or (
        request.good_till_date_ms is not None
        and request.good_till_date_ms * 1_000_000 > observed_utc_ns + 600 * NS_PER_SECOND
    )


def _approved_entry_request_matches(
    approval: ApprovedOrderIntent, request: OrderRequest, observed_utc_ns: int
) -> bool:
    if (
        approval.order_kind is not OrderKind.LIMIT
        or request.order_type is not OrderKind.LIMIT
        or approval.entry_price is None
        or request.price is None
        or not _approved_entry_tif_matches(approval, request, observed_utc_ns)
        or not _approved_entry_envelope_matches(approval, request)
    ):
        return False
    return (
        request.price <= approval.entry_price
        if approval.side is Side.BUY
        else request.price >= approval.entry_price
    )


def _intent_request_authorized(
    record: IntentRecord, request: PlannedRequest, recheck: RiskVerdict, observed_utc_ns: int
) -> bool:
    if recheck.effect is RiskIntentEffect.RISK_REDUCING:
        return _safety_request(request)
    approval = record.approval
    if approval is None:
        return False
    approval.verify()
    if isinstance(approval, ApprovedOrderIntent):
        return (
            isinstance(request, OrderRequest)
            and recheck.management_action is None
            and not request.reduce_only
            and request.side is approval.side
            and _approved_entry_request_matches(approval, request, observed_utc_ns)
            and recheck.approved_quantity is not None
            and request.quantity <= min(approval.quantity, recheck.approved_quantity)
        )
    return (
        recheck.management_action is approval.action
        and recheck.approved_quantity == approval.held_quantity
        and _approved_protection_request(approval, request)
    )


def _intent_dispatch(
    record: IntentRecord, evidence: IntentDispatchEvidence
) -> tuple[IntentRecord, tuple[IntentEffectKind | RiskCode, ...]]:
    if record.state is not IntentState.APPROVED:
        if record.state is IntentState.DISPATCHED or record.state in _INTENT_TERMINAL:
            return record, (RiskCode.DUPLICATE_INTENT,)
        raise ValueError("E2_ILLEGAL_INTENT_TRANSITION")
    if record.origin is not GateOrigin.SYSTEM and _intent_expired(record, evidence.observed_utc_ns):
        return replace(record, state=IntentState.EXPIRED), (IntentEffectKind.RELEASE_RESERVATION,)
    request = _intent_request(evidence.request)
    if (request.scope, request.key, request.dispatch_key.intent_id) != (
        record.scope,
        record.key,
        record.intent_id,
    ):
        raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
    _time(evidence.observed_utc_ns)
    _time(evidence.verdict_observed_utc_ns)
    _time(evidence.max_verdict_age_ns)
    if record.origin is GateOrigin.SYSTEM:
        if request != record.request or not _safety_request(request):
            raise ValueError("E2_SYSTEM_REQUEST_CHANGED")
    else:
        recheck = evidence.recheck
        if type(recheck) is not RiskVerdict:
            raise ValueError("E2_MISSING_RECHECK")
        recheck = _intent_verdict(recheck)
        stale = not (
            evidence.verdict_observed_utc_ns
            <= evidence.observed_utc_ns
            <= evidence.verdict_observed_utc_ns + evidence.max_verdict_age_ns
        )
        changed = (
            record.verdict is None
            or (recheck.intent_id, recheck.book, recheck.venue)
            != (record.intent_id, record.scope.book, record.scope.segment)
            or recheck.limit_set_hash != record.verdict.limit_set_hash
            or recheck.inputs_hash != record.verdict.inputs_hash
            or recheck.effect is not record.verdict.effect
            or recheck.management_action is not record.verdict.management_action
        )
        if stale or changed or recheck.dry_run or recheck.decision is VerdictDecision.REJECTED:
            return replace(record, state=IntentState.REJECTED), (
                IntentEffectKind.RELEASE_RESERVATION,
            )
        if not _intent_request_authorized(record, request, recheck, evidence.observed_utc_ns):
            return replace(record, state=IntentState.REJECTED), (
                IntentEffectKind.RELEASE_RESERVATION,
            )
    return replace(
        record, state=IntentState.DISPATCHED, dispatch_keys=(request.dispatch_key,), request=request
    ), (IntentEffectKind.DISPATCH_RECORDED,)


def _intent_decision(
    record: IntentRecord, evidence: IntentDecisionEvidence
) -> tuple[IntentRecord, tuple[IntentEffectKind | RiskCode, ...]]:
    if record.state is not IntentState.RECEIVED:
        return record, (RiskCode.DUPLICATE_INTENT,)
    if _intent_expired(record, evidence.observed_utc_ns):
        return replace(record, state=IntentState.EXPIRED), (IntentEffectKind.RELEASE_RESERVATION,)
    verdict = _intent_verdict(evidence.verdict)
    state = (
        IntentState.REJECTED
        if verdict.decision is VerdictDecision.REJECTED
        else IntentState.APPROVED
    )
    if verdict.dry_run:
        raise ValueError("E2_DRY_RUN_NOT_DISPATCHABLE")
    updated = replace(record, state=state, verdict=verdict, approval=evidence.approval)
    return updated, (
        (IntentEffectKind.RELEASE_RESERVATION,) if state is IntentState.REJECTED else ()
    )


def intent_step(
    record: IntentRecord, evidence: IntentEvidence
) -> tuple[IntentRecord, tuple[IntentEffectKind | RiskCode, ...]]:
    """Pure table5.4; tx1 evidence is supplied by its future transactional owner."""
    if type(record) is not IntentRecord:
        raise ValueError("E2_INVALID_INTENT")
    record = replace(record)
    if type(evidence) is IntentDispatchEvidence:
        return _intent_dispatch(record, evidence)
    if type(evidence) is IntentTimeEvidence:
        # SYSTEM safety intents (cancel, protection, emergency) carry deterministic ids
        # (PLAN 6), so a TTL expiry would refuse their only dispatch for good; as in
        # _intent_dispatch, the Phase 4 TTL applies to gated intents only.
        if (
            record.origin is not GateOrigin.SYSTEM
            and record.state in {IntentState.RECEIVED, IntentState.APPROVED}
            and _intent_expired(record, evidence.observed_utc_ns)
        ):
            return replace(record, state=IntentState.EXPIRED), (
                IntentEffectKind.RELEASE_RESERVATION,
            )
        return record, ()
    if type(evidence) is IntentDecisionEvidence:
        return _intent_decision(record, evidence)
    if type(evidence) is IntentOrderEvidence:
        return _intent_order(record, evidence)
    raise ValueError("E2_INVALID_INTENT_EVIDENCE")


class ProtectionReadState(StrEnum):
    UNKNOWN = "UNKNOWN"
    UNPROTECTED = "UNPROTECTED"
    PROTECTED = "PROTECTED"
    FLAT = "FLAT"


@dataclass(frozen=True, slots=True)
class ProtectionEvidence:
    """Actual bound query observations; the result is derived, never caller-verified."""

    position: ReadObservation[VenuePosition]
    orders: ReadObservation[tuple[VenueOrder, ...]]
    algos: ReadObservation[tuple[VenueAlgo, ...]]
    ledger_quantity: Decimal
    verification_started_mono_ns: int
    observed_mono_ns: int


def _protection_read[T](
    read: ReadObservation[T],
    scope: VenueScope,
    key: InstrumentKey,
    family: ContractFamily,
    client_id: str,
    minimum: int,
    now: int,
) -> VenueResult[T]:
    if type(read) is not ReadObservation or (read.scope, read.key, read.family, read.client_id) != (
        scope,
        key,
        family,
        client_id,
    ):
        raise ValueError("E2_PROTECTION_BINDING_MISMATCH")
    _time(read.observed_mono_ns)
    if not minimum <= read.observed_mono_ns <= now:
        raise ValueError("E2_STALE_PROTECTION_READ")
    return _result(read.result)


def _unique_protection_algos(rows: tuple[VenueAlgo, ...]) -> tuple[VenueAlgo, ...] | None:
    by_id: dict[str, VenueAlgo] = {}
    by_client: dict[str, VenueAlgo] = {}
    unique = []
    for row in rows:
        previous = by_id.get(row.algo_id)
        alias = None if row.client_id is None else by_client.get(row.client_id)
        if previous is not None or alias is not None:
            if (previous is not None and previous != row) or (alias is not None and alias != row):
                return None
            continue
        by_id[row.algo_id] = row
        if row.client_id is not None:
            by_client[row.client_id] = row
        unique.append(row)
    return tuple(unique)


def _protection_snapshots(
    evidence: ProtectionEvidence,
    scope: VenueScope,
    key: InstrumentKey,
    family: ContractFamily,
    client_id: str,
    minimum: int,
) -> tuple[VenuePosition, tuple[VenueOrder, ...], tuple[VenueAlgo, ...]] | None:
    position_result = _protection_read(
        evidence.position, scope, key, family, client_id, minimum, evidence.observed_mono_ns
    )
    orders_result = _protection_read(
        evidence.orders, scope, key, family, client_id, minimum, evidence.observed_mono_ns
    )
    algos_result = _protection_read(
        evidence.algos, scope, key, family, client_id, minimum, evidence.observed_mono_ns
    )
    if any(
        not result.outcome.data_trustworthy or result.snapshot is None
        for result in (position_result, orders_result, algos_result)
    ):
        return None
    if type(orders_result.snapshot) is not tuple or type(algos_result.snapshot) is not tuple:
        raise ValueError("E2_INVALID_PROTECTION_READ")
    if position_result.snapshot is None:
        return None
    position = _position(position_result.snapshot)
    if (position.scope, position.key, position.family) != (scope, key, family):
        raise ValueError("E2_PROTECTION_BINDING_MISMATCH")
    orders = tuple(VenueOrder.model_validate(row, strict=True) for row in orders_result.snapshot)
    algos = tuple(VenueAlgo.model_validate(row, strict=True) for row in algos_result.snapshot)
    bound_rows: tuple[VenueOrder | VenueAlgo, ...] = (*orders, *algos)
    for row in bound_rows:
        if (row.scope, row.key, row.family) != (scope, key, family):
            raise ValueError("E2_PROTECTION_BINDING_MISMATCH")
    unique_algos = _unique_protection_algos(algos)
    if unique_algos is None:
        return None
    return position, orders, unique_algos


def _position_cover(
    position: VenuePosition,
    own_algos: tuple[VenueAlgo, ...],
    stop: StopPlan,
) -> tuple[ProtectionReadState, Decimal]:
    quantity = abs(position.signed_quantity)
    mark = position.mark_price
    if mark is None:
        return ProtectionReadState.UNKNOWN, Decimal(0)
    long = position.signed_quantity > 0
    side = Side.SELL if long else Side.BUY
    cover = Decimal(0)
    for row in own_algos:
        trigger = row.trigger_price
        if (
            row.status is not AlgoStatus.NEW
            or row.algo_type.value != "STOP_MARKET"
            or row.working_type.value != "MARK_PRICE"
            or row.side is not side
            or trigger is None
            or trigger <= 0
            or (long and not stop.trigger_price <= trigger < mark)
            or (not long and not mark < trigger <= stop.trigger_price)
        ):
            continue
        liquidation = position.liquidation_price
        if (
            liquidation is not None
            and liquidation > 0
            and ((long and trigger <= liquidation) or (not long and trigger >= liquidation))
        ):
            continue
        if row.close_position is True and row.quantity is None and row.reduce_only is False:
            return ProtectionReadState.PROTECTED, quantity
        if row.reduce_only is True and row.close_position is False and row.quantity is not None:
            with localcontext(_ARITHMETIC):
                cover += row.quantity
    return (
        (ProtectionReadState.PROTECTED, cover)
        if cover >= quantity
        else (ProtectionReadState.UNPROTECTED, cover)
    )


def protection_read(
    evidence: ProtectionEvidence,
    scope: VenueScope,
    key: InstrumentKey,
    family: ContractFamily,
    client_id: str,
    stop: StopPlan,
    minimum: int,
) -> tuple[ProtectionReadState, Decimal]:
    """Pure query join. No native read failure becomes flat or missing protection."""
    if type(evidence) is not ProtectionEvidence or type(stop) is not StopPlan:
        raise ValueError("E2_INVALID_PROTECTION_EVIDENCE")
    _time(evidence.observed_mono_ns)
    _time(evidence.verification_started_mono_ns)
    if evidence.verification_started_mono_ns > evidence.observed_mono_ns:
        raise ValueError("E2_INVALID_VERIFICATION_TIME")
    if not _decimal(abs(evidence.ledger_quantity)):
        raise ValueError("E2_INVALID_LEDGER_QUANTITY")
    snapshots = _protection_snapshots(evidence, scope, key, family, client_id, minimum)
    if snapshots is None:
        return ProtectionReadState.UNKNOWN, Decimal(0)
    position, orders, algos = snapshots
    own_orders = tuple(row for row in orders if row.ownership is Ownership.OWN)
    own_algos = tuple(row for row in algos if row.ownership is Ownership.OWN)
    if any(row.status is OrderStatus.UNKNOWN for row in own_orders) or any(
        row.status is AlgoStatus.UNKNOWN for row in own_algos
    ):
        return ProtectionReadState.UNKNOWN, Decimal(0)
    working = any(
        row.status
        not in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED}
        for row in own_orders
    ) or any(
        row.status in {AlgoStatus.NEW, AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED}
        for row in own_algos
    )
    quantity = abs(position.signed_quantity)
    if quantity == 0:
        if evidence.ledger_quantity == 0 and not working:
            return ProtectionReadState.FLAT, Decimal(0)
        return ProtectionReadState.UNKNOWN, Decimal(0)
    if position.signed_quantity != evidence.ledger_quantity or position.mark_price is None:
        return ProtectionReadState.UNKNOWN, Decimal(0)
    return _position_cover(position, own_algos, stop)


def _intent_query_verified(record: IntentRecord, evidence: IntentOrderEvidence) -> bool:
    primary, query = evidence.primary, evidence.primary_query
    if query is None:
        return False
    minimum = primary.last_observed_mono_ns
    result = _protection_read(
        query,
        record.scope,
        record.key,
        record.family,
        primary.client_id,
        0 if minimum is None else minimum,
        query.observed_mono_ns,
    )
    native = result.snapshot
    if not result.outcome.data_trustworthy or native is None:
        return False
    if (native.scope, native.key, native.family) != (record.scope, record.key, record.family):
        raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
    if isinstance(native, VenueOrder):
        if isinstance(primary, OrderRecord):
            return (
                native.client_id == primary.client_id
                and native.order_id == primary.order_id
                and native.quantity == primary.quantity
                and native.executed_quantity == primary.cumulative_quantity
                and primary.state is not None
                and native.status.value == primary.state.value
            )
        return (
            native.order_id == primary.child_order_id
            and primary.state is not None
            and native.status.value == primary.state.value
            and native.executed_quantity == primary.engine_cumulative_quantity
            and (
                native.status is not OrderStatus.FILLED
                or native.executed_quantity == native.quantity
            )
        )
    return (
        isinstance(primary, AlgoRecord)
        and primary.child_order_id is None
        and native.algo_id == primary.algo_id
        and native.client_id == primary.client_id
        and primary.state is not None
        and native.status.value == primary.state.value
        and native.status in {AlgoStatus.CANCELED, AlgoStatus.EXPIRED, AlgoStatus.REJECTED}
    )


def _intent_order(
    record: IntentRecord, evidence: IntentOrderEvidence
) -> tuple[IntentRecord, tuple[IntentEffectKind | RiskCode, ...]]:
    if record.state in _INTENT_TERMINAL:
        return record, ()
    if record.state is not IntentState.DISPATCHED or record.request is None:
        raise ValueError("E2_ILLEGAL_INTENT_TRANSITION")
    primary = replace(evidence.primary)
    if (primary.scope, primary.key, primary.family, primary.client_id) != (
        record.scope,
        record.key,
        record.family,
        record.request.client_id,
    ):
        raise ValueError("E2_INTENT_IDENTITY_MISMATCH")
    state = None if primary.state is None else primary.state.value
    quantity = (
        primary.cumulative_quantity
        if isinstance(primary, OrderRecord)
        else primary.engine_cumulative_quantity
    )
    if state == "UNKNOWN":
        return record, (IntentEffectKind.KEEP_FROZEN_RESERVATION,)
    if quantity == 0 and state in {"REJECTED", "ABSENT"}:
        return replace(record, state=IntentState.FAILED), (IntentEffectKind.RELEASE_RESERVATION,)
    verified = _intent_query_verified(record, evidence)
    protected = record.protected_quantity
    protection_status: ProtectionReadState | None = None
    if evidence.protection is not None:
        stop = record.approval.stop if record.approval is not None else evidence.required_stop
        query = evidence.primary_query
        minimum = 0 if query is None else query.observed_mono_ns
        protection_status, covered = protection_read(
            evidence.protection,
            record.scope,
            record.key,
            record.family,
            primary.client_id,
            stop,
            minimum,
        )
        if protection_status is ProtectionReadState.PROTECTED and covered >= quantity:
            protected = max(protected, quantity)
    updated = replace(record, protected_quantity=protected)
    increasing = isinstance(record.request, OrderRequest) and not record.request.reduce_only
    protection_ok = protection_status in {ProtectionReadState.PROTECTED, ProtectionReadState.FLAT}
    fills_covered = not increasing or protected >= quantity
    if (
        verified
        and state in {"FILLED", "CANCELED", "EXPIRED", "REJECTED", "ABSENT"}
        and (quantity == 0 or (fills_covered and protection_ok))
    ):
        return replace(updated, state=IntentState.COMPLETED), ()
    return updated, (IntentEffectKind.VERIFY_PROTECTION,)


class ExitReason(StrEnum):
    """GL2.8/OP3 canonical exit vocabulary; B first, A appended.

    This DATA vocabulary adds no exit producer, FSM effect, dispatch or authority.
    The E11 durable exit consumer remains a separate unfinished obligation.
    """

    STOP_LOSS_HIT = "STOP_LOSS_HIT"
    TAKE_PROFIT_HIT = "TAKE_PROFIT_HIT"
    TRAILING_STOP_HIT = "TRAILING_STOP_HIT"
    LIQUIDATION = "LIQUIDATION"
    ADL = "ADL"
    WIND_DOWN = "WIND_DOWN"
    AI_OUTAGE_POLICY = "AI_OUTAGE_POLICY"
    PROTECTION_UNVERIFIABLE = "PROTECTION_UNVERIFIABLE"
    STAGE_DEMOTION = "STAGE_DEMOTION"
    ACCOUNT_BREACH = "ACCOUNT_BREACH"
    EXTERNAL_CLOSE = "EXTERNAL_CLOSE"
    TIME_STOP_HIT = "TIME_STOP_HIT"
    PLAN_INVALIDATED = "PLAN_INVALIDATED"
    FUNDING_AVOIDANCE = "FUNDING_AVOIDANCE"
    CLUSTER_DRIFT_REDUCE = "CLUSTER_DRIFT_REDUCE"
    TRADFI_SESSION_CLOSE = "TRADFI_SESSION_CLOSE"
    BTC_SHOCK_TIGHTEN = "BTC_SHOCK_TIGHTEN"
    THESIS_INVALIDATED = "THESIS_INVALIDATED"
    REGIME_CHANGE = "REGIME_CHANGE"
    TARGET_REACHED = "TARGET_REACHED"
    MOMENTUM_EXHAUSTION = "MOMENTUM_EXHAUSTION"
    REVERSAL = "REVERSAL"
    RISK_INCREASE = "RISK_INCREASE"
    LIQUIDITY_CHANGE = "LIQUIDITY_CHANGE"
    BETTER_OPPORTUNITY = "BETTER_OPPORTUNITY"
    PORTFOLIO_RISK = "PORTFOLIO_RISK"
    EMERGENCY = "EMERGENCY"


class TradeState(StrEnum):
    PENDING_ENTRY = "PENDING_ENTRY"
    OPENING = "OPENING"
    OPEN_PROTECTED = "OPEN_PROTECTED"
    OPEN_UNPROTECTED = "OPEN_UNPROTECTED"
    ADJUSTING = "ADJUSTING"
    CLOSING = "CLOSING"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class TradeAction(StrEnum):
    ADJUST = "ADJUST"
    CLOSE = "CLOSE"
    EMERGENCY_CLOSE = "EMERGENCY_CLOSE"
    UNCERTAIN = "UNCERTAIN"


class TradeEffectKind(StrEnum):
    PROTECT_FILL = "PROTECT_FILL"
    VERIFY = "VERIFY"
    PROTECTION_MISSING = "PROTECTION_MISSING"
    EMERGENCY_CLOSE = "EMERGENCY_CLOSE"
    TRADE_COMPLETED = "TRADE_COMPLETED"


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRecord:
    trade_id: str
    scope: VenueScope
    key: InstrumentKey
    family: ContractFamily
    state: TradeState
    entry_client_id: str
    entry_client_ids: tuple[str, ...]
    entry_side: Side
    reference_price: Decimal
    stop: StopPlan
    filled_quantity: Decimal
    fill_ids: tuple[tuple[str, str], ...]
    first_fill_mono_ns: int | None
    protection_deadline_mono_ns: int
    protection_verified_mono_ns: int | None
    last_reconcile_mono_ns: int | None
    closing_client_id: str | None
    closing_order_id: str | None
    entry_to_stop_window_ns: int | None
    slippage_bps: Decimal | None
    verification_latency_ns: int | None
    reduced_quantity: Decimal = Decimal(0)
    """Own opposite-side reduce/close/stop/take-profit fills; filled_quantity never shrinks."""

    def __post_init__(self) -> None:
        if (
            type(self.trade_id) is not str
            or not self.trade_id.startswith("trd_")
            or type(self.scope) is not VenueScope
            or type(self.key) is not InstrumentKey
            or self.scope.segment is not self.key.segment
            or type(self.family) is not ContractFamily
            or not self.family.is_known
            or type(self.state) is not TradeState
            or type(self.entry_side) is not Side
            or self.entry_side not in {Side.BUY, Side.SELL}
            or not _decimal(self.reference_price)
            or self.reference_price == 0
            or not _decimal(self.filled_quantity)
            or type(self.stop) is not StopPlan
            or type(self.fill_ids) is not tuple
            or len(set(self.fill_ids)) != len(self.fill_ids)
            or OWN_CLIENT_ID_RE.fullmatch(self.entry_client_id) is None
        ):
            raise ValueError("E2_INVALID_TRADE")
        if not _decimal(self.reduced_quantity) or self.reduced_quantity > self.filled_quantity:
            raise ValueError("E2_INVALID_TRADE_QUANTITY")
        if (
            type(self.entry_client_ids) is not tuple
            or self.entry_client_id not in self.entry_client_ids
            or (len(set(self.entry_client_ids)) != len(self.entry_client_ids))
        ):
            raise ValueError("E2_INVALID_TRADE_CLIENTS")
        for identifier in self.entry_client_ids:
            if (
                type(identifier) is not str
                or OWN_CLIENT_ID_RE.fullmatch(identifier) is None
                or (identifier[3] != _BOOK_LETTER[self.scope.book])
            ):
                raise ValueError("E2_INVALID_TRADE_CLIENTS")
        object.__setattr__(self, "stop", StopPlan.model_validate(self.stop, strict=True))
        for value in (
            self.first_fill_mono_ns,
            self.protection_deadline_mono_ns,
            self.protection_verified_mono_ns,
            self.last_reconcile_mono_ns,
            self.entry_to_stop_window_ns,
            self.verification_latency_ns,
        ):
            if value is not None:
                _time(value)
        if (
            self.closing_client_id is not None
            and OWN_CLIENT_ID_RE.fullmatch(self.closing_client_id) is None
        ):
            raise ValueError("E2_INVALID_TRADE")
        if self.closing_order_id is not None and (
            type(self.closing_order_id) is not str
            or not self.closing_order_id
            or "\x00" in self.closing_order_id
        ):
            raise ValueError("E2_INVALID_TRADE")
        if self.slippage_bps is not None and not _decimal(abs(self.slippage_bps)):
            raise ValueError("E2_INVALID_TRADE")

    @property
    def open_quantity(self) -> Decimal:
        """Entry fills less own reductions: the size this trade still holds."""
        with localcontext(_ARITHMETIC):
            return self.filled_quantity - self.reduced_quantity


@dataclass(frozen=True, slots=True)
class TradeFillEvidence:
    fills: tuple[VenueFill, ...]
    observed_mono_ns: int


@dataclass(frozen=True, slots=True)
class TradeReconcileEvidence:
    protection: ProtectionEvidence
    primary: OrderRecord | None
    closing_order: VenueOrder | None


@dataclass(frozen=True, slots=True)
class TradeCommandEvidence:
    """Observation of a dispatched command; this model grants no send authority."""

    action: TradeAction
    request: OrderRequest | AlgoRequest | None
    observed_mono_ns: int
    protection_approval: ApprovedProtectionIntent | None


type TradeEvidence = (
    TradeFillEvidence | TradeReconcileEvidence | TradeCommandEvidence | TimerEvidence
)


_REDUCING_ROLES: Final = frozenset(
    {
        "red",
        "cls",
        "stp",
        "tkp",
        "trl",
        "emg",
        "bkp",
        "brc",
        "lqr",
        "xsc",
        "kfl",
        "lgu",
        "gps",
        "gfl",
        "gfd",
    }
)


def _trade_reduce_fill(record: TradeRecord, fill: VenueFill) -> bool:
    """An own opposite-side fill of a reducing role on this trade's book and instrument.

    Entry roles (ent, add, rpl, man) and drills never reduce a trade; an unbound or
    foreign opposite fill stays a binding mismatch for the caller.
    """
    cid = fill.client_id
    return (
        (fill.scope, fill.key, fill.ownership) == (record.scope, record.key, Ownership.OWN)
        and fill.side is (Side.SELL if record.entry_side is Side.BUY else Side.BUY)
        and cid is not None
        and OWN_CLIENT_ID_RE.fullmatch(cid) is not None
        and cid[:3] in _REDUCING_ROLES
        and cid[3] == _BOOK_LETTER[record.scope.book]
    )


@dataclass(slots=True)
class _TradeFillBatch:
    seen: set[tuple[str, str]]
    quantity: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)
    reduced: Decimal = Decimal(0)


def _trade_fill_batch(record: TradeRecord, fills: tuple[VenueFill, ...]) -> _TradeFillBatch:
    """New entry fills (quantity, cost) and own reductions, each native identity once."""
    batch = _TradeFillBatch(set(record.fill_ids))
    for raw in fills:
        fill = VenueFill.model_validate(raw, strict=True)
        reducing = _trade_reduce_fill(record, fill)
        if not reducing and (
            (fill.scope, fill.key, fill.side, fill.ownership)
            != (record.scope, record.key, record.entry_side, Ownership.OWN)
            or fill.client_id not in record.entry_client_ids
        ):
            raise ValueError("E2_TRADE_FILL_BINDING_MISMATCH")
        identity = (fill.order_id, fill.trade_id)
        if identity in batch.seen:
            continue
        batch.seen.add(identity)
        with localcontext(_ARITHMETIC):
            if reducing:
                batch.reduced += fill.quantity
            else:
                batch.quantity += fill.quantity
                batch.cost += fill.quantity * fill.price
    return batch


def _trade_fills(
    record: TradeRecord, evidence: TradeFillEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    if record.state is TradeState.CLOSED or type(evidence.fills) is not tuple:
        raise ValueError("E2_ILLEGAL_TRADE_TRANSITION")
    _time(evidence.observed_mono_ns)
    batch = _trade_fill_batch(record, evidence.fills)
    seen, quantity, cost = batch.seen, batch.quantity, batch.cost
    with localcontext(_ARITHMETIC):
        reduced_total = record.reduced_quantity + batch.reduced
    if reduced_total > record.filled_quantity + quantity:
        # More reduced than this trade ever filled: not attributable, never a flip.
        raise ValueError("E2_TRADE_REDUCE_EXCEEDS_FILL")
    if quantity == 0:
        if batch.reduced == 0:
            return record, ()
        # A reduction never weakens a verified cover (reduce-only or closePosition).
        return replace(record, reduced_quantity=reduced_total, fill_ids=tuple(sorted(seen))), ()
    first = record.first_fill_mono_ns
    if first is None:
        first = evidence.observed_mono_ns
    with localcontext(_ARITHMETIC):
        price = cost / quantity
        batch_slip = (price / record.reference_price - 1) * Decimal(10_000)
        if record.entry_side is Side.SELL:
            batch_slip = -batch_slip
        total = record.filled_quantity + quantity
        slip: Decimal | None = batch_slip
        if record.filled_quantity > 0:
            slip = (
                None
                if record.slippage_bps is None
                else (record.slippage_bps * record.filled_quantity + batch_slip * quantity) / total
            )
    state = TradeState.OPENING if record.state is TradeState.PENDING_ENTRY else record.state
    if state is TradeState.OPEN_PROTECTED:
        state = TradeState.ADJUSTING
    return replace(
        record,
        state=state,
        filled_quantity=total,
        reduced_quantity=reduced_total,
        fill_ids=tuple(sorted(seen)),
        first_fill_mono_ns=first,
        protection_verified_mono_ns=None,
        slippage_bps=slip,
    ), (TradeEffectKind.PROTECT_FILL,)


def _trade_flat(
    record: TradeRecord, updated: TradeRecord, evidence: TradeReconcileEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    primary = evidence.primary
    empty_entry = (
        record.state is TradeState.PENDING_ENTRY
        and primary is not None
        and (primary.scope, primary.key, primary.family, primary.client_id)
        == (record.scope, record.key, record.family, record.entry_client_id)
        and primary.state in TERMINAL
        and primary.cumulative_quantity == 0
        and primary.last_source is EvidenceSource.QUERY
    )
    if record.state in {TradeState.CLOSING, TradeState.UNKNOWN} or empty_entry:
        return replace(updated, state=TradeState.CLOSED), (TradeEffectKind.TRADE_COMPLETED,)
    return replace(updated, state=TradeState.UNKNOWN, protection_verified_mono_ns=None), (
        TradeEffectKind.VERIFY,
    )


def _trade_close_matches(record: TradeRecord, close: VenueOrder | None) -> bool:
    if close is None or (close.scope, close.key, close.family, close.ownership) != (
        record.scope,
        record.key,
        record.family,
        Ownership.OWN,
    ):
        return False
    if record.closing_order_id is not None:
        return close.order_id == record.closing_order_id
    return record.closing_client_id is not None and close.client_id == record.closing_client_id


def _trade_protected(
    record: TradeRecord, updated: TradeRecord, evidence: TradeReconcileEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    facts = evidence.protection
    if record.state is TradeState.PENDING_ENTRY:
        return updated, (TradeEffectKind.VERIFY,)
    if record.state is TradeState.CLOSING:
        close = evidence.closing_order
        if close is None or not _trade_close_matches(record, close):
            return updated, (TradeEffectKind.VERIFY,)
        if close.status not in {OrderStatus.CANCELED, OrderStatus.EXPIRED}:
            return updated, (TradeEffectKind.VERIFY,)
    first = record.first_fill_mono_ns
    window = record.entry_to_stop_window_ns
    if window is None and first is not None:
        window = facts.observed_mono_ns - first
    if window is not None and window < 0:
        raise ValueError("E2_STALE_PROTECTION_READ")
    return replace(
        updated,
        state=TradeState.OPEN_PROTECTED,
        closing_client_id=None,
        closing_order_id=None,
        protection_verified_mono_ns=facts.observed_mono_ns,
        entry_to_stop_window_ns=window,
        verification_latency_ns=facts.observed_mono_ns - facts.verification_started_mono_ns,
    ), ()


def _trade_reconcile(
    record: TradeRecord, evidence: TradeReconcileEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    facts = evidence.protection
    minimum = record.last_reconcile_mono_ns
    status, _ = protection_read(
        facts,
        record.scope,
        record.key,
        record.family,
        record.entry_client_id,
        record.stop,
        0 if minimum is None else minimum,
    )
    position = facts.position.result.snapshot
    if status in {ProtectionReadState.PROTECTED, ProtectionReadState.UNPROTECTED} and (
        position is None or (position.signed_quantity > 0) != (record.entry_side is Side.BUY)
    ):
        status = ProtectionReadState.UNKNOWN
    updated = replace(record, last_reconcile_mono_ns=facts.observed_mono_ns)
    if record.state is TradeState.OPEN_PROTECTED and status is ProtectionReadState.UNPROTECTED:
        rows = facts.algos.result.snapshot
        if rows is not None:
            for row in rows:
                if (
                    row.ownership is Ownership.OWN
                    and row.algo_type.value == "STOP_MARKET"
                    and (
                        row.status in {AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED}
                        and row.child_order_id is not None
                        and row.side is not record.entry_side
                    )
                ):
                    return replace(
                        updated,
                        state=TradeState.CLOSING,
                        closing_client_id=None,
                        closing_order_id=row.child_order_id,
                        protection_verified_mono_ns=None,
                    ), (TradeEffectKind.VERIFY,)
    if status is ProtectionReadState.UNKNOWN:
        return replace(updated, state=TradeState.UNKNOWN, protection_verified_mono_ns=None), (
            TradeEffectKind.VERIFY,
        )
    if status is ProtectionReadState.FLAT:
        return _trade_flat(record, updated, evidence)
    if status is ProtectionReadState.PROTECTED:
        return _trade_protected(record, updated, evidence)
    state = record.state
    if state not in {TradeState.PENDING_ENTRY, TradeState.CLOSING}:
        state = TradeState.OPEN_UNPROTECTED
    effects: tuple[TradeEffectKind, ...] = (TradeEffectKind.PROTECTION_MISSING,)
    if facts.observed_mono_ns >= record.protection_deadline_mono_ns:
        effects += (TradeEffectKind.EMERGENCY_CLOSE,)
    return replace(updated, state=state, protection_verified_mono_ns=None), effects


def _trade_timer(
    record: TradeRecord, evidence: TimerEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    _time(evidence.observed_mono_ns)
    if record.state in {
        TradeState.OPENING,
        TradeState.ADJUSTING,
        TradeState.OPEN_UNPROTECTED,
        TradeState.UNKNOWN,
    } and (
        evidence.observed_mono_ns >= record.protection_deadline_mono_ns
        and record.protection_verified_mono_ns is None
    ):
        state = record.state if record.state is TradeState.UNKNOWN else TradeState.OPEN_UNPROTECTED
        return replace(record, state=state), (
            TradeEffectKind.PROTECTION_MISSING,
            TradeEffectKind.EMERGENCY_CLOSE,
        )
    return record, ()


def _trade_adjust(
    record: TradeRecord,
    evidence: TradeCommandEvidence,
    request: OrderRequest | AlgoRequest,
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    if isinstance(request, OrderRequest):
        if not request.reduce_only:
            if request.side is not record.entry_side or not request.client_id.startswith("add"):
                raise ValueError("E2_ADD_BINDING_MISMATCH")
            clients = tuple(dict.fromkeys((*record.entry_client_ids, request.client_id)))
            return replace(
                record,
                state=TradeState.ADJUSTING,
                entry_client_ids=clients,
                protection_verified_mono_ns=None,
            ), ()
        if request.side is record.entry_side:
            raise ValueError("E2_REDUCE_BINDING_MISMATCH")
        return replace(record, state=TradeState.ADJUSTING, protection_verified_mono_ns=None), ()
    if request.side is record.entry_side or not (request.reduce_only or request.close_position):
        raise ValueError("E2_PROTECTION_COMMAND_MISMATCH")
    if request.algo_type.value != "STOP_MARKET":
        return replace(record, state=TradeState.ADJUSTING, protection_verified_mono_ns=None), ()
    trigger = request.trigger_price
    if trigger is None or request.working_type.value != "MARK_PRICE" or request.price_protect:
        raise ValueError("E2_PROTECTION_COMMAND_MISMATCH")
    loosens = (
        trigger < record.stop.trigger_price
        if record.entry_side is Side.BUY
        else trigger > record.stop.trigger_price
    )
    if loosens:
        approval = evidence.protection_approval
        if type(approval) is not ApprovedProtectionIntent:
            raise ValueError("E2_MISSING_PROTECTION_APPROVAL")
        approval.verify()
        if (
            approval.book,
            approval.key,
            approval.family,
            approval.trade_ref,
            approval.stop.trigger_price,
        ) != (record.scope.book, record.key, record.family, record.trade_id, trigger):
            raise ValueError("E2_PROTECTION_APPROVAL_MISMATCH")
    stop = StopPlan.model_validate(
        record.stop.model_copy(
            update={
                "trigger_price": trigger,
                "close_position": request.close_position,
                "quantity": request.quantity,
            }
        ),
        strict=True,
    )
    return replace(
        record, state=TradeState.ADJUSTING, stop=stop, protection_verified_mono_ns=None
    ), ()


def _trade_emergency_allowed(record: TradeRecord, evidence: TradeCommandEvidence) -> bool:
    """The reduce-only close the timer asks for must be recordable wherever it asks.

    _trade_timer emits EMERGENCY_CLOSE in OPENING, ADJUSTING, OPEN_UNPROTECTED and UNKNOWN
    once the unverified protection deadline has passed. OPEN_UNPROTECTED and UNKNOWN accept
    the reduce-only close at any time (a missing or unknown cover never refuses it);
    OPENING/ADJUSTING only after that deadline.
    """
    if record.state in {TradeState.OPEN_UNPROTECTED, TradeState.UNKNOWN}:
        return True
    return (
        record.state in {TradeState.OPENING, TradeState.ADJUSTING}
        and record.protection_verified_mono_ns is None
        and evidence.observed_mono_ns >= record.protection_deadline_mono_ns
    )


def _trade_command(
    record: TradeRecord, evidence: TradeCommandEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    _time(evidence.observed_mono_ns)
    if evidence.action is TradeAction.UNCERTAIN:
        if evidence.request is not None:
            raise ValueError("E2_INVALID_TRADE_COMMAND")
        return replace(record, state=TradeState.UNKNOWN, protection_verified_mono_ns=None), (
            TradeEffectKind.VERIFY,
        )
    request = evidence.request
    if not isinstance(request, (OrderRequest, AlgoRequest)) or (request.scope, request.key) != (
        record.scope,
        record.key,
    ):
        raise ValueError("E2_TRADE_COMMAND_BINDING_MISMATCH")
    if evidence.action is TradeAction.ADJUST and record.state is TradeState.OPEN_PROTECTED:
        return _trade_adjust(record, evidence, request)
    if evidence.action in {TradeAction.CLOSE, TradeAction.EMERGENCY_CLOSE} and (
        record.state is TradeState.OPEN_PROTECTED
        or (
            evidence.action is TradeAction.EMERGENCY_CLOSE
            and _trade_emergency_allowed(record, evidence)
        )
    ):
        if (
            not isinstance(request, OrderRequest)
            or not request.reduce_only
            or request.side is record.entry_side
        ):
            raise ValueError("E2_CLOSE_REQUIRES_REDUCE_ONLY")
        return replace(record, state=TradeState.CLOSING, closing_client_id=request.client_id), ()
    raise ValueError("E2_ILLEGAL_TRADE_TRANSITION")


def trade_step(
    record: TradeRecord, evidence: TradeEvidence
) -> tuple[TradeRecord, tuple[TradeEffectKind, ...]]:
    """GL2.11/EX-TT transitions; only a verified join discharges protection alarms."""
    if type(record) is not TradeRecord:
        raise ValueError("E2_INVALID_TRADE")
    record = replace(record)
    if record.state is TradeState.CLOSED:
        return record, ()
    if type(evidence) is TradeFillEvidence:
        return _trade_fills(record, evidence)
    if type(evidence) is TradeReconcileEvidence:
        return _trade_reconcile(record, evidence)
    if type(evidence) is TimerEvidence:
        return _trade_timer(record, evidence)
    if type(evidence) is TradeCommandEvidence:
        return _trade_command(record, evidence)
    raise ValueError("E2_INVALID_TRADE_EVIDENCE")
