"""Parsers for the public market answers: server time, ``exchangeInfo`` and ``bookTicker``.

Owner document: research/binance.md BX-TIME-03 (``serverTime``), BX-FLT-01 to BX-FLT-04 (symbol
fields and filters), BX-ENV-07, BX-ENV-08 (non-ASCII symbols, contract types), BX-RL-01 (rate
limits), BX section 4.2 (``bookTicker``), BX-DC-16, BX-DC-18.
Filled in: Phase 2 (AR-P-02); ``bookTicker`` was added in the Phase 2 follow-up of 2026-10-10.

Shape check against the real answer (docs/evidence/phase-2/public-probes.md, probe 8, 2026-10-09,
924 symbols): the top level is ``timezone``, ``serverTime``, ``futuresType``, ``rateLimits``,
``exchangeFilters``, ``assets``, ``symbols``; every symbol has the same 25 keys; each symbol's
``filters`` list holds ``PRICE_FILTER``, ``LOT_SIZE``, ``MARKET_LOT_SIZE``, ``MAX_NUM_ORDERS``,
``MIN_NOTIONAL``, ``PERCENT_PRICE`` and (for 905 of 924) ``POSITION_RISK_CONTROL``, which this code
does not know and ignores (new filters are tolerated). Prices, quantities and multipliers are
decimal strings, ``limit`` and the precisions are integers.

What the parser decides and why:

* ``PRICE_FILTER``, ``LOT_SIZE``, ``MARKET_LOT_SIZE`` and ``MIN_NOTIONAL`` are required by
  ``InstrumentSpec``. A symbol that lacks one is not guessed at. If its status is ``TRADING`` the
  whole read fails (a TRADING symbol without rules is a change of the answer's shape, not an
  oddity of one listing); any other symbol is SKIPPED and reported in ``skipped`` so that the rest
  of the listing stays usable. A skipped symbol is simply absent from ``ExchangeInfo.spec``, which
  callers must read as "not tradable".
* ``exchangeInfo.serverTime`` is carried but must not be used as the exchange clock (BX-TIME-03).
  It is a fixed stamp: 9.3 hours behind on 2026-10-09 and 17.5 hours behind on 2026-10-10, while
  the symbols were current. It is shown as an observation and proves nothing about freshness.
* ``bookTicker`` without a symbol is an array with one object per symbol: ``symbol``, ``bidPrice``,
  ``bidQty``, ``askPrice``, ``askQty`` (decimal strings) and ``time`` (integer ms), and, in the
  answers of 2026-10-10 on both hosts, ``lastUpdateId`` (an integer, kept when present; the
  Phase 3 market parsers require it, ``parse_market_rest``). Fields the parser does not know are
  ignored. A row that cannot be parsed (not an object, a bad symbol, a missing or malformed
  number, a second row of a symbol already seen) is LEFT OUT and named in ``skipped``, never a
  crash and never a guess; the listing is cross-checked against the rows that did parse. An answer
  that is not an array, or that has no usable row, is a ``ParseFailure``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from trader.adapters.binance.models import SkippedSymbol
from trader.adapters.binance.parsing import (
    ParseContext,
    ParseFailure,
    as_array,
    as_object,
    optional,
    required,
    text_tuple,
    validated,
)
from trader_domain.exchange_models import (
    BookTicker,
    BookTickers,
    ContractType,
    ExchangeInfo,
    InstrumentSpec,
    RateLimit,
    RateLimitInterval,
    RateLimitType,
    SymbolStatus,
)

_FILTER_TYPE: Final = "filterType"
_STATUS_TRADING: Final = SymbolStatus.TRADING.value
_UNREADABLE_STATUS: Final = "UNREADABLE"
_REASON_CHARS: Final = 80
BOOK_ROW_NOTES_MAX: Final = 256
"""Skipped ``bookTicker`` rows kept by name (a bound on memory, engineering): a sample if more."""
_ROW_DUPLICATE_NOTE: Final = "bookTicker.symbol:duplicate_symbol"


@dataclass(frozen=True, slots=True)
class ParsedExchangeInfo:
    """The parsed listing and the symbols that were left out of it."""

    info: ExchangeInfo
    skipped: tuple[SkippedSymbol, ...]


@dataclass(frozen=True, slots=True)
class ParsedBookTickers:
    """The parsed rows and the notes ``name (location:reason)`` of the rows that were left out."""

    book: BookTickers
    skipped: tuple[str, ...]


def parse_server_time(raw: object) -> int:
    """``serverTime`` of ``GET /fapi/v1/time`` (BX-TIME-03) in milliseconds.

    Raises:
        ParseFailure: the answer is not ``{"serverTime": <positive integer>}``.
    """
    value = required(as_object(raw, "time"), "serverTime")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ParseFailure("serverTime", "not_a_positive_integer")
    return value


def _rate_limit(raw: object, ctx: ParseContext, index: int) -> RateLimit:
    where = f"rateLimits[{index}]"
    obj = as_object(raw, where)
    ctx.note_enum("rateLimits.rateLimitType", obj.get("rateLimitType"), RateLimitType)
    ctx.note_enum("rateLimits.interval", obj.get("interval"), RateLimitInterval)
    return validated(
        RateLimit,
        {
            "rate_limit_type": required(obj, "rateLimitType"),
            "interval": required(obj, "interval"),
            "interval_num": required(obj, "intervalNum"),
            "limit": required(obj, "limit"),
        },
        where,
    )


def parse_rate_limits(raw: object, ctx: ParseContext) -> tuple[RateLimit, ...]:
    """Read the existing exchangeInfo rate-limit rows without changing listing parsing."""
    obj = as_object(raw, "exchangeInfo")
    return tuple(
        _rate_limit(item, ctx, index)
        for index, item in enumerate(as_array(obj.get("rateLimits", []), "rateLimits"))
    )


def _filters_by_type(obj: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    found: dict[str, Mapping[str, object]] = {}
    for index, item in enumerate(as_array(required(obj, "filters"), "filters")):
        entry = as_object(item, f"filters[{index}]")
        kind = required(entry, _FILTER_TYPE)
        if not isinstance(kind, str):
            raise ParseFailure(f"filters[{index}].{_FILTER_TYPE}", "not_text")
        if kind in found:
            raise ParseFailure(f"filters.{kind}", "duplicate")
        found[kind] = entry
    return found


def _filter(filters: Mapping[str, Mapping[str, object]], kind: str) -> Mapping[str, object]:
    try:
        return filters[kind]
    except KeyError:
        raise ParseFailure(f"filters.{kind}", "missing") from None


def _optional_filter(
    filters: Mapping[str, Mapping[str, object]], kind: str, key: str
) -> object | None:
    entry = filters.get(kind)
    return None if entry is None else optional(entry, key)


def _instrument(raw: object, ctx: ParseContext) -> InstrumentSpec:
    obj = as_object(raw, "symbols[]")
    ctx.note_enum("symbols.contractType", obj.get("contractType"), ContractType)
    ctx.note_enum("symbols.status", obj.get("status"), SymbolStatus)
    filters = _filters_by_type(obj)
    price = _filter(filters, "PRICE_FILTER")
    lot = _filter(filters, "LOT_SIZE")
    market_lot = _filter(filters, "MARKET_LOT_SIZE")
    notional = _filter(filters, "MIN_NOTIONAL")
    return validated(
        InstrumentSpec,
        {
            "symbol": required(obj, "symbol"),
            "pair": optional(obj, "pair"),
            "contract_type": required(obj, "contractType"),
            "status": required(obj, "status"),
            "base_asset": required(obj, "baseAsset"),
            "quote_asset": required(obj, "quoteAsset"),
            "margin_asset": required(obj, "marginAsset"),
            "onboard_date_ms": optional(obj, "onboardDate"),
            "price_precision": required(obj, "pricePrecision"),
            "quantity_precision": required(obj, "quantityPrecision"),
            "tick_size": required(price, "tickSize"),
            "min_price": required(price, "minPrice"),
            "max_price": required(price, "maxPrice"),
            "step_size": required(lot, "stepSize"),
            "min_quantity": required(lot, "minQty"),
            "max_quantity": required(lot, "maxQty"),
            "market_step_size": required(market_lot, "stepSize"),
            "market_min_quantity": required(market_lot, "minQty"),
            "market_max_quantity": required(market_lot, "maxQty"),
            "min_notional": required(notional, "notional"),
            "max_num_orders": _optional_filter(filters, "MAX_NUM_ORDERS", "limit"),
            "percent_price_multiplier_up": _optional_filter(
                filters, "PERCENT_PRICE", "multiplierUp"
            ),
            "percent_price_multiplier_down": _optional_filter(
                filters, "PERCENT_PRICE", "multiplierDown"
            ),
            "market_take_bound": optional(obj, "marketTakeBound"),
            "trigger_protect": optional(obj, "triggerProtect"),
            "liquidation_fee": optional(obj, "liquidationFee"),
            "order_types": text_tuple(obj, "orderTypes"),
            "time_in_force_values": text_tuple(obj, "timeInForce"),
        },
        "symbol",
    )


def _readable_name_and_status(raw: object) -> tuple[str, str]:
    """Name and raw status of an entry for the skip report; placeholders if unreadable."""
    if not isinstance(raw, dict):
        return "?", _UNREADABLE_STATUS
    name = raw.get("symbol")
    status = raw.get("status")
    safe_name = (
        "".join(c if c.isprintable() else "?" for c in name) if isinstance(name, str) else "?"
    )
    safe_status = status if isinstance(status, str) else _UNREADABLE_STATUS
    return safe_name[:_REASON_CHARS], safe_status[:_REASON_CHARS]


def parse_exchange_info(raw: object, ctx: ParseContext) -> ParsedExchangeInfo:
    """``GET /fapi/v1/exchangeInfo`` into ``ExchangeInfo`` (BX-FLT-01) and the skipped symbols.

    Raises:
        ParseFailure: the answer has no ``symbols`` array, a rate limit or a TRADING symbol cannot
            be parsed, no symbol at all could be parsed, or the model refuses the whole (a
            duplicate symbol).
    """
    obj = as_object(raw, "exchangeInfo")
    limits = parse_rate_limits(obj, ctx)
    specs: list[InstrumentSpec] = []
    skipped: list[SkippedSymbol] = []
    for item in as_array(required(obj, "symbols"), "symbols"):
        try:
            specs.append(_instrument(item, ctx))
        except ParseFailure as failure:
            name, status = _readable_name_and_status(item)
            if status in {_STATUS_TRADING, _UNREADABLE_STATUS}:
                raise
            skipped.append(SkippedSymbol(name, status, str(failure)))
    if not specs:
        raise ParseFailure("symbols", "none_parsed")
    info = validated(
        ExchangeInfo,
        {
            "server_time_ms": optional(obj, "serverTime"),
            "timezone": optional(obj, "timezone"),
            "rate_limits": limits,
            "symbols": tuple(specs),
            "as_of_utc_ns": ctx.as_of_utc_ns,
        },
        "exchangeInfo",
    )
    return ParsedExchangeInfo(info=info, skipped=tuple(skipped))


def _book_row(raw: object, index: int) -> BookTicker:
    obj = as_object(raw, f"bookTicker[{index}]")
    return validated(
        BookTicker,
        {
            "symbol": required(obj, "symbol"),
            "bid_price": required(obj, "bidPrice"),
            "bid_quantity": required(obj, "bidQty"),
            "ask_price": required(obj, "askPrice"),
            "ask_quantity": required(obj, "askQty"),
            "time_ms": required(obj, "time"),
            "last_update_id": optional(obj, "lastUpdateId"),
        },
        "bookTicker",
    )


def _row_name(raw: object, index: int) -> str:
    """The symbol of a row for a note if it is readable text, else ``row N``; printable, short."""
    name = raw.get("symbol") if isinstance(raw, dict) else None
    if not isinstance(name, str) or not name:
        return f"row {index}"
    return "".join(c if c.isprintable() else "?" for c in name)[:_REASON_CHARS]


def _read_row(raw: object, index: int, seen: set[str]) -> BookTicker | str:
    """The parsed row, or the reason (a location and a short reason) it is left out."""
    try:
        row = _book_row(raw, index)
    except ParseFailure as failure:
        return str(failure)
    return _ROW_DUPLICATE_NOTE if row.symbol in seen else row


def parse_book_tickers(raw: object, as_of_utc_ns: int) -> ParsedBookTickers:
    """``GET /fapi/v1/ticker/bookTicker`` without a symbol into ``BookTickers`` (BX section 4.2).

    Raises:
        ParseFailure: the answer is not an array, or no row of it could be parsed (an empty answer
            included: a running exchange always has a book, so nothing here is "no rows").
    """
    rows: list[BookTicker] = []
    seen: set[str] = set()
    skipped: list[str] = []
    for index, item in enumerate(as_array(raw, "bookTicker")):
        outcome = _read_row(item, index, seen)
        if isinstance(outcome, str):
            if len(skipped) < BOOK_ROW_NOTES_MAX:
                skipped.append(f"{_row_name(item, index)} ({outcome})")
            continue
        seen.add(outcome.symbol)
        rows.append(outcome)
    if not rows:
        raise ParseFailure("bookTicker", "none_parsed")
    book = validated(BookTickers, {"rows": tuple(rows), "as_of_utc_ns": as_of_utc_ns}, "bookTicker")
    return ParsedBookTickers(book=book, skipped=tuple(skipped))
