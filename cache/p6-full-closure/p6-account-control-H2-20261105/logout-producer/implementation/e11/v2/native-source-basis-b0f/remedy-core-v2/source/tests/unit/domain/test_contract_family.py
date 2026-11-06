"""The four contract families and the contract record at L0 (Phase 3, task T5).

The expectations come from the captured ``exchangeInfo`` of both Binance Futures hosts of Saturday
2026-10-10 08:10 UTC (tests/unit/domain/data, described in its README) and from the Phase 3 plan
(classification evidence of task T5), not from the code under test: 924 USD-M symbols (703
perpetuals, 217 TradFi perpetuals, 4 quarterlies) and 30 COIN-M symbols (20 perpetuals, 10
quarterlies). The row counts are written out so that a wrong table fails here.
"""

import ast
from collections import Counter
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import (
    IO_ROOTS,
    captured_listing,
    captured_record,
    family_of_row,
    imported_modules,
    load_capture,
    make_coin_m_record,
    make_record,
    record_from_row,
    status_text,
)
from trader_domain.contract_family import (
    COIN_VALUE_QUANTUM,
    ContractFamily,
    ContractVenue,
    SessionGroup,
    UnderlyingKind,
    classify_contract,
    decimal_text,
    parse_contract_type,
    parse_session_group,
    parse_symbol_status,
    parse_underlying_kind,
)
from trader_domain.exchange_models import ContractType, SymbolStatus

SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "contract_family.py"
FAPI = load_capture("fapi")
DAPI = load_capture("dapi")
USD_M = ContractVenue.USD_M
COIN_M = ContractVenue.COIN_M
CRYPTO = ContractFamily.CRYPTO_PERPETUAL
TRADIFI = ContractFamily.TRADIFI_PERPETUAL
QUARTERLY = ContractFamily.QUARTERLY_DELIVERY
CM_PERP = ContractFamily.COIN_M_PERPETUAL
CM_DELIVERY = ContractFamily.COIN_M_DELIVERY
CHINESE_SYMBOLS = ("币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT")
INDEX_PERPETUALS = ("DEFIUSDT", "BTCDOMUSDT", "ALLUSDT")
OTHER_QUOTE_PERPETUALS = {
    "BTCUSD1": "USD1",
    "ETHUSD1": "USD1",
    "BTCU": "U",
    "ETHU": "U",
    "ETHBTC": "BTC",
}


def fapi_family(row: dict[str, Any]) -> ContractFamily:
    return family_of_row(USD_M, row)


def dapi_family(row: dict[str, Any]) -> ContractFamily:
    return family_of_row(COIN_M, row)


# --- the whole captured listing ------------------------------------------------------------------


def test_the_capture_holds_every_symbol_of_both_hosts() -> None:
    assert len(FAPI["rows"]) == 924
    assert len({row["symbol"] for row in FAPI["rows"]}) == 924
    assert len(DAPI["rows"]) == 30
    assert len(DAPI["full_rows"]) == 30


def test_usd_m_rows_fall_into_three_families_and_none_is_unknown() -> None:
    counts = Counter(fapi_family(row) for row in FAPI["rows"])
    assert counts == {
        ContractFamily.CRYPTO_PERPETUAL: 703,
        ContractFamily.TRADIFI_PERPETUAL: 217,
        ContractFamily.QUARTERLY_DELIVERY: 4,
    }


def test_coin_m_rows_fall_into_two_families_and_none_is_unknown() -> None:
    counts = Counter(dapi_family(row) for row in DAPI["rows"])
    assert counts == {ContractFamily.COIN_M_PERPETUAL: 20, ContractFamily.COIN_M_DELIVERY: 10}


def test_the_perpetual_family_by_status_sums_to_the_live_figures() -> None:
    perpetuals = [r for r in FAPI["rows"] if fapi_family(r) is ContractFamily.CRYPTO_PERPETUAL]
    states = Counter(parse_symbol_status(status_text(row)) for row in perpetuals)
    assert states == {
        SymbolStatus.TRADING: 568,
        SymbolStatus.SETTLING: 134,
        SymbolStatus.PENDING_TRADING: 1,
    }


def test_the_perpetual_family_by_underlying_is_700_coins_and_3_indexes() -> None:
    perpetuals = [r for r in FAPI["rows"] if fapi_family(r) is ContractFamily.CRYPTO_PERPETUAL]
    kinds = Counter(parse_underlying_kind(row["underlyingType"]) for row in perpetuals)
    assert kinds == {UnderlyingKind.COIN: 700, UnderlyingKind.INDEX: 3}


def test_the_tradfi_family_by_underlying() -> None:
    tradfi = [r for r in FAPI["rows"] if fapi_family(r) is ContractFamily.TRADIFI_PERPETUAL]
    kinds = Counter(parse_underlying_kind(row["underlyingType"]) for row in tradfi)
    assert kinds == {
        UnderlyingKind.EQUITY: 179,
        UnderlyingKind.HK_EQUITY: 15,
        UnderlyingKind.COMMODITY: 8,
        UnderlyingKind.KR_EQUITY: 8,
        UnderlyingKind.PREMARKET: 4,
        UnderlyingKind.CN_EQUITY: 2,
        UnderlyingKind.FX: 1,
    }


def test_the_user_group_perpetuals_are_not_only_usdt_and_usdc() -> None:
    """568 TRADING perpetuals: quote and margin asset USDT 525, USDC 38, USD1 2, U 2, BTC 1."""
    trading = [
        row
        for row in FAPI["rows"]
        if fapi_family(row) is ContractFamily.CRYPTO_PERPETUAL
        and parse_symbol_status(status_text(row)) is SymbolStatus.TRADING
    ]
    assert Counter(row["quoteAsset"] for row in trading) == {
        "USDT": 525,
        "USDC": 38,
        "USD1": 2,
        "U": 2,
        "BTC": 1,
    }
    assert all(row["marginAsset"] == row["quoteAsset"] for row in trading)


@pytest.mark.parametrize(("symbol", "quote"), sorted(OTHER_QUOTE_PERPETUALS.items()))
def test_a_perpetual_quoted_in_usd1_u_or_btc_is_a_crypto_perpetual(symbol: str, quote: str) -> None:
    record = captured_record("fapi", symbol)
    assert record.quote_asset == record.margin_asset == quote
    assert record.family is ContractFamily.CRYPTO_PERPETUAL
    assert record.family.user_group == "USDT/USDC perpetual"


def test_the_three_index_perpetuals_are_index_not_coin() -> None:
    for symbol in INDEX_PERPETUALS:
        record = captured_record("fapi", symbol)
        assert record.underlying is UnderlyingKind.INDEX, symbol
        assert record.underlying_raw == "INDEX"
        assert record.family is ContractFamily.CRYPTO_PERPETUAL
        assert record.session_group is SessionGroup.NONE
    assert captured_record("fapi", "DEFIUSDT").status is SymbolStatus.SETTLING
    assert captured_record("fapi", "BTCUSDT").underlying is UnderlyingKind.COIN


def test_the_four_premarket_symbols_have_no_schedule_group() -> None:
    premarket = [r for r in FAPI["rows"] if r["underlyingType"] == "PREMARKET"]
    assert len(premarket) == 4
    assert all(fapi_family(row) is ContractFamily.TRADIFI_PERPETUAL for row in premarket)
    assert all(
        parse_underlying_kind(row["underlyingType"]).session_group is SessionGroup.NONE
        for row in premarket
    )


@pytest.mark.parametrize(
    ("underlying", "group"),
    [
        (UnderlyingKind.EQUITY, SessionGroup.EQUITY),
        (UnderlyingKind.HK_EQUITY, SessionGroup.HK_EQUITY),
        (UnderlyingKind.KR_EQUITY, SessionGroup.KR_EQUITY),
        (UnderlyingKind.CN_EQUITY, SessionGroup.CN_EQUITY),
        (UnderlyingKind.COMMODITY, SessionGroup.COMMODITY),
        (UnderlyingKind.FX, SessionGroup.FX),
        (UnderlyingKind.PREMARKET, SessionGroup.NONE),
        (UnderlyingKind.INDEX, SessionGroup.NONE),
        (UnderlyingKind.COIN, SessionGroup.NONE),
        (UnderlyingKind.UNKNOWN, SessionGroup.NONE),
    ],
)
def test_session_group_of_every_underlying(underlying: UnderlyingKind, group: SessionGroup) -> None:
    assert underlying.session_group is group


def test_the_six_schedule_keys_are_parsed_and_none_is_not_a_key() -> None:
    keys = ("EQUITY", "COMMODITY", "KR_EQUITY", "HK_EQUITY", "CN_EQUITY", "FX")
    assert [parse_session_group(key) for key in keys] == [SessionGroup(key) for key in keys]
    for text in ("NONE", "equity", "", "CRYPTO", None, 3):
        assert parse_session_group(text) is None


def test_five_chinese_named_symbols_and_a_17_character_symbol_are_records() -> None:
    non_ascii = [row for row in FAPI["rows"] if not row["symbol"].isascii()]
    assert sorted(row["symbol"] for row in non_ascii) == sorted(CHINESE_SYMBOLS)
    assert all(fapi_family(row) is ContractFamily.CRYPTO_PERPETUAL for row in non_ascii)
    for symbol in CHINESE_SYMBOLS:
        record = captured_record("fapi", symbol)
        assert record.symbol == symbol
        assert record.pair == symbol
        assert record.is_trading
    longest = captured_record("fapi", "LGELECTRONICSUSDT")
    assert len(longest.symbol) == 17
    assert longest.family is ContractFamily.TRADIFI_PERPETUAL


def test_every_full_row_becomes_a_record_with_the_family_of_its_classification_row() -> None:
    by_symbol = {row["symbol"]: row for row in FAPI["rows"]}
    for row in FAPI["full_rows"]:
        record = record_from_row(USD_M, row)
        assert record.family is fapi_family(by_symbol[row["symbol"]])
        assert record.venue is USD_M
        assert record.contract_size is None
        assert not record.is_inverse
    assert len(FAPI["full_rows"]) == 35
    assert len(captured_listing("dapi").records) == 30


def test_the_quarterlies_are_delivery_contracts_with_a_real_delivery_time() -> None:
    quarterlies = [
        record
        for record in captured_listing("fapi").records
        if record.family is ContractFamily.QUARTERLY_DELIVERY
    ]
    assert sorted(r.symbol for r in quarterlies) == [
        "BTCUSDT_261225",
        "BTCUSDT_270326",
        "ETHUSDT_261225",
        "ETHUSDT_270326",
    ]
    for record in quarterlies:
        assert record.is_delivery
        assert record.pair in {"BTCUSDT", "ETHUSDT"}
        assert record.symbol != record.pair
        assert record.family.user_group == "quarterly"
    current = captured_record("fapi", "BTCUSDT_261225")
    assert current.contract_type is ContractType.CURRENT_QUARTER
    assert current.delivery_ms == 1_798_185_600_000
    assert captured_record("fapi", "BTCUSDT").is_delivery is False


# --- COIN-M --------------------------------------------------------------------------------------


def test_coin_m_contracts_are_inverse_sized_in_contracts_and_margined_in_the_coin() -> None:
    sizes = Counter(record.contract_size for record in captured_listing("dapi").records)
    assert sizes == {Decimal(10): 27, Decimal(100): 3}
    btc = captured_record("dapi", "BTCUSD_PERP")
    assert btc.is_inverse
    assert btc.contract_size == Decimal(100)
    assert (btc.quote_asset, btc.margin_asset, btc.base_asset) == ("USD", "BTC", "BTC")
    assert btc.min_notional is None
    assert btc.family is ContractFamily.COIN_M_PERPETUAL
    assert btc.family.user_group == "COIN-M"
    eth = captured_record("dapi", "ETHUSD_PERP")
    assert eth.contract_size == Decimal(10)
    quarter = captured_record("dapi", "BTCUSD_261225")
    assert quarter.family is ContractFamily.COIN_M_DELIVERY
    assert quarter.family.user_group == "COIN-M"
    assert quarter.is_delivery


def test_the_dapi_status_key_is_contract_status_and_both_hosts_normalise() -> None:
    assert all("contractStatus" in row and "status" not in row for row in DAPI["rows"])
    assert all("status" in row and "contractStatus" not in row for row in FAPI["rows"])
    assert all(record.status is SymbolStatus.TRADING for record in captured_listing("dapi").records)
    assert captured_record("fapi", "GAIBUSDT").status is SymbolStatus.PENDING_TRADING
    assert captured_record("fapi", "DEFIUSDT").status is SymbolStatus.SETTLING


# --- classification table ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("venue", "contract_type", "underlying", "symbol", "pair", "family"),
    [
        (USD_M, "PERPETUAL", "COIN", "BTCUSDT", "BTCUSDT", CRYPTO),
        (USD_M, "PERPETUAL", "INDEX", "DEFIUSDT", "DEFIUSDT", CRYPTO),
        (USD_M, "TRADIFI_PERPETUAL", "EQUITY", "TSLAUSDT", "TSLAUSDT", TRADIFI),
        (USD_M, "TRADIFI_PERPETUAL", "FX", "USDBRLUSDT", "USDBRLUSDT", TRADIFI),
        (USD_M, "TRADIFI_PERPETUAL", "PREMARKET", "SPCXUSD1", "SPCXUSD1", TRADIFI),
        (USD_M, "CURRENT_QUARTER", "COIN", "BTCUSDT_261225", "BTCUSDT", QUARTERLY),
        (USD_M, "NEXT_QUARTER", "COIN", "ETHUSDT_270326", "ETHUSDT", QUARTERLY),
        (COIN_M, "PERPETUAL", "COIN", "BTCUSD_PERP", "BTCUSD", CM_PERP),
        (COIN_M, "CURRENT_QUARTER", "COIN", "BTCUSD_261225", "BTCUSD", CM_DELIVERY),
        (COIN_M, "NEXT_QUARTER", "COIN", "XRPUSD_270326", "XRPUSD", CM_DELIVERY),
        # a pair of None skips the symbol / pair sanity check only
        (USD_M, "PERPETUAL", "COIN", "BTCUSDT", None, CRYPTO),
        (USD_M, " PERPETUAL ", " COIN ", "BTCUSDT", "BTCUSDT", CRYPTO),
    ],
)  # fmt: skip
def test_classify_contract_table(
    venue: ContractVenue,
    contract_type: str,
    underlying: str,
    symbol: str,
    pair: str | None,
    family: ContractFamily,
) -> None:
    assert classify_contract(venue, contract_type, underlying, symbol, pair) is family


@pytest.mark.parametrize(
    ("venue", "contract_type", "underlying", "symbol", "pair"),
    [
        # an unknown contract type, or one the table does not name
        (USD_M, "SOMETHING_NEW", "COIN", "BTCUSDT", "BTCUSDT"),
        (USD_M, "perpetual", "COIN", "BTCUSDT", "BTCUSDT"),
        (USD_M, "", "COIN", "BTCUSDT", "BTCUSDT"),
        (USD_M, "CURRENT_MONTH", "COIN", "BTCUSDT_261225", "BTCUSDT"),
        (USD_M, "NEXT_MONTH", "COIN", "BTCUSDT_270326", "BTCUSDT"),
        (USD_M, "PERPETUAL_DELIVERING", "COIN", "BTCUSDT", "BTCUSDT"),
        (COIN_M, "CURRENT_MONTH", "COIN", "BTCUSD_261225", "BTCUSD"),
        (COIN_M, "TRADIFI_PERPETUAL", "EQUITY", "TSLAUSD_PERP", "TSLAUSD"),
        # an underlying the family does not allow, or an unknown one
        (USD_M, "PERPETUAL", "EQUITY", "TSLAUSDT", "TSLAUSDT"),
        (USD_M, "PERPETUAL", "PREMARKET", "SPCXUSD1", "SPCXUSD1"),
        (USD_M, "PERPETUAL", None, "BTCUSDT", "BTCUSDT"),
        (USD_M, "PERPETUAL", "WEIRD", "BTCUSDT", "BTCUSDT"),
        (USD_M, "PERPETUAL", "coin", "BTCUSDT", "BTCUSDT"),
        (USD_M, "TRADIFI_PERPETUAL", "COIN", "BTCUSDT", "BTCUSDT"),
        (USD_M, "TRADIFI_PERPETUAL", "INDEX", "DEFIUSDT", "DEFIUSDT"),
        (USD_M, "CURRENT_QUARTER", "INDEX", "BTCUSDT_261225", "BTCUSDT"),
        (COIN_M, "PERPETUAL", "EQUITY", "BTCUSD_PERP", "BTCUSD"),
        # the symbol / pair sanity check of the row
        (USD_M, "PERPETUAL", "COIN", "BTCUSDT_PERP", "BTCUSDT"),
        (USD_M, "TRADIFI_PERPETUAL", "EQUITY", "TSLAUSDT_X", "TSLAUSDT"),
        (USD_M, "CURRENT_QUARTER", "COIN", "BTCUSDT", "BTCUSDT"),
        (COIN_M, "PERPETUAL", "COIN", "BTCUSD", "BTCUSD"),
        (COIN_M, "NEXT_QUARTER", "COIN", "BTCUSD", "BTCUSD"),
        # nothing to classify
        (USD_M, "PERPETUAL", "COIN", "", "BTCUSDT"),
    ],
)  # fmt: skip
def test_an_unmapped_combination_is_unknown(
    venue: ContractVenue,
    contract_type: str,
    underlying: str | None,
    symbol: str,
    pair: str | None,
) -> None:
    assert (
        classify_contract(venue, contract_type, underlying, symbol, pair) is ContractFamily.UNKNOWN
    )


def test_a_venue_that_is_not_a_venue_member_is_unknown() -> None:
    wrong: Any = "USD_M"
    assert classify_contract(wrong, "PERPETUAL", "COIN", "BTCUSDT", "BTCUSDT") is (
        ContractFamily.UNKNOWN
    )
    not_text: Any = 7
    assert classify_contract(USD_M, "PERPETUAL", "COIN", not_text, "BTCUSDT") is (
        ContractFamily.UNKNOWN
    )


def test_the_classification_never_reads_the_quote_asset_or_the_symbol_text() -> None:
    """One signature, no quote parameter; the module has no suffix parsing of a symbol."""
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    forbidden = {"endswith", "startswith", "removesuffix", "removeprefix", "rsplit", "partition"}
    called = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not called & forbidden
    function = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "classify_contract"
    )
    names = [arg.arg for arg in function.args.args]
    assert names == ["venue", "contract_type", "underlying_type", "symbol", "pair"]


def test_user_groups_are_the_four_words_of_the_user() -> None:
    assert {family.user_group for family in ContractFamily} == {
        "USDT/USDC perpetual",
        "quarterly",
        "TradFi",
        "COIN-M",
        "unknown",
    }
    assert ContractFamily.UNKNOWN.user_group == "unknown"
    assert not ContractFamily.UNKNOWN.is_known
    assert all(f.is_known for f in ContractFamily if f is not ContractFamily.UNKNOWN)
    assert {f for f in ContractFamily if f.is_delivery} == {
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.COIN_M_DELIVERY,
    }


def test_the_family_enum_has_exactly_the_six_members_of_the_plan() -> None:
    assert [member.name for member in ContractFamily] == [
        "CRYPTO_PERPETUAL",
        "QUARTERLY_DELIVERY",
        "TRADIFI_PERPETUAL",
        "COIN_M_PERPETUAL",
        "COIN_M_DELIVERY",
        "UNKNOWN",
    ]
    # the listing segments: the two Binance hosts, then (multi-venue task MV0, appended)
    # Bybit linear and OKX swap, then (Kraken task KR0, appended) Kraken PF
    assert [member.name for member in ContractVenue] == [
        "USD_M",
        "COIN_M",
        "BYBIT_LINEAR",
        "OKX_SWAP",
        "KRAKEN_PF",
    ]
    assert all(member.name == member.value for member in ContractVenue)
    assert [member.name for member in SessionGroup] == [
        "EQUITY",
        "COMMODITY",
        "KR_EQUITY",
        "HK_EQUITY",
        "CN_EQUITY",
        "FX",
        "NONE",
    ]


# --- status and parse helpers --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("TRADING", SymbolStatus.TRADING),
        (" TRADING\n", SymbolStatus.TRADING),
        ("SETTLING", SymbolStatus.SETTLING),
        ("PENDING_TRADING", SymbolStatus.PENDING_TRADING),
        ("TRADING_HALT", SymbolStatus.TRADING_HALT),
        ("HALTED", SymbolStatus.UNKNOWN),
        ("trading", SymbolStatus.UNKNOWN),
        ("", SymbolStatus.UNKNOWN),
        (None, SymbolStatus.UNKNOWN),
        (1, SymbolStatus.UNKNOWN),
        (True, SymbolStatus.UNKNOWN),
    ],
)
def test_an_unknown_status_is_unknown_and_never_trading(text: object, status: SymbolStatus) -> None:
    assert parse_symbol_status(text) is status


def test_a_record_with_an_unknown_status_is_not_trading() -> None:
    record = make_record(status_raw="SOMETHING_NEW")
    assert record.status is SymbolStatus.UNKNOWN
    assert record.status_raw == "SOMETHING_NEW"
    assert not record.is_trading
    assert make_record(status_raw="TRADING").is_trading
    for text in ("TRADING_HALT", "SETTLING", "PENDING_TRADING", "CLOSE", "trading"):
        assert not make_record(status_raw=text).is_trading, text


def test_contract_type_and_underlying_parse_unknown_text_to_unknown() -> None:
    assert parse_contract_type("TRADIFI_PERPETUAL") is ContractType.TRADIFI_PERPETUAL
    assert parse_contract_type("NOPE") is ContractType.UNKNOWN
    assert parse_contract_type(3) is ContractType.UNKNOWN
    assert parse_underlying_kind("INDEX") is UnderlyingKind.INDEX
    assert parse_underlying_kind("COIN") is UnderlyingKind.COIN
    assert parse_underlying_kind("index") is UnderlyingKind.UNKNOWN
    assert parse_underlying_kind(None) is UnderlyingKind.UNKNOWN
    assert make_record(contract_type_raw="NOPE").family is ContractFamily.UNKNOWN
    assert make_record(underlying_raw="NOPE").family is ContractFamily.UNKNOWN


# --- the record ----------------------------------------------------------------------------------


def test_the_record_is_frozen_and_refuses_unknown_fields() -> None:
    record = make_record()
    with pytest.raises(ValidationError):
        record.symbol = "ETHUSDT"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        make_record(unexpected=1)
    with pytest.raises(ValidationError):
        make_record(family="TRADIFI_PERPETUAL")


@pytest.mark.parametrize(
    "overrides",
    [
        {"symbol": ""},
        {"symbol": "btcusdt"},
        {"symbol": "BTC USDT"},
        {"pair": ""},
        {"base_asset": "btc"},
        {"quote_asset": ""},
        {"tick_size": Decimal(-1)},
        {"tick_size": 0.1},
        {"min_price": Decimal("NaN")},
        {"status_raw": "x" * 200},
        {"delivery_ms": -1},
        {"onboard_ms": True},
        {"contract_size": Decimal(10)},  # a USD-M contract has no contract size
        {"min_price": Decimal(10), "max_price": Decimal(5)},
        {"percent_price_up": None},  # one of the two percent bounds alone
        {"percent_price_down": Decimal("1.5")},  # down above up
    ],
)
def test_a_record_that_no_exchange_row_could_make_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_record(**overrides)


@pytest.mark.parametrize(
    "overrides", [{"contract_size": None}, {"contract_size": Decimal(0)}, {"contract_size": -1}]
)
def test_a_coin_m_record_needs_a_positive_contract_size(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_coin_m_record(**overrides)


def test_a_disabled_filter_is_kept_as_zero_not_dropped() -> None:
    record = make_record(tick_size=Decimal(0), min_price=Decimal(0), max_price=Decimal(0))
    assert record.tick_size == 0
    assert record.max_price == 0
    assert record.to_record()["tick_size"] == "0"


def test_the_record_derives_its_classification_from_its_own_words() -> None:
    record = make_record(
        symbol="BTCUSDT_261225",
        pair="BTCUSDT",
        contract_type_raw="CURRENT_QUARTER",
        delivery_ms=1_798_185_600_000,
    )
    assert record.family is ContractFamily.QUARTERLY_DELIVERY
    assert record.contract_type is ContractType.CURRENT_QUARTER
    assert make_record(symbol="XAUUSDT", pair="XAUUSDT").family is ContractFamily.CRYPTO_PERPETUAL
    gold = make_record(
        symbol="XAUUSDT",
        pair="XAUUSDT",
        contract_type_raw="TRADIFI_PERPETUAL",
        underlying_raw="COMMODITY",
    )
    assert gold.family is ContractFamily.TRADIFI_PERPETUAL
    assert gold.session_group is SessionGroup.COMMODITY


# --- sizes ---------------------------------------------------------------------------------------


def test_a_linear_notional_is_price_times_quantity_in_the_quote_asset() -> None:
    record = make_record()
    assert record.notional(Decimal("82784.30"), Decimal("0.001")) == Decimal("82.78430")
    assert record.notional(Decimal(100), Decimal(0)) == 0
    eth_btc = captured_record("fapi", "ETHBTC")
    assert eth_btc.notional(Decimal("0.0245"), Decimal(10)) == Decimal("0.2450")
    assert record.coin_value(Decimal("82784.30"), Decimal("0.123")) == Decimal("0.123")


def test_an_inverse_notional_is_contracts_times_contract_size_in_usd_whatever_the_price() -> None:
    record = captured_record("dapi", "BTCUSD_PERP")
    assert record.notional(Decimal("82714.4"), Decimal(257)) == Decimal(25_700)
    assert record.notional(Decimal(1), Decimal(257)) == Decimal(25_700)
    assert record.notional(Decimal(999999), Decimal(257)) == Decimal(25_700)
    eth = captured_record("dapi", "ETHUSD_PERP")
    assert eth.notional(Decimal(3000), Decimal(257)) == Decimal(2570)


@pytest.mark.parametrize(
    ("contracts", "price", "base_quantity"),
    [
        (257, "82714.4", "0.31070768"),  # exact 0.3107076881...: the exchange truncates
        (4, "82714.3", "0.00483592"),  # exact 0.0048359231...
        (1, "82714.3", "0.00120898"),  # exact 0.0012089807...
        (1, "82714.4", "0.00120897"),  # exact 0.0012089793...: rounding would give ...98 (out/41)
    ],
)
def test_an_inverse_coin_value_matches_the_exchange_base_quantity(
    contracts: int, price: str, base_quantity: str
) -> None:
    """LIVE 2026-10-10, COIN-M BTCUSD_PERP trades: 4 of 4 ``baseQty`` values (coinm out/20 and
    out/41_CM_trades). Two of them exclude rounding (0.3107076881 and 0.0012089793) and all four
    exclude a ceiling, so cutting at the 8th decimal is the only rule that fits all four (wire
    finding W8).
    """
    record = captured_record("dapi", "BTCUSD_PERP")
    assert record.coin_value(Decimal(price), Decimal(contracts)) == Decimal(base_quantity)


def test_the_coin_value_is_cut_not_rounded_and_has_eight_decimals() -> None:
    record = captured_record("dapi", "BTCUSD_PERP")
    value = record.coin_value(Decimal("82714.4"), Decimal(257))
    assert value.as_tuple().exponent == -8
    assert Decimal("1E-8") == COIN_VALUE_QUANTUM
    # 100 / 3 = 33.33333333|33...: rounding to nearest would end in 3, 200 / 3 would end in 7
    assert record.coin_value(Decimal(3), Decimal(2)) == Decimal("66.66666666")
    assert record.coin_value(Decimal(3), Decimal(1)) == Decimal("33.33333333")
    assert record.coin_value(Decimal(3), Decimal(0)) == Decimal("0.00000000")


def test_an_inverse_coin_value_for_contract_size_10() -> None:
    eth = captured_record("dapi", "ETHUSD_PERP")
    assert eth.coin_value(Decimal(2500), Decimal(5)) == Decimal("0.02000000")


@pytest.mark.parametrize(
    ("price", "qty"),
    [
        (Decimal(0), Decimal(1)),
        (Decimal(-1), Decimal(1)),
        (Decimal("NaN"), Decimal(1)),
        (Decimal("Infinity"), Decimal(1)),
        (Decimal(1), Decimal(-1)),
        (Decimal(1), Decimal("NaN")),
        (1.5, Decimal(1)),
        (Decimal(1), 2),
        (True, Decimal(1)),
    ],
)
def test_sizes_refuse_a_bad_price_or_quantity(price: Any, qty: Any) -> None:
    for record in (make_record(), make_coin_m_record()):
        with pytest.raises(ValueError, match=r"(price|quantity)"):
            record.notional(price, qty)
        with pytest.raises(ValueError, match=r"(price|quantity)"):
            record.coin_value(price, qty)


def test_a_product_of_two_forty_digit_numbers_is_exact() -> None:
    """40 significant digits is the bound of the models; the leading digit is at position 0."""
    price = Decimal("1." + "1" * 39)
    qty = Decimal("9." + "9" * 39)
    exact = Decimal(f"{int('1' * 40) * int('9' * 40)}E-78")  # a string is converted exactly
    assert make_record().notional(price, qty) == exact


def test_the_edges_of_the_supported_range_are_accepted() -> None:
    inverse = make_coin_m_record()
    assert inverse.coin_value(Decimal("1E-30"), Decimal("1E+30")) == Decimal(10) ** 62
    assert inverse.notional(Decimal("1E-30"), Decimal("1E+30")) == Decimal("1E+32")
    assert make_record().notional(Decimal("1E+30"), Decimal("1E-30")) == 1


@pytest.mark.parametrize(
    ("price", "qty"),
    [
        (Decimal("1E-31"), Decimal(1)),  # one position below the bound (wire finding W6)
        (Decimal("1E-200"), Decimal("1E+39")),
        (Decimal("1E-9999"), Decimal(1)),  # used to reach the quantize and raise InvalidOperation
        (Decimal("1E+31"), Decimal(1)),
        (Decimal(1), Decimal("1E+31")),
        (Decimal(1), Decimal("1E+9999")),
        (Decimal("1" * 41), Decimal(1)),  # 41 digits
        (Decimal(1), Decimal("1" * 41)),
    ],
)
def test_a_number_outside_the_supported_range_is_a_value_error_never_an_arithmetic_error(
    price: Decimal, qty: Decimal
) -> None:
    for record in (make_record(), make_coin_m_record()):
        with pytest.raises(ValueError, match="outside the supported range"):
            record.coin_value(price, qty)
        with pytest.raises(ValueError, match="outside the supported range"):
            record.notional(price, qty)


# --- canonical text and records ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (Decimal("0.10"), "0.1"),
        (Decimal("0.1"), "0.1"),
        (Decimal("82784.30"), "82784.3"),
        (Decimal(100), "100"),
        (Decimal("1E+3"), "1000"),
        (Decimal("1E-8"), "0.00000001"),
        (Decimal("0.00"), "0"),
        (Decimal("-0"), "0"),
        (Decimal("0E-8"), "0"),
        (Decimal("-0.50"), "-0.5"),
        (Decimal("12345678901234567890.12345678"), "12345678901234567890.12345678"),
    ],
)
def test_decimal_text_is_canonical(value: Decimal, text: str) -> None:
    assert decimal_text(value) == text


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity"), 1.5, "1", 1])
def test_decimal_text_refuses_what_is_not_a_finite_decimal(value: Any) -> None:
    with pytest.raises(ValueError, match="finite Decimal"):
        decimal_text(value)


def test_to_record_is_flat_sorted_and_text_or_int_only() -> None:
    record = captured_record("fapi", "BTCUSDT").to_record()
    assert list(record) == sorted(record)
    assert all(type(value) in {str, int} for value in record.values())
    assert record == {
        "base_asset": "BTC",
        "delivery_ms": 4_133_404_800_000,
        "family": "CRYPTO_PERPETUAL",
        "contract_type": "PERPETUAL",
        "kind": "contract",
        "margin_asset": "USDT",
        "max_price": "4529764",
        "min_notional": "50",
        "min_price": "556.8",
        "onboard_ms": 1_567_965_300_000,
        "pair": "BTCUSDT",
        "percent_price_down": "0.95",
        "percent_price_up": "1.05",
        "quote_asset": "USDT",
        "status": "TRADING",
        "step_size": "0.001",
        "symbol": "BTCUSDT",
        "tick_size": "0.1",
        "underlying": "COIN",
        "venue": "USD_M",
    }


def test_to_record_is_deterministic_and_canonical_for_equal_numbers() -> None:
    first = make_record(tick_size=Decimal("0.10"), min_price=Decimal("556.80"))
    second = make_record(tick_size=Decimal("0.1"), min_price=Decimal("556.8"))
    assert first.to_record() == second.to_record()
    assert list(first.to_record().items()) == list(second.to_record().items())
    assert first.to_record() == first.to_record()


def test_to_record_leaves_out_what_is_none_and_keeps_the_coin_m_contract_size() -> None:
    coin_m = make_coin_m_record().to_record()
    assert coin_m["contract_size"] == "100"
    assert coin_m["venue"] == "COIN_M"
    assert coin_m["family"] == "COIN_M_PERPETUAL"
    assert "min_notional" not in coin_m
    bare = make_record(
        percent_price_up=None, percent_price_down=None, min_notional=None, delivery_ms=None,
        onboard_ms=None,
    ).to_record()  # fmt: skip
    assert not {"percent_price_up", "min_notional", "delivery_ms", "onboard_ms"} & set(bare)
    assert "contract_size" not in bare


def test_an_unknown_status_shows_in_the_record_as_the_raw_text() -> None:
    assert make_record(status_raw="SOMETHING_NEW").to_record()["status"] == "SOMETHING_NEW"


# --- module purity -------------------------------------------------------------------------------


def test_the_module_imports_nothing_that_does_io_and_nothing_project_internal_but_l0() -> None:
    imported = imported_modules(SOURCE)
    roots = {name.split(".")[0] for name in imported}
    assert not roots & IO_ROOTS
    assert "trader" not in roots
    assert {name for name in imported if name.startswith("trader_domain")} == {
        "trader_domain.exchange_models"
    }


def test_the_module_defines_no_configuration_value_and_no_float() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    floats = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, float)
    ]
    assert floats == []
    assert "PROPOSED" not in SOURCE.read_text(encoding="utf-8")


def test_the_record_does_not_reuse_the_instrument_spec() -> None:
    names = {
        node.id
        for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8")))
        if isinstance(node, ast.Name)
    }
    assert "InstrumentSpec" not in names
