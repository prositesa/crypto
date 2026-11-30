"""MV18: the OKX V5 swap recon reads (VenueReads) through the SafeBox's gate.read.

Owner document: .cache/mv-design/PLAN.md task MV18 ("Recon": orders-pending; algo pending per
    ordType (conditional, oco, move_order_stop, trigger), and ALL must succeed; fills and
    fills-history; positions; balance; bills; ABSENT decided by fills (2 h retention)).
Filled in: multi-venue task MV18 (the core side; the service composes the actual reader).

OKX keeps conditional orders in their own store and lists them per ``ordType``: the working algos
are the four pending reads, and if ANY of them fails none is returned (M18-2: no ordType is ever
skipped). Pages are followed (``after`` = the last id) to their end; a malformed row makes the
whole read INDETERMINATE.

Cover (MV18 review): our protective stop carries ``sz`` (QUANTITY cover), so an algo covers its
quantity (``close_position`` False) unless ``closeFraction`` is "1" (the whole position, no
quantity); any other closeFraction is unknown (None) and never counts as cover.

A query by our client id is the GET form of the order rows (``trade/order?clOrdId=`` and
``trade/order-algo?algoClOrdId=``, the paths of the OK-ORDER and OK-ALGO rows, under the SafeBox's
``/api/v5/trade/`` read prefix). OKX answers 51603 for an id it does not hold: that is
STATE_CONFLICT ``read:not_found`` (exchange code 51603), never an absence by itself; the engine's
ABSENT rule (fills, the 2-hour retention of unfilled cancelled orders) decides absence.

Account bills and bounded historical order/fill/algo reads use the native signed
read seam. Cursor/request selection follows CCXT 4.5.94's OKX adapter (MIT;
Copyright (c) 2017-present CCXT contributors), with native models and stricter
completion checks. No external signer or key holder is installed.
"""

from collections.abc import Callable, Mapping
from decimal import Decimal
from types import MethodType
from typing import Final

from trader.adapters.base.gate_read import GateReader, SignedReads, not_built
from trader.adapters.base.pending_reads import PendingVenueReads
from trader.adapters.base.read_parse import (
    FillFacts,
    ReadShapeError,
    decimal,
    exact_sum,
    flag,
    millis,
    optional_text,
    required_decimal,
    required_millis,
    required_text,
    rows,
    text,
    whole,
)
from trader.adapters.okx.outcomes import HTTP_OK, classify_okx_read
from trader.adapters.okx.trade_endpoints import WRITE_TABLE
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.clock import Clock, ClockOffsetUnavailableError
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import classify_client_id
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoType,
    OrderSide,
    Tif,
    VenueAlgo,
    VenueBalance,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId

SEGMENT: Final = ContractVenue.OKX_SWAP
INST_TYPE: Final = "SWAP"
SETTLE_CCY: Final = "USDT"
ORDERS_PENDING: Final = "/api/v5/trade/orders-pending"
ALGOS_PENDING: Final = "/api/v5/trade/orders-algo-pending"
FILLS: Final = "/api/v5/trade/fills"
FILLS_HISTORY: Final = "/api/v5/trade/fills-history"
ORDERS_HISTORY: Final = "/api/v5/trade/orders-history-archive"
ORDERS_RECENT_HISTORY: Final = "/api/v5/trade/orders-history"
UNFILLED_CANCEL_RETENTION_MS: Final = 2 * 60 * 60 * 1000
"""OKX's documented retention, not a configurable request/functional-wait timeout."""
ALGOS_HISTORY: Final = "/api/v5/trade/orders-algo-history"
BILLS_HISTORY: Final = "/api/v5/account/bills-archive"
POSITIONS: Final = "/api/v5/account/positions"
BALANCE: Final = "/api/v5/account/balance"
ALGO_ORD_TYPES: Final = ("conditional", "oco", "move_order_stop", "trigger")
"""MV18: every pending algo ordType is read; one failure fails the whole working-algo read."""
PAGE_LIMIT: Final = "100"
MAX_PAGES: Final = 20
HISTORY_STATES: Final = ("effective", "canceled", "order_failed")
RULE_SHAPE: Final = "read:shape"
RULE_PAGES: Final = "read:too_many_pages"
RULE_NOT_FOUND: Final = "read:not_found"
NOT_FOUND_CODE: Final = 51603
"""OKX "Order does not exist" (DOC error table): the queried id is not held (or no longer)."""
ORDER: Final = next(row.path for row in WRITE_TABLE if row.endpoint_id == "OK-ORDER")
"""GET of the OK-ORDER path: one order's details by clOrdId (DOC "Get order details")."""
ALGO: Final = next(row.path for row in WRITE_TABLE if row.endpoint_id == "OK-ALGO")
"""GET of the OK-ALGO path: one algo order's details by algoClOrdId (DOC "Get algo order
details")."""
_CODE_DIGITS: Final = 6
_SIDE: Final = {"buy": OrderSide.BUY, "sell": OrderSide.SELL}
_ORDER_STATUS: Final = {
    "live": OrderStatus.NEW,
    "partially_filled": OrderStatus.PARTIALLY_FILLED,
    "filled": OrderStatus.FILLED,
    "canceled": OrderStatus.CANCELED,
    "mmp_canceled": OrderStatus.CANCELED,
}
_ALGO_STATUS: Final = {
    "live": AlgoStatus.NEW,
    "pause": AlgoStatus.NEW,
    "partially_effective": AlgoStatus.TRIGGERED,
    "effective": AlgoStatus.FINISHED,
    "canceled": AlgoStatus.CANCELED,
    "order_failed": AlgoStatus.REJECTED,
}
_ORDER_TYPE: Final = {
    "limit": (AlgoType.LIMIT, Tif.GTC),
    "post_only": (AlgoType.LIMIT, Tif.GTX),
    "ioc": (AlgoType.LIMIT, Tif.IOC),
    "fok": (AlgoType.LIMIT, Tif.FOK),
    "market": (AlgoType.MARKET, None),
    "optimal_limit_ioc": (AlgoType.MARKET, None),
}
_TRIGGER_TYPE: Final = {
    "mark": ObservedWorkingType.MARK_PRICE,
    "last": ObservedWorkingType.CONTRACT_PRICE,
}
_MARGIN: Final = {"isolated": MarginType.ISOLATED, "cross": MarginType.CROSSED}


def classify_okx_answer(http_status: int, body: str) -> ClassifiedOutcome:
    """A signed read answer through the MV8 read table (``code`` text in the body)."""
    code: int | None = None
    try:
        payload = loads_strict(body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        payload = None
    if isinstance(payload, dict):
        value = payload.get("code")
        if type(value) is str and value.isdigit() and len(value) <= _CODE_DIGITS:
            code = int(value)
    if code == NOT_FOUND_CODE and http_status == HTTP_OK:
        return ClassifiedOutcome(OutcomeClass.STATE_CONFLICT, RULE_NOT_FOUND, http_status, code)
    return classify_okx_read(http_status=http_status, code=code)


def _shape() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_SHAPE)


def _history_unproved() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, "read:okx_history_retention_unproved")


def _window(start_ms: object, end_ms: object) -> bool:
    return (
        type(start_ms) is int
        and start_ms >= 0
        and (end_ms is None or (type(end_ms) is int and start_ms <= end_ms))
    )


def _whole_cover(row: Mapping[str, object]) -> bool | None:
    fraction = optional_text(row, "closeFraction")
    if fraction is None:
        return False
    return True if fraction == "1" else None


def algo_shape(row: Mapping[str, object]) -> tuple[AlgoType, Decimal | None, str | None]:
    """(type, trigger price, trigger price type) of one algo row (the REST read and the MV19
    orders-algo stream share it). Only a one-sided conditional is a stop or a take-profit."""
    ord_type = text(row, "ordType")
    stop = decimal(row, "slTriggerPx")
    profit = decimal(row, "tpTriggerPx")
    if ord_type == "move_order_stop":
        return AlgoType.TRAILING_STOP_MARKET, None, None
    if ord_type == "conditional" and (stop is None) != (profit is None):
        if stop is not None:
            return AlgoType.STOP_MARKET, stop, text(row, "slTriggerPxType")
        return AlgoType.TAKE_PROFIT_MARKET, profit, text(row, "tpTriggerPxType")
    # oco, trigger and any other shape: kept, never read as our protective stop.
    return AlgoType.UNKNOWN, stop, None


def _settle_ccy(value: str) -> str:
    if value not in {"USDT", "USDC"}:
        raise ReadShapeError("ccy")
    return value


def _side(row: Mapping[str, object]) -> OrderSide:
    side = _SIDE.get(text(row, "side"))
    if side is None:
        raise ReadShapeError("side")
    return side


REST_FEE: Final = ("fee", "feeCcy")
"""The fee fields of a ``trade/fills`` row (the amount with OKX's sign, and its currency)."""
STREAM_FEE: Final = ("fillFee", "fillFeeCcy")
"""The same per-fill fee on an orders-channel fill row (doc: "for the current update")."""


def fill_facts(row: Mapping[str, object], fee_fields: tuple[str, str]) -> FillFacts:
    """One fill as its facts, for ``trade/fills`` AND an orders-channel row with a tradeId
    (MV19 review: one mapping, so a fill that arrives both ways has the same facts in both).

    The time is ``fillTime`` in both (required: a fill without its time is malformed, never time
    0). The doc copy's trade/fills: ``ts`` is when the fill RECORD was generated and differs from
    fillTime, the trade time, which is the same as fillTime of the order channel. Only the fee's
    field names differ between the sources (``REST_FEE``, ``STREAM_FEE``)."""
    fee, fee_currency = fee_fields
    return FillFacts(
        trade_id=required_text(row, "tradeId"),
        order_id=required_text(row, "ordId"),
        client_id=optional_text(row, "clOrdId"),
        side=_side(row),
        quantity=required_decimal(row, "fillSz"),
        price=required_decimal(row, "fillPx"),
        commission=decimal(row, fee),
        commission_asset=optional_text(row, fee_currency),
        realized_pnl=decimal(row, "fillPnl"),
        time_ms=required_millis(row, "fillTime"),
    )


class OkxReconReads(PendingVenueReads):
    """The signed reads of one OKX swap account; the service composes the reader."""

    def __init__(
        self,
        scope: VenueScope,
        reader: GateReader | None,
        *,
        clock: Clock | None = None,
        history_utc_ns: Callable[[], int | None] | None = None,
    ) -> None:
        if scope != VenueScope(book=RiskBook.LIVE, venue_id=VenueId.OKX, segment=SEGMENT):
            raise ValueError("the LIVE OKX swap scope is required (signed reads)")
        self._scope = scope
        self._clock = clock
        # Actual corrected exchange UTC producer. The raw deadline/store Clock
        # alone cannot prove venue retention, even when its host UTC is skewed.
        self._history_utc_ns = history_utc_ns
        self._reads = SignedReads(
            reader, venue=VenueId.OKX, segment=SEGMENT.value, classify=classify_okx_answer
        )

    @property
    def scope(self) -> VenueScope:
        return self._scope

    def bind_history_utc_ns(self, callback: Callable[[], int | None]) -> None:
        """Bind the actual corrected UTC producer at startup; never replace one."""
        if not callable(callback):
            raise TypeError("a corrected exchange UTC callback is required")
        current = self._history_utc_ns
        if current is None:
            self._history_utc_ns = callback
            return
        same_bound_method = (
            isinstance(current, MethodType)
            and isinstance(callback, MethodType)
            and current.__self__ is callback.__self__
            and current.__func__ is callback.__func__
        )
        if current is not callback and not same_bound_method:
            raise ValueError("the corrected exchange UTC producer is already bound")

    def _base(self, key: InstrumentKey | None) -> dict[str, str]:
        if key is not None and key != InstrumentKey(SEGMENT, key.symbol):
            raise ReadShapeError("segment")
        params = {"instType": INST_TYPE}
        return params | ({"instId": key.symbol} if key is not None else {})

    async def _list(  # noqa: PLR0911 - terminal pagination outcomes remain explicit
        self, path: str, params: dict[str, str], id_field: str | None, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, list[Mapping[str, object]] | None]:
        found: list[Mapping[str, object]] = []
        seen: dict[str, Mapping[str, object]] = {}
        cursors: set[str] = set()
        after = ""
        for _ in range(MAX_PAGES):
            query = params | ({"limit": PAGE_LIMIT} if id_field else {})
            query |= {"after": after} if after else {}
            answer = await self._reads.get(path, query, deadline_ns=deadline_ns)
            if answer.payload is None:
                return answer.outcome, None
            try:
                page = rows(answer.payload.get("data"))
                last = required_text(page[-1], id_field) if id_field and page else ""
            except (ReadShapeError, IndexError):
                return _shape(), None
            for row in page:
                if id_field is None:
                    found.append(row)
                    continue
                try:
                    identity = required_text(row, id_field)
                except ReadShapeError:
                    return _shape(), None
                previous = seen.get(identity)
                if previous is not None and previous != row:
                    return _shape(), None
                if previous is None:
                    seen[identity] = row
                    found.append(row)
            if id_field is None or len(page) < int(PAGE_LIMIT):
                return answer.outcome, found
            if not last or last in cursors:
                return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_PAGES), None
            cursors.add(last)
            after = last
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_PAGES), None

    def _key(self, row: Mapping[str, object], key: InstrumentKey | None) -> InstrumentKey:
        symbol = required_text(row, "instId")
        if (
            not symbol.endswith(("-USDT-SWAP", "-USDC-SWAP"))
            or row.get("instType", INST_TYPE) != INST_TYPE
        ):
            raise ReadShapeError("linear_swap")
        if key is not None and symbol != key.symbol:
            raise ReadShapeError("instId")
        return InstrumentKey(SEGMENT, symbol)

    def _order(self, row: Mapping[str, object], key: InstrumentKey | None) -> VenueOrder:
        kind = _ORDER_TYPE.get(text(row, "ordType"))
        if kind is None:
            raise ReadShapeError("ordType")
        client = optional_text(row, "clOrdId")
        return VenueOrder(
            scope=self._scope,
            key=self._key(row, key),
            family=ContractFamily.CRYPTO_PERPETUAL,
            order_id=required_text(row, "ordId"),
            client_id=client,
            side=_side(row),
            order_type=kind[0],
            status=_ORDER_STATUS.get(text(row, "state"), OrderStatus.UNKNOWN),
            quantity=required_decimal(row, "sz"),
            executed_quantity=decimal(row, "accFillSz") or Decimal(0),
            price=decimal(row, "px") if kind[0] is AlgoType.LIMIT else None,
            average_price=decimal(row, "avgPx") or None,
            tif=kind[1],
            good_till_date_ms=None,
            reduce_only=flag(row, "reduceOnly"),
            update_time_ms=millis(row, "uTime"),
            ownership=classify_client_id(client),
        )

    def _algo(self, row: Mapping[str, object], key: InstrumentKey | None) -> VenueAlgo:
        algo_type, trigger, basis = algo_shape(row)
        client = optional_text(row, "algoClOrdId")
        close_position = _whole_cover(row)
        return VenueAlgo(
            scope=self._scope,
            key=self._key(row, key),
            family=ContractFamily.CRYPTO_PERPETUAL,
            algo_id=required_text(row, "algoId"),
            client_id=client,
            child_order_id=optional_text(row, "ordId"),
            side=_side(row),
            algo_type=algo_type,
            status=_ALGO_STATUS.get(text(row, "state"), AlgoStatus.UNKNOWN),
            quantity=None if close_position else decimal(row, "sz"),
            trigger_price=trigger,
            limit_price=None,
            tif=None,
            good_till_date_ms=None,
            working_type=_TRIGGER_TYPE.get(basis or "", ObservedWorkingType.UNKNOWN),
            reduce_only=flag(row, "reduceOnly"),
            close_position=close_position,
            update_time_ms=millis(row, "uTime"),
            ownership=classify_client_id(client),
        )

    async def _by_id(
        self, path: str, key: InstrumentKey, id_field: str, client_id: str, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, Mapping[str, object] | None]:
        """One GET by our client id: exactly our one swap row, or 51603 not found, or not data."""
        try:
            base = self._base(key) | {id_field: client_id}
        except ReadShapeError:
            return _shape(), None
        del base["instType"]
        answer = await self._reads.get(path, base, deadline_ns=deadline_ns)
        if answer.payload is None:
            return answer.outcome, None
        try:
            found = rows(answer.payload.get("data"))
        except ReadShapeError:
            return _shape(), None
        if (
            len(found) != 1
            or found[0].get(id_field) != client_id
            or found[0].get("instType", INST_TYPE) != INST_TYPE
        ):
            return _shape(), None
        return answer.outcome, found[0]

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        outcome, row = await self._by_id(ORDER, key, "clOrdId", client_id, deadline_ns)
        if row is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(outcome, self._order(row, key))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        outcome, row = await self._by_id(ALGO, key, "algoClOrdId", client_id, deadline_ns)
        if row is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(outcome, self._algo(row, key))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        try:
            base = self._base(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        outcome, found = await self._list(ORDERS_PENDING, base, "ordId", deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(outcome, tuple(self._order(row, key) for row in found))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        """The four pending algo reads; ANY failure fails all of them (M18-2)."""
        try:
            base = self._base(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        collected: list[Mapping[str, object]] = []
        outcome: ClassifiedOutcome | None = None
        for ord_type in ALGO_ORD_TYPES:
            read, found = await self._list(
                ALGOS_PENDING, base | {"ordType": ord_type}, "algoId", deadline_ns
            )
            if found is None:
                return VenueResult(read, None)
            if any(row.get("ordType") != ord_type for row in found):
                return VenueResult(_shape(), None)
            outcome = outcome or read
            collected += found
        try:
            algos = tuple(self._algo(row, key) for row in collected)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)
        assert outcome is not None  # noqa: S101 - ALGO_ORD_TYPES is a non-empty constant
        return VenueResult(outcome, algos)

    def _position(self, row: Mapping[str, object], key: InstrumentKey | None) -> VenuePosition:
        if text(row, "posSide") not in {"net", ""}:
            raise ReadShapeError("posSide")
        return VenuePosition(
            scope=self._scope,
            key=self._key(row, key),
            family=ContractFamily.CRYPTO_PERPETUAL,
            signed_quantity=required_decimal(row, "pos"),
            qty_unit=QuantityUnit.CONTRACT_LINEAR,
            entry_price=decimal(row, "avgPx"),
            mark_price=decimal(row, "markPx") or None,
            liquidation_price=decimal(row, "liqPx"),
            leverage=whole(decimal(row, "lever")),
            margin_type=_MARGIN.get(text(row, "mgnMode"), MarginType.UNKNOWN),
            margin_asset=optional_text(row, "ccy") or SETTLE_CCY,
            unrealized_pnl=decimal(row, "upl"),
            update_time_ms=millis(row, "uTime"),
        )

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        try:
            base = self._base(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        outcome, found = await self._list(POSITIONS, base, None, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(outcome, tuple(self._position(row, key) for row in found))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        answer = await self._reads.get(BALANCE, {"ccy": "USDT,USDC"}, deadline_ns=deadline_ns)
        if answer.payload is None:
            return VenueResult(answer.outcome, None)
        try:
            accounts = rows(answer.payload.get("data"))
            details = [item for account in accounts for item in rows(account.get("details"))]
            found = tuple(
                VenueBalance(
                    scope=self._scope,
                    asset=_settle_ccy(required_text(item, "ccy")),
                    wallet_balance=required_decimal(item, "cashBal"),
                    available_balance=decimal(item, "availBal"),
                    unrealized_pnl=decimal(item, "upl"),
                    update_time_ms=millis(item, "uTime"),
                )
                for item in details
            )
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)
        return VenueResult(answer.outcome, found)

    def _fill(self, row: Mapping[str, object], key: InstrumentKey | None) -> VenueFill:
        facts = fill_facts(row, REST_FEE)
        return VenueFill(
            scope=self._scope,
            key=self._key(row, key),
            trade_id=facts.trade_id,
            order_id=facts.order_id,
            client_id=facts.client_id,
            side=facts.side,
            quantity=facts.quantity,
            price=facts.price,
            commission=facts.commission,
            commission_asset=facts.commission_asset,
            realized_pnl=facts.realized_pnl,
            event_time_ms=facts.time_ms,
            ownership=classify_client_id(facts.client_id),
        )

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        """Actual fills inside the requested window; bounded recovery uses the 3-month store.

        ``fills-history`` is paged by billId/record time, not fillTime. Read its
        complete instrument slice before filtering actual execution timestamps;
        using record-time begin/end would silently lose boundary executions.
        """
        if not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        try:
            base = self._base(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        path = FILLS if until_ms is None else FILLS_HISTORY
        outcome, found = await self._list(path, base, "billId", deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            fills = tuple(self._fill(row, key) for row in found)
            selected = tuple(
                row
                for row in fills
                if row.event_time_ms >= since_ms
                and (until_ms is None or row.event_time_ms <= until_ms)
            )
            if len({row.trade_id for row in selected}) != len(selected):
                return VenueResult(_shape(), None)
            return VenueResult(outcome, selected)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def orders_since(  # noqa: PLR0911 - explicit missing/failure/retention outcomes
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        """Join recent/archive stores without certifying expired zero-fill cancellations.

        The archive omits canceled orders with no fills. The recent store retains
        them for two hours only, so even an empty joined result proves coverage
        only inside that retention at actual read completion. begin/end filter
        creation time; select requested update times here instead.
        """
        if not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        if self._history_utc_ns is None:
            return VenueResult(_history_unproved(), None)
        try:
            read_now = self._history_now_ms()
            end = read_now if until_ms is None else until_ms
            if (
                since_ms > read_now
                or end > read_now
                or read_now - since_ms >= UNFILLED_CANCEL_RETENTION_MS
            ):
                return VenueResult(_history_unproved(), None)
            params = self._base(key)
            joined: dict[str, VenueOrder] = {}
            outcome = _shape()
            for path in (ORDERS_RECENT_HISTORY, ORDERS_HISTORY):
                outcome, found = await self._list(path, params, "ordId", deadline_ns)
                if found is None:
                    return VenueResult(outcome, None)
                for row in found:
                    required_millis(row, "uTime")
                    order = self._order(row, key)
                    previous = joined.get(order.order_id)
                    if previous is not None and previous != order:
                        return VenueResult(_shape(), None)
                    joined[order.order_id] = order
            if self._history_now_ms() - since_ms >= UNFILLED_CANCEL_RETENTION_MS:
                return VenueResult(_history_unproved(), None)
            selected = tuple(
                order
                for order in joined.values()
                if order.update_time_ms is not None and since_ms <= order.update_time_ms <= end
            )
            return VenueResult(outcome, selected)
        except ClockOffsetUnavailableError:
            return VenueResult(_history_unproved(), None)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    def _history_now_ms(self) -> int:
        if self._history_utc_ns is None:
            raise ReadShapeError("history_retention_clock_missing")
        now = self._history_utc_ns()
        if now is None:
            raise ClockOffsetUnavailableError("history retention needs corrected exchange UTC")
        if type(now) is not int or now < 0:
            raise ReadShapeError("history_retention_clock_invalid")
        return now // 1_000_000

    async def algos_since(  # noqa: PLR0911 - each missing native history fact fails the full read
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        """Every native algo history state/type; no invented begin/end query support."""
        if not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        try:
            params = self._base(key)
            del params["instType"]
            collected: dict[str, VenueAlgo] = {}
            outcome = _shape()
            for kind in ALGO_ORD_TYPES:
                for state in HISTORY_STATES:
                    outcome, found = await self._list(
                        ALGOS_HISTORY,
                        params | {"ordType": kind, "state": state},
                        "algoId",
                        deadline_ns,
                    )
                    if found is None:
                        return VenueResult(outcome, None)
                    for row in found:
                        if row.get("ordType") != kind or row.get("state") != state:
                            return VenueResult(_shape(), None)
                        updated = millis(row, "uTime")
                        if updated is None and state == "effective":
                            updated = millis(row, "triggerTime")
                        if updated is None:
                            return VenueResult(_shape(), None)
                        if updated < since_ms or (until_ms is not None and updated > until_ms):
                            continue
                        algo = self._algo(row, key)
                        previous = collected.get(algo.algo_id)
                        if previous is not None and previous != algo:
                            return VenueResult(_shape(), None)
                        collected[algo.algo_id] = algo
            return VenueResult(outcome, tuple(collected.values()))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    def _income(self, row: Mapping[str, object]) -> tuple[VenueIncome, ...]:
        """Split a bill once into signed economic components, never add balChg again."""
        identity = required_text(row, "billId")
        asset = required_text(row, "ccy")
        stamp = required_millis(row, "ts")
        change = required_decimal(row, "balChg")
        bill_type, subtype = required_text(row, "type"), required_text(row, "subType")
        symbol = optional_text(row, "instId")
        key = (
            self._key(row, None)
            if symbol is not None and row.get("instType") == INST_TYPE
            else None
        )
        if bill_type == "1" and symbol is None:
            components = (("TRANSFER", change),)
        elif (
            key is not None
            and asset in {"USDT", "USDC"}
            and (bill_type == "2" or subtype in {"173", "174"})
        ):
            pnl, fee = required_decimal(row, "pnl"), required_decimal(row, "fee")
            if exact_sum(pnl, fee) != change:
                raise ReadShapeError("bill_component_balance")
            kind = "FUNDING_FEE" if subtype in {"173", "174"} else "REALIZED_PNL"
            components = ((kind, pnl), ("COMMISSION", fee))
        else:
            # Retain unexplained real wallet changes without classifying them as
            # trading PnL or capital flows. Recovery's canonical classifier blocks.
            components = ((f"OKX_UNKNOWN:{bill_type}:{subtype}", change),)
        return tuple(
            VenueIncome(
                scope=self._scope,
                key=key,
                transaction_id=f"{identity}:{kind}",
                income_type=kind,
                asset=asset,
                amount=amount,
                event_time_ms=stamp,
            )
            for kind, amount in components
        )

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        if not _window(start_ms, end_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        # No instType filter: otherwise wallet transfers (which have no instType)
        # disappear and the risk ledger can mistake deposits for trading returns.
        outcome, found = await self._list(
            BILLS_HISTORY, {"begin": str(start_ms), "end": str(end_ms)}, "billId", deadline_ns
        )
        if found is None:
            return VenueResult(outcome, None)
        try:
            income = tuple(
                item
                for row in found
                for item in self._income(row)
                if start_ms <= item.event_time_ms <= end_ms
            )
            return VenueResult(outcome, income)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def unbuilt(self) -> VenueResult[object]:
        """The VenueReads queries this face does not build yet: NOT_SENT, nothing known."""
        return VenueResult(not_built(), None)
