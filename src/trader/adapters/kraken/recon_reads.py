"""Authenticated Kraken PF history through the native keyless GateReader seam.

The normal history and trigger history are separate documented event stores;
an unavailable one stays unknown. Remaining KR16/KR17 account/config/live-store
queries explicitly remain pending, not empty-successful and not LIVE-ready.
Pagination/cash-leg arithmetic adapts CCXT 4.5.94 (MIT; CCXT contributors).
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

from trader.adapters.base.gate_read import GateReader, SignedReads
from trader.adapters.base.pending_reads import PendingVenueReads
from trader.adapters.base.read_parse import (
    ReadShapeError,
    exact_sum,
    flag,
    mapping,
    optional_text,
    required_text,
    rows,
)
from trader.adapters.kraken.history_parse import (
    classify_kraken_history,
    date_ms,
    decode_kraken_json,
    execution,
    natural,
    number,
    order_event,
    trigger_event,
)
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import classify_client_id
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoType,
    OrderSide,
    Tif,
    VenueAlgo,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from decimal import Decimal

SEGMENT: Final = ContractVenue.KRAKEN_PF
ACCOUNT_LOG: Final = "/api/history/v3/account-log"
EXECUTIONS: Final = "/api/history/v3/executions"
ORDERS: Final = "/api/history/v3/orders"
TRIGGERS: Final = "/api/history/v3/triggers"
PAGE_LIMIT: Final = 25
MAX_PAGES: Final = 20
MAX_CURSOR_CHARS: Final = 2048
_NORMAL_TYPES: Final = {
    "Limit": (AlgoType.LIMIT, Tif.GTC),
    "Post": (AlgoType.LIMIT, Tif.GTX),
    "IoC": (AlgoType.LIMIT, Tif.IOC),
    "Market": (AlgoType.MARKET, None),
    "FillOrKill": (AlgoType.LIMIT, Tif.FOK),
}
_FLOW_INFO: Final = frozenset(
    {
        "deposit",
        "withdrawal",
        "transfer",
        "admin transfer",
        "subaccount transfer",
        "cross-exchange transfer",
    }
)
_TRADE_INFO: Final = frozenset(
    {
        "futures trade",
        "futures liquidation",
        "futures partial liquidation",
        "futures assignment",
        "futures assignee",
        "futures assignor",
        "futures unwind counterparty",
        "futures unwind bankrupt",
        "covered liquidation",
        "settlement",
    }
)


def _unknown(rule: str = "read:kraken_shape") -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, rule)


def _window(start: object, end: object) -> bool:
    return type(start) is int and start >= 0 and type(end) is int and start <= end < (1 << 63) - 1


def _require(condition: bool, field: str) -> None:  # noqa: FBT001 - predicate assertion helper
    if not condition:
        raise ReadShapeError(field)


class KrakenReconReads(PendingVenueReads):
    """One authenticated derivatives account; no private key or network client in Core."""

    def __init__(
        self, scope: VenueScope, reader: GateReader | None, *, clock: Clock | None = None
    ) -> None:
        if scope != VenueScope(book=RiskBook.LIVE, venue_id=VenueId.KRAKEN, segment=SEGMENT):
            raise ValueError("the LIVE Kraken PF scope is required")
        self._scope = scope
        self._clock = clock
        self._account_uid: str | None = None
        self._reads = SignedReads(
            reader,
            venue=VenueId.KRAKEN,
            segment=SEGMENT.value,
            classify=classify_kraken_history,
            decode_payload=decode_kraken_json,
        )

    @property
    def scope(self) -> VenueScope:
        return self._scope

    def _account(self, payload: Mapping[str, object]) -> None:
        uid = required_text(payload, "accountUid")
        if self._account_uid is not None and uid != self._account_uid:
            raise ReadShapeError("history_account_changed")
        self._account_uid = uid

    def _key(
        self, row: Mapping[str, object], key: InstrumentKey | None, field: str = "tradeable"
    ) -> InstrumentKey:
        symbol = required_text(row, field).upper()
        if not symbol.startswith("PF_") or "_" in symbol[3:]:
            raise ReadShapeError("linear_perpetual")
        found = InstrumentKey(SEGMENT, symbol)
        if key is not None and found != key:
            raise ReadShapeError("history_instrument")
        return found

    async def _events(  # noqa: PLR0911 - terminal pagination outcomes remain explicit
        self, path: str, key: InstrumentKey, start_ms: int, end_ms: int, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, list[Mapping[str, object]] | None]:
        if key.segment is not SEGMENT:
            return _unknown("read:segment"), None
        query = {
            "tradeable": key.symbol,
            "since": str(start_ms),
            "before": str(end_ms + 1),
            "sort": "asc",
            "count": str(PAGE_LIMIT),
        }
        found: dict[str, Mapping[str, object]] = {}
        tokens: set[str] = set()
        token = ""
        for _ in range(MAX_PAGES):
            answer = await self._reads.get(
                path,
                query | ({"continuation_token": token} if token else {}),
                deadline_ns=deadline_ns,
            )
            if answer.payload is None:
                return answer.outcome, None
            try:
                self._account(answer.payload)
                page = rows(answer.payload.get("elements"))
                next_token = optional_text(answer.payload, "continuationToken")
                _require(
                    next_token is None or len(next_token) <= MAX_CURSOR_CHARS, "continuation_token"
                )
                for row in page:
                    identity = required_text(row, "uid")
                    stamp = natural(row, "timestamp")
                    _require(start_ms <= stamp <= end_ms, "history_window")
                    previous = found.get(identity)
                    _require(previous is None or previous == row, "history_id_conflict")
                    found[identity] = row
                if next_token is None:
                    if len(page) >= PAGE_LIMIT:
                        return _unknown("read:kraken_cursor_missing"), None
                    return answer.outcome, list(found.values())
                if not page or next_token in tokens:
                    return _unknown("read:kraken_cursor_stalled"), None
                tokens.add(next_token)
                token = next_token
            except (ReadShapeError, ValueError):
                return _unknown(), None
        return _unknown("read:kraken_page_limit"), None

    def _side(self, row: Mapping[str, object]) -> OrderSide:
        value = required_text(row, "direction")
        if value not in {"Buy", "Sell"}:
            raise ReadShapeError("direction")
        return OrderSide.BUY if value == "Buy" else OrderSide.SELL

    def _fill(self, row: Mapping[str, object], key: InstrumentKey) -> VenueFill:
        trade = execution(row)
        order = mapping(trade.get("order"))
        if required_text(order, "accountUid") != self._account_uid:
            raise ReadShapeError("execution_account")
        found_key = self._key(order, key)
        details = mapping(trade["orderData"]) if trade.get("orderData") is not None else None
        fee = None if details is None else number(details, "fee")
        pnl = None if details is None else number(details, "realizedPnl", optional=True)
        client = optional_text(order, "clientId")
        return VenueFill(
            scope=self._scope,
            key=found_key,
            trade_id=required_text(trade, "uid"),
            order_id=required_text(order, "uid"),
            client_id=client,
            side=self._side(order),
            quantity=number(trade, "quantity"),
            price=number(trade, "price"),
            commission=fee,
            commission_asset="USD" if fee is not None else None,
            realized_pnl=pnl,
            event_time_ms=natural(trade, "timestamp"),
            ownership=classify_client_id(client),
        )

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        if until_ms is None or not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        outcome, found = await self._events(EXECUTIONS, key, since_ms, until_ms, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            fills: dict[str, VenueFill] = {}
            for row in found:
                fill = self._fill(row, key)
                _require(since_ms <= fill.event_time_ms <= until_ms, "fill_time_window")
                previous = fills.get(fill.trade_id)
                _require(previous is None or previous == fill, "execution_conflict")
                fills[fill.trade_id] = fill
            return VenueResult(outcome, tuple(fills.values()))
        except (ReadShapeError, ValueError):
            return VenueResult(_unknown(), None)

    def _order(
        self, row: Mapping[str, object], key: InstrumentKey, status: OrderStatus
    ) -> VenueOrder:
        found_key = self._key(row, key)
        if required_text(row, "accountUid") != self._account_uid:
            raise ReadShapeError("order_account")
        kind = _NORMAL_TYPES.get(required_text(row, "orderType"))
        if kind is None:
            raise ReadShapeError("normal_order_type")
        remaining, filled = number(row, "quantity"), number(row, "filled")
        if remaining < 0 or filled < 0:
            raise ReadShapeError("order_quantity")
        if status is OrderStatus.NEW:
            status = (
                OrderStatus.FILLED
                if filled > 0 and remaining == 0
                else OrderStatus.PARTIALLY_FILLED
                if filled > 0
                else status
            )
        client = optional_text(row, "clientId")
        return VenueOrder(
            scope=self._scope,
            key=found_key,
            family=ContractFamily.CRYPTO_PERPETUAL,
            order_id=required_text(row, "uid"),
            client_id=client,
            side=self._side(row),
            order_type=kind[0],
            status=status,
            quantity=exact_sum(remaining, filled),
            executed_quantity=filled,
            price=number(row, "limitPrice") if kind[0] is AlgoType.LIMIT else None,
            average_price=None,
            tif=kind[1],
            good_till_date_ms=None,
            reduce_only=flag(row, "reduceOnly"),
            update_time_ms=natural(row, "lastUpdateTimestamp"),
            ownership=classify_client_id(client),
        )

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        if until_ms is None or not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        outcome, found = await self._events(ORDERS, key, since_ms, until_ms, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            result: dict[str, VenueOrder] = {}
            for event in sorted(found, key=lambda row: natural(row, "timestamp")):
                row, status = order_event(event)
                order = self._order(row, key, status)
                result[order.order_id] = order
            return VenueResult(outcome, tuple(result.values()))
        except (ReadShapeError, ValueError):
            return VenueResult(_unknown(), None)

    def _algo(self, row: Mapping[str, object], key: InstrumentKey, status: AlgoStatus) -> VenueAlgo:
        found_key = self._key(row, key)
        if required_text(row, "accountUid") != self._account_uid:
            raise ReadShapeError("trigger_account")
        trigger = mapping(row.get("triggerOptions"))
        kind = required_text(row, "orderType")
        price = number(row, "limitPrice", optional=True)
        limited = (price is not None and price > 0) or trigger.get("limitPriceOffset") is not None
        types = {
            "Stop": AlgoType.STOP if limited else AlgoType.STOP_MARKET,
            "TakeProfit": AlgoType.TAKE_PROFIT if limited else AlgoType.TAKE_PROFIT_MARKET,
            "TrailingStop": AlgoType.TRAILING_STOP_MARKET,
        }
        algo_type = types.get(kind)
        if algo_type is None:
            raise ReadShapeError("trigger_order_type")
        source = required_text(trigger, "triggerSignal")
        basis = {
            "MarkPrice": ObservedWorkingType.MARK_PRICE,
            "LastPrice": ObservedWorkingType.CONTRACT_PRICE,
        }.get(source, ObservedWorkingType.UNKNOWN)
        client = optional_text(row, "clientId")
        return VenueAlgo(
            scope=self._scope,
            key=found_key,
            family=ContractFamily.CRYPTO_PERPETUAL,
            algo_id=required_text(row, "uid"),
            client_id=client,
            child_order_id=None,
            side=self._side(row),
            algo_type=algo_type,
            status=status,
            quantity=number(row, "quantity"),
            trigger_price=number(trigger, "triggerPrice"),
            limit_price=price if limited else None,
            tif=None,
            good_till_date_ms=None,
            working_type=basis,
            reduce_only=flag(row, "reduceOnly"),
            close_position=False,
            update_time_ms=natural(row, "lastUpdateTimestamp"),
            ownership=classify_client_id(client),
        )

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        if until_ms is None or not _window(since_ms, until_ms):
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.NOT_SENT, "read:window_refused"), None
            )
        outcome, found = await self._events(TRIGGERS, key, since_ms, until_ms, deadline_ns)
        if found is None:
            return VenueResult(outcome, None)
        try:
            result: dict[str, VenueAlgo] = {}
            for event in sorted(found, key=lambda row: natural(row, "timestamp")):
                row, status = trigger_event(event)
                algo = self._algo(row, key, status)
                result[algo.algo_id] = algo
            return VenueResult(outcome, tuple(result.values()))
        except (ReadShapeError, ValueError):
            return VenueResult(_unknown(), None)

    def _income(self, row: Mapping[str, object]) -> tuple[VenueIncome, ...]:
        asset = required_text(row, "asset").upper()
        contract = optional_text(row, "contract")
        if contract is not None and asset == contract.upper():
            return ()  # A position-size leg is not money; the separate cash leg remains.
        stamp, row_id = date_ms(row, "date"), natural(row, "id")
        info = required_text(row, "info")
        old, new = number(row, "old_balance"), number(row, "new_balance")
        change = exact_sum(new, old.copy_negate())
        key = None if contract is None else self._key({"tradeable": contract}, None)
        components: tuple[tuple[str, Decimal], ...]
        if info in _FLOW_INFO:
            components = (("TRANSFER", change),)
        elif info in _TRADE_INFO or info == "funding rate change":
            pnl = number(row, "realized_pnl", optional=True)
            funding = number(row, "realized_funding", optional=True)
            fee = number(row, "fee", optional=True)
            parts: list[tuple[str, Decimal]] = []
            if pnl is not None:
                parts.append(("REALIZED_PNL", pnl))
            if funding is not None:
                parts.append(("FUNDING_FEE", funding))
            if fee is not None:
                parts.append(("COMMISSION", fee.copy_negate()))
            if not parts or exact_sum(*(value for _, value in parts)) != change:
                raise ReadShapeError("account_log_component_balance")
            components = tuple(parts)
        else:
            components = ((f"KRAKEN_UNKNOWN:{info}", change),)
        return tuple(
            VenueIncome(
                scope=self._scope,
                key=key,
                transaction_id=f"{row_id}:{kind}",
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
        query = {
            "since": str(start_ms),
            "before": str(end_ms + 1),
            "sort": "asc",
            "count": str(PAGE_LIMIT),
        }
        cursor: int | None = None
        found: dict[int, Mapping[str, object]] = {}
        for _ in range(MAX_PAGES):
            params = query | ({"from": str(cursor)} if cursor is not None else {})
            answer = await self._reads.get(ACCOUNT_LOG, params, deadline_ns=deadline_ns)
            if answer.payload is None:
                return VenueResult(answer.outcome, None)
            try:
                self._account(answer.payload)
                page = rows(answer.payload.get("logs"))
                ids = []
                for row in page:
                    identity = natural(row, "id")
                    _require(cursor is None or identity >= cursor, "account_log_cursor")
                    previous = found.get(identity)
                    _require(previous is None or previous == row, "account_log_id_conflict")
                    found[identity] = row
                    ids.append(identity)
                if len(page) < PAGE_LIMIT:
                    income = tuple(item for row in found.values() for item in self._income(row))
                    _require(
                        all(start_ms <= item.event_time_ms <= end_ms for item in income),
                        "account_log_window",
                    )
                    return VenueResult(answer.outcome, income)
                next_cursor = max(ids) + 1
                if cursor is not None and next_cursor <= cursor:
                    return VenueResult(_unknown("read:kraken_cursor_stalled"), None)
                cursor = next_cursor
            except (ReadShapeError, ValueError):
                return VenueResult(_unknown(), None)
        return VenueResult(_unknown("read:kraken_page_limit"), None)
