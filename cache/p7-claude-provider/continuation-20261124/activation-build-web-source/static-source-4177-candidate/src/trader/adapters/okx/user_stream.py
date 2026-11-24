"""MV19 OkxUserStream: the private and business streams of the OKX swap account, through sbox.

Owner document: .cache/mv-design/PLAN.md MV19 (OKX: login per connection; orders (no snapshot),
    positions (snapshots), balance_and_position, account; orders-algo on business; "Both: buffer
    events, then the start-sequence REST reads (the E9 rule); normalise to UserEvent"; M19-1,
    M19-3) and its SafeBox amendment ("MV19 private streams go through the sbox relay");
    .cache/si-design/PLAN.md 4.4 ("WebSockets private and business: relay only"): sbox logs in on
    each of its two OKX sessions, subscribes their fixed channel lists and pings; both relay on
    the one OKX subscription, and the end of either is a gap of the venue. Core never holds the
    key or a session. Field shapes: the saved OKX doc copy (.cache/mv-design/okx-v5), "WS / Order
    channel" (a ``tradeId`` means a fill, and each tradeId is returned once per instrument: a later
    message with the same tradeId is discarded), "Algo orders channel", "Positions channel",
    "Balance and position channel" and "Account channel".

The native-to-E1 maps are MV18's (``recon_reads``): status, side, order type and time in force,
trigger basis, margin mode and the algo shape (``algo_shape``) are read the same way as the REST
rows. Quantities stay in OKX's contracts (CONTRACT_LINEAR, as the REST read keeps them) and the fee
keeps OKX's sign (negative is a charge, as ``VenueFill`` keeps it):

* orders: one ``OrderEvent`` per row; with a tradeId it is a fill (last fill = fillSz at fillPx,
  fee fillFee, PnL fillPnl, time fillTime, the dedupe identity), read by
  ``recon_reads.fill_facts``, the SAME reader as ``trade/fills`` (a fill that arrives both ways,
  the E9 overlap, has the same facts); without one a state update (no trade id);
* orders-algo (business): one ``AlgoEvent`` per row (child order = ordId); a row without
  closeFraction does not say whether it covers the whole position (``close_position`` None);
* positions: one ``AccountEvent`` with every listed row (net mode: signed pos, BOTH);
* balance_and_position: one ``AccountEvent`` per row (its eventType, balData, listed posData);
* account: one ``AccountEvent`` with every currency's cash balance.

Rows of another instrument type or outside the listing are skipped and counted. sbox withholds
only the "pong" text; the login and subscribe answers are ignored here, and an error event (a
refused subscribe, a connection-count error) or a malformed row is a gap (the whole frame).
"""

from collections.abc import Callable, Iterable, Mapping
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
from trader.adapters.okx.parsing import JsonError, decode_json
from trader.adapters.okx.recon_reads import (
    _ALGO_STATUS,
    _MARGIN,
    _ORDER_STATUS,
    _ORDER_TYPE,
    _TRIGGER_TYPE,
    INST_TYPE,
    SEGMENT,
    STREAM_FEE,
    _side,
    _whole_cover,
    algo_shape,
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

__all__ = ("BUSINESS_CHANNELS", "PRIVATE_CHANNELS", "OkxUserStream", "decode_okx_frame")

PRIVATE_CHANNELS: Final = ("orders", "positions", "balance_and_position", "account")
"""The channels of sbox's private session (trader_safebox.gate.websock; a test pins both)."""
BUSINESS_CHANNELS: Final = ("orders-algo",)
"""The channels of sbox's business session (M19-3: without its login no algo update arrives)."""
_IGNORED_EVENTS: Final = frozenset({"login", "subscribe", "channel-conn-count", "notice"})
"""Answers that carry no account fact (a notice warns that the session will end: its gap comes
from sbox). Any other event (error, channel-conn-count-error, ...) is a gap."""
_PONG: Final = "pong"
_POSITION_SIDES: Final = MappingProxyType(
    {"net": PositionSide.BOTH, "long": PositionSide.LONG, "short": PositionSide.SHORT}
)
_MAKER: Final = MappingProxyType({"M": True, "T": False})


class _Rows:
    """One frame's decoding context: the stamp facts, the scope and the listing."""

    def __init__(
        self, scope: VenueScope, listing: frozenset[str], received: tuple[int, int]
    ) -> None:
        self.scope = scope
        self.listing = listing
        self.received = received
        self.skipped = 0

    def stamp(self, event_ms: int | None, transaction_ms: int | None = None) -> EventStamp:
        return EventStamp(
            scope=self.scope,
            received_mono_ns=self.received[0],
            received_utc_ns=self.received[1],
            event_time_ms=event_ms,
            transaction_time_ms=transaction_ms,
        )

    def listed(self, row: Mapping[str, object]) -> InstrumentKey | None:
        """The row's instrument, or None (counted) for another type or an unlisted instrument."""
        symbol = required_text(row, "instId")
        kind = optional_text(row, "instType")
        if (kind is not None and kind != INST_TYPE) or symbol not in self.listing:
            self.skipped += 1
            return None
        return InstrumentKey(SEGMENT, symbol)


def _position_side(row: Mapping[str, object]) -> PositionSide:
    return _POSITION_SIDES.get(text(row, "posSide"), PositionSide.UNKNOWN)


def _margin(row: Mapping[str, object]) -> MarginType:
    return _MARGIN.get(text(row, "mgnMode"), MarginType.UNKNOWN)


def _order(context: _Rows, row: Mapping[str, object], key: InstrumentKey) -> OrderEvent:
    state = required_text(row, "state")
    status = _ORDER_STATUS.get(state, OrderStatus.UNKNOWN)
    order_type, tif = _ORDER_TYPE.get(text(row, "ordType"), (OrderType.UNKNOWN, None))
    trade_id = optional_text(row, "tradeId")
    fill = fill_facts(row, STREAM_FEE) if trade_id is not None else None
    updated_ms = millis(row, "uTime")
    return OrderEvent(
        kind="ORDER_TRADE_UPDATE",
        stamp=context.stamp(updated_ms, None if fill is None else fill.time_ms),
        key=key,
        order_id=required_text(row, "ordId"),
        client_id=optional_text(row, "clOrdId"),
        execution_type="TRADE" if fill is not None else status.value,
        status=status,
        exchange_status=state,
        original_quantity=decimal(row, "sz"),
        last_quantity=decimal(row, "fillSz") if fill is None else fill.quantity,
        cumulative_quantity=decimal(row, "accFillSz"),
        last_price=decimal(row, "fillPx") if fill is None else fill.price,
        order_price=decimal(row, "px") if order_type is OrderType.LIMIT else None,
        average_price=decimal(row, "avgPx"),
        trade_id=trade_id,
        modification_id=None,
        order_trade_time_ms=updated_ms if fill is None else fill.time_ms,
        side=_side(row),
        order_type=order_type,
        tif=tif,
        position_side=_position_side(row),
        reduce_only=flag(row, "reduceOnly"),
        close_position=None,
        maker=_MAKER.get(text(row, "execType")) if fill is not None else None,
        working_type=None,
        stop_price=None,
        activation_price=None,
        callback_rate=None,
        price_protect=None,
        commission=None if fill is None else fill.commission,
        commission_asset=None if fill is None else fill.commission_asset,
        margin_asset=None,
        realized_pnl=None if fill is None else fill.realized_pnl,
        stp_raw=optional_text(row, "stpMode"),
        price_match_raw=None,
        good_till_date_ms=None,
        expiry_reason_raw=optional_text(row, "cancelSource"),
    )


def _order_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    found: list[UserEvent] = []
    for row in data:
        key = context.listed(row)
        if key is not None:
            found.append(_order(context, row, key))
    return found


def _algo(context: _Rows, row: Mapping[str, object], key: InstrumentKey) -> AlgoEvent:
    algo_type, trigger, basis = algo_shape(row)
    close_position = _whole_cover(row) if "closeFraction" in row else None
    state = required_text(row, "state")
    fail = optional_text(row, "failCode")
    return AlgoEvent(
        kind="ALGO_UPDATE",
        stamp=context.stamp(millis(row, "uTime")),
        key=key,
        algo_id=required_text(row, "algoId"),
        client_algo_id=optional_text(row, "algoClOrdId"),
        status=_ALGO_STATUS.get(state, AlgoStatus.UNKNOWN),
        exchange_status=state,
        rejection_reason_raw=None if fail in {None, "0"} else fail,
        algo_type_raw=required_text(row, "ordType"),
        order_type=algo_type,
        side=_side(row),
        position_side=_position_side(row),
        tif=None,
        quantity=None if close_position else decimal(row, "sz"),
        child_order_id=optional_text(row, "ordId"),
        actual_average_price=decimal(row, "actualPx"),
        actual_quantity=decimal(row, "actualSz"),
        actual_order_type_raw=None,
        trigger_price=trigger,
        order_price=None,
        working_type=None if basis is None else _TRIGGER_TYPE.get(basis, WorkingType.UNKNOWN),
        reduce_only=flag(row, "reduceOnly"),
        close_position=close_position,
        price_protect=None,
        activated=None,
        trigger_time_ms=millis(row, "triggerTime"),
        good_till_date_ms=None,
        stp_raw=None,
        price_match_raw=None,
    )


def _algo_rows(context: _Rows, data: list[Mapping[str, object]]) -> list[UserEvent]:
    found: list[UserEvent] = []
    for row in data:
        key = context.listed(row)
        if key is not None:
            found.append(_algo(context, row, key))
    return found


def _position(row: Mapping[str, object], key: InstrumentKey) -> AccountPositionUpdate:
    margin = _margin(row)
    return AccountPositionUpdate(
        key=key,
        position_side=_position_side(row),
        signed_quantity=decimal(row, "pos"),
        entry_price=decimal(row, "avgPx"),
        break_even_price=decimal(row, "bePx"),
        cumulative_realized=decimal(row, "realizedPnl"),
        unrealized_pnl=decimal(row, "upl"),
        margin_type=margin,
        isolated_wallet=decimal(row, "margin") if margin is MarginType.ISOLATED else None,
    )


def _account(
    context: _Rows,
    reason: str | None,
    event_ms: int | None,
    balances: tuple[AccountBalanceUpdate, ...] | None,
    positions: tuple[AccountPositionUpdate, ...] | None,
) -> AccountEvent:
    return AccountEvent(
        kind="ACCOUNT_UPDATE",
        stamp=context.stamp(event_ms),
        reason_raw=reason,
        balances=balances,
        positions=positions,
        funding_symbol=None,
    )


def _listed_positions(
    context: _Rows, data: list[Mapping[str, object]]
) -> tuple[AccountPositionUpdate, ...]:
    found = []
    for row in data:
        key = context.listed(row)
        if key is not None:
            found.append(_position(row, key))
    return tuple(found)


def _balance(row: Mapping[str, object]) -> AccountBalanceUpdate:
    return AccountBalanceUpdate(
        asset=required_text(row, "ccy"),
        wallet_balance=required_decimal(row, "cashBal"),
        cross_wallet_balance=None,
        balance_change=None,
    )


def _position_frame(
    context: _Rows, frame: Mapping[str, object], data: list[Mapping[str, object]]
) -> list[UserEvent]:
    positions = _listed_positions(context, data)
    if not positions:
        return []
    latest = max((millis(row, "uTime") or 0 for row in data), default=0) or None
    return [_account(context, optional_text(frame, "eventType"), latest, None, positions)]


def _balance_and_position(
    context: _Rows, _frame: Mapping[str, object], data: list[Mapping[str, object]]
) -> list[UserEvent]:
    return [
        _account(
            context,
            optional_text(row, "eventType"),
            millis(row, "pTime"),
            tuple(_balance(item) for item in rows(row.get("balData", []))),
            _listed_positions(context, rows(row.get("posData", []))),
        )
        for row in data
    ]


def _account_frame(
    context: _Rows, frame: Mapping[str, object], data: list[Mapping[str, object]]
) -> list[UserEvent]:
    balances = tuple(_balance(item) for row in data for item in rows(row.get("details", [])))
    if not balances:
        return []
    latest = max((millis(row, "uTime") or 0 for row in data), default=0) or None
    return [_account(context, optional_text(frame, "eventType"), latest, balances, None)]


type _Build = Callable[[_Rows, Mapping[str, object], list[Mapping[str, object]]], list[UserEvent]]
_CHANNELS: Final[Mapping[str, _Build]] = MappingProxyType(
    {
        "orders": lambda context, _frame, data: _order_rows(context, data),
        "orders-algo": lambda context, _frame, data: _algo_rows(context, data),
        "positions": _position_frame,
        "balance_and_position": _balance_and_position,
        "account": _account_frame,
    }
)


def decode_okx_frame(  # noqa: PLR0911 - one answer per frame kind
    text_frame: str,
    *,
    scope: VenueScope,
    listing: frozenset[str],
    received_mono_ns: int,
    received_utc_ns: int,
) -> FrameVerdict:
    """One relayed OKX private or business frame as the E1 events of ``scope``'s rows. Pure."""
    if scope.segment is not SEGMENT:
        raise ValueError("an OKX frame decodes for the OKX_SWAP scope only")
    if text_frame == _PONG:
        return FrameVerdict(DecodedKind.IGNORED, reason="pong")
    try:
        frame = mapping(decode_json(text_frame.encode("utf-8")))
        event = frame.get("event")
        if event is not None:
            if event in _IGNORED_EVENTS:
                return FrameVerdict(DecodedKind.IGNORED, reason="event")
            return FrameVerdict(DecodedKind.MALFORMED, reason="event")
        build = _CHANNELS.get(required_text(mapping(frame.get("arg")), "channel"))
        if build is None:
            return FrameVerdict(DecodedKind.IGNORED, reason="channel")
        context = _Rows(scope, listing, (received_mono_ns, received_utc_ns))
        events = tuple(build(context, frame, rows(frame.get("data"))))
        return FrameVerdict(DecodedKind.EVENT, events, skipped=context.skipped)
    except (JsonError, UnicodeError):
        return FrameVerdict(DecodedKind.MALFORMED, reason="json")
    except ReadShapeError as error:
        return FrameVerdict(DecodedKind.MALFORMED, reason=str(error)[:32])
    except (ValidationError, ValueError, TypeError, ArithmeticError):
        return FrameVerdict(DecodedKind.MALFORMED, reason="model")


class OkxUserStream(RelayedUserStream):
    """VenueEvents of the OKX swap account, a consumer of the service's one ``StreamHub``
    connection (sbox's stream.attach relay of its private and business sessions)."""

    dedupe_fills = True

    def __init__(
        self, scope: VenueScope, *, hub: StreamHub, clock: Clock, listing: Iterable[str]
    ) -> None:
        if type(scope) is not VenueScope or scope.segment is not SEGMENT:
            raise TypeError("OkxUserStream needs the native OKX_SWAP VenueScope")
        symbols = frozenset(listing)
        if not symbols or any(type(symbol) is not str or not symbol for symbol in symbols):
            raise TypeError("OkxUserStream needs the listed instruments of its segment")
        super().__init__(scope, hub=hub, clock=clock, venue=VenueId.OKX)
        self._listing = symbols

    def decode(self, text: str, *, received_mono_ns: int, received_utc_ns: int) -> FrameVerdict:
        return decode_okx_frame(
            text,
            scope=self._scope,
            listing=self._listing,
            received_mono_ns=received_mono_ns,
            received_utc_ns=received_utc_ns,
        )
