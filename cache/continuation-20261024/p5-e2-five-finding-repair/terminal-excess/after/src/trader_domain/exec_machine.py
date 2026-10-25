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
from enum import StrEnum
from typing import Final

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, OrderStatus
from trader_domain.exec_ids import OWN_CLIENT_ID_RE
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import (
    AckSemantics,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey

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
    if order.scope.segment not in {ContractVenue.USD_M, ContractVenue.COIN_M}:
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
