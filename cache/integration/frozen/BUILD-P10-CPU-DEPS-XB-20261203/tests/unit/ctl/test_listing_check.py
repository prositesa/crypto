"""The listing cross-check: ``exchangeInfo`` laid against the live ``bookTicker`` (2026-10-10).

Why it exists: ``exchangeInfo.serverTime`` is a fixed stamp (17.5 hours behind the exchange clock
while the content was current), so judging the listing by that stamp produced a WARN for ever. The
content is judged instead. The cases below are the facts of that day, typed again here: 924 symbols
(789 TRADING, 134 SETTLING, 1 PENDING_TRADING); a book of 791 rows that were the 789 TRADING symbols
plus two expired delivery contracts (BTCUSDT_260925 and ETHUSDT_260925) that the listing no longer
holds; four TRADING symbols with a book time older than ten minutes (TradFi, off hours). Every
case can fail: a check that passed on a missing symbol, that warned on an expired contract or that
passed without the live read breaks one of them.
"""

import pytest

from tests.unit.ctl.support import read_failure
from tests.unit.exchange_core.support import AS_OF_NS, make_book, make_book_ticker, make_instrument
from trader.adapters.base.interface import ReadDiagnostics
from trader.sys.preflight import checks
from trader.sys.preflight.checks import (
    BOOK_LIVE_WITHIN_MS,
    BOOK_OLD_AFTER_MINUTES,
    BOOK_OLD_AFTER_MS,
    CHECK_LISTING_LIVE,
    CHECK_PING_INFO,
    check_ping_info,
    check_status_listing,
    cross_check_listing,
    delivery_date,
)
from trader.sys.preflight.facts import ExchangeFacts, PublicFacts
from trader.sys.preflight.model import MAX_TEXT_CHARS, PASSING_STATUSES, CheckStatus
from trader_domain.exchange_models import BookTickers, ExchangeInfo, InstrumentSpec, SymbolStatus

NOW_MS = 1_791_593_100_000
"""2026-10-10T00:45:00Z, the moment of the observation."""
MINUTE_MS = 60_000
TODAY = "261010"
"""The exchange date in YYMMDD form (a contract dated today is not yet expired)."""


def spec(symbol: str, status: str = "TRADING", contract_type: str = "PERPETUAL") -> InstrumentSpec:
    """A synthetic instrument (SETTLING and PENDING_TRADING ones have no book row)."""
    return make_instrument(symbol=symbol, status=status, contract_type=contract_type)


def listing(*specs: InstrumentSpec) -> ExchangeInfo:
    """A listing of ``specs``."""
    return ExchangeInfo(symbols=specs, as_of_utc_ns=AS_OF_NS)


def trading(*symbols: str) -> ExchangeInfo:
    """A listing in which every symbol is TRADING."""
    return listing(*(spec(symbol) for symbol in symbols))


def book(*symbols: str, time_ms: int = NOW_MS - MINUTE_MS) -> BookTickers:
    """A live book with one row per symbol, a minute old."""
    return make_book(*symbols, time_ms=time_ms)


def facts(
    info: ExchangeInfo | None,
    live: BookTickers | None,
    *,
    now_ms: int | None = NOW_MS,
    notes: ReadDiagnostics | None = None,
) -> PublicFacts:
    """Public facts of a run in which the listing and the book were read (or not)."""
    failures = {}
    if info is None:
        failures["exchange_info"] = read_failure("exchange_info", "INDETERMINATE (parse:test)")
    if live is None:
        failures["book_tickers"] = read_failure("book_tickers", "RETRYABLE_FAILURE (read:test)")
    return PublicFacts(
        server_time_ms=now_ms,
        offset=None,
        exchange_info=info,
        book_tickers=live,
        failures=failures,
        diagnostics=notes if notes is not None else ReadDiagnostics(),
    )


# --- PASS ---------------------------------------------------------------------------------------


def test_a_consistent_listing_passes_and_says_what_it_confirmed() -> None:
    info = listing(
        spec("BTCUSDT"),
        spec("ETHUSDT"),
        spec("OMGUSDT", status="SETTLING"),  # a SETTLING symbol has no book row: normal
        spec("GAIBUSDT", status="PENDING_TRADING"),  # nor has a pending one
    )
    result = check_ping_info(facts(info, book("BTCUSDT", "ETHUSDT")))
    assert result.status is CheckStatus.PASS
    assert result.check_id == CHECK_PING_INFO == "PING.exchange_info"
    assert result.observed == (
        "4 symbols, 2 in status TRADING; every TRADING symbol has a live book row; "
        "2 live book rows, 0 of them expired delivery contracts"
    )


def status_facts(public: PublicFacts) -> ExchangeFacts:
    """Status facts that carry the listing reads of ``public`` and nothing else."""
    return ExchangeFacts(
        offset=None,
        account=None,
        balances=None,
        positions=None,
        working_orders=None,
        account_config=None,
        symbol_configs=None,
        restrictions=None,
        margin_scope=(),
        server_time_ms=public.server_time_ms,
        exchange_info=public.exchange_info,
        book_tickers=public.book_tickers,
        failures=public.failures,
        diagnostics=public.diagnostics,
    )


def test_the_status_report_runs_the_same_cross_check_under_its_own_id() -> None:
    public = facts(trading("BTCUSDT", "GHOSTUSDT"), book("BTCUSDT"))
    result = check_status_listing(status_facts(public))
    assert result.check_id == CHECK_LISTING_LIVE == "BX-FLT-01.listing_live"
    assert result.status is CheckStatus.WARN
    assert "GHOSTUSDT" in result.detail
    assert result.observed == check_ping_info(public).observed
    assert result.detail == check_ping_info(public).detail


def test_the_status_check_is_unknown_without_the_live_read_too() -> None:
    result = check_status_listing(status_facts(facts(trading("BTCUSDT"), None)))
    assert result.status is CheckStatus.UNKNOWN
    assert "RETRYABLE_FAILURE (read:test)" in result.detail


def test_expired_delivery_contracts_in_the_book_do_not_make_the_listing_stale() -> None:
    """2026-10-10: BTCUSDT_260925 and ETHUSDT_260925 were in the book and not in the listing."""
    info = trading("BTCUSDT", "ETHUSDT")
    live = book("BTCUSDT", "ETHUSDT", "BTCUSDT_260925", "ETHUSDT_260925")
    result = check_ping_info(facts(info, live))
    assert result.status is CheckStatus.PASS
    assert "4 live book rows, 2 of them expired delivery contracts" in result.observed
    assert "2 expired delivery contracts still in the book: BTCUSDT_260925, ETHUSDT_260925" in (
        result.detail
    )


def test_a_contract_that_expired_yesterday_is_expired_but_one_dated_today_is_not() -> None:
    info = trading("BTCUSDT")
    yesterday = check_ping_info(facts(info, book("BTCUSDT", "BTCUSDT_261009")))
    assert yesterday.status is CheckStatus.PASS
    today = check_ping_info(facts(info, book("BTCUSDT", f"BTCUSDT_{TODAY}")))
    assert today.status is CheckStatus.WARN
    assert f"BTCUSDT_{TODAY}" in today.detail


def test_the_exchange_date_is_the_utc_date_of_the_exchange_time() -> None:
    """00:45 UTC on the 10th: the 9th is over; at 23:59 UTC on the 9th it is not."""
    info = trading("BTCUSDT")
    live = book("BTCUSDT", "BTCUSDT_261009")
    just_after_midnight = facts(info, live, now_ms=NOW_MS)
    assert check_ping_info(just_after_midnight).status is CheckStatus.PASS
    just_before_midnight = facts(info, live, now_ms=NOW_MS - 46 * MINUTE_MS)
    assert check_ping_info(just_before_midnight).status is CheckStatus.WARN


def test_an_old_book_time_is_information_and_never_a_failure() -> None:
    """Off-hours TradFi: the symbol is TRADING, its row is live, its last change is 37 min old."""
    info = trading("BTCUSDT", "HK0625USDT", "MEITUANUSDT")
    live = BookTickers(
        rows=(
            make_book_ticker(symbol="BTCUSDT", time_ms=NOW_MS - 1_000),
            make_book_ticker(symbol="HK0625USDT", time_ms=NOW_MS - 37 * MINUTE_MS),
            make_book_ticker(symbol="MEITUANUSDT", time_ms=NOW_MS - 12 * MINUTE_MS),
        ),
        as_of_utc_ns=AS_OF_NS,
    )
    result = check_ping_info(facts(info, live))
    assert result.status is CheckStatus.PASS
    assert "2 of 3 TRADING symbols have a book time older than 10 minutes" in result.detail
    assert "information only" in result.detail


def test_the_old_book_bound_is_ten_minutes_and_strict() -> None:
    assert BOOK_OLD_AFTER_MINUTES == 10
    assert BOOK_OLD_AFTER_MS == 10 * MINUTE_MS
    info = trading("AAAUSDT", "BBBUSDT")
    live = BookTickers(
        rows=(
            make_book_ticker(symbol="AAAUSDT", time_ms=NOW_MS - BOOK_OLD_AFTER_MS),
            make_book_ticker(symbol="BBBUSDT", time_ms=NOW_MS - BOOK_OLD_AFTER_MS - 1),
        ),
        as_of_utc_ns=AS_OF_NS,
    )
    cross = cross_check_listing(info, live, exchange_ms=NOW_MS)
    assert cross.quiet == 1


def test_a_book_row_of_a_non_trading_listed_symbol_is_not_a_mismatch() -> None:
    info = listing(spec("BTCUSDT"), spec("OMGUSDT", status="SETTLING"))
    assert check_ping_info(facts(info, book("BTCUSDT", "OMGUSDT"))).status is CheckStatus.PASS


def test_a_symbol_the_listing_left_out_is_still_a_listed_symbol() -> None:
    """A non-TRADING symbol that could not be parsed is absent from ``symbols`` but is listed."""
    info = trading("BTCUSDT")
    notes = ReadDiagnostics(skipped_symbols=("ODDUSDT",))
    result = check_ping_info(facts(info, book("BTCUSDT", "ODDUSDT"), notes=notes))
    assert result.status is CheckStatus.PASS
    assert "1 symbols could not be parsed" in result.detail
    assert check_ping_info(facts(info, book("BTCUSDT", "ODDUSDT"))).status is CheckStatus.WARN


# --- WARN ---------------------------------------------------------------------------------------


def test_a_stale_listing_that_misses_a_new_symbol_warns_and_names_it() -> None:
    """The book has a symbol the listing does not: the listing may be an old copy."""
    result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT", "NEWUSDT")))
    assert result.status is CheckStatus.WARN
    assert "1 live book row not in the listing and not an expired delivery contract: NEWUSDT" in (
        result.detail
    )
    assert "do not size an order from it" in result.detail
    assert "0 of them without a live row, 1 live rows not in the listing" in result.observed


def test_a_trading_symbol_with_no_live_row_warns_and_names_it() -> None:
    """The listing may still call a halted or delisted symbol TRADING."""
    info = trading("BTCUSDT", "GHOSTUSDT")
    result = check_ping_info(facts(info, book("BTCUSDT")))
    assert result.status is CheckStatus.WARN
    assert "1 TRADING symbol in the listing with no live book row: GHOSTUSDT" in result.detail
    assert "do not size an order from it" in result.detail
    assert "1 of them without a live row, 0 live rows not in the listing" in result.observed


@pytest.mark.parametrize(
    "symbol",
    [
        "FOOUSDT_ABC",  # a suffix that is not a date
        "FOOUSDT_26092",  # five digits
        "FOOUSDT_2609251",  # seven digits
        "FOOUSDT_261301",  # six digits, month 13: no calendar date
        "FOOUSDT_260230",  # 30 February
        "FOOUSDT_",  # an empty suffix
        "_260925",  # no contract name
        "FOOUSDT",  # no suffix at all
        "FOOUSDT_٢٦٠٩٢٥",  # 260925 in Arabic-Indic digits
        "FOOUSDT_261225",  # a date in the future: not expired
    ],
)
def test_a_live_row_that_is_not_an_expired_contract_warns(symbol: str) -> None:
    result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT", symbol)))
    assert result.status is CheckStatus.WARN
    assert symbol in result.detail


def test_both_kinds_of_mismatch_are_named_together() -> None:
    info = trading("BTCUSDT", "GHOSTUSDT")
    result = check_ping_info(facts(info, book("BTCUSDT", "NEWUSDT")))
    assert result.status is CheckStatus.WARN
    assert "GHOSTUSDT" in result.detail
    assert "NEWUSDT" in result.detail


def test_a_long_list_of_mismatches_is_capped_to_ten_names_and_a_count() -> None:
    names = tuple(f"S{number:02d}USDT" for number in range(25))
    result = check_ping_info(facts(trading("BTCUSDT", *names), book("BTCUSDT")))
    assert result.status is CheckStatus.WARN
    assert "25 TRADING symbols in the listing with no live book row" in result.detail
    assert "S09USDT" in result.detail
    assert "S10USDT" not in result.detail
    assert "and 15 more" in result.detail
    assert "do not size an order from it" in result.detail


def test_names_of_64_characters_are_cut_by_length_and_the_count_and_advice_survive() -> None:
    """A symbol may be 64 characters; ten of them would not fit a report line."""
    longs = tuple(f"{'X' * 57}{number:02d}USDT" for number in range(25))  # 64 characters each
    unknown = tuple(f"{'Y' * 57}{number:02d}USDT" for number in range(25))
    result = check_ping_info(facts(trading("BTCUSDT", *longs), book("BTCUSDT", *unknown)))
    assert result.status is CheckStatus.WARN
    assert "25 TRADING symbols in the listing with no live book row" in result.detail
    assert "25 live book rows not in the listing" in result.detail
    assert result.detail.count("and 23 more") == 2  # two names of 64 characters fit in 150
    assert "do not size an order from it" in result.detail
    assert len(result.detail) <= MAX_TEXT_CHARS
    assert len(result.observed) <= MAX_TEXT_CHARS


# --- UNKNOWN and FAIL ---------------------------------------------------------------------------


def test_a_live_read_that_failed_is_unknown_never_pass() -> None:
    result = check_ping_info(facts(trading("BTCUSDT"), None))
    assert result.status is CheckStatus.UNKNOWN
    assert "RETRYABLE_FAILURE (read:test)" in result.detail
    assert "do not size an order from it" in result.detail
    assert "no live book read" in result.observed


def test_a_live_read_with_no_recorded_failure_is_still_unknown() -> None:
    bare = PublicFacts(server_time_ms=NOW_MS, offset=None, exchange_info=trading("BTCUSDT"))
    result = check_ping_info(bare)
    assert result.status is CheckStatus.UNKNOWN
    assert "no failure recorded" in result.detail


def test_a_listing_that_was_not_read_is_unknown_whatever_the_book_says() -> None:
    result = check_ping_info(facts(None, book("BTCUSDT")))
    assert result.status is CheckStatus.UNKNOWN
    assert "INDETERMINATE (parse:test)" in result.detail


def test_an_empty_listing_is_a_failure_even_when_the_book_is_missing() -> None:
    assert check_ping_info(facts(listing(), None)).status is CheckStatus.FAIL
    assert check_ping_info(facts(listing(), book("BTCUSDT"))).status is CheckStatus.FAIL


def test_without_an_exchange_time_expired_contracts_cannot_be_told_from_unknown_ones() -> None:
    info = trading("BTCUSDT")
    result = check_ping_info(facts(info, book("BTCUSDT", "BTCUSDT_260925"), now_ms=None))
    assert result.status is CheckStatus.UNKNOWN
    assert "No exchange time was read" in result.detail
    assert "BTCUSDT_260925" in result.detail


def test_without_an_exchange_time_a_plain_listing_still_passes_and_says_the_age_is_unjudged() -> (
    None
):
    result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT"), now_ms=None))
    assert result.status is CheckStatus.PASS
    assert "could not be judged" in result.detail


def test_a_known_mismatch_wins_over_an_undecided_one() -> None:
    info = trading("BTCUSDT", "GHOSTUSDT")
    result = check_ping_info(facts(info, book("BTCUSDT", "BTCUSDT_260925"), now_ms=None))
    assert result.status is CheckStatus.WARN
    assert "GHOSTUSDT" in result.detail


def test_an_absurd_exchange_time_is_unknown_not_a_crash() -> None:
    info = trading("BTCUSDT")
    huge = 10**30
    result = check_ping_info(facts(info, book("BTCUSDT", "BTCUSDT_260925"), now_ms=huge))
    assert result.status is CheckStatus.UNKNOWN


# --- a book that is not live, and a listing with nothing to confirm (review F1) -----------------

SECOND_MS = 1_000
DAY_MS = 24 * 60 * MINUTE_MS


def test_the_book_must_be_live_within_one_minute() -> None:
    assert BOOK_LIVE_WITHIN_MS == 60 * SECOND_MS


def test_a_book_that_is_three_days_old_is_unknown_not_pass() -> None:
    """A second stale public body: every row is the last quote of a symbol, from 3 days ago."""
    info = trading("BTCUSDT", "ETHUSDT")
    stale = book("BTCUSDT", "ETHUSDT", time_ms=NOW_MS - 3 * DAY_MS)
    for result in (
        check_ping_info(facts(info, stale)),
        check_status_listing(status_facts(facts(info, stale))),
    ):
        assert result.status is CheckStatus.UNKNOWN
        assert result.status not in PASSING_STATUSES
        assert "The newest row of the live book is 72.0 hours old" in result.detail
        assert "never older than 1 minute" in result.detail
        assert "stale copy" in result.detail
        assert "Do not size an order from the listing" in result.detail
        assert "2 book rows, listing not confirmed" in result.observed
        assert "every TRADING symbol has a live book row" not in result.observed


def test_the_age_of_the_newest_row_decides_to_the_millisecond() -> None:
    info = trading("BTCUSDT")
    at_the_bound = facts(info, book("BTCUSDT", time_ms=NOW_MS - BOOK_LIVE_WITHIN_MS))
    assert check_ping_info(at_the_bound).status is CheckStatus.PASS
    past_it = facts(info, book("BTCUSDT", time_ms=NOW_MS - BOOK_LIVE_WITHIN_MS - 1))
    result = check_ping_info(past_it)
    assert result.status is CheckStatus.UNKNOWN
    assert "1 minute old" in result.detail


def test_a_row_stamped_after_the_time_read_is_live() -> None:
    """2026-10-10: the newest row was stamped after the time read, so the age is negative."""
    info = trading("BTCUSDT")
    live = book("BTCUSDT", time_ms=NOW_MS + 700)
    assert check_ping_info(facts(info, live)).status is CheckStatus.PASS
    assert cross_check_listing(info, live, exchange_ms=NOW_MS).newest_age_ms == -700


def test_the_newest_row_decides_not_the_oldest_and_old_rows_stay_information() -> None:
    """Off-hours TradFi rows are old in a live book: only the newest row says the book is live."""
    info = trading("BTCUSDT", "HK0625USDT")
    live = BookTickers(
        rows=(
            make_book_ticker(symbol="HK0625USDT", time_ms=NOW_MS - 37 * MINUTE_MS),
            make_book_ticker(symbol="BTCUSDT", time_ms=NOW_MS - 2 * SECOND_MS),
        ),
        as_of_utc_ns=AS_OF_NS,
    )
    result = check_ping_info(facts(info, live))
    assert result.status is CheckStatus.PASS
    assert "1 of 2 TRADING symbols have a book time older than 10 minutes" in result.detail
    assert cross_check_listing(info, live, exchange_ms=NOW_MS).newest_age_ms == 2 * SECOND_MS


def test_the_newest_row_of_the_whole_book_counts_not_only_trading_symbols() -> None:
    info = trading("BTCUSDT")
    live = BookTickers(
        rows=(
            make_book_ticker(symbol="BTCUSDT", time_ms=NOW_MS - 3 * DAY_MS),
            make_book_ticker(symbol="BTCUSDT_260925", time_ms=NOW_MS - 5 * SECOND_MS),
        ),
        as_of_utc_ns=AS_OF_NS,
    )
    assert cross_check_listing(info, live, exchange_ms=NOW_MS).newest_age_ms == 5 * SECOND_MS


def test_a_stale_book_is_unknown_even_when_it_also_disagrees_with_the_listing() -> None:
    """A WARN does not stop a run; the symbols a stale book names are the wrong ones."""
    info = trading("BTCUSDT", "GHOSTUSDT")
    stale = book("BTCUSDT", "NEWUSDT", time_ms=NOW_MS - DAY_MS)
    result = check_ping_info(facts(info, stale))
    assert result.status is CheckStatus.UNKNOWN
    assert "GHOSTUSDT" not in result.detail


def test_a_stale_book_without_an_exchange_time_is_not_judged_and_still_passes() -> None:
    """No exchange time, no age: the existing rule (the age is reported as not judged)."""
    stale = book("BTCUSDT", time_ms=NOW_MS - 3 * DAY_MS)
    result = check_ping_info(facts(trading("BTCUSDT"), stale, now_ms=None))
    assert result.status is CheckStatus.PASS
    assert "could not be judged" in result.detail
    assert cross_check_listing(trading("BTCUSDT"), stale, exchange_ms=None).newest_age_ms is None


def test_a_book_with_no_row_at_all_is_unknown_even_when_the_listing_wants_rows() -> None:
    """Zero rows are no evidence that the book is live (a WARN would not stop the run)."""
    info = trading("BTCUSDT")
    empty = BookTickers(rows=(), as_of_utc_ns=AS_OF_NS)
    result = check_ping_info(facts(info, empty))
    assert result.status is CheckStatus.UNKNOWN
    assert "answered with no row at all" in result.detail
    assert cross_check_listing(info, empty, exchange_ms=NOW_MS).newest_age_ms is None
    assert check_ping_info(facts(info, empty, now_ms=None)).status is CheckStatus.UNKNOWN


@pytest.mark.parametrize(
    "status",
    [
        SymbolStatus.SETTLING,
        SymbolStatus.TRADING_HALT,
        SymbolStatus.PENDING_TRADING,
        SymbolStatus.UNKNOWN,  # a status this code does not know
    ],
)
def test_a_listing_with_no_trading_symbol_is_unknown_though_the_book_is_live(
    status: SymbolStatus,
) -> None:
    """Vacuous truth: "every TRADING symbol has a live row" holds for any book over zero symbols."""
    info = listing(spec("BTCUSDT", status=status.value), spec("ETHUSDT", status=status.value))
    for now_ms in (NOW_MS, None):
        result = check_ping_info(facts(info, book("BTCUSDT", "ETHUSDT"), now_ms=now_ms))
        assert result.status is CheckStatus.UNKNOWN, now_ms
        assert "no symbol in status TRADING" in result.detail
        assert "2 symbols, 0 in status TRADING" in result.observed
        assert "every TRADING symbol has a live book row" not in result.observed


def test_a_listing_with_no_trading_symbol_is_unknown_even_with_unlisted_live_rows() -> None:
    """The live rows are not in the listing either: not a WARN, which would not stop the run."""
    info = listing(spec("OMGUSDT", status="SETTLING"))
    result = check_ping_info(facts(info, book("BTCUSDT")))
    assert result.status is CheckStatus.UNKNOWN


def test_the_unconfirmed_verdict_fits_a_check_with_long_notes() -> None:
    notes = ReadDiagnostics(
        skipped_symbols=tuple(f"{'S' * 60}{number:02d}" for number in range(40)),
        skipped_book_rows=tuple(f"{'B' * 60}{number:02d}" for number in range(40)),
    )
    stale = book("BTCUSDT", time_ms=NOW_MS - DAY_MS)
    result = check_ping_info(facts(trading("BTCUSDT"), stale, notes=notes))
    assert result.status is CheckStatus.UNKNOWN
    assert "The newest row of the live book is 24.0 hours old" in result.detail
    assert len(result.detail) <= MAX_TEXT_CHARS
    assert len(result.observed) <= MAX_TEXT_CHARS


# --- notes that travel with the verdict ---------------------------------------------------------


def test_unreadable_book_rows_are_named_beside_a_pass() -> None:
    notes = ReadDiagnostics(
        skipped_book_rows=("BADUSDT (bookTicker.bid_price:missing)", "row 7 (x)")
    )
    result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT"), notes=notes))
    assert result.status is CheckStatus.PASS
    assert "2 book rows could not be read and were not used" in result.detail
    assert "BADUSDT (bookTicker.bid_price:missing)" in result.detail


def test_a_symbol_whose_only_row_was_unreadable_has_no_live_row() -> None:
    """The row left out is not a confirmation: the symbol is named, with the note beside it."""
    notes = ReadDiagnostics(skipped_book_rows=("BTCUSDT (bookTicker.bid_price:missing)",))
    result = check_ping_info(facts(trading("BTCUSDT", "ETHUSDT"), book("ETHUSDT"), notes=notes))
    assert result.status is CheckStatus.WARN
    assert "BTCUSDT" in result.detail


def test_the_listing_notes_still_travel_with_the_verdict() -> None:
    notes = ReadDiagnostics(skipped_symbols=("OLDUSDT", "ODDUSDT"))
    result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT"), notes=notes))
    assert result.status is CheckStatus.PASS
    assert "2 symbols could not be parsed" in result.detail
    assert "OLDUSDT, ODDUSDT" in result.detail


def test_the_age_of_the_stamp_plays_no_part_in_the_verdict() -> None:
    """The old rule warned above a bound; a stamp 17.5 hours behind must not change anything."""
    seventeen_and_a_half_hours = int(17.5 * 60 * MINUTE_MS)
    for lag in (0, 1_000, seventeen_and_a_half_hours, -MINUTE_MS):
        notes = ReadDiagnostics(info_lag_ms=lag)
        result = check_ping_info(facts(trading("BTCUSDT"), book("BTCUSDT"), notes=notes))
        assert result.status is CheckStatus.PASS, lag
    assert not hasattr(checks, "EXCHANGE_INFO_MAX_LAG_MS")


# --- the pure pieces ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("symbol", "year", "month", "day"),
    [
        ("BTCUSDT_260925", 2026, 9, 25),
        ("ETHUSDT_261225", 2026, 12, 25),
        ("BTCUSD_PERP_300101", 2030, 1, 1),  # the date is the part after the LAST underscore
        ("X_240229", 2024, 2, 29),  # a leap day
    ],
)
def test_the_delivery_date_is_the_yymmdd_after_the_last_underscore(
    symbol: str, year: int, month: int, day: int
) -> None:
    due = delivery_date(symbol)
    assert due is not None
    assert (due.year, due.month, due.day) == (year, month, day)


@pytest.mark.parametrize(
    "symbol",
    [
        "BTCUSDT",
        "BTCUSDT_",
        "_260925",
        "BTCUSDT_26092",
        "BTCUSDT_261301",
        "X_250229",
        "X_26O925",
        "X_٢٦٠٩٢٥",  # a date in Arabic-Indic digits is no date
    ],
)
def test_a_symbol_without_a_calendar_date_has_no_delivery_date(symbol: str) -> None:
    assert delivery_date(symbol) is None


def test_the_cross_check_lists_are_sorted_and_complete() -> None:
    info = trading("CCCUSDT", "AAAUSDT", "BBBUSDT")
    live = book("BBBUSDT", "ZZZUSDT", "YYYUSDT", "BTCUSDT_260925")
    cross = cross_check_listing(info, live, exchange_ms=NOW_MS)
    assert cross.trading == ("AAAUSDT", "BBBUSDT", "CCCUSDT")
    assert cross.without_live_row == ("AAAUSDT", "CCCUSDT")
    assert cross.not_listed == ("YYYUSDT", "ZZZUSDT")
    assert cross.expired == ("BTCUSDT_260925",)
    assert cross.undecided == ()
