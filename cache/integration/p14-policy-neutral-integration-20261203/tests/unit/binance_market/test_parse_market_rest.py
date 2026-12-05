"""Golden parses of the REST market answers (Phase 3, task T8) from CAPTURED bodies of both hosts.

The bodies are the unedited rows of the public answers of 2026-10-10 (see ``rest_data/README.md``).
Each test either compares the parsed value with the raw JSON field by field, with code that is
independent of the parser, or pins a number that was read off the capture by hand. The rejections
and the strictness of the number form are in ``test_parse_market_rest_rejections.py``.
"""

import dataclasses
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from tests.unit.binance_market.rest_support import (
    DATA_DIR,
    FORMING_CLOSE_MS,
    FORMING_OPEN_MS,
    KNOWN_FIXTURES,
    MAX_DATA_BYTES,
    README,
    decoded,
)
from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all,
    parse_depth_snapshot,
    parse_klines,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
)
from trader_domain.contract_family import ContractFamily, ContractVenue, SessionGroup
from trader_domain.market_models import DataSource, SessionType
from trader_domain.order_book import BookState, LocalOrderBook, SyncOutcome

FETCHED = 1_791_619_800_000_000_000
"""2026-10-10 08:10:00 UTC in nanoseconds: when the listing was 'read' in these tests."""
FROZEN_SERVER_TIME_FAPI = 1_791_530_164_011
FROZEN_SERVER_TIME_DAPI = 1_791_530_164_015


# --- the fixtures themselves --------------------------------------------------------------------


def test_every_fixture_is_described_in_the_readme_and_the_total_is_small() -> None:
    text = README.read_text(encoding="utf-8")
    for name in KNOWN_FIXTURES - {README.name}:
        assert f"`{name}`" in text, name
    total = sum(path.stat().st_size for path in DATA_DIR.iterdir() if path.is_file())
    assert total <= MAX_DATA_BYTES
    assert "CAPTURED" in text
    assert "SYNTHETIC" in text  # the README says these files are NOT synthetic


# --- exchangeInfo: USD-M ------------------------------------------------------------------------


def _filter(entry: dict[str, Any], kind: str) -> dict[str, Any] | None:
    found = [item for item in entry["filters"] if item["filterType"] == kind]
    return found[0] if found else None


def test_the_usd_m_listing_equals_the_raw_rows_field_by_field() -> None:
    body = decoded("exchange_info_fapi.json")
    parsed = parse_listing(ContractVenue.USD_M, body, FETCHED)
    listing = parsed.value
    assert parsed.rejected == 0
    assert parsed.samples == ()
    assert listing.skipped_symbols == ()
    assert [record.symbol for record in listing.records] == [e["symbol"] for e in body["symbols"]]
    for entry, record in zip(body["symbols"], listing.records, strict=True):
        price, lot = _filter(entry, "PRICE_FILTER"), _filter(entry, "LOT_SIZE")
        notional, percent = _filter(entry, "MIN_NOTIONAL"), _filter(entry, "PERCENT_PRICE")
        assert price is not None
        assert lot is not None
        assert record.venue is ContractVenue.USD_M
        assert record.pair == entry["pair"]
        assert record.contract_type_raw == entry["contractType"]
        assert record.status_raw == entry["status"]
        assert record.underlying_raw == entry["underlyingType"]
        assert (record.base_asset, record.quote_asset, record.margin_asset) == (
            entry["baseAsset"],
            entry["quoteAsset"],
            entry["marginAsset"],
        )
        assert record.tick_size == Decimal(price["tickSize"])
        assert record.min_price == Decimal(price["minPrice"])
        assert record.max_price == Decimal(price["maxPrice"])
        assert record.step_size == Decimal(lot["stepSize"])
        assert record.delivery_ms == entry["deliveryDate"]
        assert record.onboard_ms == entry["onboardDate"]
        assert record.contract_size is None
        assert notional is not None
        assert record.min_notional == Decimal(notional["notional"])
        assert percent is not None
        assert record.percent_price_up == Decimal(percent["multiplierUp"])
        assert record.percent_price_down == Decimal(percent["multiplierDown"])


def test_the_usd_m_listing_is_classified_into_the_four_families_by_the_exchanges_words() -> None:
    listing = parse_listing(ContractVenue.USD_M, decoded("exchange_info_fapi.json"), FETCHED).value
    counts: dict[ContractFamily, int] = {}
    for record in listing.records:
        counts[record.family] = counts.get(record.family, 0) + 1
    assert counts == {
        ContractFamily.CRYPTO_PERPETUAL: 19,
        ContractFamily.TRADIFI_PERPETUAL: 12,
        ContractFamily.QUARTERLY_DELIVERY: 4,
    }
    btc = listing.get("BTCUSDT")
    assert btc is not None
    assert (btc.tick_size, btc.step_size, btc.min_notional) == (
        Decimal("0.10"),
        Decimal("0.001"),
        Decimal(50),
    )
    assert btc.percent_price_up == Decimal("1.0500")
    assert btc.delivery_ms == 4_133_404_800_000  # the far-future sentinel of a live perpetual


def test_statuses_and_special_symbols_of_the_usd_m_listing() -> None:
    listing = parse_listing(ContractVenue.USD_M, decoded("exchange_info_fapi.json"), FETCHED).value
    pending, settling = listing.get("GAIBUSDT"), listing.get("DEFIUSDT")
    assert pending is not None
    assert settling is not None
    assert (pending.status_raw, pending.is_trading) == ("PENDING_TRADING", False)
    assert (settling.status_raw, settling.is_trading) == ("SETTLING", False)
    assert settling.underlying_raw == "INDEX"
    quarterly = listing.get("BTCUSDT_261225")
    assert quarterly is not None
    assert quarterly.family is ContractFamily.QUARTERLY_DELIVERY
    assert quarterly.delivery_ms == 1_798_185_600_000
    long_name = listing.get("LGELECTRONICSUSDT")
    assert long_name is not None
    assert len("LGELECTRONICSUSDT") == 17
    assert long_name.session_group is SessionGroup.KR_EQUITY
    other_quote = listing.get("ETHBTC")
    assert other_quote is not None
    assert (other_quote.quote_asset, other_quote.family) == ("BTC", ContractFamily.CRYPTO_PERPETUAL)


def test_the_five_chinese_named_symbols_are_read_as_they_are() -> None:
    body = decoded("exchange_info_fapi.json")
    listing = parse_listing(ContractVenue.USD_M, body, FETCHED).value
    chinese = [name for name in listing.listed_symbols if not name.isascii()]
    assert sorted(chinese) == sorted(
        ["币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT"]
    )
    record = listing.get("币安人生USDT")
    assert record is not None
    assert record.pair == "币安人生USDT"
    assert record.base_asset == "币安人生"


def test_the_body_carries_the_undocumented_keys_and_the_parser_ignores_them() -> None:
    body = decoded("exchange_info_fapi.json")
    entry = body["symbols"][0]
    assert {"permissionSets", "maxMoveOrderLimit"} <= set(entry)
    assert "POSITION_RISK_CONTROL" in {item["filterType"] for item in entry["filters"]}
    assert "futuresType" in body
    parse_listing(ContractVenue.USD_M, body, FETCHED)  # no failure, nothing skipped


def test_the_server_time_of_the_body_is_a_frozen_stamp_and_is_not_used() -> None:
    for name, venue, frozen in (
        ("exchange_info_fapi.json", ContractVenue.USD_M, FROZEN_SERVER_TIME_FAPI),
        ("exchange_info_dapi.json", ContractVenue.COIN_M, FROZEN_SERVER_TIME_DAPI),
    ):
        body = decoded(name)
        assert body["serverTime"] == frozen  # about 25 hours before the capture (LIVE)
        listing = parse_listing(venue, body, FETCHED).value
        assert listing.fetched_utc_ns == FETCHED
        assert frozen * 1_000_000 != listing.fetched_utc_ns
        assert "server_time_ms" not in type(listing).model_fields


# --- exchangeInfo: COIN-M -----------------------------------------------------------------------


def test_the_coin_m_listing_reads_contract_status_and_contract_size() -> None:
    body = decoded("exchange_info_dapi.json")
    parsed = parse_listing(ContractVenue.COIN_M, body, FETCHED)
    listing = parsed.value
    assert parsed.rejected == 0
    assert len(listing.records) == 30
    assert all("status" not in entry for entry in body["symbols"])
    assert all(
        "MIN_NOTIONAL" not in {f["filterType"] for f in e["filters"]} for e in body["symbols"]
    )
    for entry, record in zip(body["symbols"], listing.records, strict=True):
        assert record.venue is ContractVenue.COIN_M
        assert record.status_raw == entry["contractStatus"]
        assert record.contract_size == Decimal(entry["contractSize"])
        assert record.min_notional is None
        assert record.is_inverse
        assert record.quote_asset == "USD"
        assert record.margin_asset == record.base_asset  # margined in the coin


def test_the_coin_m_contract_sizes_and_families() -> None:
    listing = parse_listing(ContractVenue.COIN_M, decoded("exchange_info_dapi.json"), FETCHED).value
    sizes = {record.symbol: record.contract_size for record in listing.records}
    assert sizes["BTCUSD_PERP"] == Decimal(100)
    assert sizes["BTCUSD_261225"] == Decimal(100)
    assert sizes["ETHUSD_PERP"] == Decimal(10)
    assert {size for symbol, size in sizes.items() if not symbol.startswith("BTC")} == {Decimal(10)}
    assert len(listing.by_family(ContractFamily.COIN_M_PERPETUAL)) == 20
    assert len(listing.by_family(ContractFamily.COIN_M_DELIVERY)) == 10
    assert len(listing.trading()) == 30
    btc = listing.get("BTCUSD_PERP")
    assert btc is not None
    assert (btc.pair, btc.tick_size, btc.step_size) == ("BTCUSD", Decimal("0.1"), Decimal(1))
    # 257 contracts at 82714.4 with contract size 100: 0.31070768 coin (LIVE, truncated).
    assert btc.coin_value(Decimal("82714.4"), Decimal(257)) == Decimal("0.31070768")


# --- depth --------------------------------------------------------------------------------------


def test_the_usd_m_depth_snapshot_equals_the_raw_levels() -> None:
    body = decoded("depth_btcusdt_l100.json")
    snapshot = parse_depth_snapshot(body, symbol="BTCUSDT", requested_limit=100)
    assert snapshot.last_update_id == body["lastUpdateId"] == 11_781_051_798_706
    assert (snapshot.event_ms, snapshot.tx_ms) == (body["E"], body["T"])
    assert snapshot.requested_limit == 100
    assert snapshot.bids == tuple((Decimal(p), Decimal(q)) for p, q in body["bids"])
    assert snapshot.asks == tuple((Decimal(p), Decimal(q)) for p, q in body["asks"])
    assert (len(snapshot.bids), len(snapshot.asks)) == (100, 100)
    assert snapshot.bids[0] == (Decimal("82763.80"), Decimal("14.439"))


def test_the_coin_m_depth_carries_symbol_and_pair_and_integer_contract_quantities() -> None:
    body = decoded("depth_btcusd_perp_l5.json")
    assert (body["symbol"], body["pair"]) == ("BTCUSD_PERP", "BTCUSD")
    snapshot = parse_depth_snapshot(body, symbol="BTCUSD_PERP", requested_limit=5)
    assert snapshot.bids[0] == (Decimal("82714.3"), Decimal(3547))
    assert snapshot.asks[0] == (Decimal("82714.4"), Decimal(407))
    assert all(quantity == quantity.to_integral_value() for _, quantity in snapshot.bids)


def test_a_quarterly_depth_parses() -> None:
    snapshot = parse_depth_snapshot(
        decoded("depth_btcusdt_261225_l5.json"), symbol="BTCUSDT_261225", requested_limit=5
    )
    assert (len(snapshot.bids), len(snapshot.asks)) == (5, 5)


def test_an_expired_contract_answers_an_empty_but_valid_snapshot() -> None:
    body = decoded("depth_btcusd_260925_expired.json")
    assert body["bids"] == [] == body["asks"]
    snapshot = parse_depth_snapshot(body, symbol="BTCUSD_260925", requested_limit=1000)
    assert (snapshot.bids, snapshot.asks) == ((), ())
    assert snapshot.last_update_id == 11_653_973_705_078


def test_the_snapshot_remembers_the_limit_so_a_thin_book_comes_out_complete() -> None:
    """Hand-off H2-F6: NAVERUSDT has 112 bids and 204 asks, fewer than the 1000 asked for."""
    body = decoded("depth_naverusdt_thin_l1000.json")
    snapshot = parse_depth_snapshot(body, symbol="NAVERUSDT", requested_limit=1000)
    assert (len(snapshot.bids), len(snapshot.asks)) == (112, 204)
    assert snapshot.requested_limit == 1000
    book = LocalOrderBook("NAVERUSDT", max_buffer_events=100, min_levels=10)
    assert book.load_snapshot(snapshot) is SyncOutcome.SEEDED
    view = book.view(None)
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (True, True)
    assert (view.bid_frontier, view.ask_frontier) == (None, None)
    # The same levels with the limit forgotten read as cut off at the worst price.
    forgotten = dataclasses.replace(snapshot, requested_limit=None)
    other = LocalOrderBook("NAVERUSDT", max_buffer_events=100, min_levels=10)
    assert other.load_snapshot(forgotten) is SyncOutcome.SEEDED
    other_view = other.view(None)
    assert other_view is not None
    assert (other_view.complete_bid, other_view.complete_ask) == (False, False)
    assert other.state is BookState.SEEDED


def test_a_full_book_is_cut_off_at_its_worst_price() -> None:
    body = decoded("depth_btcusdt_l100.json")
    book = LocalOrderBook("BTCUSDT", max_buffer_events=100, min_levels=10)
    book.load_snapshot(parse_depth_snapshot(body, symbol="BTCUSDT", requested_limit=100))
    view = book.view(None)
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (False, False)


# --- klines -------------------------------------------------------------------------------------


def test_the_usd_m_klines_equal_the_raw_rows_and_end_in_the_forming_bar() -> None:
    rows = decoded("klines_btcusdt_1m_last40.json")
    bars = parse_klines(rows)
    assert len(bars) == 40
    for row, bar in zip(rows, bars, strict=True):
        assert bar.open_time_ms == row[0]
        assert (bar.open, bar.high, bar.low, bar.close) == tuple(Decimal(x) for x in row[1:5])
        assert bar.volume == Decimal(row[5])
        assert bar.close_time_ms == row[6]
        assert bar.quote_volume == Decimal(row[7])
        assert bar.trades == row[8]
        assert bar.taker_buy_volume == Decimal(row[9])
        assert bar.taker_buy_quote_volume == Decimal(row[10])
    assert [bar.close_time_ms - bar.open_time_ms for bar in bars] == [59_999] * 40
    assert bars[-1].open_time_ms == FORMING_OPEN_MS
    assert bars[-1].close_time_ms == FORMING_CLOSE_MS  # still in the future when it was fetched


def test_the_coin_m_klines_have_contract_volumes_and_coin_quote_volumes() -> None:
    bars = parse_klines(decoded("klines_btcusd_perp_1m_l3.json"))
    assert len(bars) == 3
    assert bars[0].volume == Decimal(1675)
    assert bars[0].quote_volume == Decimal("2.02562247")
    assert bars[0].trades == 27


def test_the_klines_of_an_expired_contract_parse() -> None:
    bars = parse_klines(decoded("klines_btcusd_260925_1d_expired.json"))
    assert [bar.close_time_ms - bar.open_time_ms for bar in bars] == [86_399_999] * 2


def test_an_empty_klines_answer_is_no_bars_and_not_an_error() -> None:
    assert parse_klines([]) == ()


# --- bookTicker ---------------------------------------------------------------------------------


def test_the_usd_m_book_tickers_equal_the_raw_rows() -> None:
    rows = decoded("book_tickers_fapi.json")
    parsed = parse_book_tickers_all(ContractVenue.USD_M, rows, FETCHED)
    batch = parsed.value
    assert (parsed.rejected, batch.rejected_rows, parsed.samples) == (0, 0, ())
    assert (batch.venue, batch.fetched_utc_ns) == (ContractVenue.USD_M, FETCHED)
    assert [top.symbol for top in batch.tops] == [row["symbol"] for row in rows]
    for row, top in zip(rows, batch.tops, strict=True):
        assert top.bid == Decimal(row["bidPrice"])
        assert top.bid_qty == Decimal(row["bidQty"])
        assert top.ask == Decimal(row["askPrice"])
        assert top.ask_qty == Decimal(row["askQty"])
        assert top.update_id == row["lastUpdateId"]
        assert top.event_ms == top.tx_ms == row["time"]
        assert top.source is DataSource.REST
        assert top.venue_tag is None


def test_expired_delivery_rows_parse_and_are_one_sided() -> None:
    batch = parse_book_tickers_all(
        ContractVenue.USD_M, decoded("book_tickers_fapi.json"), FETCHED
    ).value
    by_symbol = {top.symbol: top for top in batch.tops}
    one_sided = sorted(top.symbol for top in batch.tops if not top.is_two_sided)
    assert one_sided == ["BTCUSDT_260925", "ETHUSDT_260925"]
    assert by_symbol["BTCUSDT_260925"].bid == 0
    assert by_symbol["BTCUSDT_260925"].ask == Decimal("89550.0")
    assert by_symbol["ETHUSDT_260925"].ask == 0
    assert by_symbol["BTCUSDT"].is_two_sided
    assert by_symbol["BTCUSDT"].spread_bps is not None


def test_the_chinese_named_symbols_are_in_the_book_tickers() -> None:
    batch = parse_book_tickers_all(
        ContractVenue.USD_M, decoded("book_tickers_fapi.json"), FETCHED
    ).value
    assert {top.symbol for top in batch.tops if not top.symbol.isascii()} == {
        "币安人生USDT",
        "我踏马来了USDT",
        "龙虾USDT",
        "牛来USDT",
        "哈基米USDT",
    }


def test_the_coin_m_book_tickers_have_pairs_that_are_ignored_and_expired_zero_rows() -> None:
    rows = decoded("book_tickers_dapi.json")
    assert all("pair" in row for row in rows)
    batch = parse_book_tickers_all(ContractVenue.COIN_M, rows, FETCHED).value
    assert len(batch.tops) == 35
    assert batch.venue is ContractVenue.COIN_M
    assert sorted(top.symbol for top in batch.tops if not top.is_two_sided) == [
        "BNBUSD_260925",
        "BTCUSD_260925",
        "ETHUSD_260925",
    ]
    perp = next(top for top in batch.tops if top.symbol == "BTCUSD_PERP")
    assert perp.bid_qty == Decimal(619)  # integer contracts


def test_a_single_symbol_book_ticker_object_and_a_one_row_array_are_both_accepted() -> None:
    row = decoded("book_tickers_fapi.json")[0]
    as_object = parse_book_tickers_all(ContractVenue.USD_M, row, FETCHED).value
    as_array = parse_book_tickers_all(ContractVenue.USD_M, [row], FETCHED).value
    assert as_object.tops == as_array.tops
    assert len(as_object.tops) == 1


# --- premiumIndex -------------------------------------------------------------------------------


def test_the_usd_m_mark_prices_equal_the_raw_rows() -> None:
    rows = decoded("premium_index_fapi.json")
    parsed = parse_mark_prices(ContractVenue.USD_M, rows, FETCHED)
    batch = parsed.value
    assert (parsed.rejected, batch.rejected_rows) == (0, 0)
    assert [tick.symbol for tick in batch.ticks] == [row["symbol"] for row in rows]
    for row, tick in zip(rows, batch.ticks, strict=True):
        assert tick.mark == Decimal(row["markPrice"])
        assert tick.index == Decimal(row["indexPrice"])
        assert tick.estimated_settle == Decimal(row["estimatedSettlePrice"])
        assert tick.funding_rate == Decimal(row["lastFundingRate"])
        assert tick.next_funding_ms == row["nextFundingTime"]
        assert tick.event_ms == row["time"]
        assert tick.source is DataSource.REST
        assert tick.venue_tag is None


def test_delivery_contracts_have_no_funding_and_that_is_normal() -> None:
    batch = parse_mark_prices(
        ContractVenue.USD_M, decoded("premium_index_fapi.json"), FETCHED
    ).value
    by_symbol = {tick.symbol: tick for tick in batch.ticks}
    for symbol in ("BTCUSDT_261225", "BTCUSDT_270326"):
        assert by_symbol[symbol].next_funding_ms == 0
        assert by_symbol[symbol].funding_rate == 0
    assert by_symbol["BTCUSDT"].funding_rate == Decimal("-0.00000480")  # signed
    assert by_symbol["BTCUSDT"].next_funding_ms == 1_791_648_000_000


def test_ghost_rows_of_symbols_that_are_not_listed_parse_and_the_hub_filters_them() -> None:
    batch = parse_mark_prices(
        ContractVenue.USD_M, decoded("premium_index_fapi.json"), FETCHED
    ).value
    listing = parse_listing(ContractVenue.USD_M, decoded("exchange_info_fapi.json"), FETCHED).value
    symbols = {tick.symbol for tick in batch.ticks}
    assert {"EOSUSDT", "FRONTUSDT", "MATICUSDT"} <= symbols
    assert not {"EOSUSDT", "FRONTUSDT", "MATICUSDT"} & listing.listed_symbols
    pufa = next(tick for tick in batch.ticks if tick.symbol == "PUFFERUSDT")
    assert pufa.estimated_settle == 0  # a zero estimated settle price is carried, not judged


def test_a_single_mark_price_is_an_object_on_fapi_and_an_array_on_dapi() -> None:
    fapi = decoded("premium_index_fapi_single.json")
    dapi = decoded("premium_index_dapi_single.json")
    assert isinstance(fapi, dict)
    assert isinstance(dapi, list)
    one = parse_mark_prices(ContractVenue.USD_M, fapi, FETCHED).value
    two = parse_mark_prices(ContractVenue.COIN_M, dapi, FETCHED).value
    assert [tick.symbol for tick in one.ticks] == ["BTCUSDT"]
    assert [tick.symbol for tick in two.ticks] == ["BTCUSD_PERP"]


def test_the_coin_m_mark_prices_are_an_array_with_pairs() -> None:
    rows = decoded("premium_index_dapi.json")
    assert all("pair" in row for row in rows)
    batch = parse_mark_prices(ContractVenue.COIN_M, rows, FETCHED).value
    assert len(batch.ticks) == 30
    delivery = [tick for tick in batch.ticks if tick.next_funding_ms == 0]
    assert len(delivery) == 10  # the ten quarterlies
    assert all(tick.funding_rate == 0 for tick in delivery)


# --- tradingSchedule ----------------------------------------------------------------------------


def test_the_trading_schedule_has_the_six_groups_and_their_sessions() -> None:
    body = decoded("trading_schedule.json")
    parsed = parse_trading_schedule(body, FETCHED)
    schedule = parsed.value
    assert (parsed.rejected, parsed.samples) == (0, ())
    assert schedule.fetched_utc_ns == FETCHED
    assert schedule.update_ms == body["updateTime"] == 1_791_618_360_784
    assert set(body["marketSchedules"]) == {
        "EQUITY",
        "COMMODITY",
        "KR_EQUITY",
        "HK_EQUITY",
        "CN_EQUITY",
        "FX",
    }
    assert len(schedule.sessions) == sum(
        len(group["sessions"]) for group in body["marketSchedules"].values()
    )
    assert {session.group for session in schedule.sessions} == {
        SessionGroup.EQUITY,
        SessionGroup.COMMODITY,
        SessionGroup.KR_EQUITY,
        SessionGroup.HK_EQUITY,
        SessionGroup.CN_EQUITY,
        SessionGroup.FX,
    }
    assert {session.session_type for session in schedule.sessions} == {
        SessionType.PRE_MARKET,
        SessionType.REGULAR,
        SessionType.AFTER_MARKET,
        SessionType.OVERNIGHT,
        SessionType.NO_TRADING,
    }


def test_every_group_is_closed_at_the_moment_of_the_capture_a_saturday() -> None:
    schedule = parse_trading_schedule(decoded("trading_schedule.json"), FETCHED).value
    moment_ms = 1_791_619_800_000  # 2026-10-10 08:10 UTC
    for group in (
        SessionGroup.EQUITY,
        SessionGroup.COMMODITY,
        SessionGroup.KR_EQUITY,
        SessionGroup.HK_EQUITY,
        SessionGroup.CN_EQUITY,
        SessionGroup.FX,
    ):
        state = schedule.state_at(group, moment_ms)
        assert state is not None, group
        assert state.is_no_trading, group


def test_the_sessions_keep_the_order_of_the_answer() -> None:
    body = decoded("trading_schedule.json")
    schedule = parse_trading_schedule(body, FETCHED).value
    first_group = next(iter(body["marketSchedules"]))
    first = body["marketSchedules"][first_group]["sessions"][0]
    assert schedule.sessions[0].group is SessionGroup(first_group)
    assert (schedule.sessions[0].start_ms, schedule.sessions[0].end_ms) == (
        first["startTime"],
        first["endTime"],
    )


def _floats_in(value: object) -> list[str]:
    """The paths of every float inside a parsed value (dataclasses, models, tuples, mappings)."""
    found: list[str] = []
    if isinstance(value, float):
        found.append("float")
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            found += _floats_in(getattr(value, field.name))
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            found += _floats_in(getattr(value, name))
    elif isinstance(value, tuple | list):
        for item in value:
            found += _floats_in(item)
    elif isinstance(value, dict):
        for item in value.values():
            found += _floats_in(item)
    return found


def test_no_parsed_value_holds_a_float() -> None:
    """Money is Decimal everywhere (G4): walk every kind of parsed value for a float."""
    parsed: list[object] = [
        parse_listing(ContractVenue.USD_M, decoded("exchange_info_fapi.json"), FETCHED).value,
        parse_listing(ContractVenue.COIN_M, decoded("exchange_info_dapi.json"), FETCHED).value,
        parse_depth_snapshot(
            decoded("depth_btcusdt_l100.json"), symbol="BTCUSDT", requested_limit=100
        ),
        parse_klines(decoded("klines_btcusdt_1m_last40.json")),
        parse_book_tickers_all(
            ContractVenue.USD_M, decoded("book_tickers_fapi.json"), FETCHED
        ).value,
        parse_mark_prices(ContractVenue.USD_M, decoded("premium_index_fapi.json"), FETCHED).value,
        parse_trading_schedule(decoded("trading_schedule.json"), FETCHED).value,
    ]
    assert [path for item in parsed for path in _floats_in(item)] == []
    assert _floats_in(1.5) == ["float"]  # the walker can fail
