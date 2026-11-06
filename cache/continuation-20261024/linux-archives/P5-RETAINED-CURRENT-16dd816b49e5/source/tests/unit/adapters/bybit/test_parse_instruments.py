"""The Bybit instrument list (task MV7 ``parse_instruments.py``): admission, family, filters, pages.

Every row is CAPTURED (``data``) unless a test says SYNTHETIC: then it is a copy of a captured row
with the one field the rule needs changed, because the capture holds no such row (a Trading row
that is pre-listed, tokenized gold as a full record, a perpetual without a funding interval).
"""

import copy
from collections import Counter
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.adapters.bybit.support import START_UTC_NS, capture, payload
from trader.adapters.bybit.endpoints import BybitCategory
from trader.adapters.bybit.parse_instruments import (
    ADMISSION_RULES,
    BybitInstrument,
    BybitInstrumentsPage,
    ExclusionReason,
    admission,
    assemble_listing,
    parse_instruments_page,
    segment_of,
)
from trader.adapters.bybit.parsing import ParseFailure
from trader_domain.coin_map import bybit_underlying
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    UnderlyingKind,
)
from trader_domain.exchange_models import SymbolStatus
from trader_domain.venues import InstrumentKey

LINEAR = BybitCategory.LINEAR


def rule_rows() -> list[dict[str, Any]]:
    """The 906 rows of the full one-page answer, as objects of the projected columns."""
    document = capture("instruments_linear_all_rules.json")
    return [dict(zip(document["columns"], row, strict=True)) for row in document["rows"]]


def raw_rows(name: str) -> list[dict[str, Any]]:
    """The full records of a captured page."""
    rows: list[dict[str, Any]] = capture(name)["body"]["result"]["list"]
    return rows


def page_of(name: str) -> BybitInstrumentsPage:
    return parse_instruments_page(payload(name), category=LINEAR, as_of_utc_ns=START_UTC_NS)


def with_rows(name: str, rows: list[Any]) -> Any:
    """The captured envelope of ``name`` holding ``rows`` (SYNTHETIC when rows were changed)."""
    document = copy.deepcopy(payload(name))
    document["result"]["list"] = rows
    return document


def by_symbol(page: BybitInstrumentsPage) -> dict[str, BybitInstrument]:
    return {instrument.symbol: instrument for instrument in page.instruments}


# --- admission over the full capture -------------------------------------------------------------


def test_the_admission_count_on_the_full_capture_is_798_of_906() -> None:
    rows = rule_rows()
    verdicts = [admission(row, LINEAR) for row in rows]
    admitted = [
        row for row, verdict in zip(rows, verdicts, strict=True) if verdict in ADMISSION_RULES
    ]
    excluded = Counter(verdict for verdict in verdicts if isinstance(verdict, ExclusionReason))
    assert len(rows) == 906
    assert len(admitted) == 798
    assert excluded == {ExclusionReason.NOT_USDT: 68, ExclusionReason.NOT_PERPETUAL: 40}
    summary = capture("instruments_linear_all_rules.json")["summary"]
    assert summary["admission_LinearPerpetual_USDT_Trading_not_prelisting"] == len(admitted)


def test_the_coin_map_words_give_519_crypto_and_279_listed_only() -> None:
    admitted = [row for row in rule_rows() if admission(row, LINEAR) in ADMISSION_RULES]
    words = Counter(bybit_underlying(row["symbolType"], row["baseCoin"]) for row in admitted)
    by_type = Counter(row["symbolType"] for row in admitted)
    assert by_type == {
        "": 393,
        "innovation": 128,
        "stock": 213,
        "ETF": 57,
        "commodity": 4,
        "forex": 3,
    }
    gold = {row["symbol"] for row in admitted if row["baseCoin"] in {"XAUT", "PAXG"}}
    assert gold == {"XAUTUSDT", "PAXGUSDT"}
    assert words[UnderlyingKind.COIN] == 393 + 128 - len(gold) == 519
    assert words[UnderlyingKind.UNKNOWN] == 798 - 519
    assert sum(1 for row in admitted if "ST" in row["tags"]) == 52


def test_every_admitted_row_has_its_own_positive_funding_interval() -> None:
    admitted = [row for row in rule_rows() if admission(row, LINEAR) in ADMISSION_RULES]
    intervals = Counter(row["fundingInterval"] for row in admitted)
    assert 0 not in intervals
    hourly = {row["symbol"] for row in admitted if row["fundingInterval"] == 60}
    assert hourly == {"PUFFERUSDT", "RSRUSDT"}
    assert set(intervals) == {60, 240, 480}


def test_the_category_has_one_rule_and_one_segment_today() -> None:
    assert [
        (rule.category, rule.contract_type, rule.quote_coin, rule.settle_coin)
        for rule in ADMISSION_RULES
    ] == [(LINEAR, "LinearPerpetual", "USDT", "USDT")]
    assert segment_of(LINEAR) is ContractVenue.BYBIT_LINEAR


# --- pre-launch (mutation M7-1) ----------------------------------------------------------------


def test_the_captured_pre_market_contracts_are_excluded() -> None:
    page = page_of("instruments_linear_prelaunch.json")
    assert page.instruments == ()
    assert {row.symbol: row.reason for row in page.excluded} == dict.fromkeys(
        ("ANTHROPICUSDT", "BPUSDT", "MOONSHOTUSDT", "OPENAIUSDT", "OURAUSDT", "POLYMARKETUSDT"),
        ExclusionReason.PRE_LAUNCH,
    )


@pytest.mark.parametrize(
    ("status", "pre_listing"), [("PreLaunch", False), ("Trading", True), ("PreLaunch", True)]
)
def test_either_pre_launch_mark_alone_excludes_a_row(status: str, pre_listing: bool) -> None:
    """SYNTHETIC: the captured BTCUSDT record with its status or its pre-listing flag changed."""
    row = copy.deepcopy(
        next(
            r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
        )
    )
    row["status"], row["isPreListing"] = status, pre_listing
    assert admission(row, LINEAR) is ExclusionReason.PRE_LAUNCH
    page = parse_instruments_page(
        with_rows("instruments_linear_all_selected.json", [row]),
        category=LINEAR,
        as_of_utc_ns=START_UTC_NS,
    )
    assert page.instruments == ()


def test_a_row_without_a_readable_pre_listing_flag_is_never_admitted() -> None:
    """SYNTHETIC: the captured BTCUSDT record without ``isPreListing`` and with a text one."""
    base = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
    )
    missing = {key: value for key, value in base.items() if key != "isPreListing"}
    text = {**base, "isPreListing": "false"}
    for row in (missing, text):
        with pytest.raises(ParseFailure):
            admission(row, LINEAR)
        page = parse_instruments_page(
            with_rows("instruments_linear_all_selected.json", [row]),
            category=LINEAR,
            as_of_utc_ns=START_UTC_NS,
        )
        assert (page.instruments, page.skipped_symbols, page.rejected) == ((), ("BTCUSDT",), 1)


# --- full records ---------------------------------------------------------------------------------


def test_the_selected_full_records_are_admitted_or_excluded_by_the_rules() -> None:
    page = page_of("instruments_linear_all_selected.json")
    assert {row.symbol: row.reason for row in page.excluded} == {
        "BTCPERP": ExclusionReason.NOT_USDT,
        "BTCUSDT-16OCT26": ExclusionReason.NOT_PERPETUAL,
    }
    assert len(page.instruments) == 22
    assert (page.skipped_symbols, page.rejected, page.next_cursor) == ((), 0, None)
    assert page.venue_time_ms == capture("instruments_linear_all_selected.json")["body"]["time"]


def test_a_record_speaks_the_contract_family_vocabulary_and_keeps_the_venue_numbers() -> None:
    raw = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
    )
    btc = by_symbol(page_of("instruments_linear_all_selected.json"))["BTCUSDT"]
    record = btc.record
    assert record.venue is ContractVenue.BYBIT_LINEAR
    assert (record.contract_type_raw, record.status_raw, record.underlying_raw) == (
        "PERPETUAL",
        "TRADING",
        "COIN",
    )
    assert record.family is ContractFamily.CRYPTO_PERPETUAL
    assert record.is_trading
    assert (record.symbol, record.pair) == ("BTCUSDT", "BTCUSDT")
    assert (record.base_asset, record.quote_asset, record.margin_asset) == ("BTC", "USDT", "USDT")
    assert record.tick_size == Decimal(raw["priceFilter"]["tickSize"])
    assert record.step_size == Decimal(raw["lotSizeFilter"]["qtyStep"])
    assert record.min_price == Decimal(raw["priceFilter"]["minPrice"])
    assert record.max_price == Decimal(raw["priceFilter"]["maxPrice"])
    assert record.min_notional == Decimal(raw["lotSizeFilter"]["minNotionalValue"])
    assert record.onboard_ms == int(raw["launchTime"])
    assert record.delivery_ms is None  # a perpetual's deliveryTime is "0"
    assert record.quantity_unit is QuantityUnit.BASE
    assert (record.contract_size, record.contract_value) == (None, None)


def test_the_risk_spec_maps_the_lot_filters_by_order_kind() -> None:
    raw = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
    )
    lots = raw["lotSizeFilter"]
    risk = by_symbol(page_of("instruments_linear_all_selected.json"))["BTCUSDT"].risk
    assert risk.key == InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    assert risk.quantity_unit is QuantityUnit.BASE
    assert risk.family is ContractFamily.CRYPTO_PERPETUAL
    assert risk.tick == Decimal(raw["priceFilter"]["tickSize"])
    assert risk.step == risk.market_step == Decimal(lots["qtyStep"])
    assert risk.min_qty == risk.market_min_qty == Decimal(lots["minOrderQty"])
    assert risk.max_qty == Decimal(lots["maxOrderQty"])
    assert risk.market_max_qty == Decimal(lots["maxMktOrderQty"])
    assert risk.market_max_qty < risk.max_qty  # LIVE: a MARKET order is capped lower
    assert risk.min_notional == Decimal(lots["minNotionalValue"])
    assert (risk.percent_price_up, risk.percent_price_down) == (None, None)
    assert (risk.contract_size, risk.contract_value, risk.position_control_side) == (
        None,
        None,
        None,
    )
    assert risk.status is SymbolStatus.TRADING
    assert risk.onboard_ms == int(raw["launchTime"])
    assert risk.as_of_utc_ns == START_UTC_NS


def test_the_leverage_filter_and_the_funding_bounds_are_kept() -> None:
    raw = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
    )
    btc = by_symbol(page_of("instruments_linear_all_selected.json"))["BTCUSDT"]
    assert btc.leverage.minimum == Decimal(raw["leverageFilter"]["minLeverage"])
    assert btc.leverage.maximum == Decimal(raw["leverageFilter"]["maxLeverage"])
    assert btc.leverage.step == Decimal(raw["leverageFilter"]["leverageStep"])
    assert btc.upper_funding_rate == Decimal(raw["upperFundingRate"])
    assert btc.lower_funding_rate == Decimal(raw["lowerFundingRate"])
    assert btc.lower_funding_rate is not None
    assert btc.lower_funding_rate < 0
    assert btc.post_only_max_qty == Decimal(raw["lotSizeFilter"]["postOnlyMaxOrderQty"])


def test_the_funding_interval_is_the_symbols_own_never_a_default() -> None:
    """Mutation M7-2: a parser that assumes 480 minutes goes RED on PUFFERUSDT and 0GUSDT."""
    instruments = by_symbol(page_of("instruments_linear_all_selected.json"))
    assert instruments["PUFFERUSDT"].funding_interval_min == 60
    assert instruments["RSRUSDT"].funding_interval_min == 60
    assert instruments["0GUSDT"].funding_interval_min == 240
    assert instruments["BTCUSDT"].funding_interval_min == 480


def test_a_perpetual_without_a_positive_funding_interval_is_skipped_not_defaulted() -> None:
    """SYNTHETIC: the captured PUFFERUSDT record with ``fundingInterval`` 0 and without it."""
    base = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "PUFFERUSDT"
    )
    for row in (
        {**base, "fundingInterval": 0},
        {k: v for k, v in base.items() if k != "fundingInterval"},
    ):
        page = parse_instruments_page(
            with_rows("instruments_linear_all_selected.json", [row]),
            category=LINEAR,
            as_of_utc_ns=START_UTC_NS,
        )
        assert (page.instruments, page.skipped_symbols) == ((), ("PUFFERUSDT",))


@pytest.mark.parametrize(
    ("symbol", "family"),
    [
        ("AALUSDT", ContractFamily.UNKNOWN),
        ("ARKKUSDT", ContractFamily.UNKNOWN),
        ("BZUSDT", ContractFamily.UNKNOWN),
        ("EURUSDUSDT", ContractFamily.UNKNOWN),
        ("BYDUSDT", ContractFamily.UNKNOWN),
        ("1000TAGUSDT", ContractFamily.CRYPTO_PERPETUAL),
        ("10000NEXUSDT", ContractFamily.CRYPTO_PERPETUAL),
        ("HAJIMIUSDT", ContractFamily.CRYPTO_PERPETUAL),
        ("ETHUSDT", ContractFamily.CRYPTO_PERPETUAL),
    ],
)
def test_the_family_is_the_coin_maps_crypto_only_on_bybit(
    symbol: str, family: ContractFamily
) -> None:
    """Answer Q1: stock, ETF, commodity and forex rows are listed and never traded."""
    instrument = by_symbol(page_of("instruments_linear_all_selected.json"))[symbol]
    assert instrument.family is family
    assert instrument.risk.family is family


def test_special_treatment_and_innovation_are_kept_apart() -> None:
    instruments = by_symbol(page_of("instruments_linear_all_selected.json"))
    assert instruments["10000NEXUSDT"].special_treatment
    assert instruments["1000TAGUSDT"].special_treatment
    assert instruments["1000TAGUSDT"].symbol_type == "innovation"
    assert not instruments["BTCUSDT"].special_treatment
    assert instruments["10000NEXUSDT"].coin_listing().special_treatment


@pytest.mark.parametrize(
    ("symbol", "base"),
    [
        ("SHIB1000USDT", "SHIB1000"),
        ("1000BONKUSDT", "1000BONK"),
        ("1000000BABYDOGEUSDT", "1000000BABYDOGE"),
        ("10000NEXUSDT", "10000NEX"),
    ],
)
def test_the_base_coin_keeps_its_multiplier_for_the_coin_map(symbol: str, base: str) -> None:
    instrument = by_symbol(page_of("instruments_linear_all_selected.json"))[symbol]
    assert instrument.record.base_asset == base
    listing = instrument.coin_listing()
    assert (listing.coin_text, listing.key) == (
        base,
        InstrumentKey(ContractVenue.BYBIT_LINEAR, symbol),
    )


def test_a_chinese_display_name_is_kept_and_the_symbol_stays_ascii() -> None:
    instruments = by_symbol(page_of("instruments_linear_all_selected.json"))
    assert instruments["HAJIMIUSDT"].display_name == "哈基米USDT"
    assert instruments["LONGXIAUSDT"].display_name == "龙虾USDT"
    assert all(symbol.isascii() for symbol in instruments)


def test_tokenized_gold_is_not_crypto_h_fv8() -> None:
    """H-FV8 (Q-FV-30): XAUTUSDT and PAXGUSDT have an EMPTY symbolType and stay out of
    CRYPTO_PERPETUAL. SYNTHETIC full records: the captured BTCUSDT record renamed (the selected
    capture holds no gold row; the projection's two real gold rows are checked above)."""
    base = next(
        r for r in raw_rows("instruments_linear_all_selected.json") if r["symbol"] == "BTCUSDT"
    )
    rows = [
        {**base, "symbol": f"{coin}USDT", "baseCoin": coin, "symbolType": ""}
        for coin in ("XAUT", "PAXG")
    ]
    page = parse_instruments_page(
        with_rows("instruments_linear_all_selected.json", rows),
        category=LINEAR,
        as_of_utc_ns=START_UTC_NS,
    )
    families = {instrument.symbol: instrument.family for instrument in page.instruments}
    assert families == {"XAUTUSDT": ContractFamily.UNKNOWN, "PAXGUSDT": ContractFamily.UNKNOWN}
    assert all(
        instrument.risk.underlying_type.value == "UNKNOWN" for instrument in page.instruments
    )


# --- delisted, empty and wrong answers --------------------------------------------------------


def test_the_closed_list_holds_no_instrument_and_names_each_reason() -> None:
    first = page_of("instruments_linear_closed_page1_selected.json")
    second = page_of("instruments_linear_closed_page2_cursor.json")
    assert first.instruments == second.instruments == ()
    reasons = {row.symbol: row.reason for row in (*first.excluded, *second.excluded)}
    assert reasons["STGUSDT"] is ExclusionReason.NOT_TRADING
    assert reasons["DATAOLD01USDT"] is ExclusionReason.NOT_TRADING  # PendingOpen
    assert reasons["ADAPERP"] is ExclusionReason.NOT_USDT
    assert reasons["BTCUSDT-01AUG25"] is ExclusionReason.NOT_PERPETUAL
    assert reasons["ZRCUSDT"] is ExclusionReason.NOT_TRADING
    assert first.next_cursor == "first%3D10000000AIDOGEUSDT%26last%3DXRPUSDT-26JUN26"
    assert second.next_cursor is None


def test_an_empty_answer_may_carry_an_empty_category() -> None:
    page = page_of("instruments_linear_delivering.json")
    assert (page.instruments, page.excluded, page.next_cursor) == ((), (), None)


def test_a_category_that_is_not_the_one_asked_for_is_refused() -> None:
    wrong = copy.deepcopy(payload("instruments_linear_page1_limit3.json"))
    wrong["result"]["category"] = "inverse"
    with pytest.raises(ParseFailure, match="wrong_category"):
        parse_instruments_page(wrong, category=LINEAR, as_of_utc_ns=START_UTC_NS)
    blank = copy.deepcopy(payload("instruments_linear_page1_limit3.json"))
    blank["result"]["category"] = ""
    with pytest.raises(ParseFailure, match="wrong_category"):
        parse_instruments_page(blank, category=LINEAR, as_of_utc_ns=START_UTC_NS)


def test_a_symbol_twice_in_one_page_fails_the_page() -> None:
    rows = raw_rows("instruments_linear_page1_limit3.json")
    with pytest.raises(ParseFailure, match="duplicate_symbol"):
        parse_instruments_page(
            with_rows("instruments_linear_page1_limit3.json", [rows[0], rows[0]]),
            category=LINEAR,
            as_of_utc_ns=START_UTC_NS,
        )


def test_an_unreadable_row_is_counted_and_an_admitted_one_named_as_skipped() -> None:
    """SYNTHETIC: a row that is not an object, a row without a symbol, and BTCUSDT whose tick size
    is a JSON number (Bybit sends text)."""
    rows = raw_rows("instruments_linear_all_selected.json")
    btc = copy.deepcopy(next(r for r in rows if r["symbol"] == "BTCUSDT"))
    btc["priceFilter"]["tickSize"] = 1
    nameless = {key: value for key, value in rows[0].items() if key != "symbol"}
    page = parse_instruments_page(
        with_rows("instruments_linear_all_selected.json", ["junk", nameless, btc, rows[1]]),
        category=LINEAR,
        as_of_utc_ns=START_UTC_NS,
    )
    assert [instrument.symbol for instrument in page.instruments] == [rows[1]["symbol"]]
    assert page.skipped_symbols == ("BTCUSDT",)
    assert page.rejected == 3
    assert len(page.samples) == 3
    assert any("priceFilter.tickSize" in sample for sample in page.samples)


def test_a_cursor_with_white_space_is_refused() -> None:
    bad = copy.deepcopy(payload("instruments_linear_page1_limit3.json"))
    bad["result"]["nextPageCursor"] = "first=a b"
    with pytest.raises(ParseFailure, match="not_a_cursor"):
        parse_instruments_page(bad, category=LINEAR, as_of_utc_ns=START_UTC_NS)


# --- the listing of a cursor walk -----------------------------------------------------------------


def test_the_pages_of_a_walk_make_one_listing_of_the_segment() -> None:
    pages = [
        page_of("instruments_linear_page1_limit3.json"),
        page_of("instruments_linear_page2_cursor.json"),
    ]
    listing = assemble_listing(pages, segment=ContractVenue.BYBIT_LINEAR, as_of_utc_ns=START_UTC_NS)
    symbols = ["0GUSDT", "1000000BABYDOGEUSDT", "1000000MOGUSDT", "10000NEXUSDT", "10000SATSUSDT"]
    assert [record.symbol for record in listing.listing.records] == symbols
    assert [spec.symbol for spec in listing.risk.specs] == symbols
    assert list(listing.instruments) == symbols
    assert dict(listing.excluded) == {"1000BONKPERP": ExclusionReason.NOT_USDT}
    assert listing.pages == 2
    assert listing.listing.venue is listing.risk.venue is ContractVenue.BYBIT_LINEAR
    assert listing.listing.fetched_utc_ns == START_UTC_NS
    assert len(listing.coin_listings()) == 5
    assert listing.listing.trading() == listing.listing.records


def test_a_symbol_on_two_pages_fails_the_listing() -> None:
    page = page_of("instruments_linear_page1_limit3.json")
    with pytest.raises(ParseFailure, match="duplicate_symbol"):
        assemble_listing(
            [page, page], segment=ContractVenue.BYBIT_LINEAR, as_of_utc_ns=START_UTC_NS
        )
    with pytest.raises(ParseFailure, match="no_page"):
        assemble_listing([], segment=ContractVenue.BYBIT_LINEAR, as_of_utc_ns=START_UTC_NS)


def test_an_instrument_of_another_segment_is_not_in_the_listing() -> None:
    page = page_of("instruments_linear_page1_limit3.json")
    listing = assemble_listing([page], segment=ContractVenue.OKX_SWAP, as_of_utc_ns=START_UTC_NS)
    assert listing.listing.records == ()
    assert set(listing.excluded.values()) == {ExclusionReason.OTHER_SEGMENT}


def test_a_skipped_symbol_counts_as_listed_without_a_record() -> None:
    rows = raw_rows("instruments_linear_page1_limit3.json")
    broken = copy.deepcopy(rows[0])
    broken["lotSizeFilter"]["qtyStep"] = "-1"
    page = parse_instruments_page(
        with_rows("instruments_linear_page1_limit3.json", [broken, rows[1]]),
        category=LINEAR,
        as_of_utc_ns=START_UTC_NS,
    )
    listing = assemble_listing(
        [page], segment=ContractVenue.BYBIT_LINEAR, as_of_utc_ns=START_UTC_NS
    )
    assert listing.listing.skipped_symbols == listing.risk.skipped_symbols == (rows[0]["symbol"],)
    assert listing.listing.get(rows[0]["symbol"]) is None
    assert rows[0]["symbol"] in listing.listing.listed_symbols
    assert listing.rejected == 1
