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
from decimal import Decimal
from enum import StrEnum
from typing import Final

from pydantic import ValidationError

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import OrderStatus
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
_NOT_FOUND: Final = -2013
_CANCEL_UNKNOWN: Final = frozenset({-2011, -2013})
_CLOCK_REFUSED: Final = -1021
_ENTRY_ROLES: Final = frozenset({"ent", "add", "rpl", "man"})
_BOOK_LETTER: Final = {
    RiskBook.LIVE: "L", RiskBook.PAPER: "P", RiskBook.SIMULATION: "S", RiskBook.BACKTEST: "B"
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


TERMINAL: Final = frozenset({
    OrderState.FILLED, OrderState.CANCELED, OrderState.EXPIRED, OrderState.REJECTED, OrderState.ABSENT
})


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


@dataclass(frozen=True, slots=True)
class OrderEffect:
    kind: EffectKind
    quantity: Decimal | None = None


def _uint(value: object) -> bool:
    return type(value) is int and value >= 0


def _decimal(value: object) -> bool:
    return type(value) is Decimal and value.is_finite() and value >= 0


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
            self.sent_mono_ns, self.sent_exchange_ms, self.acceptance_horizon_mono_ns,
            self.last_exchange_ms, self.verification_due_mono_ns,
        ):
            if value is not None:
                _time(value)
        if self.last_source is not None and type(self.last_source) is not EvidenceSource:
            raise ValueError("E2_INVALID_SOURCE")
        for value in (self.order_id, self.fills_cursor, self.expiry_reason_raw):
            if value is not None and (type(value) is not str or not value or "\x00" in value):
                raise ValueError("E2_INVALID_ORDER_TEXT")
        if self.pre_dispatch_position is not None:
            position = _position(self.pre_dispatch_position)
            if (position.scope, position.key, position.family) != (self.scope, self.key, self.family):
                raise ValueError("E2_SCOPE_MISMATCH")
            object.__setattr__(self, "pre_dispatch_position", position)
        if self.state in {None, OrderState.CREATED} and (
            self.sent_mono_ns is not None or self.sent_exchange_ms is not None
            or self.acceptance_horizon_mono_ns is not None or self.cumulative_quantity != 0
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


def _uncertain(order: OrderRecord) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    return replace(order, state=OrderState.UNKNOWN), _effect(
        EffectKind.FREEZE_ENTRY, EffectKind.KEEP_RESERVATION, EffectKind.VERIFY_ORDER
    )


def _local(order: OrderRecord, evidence: LocalEvidence) -> tuple[OrderRecord, tuple[OrderEffect, ...]]:
    _time(evidence.observed_mono_ns)
    if type(evidence.action) is not LocalAction:
        raise ValueError("E2_INVALID_LOCAL_ACTION")
    action = evidence.action
    if action is LocalAction.TX1_COMMITTED and order.state is None:
        return replace(order, state=OrderState.CREATED), _effect(EffectKind.HOLD_SYMBOL_LOCK)
    if action in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2} and order.state is OrderState.CREATED:
        return replace(order, state=OrderState.REJECTED), _effect(
            EffectKind.INTENT_FAILED, EffectKind.RELEASE_RESERVATION
        )
    if action is LocalAction.TX2_COMMITTED and order.state is OrderState.CREATED:
        if evidence.sent_exchange_ms is None or evidence.acceptance_horizon_mono_ns is None:
            raise ValueError("E2_MISSING_DISPATCH_TIMING")
        _time(evidence.sent_exchange_ms)
        _time(evidence.acceptance_horizon_mono_ns)
        return replace(
            order, state=OrderState.SENT, sent_mono_ns=evidence.observed_mono_ns,
            sent_exchange_ms=evidence.sent_exchange_ms,
            acceptance_horizon_mono_ns=evidence.acceptance_horizon_mono_ns,
        ), ()
    if action is LocalAction.CANCEL_SENT and order.state in {
        OrderState.ACKED, OrderState.PARTIALLY_FILLED
    }:
        return replace(order, pending_op=PendingOp.CANCEL), ()
    if action is LocalAction.RESTART_UNRESOLVED and order.state in {
        OrderState.SENT, OrderState.ACCEPTED_PENDING, OrderState.UNKNOWN
    }:
        return _uncertain(order)
    raise ValueError("E2_ILLEGAL_LOCAL_TRANSITION")


def _scope(order: OrderRecord, evidence: OrderEvidence | ReadObservation[object]) -> None:
    if (evidence.scope, evidence.key, evidence.family, evidence.client_id) != (
        order.scope, order.key, order.family, order.client_id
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
        return _Native(event.status, event.cumulative_quantity, event.order_id,
                       event.order_trade_time_ms, event.expiry_reason_raw)
    if evidence.event is not None or evidence.result is None:
        raise ValueError("E2_INVALID_READ_EVIDENCE")
    result = _result(evidence.result)
    if result.snapshot is None:
        return None
    snapshot = _order_snapshot(order, result.snapshot)
    return _Native(snapshot.status, snapshot.executed_quantity, snapshot.order_id,
                   snapshot.update_time_ms, None)
