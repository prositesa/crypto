"""Exact native normal-order fixture inputs; no producer result or program default is cached."""

from decimal import Decimal
from typing import Final, cast

from trader_domain import exec_machine as machine
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import MarginType, OrderStatus, OrderType, PositionSide, Side
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import EventStamp, OrderEvent
from trader_domain.venue_models import VenueOrder, VenuePosition, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
ZERO: Final = D(0)
S = machine.OrderState
E = machine.EffectKind
R = machine.EvidenceSource
CID: Final = "entL00" + "0" * 26
OTHER_CID: Final = "entL00" + "1" * 26
ORDER_ID: Final = "order-001"
SENT: Final = 10 * machine.NS_PER_SECOND
SETTLE: Final = machine.NS_PER_SECOND
HORIZON: Final = SENT + SETTLE
READ1: Final = HORIZON
READ2: Final = READ1 + machine.NS_PER_SECOND
NOW: Final = READ2
SIGN_MS: Final = 1000
EXCHANGE_MS: Final = 1100


def scope(segment: ContractVenue = ContractVenue.USD_M) -> VenueScope:
    return VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)


def position(own_scope: VenueScope | None = None, **changes: object) -> VenuePosition:
    own_scope = scope() if own_scope is None else own_scope
    values: dict[str, object] = {
        "scope": own_scope,
        "key": InstrumentKey(own_scope.segment, "BTCUSDT"),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "signed_quantity": D(0),
        "qty_unit": quantity_unit_of(own_scope.segment),
        "entry_price": None,
        "mark_price": None,
        "liquidation_price": None,
        "leverage": None,
        "margin_type": MarginType.ISOLATED,
        "margin_asset": "USDT",
        "unrealized_pnl": None,
        "update_time_ms": None,
    }
    values.update(changes)
    return VenuePosition.model_validate(values, strict=True)


def order(state: machine.OrderState | None = S.SENT, **changes: object) -> machine.OrderRecord:
    own_scope = scope()
    baseline = position(own_scope)
    values: dict[str, object] = {
        "scope": own_scope,
        "key": InstrumentKey(own_scope.segment, "BTCUSDT"),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "client_id": CID,
        "quantity": D(10),
        "settle_window_ns": SETTLE,
        "fills_cursor": "cursor-before-dispatch",
        "pre_dispatch_position": baseline,
        "state": state,
        "sent_mono_ns": None if state in {None, S.CREATED} else SENT,
        "sent_exchange_ms": None if state in {None, S.CREATED} else SIGN_MS,
        "acceptance_horizon_mono_ns": None if state in {None, S.CREATED} else HORIZON,
        "cumulative_quantity": D(10)
        if state is S.FILLED
        else D(1)
        if state is S.PARTIALLY_FILLED
        else D(0),
        "order_id": None,
        "pending_op": machine.PendingOp.NONE,
        "last_source": None,
        "last_exchange_ms": None,
        "last_observed_mono_ns": None,
        "verification_due_mono_ns": None,
        "expiry_reason_raw": None,
    }
    values.update(changes)
    return machine.OrderRecord(
        scope=cast("VenueScope", values["scope"]),
        key=cast("InstrumentKey", values["key"]),
        family=cast("ContractFamily", values["family"]),
        client_id=cast("str", values["client_id"]),
        quantity=cast("Decimal", values["quantity"]),
        settle_window_ns=cast("int", values["settle_window_ns"]),
        fills_cursor=cast("str | None", values["fills_cursor"]),
        pre_dispatch_position=cast("VenuePosition | None", values["pre_dispatch_position"]),
        state=cast("machine.OrderState | None", values["state"]),
        cumulative_quantity=cast("Decimal", values["cumulative_quantity"]),
        order_id=cast("str | None", values["order_id"]),
        pending_op=cast("machine.PendingOp", values["pending_op"]),
        sent_mono_ns=cast("int | None", values["sent_mono_ns"]),
        sent_exchange_ms=cast("int | None", values["sent_exchange_ms"]),
        acceptance_horizon_mono_ns=cast("int | None", values["acceptance_horizon_mono_ns"]),
        last_source=cast("machine.EvidenceSource | None", values["last_source"]),
        last_exchange_ms=cast("int | None", values["last_exchange_ms"]),
        last_observed_mono_ns=cast("int | None", values["last_observed_mono_ns"]),
        verification_due_mono_ns=cast("int | None", values["verification_due_mono_ns"]),
        expiry_reason_raw=cast("str | None", values["expiry_reason_raw"]),
    )


def snapshot(
    own: machine.OrderRecord,
    status: OrderStatus = OrderStatus.NEW,
    cumulative: Decimal = ZERO,
    **changes: object,
) -> VenueOrder:
    values: dict[str, object] = {
        "scope": own.scope,
        "key": own.key,
        "family": own.family,
        "order_id": ORDER_ID,
        "client_id": own.client_id,
        "side": Side.BUY,
        "order_type": OrderType.LIMIT,
        "status": status,
        "quantity": own.quantity,
        "executed_quantity": cumulative,
        "price": D(100),
        "average_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "reduce_only": False,
        "update_time_ms": EXCHANGE_MS,
        "ownership": Ownership.OWN,
    }
    values.update(changes)
    return VenueOrder.model_validate(values, strict=True)


def stream_event(
    own: machine.OrderRecord,
    status: OrderStatus,
    cumulative: Decimal | None,
    *,
    observed: int = NOW,
    **changes: object,
) -> OrderEvent:
    stamp = EventStamp(
        scope=own.scope,
        received_mono_ns=observed,
        received_utc_ns=0,
        event_time_ms=9000,
        transaction_time_ms=8000,
    )
    values: dict[str, object] = {
        "stamp": stamp,
        "key": own.key,
        "kind": "ORDER_TRADE_UPDATE",
        "order_id": ORDER_ID,
        "client_id": own.client_id,
        "execution_type": "TRADE",
        "status": status,
        "exchange_status": status.value,
        "original_quantity": own.quantity,
        "last_quantity": None,
        "cumulative_quantity": cumulative,
        "last_price": None,
        "order_price": None,
        "average_price": None,
        "trade_id": None,
        "modification_id": None,
        "order_trade_time_ms": EXCHANGE_MS,
        "side": Side.BUY,
        "order_type": OrderType.LIMIT,
        "tif": None,
        "position_side": PositionSide.BOTH,
        "reduce_only": None,
        "close_position": None,
        "maker": None,
        "working_type": None,
        "stop_price": None,
        "activation_price": None,
        "callback_rate": None,
        "price_protect": None,
        "commission": None,
        "commission_asset": None,
        "margin_asset": None,
        "realized_pnl": None,
        "stp_raw": None,
        "price_match_raw": None,
        "good_till_date_ms": None,
        "expiry_reason_raw": None,
    }
    values.update(changes)
    return OrderEvent.model_validate(values, strict=True)


def native(
    own: machine.OrderRecord,
    status: OrderStatus = OrderStatus.NEW,
    cumulative: Decimal | None = ZERO,
    *,
    source: machine.EvidenceSource = R.QUERY,
    observed: int = NOW,
    exchange_ms: int | None = EXCHANGE_MS,
    expiry_reason: str | None = None,
) -> machine.OrderEvidence:
    common = (source, own.scope, own.key, own.family, own.client_id, observed)
    if source is R.STREAM:
        event = stream_event(
            own,
            status,
            cumulative,
            observed=observed,
            order_trade_time_ms=exchange_ms,
            expiry_reason_raw=expiry_reason,
        )
        return machine.OrderEvidence(*common, event=event)
    if cumulative is None:
        raise ValueError("synthetic REST snapshots require native cumulative quantity")
    read = classify_read_outcome(http_status=200)
    result = VenueResult(read, snapshot(own, status, cumulative, update_time_ms=exchange_ms))
    return machine.OrderEvidence(*common, result=result)
