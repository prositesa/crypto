"""Parsers of the public answers: ``/fapi/v1/time`` and ``/fapi/v1/exchangeInfo``.

The CAPTURED fixtures are real answers to the permitted unauthenticated probes
(docs/evidence/phase-2/public-probes.md); everything else is SYNTHETIC and derived from the fields
of research/binance.md BX-FLT-01 to BX-FLT-04, BX-RL-01 and BX-ENV-07/08.
"""

import copy
import json
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.binance_read import fixtures
from trader.adapters.binance.parse_market import parse_exchange_info, parse_server_time
from trader.adapters.binance.parsing import (
    JsonError,
    ParseContext,
    ParseFailure,
    decode_json,
)
from trader_domain.exchange_models import (
    ContractType,
    RateLimitInterval,
    RateLimitType,
    SymbolStatus,
)

AS_OF = 1_791_504_000_000_000_000


def ctx() -> ParseContext:
    """A fresh parse context."""
    return ParseContext(as_of_utc_ns=AS_OF)


# --- decode_json --------------------------------------------------------------------------------


def test_numbers_with_a_fraction_decode_to_decimal_never_float() -> None:
    value = decode_json(b'{"a": 0.1, "b": 12, "c": "0.10", "d": [1.50]}')
    assert isinstance(value, dict)
    assert value["a"] == Decimal("0.1")
    assert type(value["a"]) is Decimal
    assert type(value["b"]) is int
    assert value["c"] == "0.10"
    assert type(value["d"][0]) is Decimal
    assert str(value["d"][0]) == "1.50"  # the trailing zero of the text survives


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{",
        b"NaN",
        b'{"a": NaN}',
        b'{"a": Infinity}',
        b'{"a": -Infinity}',
        b"\xff\xfe",
        b"[1,]",
    ],
)
def test_a_body_that_is_not_acceptable_json_is_refused(body: bytes) -> None:
    with pytest.raises(JsonError):
        decode_json(body)


def test_a_deeply_nested_body_is_refused_not_a_crash() -> None:
    with pytest.raises(JsonError):
        decode_json(b"[" * 100_000 + b"]" * 100_000)


def test_json_error_holds_no_part_of_the_body() -> None:
    with pytest.raises(JsonError) as raised:
        decode_json(b'{"secret-looking": CANARY-5521')
    assert "CANARY" not in str(raised.value)


# --- server time --------------------------------------------------------------------------------


def test_the_captured_time_answer_parses() -> None:
    assert parse_server_time(decode_json(fixtures.CAPTURED_TIME_BODY)) == 1791563702511


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"serverTime": 0},
        {"serverTime": -5},
        {"serverTime": True},
        {"serverTime": "1791563702511"},
        {"serverTime": Decimal("1.5")},
        {"time": 1},
        [],
        "1",
        None,
        {"serverTime": None},
    ],
)
def test_a_time_answer_that_is_not_a_positive_integer_is_refused(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_server_time(raw)


@given(st.integers(min_value=1, max_value=10**15))
def test_any_positive_integer_time_round_trips(value: int) -> None:
    assert parse_server_time({"serverTime": value}) == value


# --- exchangeInfo: the real shape ---------------------------------------------------------------


def test_the_captured_exchange_info_parses_completely() -> None:
    context = ctx()
    parsed = parse_exchange_info(fixtures.captured_exchange_info(), context)
    info = parsed.info
    assert [spec.symbol for spec in info.symbols] == [
        "BTCUSDT",
        "XAUUSDT",
        "OMGUSDT",
        "GAIBUSDT",
        "BTCUSDT_261225",
    ]
    assert parsed.skipped == ()
    assert context.unknown == []  # every enumeration value of the real answer is known
    assert info.timezone == "UTC"
    assert info.server_time_ms == 1791530164011
    btc = info.spec("BTCUSDT")
    assert btc is not None
    assert btc.contract_type is ContractType.PERPETUAL
    assert btc.status is SymbolStatus.TRADING
    assert btc.is_trading
    assert (btc.tick_size, btc.min_price, btc.max_price) == (
        Decimal("0.10"),
        Decimal("556.80"),
        Decimal(4529764),
    )
    assert (btc.step_size, btc.min_quantity, btc.max_quantity) == (
        Decimal("0.001"),
        Decimal("0.001"),
        Decimal(1000),
    )
    assert btc.market_max_quantity == Decimal(120)
    assert btc.min_notional == Decimal(50)
    assert btc.max_num_orders == 200
    assert btc.percent_price_multiplier_up == Decimal("1.0500")
    assert btc.market_take_bound == Decimal("0.05")
    assert btc.trigger_protect == Decimal("0.0500")
    assert btc.price_precision == 2
    assert btc.order_types[0] == "LIMIT"
    assert "TRAILING_STOP_MARKET" in btc.order_types


def test_the_rate_limits_of_the_real_answer_are_read() -> None:
    info = parse_exchange_info(fixtures.captured_exchange_info(), ctx()).info
    limits = {(r.rate_limit_type, r.interval, r.interval_num): r.limit for r in info.rate_limits}
    assert limits == {
        (RateLimitType.REQUEST_WEIGHT, RateLimitInterval.MINUTE, 1): 2400,
        (RateLimitType.ORDERS, RateLimitInterval.MINUTE, 1): 1200,
        (RateLimitType.ORDERS, RateLimitInterval.SECOND, 10): 300,
    }


def test_status_and_contract_type_are_read_as_given_and_never_rewritten() -> None:
    info = parse_exchange_info(fixtures.captured_exchange_info(), ctx()).info
    by_symbol = {spec.symbol: spec for spec in info.symbols}
    assert by_symbol["OMGUSDT"].status is SymbolStatus.SETTLING
    assert not by_symbol["OMGUSDT"].is_trading
    assert by_symbol["GAIBUSDT"].status is SymbolStatus.PENDING_TRADING
    assert by_symbol["XAUUSDT"].contract_type is ContractType.TRADIFI_PERPETUAL
    assert by_symbol["BTCUSDT_261225"].contract_type is ContractType.CURRENT_QUARTER


# --- exchangeInfo: rules ------------------------------------------------------------------------


def test_a_floating_point_number_in_a_python_object_is_refused() -> None:
    body = fixtures.exchange_info_body()
    body["symbols"][0]["filters"][0]["tickSize"] = 0.1
    with pytest.raises(ParseFailure):
        parse_exchange_info(body, ctx())


def test_a_json_decimal_number_is_accepted_exactly() -> None:
    body = json.dumps(fixtures.exchange_info_body()).replace(
        '"tickSize": "0.10"', '"tickSize": 0.10'
    )
    parsed = parse_exchange_info(decode_json(body.encode()), ctx())
    spec = parsed.info.spec("ABCUSDT")
    assert spec is not None
    assert spec.tick_size == Decimal("0.10")


@given(st.decimals(min_value=Decimal("0.00000001"), max_value=Decimal(10**9), places=8))
def test_any_decimal_text_filter_value_survives_exactly(value: Decimal) -> None:
    text = format(value, "f")
    entry = fixtures.symbol_entry("ABCUSDT")
    entry["filters"][0]["tickSize"] = text
    info = parse_exchange_info(fixtures.exchange_info_body(entry), ctx()).info
    spec = info.spec("ABCUSDT")
    assert spec is not None
    assert spec.tick_size == Decimal(text)


@pytest.mark.parametrize("missing", ["PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "MIN_NOTIONAL"])
def test_a_trading_symbol_without_a_required_filter_fails_the_whole_read(missing: str) -> None:
    broken = fixtures.without_filter(fixtures.symbol_entry("BADUSDT"), missing)
    with pytest.raises(ParseFailure):
        parse_exchange_info(
            fixtures.exchange_info_body(fixtures.symbol_entry("ABCUSDT"), broken), ctx()
        )


def test_a_non_trading_symbol_without_a_filter_is_skipped_and_reported() -> None:
    broken = fixtures.without_filter(
        fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
    )
    parsed = parse_exchange_info(
        fixtures.exchange_info_body(fixtures.symbol_entry("ABCUSDT"), broken), ctx()
    )
    assert [spec.symbol for spec in parsed.info.symbols] == ["ABCUSDT"]
    assert parsed.info.spec("OLDUSDT") is None  # absent: callers read it as "not tradable"
    (skipped,) = parsed.skipped
    assert (skipped.symbol, skipped.status) == ("OLDUSDT", "SETTLING")
    assert "MIN_NOTIONAL" in skipped.reason


def test_an_entry_that_is_not_an_object_fails_the_read() -> None:
    body = fixtures.exchange_info_body(fixtures.symbol_entry("ABCUSDT"))
    body["symbols"].append("junk")
    with pytest.raises(ParseFailure):
        parse_exchange_info(body, ctx())


def test_no_parseable_symbol_at_all_fails_the_read() -> None:
    broken = fixtures.without_filter(
        fixtures.symbol_entry("OLDUSDT", status="SETTLING"), "MIN_NOTIONAL"
    )
    with pytest.raises(ParseFailure):
        parse_exchange_info(fixtures.exchange_info_body(broken), ctx())


def test_a_duplicate_symbol_fails_the_read() -> None:
    entry = fixtures.symbol_entry("ABCUSDT")
    with pytest.raises(ParseFailure):
        parse_exchange_info(fixtures.exchange_info_body(entry, copy.deepcopy(entry)), ctx())


def test_a_duplicate_filter_type_fails_the_symbol() -> None:
    entry = fixtures.symbol_entry("ABCUSDT")
    entry["filters"].append(copy.deepcopy(entry["filters"][0]))
    with pytest.raises(ParseFailure):
        parse_exchange_info(fixtures.exchange_info_body(entry), ctx())


@pytest.mark.parametrize("key", ["symbols"])
def test_a_missing_symbols_array_fails_the_read(key: str) -> None:
    body = fixtures.exchange_info_body()
    del body[key]
    with pytest.raises(ParseFailure):
        parse_exchange_info(body, ctx())


@pytest.mark.parametrize("raw", [[], "x", None, 5])
def test_an_exchange_info_that_is_not_an_object_fails(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_exchange_info(raw, ctx())


def test_unknown_enumeration_values_become_unknown_and_are_reported_not_coerced() -> None:
    entry = fixtures.symbol_entry("ABCUSDT", status="HALF_OPEN", contractType="PERPETUAL_V2")
    body = fixtures.exchange_info_body(entry)
    body["rateLimits"].append(
        {"rateLimitType": "RAW_REQUESTS", "interval": "FORTNIGHT", "intervalNum": 1, "limit": 5}
    )
    context = ctx()
    info = parse_exchange_info(body, context).info
    spec = info.spec("ABCUSDT")
    assert spec is not None
    assert spec.status is SymbolStatus.UNKNOWN
    assert not spec.is_trading  # UNKNOWN is never tradable
    assert spec.contract_type is ContractType.UNKNOWN
    reported = {(item.field, item.value) for item in context.unknown}
    assert reported == {
        ("symbols.status", "HALF_OPEN"),
        ("symbols.contractType", "PERPETUAL_V2"),
        ("rateLimits.rateLimitType", "RAW_REQUESTS"),
        ("rateLimits.interval", "FORTNIGHT"),
    }


def test_new_fields_and_new_filters_are_tolerated() -> None:
    entry = fixtures.symbol_entry("ABCUSDT", brandNewField={"x": 1})
    entry["filters"].append({"filterType": "SOMETHING_NEW", "limit": 9})
    body = fixtures.exchange_info_body(entry, brandNewTopLevel=[1, 2, 3])
    assert parse_exchange_info(body, ctx()).info.spec("ABCUSDT") is not None


def test_a_non_ascii_symbol_is_kept_as_it_is() -> None:
    """BX-ENV-07: symbols may contain non-ASCII characters (exchangeInfo since 2025-10-09)."""
    entry = fixtures.symbol_entry("测试USDT", baseAsset="测试")
    info = parse_exchange_info(fixtures.exchange_info_body(entry), ctx()).info
    assert info.spec("测试USDT") is not None


@pytest.mark.parametrize("symbol", ["abcusdt", "ABC USDT", "AB\nUSDT", ""])
def test_a_malformed_symbol_of_a_trading_entry_fails_the_read(symbol: str) -> None:
    entry = fixtures.symbol_entry("ABCUSDT")
    entry["symbol"] = symbol
    with pytest.raises(ParseFailure):
        parse_exchange_info(fixtures.exchange_info_body(entry), ctx())


def test_a_parse_failure_names_a_place_never_a_value() -> None:
    entry = fixtures.symbol_entry("ABCUSDT")
    entry["filters"][0]["tickSize"] = "CANARY-SECRET-9913"
    with pytest.raises(ParseFailure) as raised:
        parse_exchange_info(fixtures.exchange_info_body(entry), ctx())
    assert "CANARY" not in str(raised.value)
    assert "CANARY" not in raised.value.location
    assert "CANARY" not in raised.value.reason


def test_the_server_time_of_the_listing_is_carried_but_not_the_clock() -> None:
    """BX-TIME-03: the ``serverTime`` inside exchangeInfo is ignorable; it is data, not a clock."""
    info = parse_exchange_info(fixtures.exchange_info_body(serverTime=1_000), ctx()).info
    assert info.server_time_ms == 1_000
