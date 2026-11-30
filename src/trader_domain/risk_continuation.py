"""Explicit PAPER child-check operands, never a reservation or execution grant."""

from dataclasses import dataclass
from fractions import Fraction

from trader_domain.exchange_models import OrderStatus, PositionDirection, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_inputs import NativePaperSourceV2, RiskInputs
from trader_domain.risk_intent import IntentAction, OrderKind, RiskBook, TimeInForce, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import (
    ReservationEventKind,
    ReservationItem,
    ReservationPhase,
    schedule_view,
)
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import Tif


@dataclass(frozen=True, slots=True)
class SliceContinuation:
    """The immutable original parent answer and the one proposed next child key.

    The application must establish the genuine committed receipt. Both pure risk
    calculations independently bind these operands to the native financial source
    and its open reservation schedule. Constructing this DATA grants nothing.
    """

    prior: GateAnswer
    key: DispatchKey


@dataclass(frozen=True, slots=True)
class ContinuationQuantities:
    reservation_id: str
    sent_quantity: Fraction
    filled_quantity: Fraction
    unsent_quantity: Fraction
    client_ids: tuple[str, ...]


def _require(condition: object) -> None:
    if not condition:
        raise ValueError("PAPER_SLICE_CONTINUATION_REQUIRED")


def _parent(intent: TradeIntent, continuation: SliceContinuation) -> ApprovedOrderIntent:
    _require(type(continuation) is SliceContinuation and intent.book is RiskBook.PAPER)
    parent = continuation.prior.approval
    _require(parent is not None)
    if parent is None:
        raise ValueError("PAPER_SLICE_PARENT_APPROVAL_REQUIRED")
    parent.verify()
    _require(
        intent.action in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}
        and intent.order_kind is OrderKind.LIMIT
        and intent.time_in_force is TimeInForce.GTX
        and parent.book is RiskBook.PAPER
        and parent.intent_id == intent.intent_id
        and parent.key == intent.instrument_key
        and parent.time_in_force is TimeInForce.GTX
        and parent.entry_price == intent.entry_price
        and parent.verdict_hash == continuation.prior.verdict.verdict_hash
        and parent.reservation_id is not None
    )
    return parent


def _reservation(
    intent: TradeIntent, inputs: RiskInputs, parent: ApprovedOrderIntent,
) -> tuple[NativePaperSourceV2, ReservationItem]:
    source = inputs.native_paper
    _require(type(source) is NativePaperSourceV2 and source.recheck is None)
    if type(source) is not NativePaperSourceV2:
        raise TypeError("PAPER_SLICE_NATIVE_SOURCE_REQUIRED")
    ledger = source.evaluation_ledger
    own = [row for row in ledger.items if row.spec.original.reservation_id == parent.reservation_id]
    _require(ledger.book is RiskBook.PAPER and len(own) == 1)
    item = own[0]
    original = item.spec.original
    declared_stop = None if intent.protection is None else intent.protection.stop
    _require(
        item.phase is ReservationPhase.DISPATCHED and not item.conflicts
        and original.intent_id == intent.intent_id and original.book is intent.book
        and original.key == intent.instrument_key and original.quantity == parent.quantity
        and original.entry_price == parent.entry_price and declared_stop is not None
        and original.stop_price == declared_stop.trigger_price
        and original.valid_until_utc_ns == parent.valid_until_utc_ns
    )
    _require(not any(
        row.reservation_id != original.reservation_id and row.key == original.key
        for row in inputs.reservations
    ))
    _require(not any(
        row.spec.original.reservation_id != original.reservation_id
        and (row.conflicts or row.phase in {ReservationPhase.DISPATCHED, ReservationPhase.UNKNOWN})
        for row in ledger.items
    ))
    return source, item


def _shares(
    item: ReservationItem, continuation: SliceContinuation,
) -> ContinuationQuantities:
    schedule = schedule_view(item)
    _require(schedule is not None and not schedule.ended)
    if schedule is None:
        raise ValueError("PAPER_SLICE_OPEN_SCHEDULE_REQUIRED")
    shares = schedule.shares
    key = continuation.key
    _require(
        key.intent_id == item.spec.original.intent_id
        and key.purpose is DispatchPurpose.PRIMARY and key.attempt == 0
        and key.slice == len(shares) and key.slice > 0
    )
    terminal = {
        event.binding.client_order_id: event.units for event in item.events
        if event.kind is ReservationEventKind.TERMINAL
    }
    client_ids = tuple(client_id for client_id, _ in shares)
    _require(
        set(terminal) == set(client_ids)
        and all(value is not None for value in terminal.values())
    )
    filled = sum((value for value in terminal.values() if value is not None), Fraction(0))
    sent = sum((Fraction(quantity) for _, quantity in shares), Fraction(0))
    remaining = Fraction(item.spec.original.quantity) - sent
    _require(filled == item.known_filled_units and 0 <= filled <= sent and remaining > 0)
    return ContinuationQuantities(
        item.spec.original.reservation_id, sent, filled, remaining, client_ids,
    )


def _native_history(
    inputs: RiskInputs, source: NativePaperSourceV2, parent: ApprovedOrderIntent,
    quantities: ContinuationQuantities,
) -> None:
    cut, _policy = source.economic_source.validated_originals()
    engines = [
        engine for state in cut.states for engine in state.engines
        if engine.profile.key == parent.key
    ]
    _require(len(engines) == 1)
    engine = engines[0]
    orders = {order.request.client_id: order for order in engine.orders}
    item = next(row for row in source.evaluation_ledger.items
                if row.spec.original.reservation_id == quantities.reservation_id)
    schedule = schedule_view(item)
    if schedule is None:
        raise ValueError("PAPER_SLICE_OPEN_SCHEDULE_REQUIRED")
    actual = Fraction(0)
    for index, (client_id, quantity) in enumerate(schedule.shares):
        order = orders.get(client_id)
        terminal = next(event.units for event in item.events
                        if event.kind is ReservationEventKind.TERMINAL
                        and event.binding.client_order_id == client_id)
        if order is None:
            _require(terminal == 0)  # A genuine NOT_SENT child has no venue order.
            continue
        request = order.request
        _require(
            request.dispatch_key == DispatchKey(parent.intent_id, DispatchPurpose.PRIMARY, 0, index)
            and request.key == parent.key and request.scope.book is RiskBook.PAPER
            and request.quantity == quantity and request.price == parent.entry_price
            and request.tif is Tif.GTX and request.side is parent.side and not request.reduce_only
            and order.status in {OrderStatus.FILLED, OrderStatus.CANCELED,
                                 OrderStatus.EXPIRED, OrderStatus.REJECTED}
        )
        order_fills = sum((Fraction(fill.quantity) for fill in order.fills), Fraction(0))
        _require(order_fills == terminal)
        actual += order_fills
    sign = 1 if parent.side is Side.BUY else -1
    _require(actual == quantities.filled_quantity and Fraction(engine.quantity) == sign * actual)
    account = inputs.account(parent.key.venue)
    _require(account is not None)
    if account is None:
        raise ValueError("PAPER_SLICE_NATIVE_ACCOUNT_REQUIRED")
    _require(not any(row.key == parent.key for row in account.working_entries))
    held = [row for row in account.positions if row.key == parent.key]
    if actual == 0:
        _require(not held)
        return
    _require(len(held) == 1)
    position = held[0]
    _require(
        Fraction(position.quantity) == actual and position.leverage == parent.target_leverage
        and position.direction is (PositionDirection.LONG if sign > 0 else PositionDirection.SHORT)
        and position.stop_price is not None
        and sign * (Fraction(position.stop_price) - Fraction(parent.stop.trigger_price)) >= 0
    )


def continuation_quantities(
    intent: TradeIntent, inputs: RiskInputs, continuation: SliceContinuation,
) -> ContinuationQuantities:
    """L0's exact native continuation proof; the independent verifier repeats it.

    Original input rows and the reservation are retained. This identifies the
    one reservation whose unsent commitment is replaced by the candidate in the
    calculation, and proves its actual filled position is included exactly once.
    """
    parent = _parent(intent, continuation)
    source, item = _reservation(intent, inputs, parent)
    quantities = _shares(item, continuation)
    _native_history(inputs, source, parent, quantities)
    return quantities
