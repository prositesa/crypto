"""The market endpoint table (Phase 3, task T8): paths, hosts, weights, lanes, header reliability.

The weights are typed again here from plan Appendix B and decision D1, independently of the table
of the package, so that a wrong row fails a test. The two tables for ``klines`` disagree at 100 and
500 (DOC: 100 is 2 and 500 is 5; LIVE: 100 is 1 and 500 is 2); the package charges the DOC table.
"""

from types import MappingProxyType

import pytest

from trader.adapters.binance.budget import Lane
from trader.adapters.binance.endpoints import (
    BOOK_TICKER,
    EXCHANGE_INFO,
    READ_ENDPOINTS,
    SERVER_TIME,
    EvidenceTag,
    HostKind,
    ResponseCap,
)
from trader.adapters.binance.market_endpoints import (
    COIN_M_BOOK_TICKER,
    COIN_M_EXCHANGE_INFO,
    COIN_M_FUNDING_HISTORY,
    COIN_M_PREMIUM_INDEX,
    DEPTH_LIMITS,
    DEPTH_ROWS,
    KLINES_ROWS,
    MARKET_ENDPOINTS,
    PREMIUM_INDEX,
    TRADING_SCHEDULE,
    book_ticker_endpoint,
    depth_endpoint,
    depth_weight,
    exchange_info_endpoint,
    klines_endpoint,
    premium_index_endpoint,
)
from trader_domain.candles import PAGE_LIMIT
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import BINANCE_SEGMENTS

VENUES = [
    pytest.param(ContractVenue.USD_M, HostKind.FUTURES, "/fapi/v1", id="fapi"),
    pytest.param(ContractVenue.COIN_M, HostKind.COIN_M, "/dapi/v1", id="dapi"),
]

DEPTH_WEIGHT_BY_LIMIT = [
    (5, 2),
    (10, 2),
    (20, 2),
    (50, 2),
    (100, 5),
    (500, 10),
    (1000, 20),
]
"""Appendix B: DOC and LIVE agree on every depth limit."""

# DOC: limit below 100 costs 1, below 500 costs 2, up to 1000 costs 5, above costs 10 (to 1500).
KLINE_WEIGHT_BY_LIMIT = [
    (1, 1),
    (2, 1),
    (99, 1),
    (100, 2),
    (101, 2),
    (499, 2),
    (500, 5),
    (501, 5),
    (1000, 5),
    (1001, 10),
    (1500, 10),
]


@pytest.mark.parametrize(("venue", "host", "prefix"), VENUES)
@pytest.mark.parametrize(("limit", "weight"), DEPTH_WEIGHT_BY_LIMIT)
def test_the_depth_row_of_a_limit_has_the_documented_weight(
    venue: ContractVenue, host: HostKind, prefix: str, limit: int, weight: int
) -> None:
    endpoint = depth_endpoint(venue, limit)
    assert endpoint.path == f"{prefix}/depth"
    assert endpoint.host is host
    assert endpoint.weight(symbol_given=True) == weight
    assert endpoint.weight(symbol_given=False) == weight
    assert depth_weight(limit) == weight


@pytest.mark.parametrize("limit", [-5, 0, 1, 4, 6, 25, 99, 101, 250, 499, 501, 999, 1001, 5000])
def test_a_depth_limit_that_is_not_one_of_the_seven_is_refused(limit: int) -> None:
    for venue in BINANCE_SEGMENTS:
        with pytest.raises(ValueError, match="depth limit"):
            depth_endpoint(venue, limit)
    with pytest.raises(ValueError, match="depth limit"):
        depth_weight(limit)


@pytest.mark.parametrize("limit", [True, False, "100", 100.0, None])
def test_a_depth_limit_must_be_a_plain_integer(limit: object) -> None:
    with pytest.raises(ValueError, match="depth limit"):
        depth_weight(limit)  # type: ignore[arg-type]


def test_the_allowed_depth_limits_are_exactly_the_seven() -> None:
    assert DEPTH_LIMITS == (5, 10, 20, 50, 100, 500, 1000)


@pytest.mark.parametrize(("venue", "host", "prefix"), VENUES)
@pytest.mark.parametrize(("limit", "weight"), KLINE_WEIGHT_BY_LIMIT)
def test_the_klines_row_of_a_limit_has_the_doc_weight(
    venue: ContractVenue, host: HostKind, prefix: str, limit: int, weight: int
) -> None:
    endpoint = klines_endpoint(venue, limit)
    assert endpoint.path == f"{prefix}/klines"
    assert endpoint.host is host
    assert endpoint.weight(symbol_given=True) == weight
    assert endpoint.weight(symbol_given=False) == weight


def test_the_phase_3_page_limit_costs_two_on_both_hosts() -> None:
    """Decision D1: limit 499 costs 2 under the DOC table and under the live readings."""
    assert PAGE_LIMIT == 499
    for venue in BINANCE_SEGMENTS:
        assert klines_endpoint(venue, PAGE_LIMIT).weight(symbol_given=True) == 2


def test_the_two_limits_on_which_the_tables_disagree_are_charged_the_doc_cost() -> None:
    """LIVE charged 100 as 1 and 500 as 2; the DOC costs 2 and 5 are never lower."""
    for venue in BINANCE_SEGMENTS:
        assert klines_endpoint(venue, 100).weight(symbol_given=True) == 2
        assert klines_endpoint(venue, 500).weight(symbol_given=True) == 5


@pytest.mark.parametrize("limit", [-1, 0, 1501, 2000])
def test_a_klines_limit_outside_one_to_1500_is_refused(limit: int) -> None:
    for venue in BINANCE_SEGMENTS:
        with pytest.raises(ValueError, match="limit"):
            klines_endpoint(venue, limit)


@pytest.mark.parametrize("limit", [True, "499", 499.0, None])
def test_a_klines_limit_must_be_a_plain_integer(limit: object) -> None:
    with pytest.raises(ValueError, match="limit"):
        klines_endpoint(ContractVenue.USD_M, limit)  # type: ignore[arg-type]


def test_there_is_one_depth_row_and_one_klines_row_per_weight_tier_and_host() -> None:
    assert {(host, weight) for host, weight in DEPTH_ROWS} == {
        (host, weight) for host in (HostKind.FUTURES, HostKind.COIN_M) for weight in (2, 5, 10, 20)
    }
    assert {(host, weight) for host, weight in KLINES_ROWS} == {
        (host, weight) for host in (HostKind.FUTURES, HostKind.COIN_M) for weight in (1, 2, 5, 10)
    }
    for (host, weight), row in {**DEPTH_ROWS, **KLINES_ROWS}.items():
        assert row.host is host
        assert row.weight(symbol_given=True) == weight


def test_exchange_info_costs_one_on_both_hosts_and_has_the_large_cap() -> None:
    assert exchange_info_endpoint(ContractVenue.USD_M) is EXCHANGE_INFO
    assert exchange_info_endpoint(ContractVenue.COIN_M) is COIN_M_EXCHANGE_INFO
    for row in (EXCHANGE_INFO, COIN_M_EXCHANGE_INFO):
        assert row.weight(symbol_given=False) == 1
        assert row.cap is ResponseCap.EXCHANGE_INFO
    assert COIN_M_EXCHANGE_INFO.path == "/dapi/v1/exchangeInfo"
    assert COIN_M_EXCHANGE_INFO.host is HostKind.COIN_M


def test_book_ticker_costs_five_for_all_symbols_and_two_for_one_on_both_hosts() -> None:
    assert book_ticker_endpoint(ContractVenue.USD_M) is BOOK_TICKER
    assert book_ticker_endpoint(ContractVenue.COIN_M) is COIN_M_BOOK_TICKER
    assert COIN_M_BOOK_TICKER.path == "/dapi/v1/ticker/bookTicker"
    for row in (BOOK_TICKER, COIN_M_BOOK_TICKER):
        assert row.weight(symbol_given=False) == 5
        assert row.weight(symbol_given=True) == 2


def test_the_used_weight_header_of_book_ticker_is_distrusted_on_both_hosts() -> None:
    """BX-RL-02: LIVE the header equalled the call's own weight; the budget charges its estimate."""
    assert BOOK_TICKER.weight_header_reliable is False
    assert COIN_M_BOOK_TICKER.weight_header_reliable is False


def test_book_ticker_is_the_only_market_row_whose_header_is_distrusted() -> None:
    distrusted = {row.name for row in MARKET_ENDPOINTS.values() if not row.weight_header_reliable}
    assert distrusted == {BOOK_TICKER.name, COIN_M_BOOK_TICKER.name}


def test_premium_index_costs_ten_for_all_symbols_on_both_hosts() -> None:
    assert premium_index_endpoint(ContractVenue.USD_M) is PREMIUM_INDEX
    assert premium_index_endpoint(ContractVenue.COIN_M) is COIN_M_PREMIUM_INDEX
    assert PREMIUM_INDEX.path == "/fapi/v1/premiumIndex"
    assert COIN_M_PREMIUM_INDEX.path == "/dapi/v1/premiumIndex"
    assert PREMIUM_INDEX.weight(symbol_given=False) == 10
    assert COIN_M_PREMIUM_INDEX.weight(symbol_given=False) == 10


def test_dapi_premium_index_is_charged_ten_even_with_a_symbol() -> None:
    """DOC: 10 flat on dapi (LIVE with a symbol it was 1; the DOC cost is charged). fapi: 1."""
    assert COIN_M_PREMIUM_INDEX.weight(symbol_given=True) == 10
    assert PREMIUM_INDEX.weight(symbol_given=True) == 1


def test_trading_schedule_is_a_fapi_read_that_costs_five() -> None:
    assert TRADING_SCHEDULE.path == "/fapi/v1/tradingSchedule"
    assert TRADING_SCHEDULE.host is HostKind.FUTURES
    assert TRADING_SCHEDULE.weight(symbol_given=False) == 5
    assert not [row for row in MARKET_ENDPOINTS.values() if "tradingSchedule" in row.path][1:]


def test_server_time_is_the_phase_2_row_and_costs_one() -> None:
    assert SERVER_TIME is MARKET_ENDPOINTS[SERVER_TIME.name]
    assert SERVER_TIME.weight(symbol_given=False) == 1
    assert SERVER_TIME.cap is ResponseCap.TIME


def test_every_market_row_is_unsigned_verified_and_names_its_source() -> None:
    for row in MARKET_ENDPOINTS.values():
        assert not row.signed, row.name
        assert row.evidence is EvidenceTag.VERIFIED, row.name
        assert row.source, row.name
        assert row.weight(symbol_given=True) >= 1
        assert row.weight(symbol_given=False) >= 1


def test_every_new_row_is_in_the_data_lane_and_the_shared_rows_keep_their_phase_2_form() -> None:
    shared = set(READ_ENDPOINTS) & set(MARKET_ENDPOINTS)
    assert shared == {SERVER_TIME.name, EXCHANGE_INFO.name, BOOK_TICKER.name}
    for name in shared:
        assert MARKET_ENDPOINTS[name] is READ_ENDPOINTS[name]
    for name, row in MARKET_ENDPOINTS.items():
        if name not in shared:
            assert row.lane is Lane.DATA, name


def test_a_row_belongs_to_the_host_its_path_prefix_names() -> None:
    for row in MARKET_ENDPOINTS.values():
        if row.path.startswith("/dapi/"):
            assert row.host is HostKind.COIN_M, row.name
        else:
            assert row.path.startswith("/fapi/"), row.name
            assert row.host is HostKind.FUTURES, row.name


def test_the_market_table_cannot_be_changed_at_run_time() -> None:
    assert isinstance(MARKET_ENDPOINTS, MappingProxyType)
    assert isinstance(DEPTH_ROWS, MappingProxyType)
    assert isinstance(KLINES_ROWS, MappingProxyType)
    with pytest.raises(TypeError):
        MARKET_ENDPOINTS["x"] = SERVER_TIME  # type: ignore[index]


def test_the_phase_2_table_still_has_its_seventeen_rows() -> None:
    assert len(READ_ENDPOINTS) == 17
    assert not set(READ_ENDPOINTS) & {
        "coin_m_exchange_info",
        "premium_index",
        "trading_schedule",
        "depth_w2",
        "klines_w2",
    }


def test_coin_m_funding_history_is_one_explicit_ordinary_weight_one_read() -> None:
    row = COIN_M_FUNDING_HISTORY
    assert row is MARKET_ENDPOINTS["coin_m_funding_history"]
    assert row.path == "/dapi/v1/fundingRate"
    assert row.host is HostKind.COIN_M
    assert row.signed is False
    assert row.lane is Lane.DATA
    assert row.cap is ResponseCap.ORDINARY
    assert row.weight(symbol_given=True) == row.weight(symbol_given=False) == 1
    assert row.evidence is EvidenceTag.VERIFIED
    assert "8fb7c1e9" in row.source
