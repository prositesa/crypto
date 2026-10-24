"""What the REST market parsers refuse (Phase 3, task T8): bad shapes, bad numbers, bad rows.

Every case edits a CAPTURED body (see ``rest_data/README.md``) in one place and says what must
happen: the whole answer fails (``ParseFailure``), or one row is counted and left out while the
rest survives (G13: counted, at most three printable samples). A number must be the strict text
form ``[0-9]+(.[0-9]+)?`` (with ``-`` only where a sign is allowed).
"""

import copy
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import decoded
from trader.adapters.binance.parse_market_rest import (
    MAX_DECIMAL_CHARS,
    _decimal,
    _integer,
    parse_book_tickers_all,
    parse_depth_snapshot,
    parse_klines,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
)
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import MAX_INT64, MAX_SAMPLES

FETCHED = 1_791_619_800_000_000_000

BAD_NUMBERS = [
    "",
    " ",
    " 1",
    "1 ",
    "1.",
    ".5",
    "+1",
    "1e5",
    "1E5",
    "1_0",
    "0x10",
    "NaN",
    "nan",
    "Infinity",
    "-Infinity",
    "1,5",
    "١٢٣",  # Arabic-Indic digits
    chr(0xFF11) + chr(0xFF12),  # full-width digits
    "-1",  # a sign where none is allowed
    "1" * (MAX_DECIMAL_CHARS + 1),
    "1" * 41,  # more than 40 digits
    "0." + "0" * 31 + "1",  # a leading digit 32 places below the point
    1,
    1.5,
    True,
    None,
    ["1"],
    Decimal(1),
]
"""Texts and values that are not a plain unsigned number text."""


def _depth(**changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = decoded("depth_btcusd_perp_l5.json")
    body.update(changes)
    return body


# --- depth --------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_a_depth_level_with_a_bad_price_or_quantity_fails_the_snapshot(value: object) -> None:
    for index in (0, 1):
        body = _depth()
        body["bids"][0][index] = value
        with pytest.raises(ParseFailure):
            parse_depth_snapshot(body, symbol="BTCUSD_PERP", requested_limit=5)


@pytest.mark.parametrize(
    "changes",
    [
        {"lastUpdateId": True},
        {"lastUpdateId": "11781065259329"},
        {"lastUpdateId": -1},
        {"lastUpdateId": 1.5},
        {"lastUpdateId": MAX_INT64 + 1},
        {"E": None},
        {"T": "1791619500431"},
        {"bids": None},
        {"bids": {}},
        {"asks": "x"},
        {"bids": [["82714.3", "3547", "extra"]]},
        {"bids": [["82714.3"]]},
        {"bids": [["82714.3", "0"]]},  # a zero quantity has no place in a snapshot
        {"bids": [["0", "5"]]},  # a zero price
        {"bids": [["82714.3", "1"], ["82714.3", "2"]]},  # a price twice
        {"bids": [["82714.2", "1"], ["82714.3", "2"]]},  # not best first
        {"asks": [["82714.5", "1"], ["82714.4", "2"]]},  # not best first
        {"symbol": "ETHUSD_PERP"},  # the body names another symbol than the one asked for
    ],
)
def test_a_depth_body_of_the_wrong_shape_fails(changes: dict[str, Any]) -> None:
    with pytest.raises(ParseFailure):
        parse_depth_snapshot(_depth(**changes), symbol="BTCUSD_PERP", requested_limit=5)


@pytest.mark.parametrize("key", ["lastUpdateId", "E", "T", "bids", "asks"])
def test_a_depth_body_without_a_required_key_fails(key: str) -> None:
    body = _depth()
    del body[key]
    with pytest.raises(ParseFailure):
        parse_depth_snapshot(body, symbol="BTCUSD_PERP", requested_limit=5)


@pytest.mark.parametrize("body", [[], "x", 5, None, [{"lastUpdateId": 1}]])
def test_a_depth_body_that_is_not_an_object_fails(body: object) -> None:
    with pytest.raises(ParseFailure):
        parse_depth_snapshot(body, symbol="BTCUSD_PERP", requested_limit=5)


def test_a_side_with_more_levels_than_the_requested_limit_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_depth_snapshot(_depth(), symbol="BTCUSD_PERP", requested_limit=4)


def test_the_symbol_in_the_body_is_checked_only_when_there_is_one() -> None:
    body = decoded("depth_btcusdt_l100.json")  # a fapi body has no symbol
    assert "symbol" not in body
    parse_depth_snapshot(body, symbol="WHATEVERUSDT", requested_limit=100)


# --- klines -------------------------------------------------------------------------------------


def _rows() -> list[list[Any]]:
    rows: list[list[Any]] = decoded("klines_btcusdt_1m_last40.json")
    return rows


@pytest.mark.parametrize("slot", [1, 2, 3, 4, 5, 7, 9, 10])
@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_a_kline_number_that_is_not_a_plain_unsigned_text_fails_the_page(
    slot: int, value: object
) -> None:
    rows = _rows()
    rows[3][slot] = value
    with pytest.raises(ParseFailure):
        parse_klines(rows)


@pytest.mark.parametrize("slot", [0, 6, 8])
@pytest.mark.parametrize("value", [True, "1", "1791619200000", 1.5, -1, None, MAX_INT64 + 1])
def test_a_kline_time_or_count_that_is_not_an_integer_fails_the_page(
    slot: int, value: object
) -> None:
    rows = _rows()
    rows[3][slot] = value
    with pytest.raises(ParseFailure):
        parse_klines(rows)


@pytest.mark.parametrize("length", [0, 1, 6, 11, 13, 14])
def test_a_kline_row_must_have_exactly_twelve_slots(length: int) -> None:
    row = _rows()[3]
    changed = row[:length] if length < len(row) else [*row, *([0] * (length - len(row)))]
    rows = _rows()
    rows[3] = changed
    with pytest.raises(ParseFailure, match="12_slots"):
        parse_klines(rows)


@pytest.mark.parametrize("item", [None, 5, "x", {}, {"0": 1}])
def test_a_kline_row_that_is_not_an_array_fails(item: object) -> None:
    rows: list[Any] = _rows()
    rows[3] = item
    with pytest.raises(ParseFailure):
        parse_klines(rows)


def test_an_inconsistent_bar_fails_the_page() -> None:
    rows = _rows()
    rows[3][3] = "999999.0"  # a low above the high
    with pytest.raises(ParseFailure, match="inconsistent"):
        parse_klines(rows)
    rows = _rows()
    rows[3][6] = rows[3][0] - 1  # closes before it opens
    with pytest.raises(ParseFailure, match="inconsistent"):
        parse_klines(rows)


def test_klines_out_of_order_or_repeated_fail_the_page() -> None:
    rows = _rows()
    rows[3], rows[4] = rows[4], rows[3]
    with pytest.raises(ParseFailure, match="ascending"):
        parse_klines(rows)
    rows = _rows()
    rows[4] = rows[3]
    with pytest.raises(ParseFailure, match="ascending"):
        parse_klines(rows)


@pytest.mark.parametrize("body", [{}, {"code": -1121, "msg": "Invalid symbol."}, "x", None, 5])
def test_a_klines_answer_that_is_not_an_array_fails(body: object) -> None:
    with pytest.raises(ParseFailure):
        parse_klines(body)


def test_one_bad_row_fails_the_whole_page_a_gap_is_never_silent() -> None:
    rows = _rows()
    rows[10][1] = "x"
    with pytest.raises(ParseFailure):
        parse_klines(rows)


# --- bulk rows: bookTicker ----------------------------------------------------------------------


def _book(rows: list[Any]) -> Any:
    return parse_book_tickers_all(ContractVenue.USD_M, rows, FETCHED)


@pytest.mark.parametrize("key", ["bidPrice", "bidQty", "askPrice", "askQty"])
@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_a_book_row_with_a_bad_number_is_counted_and_left_out(key: str, value: object) -> None:
    rows = decoded("book_tickers_fapi.json")
    rows[2][key] = value
    parsed = _book(rows)
    assert parsed.rejected == 1
    assert parsed.value.rejected_rows == 1
    assert len(parsed.value.tops) == len(rows) - 1
    assert rows[2]["symbol"] not in {top.symbol for top in parsed.value.tops}
    assert len(parsed.samples) == 1


@pytest.mark.parametrize("key", ["symbol", "bidPrice", "bidQty", "askPrice", "askQty", "time"])
def test_a_book_row_without_a_field_is_counted_and_left_out(key: str) -> None:
    rows = decoded("book_tickers_fapi.json")
    del rows[1][key]
    parsed = _book(rows)
    assert parsed.rejected == 1
    assert len(parsed.value.tops) == len(rows) - 1


def test_a_book_row_without_last_update_id_is_left_out_because_the_reconcile_needs_it() -> None:
    rows = decoded("book_tickers_fapi.json")
    del rows[0]["lastUpdateId"]
    parsed = _book(rows)
    assert parsed.rejected == 1
    assert rows[0]["symbol"] not in {top.symbol for top in parsed.value.tops}


@pytest.mark.parametrize("value", [True, "11781065283009", -1, 1.5, None, MAX_INT64 + 1])
def test_a_book_row_with_a_bad_update_id_or_time_is_left_out(value: object) -> None:
    for key in ("lastUpdateId", "time"):
        rows = decoded("book_tickers_fapi.json")
        rows[0][key] = value
        assert _book(rows).rejected == 1


@pytest.mark.parametrize("row", [None, 5, "x", [], [1, 2]])
def test_a_book_row_that_is_not_an_object_is_counted(row: object) -> None:
    rows = decoded("book_tickers_fapi.json")
    rows.insert(1, row)
    parsed = _book(rows)
    assert parsed.rejected == 1
    assert len(parsed.value.tops) == len(rows) - 1


def test_a_second_row_of_a_symbol_is_counted_and_the_first_is_kept() -> None:
    rows = decoded("book_tickers_fapi.json")
    twin = dict(rows[0])
    twin["bidPrice"] = "1.0"
    rows.append(twin)
    parsed = _book(rows)
    assert parsed.rejected == 1
    first = next(top for top in parsed.value.tops if top.symbol == rows[0]["symbol"])
    assert first.bid == Decimal(rows[0]["bidPrice"])
    assert "duplicate_symbol" in parsed.samples[0]


def test_at_most_three_printable_samples_are_kept() -> None:
    rows = decoded("book_tickers_fapi.json")
    for index in range(8):
        rows[index]["bidPrice"] = f"bad\t{index}"
    parsed = _book(rows)
    assert parsed.rejected == 8
    assert len(parsed.samples) == MAX_SAMPLES == 3
    assert all(sample.isprintable() for sample in parsed.samples)
    assert all(len(sample) <= 80 for sample in parsed.samples)
    assert "bad" not in " ".join(parsed.samples)  # the value itself is never kept


@pytest.mark.parametrize("body", [[], {}, "x", None, 5, [None], [{"symbol": "X"}]])
def test_a_book_answer_with_no_usable_row_fails(body: object) -> None:
    with pytest.raises(ParseFailure):
        _book(body)  # type: ignore[arg-type]


def test_a_negative_price_is_not_a_price() -> None:
    rows = decoded("book_tickers_fapi.json")
    rows[0]["bidPrice"] = "-1.0"
    assert _book(rows).rejected == 1


# --- bulk rows: premiumIndex --------------------------------------------------------------------


def _marks(rows: Any) -> Any:
    return parse_mark_prices(ContractVenue.USD_M, rows, FETCHED)


@pytest.mark.parametrize("key", ["markPrice", "indexPrice"])
@pytest.mark.parametrize("value", BAD_NUMBERS)
def test_a_mark_row_with_a_bad_price_is_counted_and_left_out(key: str, value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[3][key] = value
    parsed = _marks(rows)
    assert parsed.rejected == 1
    assert len(parsed.value.ticks) == len(rows) - 1


@pytest.mark.parametrize("value", ["1e5", "NaN", " 1", "--1", "+1", 1, True])
def test_a_funding_rate_must_be_a_signed_plain_number_text(value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    assert _marks(rows).rejected == 1


@pytest.mark.parametrize("value", [None, ""])
def test_an_absent_or_empty_funding_rate_is_none_not_an_error(value: object) -> None:
    """T8 review F3: the package convention is that a missing, null or empty text is absent."""
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    parsed = _marks(rows)
    assert parsed.rejected == 0
    assert parsed.value.ticks[0].funding_rate is None
    assert len(parsed.value.ticks) == len(rows)  # the row was kept, not dropped


@pytest.mark.parametrize("value", [None, ""])
def test_an_absent_or_empty_estimated_settle_price_is_none_not_an_error(value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["estimatedSettlePrice"] = value
    parsed = _marks(rows)
    assert parsed.rejected == 0
    assert parsed.value.ticks[0].estimated_settle is None


def test_an_empty_text_in_both_optional_fields_of_a_delivery_row_keeps_the_row() -> None:
    """The live dapi body of a delivery contract: both fields empty, the row is still a mark."""
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = ""
    rows[0]["estimatedSettlePrice"] = ""
    parsed = _marks(rows)
    tick = parsed.value.ticks[0]
    assert (parsed.rejected, tick.funding_rate, tick.estimated_settle) == (0, None, None)
    assert tick.mark == Decimal(rows[0]["markPrice"])


@pytest.mark.parametrize("value", ["-0.00000480", "0.00010000", "0"])
def test_a_funding_rate_may_be_negative(value: str) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0]["lastFundingRate"] = value
    assert _marks(rows).value.ticks[0].funding_rate == Decimal(value)


def test_an_estimated_settle_price_is_optional_but_never_a_bad_number() -> None:
    rows = decoded("premium_index_fapi.json")
    del rows[0]["estimatedSettlePrice"]
    del rows[0]["lastFundingRate"]
    parsed = _marks(rows)
    assert parsed.rejected == 0
    assert parsed.value.ticks[0].estimated_settle is None
    assert parsed.value.ticks[0].funding_rate is None
    rows[1]["estimatedSettlePrice"] = "x"
    assert _marks(rows).rejected == 1


@pytest.mark.parametrize("key", ["symbol", "markPrice", "indexPrice", "nextFundingTime", "time"])
def test_a_mark_row_without_a_field_is_counted_and_left_out(key: str) -> None:
    rows = decoded("premium_index_fapi.json")
    del rows[2][key]
    assert _marks(rows).rejected == 1


@pytest.mark.parametrize("key", ["nextFundingTime", "time"])
@pytest.mark.parametrize("value", [True, "1", -1, 1.5, None])
def test_a_mark_row_with_a_bad_time_is_left_out(key: str, value: object) -> None:
    rows = decoded("premium_index_fapi.json")
    rows[0][key] = value
    assert _marks(rows).rejected == 1


def test_a_second_mark_row_of_a_symbol_is_counted_and_a_bulk_with_no_usable_row_fails() -> None:
    rows = decoded("premium_index_fapi.json")
    rows.append(copy.deepcopy(rows[0]))
    assert _marks(rows).rejected == 1
    bodies: list[object] = [[], {}, [None], "x", 5]
    for body in bodies:
        with pytest.raises(ParseFailure):
            _marks(body)


# --- exchangeInfo -------------------------------------------------------------------------------


def _symbol_entries() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    body: dict[str, Any] = decoded("exchange_info_fapi.json")
    entries: list[dict[str, Any]] = body["symbols"]
    return body, entries


def _drop_filter(entry: dict[str, Any], kind: str) -> None:
    entry["filters"] = [item for item in entry["filters"] if item["filterType"] != kind]


def test_a_symbol_that_cannot_be_read_is_skipped_but_named_and_still_counts_as_listed() -> None:
    body, entries = _symbol_entries()
    _drop_filter(entries[0], "PRICE_FILTER")  # a TRADING symbol (BTCUSDT)
    _drop_filter(entries[5], "LOT_SIZE")
    parsed = parse_listing(ContractVenue.USD_M, body, FETCHED)
    listing = parsed.value
    named = {entries[0]["symbol"], entries[5]["symbol"]}
    assert parsed.rejected == 2
    assert set(listing.skipped_symbols) == named
    assert listing.get(entries[0]["symbol"]) is None
    assert named <= listing.listed_symbols  # a cross-check against the live book keeps them
    assert len(listing.records) == len(entries) - 2
    assert len(parsed.samples) == 2
    assert all(entry_name in " ".join(parsed.samples) for entry_name in named)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e.pop("pair"),
        lambda e: e.pop("contractType"),
        lambda e: e.pop("status"),
        lambda e: e.pop("underlyingType"),
        lambda e: e.pop("baseAsset"),
        lambda e: e.pop("quoteAsset"),
        lambda e: e.pop("marginAsset"),
        lambda e: e.pop("filters"),
        lambda e: e.update(filters={}),
        lambda e: e.update(filters=["PRICE_FILTER"]),
        lambda e: e.update(filters=[*e["filters"], dict(e["filters"][0])]),  # a filter twice
        lambda e: e.update(baseAsset="btc"),  # an asset code is upper case
        lambda e: e.update(deliveryDate="soon"),
        lambda e: e.update(onboardDate=1.5),
        lambda e: e["filters"][0].update(tickSize="x"),
        lambda e: e["filters"][0].update(tickSize="-0.1"),
        lambda e: e["filters"][0].pop("minPrice"),
        lambda e: e["filters"][1].pop("stepSize"),
        lambda e: e.update(pair=5),
        lambda e: e.update(status=""),
    ],
)
def test_a_symbol_entry_with_a_missing_or_malformed_field_is_skipped(mutate: Any) -> None:
    body, entries = _symbol_entries()
    victim = entries[1]
    mutate(victim)
    parsed = parse_listing(ContractVenue.USD_M, body, FETCHED)
    assert parsed.rejected == 1
    assert parsed.value.skipped_symbols == (victim["symbol"],)
    assert victim["symbol"] in parsed.value.listed_symbols


def test_an_unknown_status_or_type_is_unknown_and_never_trading() -> None:
    body, entries = _symbol_entries()
    entries[0]["status"] = "SOMETHING_NEW"
    entries[1]["contractType"] = "PERPETUAL_DELIVERING_X"
    listing = parse_listing(ContractVenue.USD_M, body, FETCHED).value
    first, second = listing.records[0], listing.records[1]
    assert first.status.value == "UNKNOWN"
    assert not first.is_trading
    assert second.family.value == "UNKNOWN"


def test_a_coin_m_entry_without_a_contract_size_is_skipped() -> None:
    body = decoded("exchange_info_dapi.json")
    del body["symbols"][0]["contractSize"]
    parsed = parse_listing(ContractVenue.COIN_M, body, FETCHED)
    assert parsed.rejected == 1
    assert parsed.value.skipped_symbols == (body["symbols"][0]["symbol"],)


@pytest.mark.parametrize("value", [0, "0", -100, 1.5, True, "x", None])
def test_a_coin_m_contract_size_must_be_a_positive_number(value: object) -> None:
    body = decoded("exchange_info_dapi.json")
    body["symbols"][0]["contractSize"] = value
    assert parse_listing(ContractVenue.COIN_M, body, FETCHED).rejected == 1


def test_the_other_status_key_is_accepted_when_a_host_changes_its_name() -> None:
    """The host's own key wins; the other is a fallback, so a rename does not skip everything."""
    body = decoded("exchange_info_dapi.json")
    for entry in body["symbols"]:
        entry["status"] = entry.pop("contractStatus")
    parsed = parse_listing(ContractVenue.COIN_M, body, FETCHED)
    assert parsed.rejected == 0
    assert all(record.status_raw == "TRADING" for record in parsed.value.records)


def test_the_hosts_own_status_key_wins_over_the_other() -> None:
    body = decoded("exchange_info_dapi.json")
    body["symbols"][0]["status"] = "CLOSE"
    record = parse_listing(ContractVenue.COIN_M, body, FETCHED).value.records[0]
    assert record.status_raw == "TRADING"


def test_a_usd_m_entry_with_a_contract_size_ignores_it() -> None:
    body, entries = _symbol_entries()
    entries[0]["contractSize"] = 5
    record = parse_listing(ContractVenue.USD_M, body, FETCHED).value.records[0]
    assert record.contract_size is None


def test_a_missing_notional_filter_is_none_not_a_skip_on_a_usd_m_entry() -> None:
    body, entries = _symbol_entries()
    _drop_filter(entries[0], "MIN_NOTIONAL")
    _drop_filter(entries[0], "PERCENT_PRICE")
    parsed = parse_listing(ContractVenue.USD_M, body, FETCHED)
    assert parsed.rejected == 0
    record = parsed.value.records[0]
    assert (record.min_notional, record.percent_price_up, record.percent_price_down) == (
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b.pop("symbols"),
        lambda b: b.update(symbols={}),
        lambda b: b.update(symbols="x"),
        lambda b: b.update(symbols=[]),
        lambda b: b["symbols"].append(5),
        lambda b: b["symbols"].append({}),
        lambda b: b["symbols"].append({"symbol": ""}),
        lambda b: b["symbols"].append({"symbol": 5}),
        lambda b: b["symbols"].append({"symbol": "A" * 200}),
        lambda b: b["symbols"].append({"symbol": "BAD\tNAME"}),
        lambda b: b["symbols"].append(copy.deepcopy(b["symbols"][0])),  # a duplicate symbol
    ],
)
def test_an_exchange_info_answer_of_the_wrong_shape_fails(mutate: Any) -> None:
    body, _ = _symbol_entries()
    mutate(body)
    with pytest.raises(ParseFailure):
        parse_listing(ContractVenue.USD_M, body, FETCHED)


@pytest.mark.parametrize("body", [[], "x", None, 5])
def test_an_exchange_info_answer_that_is_not_an_object_fails(body: object) -> None:
    with pytest.raises(ParseFailure):
        parse_listing(ContractVenue.USD_M, body, FETCHED)


def test_a_listing_in_which_no_symbol_can_be_read_fails_instead_of_being_empty() -> None:
    body, entries = _symbol_entries()
    for entry in entries:
        _drop_filter(entry, "PRICE_FILTER")
    with pytest.raises(ParseFailure, match="none_parsed"):
        parse_listing(ContractVenue.USD_M, body, FETCHED)


def test_the_fetched_time_must_be_positive() -> None:
    with pytest.raises(ParseFailure):
        parse_listing(ContractVenue.USD_M, decoded("exchange_info_fapi.json"), 0)


# --- tradingSchedule ----------------------------------------------------------------------------


def _schedule() -> dict[str, Any]:
    return decoded("trading_schedule.json")  # type: ignore[no-any-return]


def test_an_unknown_group_key_is_counted_and_skipped() -> None:
    body = _schedule()
    body["marketSchedules"]["BONDS"] = copy.deepcopy(body["marketSchedules"]["EQUITY"])
    parsed = parse_trading_schedule(body, FETCHED)
    total = sum(len(g["sessions"]) for key, g in body["marketSchedules"].items() if key != "BONDS")
    assert len(parsed.value.sessions) == total
    assert parsed.rejected == len(body["marketSchedules"]["BONDS"]["sessions"])
    assert len(parsed.samples) == MAX_SAMPLES


def test_an_unknown_session_type_is_unknown_and_never_no_trading() -> None:
    body = _schedule()
    body["marketSchedules"]["EQUITY"]["sessions"][0]["type"] = "HALTED"
    parsed = parse_trading_schedule(body, FETCHED)
    unknown = [s for s in parsed.value.sessions if s.session_type.value == "UNKNOWN"]
    assert len(unknown) == 1
    assert not unknown[0].is_no_trading
    assert parsed.rejected == 0


@pytest.mark.parametrize(
    "change",
    [
        {"startTime": "1"},
        {"startTime": True},
        {"endTime": None},
        {"startTime": 2_000_000_000_000, "endTime": 1_000_000_000_000},  # starts after it ends
        {"startTime": -1},
    ],
)
def test_a_session_that_cannot_be_read_is_counted_and_left_out(change: dict[str, Any]) -> None:
    body = _schedule()
    body["marketSchedules"]["FX"]["sessions"][0].update(change)
    parsed = parse_trading_schedule(body, FETCHED)
    assert parsed.rejected == 1
    assert len(parsed.value.sessions) == 146


def test_a_group_without_a_session_list_is_counted_and_the_others_survive() -> None:
    body = _schedule()
    body["marketSchedules"]["FX"] = {"sessions": "none"}
    body["marketSchedules"]["EQUITY"] = 5
    parsed = parse_trading_schedule(body, FETCHED)
    assert parsed.rejected == 2
    assert {s.group.value for s in parsed.value.sessions} == {
        "COMMODITY",
        "KR_EQUITY",
        "HK_EQUITY",
        "CN_EQUITY",
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b.pop("marketSchedules"),
        lambda b: b.update(marketSchedules=[]),
        lambda b: b.update(marketSchedules={}),
        lambda b: b.update(marketSchedules={"EQUITY": {"sessions": []}}),
        lambda b: b.update(updateTime="soon"),
        lambda b: b.update(updateTime=1.5),
    ],
)
def test_a_schedule_of_the_wrong_shape_fails(mutate: Any) -> None:
    body = _schedule()
    mutate(body)
    with pytest.raises(ParseFailure):
        parse_trading_schedule(body, FETCHED)


def test_a_schedule_without_an_update_time_is_accepted() -> None:
    body = _schedule()
    del body["updateTime"]
    assert parse_trading_schedule(body, FETCHED).value.update_ms is None


# --- boundary survivors of the chunk B mutation sweep (T8-12, T8-15) ---------------------------


def test_t8_12_a_number_text_of_exactly_the_maximum_length_is_read_and_one_more_is_not() -> None:
    assert MAX_DECIMAL_CHARS == 64
    exact = "0" * 30 + "5" + "." + "0" * 20 + "5" * 12  # 31 + 1 + 32 = 64 characters
    assert len(exact) == 64
    assert _decimal(exact, "price") == Decimal(exact)
    with pytest.raises(ParseFailure):
        _decimal("0" + exact, "price")  # 65 characters


def test_t8_15_the_largest_int64_is_an_integer_and_the_next_one_is_not() -> None:
    assert _integer(2**63 - 1, "time") == 2**63 - 1
    assert _integer(0, "time") == 0
    for bad in (2**63, -1, True, 1.0, "1"):
        with pytest.raises(ParseFailure):
            _integer(bad, "time")
