"""MV17: the Bybit V5 linear recon reads (VenueReads) through the SafeBox's gate.read.

Owner document: .cache/mv-design/PLAN.md task MV17 ("Recon reads": order/realtime (open plus the
    last 500 closed, by orderLinkId), order/history (7-day windows), execution/list,
    position/list?settleCoin=USDT, wallet-balance (coin USDT); "open orders AND conditional orders
    are both read, or the read fails"; exact grant rows because the K5 regex catches v5/order/*).
Filled in: multi-venue task MV17 (the core side; the service composes the actual reader).

Bybit keeps conditional orders in the SAME store as normal orders, filtered by ``orderFilter``:
the working book is read twice (``Order`` and ``StopOrder``) and BOTH reads must succeed, or
neither half is returned (M17-1: the conditional store is never skipped). Every page is followed
to its end; a malformed row makes the whole read INDETERMINATE. A snapshot is native facts, never
local adoption.

Cover (MV17 review): ``closeOnTrigger`` is a reduce flag, never whole-position cover. A conditional
order (``stopOrderType`` Stop) and a Partial TP/SL cover their ``qty`` (``close_position`` False);
only a Full-mode position TP/SL (``tpslMode`` Full with StopLoss, TakeProfit or TrailingStop)
covers the whole position (``close_position`` True, no quantity), as in
``trader_domain.venue_protection``; any other shape is unknown (None) and never counts as cover.
Position margin comes from a fresh account/info read through the same SignedReads; deprecated
tradeMode is never evidence. Missing, classic and portfolio modes fail the position read.

The trailing stop is position-level (``position/trading-stop`` carries no orderLinkId), so a query
by our TRL client id is answered from ``position/list`` (``trailingStop`` set on the one-way
position). ``position/list`` and the private position topic carry only that distance and never
the activation price, so neither is read for it (the ``position/trading-stop`` answer is empty):
the read trailing row has no trigger price, and the activation price is core's own journalled
request (B3). ``orders_since``/``algos_since`` read ``order/history`` in windows of
at most 7 days.

The UTA transaction log follows every cursor for USDT and USDC, preserving funding, session PnL,
fees and external flows as separately typed native income; unknown types remain unclassified.
Not built here (NOT_SENT ``read:not_built``): the configuration reads beyond account margin facts
and the liquidation history; each needs an exact
read row in the scope rule
(``tests/architecture/rules/scope.py`` VENUE_READS) that this task has not added.
"""

from collections.abc import Callable, Hashable, Iterable, Mapping
from decimal import Decimal
from typing import Final

from trader.adapters.base.gate_read import GateReader, ReadAnswer, SignedReads, not_built
from trader.adapters.base.pending_reads import PendingVenueReads
from trader.adapters.base.read_parse import (
    FillFacts,
    ReadShapeError,
    decimal,
    flag,
    mapping,
    millis,
    optional_text,
    required_decimal,
    required_millis,
    required_text,
    rows,
    text,
    whole,
)
from trader.adapters.bybit.outcomes import classify_bybit_read
from trader.adapters.bybit.recon_income import SETTLEMENT_CURRENCIES, transaction_income
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import ClientIdRole, classify_client_id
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

SEGMENT: Final = ContractVenue.BYBIT_LINEAR
CATEGORY: Final = "linear"
SETTLE_COIN: Final = "USDT"
REALTIME: Final = "/v5/order/realtime"
HISTORY: Final = "/v5/order/history"
EXECUTIONS: Final = "/v5/execution/list"
POSITIONS: Final = "/v5/position/list"
WALLET: Final = "/v5/account/wallet-balance"
TRANSACTION_LOG: Final = "/v5/account/transaction-log"
ORDER_FILTER: Final = "Order"
STOP_FILTER: Final = "StopOrder"
PAGE_LIMIT: Final = "50"
MAX_PAGES: Final = 20
"""Engineering bound: more pages than this is an INDETERMINATE read, never a truncated book."""
WINDOW_MS: Final = 7 * 86_400_000
"""DOC: order/history and execution/list take at most a 7-day startTime..endTime window."""
RULE_NOT_FOUND: Final = "read:not_found"
RULE_SHAPE: Final = "read:shape"
RULE_PAGES: Final = "read:too_many_pages"
RULE_WINDOW: Final = "read:window_refused"
_SIDE: Final = {"Buy": OrderSide.BUY, "Sell": OrderSide.SELL}
_ORDER_STATUS: Final = {
    "New": OrderStatus.NEW,
    "PartiallyFilled": OrderStatus.PARTIALLY_FILLED,
    "Filled": OrderStatus.FILLED,
    "Cancelled": OrderStatus.CANCELED,
    "PartiallyFilledCanceled": OrderStatus.CANCELED,
    "Deactivated": OrderStatus.CANCELED,
    "Rejected": OrderStatus.REJECTED,
}
_ALGO_STATUS: Final = {
    "Untriggered": AlgoStatus.NEW,
    "Triggered": AlgoStatus.TRIGGERED,
    "New": AlgoStatus.TRIGGERED,
    "PartiallyFilled": AlgoStatus.TRIGGERED,
    "Filled": AlgoStatus.FINISHED,
    "Cancelled": AlgoStatus.CANCELED,
    "Deactivated": AlgoStatus.CANCELED,
    "Rejected": AlgoStatus.REJECTED,
}
_TIF: Final = {"GTC": Tif.GTC, "IOC": Tif.IOC, "FOK": Tif.FOK, "PostOnly": Tif.GTX}
_TRIGGER_BY: Final = {
    "MarkPrice": ObservedWorkingType.MARK_PRICE,
    "LastPrice": ObservedWorkingType.CONTRACT_PRICE,
}
_RISES: Final = 1
_FALLS: Final = 2
"""triggerDirection: 1 triggers when the price rises, 2 when it falls (DOC order/create)."""
_CONDITIONAL: Final = "Stop"
"""stopOrderType of a conditional order from order/create with triggerPrice (our stop and TP)."""
_PARTIAL_TPSL: Final = frozenset({"PartialStopLoss", "PartialTakeProfit"})
_FULL_TPSL: Final = frozenset({"StopLoss", "TakeProfit", "TrailingStop"})
_STOP_TYPES: Final = frozenset({"StopLoss", "PartialStopLoss"})
_PROFIT_TYPES: Final = frozenset({"TakeProfit", "PartialTakeProfit"})
_TRAILING: Final = "TrailingStop"
_ONE_WAY: Final = 0
_ROLE_LENGTH: Final = 3
_TRAILING_ROLE: Final = ClientIdRole.TRL.value


def classify_bybit_answer(http_status: int, body: str) -> ClassifiedOutcome:
    """A signed read answer through the MV7 read table (retCode in the body)."""
    code: int | None = None
    try:
        payload = loads_strict(body.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        payload = None
    if isinstance(payload, dict):
        value = payload.get("retCode")
        code = value if type(value) is int else None
    return classify_bybit_read(http_status=http_status, ret_code=code)


def _shape() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_SHAPE)


def _window(since_ms: object, until_ms: object) -> bool:
    """A [since, until] window of at most 7 days (order/history and execution/list)."""
    return (
        type(since_ms) is int
        and type(until_ms) is int
        and 0 <= since_ms < until_ms <= since_ms + WINDOW_MS
    )


def _settle_coin(value: str) -> str:
    if value not in SETTLEMENT_CURRENCIES:
        raise ReadShapeError("coin")
    return value


def _symbol_coin(symbol: str) -> str:
    """Documented Bybit linear perpetual identifiers; dated/inverse forms are not admitted."""
    if symbol.endswith("USDT"):
        return "USDT"
    if symbol.endswith("PERP"):
        return "USDC"
    raise ReadShapeError("perpetual_symbol")


def _unique[T](values: Iterable[T], identity: Callable[[T], Hashable]) -> tuple[T, ...]:
    """Collapse identical replay rows; a conflicting stable ID is never partial success."""
    found: dict[Hashable, T] = {}
    for value in values:
        key = identity(value)
        if key in found and found[key] != value:
            raise ReadShapeError("conflicting_id")
        found[key] = value
    return tuple(found.values())


def _side(row: Mapping[str, object]) -> OrderSide:
    side = _SIDE.get(text(row, "side"))
    if side is None:
        raise ReadShapeError("side")
    return side


def fill_facts(row: Mapping[str, object]) -> FillFacts:
    """One execution as its fill facts, for ``execution/list`` AND the ``execution`` stream topic
    (MV19 review: one mapping, so a fill that arrives both ways has the same facts in both).

    The time is ``execTime`` (required: a fill without its time is malformed, never time 0). The
    realized PnL is read by neither source: the stream row carries ``execPnl``, but no saved
    Bybit document shows it on the execution list, so both carry None rather than differ."""
    fee = decimal(row, "execFee")
    fee_currency = optional_text(row, "feeCurrency")
    if fee is not None and fee_currency is None:
        fee_currency = _symbol_coin(required_text(row, "symbol"))
    return FillFacts(
        trade_id=required_text(row, "execId"),
        order_id=required_text(row, "orderId"),
        client_id=optional_text(row, "orderLinkId"),
        side=_side(row),
        quantity=required_decimal(row, "execQty"),
        price=required_decimal(row, "execPrice"),
        commission=fee,
        commission_asset=fee_currency if fee is not None else None,
        realized_pnl=None,
        time_ms=required_millis(row, "execTime"),
    )


def _conditional_type(row: Mapping[str, object], side: OrderSide) -> AlgoType:
    stop_type = optional_text(row, "stopOrderType")
    if stop_type == _TRAILING:
        return AlgoType.TRAILING_STOP_MARKET
    if text(row, "orderType") != "Market":
        return AlgoType.UNKNOWN
    if stop_type in _STOP_TYPES:
        return AlgoType.STOP_MARKET
    if stop_type in _PROFIT_TYPES:
        return AlgoType.TAKE_PROFIT_MARKET
    direction = row.get("triggerDirection")
    if stop_type != _CONDITIONAL or type(direction) is not int:
        return AlgoType.UNKNOWN
    stop = (side is OrderSide.SELL and direction == _FALLS) or (
        side is OrderSide.BUY and direction == _RISES
    )
    return AlgoType.STOP_MARKET if stop else AlgoType.TAKE_PROFIT_MARKET


def _cover(row: Mapping[str, object]) -> tuple[bool | None, Decimal | None]:
    """(close_position, quantity) of one conditional row; ``closeOnTrigger`` never decides it.

    A conditional order or a Partial TP/SL covers its qty; a Full-mode position TP/SL covers the
    whole position (no quantity); any other shape is unknown and never counts as cover.
    """
    stop_type = optional_text(row, "stopOrderType")
    mode = optional_text(row, "tpslMode")
    quantity = decimal(row, "qty")
    if (stop_type == _CONDITIONAL and mode is None) or (
        stop_type in _PARTIAL_TPSL or (stop_type in _FULL_TPSL and mode == "Partial")
    ):
        return False, quantity
    if stop_type in _FULL_TPSL and mode == "Full":
        return True, None
    return None, quantity


def _not_found() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.STATE_CONFLICT, RULE_NOT_FOUND)


class BybitReconReads(PendingVenueReads):
    """The signed reads of one Bybit linear account; the service composes the reader."""

    def __init__(
        self, scope: VenueScope, reader: GateReader | None, *, clock: Clock | None = None
    ) -> None:
        if scope != VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BYBIT, segment=SEGMENT):
            raise ValueError("the LIVE Bybit linear scope is required (signed reads)")
        self._scope = scope
        self._clock = clock
        self._reads = SignedReads(
            reader, venue=VenueId.BYBIT, segment=SEGMENT.value, classify=classify_bybit_answer
        )

    @property
    def scope(self) -> VenueScope:
        return self._scope

    def _key(self, symbol: str) -> InstrumentKey:
        _symbol_coin(symbol)
        return InstrumentKey(SEGMENT, symbol)

    def _base(self, key: InstrumentKey | None) -> dict[str, str]:
        if key is not None and key != InstrumentKey(SEGMENT, key.symbol):
            raise ReadShapeError("segment")
        if key is not None:
            _symbol_coin(key.symbol)
        params = {"category": CATEGORY}
        params |= {"symbol": key.symbol} if key is not None else {"settleCoin": SETTLE_COIN}
        return params

    def _bases(self, key: InstrumentKey | None) -> tuple[dict[str, str], ...]:
        if key is not None:
            return (self._base(key),)
        return tuple({"category": CATEGORY, "settleCoin": coin} for coin in SETTLEMENT_CURRENCIES)

    async def _list(
        self, path: str, params: dict[str, str], deadline_ns: int
    ) -> tuple[ClassifiedOutcome, list[Mapping[str, object]] | None]:
        """Every page of one list read (``nextPageCursor``), or the first failure."""
        found: list[Mapping[str, object]] = []
        cursor = ""
        seen_cursors: set[str] = set()
        outcome: ClassifiedOutcome | None = None
        for _ in range(MAX_PAGES):
            query = params | {"limit": PAGE_LIMIT} | ({"cursor": cursor} if cursor else {})
            answer: ReadAnswer = await self._reads.get(path, query, deadline_ns=deadline_ns)
            if answer.payload is None:
                return answer.outcome, None
            outcome = answer.outcome
            try:
                result = mapping(answer.payload.get("result"))
                page = rows(result.get("list"))
                if len(page) > int(PAGE_LIMIT) or result.get("category", CATEGORY) != CATEGORY:
                    raise ReadShapeError("page")
                found += page
                cursor = optional_text(result, "nextPageCursor") or ""
                if cursor and (
                    cursor in seen_cursors
                    or len(cursor) > 512
                    or any(not 33 <= ord(char) <= 126 for char in cursor)
                ):
                    raise ReadShapeError("cursor")
                seen_cursors.add(cursor)
            except ReadShapeError:
                return _shape(), None
            if not cursor:
                return outcome, found
        return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_PAGES), None

    def _order(self, row: Mapping[str, object]) -> VenueOrder:
        side = _side(row)
        client = optional_text(row, "orderLinkId")
        order_type = text(row, "orderType")
        if order_type not in {"Limit", "Market"}:
            raise ReadShapeError("orderType")
        return VenueOrder(
            scope=self._scope,
            key=self._key(required_text(row, "symbol")),
            family=ContractFamily.CRYPTO_PERPETUAL,
            order_id=required_text(row, "orderId"),
            client_id=client,
            side=side,
            order_type=AlgoType.LIMIT if order_type == "Limit" else AlgoType.MARKET,
            status=_ORDER_STATUS.get(text(row, "orderStatus"), OrderStatus.UNKNOWN),
            quantity=required_decimal(row, "qty"),
            executed_quantity=decimal(row, "cumExecQty") or Decimal(0),
            price=decimal(row, "price") if order_type == "Limit" else None,
            average_price=decimal(row, "avgPrice") or None,
            tif=_TIF.get(text(row, "timeInForce")),
            good_till_date_ms=None,
            reduce_only=flag(row, "reduceOnly"),
            update_time_ms=millis(row, "updatedTime"),
            ownership=classify_client_id(client),
        )

    def _algo(self, row: Mapping[str, object]) -> VenueAlgo:
        side = _side(row)
        client = optional_text(row, "orderLinkId")
        limit = text(row, "orderType") == "Limit"
        close_position, quantity = _cover(row)
        return VenueAlgo(
            scope=self._scope,
            key=self._key(required_text(row, "symbol")),
            family=ContractFamily.CRYPTO_PERPETUAL,
            algo_id=required_text(row, "orderId"),
            client_id=client,
            child_order_id=None,
            side=side,
            algo_type=_conditional_type(row, side),
            status=_ALGO_STATUS.get(text(row, "orderStatus"), AlgoStatus.UNKNOWN),
            quantity=quantity,
            trigger_price=decimal(row, "triggerPrice"),
            limit_price=decimal(row, "price") if limit else None,
            tif=_TIF.get(text(row, "timeInForce")) if limit else None,
            good_till_date_ms=None,
            working_type=_TRIGGER_BY.get(text(row, "triggerBy"), ObservedWorkingType.UNKNOWN),
            reduce_only=flag(row, "reduceOnly"),
            close_position=close_position,
            update_time_ms=millis(row, "updatedTime"),
            ownership=classify_client_id(client),
        )

    def _checked(
        self, row: Mapping[str, object], key: InstrumentKey | None, coin: str | None = None
    ) -> None:
        symbol = required_text(row, "symbol")
        settle_coin = _symbol_coin(symbol)
        if key is not None and symbol != key.symbol:
            raise ReadShapeError("symbol")
        if coin is not None and settle_coin != coin:
            raise ReadShapeError("settleCoin")

    async def working_book(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, tuple[VenueOrder, ...] | None, tuple[VenueAlgo, ...] | None]:
        """Both stores and, for a global query, both settlement assets; all or none."""
        try:
            bases = self._bases(key)
        except ReadShapeError:
            return _shape(), None, None
        normal: list[Mapping[str, object]] = []
        stops: list[Mapping[str, object]] = []
        outcome: ClassifiedOutcome | None = None
        for base in bases:
            for order_filter, destination in ((ORDER_FILTER, normal), (STOP_FILTER, stops)):
                outcome, page = await self._list(
                    REALTIME, base | {"orderFilter": order_filter}, deadline_ns
                )
                if page is None:
                    return outcome, None, None
                try:
                    for row in page:
                        self._checked(row, key, base.get("settleCoin"))
                except ReadShapeError:
                    return _shape(), None, None
                destination.extend(page)
        try:
            orders = _unique((self._order(row) for row in normal), lambda row: row.order_id)
            algos = _unique((self._algo(row) for row in stops), lambda row: row.algo_id)
        except (ReadShapeError, ValueError):
            return _shape(), None, None
        assert outcome is not None
        return outcome, orders, algos

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        outcome, orders, _ = await self.working_book(key, deadline_ns=deadline_ns)
        return VenueResult(outcome, orders)

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        outcome, _, algos = await self.working_book(key, deadline_ns=deadline_ns)
        return VenueResult(outcome, algos)

    async def _by_client_id(
        self, key: InstrumentKey, client_id: str, order_filter: str, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, Mapping[str, object] | None]:
        try:
            base = self._base(key) | {"orderLinkId": client_id, "orderFilter": order_filter}
        except ReadShapeError:
            return _shape(), None
        for path in (REALTIME, HISTORY):
            outcome, found = await self._list(path, base, deadline_ns)
            if found is None:
                return outcome, None
            matching = [row for row in found if row.get("orderLinkId") == client_id]
            if len(matching) > 1 or len(matching) != len(found):
                return _shape(), None
            if matching:
                return outcome, matching[0]
        return _not_found(), None

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        outcome, row = await self._by_client_id(key, client_id, ORDER_FILTER, deadline_ns)
        if row is None:
            return VenueResult(outcome, None)
        try:
            self._checked(row, key)
            return VenueResult(outcome, self._order(row))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    def _trailing_row(
        self, found: list[Mapping[str, object]], key: InstrumentKey, client_id: str
    ) -> VenueAlgo | None:
        for row in found:
            self._checked(row, key)
        if any(row.get("positionIdx") != _ONE_WAY for row in found) or len(found) > 1:
            raise ReadShapeError("positionIdx")
        if not found:
            return None
        row = found[0]
        position = self._position(row)
        distance = decimal(row, "trailingStop")
        if distance is None or distance < 0:
            raise ReadShapeError("trailingStop")
        if distance == 0 or position.signed_quantity == 0:
            return None
        return VenueAlgo(
            scope=self._scope,
            key=position.key,
            family=ContractFamily.CRYPTO_PERPETUAL,
            algo_id=client_id,
            client_id=client_id,
            child_order_id=None,
            side=OrderSide.SELL if position.signed_quantity > 0 else OrderSide.BUY,
            algo_type=AlgoType.TRAILING_STOP_MARKET,
            status=AlgoStatus.NEW,
            quantity=None,
            trigger_price=None,  # B3: no read carries activePrice; core's journalled request does
            limit_price=None,
            tif=None,
            good_till_date_ms=None,
            working_type=ObservedWorkingType.UNKNOWN,
            reduce_only=True,
            close_position=True,
            update_time_ms=position.update_time_ms,
            ownership=classify_client_id(client_id),
        )

    async def _trailing(
        self, key: InstrumentKey, client_id: str, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        """Our TRL stop from position/list: the one-way position's ``trailingStop``.

        The trading-stop sends no orderLinkId, so the position is the trailing stop's only native
        identity and our TRL client id stands as its id; none set (or a flat position) is
        STATE_CONFLICT ``read:not_found``. The distance is not compared here: the engine binds
        the row by its client id and status only.
        """
        try:
            base = self._base(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        outcome, found = await self._list(POSITIONS, base, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            algo = self._trailing_row(found, key, client_id)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)
        if algo is None:
            return VenueResult(_not_found(), None)
        return VenueResult(outcome, algo)

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        if type(client_id) is str and client_id[:_ROLE_LENGTH] == _TRAILING_ROLE:
            return await self._trailing(key, client_id, deadline_ns)
        outcome, row = await self._by_client_id(key, client_id, STOP_FILTER, deadline_ns)
        if row is None:
            return VenueResult(outcome, None)
        try:
            self._checked(row, key)
            return VenueResult(outcome, self._algo(row))
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    def _position(
        self, row: Mapping[str, object], margin: MarginType = MarginType.UNKNOWN
    ) -> VenuePosition:
        size = required_decimal(row, "size")
        side = text(row, "side")
        if side not in {"Buy", "Sell", ""} or (side == "" and size != 0) or size < 0:
            raise ReadShapeError("side")
        return VenuePosition(
            scope=self._scope,
            key=self._key(required_text(row, "symbol")),
            family=ContractFamily.CRYPTO_PERPETUAL,
            signed_quantity=size.copy_negate() if side == "Sell" else size,
            qty_unit=QuantityUnit.BASE,
            entry_price=decimal(row, "avgPrice"),
            mark_price=decimal(row, "markPrice") or None,
            liquidation_price=decimal(row, "liqPrice"),
            leverage=whole(decimal(row, "leverage")),
            margin_type=margin,
            margin_asset=_symbol_coin(required_text(row, "symbol")),
            unrealized_pnl=decimal(row, "unrealisedPnl"),
            update_time_ms=millis(row, "updatedTime"),
        )

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        try:
            bases = self._bases(key)
        except ReadShapeError:
            return VenueResult(_shape(), None)
        from trader.adapters.bybit.key_reads import read_margin_facts  # noqa: PLC0415 - key_reads reuses read maps

        account_outcome, account = await read_margin_facts(self._reads, deadline_ns=deadline_ns)
        if account is None:
            return VenueResult(account_outcome, None)
        margins = {"ISOLATED_MARGIN": MarginType.ISOLATED, "REGULAR_MARGIN": MarginType.CROSSED}
        margin = None if account.margin_mode is None else margins.get(account.margin_mode)
        if account.unified_margin_status not in {3, 4, 5, 6} or margin is None:
            return VenueResult(_shape(), None)  # Unknown/classic/portfolio is never guessed cross.
        found: list[Mapping[str, object]] = []
        outcome: ClassifiedOutcome | None = None
        for base in bases:
            outcome, page = await self._list(POSITIONS, base, deadline_ns)
            if page is None:
                return VenueResult(outcome, None)
            try:
                for row in page:
                    self._checked(row, key, base.get("settleCoin"))
            except ReadShapeError:
                return VenueResult(_shape(), None)
            found.extend(page)
        try:
            positions = _unique((self._position(row, margin) for row in found), lambda row: row.key)
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)
        assert outcome is not None
        return VenueResult(outcome, positions)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        params = {"accountType": "UNIFIED", "coin": ",".join(SETTLEMENT_CURRENCIES)}
        answer = await self._reads.get(WALLET, params, deadline_ns=deadline_ns)
        if answer.payload is None:
            return VenueResult(answer.outcome, None)
        try:
            accounts = rows(mapping(answer.payload.get("result")).get("list"))
            coins = [coin for account in accounts for coin in rows(account.get("coin"))]
            found = _unique(
                (
                    VenueBalance(
                        scope=self._scope,
                        asset=_settle_coin(required_text(coin, "coin")),
                        wallet_balance=required_decimal(coin, "walletBalance"),
                        available_balance=None,
                        unrealized_pnl=decimal(coin, "unrealisedPnl"),
                        update_time_ms=None,
                    )
                    for coin in coins
                ),
                lambda row: row.asset,
            )
            if {balance.asset for balance in found} != set(SETTLEMENT_CURRENCIES):
                raise ReadShapeError("unreported_settlement_balance")
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)
        return VenueResult(answer.outcome, found)

    def _fill(self, row: Mapping[str, object]) -> VenueFill:
        facts = fill_facts(row)
        return VenueFill(
            scope=self._scope,
            key=self._key(required_text(row, "symbol")),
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
        if not _window(since_ms, until_ms):
            return VenueResult(ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_WINDOW), None)
        try:
            base = self._base(key) | {"startTime": str(since_ms), "endTime": str(until_ms)}
        except ReadShapeError:
            return VenueResult(_shape(), None)
        outcome, found = await self._list(EXECUTIONS, base, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            for row in found:
                self._checked(row, key)
            return VenueResult(
                outcome, _unique((self._fill(row) for row in found), lambda row: row.trade_id)
            )
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def _history(
        self,
        key: InstrumentKey,
        since_ms: int,
        until_ms: int | None,
        order_filter: str,
        deadline_ns: int,
    ) -> tuple[ClassifiedOutcome, list[Mapping[str, object]] | None]:
        """order/history of one store inside one window of at most 7 days (DOC order/history)."""
        if not _window(since_ms, until_ms):
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_WINDOW), None
        try:
            base = self._base(key) | {
                "orderFilter": order_filter,
                "startTime": str(since_ms),
                "endTime": str(until_ms),
            }
        except ReadShapeError:
            return _shape(), None
        outcome, found = await self._list(HISTORY, base, deadline_ns)
        if found is None:
            return outcome, None
        try:
            for row in found:
                self._checked(row, key)
        except ReadShapeError:
            return _shape(), None
        return outcome, found

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        """Closed and open normal orders of one window (both stores are read separately)."""
        outcome, found = await self._history(key, since_ms, until_ms, ORDER_FILTER, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(
                outcome, _unique((self._order(row) for row in found), lambda row: row.order_id)
            )
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        """The conditional store's history of one window (M17-1: never skipped)."""
        outcome, found = await self._history(key, since_ms, until_ms, STOP_FILTER, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            return VenueResult(
                outcome, _unique((self._algo(row) for row in found), lambda row: row.algo_id)
            )
        except (ReadShapeError, ValueError):
            return VenueResult(_shape(), None)

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        """Complete UTA ledger pages for both approved settlement assets, or no snapshot."""
        if (
            type(start_ms) is not int
            or type(end_ms) is not int
            or not 0 <= start_ms <= end_ms <= start_ms + WINDOW_MS
        ):
            return VenueResult(ClassifiedOutcome(OutcomeClass.NOT_SENT, RULE_WINDOW), None)
        found: list[VenueIncome] = []
        outcome: ClassifiedOutcome | None = None
        for currency in SETTLEMENT_CURRENCIES:
            # No category filter: wallet transfers may have no product category.
            params = {
                "accountType": "UNIFIED",
                "currency": currency,
                "startTime": str(start_ms),
                "endTime": str(end_ms),
            }
            outcome, page = await self._list(TRANSACTION_LOG, params, deadline_ns)
            if page is None:
                return VenueResult(outcome, None)
            try:
                for row in page:
                    found.extend(
                        transaction_income(
                            self._scope, row, currency=currency, start_ms=start_ms, end_ms=end_ms
                        )
                    )
            except (ReadShapeError, ValueError, ArithmeticError):
                return VenueResult(_shape(), None)
        try:
            normalized = _unique(found, lambda row: (row.transaction_id, row.income_type))
        except ReadShapeError:
            return VenueResult(_shape(), None)
        assert outcome is not None  # The fixed two-currency tuple is nonempty.
        return VenueResult(outcome, normalized)

    async def unbuilt(self) -> VenueResult[object]:
        """The VenueReads queries this face does not build yet: NOT_SENT, nothing known."""
        return VenueResult(not_built(), None)
