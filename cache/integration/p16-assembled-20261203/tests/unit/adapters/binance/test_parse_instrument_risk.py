"""The instrument filters of both hosts as the risk engine reads them (Phase 4 plan, task R3).

The bodies in ``data`` are CAPTURED ``exchangeInfo`` answers of 2026-10-15 (see its README),
trimmed to the rows the plan names. The goldens are the exchange's own numbers for those rows;
the malformed rows are the captured BTCUSDT and BTCUSD_PERP rows with one thing broken. The
client is driven over the scripted transport of the Phase 3 market tests: the same
``exchangeInfo`` row, weight and error mapping as ``fetch_listing``.
"""

import ast
import asyncio
import copy
import inspect
import json
from collections.abc import Awaitable, Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import pytest

from tests.unit.binance_market.rest_support import START_UTC_NS, raw_body, scripted_market
from tests.unit.binance_read.scripted import query_of, response
from trader.adapters.binance import parse_instrument_risk as parser_module
from trader.adapters.binance.market_client import BinanceMarketClient
from trader.adapters.binance.parse_instrument_risk import parse_instrument_risk
from trader.adapters.binance.parsing import ParseFailure, decode_json
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    SessionGroup,
    UnderlyingKind,
)
from trader_domain.exchange_models import PositionDirection, SymbolStatus
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
README: Final = DATA_DIR / "README.md"
FAPI: Final = "exchange_info_risk_fapi.json"
DAPI: Final = "exchange_info_risk_dapi.json"
AS_OF: Final = 1_792_040_598 * 1_000_000_000
"""2026-10-15 05:03:18 UTC, when the fapi answer was fetched."""
PERPETUAL_DELIVERY_MS: Final = 4_133_404_800_000
"""The far-future ``deliveryDate`` of every perpetual (LIVE)."""
QUARTER_261225_MS: Final = 1_798_185_600_000
"""2026-12-25 08:00 UTC, the delivery of the 261225 quarterlies (LIVE)."""
FAPI_SYMBOLS: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "BTCUSDC",
    "XAUUSDT",
    "TSLAUSDT",
    "BTCUSDT_261225",
    "USDBRLUSDT",
    "BTCUSDT_270326",
)
DAPI_SYMBOLS: Final = ("BTCUSD_PERP", "ETHUSD_PERP", "BTCUSD_261225")
IGNORED_KEYS: Final = ("maintMarginPercent", "requiredMarginPercent")


def body(name: str) -> Any:
    """The captured body as the read pipeline decodes it; a fresh object every call."""
    return decode_json((DATA_DIR / name).read_bytes())


def listing(venue: ContractVenue, name: str) -> InstrumentRiskListing:
    """The parsed listing of a captured body (every row must parse)."""
    parsed = parse_instrument_risk(venue, body(name), AS_OF)
    assert parsed.rejected == 0
    return parsed.value


def spec(symbol: str) -> InstrumentRiskSpec:
    """The parsed spec of one captured symbol of either host."""
    venue, name = (
        (ContractVenue.COIN_M, DAPI) if symbol in DAPI_SYMBOLS else (ContractVenue.USD_M, FAPI)
    )
    found = listing(venue, name).spec(symbol)
    assert found is not None
    return found


def row(name: str, symbol: str) -> dict[str, Any]:
    """One captured row, decoded, as a fresh object."""
    rows: list[dict[str, Any]] = body(name)["symbols"]
    return next(item for item in rows if item["symbol"] == symbol)


def answer_of(*rows: dict[str, Any]) -> dict[str, Any]:
    """An ``exchangeInfo`` answer that holds ``rows``."""
    return {"timezone": "UTC", "symbols": list(rows)}


def filters_of(item: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The filters of a row by type (the very dicts, so a change edits the row)."""
    return {entry["filterType"]: entry for entry in item["filters"]}


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one call of a client in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


# --- the fixtures -------------------------------------------------------------------------------


def test_every_fixture_is_named_in_the_readme_and_the_set_is_small() -> None:
    text = README.read_text(encoding="utf-8")
    files = sorted(path for path in DATA_DIR.iterdir() if path.suffix == ".json")
    assert [path.name for path in files] == [DAPI, FAPI]
    assert all(f"`{path.name}`" in text for path in files)
    assert "CAPTURED" in text
    assert sum(path.stat().st_size for path in files) < 30_000


def test_the_fixtures_hold_exactly_the_rows_the_plan_names_and_the_ignored_fields() -> None:
    assert tuple(item["symbol"] for item in body(FAPI)["symbols"]) == FAPI_SYMBOLS
    assert tuple(item["symbol"] for item in body(DAPI)["symbols"]) == DAPI_SYMBOLS
    for name in (FAPI, DAPI):
        for item in body(name)["symbols"]:
            assert item["maintMarginPercent"] == "2.5000"
            assert item["requiredMarginPercent"] == "5.0000"


# --- goldens: the exchange's numbers for the captured rows ---------------------------------------


def test_btcusdt_golden() -> None:
    found = spec("BTCUSDT")
    assert found.venue is ContractVenue.USD_M
    assert found.family is ContractFamily.CRYPTO_PERPETUAL
    assert (found.base_asset, found.quote_asset, found.margin_asset) == ("BTC", "USDT", "USDT")
    assert found.contract_size is None
    assert found.tick == Decimal("0.10")
    assert (found.step, found.min_qty, found.max_qty) == (
        Decimal("0.001"),
        Decimal("0.001"),
        Decimal(1000),
    )
    assert (found.market_step, found.market_min_qty, found.market_max_qty) == (
        Decimal("0.001"),
        Decimal("0.001"),
        Decimal(120),
    )
    assert found.min_notional == Decimal(50)
    assert (found.percent_price_up, found.percent_price_down) == (Decimal("1.05"), Decimal("0.95"))
    assert found.liquidation_fee == Decimal("0.0125")
    assert found.market_take_bound == Decimal("0.05")
    assert found.trigger_protect == Decimal("0.05")
    assert found.underlying_type is UnderlyingKind.COIN
    assert found.underlying_sub_types == ("PoW", "Crypto")
    assert found.delivery_ms == PERPETUAL_DELIVERY_MS
    assert found.onboard_ms == 1_567_965_300_000
    assert found.position_control_side == "NONE"
    assert found.status_raw == "TRADING"
    assert found.status is SymbolStatus.TRADING
    assert found.is_trading
    assert not found.is_inverse
    assert found.session_group is SessionGroup.NONE
    assert found.as_of_utc_ns == AS_OF


def test_the_market_maximum_is_market_lot_size_not_lot_size() -> None:
    found = spec("BTCUSDT")
    assert found.market_max_qty == Decimal(120)
    assert found.max_qty == Decimal(1000)
    assert spec("ETHUSDT").market_max_qty == Decimal(2000)
    assert spec("ETHUSDT").max_qty == Decimal(10000)


def test_coin_m_contracts_have_step_one_their_contract_size_and_no_minimum_notional() -> None:
    btc, eth, quarter = spec("BTCUSD_PERP"), spec("ETHUSD_PERP"), spec("BTCUSD_261225")
    for found in (btc, eth, quarter):
        assert found.venue is ContractVenue.COIN_M
        assert found.is_inverse
        assert (found.step, found.min_qty, found.market_step) == (
            Decimal(1),
            Decimal(1),
            Decimal(1),
        )
        assert found.min_notional is None
        assert found.position_control_side is None
        assert found.status is SymbolStatus.TRADING
        assert found.quote_asset == "USD"
    assert btc.contract_size == Decimal(100)
    assert quarter.contract_size == Decimal(100)
    assert eth.contract_size == Decimal(10)
    assert (btc.margin_asset, eth.margin_asset) == ("BTC", "ETH")
    assert (btc.family, eth.family) == (ContractFamily.COIN_M_PERPETUAL,) * 2
    assert quarter.family is ContractFamily.COIN_M_DELIVERY
    assert (btc.max_qty, btc.market_max_qty) == (Decimal(1_000_000), Decimal(60_000))
    assert (eth.tick, eth.market_max_qty) == (Decimal("0.01"), Decimal(500_000))
    assert (quarter.market_max_qty, quarter.liquidation_fee) == (Decimal(1000), Decimal("0.01"))
    assert btc.liquidation_fee == Decimal("0.015")
    assert btc.underlying_sub_types == ("PoW",)


def test_tradfi_filters_of_tslausdt_xauusdt_and_usdbrlusdt() -> None:
    tsla, xau, brl = spec("TSLAUSDT"), spec("XAUUSDT"), spec("USDBRLUSDT")
    for found in (tsla, xau, brl):
        assert found.family is ContractFamily.TRADIFI_PERPETUAL
        assert found.min_notional == Decimal(5)
        assert found.liquidation_fee == Decimal("0.015")
        assert found.underlying_sub_types == ("TradFi",)
        assert found.delivery_ms == PERPETUAL_DELIVERY_MS
    assert (tsla.underlying_type, tsla.session_group) == (
        UnderlyingKind.EQUITY,
        SessionGroup.EQUITY,
    )
    assert (tsla.tick, tsla.step, tsla.min_qty) == (
        Decimal("0.01"),
        Decimal("0.01"),
        Decimal("0.01"),
    )
    assert (tsla.max_qty, tsla.market_max_qty) == (Decimal(20_000), Decimal(2000))
    assert (tsla.percent_price_up, tsla.percent_price_down) == (Decimal("1.03"), Decimal("0.97"))
    assert (tsla.market_take_bound, tsla.trigger_protect) == (Decimal("0.03"), Decimal("0.03"))
    assert (xau.underlying_type, xau.session_group) == (
        UnderlyingKind.COMMODITY,
        SessionGroup.COMMODITY,
    )
    assert (xau.tick, xau.step, xau.max_qty) == (Decimal("0.01"), Decimal("0.001"), Decimal(10_000))
    assert xau.market_max_qty == Decimal(1000)
    assert (xau.percent_price_up, xau.percent_price_down) == (Decimal("1.02"), Decimal("0.98"))
    assert (brl.underlying_type, brl.session_group) == (UnderlyingKind.FX, SessionGroup.FX)
    assert (brl.tick, brl.step) == (Decimal("0.0001"), Decimal("0.01"))
    assert (brl.max_qty, brl.market_max_qty) == (Decimal(150_000), Decimal(50_000))
    assert (brl.percent_price_up, brl.percent_price_down) == (Decimal("1.01"), Decimal("0.99"))


def test_the_quarterlies_carry_their_delivery_time() -> None:
    usd_m, coin_m = spec("BTCUSDT_261225"), spec("BTCUSD_261225")
    assert usd_m.family is ContractFamily.QUARTERLY_DELIVERY
    assert usd_m.delivery_ms == QUARTER_261225_MS
    assert coin_m.delivery_ms == QUARTER_261225_MS
    assert usd_m.underlying_sub_types == ()
    assert (usd_m.max_qty, usd_m.market_max_qty) == (Decimal(500), Decimal(1))
    nxt = spec("BTCUSDT_270326")
    assert nxt.family is ContractFamily.QUARTERLY_DELIVERY
    assert nxt.delivery_ms == row(FAPI, "BTCUSDT_270326")["deliveryDate"]
    assert nxt.delivery_ms is not None
    assert nxt.delivery_ms > QUARTER_261225_MS


def test_a_usdc_perpetual_is_margined_in_usdc() -> None:
    found = spec("BTCUSDC")
    assert (found.quote_asset, found.margin_asset) == ("USDC", "USDC")
    assert found.family is ContractFamily.CRYPTO_PERPETUAL
    assert found.min_notional == Decimal(50)


def test_a_row_without_the_position_risk_control_filter_has_no_control_side() -> None:
    found = spec("BTCUSDT_270326")
    assert "POSITION_RISK_CONTROL" not in filters_of(row(FAPI, "BTCUSDT_270326"))
    assert found.position_control_side is None
    assert not found.entry_side_blocked(PositionDirection.LONG)
    assert not found.entry_side_blocked(PositionDirection.SHORT)


def test_the_listing_keeps_every_row_in_order_with_its_venue_and_moment() -> None:
    usd_m = listing(ContractVenue.USD_M, FAPI)
    coin_m = listing(ContractVenue.COIN_M, DAPI)
    assert tuple(item.symbol for item in usd_m.specs) == FAPI_SYMBOLS
    assert tuple(item.symbol for item in coin_m.specs) == DAPI_SYMBOLS
    assert usd_m.venue is ContractVenue.USD_M
    assert coin_m.venue is ContractVenue.COIN_M
    assert usd_m.skipped_symbols == coin_m.skipped_symbols == ()
    assert usd_m.as_of_utc_ns == coin_m.as_of_utc_ns == AS_OF
    assert usd_m.spec("BTCUSD_PERP") is None


def test_the_parse_is_deterministic() -> None:
    first = parse_instrument_risk(ContractVenue.USD_M, body(FAPI), AS_OF)
    second = parse_instrument_risk(ContractVenue.USD_M, body(FAPI), AS_OF)
    assert first == second


# --- the fields the documentation says to ignore -------------------------------------------------


@pytest.mark.parametrize(("name", "symbol"), [(FAPI, "BTCUSDT"), (DAPI, "BTCUSD_PERP")])
@pytest.mark.parametrize("garbage", ["missing", None, "x", "-1", "99.0000", 7, [], {}])
def test_maint_and_required_margin_percent_are_never_read(
    name: str, symbol: str, garbage: Any
) -> None:
    venue = ContractVenue.COIN_M if name == DAPI else ContractVenue.USD_M
    reference = parse_instrument_risk(venue, answer_of(row(name, symbol)), AS_OF)
    changed = row(name, symbol)
    for key in IGNORED_KEYS:
        if garbage == "missing":
            del changed[key]
        else:
            changed[key] = garbage
    parsed = parse_instrument_risk(venue, answer_of(changed), AS_OF)
    assert parsed == reference
    assert parsed.rejected == 0


def _code_strings(tree: ast.Module) -> list[str]:
    """Every string constant of a module that is not a docstring."""
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


def test_the_parser_names_no_ignored_field_and_the_model_has_none() -> None:
    tree = ast.parse(Path(inspect.getfile(parser_module)).read_text(encoding="utf-8"))
    strings = _code_strings(tree)
    assert "symbols" in strings  # the scan sees the code's strings
    assert not [text for text in strings if any(key in text for key in IGNORED_KEYS)]
    names = {name.lower() for name in InstrumentRiskSpec.model_fields}
    assert not [name for name in names if "maint" in name or "required" in name]


# --- malformed rows are refused, named and counted -----------------------------------------------


def _drop_filter(kind: str) -> Callable[[dict[str, Any]], None]:
    def change(item: dict[str, Any]) -> None:
        item["filters"] = [entry for entry in item["filters"] if entry["filterType"] != kind]

    return change


def _set_filter(kind: str, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def change(item: dict[str, Any]) -> None:
        filters_of(item)[kind][key] = value

    return change


def _set(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def change(item: dict[str, Any]) -> None:
        item[key] = value

    return change


def _drop(key: str) -> Callable[[dict[str, Any]], None]:
    def change(item: dict[str, Any]) -> None:
        del item[key]

    return change


def _duplicate_filter(item: dict[str, Any]) -> None:
    item["filters"].append(copy.deepcopy(filters_of(item)["LOT_SIZE"]))


USD_M_BREAKS: Final[dict[str, Callable[[dict[str, Any]], None]]] = {
    "no PRICE_FILTER": _drop_filter("PRICE_FILTER"),
    "no LOT_SIZE": _drop_filter("LOT_SIZE"),
    "no MARKET_LOT_SIZE": _drop_filter("MARKET_LOT_SIZE"),
    "no MIN_NOTIONAL on USD-M": _drop_filter("MIN_NOTIONAL"),
    "no PERCENT_PRICE": _drop_filter("PERCENT_PRICE"),
    "zero tick": _set_filter("PRICE_FILTER", "tickSize", "0"),
    "zero step": _set_filter("LOT_SIZE", "stepSize", "0.000"),
    "zero maximum": _set_filter("LOT_SIZE", "maxQty", "0"),
    "zero market step": _set_filter("MARKET_LOT_SIZE", "stepSize", "0"),
    "tick with an exponent": _set_filter("PRICE_FILTER", "tickSize", "1e-1"),
    "negative tick": _set_filter("PRICE_FILTER", "tickSize", "-0.1"),
    "tick as a JSON number": _set_filter("PRICE_FILTER", "tickSize", Decimal("0.1")),
    "tick as a float": _set_filter("PRICE_FILTER", "tickSize", 0.1),
    "tick with a space": _set_filter("PRICE_FILTER", "tickSize", " 0.1"),
    "minimum above maximum": _set_filter("LOT_SIZE", "minQty", "1001"),
    "market minimum above market maximum": _set_filter("MARKET_LOT_SIZE", "minQty", "121"),
    "percent down above up": _set_filter("PERCENT_PRICE", "multiplierDown", "1.1"),
    "minimum notional not text": _set_filter("MIN_NOTIONAL", "notional", 50),
    "a filter twice": _duplicate_filter,
    "filters not an array": _set("filters", {}),
    "a filter not an object": _set("filters", ["PRICE_FILTER"]),
    "a filter type not text": _set_filter("LOT_SIZE", "filterType", 3),
    "no contract type": _drop("contractType"),
    "no underlying type": _drop("underlyingType"),
    "no status": _drop("status"),
    "lower-case base asset": _set("baseAsset", "btc"),
    "no margin asset": _drop("marginAsset"),
    "delivery date as text": _set("deliveryDate", "4133404800000"),
    "negative onboard date": _set("onboardDate", -1),
    "sub types not an array": _set("underlyingSubType", "PoW"),
    "a sub type not text": _set("underlyingSubType", ["PoW", 3]),
    "control side missing": _set_filter("POSITION_RISK_CONTROL", "positionControlSide", None),
    "control side empty": _set_filter("POSITION_RISK_CONTROL", "positionControlSide", ""),
    "liquidation fee not a number": _set("liquidationFee", "high"),
}


@pytest.mark.parametrize("name", sorted(USD_M_BREAKS))
def test_a_malformed_usd_m_row_is_skipped_named_and_counted(name: str) -> None:
    broken = row(FAPI, "BTCUSDT")
    USD_M_BREAKS[name](broken)
    parsed = parse_instrument_risk(
        ContractVenue.USD_M, answer_of(broken, row(FAPI, "ETHUSDT")), AS_OF
    )
    assert parsed.rejected == 1
    assert parsed.value.skipped_symbols == ("BTCUSDT",)
    assert tuple(item.symbol for item in parsed.value.specs) == ("ETHUSDT",)
    assert len(parsed.samples) == 1
    assert parsed.samples[0].startswith("BTCUSDT (symbols[0]")


COIN_M_BREAKS: Final[dict[str, Callable[[dict[str, Any]], None]]] = {
    "no contract size": _drop("contractSize"),
    "contract size as text": _set("contractSize", "100"),
    "zero contract size": _set("contractSize", 0),
    "negative contract size": _set("contractSize", -100),
    "contract size as a bool": _set("contractSize", value=True),
    "contract size with a fraction": _set("contractSize", Decimal("100.0")),
    "no contract status and no status": _drop("contractStatus"),
    "no MARKET_LOT_SIZE": _drop_filter("MARKET_LOT_SIZE"),
}


@pytest.mark.parametrize("name", sorted(COIN_M_BREAKS))
def test_a_malformed_coin_m_row_is_skipped_never_defaulted(name: str) -> None:
    broken = row(DAPI, "BTCUSD_PERP")
    COIN_M_BREAKS[name](broken)
    parsed = parse_instrument_risk(
        ContractVenue.COIN_M, answer_of(broken, row(DAPI, "ETHUSD_PERP")), AS_OF
    )
    assert parsed.rejected == 1
    assert parsed.value.skipped_symbols == ("BTCUSD_PERP",)
    assert parsed.value.spec("BTCUSD_PERP") is None


def test_a_coin_m_row_states_its_status_in_contract_status_and_status_is_the_fallback() -> None:
    fallback = row(DAPI, "BTCUSD_PERP")
    fallback["status"] = fallback.pop("contractStatus")
    found = parse_instrument_risk(ContractVenue.COIN_M, answer_of(fallback), AS_OF).value
    assert found.specs[0].status is SymbolStatus.TRADING
    settling = row(DAPI, "BTCUSD_PERP")
    settling["contractStatus"] = "SETTLING"
    parsed = parse_instrument_risk(ContractVenue.COIN_M, answer_of(settling), AS_OF).value
    assert parsed.specs[0].status_raw == "SETTLING"
    assert not parsed.specs[0].is_trading


def test_unknown_words_give_unknown_never_a_success() -> None:
    odd = row(FAPI, "BTCUSDT")
    odd["status"] = "MAYBE_TRADING"
    odd["contractType"] = "WEEKLY"
    found = parse_instrument_risk(ContractVenue.USD_M, answer_of(odd), AS_OF).value.specs[0]
    assert found.status is SymbolStatus.UNKNOWN
    assert not found.is_trading
    assert found.family is ContractFamily.UNKNOWN


def test_a_coin_m_row_on_the_usd_m_host_has_no_minimum_notional_and_is_refused() -> None:
    parsed = parse_instrument_risk(
        ContractVenue.USD_M, answer_of(row(DAPI, "BTCUSD_PERP"), row(FAPI, "BTCUSDT")), AS_OF
    )
    assert parsed.value.skipped_symbols == ("BTCUSD_PERP",)


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ([], "not_an_object"),
        ({"timezone": "UTC"}, "missing"),
        ({"symbols": {}}, "not_an_array"),
        ({"symbols": [{"pair": "BTCUSDT"}]}, "no_readable_symbol"),
        ({"symbols": ["BTCUSDT"]}, "no_readable_symbol"),
        ({"symbols": []}, "none_parsed"),
    ],
)
def test_an_answer_of_the_wrong_shape_fails_whole(answer: Any, reason: str) -> None:
    with pytest.raises(ParseFailure) as caught:
        parse_instrument_risk(ContractVenue.USD_M, answer, AS_OF)
    assert caught.value.reason == reason


def test_a_repeated_symbol_or_no_readable_row_fails_the_whole_answer() -> None:
    with pytest.raises(ParseFailure, match="duplicate_symbol"):
        parse_instrument_risk(
            ContractVenue.USD_M, answer_of(row(FAPI, "BTCUSDT"), row(FAPI, "BTCUSDT")), AS_OF
        )
    broken = row(FAPI, "BTCUSDT")
    del broken["filters"]
    with pytest.raises(ParseFailure, match="none_parsed"):
        parse_instrument_risk(ContractVenue.USD_M, answer_of(broken), AS_OF)


def _leaf_paths(value: Any, prefix: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    if isinstance(value, dict):
        return [p for key, item in value.items() for p in _leaf_paths(item, (*prefix, key))]
    if isinstance(value, list):
        return [p for index, item in enumerate(value) for p in _leaf_paths(item, (*prefix, index))]
    return [prefix]


def _replaced(item: Any, path: tuple[Any, ...], new: Any) -> Any:
    result = copy.deepcopy(item)
    node = result
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = new
    return result


BAD_VALUES: Final[tuple[Any, ...]] = (
    None,
    "",
    "x",
    "1e3",
    Decimal("1.5"),
    1.5,
    -1,
    True,
    [],
    {},
    "0",
)


@pytest.mark.parametrize(
    ("name", "symbol", "other"),
    [(FAPI, "BTCUSDT", "ETHUSDT"), (DAPI, "BTCUSD_PERP", "ETHUSD_PERP")],
)
def test_any_leaf_replaced_by_any_bad_value_gives_a_spec_or_a_named_skip(
    name: str, symbol: str, other: str
) -> None:
    """Deterministic, exhaustive over the leaves of a captured row: the answer fails whole only
    when the row loses its name; any other bad value gives a spec or a named, counted skip, and
    the other row of the answer is never touched."""
    venue = ContractVenue.COIN_M if name == DAPI else ContractVenue.USD_M
    original = row(name, symbol)
    untouched = parse_instrument_risk(venue, answer_of(row(name, other)), AS_OF).value.specs[0]
    paths = _leaf_paths(original)
    assert len(paths) > 40
    for path in paths:
        for bad in BAD_VALUES:
            changed = _replaced(original, path, bad)
            try:
                parsed = parse_instrument_risk(venue, answer_of(changed, row(name, other)), AS_OF)
            except ParseFailure:
                assert path == ("symbol",)
                continue
            assert parsed.rejected + len(parsed.value.specs) == 2
            assert parsed.value.spec(other) == untouched
            if parsed.rejected:
                assert parsed.value.skipped_symbols in ((symbol,), (bad,))


# --- fetch_instrument_risk through the scripted transport ----------------------------------------


def test_the_read_has_one_venue_parameter_and_is_a_coroutine() -> None:
    method = BinanceMarketClient.fetch_instrument_risk
    assert list(inspect.signature(method).parameters) == ["self", "venue"]
    assert inspect.iscoroutinefunction(method)


@pytest.mark.parametrize(
    ("venue", "path", "name"),
    [
        (ContractVenue.USD_M, "/fapi/v1/exchangeInfo", FAPI),
        (ContractVenue.COIN_M, "/dapi/v1/exchangeInfo", DAPI),
    ],
)
def test_the_read_uses_the_exchange_info_row_of_each_host_for_weight_one(
    venue: ContractVenue, path: str, name: str
) -> None:
    rig = scripted_market()
    rig.scripted.on(path, response((DATA_DIR / name).read_bytes()))
    found = run(lambda: rig.client.fetch_instrument_risk(venue))
    assert found == parse_instrument_risk(venue, body(name), START_UTC_NS).value
    assert rig.scripted.paths() == [path]
    request = rig.scripted.requests[0]
    assert request.method.value == "GET"
    assert request.headers == ()
    assert query_of(request) == {}
    assert rig.used() == 1
    assert rig.client.diagnostics().rejected_rows == 0


def test_a_skipped_row_is_counted_in_the_diagnostics_with_its_name() -> None:
    rig = scripted_market()
    broken = row(FAPI, "BTCUSDT")
    filters_of(broken)["PRICE_FILTER"]["tickSize"] = "0"
    rig.scripted.on(
        "/fapi/v1/exchangeInfo",
        response(json.dumps(answer_of(broken, row(FAPI, "ETHUSDT"))).encode("utf-8")),
    )
    found = run(lambda: rig.client.fetch_instrument_risk(ContractVenue.USD_M))
    assert found.skipped_symbols == ("BTCUSDT",)
    diagnostics = rig.client.diagnostics()
    assert diagnostics.rejected_rows == 1
    assert diagnostics.samples[0].startswith("exchange_info: BTCUSDT")


def test_the_read_maps_failures_like_every_market_read() -> None:
    throttled = scripted_market()
    throttled.scripted.on(
        "/fapi/v1/exchangeInfo", response({}, status=429, headers=[("Retry-After", "7")])
    )
    with pytest.raises(MarketRestError) as caught:
        run(lambda: throttled.client.fetch_instrument_risk(ContractVenue.USD_M))
    assert caught.value.fault is MarketRestFault.THROTTLED
    unreadable = scripted_market()
    unreadable.scripted.on(
        "/dapi/v1/exchangeInfo", response(raw_body("html_404_cloudfront.html"), status=404)
    )
    with pytest.raises(MarketRestError) as caught:
        run(lambda: unreadable.client.fetch_instrument_risk(ContractVenue.COIN_M))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    empty = scripted_market()
    empty.scripted.on("/fapi/v1/exchangeInfo", response({"symbols": []}))
    with pytest.raises(MarketRestError) as caught:
        run(lambda: empty.client.fetch_instrument_risk(ContractVenue.USD_M))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert empty.client.diagnostics().unreadable_answers == 1


def test_a_venue_that_is_not_one_is_rejected_before_anything_is_sent() -> None:
    rig = scripted_market()
    with pytest.raises(MarketRestError) as caught:
        run(lambda: rig.client.fetch_instrument_risk("USD_M"))  # type: ignore[arg-type]
    assert caught.value.fault is MarketRestFault.REJECTED
    assert rig.scripted.requests == []
    assert rig.used() == 0
