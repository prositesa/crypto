"""OKX public market DTOs and parsers (MV8; saved LA-MV1 and official V5 DOC).

All sizes are contracts unless a field explicitly says coin/USD. Ticker USD volume
is volCcy24h*last. Funding intervals come from nextFundingTime-fundingTime.
Tiers have QUANTITY basis in contracts and VENUE_PUBLIC_READ provenance. Malformed
bulk rows are counted; a malformed ordered page fails whole, so no gap is hidden.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal, localcontext
from itertools import pairwise
from typing import Final

from trader.adapters.okx.endpoints import CANDLE_LIMIT_MAX, ORDERBOOK_LIMIT_MAX
from trader.adapters.okx.parse_instruments import check_symbol, validated
from trader.adapters.okx.parsing import (
    Parsed,
    ParseFailure,
    Rejections,
    as_array,
    as_object,
    decimal_value,
    envelope,
    flag,
    integer_value,
    optional_decimal,
    required,
    text_value,
    unique_symbol,
)
from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.order_book import DepthSnapshot, Level
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST

_PRECISION: Final = 2 * DECIMAL_MAX_DIGITS + 20
_MINUTE_MS: Final = 60_000
_BOOK_ROW_WIDTH: Final = 4
_CANDLE_ROW_WIDTH: Final = 9


def check_limit(value: object, maximum: int) -> int:
    """Validate a bounded request integer before a request can be sent."""
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError("limit is outside the endpoint range")
    return value


def _symbol(row: Mapping[str, object], expected: str | None = None) -> str:
    value = validated("instId", lambda: check_symbol(required(row, "instId")))
    if expected is not None and value != expected:
        raise ParseFailure("instId", "wrong_symbol")
    return value


def _swap(row: Mapping[str, object]) -> None:
    if row.get("instType") != "SWAP":
        raise ParseFailure("instType", "not_swap")


def _positive(row: Mapping[str, object], key: str) -> Decimal:
    value = decimal_value(required(row, key), key)
    if value <= 0:
        raise ParseFailure(key, "not_positive")
    return value


def _batch[T](
    payload: object, parser: Callable[[Mapping[str, object]], T]
) -> Parsed[tuple[T, ...]]:
    values: list[T] = []
    rejected = Rejections()
    seen: set[str] = set()
    for index, raw in enumerate(envelope(payload)):
        name = f"row[{index}]"
        try:
            row = as_object(raw, name)
            name = text_value(required(row, "instId"), "instId")
            unique_symbol(seen, name)
            values.append(parser(row))
        except ParseFailure as failure:
            if failure.reason == "duplicate_symbol":
                raise
            rejected.note(name, failure)
    return Parsed(tuple(values), rejected.count, rejected.samples)


def parse_server_time(payload: object) -> int:
    """The one venue timestamp of /public/time, with no local-clock substitution."""
    rows = envelope(payload)
    if len(rows) != 1:
        raise ParseFailure("data", "not_one_row")
    return integer_value(required(as_object(rows[0], "time"), "ts"), "ts")


@dataclass(frozen=True, slots=True)
class OkxTicker:
    """A complete ticker snapshot; absent optional values are unavailable."""

    symbol: str
    ts_ms: int
    last: Decimal | None
    bid: Decimal | None
    ask: Decimal | None
    bid_size: Decimal | None
    ask_size: Decimal | None
    volume_contracts: Decimal | None
    volume_coin: Decimal | None
    high_24h: Decimal | None
    low_24h: Decimal | None
    open_24h: Decimal | None

    @property
    def volume_usd(self) -> Decimal | None:
        """The plan's explicitly sourced volume estimate, not vol24h contracts."""
        if self.last is None or self.volume_coin is None:
            return None
        with localcontext() as context:
            context.prec = _PRECISION
            return self.volume_coin * self.last


def parse_ticker_row(row: Mapping[str, object]) -> OkxTicker:
    """Read a full REST/WS ticker; OKX sends snapshots, never Bybit-style deltas."""
    _swap(row)
    return OkxTicker(
        _symbol(row),
        integer_value(required(row, "ts"), "ts"),
        *(
            optional_decimal(row, key)
            for key in (
                "last",
                "bidPx",
                "askPx",
                "bidSz",
                "askSz",
                "vol24h",
                "volCcy24h",
                "high24h",
                "low24h",
                "open24h",
            )
        ),
    )


def parse_tickers(payload: object) -> Parsed[tuple[OkxTicker, ...]]:
    """Read every valid ticker while reporting every rejected row."""
    return _batch(payload, parse_ticker_row)


@dataclass(frozen=True, slots=True)
class OkxFunding:
    """Funding data with the venue's own current/next settlement times."""

    symbol: str
    rate: Decimal
    funding_time_ms: int
    next_funding_time_ms: int
    ts_ms: int
    next_rate: Decimal | None
    minimum_rate: Decimal | None
    maximum_rate: Decimal | None

    @property
    def interval_ms(self) -> int:
        """Per-instrument interval, never a constant eight hours (M8-4)."""
        return self.next_funding_time_ms - self.funding_time_ms


def parse_funding_row(row: Mapping[str, object]) -> OkxFunding:
    """Read one SWAP funding row; ANY also contains FUTURES and these are refused."""
    symbol = _symbol(row)
    if not symbol.endswith("-SWAP"):
        raise ParseFailure("instId", "not_swap")
    start = integer_value(required(row, "fundingTime"), "fundingTime")
    end = integer_value(required(row, "nextFundingTime"), "nextFundingTime")
    if end <= start:
        raise ParseFailure("nextFundingTime", "not_after_funding")
    return OkxFunding(
        symbol,
        decimal_value(required(row, "fundingRate"), "fundingRate", signed=True),
        start,
        end,
        integer_value(required(row, "ts"), "ts"),
        optional_decimal(row, "nextFundingRate", signed=True),
        optional_decimal(row, "minFundingRate", signed=True),
        optional_decimal(row, "maxFundingRate", signed=True),
    )


def parse_funding(payload: object) -> Parsed[tuple[OkxFunding, ...]]:
    """Bulk ANY retains observable refusals for other products."""
    return _batch(payload, parse_funding_row)


@dataclass(frozen=True, slots=True)
class OkxMarkPrice:
    """The mark's venue time and exact decimal price."""

    symbol: str
    price: Decimal
    ts_ms: int


def parse_mark_row(row: Mapping[str, object]) -> OkxMarkPrice:
    """Read a mark for the fixed SWAP instrument type."""
    _swap(row)
    return OkxMarkPrice(
        _symbol(row), _positive(row, "markPx"), integer_value(required(row, "ts"), "ts")
    )


def parse_marks(payload: object) -> Parsed[tuple[OkxMarkPrice, ...]]:
    """Read the bulk mark answer, with visible rejection diagnostics."""
    return _batch(payload, parse_mark_row)


@dataclass(frozen=True, slots=True)
class OkxOpenInterest:
    """Contracts, coin and USD are separate fields, never interchangeable."""

    symbol: str
    contracts: Decimal
    coin: Decimal
    usd: Decimal
    ts_ms: int


def _interest(row: Mapping[str, object]) -> OkxOpenInterest:
    _swap(row)
    return OkxOpenInterest(
        _symbol(row),
        decimal_value(required(row, "oi"), "oi"),
        decimal_value(required(row, "oiCcy"), "oiCcy"),
        decimal_value(required(row, "oiUsd"), "oiUsd"),
        integer_value(required(row, "ts"), "ts"),
    )


def parse_open_interest(payload: object) -> Parsed[tuple[OkxOpenInterest, ...]]:
    """Read current interest; this endpoint is not a historical series."""
    return _batch(payload, _interest)


@dataclass(frozen=True, slots=True)
class OkxPriceLimit:
    """Absolute buy/sell bounds and the venue's explicit enabled flag."""

    symbol: str
    enabled: bool
    buy_limit: Decimal | None
    sell_limit: Decimal | None
    ts_ms: int


def _one(payload: object, symbol: str) -> Mapping[str, object]:
    rows = envelope(payload)
    if len(rows) != 1:
        raise ParseFailure("data", "not_one_row")
    row = as_object(rows[0], "data[0]")
    _symbol(row, symbol)
    return row


def parse_price_limit(payload: object, *, symbol: str) -> OkxPriceLimit:
    """Disabled limits stay disabled; enabled bounds must both be present and positive."""
    row = _one(payload, symbol)
    enabled = flag(required(row, "enabled"), "enabled")
    buy, sell = optional_decimal(row, "buyLmt"), optional_decimal(row, "sellLmt")
    if enabled and (buy is None or sell is None or buy <= 0 or sell <= 0):
        raise ParseFailure("limits", "enabled_without_bounds")
    return OkxPriceLimit(symbol, enabled, buy, sell, integer_value(required(row, "ts"), "ts"))


def book_levels(raw: object, where: str) -> tuple[Level, ...]:
    """Read price and CONTRACT size, discarding only deprecated/count fields."""
    result: list[Level] = []
    for item in as_array(raw, where):
        row = as_array(item, where)
        if len(row) != _BOOK_ROW_WIDTH:
            raise ParseFailure(where, "wrong_width")
        result.append((decimal_value(row[0], where), decimal_value(row[1], where)))
    return tuple(result)


def parse_orderbook(payload: object, *, requested_limit: int) -> DepthSnapshot:
    """REST books carry seqId but never seed an incremental WS book."""
    check_limit(requested_limit, ORDERBOOK_LIMIT_MAX)
    rows = envelope(payload)
    if len(rows) != 1:
        raise ParseFailure("data", "not_one_row")
    row = as_object(rows[0], "book")
    timestamp = integer_value(required(row, "ts"), "ts")
    return validated(
        "book",
        lambda: DepthSnapshot(
            integer_value(required(row, "seqId"), "seqId"),
            timestamp,
            timestamp,
            book_levels(required(row, "bids"), "bids"),
            book_levels(required(row, "asks"), "asks"),
            requested_limit,
        ),
    )


@dataclass(frozen=True, slots=True)
class OkxCandle:
    """A trade bar with contract/coin/quote volumes and venue confirmation."""

    start_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_contracts: Decimal
    volume_coin: Decimal
    volume_quote: Decimal
    confirmed: bool


def parse_candle_row(raw: object, frame: Timeframe) -> OkxCandle:
    """Read all nine fields, refusing bad OHLC, alignment and confirmation words."""
    row = as_array(raw, "candle")
    if len(row) != _CANDLE_ROW_WIDTH or type(row[-1]) is not str or row[-1] not in {"0", "1"}:
        raise ParseFailure("candle", "wrong_shape")
    start = integer_value(row[0], "ts")
    if bucket_open_ms(start, frame) != start:
        raise ParseFailure("ts", "not_aligned")
    values = tuple(decimal_value(value, "candle.value") for value in row[1:-1])
    opening, high, low, close = values[:4]
    if not 0 < low <= min(opening, close) <= max(opening, close) <= high:
        raise ParseFailure("candle", "inconsistent_ohlc")
    return OkxCandle(
        start, opening, high, low, close, values[4], values[5], values[6], row[-1] == "1"
    )


def parse_candles(
    payload: object, *, timeframe: Timeframe, requested_limit: int
) -> tuple[OkxCandle, ...]:
    """Return oldest first, preserving forming rows as confirmed=False."""
    check_limit(requested_limit, CANDLE_LIMIT_MAX)
    rows = envelope(payload)
    if len(rows) > requested_limit:
        raise ParseFailure("data", "more_than_requested")
    bars = tuple(parse_candle_row(row, timeframe) for row in rows)[::-1]
    if any(before.start_ms >= after.start_ms for before, after in pairwise(bars)):
        raise ParseFailure("data", "not_newest_first")
    return bars


@dataclass(frozen=True, slots=True)
class OkxTrade:
    """A public trade; size is contracts and side is the aggressor's side."""

    symbol: str
    trade_id: str
    price: Decimal
    size: Decimal
    side: str
    ts_ms: int
    source: str


def parse_trade_row(row: Mapping[str, object], *, symbol: str | None = None) -> OkxTrade:
    """Require the returned instrument and the documented buy/sell vocabulary."""
    side = text_value(required(row, "side"), "side")
    if side not in {"buy", "sell"}:
        raise ParseFailure("side", "unknown")
    return OkxTrade(
        _symbol(row, symbol),
        text_value(required(row, "tradeId"), "tradeId"),
        _positive(row, "px"),
        _positive(row, "sz"),
        side,
        integer_value(required(row, "ts"), "ts"),
        text_value(required(row, "source"), "source", allow_empty=True),
    )


def parse_trades(payload: object, *, symbol: str) -> tuple[OkxTrade, ...]:
    """Return a strict ordered page; no unreadable row silently disappears."""
    trades = tuple(
        parse_trade_row(as_object(raw, "trade"), symbol=symbol) for raw in envelope(payload)
    )[::-1]
    if any(before.ts_ms > after.ts_ms for before, after in pairwise(trades)):
        raise ParseFailure("data", "not_newest_first")
    return trades


@dataclass(frozen=True, slots=True)
class OkxFundingHistoryRow:
    """Both advertised and realized settlement rates, never substituted for each other."""

    symbol: str
    time_ms: int
    rate: Decimal
    realized_rate: Decimal | None


def parse_funding_history(payload: object, *, symbol: str) -> tuple[OkxFundingHistoryRow, ...]:
    """A newest-first funding page becomes oldest-first; interval is not assumed."""
    result: list[OkxFundingHistoryRow] = []
    for raw in envelope(payload):
        row = as_object(raw, "funding")
        _symbol(row, symbol)
        result.append(
            OkxFundingHistoryRow(
                symbol,
                integer_value(required(row, "fundingTime"), "fundingTime"),
                decimal_value(required(row, "fundingRate"), "fundingRate", signed=True),
                optional_decimal(row, "realizedRate", signed=True),
            )
        )
    result.reverse()
    if any(before.time_ms >= after.time_ms for before, after in pairwise(result)):
        raise ParseFailure("data", "not_newest_first")
    return tuple(result)


@dataclass(frozen=True, slots=True)
class OkxPositionTier:
    """Raw venue boundaries are inclusive CONTRACT quantities, without normalization."""

    minimum: Decimal
    maximum: Decimal
    maintenance_rate: Decimal
    initial_rate: Decimal
    maximum_leverage: Decimal


@dataclass(frozen=True, slots=True)
class OkxPositionTiers:
    """The conservative native projection and every unmodified financial venue value."""

    table: BracketTable
    raw_tiers: tuple[OkxPositionTier, ...]
    quantity_step: Decimal


def _tier(row: Mapping[str, object], floor: Decimal) -> BracketTier:
    leverage = min(
        MAX_LEVERAGE_REQUEST,
        int(_positive(row, "maxLever").to_integral_value(rounding=ROUND_FLOOR)),
    )
    return validated(
        "tier",
        lambda: BracketTier(
            floor=floor,
            cap=_positive(row, "maxSz"),
            maint_margin_ratio=_positive(row, "mmr"),
            cum=Decimal(0),
            max_leverage=leverage,
        ),
    )


def parse_position_tiers(
    payload: object, *, symbol: str, inst_family: str, quantity_step: Decimal, as_of_utc_ns: int
) -> OkxPositionTiers:
    """Read a complete isolated/cross family table in CONTRACTS (never USD notional).

    OKX provides no maintenance deduction in this response; its stated tier formula
    uses the tier rate, so cum=0. Inclusive minSz is validated against the ACTUAL
    instrument step: next minSz = preceding maxSz + step. Native half-open tiers
    switch at preceding maxSz, one lot EARLY: MM/IM can only rise and max leverage
    can only fall. Raw boundaries and decimal leverage are retained unchanged.
    """
    check_symbol(symbol)
    if type(quantity_step) is not Decimal or not quantity_step.is_finite() or quantity_step <= 0:
        raise ParseFailure("quantity_step", "not_positive_decimal")
    tiers: list[BracketTier] = []
    raw_tiers: list[OkxPositionTier] = []
    for index, raw in enumerate(envelope(payload)):
        row = as_object(raw, "tier")
        if row.get("instFamily") != inst_family or row.get("instId") not in ("", symbol):
            raise ParseFailure("instFamily", "wrong_instrument")
        if integer_value(required(row, "tier"), "tier") != index + 1:
            raise ParseFailure("tier", "not_contiguous")
        raw_tier = OkxPositionTier(
            decimal_value(required(row, "minSz"), "minSz"),
            _positive(row, "maxSz"),
            _positive(row, "mmr"),
            _positive(row, "imr"),
            _positive(row, "maxLever"),
        )
        floor = Decimal(0) if not raw_tiers else raw_tiers[-1].maximum
        with localcontext() as context:
            context.prec = _PRECISION
            expected_minimum = Decimal(0) if not raw_tiers else floor + quantity_step
        if raw_tier.minimum != expected_minimum or raw_tier.maximum <= raw_tier.minimum:
            raise ParseFailure("minSz", "not_contiguous_on_quantity_step")
        if raw_tiers and (
            raw_tier.initial_rate < raw_tiers[-1].initial_rate
            or raw_tier.maintenance_rate < raw_tiers[-1].maintenance_rate
            or raw_tier.maximum_leverage > raw_tiers[-1].maximum_leverage
        ):
            raise ParseFailure("tier", "not_monotonic")
        projected = _tier(row, floor)
        with localcontext() as context:
            context.prec = _PRECISION
            if raw_tier.initial_rate * projected.max_leverage > 1:
                raise ParseFailure("imr", "projection_would_understate_margin")
        raw_tiers.append(raw_tier)
        tiers.append(projected)
    table = validated(
        "tiers",
        lambda: BracketTable(
            symbol=symbol,
            venue=ContractVenue.OKX_SWAP,
            source=BracketSource.VENUE_PUBLIC_READ,
            basis=BracketBasis.QUANTITY,
            tiers=tuple(tiers),
            as_of_utc_ns=as_of_utc_ns,
        ),
    )
    return OkxPositionTiers(table, tuple(raw_tiers), quantity_step)


def parse_system_status(payload: object) -> Parsed[tuple[Mapping[str, object], ...]]:
    """Keep maintenance facts and reject malformed rows; empty is the captured normal case."""
    rows: list[Mapping[str, object]] = []
    rejections = Rejections()
    for index, raw in enumerate(envelope(payload)):
        try:
            row = as_object(raw, "status")
            for key in ("title", "state", "begin", "end"):
                text_value(required(row, key), key)
            rows.append(row)
        except ParseFailure as failure:
            rejections.note(f"row[{index}]", failure)
    return Parsed(tuple(rows), rejections.count, rejections.samples)
