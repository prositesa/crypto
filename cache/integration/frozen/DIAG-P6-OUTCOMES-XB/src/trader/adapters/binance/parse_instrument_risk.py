"""The parser of the instrument filters the risk engine reads, both hosts (Phase 4): pure, strict.

"Which limits does the exchange set on this contract, on either host, and which rows could not be
read?" ``parse_instrument_risk`` takes the ``exchangeInfo`` answer of ``fapi`` or ``dapi`` (the
JSON the read pipeline decoded) and returns ``trader_domain.risk_inputs.InstrumentRiskListing``:
one ``InstrumentRiskSpec`` per readable row, the names of the rows it skipped, and how many. It
sends nothing, reads no clock and knows no weight: ``BinanceMarketClient.fetch_instrument_risk``
does that with the existing ``exchangeInfo`` row of each host.

Owner document: research/binance.md BX-FLT-01 to BX-FLT-04 (``exchangeInfo``: filters, status),
BX-ENV-07 (non-ASCII symbols), BX-DC-18 (tolerate new fields; an unknown value is UNKNOWN); the
Phase 4 plan of 2026-10-15 (task R3, decisions D-11 and D-12).
Filled in: Phase 4 (AR-P-04), task R3. The Phase 2 parser (``parse_market.parse_exchange_info``,
USD-M only) and the Phase 3 parser (``parse_market_rest.parse_listing``) are unchanged.

Wire facts (LIVE 2026-10-15, both hosts, trimmed rows in ``tests/unit/adapters/binance/data``):

* A row has ``PRICE_FILTER``, ``LOT_SIZE``, ``MARKET_LOT_SIZE`` and ``PERCENT_PRICE``. A USD-M row
  also has ``MIN_NOTIONAL`` (required here); a COIN-M row has none and has ``contractSize``, a JSON
  integer (100 for BTC, 10 for the others), required on COIN-M and never defaulted. A USD-M row
  states its status in ``status``, a COIN-M row in ``contractStatus``.
* ``POSITION_RISK_CONTROL`` (``positionControlSide`` NONE on all 905 USD-M rows that send it; 22
  TRADING USD-M rows and every COIN-M row send no such filter): kept as text, None when absent.
* ``maintMarginPercent`` and ``requiredMarginPercent`` (2.5 and 5.0 on every row) are to be ignored
  (DOC): this module never reads them, and the model has no field for them.
* Every price, quantity and rate is a decimal STRING read with the strict form
  ``[0-9]+(.[0-9]+)?``; every time is a JSON integer. ``underlyingSubType`` is an array of labels.
  A tick, a step or a maximum quantity of zero is refused (a zero step cannot be rounded to).

A row that cannot be read is skipped and NAMED (``skipped_symbols``), never guessed at; a row
without a readable symbol, a repeated symbol, or an answer with no readable row fails the whole
answer. The family comes from ``contract_family.classify_contract`` (the exchange's words, never
the symbol's look); an unmapped combination is UNKNOWN and the engine refuses entries on it.
"""

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

from pydantic import ValidationError

from trader.adapters.binance.parse_market_rest import Parsed
from trader.adapters.binance.parsing import ParseFailure, as_array, as_object, optional, required
from trader_domain.contract_family import (
    ContractVenue,
    classify_contract,
    parse_underlying_kind,
)
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, ID_MAX_LENGTH
from trader_domain.market_models import MAX_INT64, MAX_SAMPLES, safe_sample
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec
from trader_domain.venues import quantity_unit_of, require_binance_segment

MAX_DECIMAL_CHARS: Final = 64
"""Engineering bound, no document id: characters of one number text (as the Phase 3 parsers)."""
_PLAIN_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_FILTER_TYPE: Final = "filterType"
_STATUS_KEYS: Final = {ContractVenue.USD_M: "status", ContractVenue.COIN_M: "contractStatus"}
_OTHER_STATUS_KEYS: Final = {ContractVenue.USD_M: "contractStatus", ContractVenue.COIN_M: "status"}


# ---------------------------------------------------------------------------------------------
# Strict field readers
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, where: str) -> Decimal:
    """A finite non-negative Decimal from the strict text form; the failure names the field."""
    if type(value) is not str or not value or len(value) > MAX_DECIMAL_CHARS:
        raise ParseFailure(where, "not_a_number_text")
    if _PLAIN_NUMBER.fullmatch(value) is None:
        raise ParseFailure(where, "not_a_number_text")
    number = Decimal(value)
    if len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS or abs(number.adjusted()) > (
        DECIMAL_MAX_EXPONENT
    ):
        raise ParseFailure(where, "out_of_range")
    return number


def _field(obj: Mapping[str, object], key: str, where: str) -> object:
    """``obj[key]``; a missing key fails with the location of the row (``where.key``)."""
    if key not in obj:
        raise ParseFailure(f"{where}.{key}", "missing")
    return obj[key]


def _optional_decimal(obj: Mapping[str, object], key: str, where: str) -> Decimal | None:
    value = optional(obj, key)
    return None if value is None else _decimal(value, f"{where}.{key}")


def _integer(value: object, where: str) -> int:
    """A JSON integer from 0 to the int64 maximum (a bool, a float and a text are refused)."""
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ParseFailure(where, "not_an_integer_in_range")
    return value


def _optional_integer(obj: Mapping[str, object], key: str, where: str) -> int | None:
    value = obj.get(key)
    return None if value is None else _integer(value, f"{where}.{key}")


def _text(value: object, where: str) -> str:
    if type(value) is not str or not value:
        raise ParseFailure(where, "not_text")
    return value


def _labels(obj: Mapping[str, object], key: str, where: str) -> tuple[str, ...] | None:
    """The array of text ``obj[key]``; None when the key is missing or null."""
    value = obj.get(key)
    if value is None:
        return None
    items = as_array(value, f"{where}.{key}")
    return tuple(_text(item, f"{where}.{key}[{index}]") for index, item in enumerate(items))


# ---------------------------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------------------------


def _filters_by_type(obj: Mapping[str, object], where: str) -> dict[str, Mapping[str, object]]:
    found: dict[str, Mapping[str, object]] = {}
    for index, item in enumerate(as_array(_field(obj, "filters", where), f"{where}.filters")):
        entry = as_object(item, f"{where}.filters[{index}]")
        kind = _field(entry, _FILTER_TYPE, f"{where}.filters[{index}]")
        if type(kind) is not str:
            raise ParseFailure(f"{where}.filters[{index}].{_FILTER_TYPE}", "not_text")
        if kind in found:
            raise ParseFailure(f"{where}.filters.{kind}", "duplicate")
        found[kind] = entry
    return found


def _filter(
    filters: Mapping[str, Mapping[str, object]], kind: str, where: str
) -> Mapping[str, object]:
    entry = filters.get(kind)
    if entry is None:
        raise ParseFailure(f"{where}.filters.{kind}", "missing")
    return entry


def _filter_decimal(
    filters: Mapping[str, Mapping[str, object]], kind: str, key: str, where: str
) -> Decimal:
    entry = _filter(filters, kind, where)
    return _decimal(_field(entry, key, f"{where}.filters.{kind}"), f"{where}.filters.{kind}.{key}")


def _status_text(venue: ContractVenue, obj: Mapping[str, object], where: str) -> str:
    """``status`` on ``fapi`` and ``contractStatus`` on ``dapi``; the other key is a fallback."""
    require_binance_segment(venue)
    primary = optional(obj, _STATUS_KEYS[venue])
    value = primary if primary is not None else _field(obj, _OTHER_STATUS_KEYS[venue], where)
    return _text(value, f"{where}.status")


def _control_side(filters: Mapping[str, Mapping[str, object]], where: str) -> str | None:
    entry = filters.get("POSITION_RISK_CONTROL")
    if entry is None:
        return None
    return _text(
        _field(entry, "positionControlSide", f"{where}.filters.POSITION_RISK_CONTROL"),
        f"{where}.filters.POSITION_RISK_CONTROL.positionControlSide",
    )


# ---------------------------------------------------------------------------------------------
# One row
# ---------------------------------------------------------------------------------------------


def _spec(venue: ContractVenue, raw: object, index: int, as_of_utc_ns: int) -> InstrumentRiskSpec:
    require_binance_segment(venue)  # a Bybit or OKX segment is never read as a COIN-M row
    where = f"symbols[{index}]"
    obj = as_object(raw, where)
    filters = _filters_by_type(obj, where)
    coin_m = venue is ContractVenue.COIN_M
    symbol = _text(_field(obj, "symbol", where), f"{where}.symbol")
    pair = optional(obj, "pair")
    contract_type = _text(_field(obj, "contractType", where), f"{where}.contractType")
    underlying = _text(_field(obj, "underlyingType", where), f"{where}.underlyingType")
    fields: dict[str, object] = {
        "symbol": symbol,
        "venue": venue,
        "quantity_unit": quantity_unit_of(venue),
        "family": classify_contract(
            venue,
            contract_type,
            underlying,
            symbol,
            pair if isinstance(pair, str) else None,
        ),
        "base_asset": _field(obj, "baseAsset", where),
        "quote_asset": _field(obj, "quoteAsset", where),
        "margin_asset": _field(obj, "marginAsset", where),
        "contract_size": (
            Decimal(_integer(_field(obj, "contractSize", where), f"{where}.contractSize"))
            if coin_m
            else None
        ),
        "contract_value": None,
        "tick": _filter_decimal(filters, "PRICE_FILTER", "tickSize", where),
        "step": _filter_decimal(filters, "LOT_SIZE", "stepSize", where),
        "min_qty": _filter_decimal(filters, "LOT_SIZE", "minQty", where),
        "max_qty": _filter_decimal(filters, "LOT_SIZE", "maxQty", where),
        "market_step": _filter_decimal(filters, "MARKET_LOT_SIZE", "stepSize", where),
        "market_min_qty": _filter_decimal(filters, "MARKET_LOT_SIZE", "minQty", where),
        "market_max_qty": _filter_decimal(filters, "MARKET_LOT_SIZE", "maxQty", where),
        "min_notional": (
            None if coin_m else _filter_decimal(filters, "MIN_NOTIONAL", "notional", where)
        ),
        "percent_price_up": _filter_decimal(filters, "PERCENT_PRICE", "multiplierUp", where),
        "percent_price_down": _filter_decimal(filters, "PERCENT_PRICE", "multiplierDown", where),
        "market_take_bound": _optional_decimal(obj, "marketTakeBound", where),
        "trigger_protect": _optional_decimal(obj, "triggerProtect", where),
        "liquidation_fee": _optional_decimal(obj, "liquidationFee", where),
        "underlying_type": parse_underlying_kind(underlying),
        "underlying_sub_types": _labels(obj, "underlyingSubType", where),
        "delivery_ms": _optional_integer(obj, "deliveryDate", where),
        "onboard_ms": _optional_integer(obj, "onboardDate", where),
        "position_control_side": _control_side(filters, where),
        "status_raw": _status_text(venue, obj, where),
        "as_of_utc_ns": as_of_utc_ns,
    }
    try:
        return InstrumentRiskSpec.model_validate(fields)
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False, include_context=False)[0]
        location = ".".join(str(part) for part in first["loc"]) or "spec"
        raise ParseFailure(f"{where}.{location}", str(first["type"])) from None


def _readable_symbol(raw: object) -> str | None:
    """The symbol text of a listing entry if it can be kept by name, else None."""
    name = raw.get("symbol") if isinstance(raw, dict) else None
    if type(name) is str and 0 < len(name) <= ID_MAX_LENGTH and name.isprintable():
        return name
    return None


def parse_instrument_risk(
    venue: ContractVenue, body: object, as_of_utc_ns: int
) -> Parsed[InstrumentRiskListing]:
    """``exchangeInfo`` of one host as the instrument filters of the risk engine (decision D-12).

    ``as_of_utc_ns`` is the caller's reading of the clock after the answer arrived (the body's
    ``serverTime`` is a frozen stamp and is never used). A row that cannot be read is skipped,
    named in ``skipped_symbols`` and counted in ``Parsed.rejected`` with at most three samples.

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        ParseFailure: the answer has no ``symbols`` array, an entry has no readable symbol, a
            symbol repeats, or no row could be read.
    """
    require_binance_segment(venue)
    obj = as_object(body, "exchangeInfo")
    specs: list[InstrumentRiskSpec] = []
    skipped: list[str] = []
    seen: set[str] = set()
    rejected = 0
    samples: list[str] = []
    for index, raw in enumerate(as_array(required(obj, "symbols"), "symbols")):
        name = _readable_symbol(raw)
        if name is None:
            raise ParseFailure(f"symbols[{index}].symbol", "no_readable_symbol")
        if name in seen:
            raise ParseFailure(f"symbols[{index}].symbol", "duplicate_symbol")
        seen.add(name)
        try:
            specs.append(_spec(venue, raw, index, as_of_utc_ns))
        except ParseFailure as failure:
            skipped.append(name)
            rejected += 1
            if len(samples) < MAX_SAMPLES:
                samples.append(safe_sample(f"{name} ({failure.location}:{failure.reason})"))
    if not specs:
        raise ParseFailure("symbols", "none_parsed")
    try:
        listing = InstrumentRiskListing(
            venue=venue,
            specs=tuple(specs),
            skipped_symbols=tuple(skipped),
            as_of_utc_ns=as_of_utc_ns,
        )
    except ValidationError:
        raise ParseFailure("listing", "invalid_listing") from None
    return Parsed(listing, rejected, tuple(samples))
