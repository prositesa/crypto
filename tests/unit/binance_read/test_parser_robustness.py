"""Whatever the exchange (or a proxy, or a bug) sends, a parser either returns a model or raises
``ParseFailure``. No other exception type may escape a parser: the adapter turns ``ParseFailure``
into a classified ``ExchangeReadError``, and anything else would be an unclassified crash on the
read path.

Two generators: arbitrary JSON values, and VALID synthetic bodies with one value replaced by an
arbitrary JSON value (the realistic failure: the right shape with one wrong field). Floats appear
as ``Decimal`` the way ``decode_json`` produces them, and also as Python floats, which no decoder
here would produce but a caller could pass.
"""

import copy
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.binance_read import fixtures
from trader.adapters.binance.parse_account import (
    parse_account,
    parse_account_config,
    parse_api_restrictions,
    parse_api_trading_status,
    parse_balances,
    parse_commission_rate,
    parse_multi_assets_mode,
    parse_position_mode,
    parse_positions,
    parse_symbol_configs,
)
from trader.adapters.binance.parse_market import (
    parse_book_tickers,
    parse_exchange_info,
    parse_server_time,
)
from trader.adapters.binance.parse_orders import parse_algo_orders, parse_orders
from trader.adapters.binance.parsing import JsonError, ParseContext, ParseFailure, decode_json

AS_OF = 1_791_504_000_000_000_000

JSON_SCALARS = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(10**20), max_value=10**20),
    st.floats(allow_nan=True, allow_infinity=True),
    st.decimals(allow_nan=False, allow_infinity=False),
    st.text(max_size=30),
)
JSON_VALUES = st.recursive(
    JSON_SCALARS,
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(max_size=12), children, max_size=4),
    ),
    max_leaves=12,
)

Parser = Callable[[Any], object]


def ctx() -> ParseContext:
    """A fresh parse context."""
    return ParseContext(as_of_utc_ns=AS_OF)


PARSERS: dict[str, Parser] = {
    "server_time": parse_server_time,
    "exchange_info": lambda raw: parse_exchange_info(raw, ctx()),
    "book_tickers": lambda raw: parse_book_tickers(raw, AS_OF),
    "balances": parse_balances,
    "account": lambda raw: parse_account(raw, ctx()),
    "positions": lambda raw: parse_positions(raw, ctx()),
    "orders": lambda raw: parse_orders(raw, ctx()),
    "algo_orders": lambda raw: parse_algo_orders(raw, ctx()),
    "account_config": parse_account_config,
    "symbol_configs": lambda raw: parse_symbol_configs(raw, ctx()),
    "position_mode": parse_position_mode,
    "multi_assets_mode": parse_multi_assets_mode,
    "commission_rate": parse_commission_rate,
    "api_restrictions": parse_api_restrictions,
    "api_trading_status": lambda raw: parse_api_trading_status(raw, ctx()),
}

VALID_BODIES: dict[str, Any] = {
    "exchange_info": fixtures.exchange_info_body(),
    "book_tickers": fixtures.book_ticker_body(),
    "balances": fixtures.balance_rows(),
    "account": fixtures.account_body(),
    "positions": [fixtures.position_row(), fixtures.flat_position_row()],
    "orders": [fixtures.order_row()],
    "algo_orders": [fixtures.algo_row()],
    "account_config": fixtures.account_config_body(),
    "symbol_configs": [fixtures.symbol_config_row()],
    "position_mode": {"dualSidePosition": False},
    "multi_assets_mode": {"multiAssetsMargin": False},
    "commission_rate": fixtures.commission_body(),
    "api_restrictions": fixtures.restrictions_body(),
    "api_trading_status": decode_json(
        fixtures.encode(
            fixtures.trading_status_body(
                {
                    "ABCUSDT": [
                        fixtures.trading_indicator(
                            "UFR", isLocked=True, plannedRecoverTime=fixtures.SYNTHETIC_TIME_MS
                        )
                    ],
                    "ACCOUNT": [fixtures.trading_indicator("TMV", value=10, triggerValue=1)],
                }
            )
        )
    ),
}


def run(parser: Parser, raw: object) -> None:
    """Call the parser; only ``ParseFailure`` may escape."""
    try:
        parser(raw)
    except ParseFailure:
        return


@pytest.mark.parametrize("name", sorted(PARSERS))
@settings(max_examples=150)
@given(raw=JSON_VALUES)
def test_arbitrary_json_never_escapes_a_parser_as_another_exception(name: str, raw: Any) -> None:
    run(PARSERS[name], raw)


def paths(value: Any, prefix: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    """Every path (keys and indexes) to a leaf of a JSON-like value."""
    if isinstance(value, dict):
        return [p for key, item in value.items() for p in paths(item, (*prefix, key))]
    if isinstance(value, list):
        return [p for index, item in enumerate(value) for p in paths(item, (*prefix, index))]
    return [prefix]


def replaced(body: Any, path: tuple[Any, ...], new: Any) -> Any:
    """A deep copy of ``body`` with the leaf at ``path`` replaced by ``new``."""
    result = copy.deepcopy(body)
    node = result
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = new
    return result


@pytest.mark.parametrize("name", sorted(VALID_BODIES))
@settings(max_examples=120)
@given(data=st.data())
def test_a_valid_body_with_one_wrong_value_is_a_model_or_a_parse_failure(
    name: str, data: st.DataObject
) -> None:
    body = VALID_BODIES[name]
    path = data.draw(st.sampled_from(paths(body)))
    new = data.draw(JSON_VALUES)
    run(PARSERS[name], replaced(body, path, new))


@pytest.mark.parametrize("name", sorted(VALID_BODIES))
def test_the_unmodified_valid_bodies_do_parse(name: str) -> None:
    PARSERS[name](copy.deepcopy(VALID_BODIES[name]))


@pytest.mark.parametrize("name", sorted(VALID_BODIES))
@settings(max_examples=60)
@given(data=st.data())
def test_a_valid_body_with_one_leaf_removed_is_a_model_or_a_parse_failure(
    name: str, data: st.DataObject
) -> None:
    body = VALID_BODIES[name]
    path = data.draw(st.sampled_from(paths(body)))
    result = copy.deepcopy(body)
    node = result
    for step in path[:-1]:
        node = node[step]
    if isinstance(node, dict):
        del node[path[-1]]
    run(PARSERS[name], result)


def test_a_decimal_leaf_in_place_of_text_is_accepted_but_a_float_is_not() -> None:
    row = fixtures.balance_row(balance=Decimal("12.5"))
    assert parse_balances([row])[0].wallet_balance == Decimal("12.5")
    with pytest.raises(ParseFailure):
        parse_balances([fixtures.balance_row(balance=12.5)])


# --- the decoder itself (SAFE-02) ----------------------------------------------------------------

# A JSON number that ``Decimal`` cannot represent raises ``decimal.InvalidOperation`` (an
# ArithmeticError, not a ValueError); digits beyond CPython's int limit raise ValueError.
UNREPRESENTABLE_NUMBERS = [
    "1e9999999999999999999999",
    "-1E9999999999999999999999",
    "1e-9999999999999999999999",
    "0.1e99999999999999999999999999",
]
BODY_SHAPES = ['{{"a": {n}}}', "[{n}]", '{{"a": [{{"b": {n}}}]}}', '{{"code": -1003, "msg": {n}}}']


@pytest.mark.parametrize("number", UNREPRESENTABLE_NUMBERS)
@pytest.mark.parametrize("shape", BODY_SHAPES)
def test_a_number_that_decimal_cannot_hold_is_a_json_error_not_an_arithmetic_error(
    number: str, shape: str
) -> None:
    with pytest.raises(JsonError):
        decode_json(shape.format(n=number).encode("utf-8"))


@pytest.mark.parametrize(
    "body",
    [
        b'{"a": ' + b"9" * 5_000 + b"}",  # an integer beyond the int conversion limit
        b'{"a": NaN}',
        b'{"a": Infinity}',
        bytes([0xFF, 0xFE]),
        b'{"a": ' + b"[" * 100_000,  # nested far too deeply
    ],
    ids=["huge-int", "nan", "infinity", "not-utf8", "too-deep"],
)
def test_every_unacceptable_body_is_a_json_error(body: bytes) -> None:
    with pytest.raises(JsonError):
        decode_json(body)


@settings(max_examples=200)
@given(body=st.binary(max_size=60))
def test_decode_json_raises_nothing_but_json_error(body: bytes) -> None:
    try:
        decode_json(body)
    except JsonError:
        return


def test_an_ordinary_fraction_is_still_a_decimal() -> None:
    assert decode_json(b'{"a": 1.50}') == {"a": Decimal("1.50")}
