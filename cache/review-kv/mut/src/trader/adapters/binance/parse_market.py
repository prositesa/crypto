"""Parsers for the public market answers: server time and ``exchangeInfo``.

Owner document: research/binance.md BX-TIME-03 (``serverTime``), BX-FLT-01 to BX-FLT-04 (symbol
fields and filters), BX-ENV-07, BX-ENV-08 (non-ASCII symbols, contract types), BX-RL-01 (rate
limits), BX-DC-16, BX-DC-18.
Filled in: Phase 2 (AR-P-02).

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
  On 2026-10-09 it was about nine hours old.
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


@dataclass(frozen=True, slots=True)
class ParsedExchangeInfo:
    """The parsed listing and the symbols that were left out of it."""

    info: ExchangeInfo
    skipped: tuple[SkippedSymbol, ...]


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
    limits = tuple(
        _rate_limit(item, ctx, index)
        for index, item in enumerate(as_array(obj.get("rateLimits", []), "rateLimits"))
    )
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
