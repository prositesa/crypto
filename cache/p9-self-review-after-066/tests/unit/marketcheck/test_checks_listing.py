"""The listing checks (Phase 3, task T15): parse, families and the cross-check against the book.

Every check has a PASS, a WARN or FAIL and an UNKNOWN case, and the captured answers of both hosts
(2026-10-10) go through the same wiring that the run uses. The cross-check cases are the facts of
that day: the listing of the USD-M host held 924 symbols, the all-symbol ``bookTicker`` held two
expired delivery contracts (``BTCUSDT_260925``, ``ETHUSDT_260925``) that the listing no longer
holds, and ``premiumIndex`` of all symbols held three legacy symbols (``EOSUSDT``, ``FRONTUSDT``,
``MATICUSDT``) that are not listed either.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.binance_market.rest_support import decoded
from tests.unit.domain.market_support import FETCHED_UTC_NS, load_capture, make_record
from tests.unit.marketcheck.support import (
    MONDAY_MS,
    book_batch,
    healthy_facts,
    listing_of,
    top_of,
)
from trader.adapters.binance.parse_market_rest import parse_book_tickers_all, parse_mark_prices
from trader.marketdata.refresh import UniverseCounters
from trader.sys.marketcheck.checks_listing import (
    CHECK_LISTING_CROSS,
    CHECK_LISTING_CROSS_COINM,
    CHECK_LISTING_FAMILIES,
    CHECK_LISTING_PARSE,
    book_tickers_of,
    check_listing_cross,
    check_listing_families,
    check_listing_parse,
    exchange_info_of,
)
from trader.sys.marketcheck.facts import RestRead
from trader.sys.preflight.checks import cross_check_listing
from trader.sys.preflight.model import CheckStatus
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.market_models import Listing

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN
USD_M: Final = ContractVenue.USD_M
COIN_M: Final = ContractVenue.COIN_M


def _keep_all(record: ContractRecord) -> bool:
    del record
    return True


def _unchanged(record: ContractRecord) -> ContractRecord:
    return record


def build_listing(
    label: str,
    *,
    add: tuple[ContractRecord, ...] = (),
    keep: Callable[[ContractRecord], bool] = _keep_all,
    transform: Callable[[ContractRecord], ContractRecord] = _unchanged,
    skipped: tuple[str, ...] = (),
) -> Listing:
    """The captured listing of a host, validated again after records were kept, changed or added."""
    base = listing_of(label)
    records = tuple(transform(r) for r in base.records if keep(r))
    return Listing(
        venue=base.venue,
        records=(*records, *add),
        fetched_utc_ns=base.fetched_utc_ns,
        skipped_symbols=skipped,
    )


def with_records(label: str, *records: ContractRecord) -> Listing:
    """The captured listing of a host with some records added."""
    return build_listing(label, add=records)


# --- MD.listing.parse -----------------------------------------------------------------------------


def test_the_captured_listings_parse_with_no_unknown_symbol() -> None:
    result = check_listing_parse(healthy_facts())
    assert result.check_id == CHECK_LISTING_PARSE == "MD.listing.parse"
    assert result.status is PASS
    assert (
        result.observed == "USD_M: 35 symbols read, 0 unknown; COIN_M: 30 symbols read, 0 unknown"
    )


def test_a_symbol_the_parser_skipped_fails_the_check_and_is_named() -> None:
    skipped = build_listing("fapi", skipped=("MYSTERYUSDT",))
    result = check_listing_parse(healthy_facts(usdm_listing=skipped))
    assert result.status is FAIL
    assert "MYSTERYUSDT" in result.detail
    assert "USD_M: 35 symbols read, 1 unknown" in result.observed


def test_a_contract_kind_this_code_does_not_know_fails_the_check() -> None:
    odd = make_record(symbol="NEWUSDT", pair="NEWUSDT", underlying_raw="MYSTERY")
    result = check_listing_parse(healthy_facts(usdm_listing=with_records("fapi", odd)))
    assert result.status is FAIL
    assert "NEWUSDT" in result.detail


def test_a_status_this_code_does_not_know_fails_the_check() -> None:
    odd = make_record(symbol="NEWUSDT", pair="NEWUSDT", status_raw="WEIRD")
    result = check_listing_parse(healthy_facts(usdm_listing=with_records("fapi", odd)))
    assert result.status is FAIL
    assert "NEWUSDT" in result.detail


def test_a_listing_that_was_never_read_is_unknown_and_says_which_reads_failed() -> None:
    diagnostics = healthy_facts().diagnostics
    broken = replace(diagnostics, universe=UniverseCounters(listings=1, failures={"TIMEOUT": 3}))
    result = check_listing_parse(healthy_facts(coinm_listing=None, diagnostics=broken))
    assert result.status is UNKNOWN
    assert "COIN_M" in result.detail
    assert "TIMEOUT 3" in result.detail
    assert result.observed.endswith("COIN_M: not read")


def test_a_fail_beats_an_unknown_in_the_same_check() -> None:
    skipped = build_listing("fapi", skipped=("MYSTERYUSDT",))
    result = check_listing_parse(healthy_facts(usdm_listing=skipped, coinm_listing=None))
    assert result.status is FAIL


# --- MD.listing.families --------------------------------------------------------------------------


def test_all_four_families_exist_in_the_captured_listings() -> None:
    result = check_listing_families(healthy_facts())
    assert result.check_id == CHECK_LISTING_FAMILIES == "MD.listing.families"
    assert result.status is PASS
    assert "USDT/USDC perpetual 19 listed / 15 TRADING" in result.observed
    assert "quarterly 4 listed / 4 TRADING" in result.observed
    assert "TradFi 12 listed / 12 TRADING" in result.observed
    assert "COIN-M 30 listed / 30 TRADING" in result.observed


@pytest.mark.parametrize("group", ["quarterly", "TradFi", "USDT/USDC perpetual"])
def test_a_family_that_is_empty_in_a_listing_that_was_read_fails(group: str) -> None:
    family = {
        "quarterly": ContractFamily.QUARTERLY_DELIVERY,
        "TradFi": ContractFamily.TRADIFI_PERPETUAL,
        "USDT/USDC perpetual": ContractFamily.CRYPTO_PERPETUAL,
    }[group]
    reduced = build_listing("fapi", keep=lambda record: record.family is not family)
    result = check_listing_families(healthy_facts(usdm_listing=reduced))
    assert result.status is FAIL
    assert group in result.detail
    assert f"{group} 0 listed / 0 TRADING" in result.observed


def test_a_family_whose_host_was_never_read_is_unknown_not_failed() -> None:
    result = check_listing_families(healthy_facts(coinm_listing=None))
    assert result.status is UNKNOWN
    assert "COIN-M" in result.detail
    assert "COIN_M listing is missing" in result.detail


def test_a_family_with_contracts_and_none_trading_is_a_warning() -> None:
    halted = build_listing(
        "fapi",
        transform=lambda r: r.model_copy(update={"status_raw": "SETTLING"}) if r.is_delivery else r,
    )
    result = check_listing_families(healthy_facts(usdm_listing=halted))
    assert result.status is WARN
    assert "quarterly family has 4 contracts and none is TRADING" in result.detail


# --- MD.listing.cross -----------------------------------------------------------------------------


def test_the_cross_check_passes_when_every_trading_symbol_has_a_live_row() -> None:
    result = check_listing_cross(healthy_facts(), USD_M)
    assert result.check_id == CHECK_LISTING_CROSS == "MD.listing.cross"
    assert result.status is PASS
    assert result.observed.startswith("35 symbols, 31 in status TRADING; every TRADING symbol")


def test_the_cross_check_of_the_coin_m_host_has_its_own_id() -> None:
    result = check_listing_cross(healthy_facts(), COIN_M)
    assert result.check_id == CHECK_LISTING_CROSS_COINM == "MD.listing.cross.coinm"
    assert result.status is PASS
    assert result.observed.startswith("30 symbols, 30 in status TRADING")


def test_a_trading_symbol_without_a_live_row_is_a_warning_that_names_it() -> None:
    usdm = listing_of("fapi")
    result = check_listing_cross(
        healthy_facts(usdm_book=RestRead(value=book_batch(usdm, skip=("XAUUSDT",)))), USD_M
    )
    assert result.status is WARN
    assert "XAUUSDT" in result.detail
    assert "no live book row" in result.detail


def test_a_live_row_that_is_neither_listed_nor_expired_is_a_warning() -> None:
    usdm = listing_of("fapi")
    stray = top_of(make_record(symbol="STRAYUSDT", pair="STRAYUSDT"), 7, MONDAY_MS - 1_000)
    result = check_listing_cross(
        healthy_facts(usdm_book=RestRead(value=book_batch(usdm, extra=(stray,)))), USD_M
    )
    assert result.status is WARN
    assert "STRAYUSDT" in result.detail


def test_an_expired_delivery_contract_in_the_book_is_information_not_a_warning() -> None:
    usdm = listing_of("fapi")
    expired = top_of(
        make_record(symbol="BTCUSDT_260925", pair="BTCUSDT", contract_type_raw="CURRENT_QUARTER"),
        8,
        MONDAY_MS - 1_000,
    )
    result = check_listing_cross(
        healthy_facts(usdm_book=RestRead(value=book_batch(usdm, extra=(expired,)))), USD_M
    )
    assert result.status is PASS
    assert "BTCUSDT_260925" in result.detail
    assert "1 expired delivery contract still in the book" in result.detail


def test_a_book_that_could_not_be_read_makes_the_cross_check_unknown_with_the_reason() -> None:
    failed = RestRead[object](failure="THROTTLED: rate limited")
    result = check_listing_cross(healthy_facts(usdm_book=failed), USD_M)
    assert result.status is UNKNOWN
    assert "THROTTLED: rate limited" in result.detail


def test_a_book_that_was_not_asked_for_after_a_429_says_so() -> None:
    skipped = RestRead[object](failure="not attempted: limited", attempted=False)
    result = check_listing_cross(healthy_facts(coinm_book=skipped), COIN_M)
    assert result.status is UNKNOWN
    assert "not attempted: limited" in result.detail


def test_a_listing_with_no_symbol_at_all_is_a_failure() -> None:
    empty = build_listing("fapi", keep=lambda _record: False)
    result = check_listing_cross(healthy_facts(usdm_listing=empty), USD_M)
    assert result.status is FAIL
    assert "no symbol" in result.detail


def test_a_listing_the_hub_never_read_makes_the_cross_check_unknown() -> None:
    result = check_listing_cross(healthy_facts(usdm_listing=None), USD_M)
    assert result.status is UNKNOWN
    assert "no listing" in result.detail


def test_a_book_whose_newest_row_is_old_confirms_nothing() -> None:
    usdm = listing_of("fapi")
    stale = book_batch(usdm, row_ms=MONDAY_MS - 10 * 60_000)
    result = check_listing_cross(healthy_facts(usdm_book=RestRead(value=stale)), USD_M)
    assert result.status is UNKNOWN
    assert "confirms nothing" in result.detail


def test_without_an_exchange_time_an_old_delivery_row_cannot_be_judged() -> None:
    usdm = listing_of("fapi")
    expired = top_of(
        make_record(symbol="BTCUSDT_260925", pair="BTCUSDT", contract_type_raw="CURRENT_QUARTER"),
        8,
        MONDAY_MS - 1_000,
    )
    result = check_listing_cross(
        healthy_facts(
            exchange_ms=None, usdm_book=RestRead(value=book_batch(usdm, extra=(expired,)))
        ),
        USD_M,
    )
    assert result.status is UNKNOWN
    assert "BTCUSDT_260925" in result.detail


# --- the captured answers of 2026-10-10 through the same wiring -----------------------------------

CAPTURED_EXCHANGE_MS: Final = 1_791_619_531_000
"""2026-10-10 08:05:31 UTC: thirty seconds after the rows of the captured book."""


def captured_pair() -> tuple[Listing, Listing]:
    """The captured USD-M listing reduced to the symbols of the captured book, and the full one."""
    body = decoded("book_tickers_fapi.json")
    batch = parse_book_tickers_all(USD_M, body, FETCHED_UTC_NS).value
    live = {top.symbol for top in batch.tops}
    full = listing_of("fapi")
    reduced = build_listing("fapi", keep=lambda record: record.symbol in live)
    return reduced, full


def test_the_captured_book_confirms_the_captured_listing_and_names_the_expired_rows() -> None:
    reduced, _ = captured_pair()
    batch = parse_book_tickers_all(USD_M, decoded("book_tickers_fapi.json"), FETCHED_UTC_NS).value
    cross = cross_check_listing(
        exchange_info_of(reduced),
        book_tickers_of(batch),
        skipped=reduced.skipped_symbols,
        exchange_ms=CAPTURED_EXCHANGE_MS,
    )
    assert cross.without_live_row == ()
    assert set(cross.expired) == {"BTCUSDT_260925", "ETHUSDT_260925"}
    assert cross.not_listed == ()
    assert cross.undecided == ()
    facts = healthy_facts(
        exchange_ms=CAPTURED_EXCHANGE_MS, usdm_listing=reduced, usdm_book=RestRead(value=batch)
    )
    result = check_listing_cross(facts, USD_M)
    assert result.status is PASS, result.detail
    assert "2 of them expired delivery contracts" in result.observed
    assert "BTCUSDT_260925" in result.detail


def test_the_three_legacy_symbols_of_the_premium_index_are_not_in_the_listing() -> None:
    listed = {row["symbol"] for row in load_capture("fapi")["rows"]}
    assert len(listed) == 924
    batch = parse_mark_prices(USD_M, decoded("premium_index_fapi.json"), FETCHED_UTC_NS).value
    unlisted = sorted(tick.symbol for tick in batch.ticks if tick.symbol not in listed)
    assert unlisted == ["EOSUSDT", "FRONTUSDT", "MATICUSDT"]


def test_the_captured_coin_m_book_has_five_expired_rows_and_every_trading_symbol_a_row() -> None:
    batch = parse_book_tickers_all(COIN_M, decoded("book_tickers_dapi.json"), FETCHED_UTC_NS).value
    coinm = listing_of("dapi")
    cross = cross_check_listing(
        exchange_info_of(coinm),
        book_tickers_of(batch),
        exchange_ms=CAPTURED_EXCHANGE_MS,
    )
    assert cross.without_live_row == ()
    assert len(cross.expired) == 5
    assert all(symbol.endswith("_260925") for symbol in cross.expired)
