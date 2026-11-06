"""MV19 BybitUserStream: the private stream of the Bybit linear account, through the sbox relay.

Owner document: .cache/mv-design/PLAN.md MV19 (Bybit: topics order, execution, position, wallet;
    "Both: buffer events, then the start-sequence REST reads (the E9 rule); normalise to
    UserEvent"; "Bybit duplicate Filled messages are deduped by execId"; M19-1, M19-2) and its
    SafeBox amendment ("MV19 private streams go through the sbox relay"); .cache/si-design/PLAN.md
    4.4 and "User streams" (sbox opens, authenticates over "GET/realtime" + expires, subscribes the
    fixed topic list and pings; core reads the inbound frames through stream.attach and never
    holds the key). sbox withholds its auth, ping and pong answers (trader_safebox.gate.websock).

The field readers and the native-to-E1 maps are MV17's (``recon_reads``): a stream row and a
REST row of the same order decode to the same status, side, trigger basis and cover. What this
module adds is the frame shape (``{"topic", "creationTime", "data": [...]}``, several rows per
frame) and the topics' own rows:

* order: a plain order is an ``OrderEvent`` (a state update: no trade id, no last fill), a row
  with a ``stopOrderType`` an ``AlgoEvent`` (a conditional order or a position TP/SL; its id is
  the orderId, as in the REST read of the StopOrder filter);
* execution: a trade (``execType`` Trade, AdlTrade, BustTrade, BlockTrade, MovePosition) is an
  ``OrderEvent`` fill: trade id = execId (the dedupe identity, M19-2), last fill = execQty at
  execPrice, cumulative = orderQty - leavesQty (both native, so exact) and FILLED when nothing is
  left; a Funding row wakes the account (``AccountEvent`` naming the funding symbol) and any
  other row (Settle, Delivery, ...) wakes it without one. The fill facts (ids, side, size,
  price, fee with Bybit's sign, PnL, time) come from ``recon_reads.fill_facts``, the SAME reader
  as the execution list: a fill that arrives both ways (the E9 overlap) has the same facts;
* position: one ``AccountEvent`` with every listed row (signed size, one-way index 0 = BOTH);
* wallet: one ``AccountEvent`` with every coin's wallet balance (the account is unified: no row
  names a segment).

Rows of another category (spot, inverse, option) or of a symbol outside the listing are skipped
and counted, never delivered; a refused subscribe, an unknown frame shape or a malformed row is a
gap (the whole frame, fail closed).
"""

from collections.abc import Callable, Iterable, Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from trader.adapters.base.read_parse import (
    ReadShapeError,
    decimal,
    flag,
    mapping,
    millis,
    optional_text,
    required_decimal,
    required_text,
    rows,
    text,
)
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.base.user_stream import DecodedKind, FrameVerdict, RelayedUserStream
from trader.adapters.bybit.parsing import JsonError, decode_json
from trader.adapters.bybit.recon_reads import (
    _ALGO_STATUS,
    _ORDER_STATUS,
    _TIF,
    _TRADE_MODE,
    _TRIGGER_BY,
    CATEGORY,
    SEGMENT,
    _conditional_type,
    _cover,
    _side,
    fill_facts,
)
from trader_domain.clock import Clock
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    PositionSide,
    WorkingType,
)
from trader_domain.user_events import (
    AccountBalanceUpdate,
    AccountEvent,
    AccountPositionUpdate,
    AlgoEvent,
    EventStamp,
    OrderEvent,
    UserEvent,
)
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId

__all__ = ("FILL_TYPES", "TOPICS", "BybitUserStream", "decode_bybit_frame")

TOPICS: Final = ("order", "execution", "position", "wallet")
"""The topics sbox subscribes (trader_safebox.gate.websock.BYBIT_TOPICS; a test pins both)."""
FILL_TYPES: Final = frozenset({"Trade", "AdlTrade", "BustTrade", "BlockTrade", "MovePosition"})
"""Execution types that are fills of an order (position changes); every other one wakes."""
FUNDING: Final = "Funding"
_NOT_STOP: Final = frozenset({"", "UNKNOWN"})
"""stopOrderType of a plain order (Bybit sends "" and, on older rows, "UNKNOWN")."""
_NO_REJECT: Final = "EC_NoError"
_CONTROL_OPS: Final = frozenset({"auth", "subscribe", "ping", "pong"})
_POSITION_INDEX: Final = MappingProxyType(
    {0: PositionSide.BOTH, 1: PositionSide.LONG, 2: PositionSide.SHORT}
)
_ORDER_TYPES: Final = MappingProxyType({"Limit": OrderType.LIMIT, "Market": OrderType.MARKET})


class _Rows:
    """One frame's decoding context: the stamp facts, the scope and the listing."""

    def __init__(
        self,
        scope: VenueScope,
        listing: frozenset[str],
        received: tuple[int, int],
        creation_ms: int | None,
    ) -> None:
        self.scope = scope
        self.listing = listing
        self.received = received
        self.creation_ms = creation_ms
        self.skipped = 0

    def stamp(self, transaction_ms: int | None = None) -> EventStamp:
        return EventStamp(
            scope=self.scope,
            received_mono_ns=self.received[0],
            received_utc_ns=self.received[1],
            event_time_ms=self.creation_ms,
            transaction_time_ms=transaction_ms,
        )

    def listed(self, row: Mapping[str, object]) -> InstrumentKey | None:
        """The row's instrument, or None (counted) for another category or an unlisted symbol."""
        symbol = required_text(row, "symbol")
        if text(row, "category") != CATEGORY or symbol not in self.listing:
            self.skipped += 1
            return None
        return InstrumentKey(SEGMENT, symbol)


def _position_side(row: Mapping[str, object]) -> PositionSide:
    index = row.get("positionIdx")
    if type(index) is not int:
        return PositionSide.UNKNOWN
    return _POSITION_INDEX.get(index, PositionSide.UNKNOWN)


def _working_type(row: Mapping[str, object]) -> WorkingType | None:
    basis = optional_text(row, "triggerBy")
    return None if basis is None else _TRIGGER_BY.get(basis, WorkingType.UNKNOWN)


def _order(context: _Rows, row: Mapping[str, object], key: InstrumentKey) -> OrderEvent:
    status = _ORDER_STATUS.get(text(row, "orderStatus"), OrderStatus.UNKNOWN)
    order_type = _ORDER_TYPES.get(text(row, "orderType"), OrderType.UNKNOWN)
    limit = order_type is OrderType.LIMIT
    updated = millis(row, "updatedTime")
    return OrderEvent(
        kind="ORDER_TRADE_UPDATE",
        stamp=context.stamp(updated),
        key=key,
        order_id=required_text(row, "orderId"),
        client_id=optional_text(row, "orderLinkId"),
        execution_type=status.value,
        status=status,
        exchange_status=required_text(row, "orderStatus"),
        original_quantity=decimal(row, "qty"),
        last_quantity=None,
        cumulative_quantity=decimal(row, "cumExecQty"),
        last_price=None,
        order_price=decimal(row, "price") if limit else None,
        average_price=decimal(row, "avgPrice"),
        trade_id=None,
        modification_id=None,
        order_trade_time_ms=updated,
        side=_side(row),
        order_type=order_type,
        tif=_TIF.get(text(row, "timeInForce")),
        position_side=_position_side(row),
        reduce_only=flag(row, "reduceOnly"),
        close_position=None,
        maker=None,
        working_type=None,
        stop_price=None,
        activation_price=None,
        callback_rate=None,
        price_protect=None,
        commission=None,
        commission_asset=None,
        margin_asset=None,
        realized_pnl=None,
        stp_raw=optional_text(row, "smpType"),
        price_match_raw=None,
        good_till_date_ms=None,
        expiry_reason_raw=None,
    )


def _algo(context: _Rows, row: Mapping[str, object], key: InstrumentKey) -> AlgoEvent:
    side = _side(row)
    close_position, quantity = _cover(row)
    limit = text(row, "orderType") == "Limit"
    reject = optional_text(row, "rejectReason")
    updated = millis(row, "updatedTime")
    return AlgoEvent(
        kind="ALGO_UPDATE",
        stamp=context.stamp(updated),
        key=key,
        algo_id=required_text(row, "orderId"),
        client_algo_id=optional_text(row, "orderLinkId"),
        status=_ALGO_STATUS.get(text(row, "orderStatus"), AlgoStatus.UNKNOWN),
        exchange_status=required_text(row, "orderStatus"),
        rejection_reason_raw=None if reject == _NO_REJECT else reject,
        algo_type_raw=required_text(row, "stopOrderType"),
        order_type=_conditional_type(row, side),
        side=side,
        position_side=_position_side(row),
        tif=_TIF.get(text(row, "timeInForce")) if limit else None,
        quantity=quantity,
        child_order_id=None,
        actual_average_price=decimal(row, "avgPrice"),
        actual_quantity=decimal(row, "cumExecQty"),
        actual_order_type_raw=optional_text(row, "orderType"),
        trigger_price=decimal(row, "triggerPrice"),
        order_price=decimal(row, "price") if limit else None,
        working_type=_working_type(row),
        reduce_only=flag(row, "reduceOnly"),
        close_position=close_position,
        price_protect=None,
        activated=None,
        trigger_time_ms=None,
        good_till_date_ms=None,
        stp_raw=optional_text(row, "smpType"),
        price_match_raw=None,
    )


def _order_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    found: list[UserEvent] = []
    for row in data:
        key = context.listed(row)
        if key is None:
            continue
        stop_type = row.get("stopOrderType")
        if stop_type is None or stop_type in _NOT_STOP:
            found.append(_order(context, row, key))
        else:
            found.append(_algo(context, row, key))
    return found


def _fill(context: _Rows, row: Mapping[str, object], key: InstrumentKey) -> OrderEvent:
    ordered = decimal(row, "orderQty")
    left = decimal(row, "leavesQty")
    if ordered is not None and left is not None and not Decimal(0) <= left <= ordered:
        raise ReadShapeError("leavesQty")
    if left is None:
        status = OrderStatus.UNKNOWN
    else:
        status = OrderStatus.FILLED if left == 0 else OrderStatus.PARTIALLY_FILLED
    facts = fill_facts(row)
    maker = row.get("isMaker")
    order_type = _ORDER_TYPES.get(text(row, "orderType"), OrderType.UNKNOWN)
    return OrderEvent(
        kind="ORDER_TRADE_UPDATE",
        stamp=context.stamp(facts.time_ms),
        key=key,
        order_id=facts.order_id,
        client_id=facts.client_id,
        execution_type="TRADE",
        status=status,
        exchange_status=required_text(row, "execType"),
        original_quantity=ordered,
        last_quantity=facts.quantity,
        cumulative_quantity=None if ordered is None or left is None else ordered - left,
        last_price=facts.price,
        order_price=decimal(row, "orderPrice") if order_type is OrderType.LIMIT else None,
        average_price=None,
        trade_id=facts.trade_id,
        modification_id=None,
        order_trade_time_ms=facts.time_ms,
        side=facts.side,
        order_type=order_type,
        tif=None,
        position_side=PositionSide.UNKNOWN,
        reduce_only=None,
        close_position=None,
        maker=maker if type(maker) is bool else None,
        working_type=None,
        stop_price=None,
        activation_price=None,
        callback_rate=None,
        price_protect=None,
        commission=facts.commission,
        commission_asset=facts.commission_asset,
        margin_asset=None,
        realized_pnl=facts.realized_pnl,
        stp_raw=None,
        price_match_raw=None,
        good_till_date_ms=None,
        expiry_reason_raw=None,
    )


def _execution_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    found: list[UserEvent] = []
    for row in data:
        key = context.listed(row)
        if key is None:
            continue
        exec_type = required_text(row, "execType")
        if exec_type in FILL_TYPES:
            found.append(_fill(context, row, key))
            continue
        found.append(
            AccountEvent(
                kind="ACCOUNT_UPDATE",
                stamp=context.stamp(millis(row, "execTime")),
                reason_raw=exec_type,
                balances=None,
                positions=None,
                funding_symbol=key.symbol if exec_type == FUNDING else None,
            )
        )
    return found


def _position(row: Mapping[str, object], key: InstrumentKey) -> AccountPositionUpdate:
    size = required_decimal(row, "size")
    side = text(row, "side")
    if side not in {"Buy", "Sell", ""} or (side == "" and size != 0) or size < 0:
        raise ReadShapeError("side")
    mode = row.get("tradeMode")
    margin = _TRADE_MODE.get(mode, MarginType.UNKNOWN) if type(mode) is int else MarginType.UNKNOWN
    return AccountPositionUpdate(
        key=key,
        position_side=_position_side(row),
        signed_quantity=-size if side == "Sell" else size,
        entry_price=decimal(row, "entryPrice"),
        break_even_price=decimal(row, "breakEvenPrice"),
        cumulative_realized=decimal(row, "cumRealisedPnl"),
        unrealized_pnl=decimal(row, "unrealisedPnl"),
        margin_type=margin,
        isolated_wallet=decimal(row, "positionBalance") if margin is MarginType.ISOLATED else None,
    )


def _position_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    found = []
    for row in data:
        key = context.listed(row)
        if key is not None:
            found.append(_position(row, key))
    if not found:
        return []
    return [
        AccountEvent(
            kind="ACCOUNT_UPDATE",
            stamp=context.stamp(),
            reason_raw="position",
            balances=None,
            positions=tuple(found),
            funding_symbol=None,
        )
    ]


def _wallet_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    balances = tuple(
        AccountBalanceUpdate(
            asset=required_text(coin, "coin"),
            wallet_balance=decimal(coin, "walletBalance"),
            cross_wallet_balance=None,
            balance_change=None,
        )
        for account in data
        for coin in rows(account.get("coin"))
    )
    if not balances:
        return []
    return [
        AccountEvent(
            kind="ACCOUNT_UPDATE",
            stamp=context.stamp(),
            reason_raw="wallet",
            balances=balances,
            positions=None,
            funding_symbol=None,
        )
    ]


_TOPIC_ROWS: Final[Mapping[str, Callable[[_Rows, list[Mapping[str, object]]], list[UserEvent]]]] = (
    MappingProxyType(
        {
            "order": _order_rows,
            "execution": _execution_rows,
            "position": _position_rows,
            "wallet": _wallet_rows,
        }
    )
)


def _creation(frame: Mapping[str, object]) -> int | None:
    value = frame.get("creationTime")
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ReadShapeError("creationTime")
    return value


def decode_bybit_frame(  # noqa: PLR0911 - one answer per frame kind
    text_frame: str,
    *,
    scope: VenueScope,
    listing: frozenset[str],
    received_mono_ns: int,
    received_utc_ns: int,
) -> FrameVerdict:
    """One relayed Bybit private frame as the E1 events of ``scope``'s listed rows. Pure."""
    if scope.segment is not SEGMENT:
        raise ValueError("a Bybit frame decodes for the BYBIT_LINEAR scope only")
    try:
        frame = mapping(decode_json(text_frame.encode("utf-8")))
        op = frame.get("op")
        if op is not None:
            if op in _CONTROL_OPS and frame.get("success") is not False:
                return FrameVerdict(DecodedKind.IGNORED, reason="op")
            return FrameVerdict(DecodedKind.MALFORMED, reason="op")  # a refused subscribe
        topic = frame.get("topic")
        if type(topic) is not str:
            return FrameVerdict(DecodedKind.MALFORMED, reason="topic")
        build = _TOPIC_ROWS.get(topic.split(".", 1)[0])
        if build is None:
            return FrameVerdict(DecodedKind.IGNORED, reason="topic")
        context = _Rows(scope, listing, (received_mono_ns, received_utc_ns), _creation(frame))
        events = tuple(build(context, rows(frame.get("data"))))
        return FrameVerdict(DecodedKind.EVENT, events, skipped=context.skipped)
    except (JsonError, UnicodeError):
        return FrameVerdict(DecodedKind.MALFORMED, reason="json")
    except ReadShapeError as error:
        return FrameVerdict(DecodedKind.MALFORMED, reason=str(error)[:32])
    except (ValidationError, ValueError, TypeError, ArithmeticError):
        return FrameVerdict(DecodedKind.MALFORMED, reason="model")


class BybitUserStream(RelayedUserStream):
    """VenueEvents of the Bybit linear account, a consumer of the service's one ``StreamHub``
    connection (sbox's stream.attach relay of its /v5/private session; core holds no key)."""

    dedupe_fills = True

    def __init__(
        self, scope: VenueScope, *, hub: StreamHub, clock: Clock, listing: Iterable[str]
    ) -> None:
        if type(scope) is not VenueScope or scope.segment is not SEGMENT:
            raise TypeError("BybitUserStream needs the native BYBIT_LINEAR VenueScope")
        symbols = frozenset(listing)
        if not symbols or any(type(symbol) is not str or not symbol for symbol in symbols):
            raise TypeError("BybitUserStream needs the listed symbols of its segment")
        super().__init__(scope, hub=hub, clock=clock, venue=VenueId.BYBIT)
        self._listing = symbols

    def decode(self, text: str, *, received_mono_ns: int, received_utc_ns: int) -> FrameVerdict:
        return decode_bybit_frame(
            text,
            scope=self._scope,
            listing=self._listing,
            received_mono_ns=received_mono_ns,
            received_utc_ns=received_utc_ns,
        )
