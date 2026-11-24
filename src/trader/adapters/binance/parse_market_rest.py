"""Parsers of the public REST market answers of both hosts (Phase 3): pure, strict, fail closed.

"What does this answer say, is every number in it a number, and which rows could not be read?" Each
parser takes the JSON the read pipeline decoded (``ReadClient.get``) and returns the L0 value of
``trader_domain.market_models`` / ``order_book`` / ``contract_family`` or raises ``ParseFailure``.
Nothing here sends, reads a clock or knows a weight; the client (``market_client.py``) does that.

Owner document: research/binance.md BX-FLT-01 to BX-FLT-04 (``exchangeInfo``), BX-ENV-07 (non-ASCII
symbols), BX-DC-18 (tolerate new fields, an unknown value is UNKNOWN), BX section 4.2; MARKET_
INTELLIGENCE.md section 3.1; the Phase 3 design of 2026-10-10 (decisions D1, D2, D12, D20 to D23,
task T8 and the review hand-off H2-F6; Appendix C holds the wire shapes).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Wire facts the parsers rest on (LIVE 2026-10-10, both hosts, captured bodies in
``tests/unit/binance_market/rest_data``):

* Every price, quantity and rate is a decimal STRING and every id and time a JSON integer. A number
  is read with the strict form ``[0-9]+(.[0-9]+)?`` (``-`` only where a sign is allowed): no
  exponent, no space, no ``NaN``, no non-ASCII digit, nothing longer than 64 characters.
* ``exchangeInfo``: a USD-M row has ``status``; a COIN-M row has ``contractStatus``,
  ``contractSize`` (an integer: 100 for BTC, 10 for the rest) and no ``MIN_NOTIONAL`` filter
  (decision D22). The
  parsers ignore every key they do not read (``permissionSets``, ``maxMoveOrderLimit``,
  ``futuresType``, the ``POSITION_RISK_CONTROL`` filter). A symbol that cannot be read is NOT
  dropped: it is named in ``Listing.skipped_symbols`` so that it still counts as listed. The body's
  ``serverTime`` is a frozen stamp, 25 hours old on both hosts, and is not read at all.
* ``depth``: ``lastUpdateId``, ``E``, ``T``, ``bids``, ``asks`` (``dapi`` adds ``symbol`` and
  ``pair``). An expired delivery contract answers HTTP 200 with empty sides: a valid snapshot of
  nothing (decision D23). The snapshot carries the ``limit`` that was asked for (hand-off H2-F6): a
  side with fewer levels than that is known entirely, so a thin book is complete.
* ``klines``: rows of exactly 12 slots, ``[openTime, open, high, low, close, volume, closeTime,
  quoteVolume, trades, takerBuyBase, takerBuyQuote, ignore]``; for COIN-M the volumes are contracts
  and the quote volumes are coin. A row that cannot be read fails the whole page: a gap in a series
  is never silent.
* ``bookTicker`` and ``premiumIndex``: an ARRAY of rows for the all-symbol call on both hosts. A
  single-symbol answer is an OBJECT on ``fapi`` and an array on ``dapi`` (decision D22), and both
  are accepted. The bulk answers keep expired delivery contracts, rows with a zero bid or ask and,
  for ``premiumIndex``, symbols that are no longer listed (decision D23): they parse, and the hub
  filters them with the listing. ``lastUpdateId`` of a book row is the update id of the stream
  (decision D12).
* ``tradingSchedule``: ``updateTime`` and ``marketSchedules`` with the six groups EQUITY, COMMODITY,
  KR_EQUITY, HK_EQUITY, CN_EQUITY and FX, each ``sessions`` a list of ``startTime``, ``endTime`` and
  ``type`` (PRE_MARKET, REGULAR, AFTER_MARKET, OVERNIGHT, NO_TRADING). An unknown group key is
  counted and skipped (no symbol belongs to it); an unknown type is ``SessionType.UNKNOWN``.

A bulk row that fails is counted and skipped; the answer survives (at most three printable samples
are kept, G13). An answer with no usable row at all is a ``ParseFailure``.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final, cast

from trader.adapters.binance.parsing import (
    ParseFailure,
    as_array,
    as_object,
    optional,
    required,
    validated,
)
from trader_domain.contract_family import (
    ContractRecord,
    ContractVenue,
    parse_session_group,
)
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    ID_MAX_LENGTH,
)
from trader_domain.funding_history import (
    FundingHistoryPage,
    FundingHistoryRequest,
    FundingHistoryRow,
)
from trader_domain.market_models import (
    MAX_INT64,
    MAX_SAMPLES,
    BookTop,
    BookTopBatch,
    DataSource,
    KlineBar,
    Listing,
    MarkPriceBatch,
    MarkPriceTick,
    SessionState,
    TradingSchedule,
    UsdMQuoteStatistics24h,
    parse_session_type,
    safe_sample,
)
from trader_domain.order_book import DepthSnapshot, Level
from trader_domain.trade_display import TradeOpenInterest, TradeTicker24h, TradeVolumeUnit
from trader_domain.usdm_funding_history import (
    UsdFundingHistoryPage,
    UsdFundingHistoryRequest,
    UsdFundingHistoryRow,
)
from trader_domain.venues import require_binance_segment

MAX_DECIMAL_CHARS: Final = 64
"""Engineering bound, no document id: characters of one number text (LIVE 2026-10-10 the longest
price or quantity text had 14 characters)."""

KLINE_SLOTS: Final = 12
"""A kline row has exactly 12 slots (LIVE 2026-10-10, DOC). A different count is refused: with a
slot added in the middle every later index would read the wrong field."""

LEVEL_FIELDS: Final = 2
_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_PLAIN_SIGNED_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")

_FILTER_TYPE: Final = "filterType"
_STATUS_KEYS: Final = MappingProxyType(
    {ContractVenue.USD_M: "status", ContractVenue.COIN_M: "contractStatus"}
)
_OTHER_STATUS_KEYS: Final = MappingProxyType(
    {ContractVenue.USD_M: "contractStatus", ContractVenue.COIN_M: "status"}
)


@dataclass(frozen=True, slots=True)
class Parsed[T]:
    """A parsed value with the rows that were left out of it.

    ``rejected`` counts the rows (or sessions, or symbols) that could not be read and were skipped;
    ``samples`` keeps at most ``MAX_SAMPLES`` printable, shortened notes of them (G13).
    """

    value: T
    rejected: int = 0
    samples: tuple[str, ...] = ()


class _Rejections:
    """Counts the rows a parser left out and keeps a few notes of them."""

    def __init__(self) -> None:
        self.count = 0
        self.samples: list[str] = []

    def note(self, name: str, failure: ParseFailure) -> None:
        """Count one row; keep a sample of it while there is room."""
        self.count += 1
        if len(self.samples) < MAX_SAMPLES:
            self.samples.append(safe_sample(f"{name} ({failure.location}:{failure.reason})"))

    def result[T](self, value: T) -> Parsed[T]:
        """The parsed value with the count and the samples."""
        return Parsed(value, self.count, tuple(self.samples))


# ---------------------------------------------------------------------------------------------
# Strict field readers
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, where: str, *, signed: bool = False) -> Decimal:
    """A finite Decimal from the strict text form. The failure names the field, never the value."""
    if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:
        raise ParseFailure(where, "not_a_number_text")
    pattern = _PLAIN_SIGNED_NUMBER if signed else _PLAIN_NUMBER
    if pattern.fullmatch(value) is None:
        raise ParseFailure(where, "not_a_number_text")
    number = Decimal(value)
    if len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS or abs(number.adjusted()) > (
        DECIMAL_MAX_EXPONENT
    ):
        raise ParseFailure(where, "out_of_range")
    return number


def _integer(value: object, where: str) -> int:
    """A JSON integer from 0 to the int64 maximum (a bool and a float are refused)."""
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ParseFailure(where, "not_an_integer_in_range")
    return value


def _text(value: object, where: str) -> str:
    """A non-empty JSON string."""
    if type(value) is not str or not value:
        raise ParseFailure(where, "not_text")
    return value


def _field_decimal(
    obj: Mapping[str, object], key: str, where: str, *, signed: bool = False
) -> Decimal:
    return _decimal(required(obj, key), f"{where}.{key}", signed=signed)


def _field_integer(obj: Mapping[str, object], key: str, where: str) -> int:
    return _integer(required(obj, key), f"{where}.{key}")


def _field_text(obj: Mapping[str, object], key: str, where: str) -> str:
    return _text(required(obj, key), f"{where}.{key}")


def _row_name(raw: object, index: int) -> str:
    """The symbol of a row for a note if it is readable text, else ``row N``; printable, short."""
    name = raw.get("symbol") if isinstance(raw, dict) else None
    if type(name) is not str or not name:
        return f"row {index}"
    return safe_sample(name)


def _rows(body: object, where: str) -> list[object]:
    """The rows of a bulk answer: an array, or one object (a single-symbol answer of ``fapi``)."""
    if isinstance(body, dict):
        return [body]
    return as_array(body, where)


# ---------------------------------------------------------------------------------------------
# exchangeInfo
# ---------------------------------------------------------------------------------------------


def _filters_by_type(obj: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    found: dict[str, Mapping[str, object]] = {}
    for index, item in enumerate(as_array(required(obj, "filters"), "filters")):
        entry = as_object(item, f"filters[{index}]")
        kind = required(entry, _FILTER_TYPE)
        if type(kind) is not str:
            raise ParseFailure(f"filters[{index}].{_FILTER_TYPE}", "not_text")
        if kind in found:
            raise ParseFailure(f"filters.{kind}", "duplicate")
        found[kind] = entry
    return found


def _filter_value(
    filters: Mapping[str, Mapping[str, object]], kind: str, key: str, *, needed: bool
) -> object | None:
    entry = filters.get(kind)
    if entry is None:
        if needed:
            raise ParseFailure(f"filters.{kind}", "missing")
        return None
    return required(entry, key) if needed else optional(entry, key)


def _status_text(venue: ContractVenue, obj: Mapping[str, object]) -> object:
    """``status`` on ``fapi`` and ``contractStatus`` on ``dapi``; the other key is a fallback."""
    require_binance_segment(venue)
    primary = optional(obj, _STATUS_KEYS[venue])
    if primary is not None:
        return primary
    return required(obj, _OTHER_STATUS_KEYS[venue])


def _contract_record(venue: ContractVenue, raw: object, index: int) -> ContractRecord:
    require_binance_segment(venue)  # a Bybit or OKX segment is never read as a COIN-M row
    where = f"symbols[{index}]"
    obj = as_object(raw, where)
    filters = _filters_by_type(obj)
    coin_m = venue is ContractVenue.COIN_M
    return validated(
        ContractRecord,
        {
            "symbol": required(obj, "symbol"),
            "pair": required(obj, "pair"),
            "venue": venue,
            "contract_type_raw": required(obj, "contractType"),
            "status_raw": _status_text(venue, obj),
            "underlying_raw": required(obj, "underlyingType"),
            "base_asset": required(obj, "baseAsset"),
            "quote_asset": required(obj, "quoteAsset"),
            "margin_asset": required(obj, "marginAsset"),
            "tick_size": _filter_value(filters, "PRICE_FILTER", "tickSize", needed=True),
            "min_price": _filter_value(filters, "PRICE_FILTER", "minPrice", needed=True),
            "max_price": _filter_value(filters, "PRICE_FILTER", "maxPrice", needed=True),
            "step_size": _filter_value(filters, "LOT_SIZE", "stepSize", needed=True),
            "contract_size": required(obj, "contractSize") if coin_m else None,
            "delivery_ms": optional(obj, "deliveryDate"),
            "onboard_ms": optional(obj, "onboardDate"),
            "percent_price_up": _filter_value(
                filters, "PERCENT_PRICE", "multiplierUp", needed=False
            ),
            "percent_price_down": _filter_value(
                filters, "PERCENT_PRICE", "multiplierDown", needed=False
            ),
            "min_notional": (
                None if coin_m else _filter_value(filters, "MIN_NOTIONAL", "notional", needed=False)
            ),
        },
        where,
    )


def _readable_symbol(raw: object) -> str | None:
    """The symbol text of a listing entry if it can be kept by name, else None."""
    name = raw.get("symbol") if isinstance(raw, dict) else None
    if type(name) is str and 0 < len(name) <= ID_MAX_LENGTH and name.isprintable():
        return name
    return None


def parse_listing(venue: ContractVenue, body: object, fetched_utc_ns: int) -> Parsed[Listing]:
    """``exchangeInfo`` of one host (``fapi`` or ``dapi``) as a ``Listing`` (decision D22).

    A symbol that cannot be read is skipped but NAMED (``Listing.skipped_symbols``), so that a
    cross-check against the live book still counts it as listed; it has no record, so nothing is
    scored on it. ``fetched_utc_ns`` is the host UTC reading of the caller: the ``serverTime`` of
    the body is a frozen stamp and is never used.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        ParseFailure: the answer has no ``symbols`` array, an entry has no readable symbol name,
            no symbol at all could be read, or the listing is inconsistent (a duplicate symbol).
    """
    require_binance_segment(venue)
    obj = as_object(body, "exchangeInfo")
    records: list[ContractRecord] = []
    skipped: list[str] = []
    rejections = _Rejections()
    for index, raw in enumerate(as_array(required(obj, "symbols"), "symbols")):
        name = _readable_symbol(raw)
        if name is None:
            raise ParseFailure(f"symbols[{index}].symbol", "no_readable_symbol")
        try:
            records.append(_contract_record(venue, raw, index))
        except ParseFailure as failure:
            skipped.append(name)
            rejections.note(name, failure)
    if not records:
        raise ParseFailure("symbols", "none_parsed")
    listing = validated(
        Listing,
        {
            "venue": venue,
            "records": tuple(records),
            "fetched_utc_ns": fetched_utc_ns,
            "skipped_symbols": tuple(skipped),
        },
        "listing",
    )
    return rejections.result(listing)


# ---------------------------------------------------------------------------------------------
# depth
# ---------------------------------------------------------------------------------------------


def _levels(value: object, where: str) -> tuple[Level, ...]:
    levels: list[Level] = []
    for index, pair in enumerate(as_array(value, where)):
        if type(pair) is not list or len(pair) != LEVEL_FIELDS:
            raise ParseFailure(f"{where}[{index}]", "not_a_pair")
        levels.append(
            (
                _decimal(pair[0], f"{where}[{index}].price"),
                _decimal(pair[1], f"{where}[{index}].qty"),
            )
        )
    return tuple(levels)


def parse_depth_snapshot(body: object, *, symbol: str, requested_limit: int) -> DepthSnapshot:
    """``depth`` of one symbol as a ``DepthSnapshot`` that remembers the limit that was asked for.

    ``requested_limit`` goes into the snapshot (hand-off H2-F6): a side with fewer levels than it
    is known entirely, so a thin book comes out complete. An answer with empty sides (an expired
    contract) is a valid empty snapshot. A ``symbol`` in the body (``dapi`` adds one) must be the
    symbol that was asked for.

    Raises:
        ParseFailure: the answer is not a snapshot, the body names another symbol, or a level is
            malformed, out of order or has a zero quantity.
    """
    obj = as_object(body, "depth")
    named = obj.get("symbol")
    if named is not None and named != symbol:
        raise ParseFailure("depth.symbol", "is_not_the_requested_symbol")
    try:
        return DepthSnapshot(
            last_update_id=_field_integer(obj, "lastUpdateId", "depth"),
            event_ms=_field_integer(obj, "E", "depth"),
            tx_ms=_field_integer(obj, "T", "depth"),
            bids=_levels(required(obj, "bids"), "depth.bids"),
            asks=_levels(required(obj, "asks"), "depth.asks"),
            requested_limit=requested_limit,
        )
    except ValueError:
        raise ParseFailure("depth", "invalid_snapshot") from None


# ---------------------------------------------------------------------------------------------
# klines
# ---------------------------------------------------------------------------------------------


def _kline_bar(raw: object, index: int) -> KlineBar:
    where = f"klines[{index}]"
    row = as_array(raw, where)
    if len(row) != KLINE_SLOTS:
        raise ParseFailure(where, "not_12_slots")
    try:
        return KlineBar(
            open_time_ms=_integer(row[0], f"{where}.openTime"),
            open=_decimal(row[1], f"{where}.open"),
            high=_decimal(row[2], f"{where}.high"),
            low=_decimal(row[3], f"{where}.low"),
            close=_decimal(row[4], f"{where}.close"),
            volume=_decimal(row[5], f"{where}.volume"),
            close_time_ms=_integer(row[6], f"{where}.closeTime"),
            quote_volume=_decimal(row[7], f"{where}.quoteVolume"),
            trades=_integer(row[8], f"{where}.trades"),
            taker_buy_volume=_decimal(row[9], f"{where}.takerBuyBase"),
            taker_buy_quote_volume=_decimal(row[10], f"{where}.takerBuyQuote"),
        )
    except ValueError:
        raise ParseFailure(where, "inconsistent_bar") from None


def parse_klines(body: object) -> tuple[KlineBar, ...]:
    """The bars of a ``klines`` answer, oldest first, the forming bar still in (the client cuts it).

    All or nothing: a row that cannot be read fails the page, because a missing bar is a gap in the
    series (LIVE: every minute produces a bar, so a missing minute is always a data fault). The
    answer must be in strictly ascending open-time order.

    Raises:
        ParseFailure: the answer is not an array of 12-slot rows, a row is malformed or
            inconsistent, or the open times are not strictly ascending.
    """
    bars = tuple(_kline_bar(raw, index) for index, raw in enumerate(as_array(body, "klines")))
    for index in range(1, len(bars)):
        if bars[index].open_time_ms <= bars[index - 1].open_time_ms:
            raise ParseFailure("klines", "open_times_not_ascending")
    return bars


# ---------------------------------------------------------------------------------------------
# bookTicker and premiumIndex (bulk answers)
# ---------------------------------------------------------------------------------------------


def _book_top(raw: object, index: int) -> BookTop:
    where = f"bookTicker[{index}]"
    obj = as_object(raw, where)
    time_ms = _field_integer(obj, "time", where)
    try:
        return BookTop(
            symbol=_field_text(obj, "symbol", where),
            bid=_field_decimal(obj, "bidPrice", where),
            bid_qty=_field_decimal(obj, "bidQty", where),
            ask=_field_decimal(obj, "askPrice", where),
            ask_qty=_field_decimal(obj, "askQty", where),
            update_id=_field_integer(obj, "lastUpdateId", where),
            event_ms=time_ms,
            tx_ms=time_ms,
            source=DataSource.REST,
        )
    except ValueError:
        raise ParseFailure(where, "invalid_row") from None


def parse_book_tickers_all(
    venue: ContractVenue, body: object, fetched_utc_ns: int
) -> Parsed[BookTopBatch]:
    """The all-symbol ``bookTicker`` of one host as a ``BookTopBatch`` (one top per symbol).

    Expired delivery contracts and rows with a zero bid or ask PARSE (``BookTop.is_two_sided`` is
    False for them): the hub filters them with the listing (decision D23). A row that cannot be
    read, and a second row of a symbol already seen, is counted and left out.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        ParseFailure: the answer is neither an array nor a row, or no row could be read.
    """
    require_binance_segment(venue)
    tops: list[BookTop] = []
    seen: set[str] = set()
    rejections = _Rejections()
    for index, raw in enumerate(_rows(body, "bookTicker")):
        try:
            top = _book_top(raw, index)
        except ParseFailure as failure:
            rejections.note(_row_name(raw, index), failure)
            continue
        if top.symbol in seen:
            rejections.note(top.symbol, ParseFailure("bookTicker", "duplicate_symbol"))
            continue
        seen.add(top.symbol)
        tops.append(top)
    if not tops:
        raise ParseFailure("bookTicker", "none_parsed")
    batch = BookTopBatch(
        venue=venue,
        tops=tuple(tops),
        rejected_rows=rejections.count,
        fetched_utc_ns=fetched_utc_ns,
    )
    return rejections.result(batch)


def _mark_tick(raw: object, index: int) -> MarkPriceTick:
    where = f"premiumIndex[{index}]"
    obj = as_object(raw, where)
    # A missing, null or EMPTY text is absent (``parsing.optional``): a delivery contract on the
    # dapi host sends '' here (T8 review F3); any other text that is not a number rejects the row.
    settle = optional(obj, "estimatedSettlePrice")
    rate = optional(obj, "lastFundingRate")
    try:
        return MarkPriceTick(
            symbol=_field_text(obj, "symbol", where),
            mark=_field_decimal(obj, "markPrice", where),
            index=_field_decimal(obj, "indexPrice", where),
            next_funding_ms=_field_integer(obj, "nextFundingTime", where),
            event_ms=_field_integer(obj, "time", where),
            source=DataSource.REST,
            estimated_settle=(
                None if settle is None else _decimal(settle, f"{where}.estimatedSettlePrice")
            ),
            funding_rate=(
                None if rate is None else _decimal(rate, f"{where}.lastFundingRate", signed=True)
            ),
        )
    except ValueError:
        raise ParseFailure(where, "invalid_row") from None


def parse_mark_prices(
    venue: ContractVenue, body: object, fetched_utc_ns: int
) -> Parsed[MarkPriceBatch]:
    """The all-symbol ``premiumIndex`` of one host as a ``MarkPriceBatch`` (one tick per symbol).

    A single-symbol answer (an object on ``fapi``, an array on ``dapi``) is accepted too. A delivery
    contract has funding rate 0 and next funding time 0: both are normal and are kept as they are.
    ``fapi`` returns 927 rows for 924 listed symbols (decision D23); the hub filters them with the
    listing. A row that cannot be read, and a second row of a symbol already seen, is counted and
    left out.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        ParseFailure: the answer is neither an array nor a row, or no row could be read.
    """
    require_binance_segment(venue)
    ticks: list[MarkPriceTick] = []
    seen: set[str] = set()
    rejections = _Rejections()
    for index, raw in enumerate(_rows(body, "premiumIndex")):
        try:
            tick = _mark_tick(raw, index)
        except ParseFailure as failure:
            rejections.note(_row_name(raw, index), failure)
            continue
        if tick.symbol in seen:
            rejections.note(tick.symbol, ParseFailure("premiumIndex", "duplicate_symbol"))
            continue
        seen.add(tick.symbol)
        ticks.append(tick)
    if not ticks:
        raise ParseFailure("premiumIndex", "none_parsed")
    batch = MarkPriceBatch(
        venue=venue,
        ticks=tuple(ticks),
        rejected_rows=rejections.count,
        fetched_utc_ns=fetched_utc_ns,
    )
    return rejections.result(batch)


# ---------------------------------------------------------------------------------------------
# tradingSchedule
# ---------------------------------------------------------------------------------------------


def _session(group_key: str, raw: object, index: int) -> SessionState:
    where = f"marketSchedules.{group_key}.sessions[{index}]"
    obj = as_object(raw, where)
    group = parse_session_group(group_key)
    if group is None:
        raise ParseFailure(where, "unknown_group")
    try:
        return SessionState(
            group=group,
            session_type=parse_session_type(required(obj, "type")),
            start_ms=_field_integer(obj, "startTime", where),
            end_ms=_field_integer(obj, "endTime", where),
        )
    except ValueError:
        raise ParseFailure(where, "invalid_session") from None


def parse_trading_schedule(body: object, fetched_utc_ns: int) -> Parsed[TradingSchedule]:
    """``tradingSchedule`` as a ``TradingSchedule`` (the sessions of the six TradFi market groups).

    A group key this code does not know is counted and skipped, a session that cannot be read is
    counted and skipped, and a session type this code does not know is ``UNKNOWN`` (never
    NO_TRADING). ``updateTime`` may be 21 minutes old (LIVE); it is kept, not judged. The schedule
    is an annotation and never a gate (decision D18).

    Raises:
        ParseFailure: the answer has no ``marketSchedules`` object, or no session could be read.
    """
    obj = as_object(body, "tradingSchedule")
    schedules = as_object(required(obj, "marketSchedules"), "marketSchedules")
    update = optional(obj, "updateTime")
    update_ms = None if update is None else _integer(update, "updateTime")
    sessions: list[SessionState] = []
    rejections = _Rejections()
    for group_key, group_body in schedules.items():
        try:
            listed = as_array(
                required(as_object(group_body, f"marketSchedules.{group_key}"), "sessions"),
                f"marketSchedules.{group_key}.sessions",
            )
        except ParseFailure as failure:
            rejections.note(group_key, failure)
            continue
        for index, raw in enumerate(listed):
            try:
                sessions.append(_session(group_key, raw, index))
            except ParseFailure as failure:
                rejections.note(group_key, failure)
    if not sessions:
        raise ParseFailure("marketSchedules", "none_parsed")
    schedule = TradingSchedule(
        sessions=tuple(sessions), fetched_utc_ns=fetched_utc_ns, update_ms=update_ms
    )
    return rejections.result(schedule)


def _funding_history_row(value: object) -> FundingHistoryRow:
    """Read known fields only after every dictionary key has an exact native shape."""
    if type(value) is not dict:
        raise ParseFailure("funding_history.row", "expected native object")
    if any(type(key) is not str for key in value):
        raise ParseFailure("funding_history.row", "expected native text keys")
    row = cast("dict[str, object]", value)
    symbol = _text(required(row, "symbol"), "funding_history.symbol")
    time_ms = _integer(required(row, "fundingTime"), "funding_history.fundingTime")
    rate = _decimal(required(row, "fundingRate"), "funding_history.fundingRate", signed=True)
    price = _decimal(row["markPrice"], "funding_history.markPrice") if "markPrice" in row else None
    rate_type = row.get("rateType")
    if "rateType" in row and type(rate_type) is not str:
        raise ParseFailure("funding_history.rateType", "expected native text")
    try:
        return FundingHistoryRow(
            venue=ContractVenue.COIN_M,
            symbol=symbol,
            funding_time_ms=time_ms,
            funding_rate=rate,
            mark_price=price,
            rate_type=cast("str | None", rate_type),
        )
    except ValueError:
        raise ParseFailure("funding_history.row", "invalid known fields") from None


def parse_coin_m_funding_history(
    body: object, *, request: FundingHistoryRequest
) -> FundingHistoryPage:
    """Project one bounded decoded history list; ignore extra values, retain all rows.

    One malformed known field refuses the whole page. No sorting, deduplication, clock or
    Regular/Special interpretation occurs. The existing JSON decoder may already have collapsed
    duplicate object member keys; this projection makes no raw-byte or key-uniqueness claim.
    """
    if type(request) is not FundingHistoryRequest or type(body) is not list:
        raise ParseFailure("funding_history", "expected native request and list")
    if len(body) > request.limit:
        raise ParseFailure("funding_history", "response exceeds requested limit")
    rows = tuple(_funding_history_row(row) for row in body)
    try:
        return FundingHistoryPage(request=request, rows=rows)
    except ValueError:
        raise ParseFailure("funding_history", "rows differ from request") from None


def _usdm_funding_history_row(value: object) -> UsdFundingHistoryRow:
    """Preserve native known wire fields without a settlement-type inference."""
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise ParseFailure("usdm_funding_history.row", "expected native object and text keys")
    row = cast("dict[str, object]", value)
    where = "usdm_funding_history"
    symbol = _text(required(row, "symbol"), where + ".symbol")
    time_ms = _integer(required(row, "fundingTime"), where + ".fundingTime")
    rate = _decimal(required(row, "fundingRate"), where + ".fundingRate", signed=True)
    price = _decimal(row["markPrice"], where + ".markPrice") if "markPrice" in row else None
    rate_type = row.get("rateType")
    if "rateType" in row and type(rate_type) is not str:
        raise ParseFailure(where + ".rateType", "expected native text")
    try:
        return UsdFundingHistoryRow(
            venue=ContractVenue.USD_M,
            symbol=symbol,
            funding_time_ms=time_ms,
            funding_rate=rate,
            mark_price=price,
            rate_type=cast("str | None", rate_type),
        )
    except ValueError:
        raise ParseFailure(where + ".row", "invalid known fields") from None


def parse_usdm_funding_history(
    body: object, *, request: UsdFundingHistoryRequest
) -> UsdFundingHistoryPage:
    """One bounded whole page; retain arrival order and every duplicate."""
    if type(request) is not UsdFundingHistoryRequest or type(body) is not list:
        raise ParseFailure("usdm_funding_history", "expected native request and list")
    if len(body) > request.limit:
        raise ParseFailure("usdm_funding_history", "response exceeds requested limit")
    rows = tuple(_usdm_funding_history_row(row) for row in body)
    try:
        return UsdFundingHistoryPage(request=request, rows=rows)
    except ValueError:
        raise ParseFailure("usdm_funding_history", "rows differ from request") from None


def parse_usdm_quote_statistics_24h(body: object, *, symbol: str) -> UsdMQuoteStatistics24h:
    """One requested USD-M rolling-window object, with original exchange times only."""
    where = "usdm_quote_statistics_24h"
    if type(body) is not dict or any(type(key) is not str for key in body):
        raise ParseFailure(where, "expected native object and text keys")
    row = cast("dict[str, object]", body)
    requested = _text(symbol, where + ".requested_symbol")
    named = _field_text(row, "symbol", where)
    if named != requested:
        raise ParseFailure(where + ".symbol", "is_not_the_requested_symbol")
    try:
        return UsdMQuoteStatistics24h(
            symbol=named,
            venue=ContractVenue.USD_M,
            quote_volume=_field_decimal(row, "quoteVolume", where),
            last_price=_field_decimal(row, "lastPrice", where),
            open_ms=_field_integer(row, "openTime", where),
            close_ms=_field_integer(row, "closeTime", where),
        )
    except ValueError:
        raise ParseFailure(where, "invalid_statistics") from None


def _trade_ticker24h(venue: ContractVenue, raw: object, *, coin_m: bool) -> TradeTicker24h:
    where = "trade_tickers_24h"
    row = as_object(raw, where)
    opened, closed = _field_integer(row, "openTime", where), _field_integer(row, "closeTime", where)
    if closed < opened:
        raise ParseFailure(where, "reversed_window")
    return TradeTicker24h(
        symbol=_field_text(row, "symbol", where),
        venue=venue,
        event_ms=None,
        price_change=_field_decimal(row, "priceChange", where, signed=True),
        price_change_percent=_field_decimal(row, "priceChangePercent", where, signed=True),
        weighted_average_price=_field_decimal(row, "weightedAvgPrice", where),
        last_price=_field_decimal(row, "lastPrice", where),
        last_quantity=_field_decimal(row, "lastQty", where),
        open_price=_field_decimal(row, "openPrice", where),
        high_price=_field_decimal(row, "highPrice", where),
        low_price=_field_decimal(row, "lowPrice", where),
        volume=_field_decimal(row, "volume", where),
        counter_volume=_field_decimal(row, "baseVolume" if coin_m else "quoteVolume", where),
        volume_unit=TradeVolumeUnit.CONTRACT_BASE if coin_m else TradeVolumeUnit.BASE_QUOTE,
        open_time_ms=opened,
        close_time_ms=closed,
        first_trade_id=_field_integer(row, "firstId", where),
        last_trade_id=_field_integer(row, "lastId", where),
        trade_count=_field_integer(row, "count", where),
        pair=_field_text(row, "pair", where) if coin_m else None,
        venue_tag=2 if coin_m else 1,
    )


def parse_trade_tickers_24h(
    venue: ContractVenue, body: object
) -> Parsed[tuple[TradeTicker24h, ...]]:
    """Actual all-symbol response; count unusable/duplicate rows without inventing replacements."""
    require_binance_segment(venue)
    coin_m = venue is ContractVenue.COIN_M
    ticks: list[TradeTicker24h] = []
    seen: set[str] = set()
    rejections = _Rejections()
    for index, raw in enumerate(as_array(body, "trade_tickers_24h")):
        try:
            tick = _trade_ticker24h(venue, raw, coin_m=coin_m)
        except ParseFailure as failure:
            rejections.note(_row_name(raw, index), failure)
            continue
        if tick.symbol in seen:
            rejections.note(tick.symbol, ParseFailure("trade_tickers_24h", "duplicate_symbol"))
            continue
        seen.add(tick.symbol)
        ticks.append(tick)
    if not ticks:
        raise ParseFailure("trade_tickers_24h", "none_parsed")
    return rejections.result(tuple(ticks))


def parse_trade_open_interest(
    venue: ContractVenue, body: object, *, symbol: str
) -> TradeOpenInterest:
    """A symbol-correlated real current quantity, preserving segment units."""
    require_binance_segment(venue)
    where = "trade_open_interest"
    row = as_object(body, where)
    named = _field_text(row, "symbol", where)
    if named != symbol:
        raise ParseFailure(where, "unexpected_symbol")
    return TradeOpenInterest(
        symbol=named,
        venue=venue,
        exchange_ms=_field_integer(row, "time", where),
        quantity=_field_decimal(row, "openInterest", where),
    )
