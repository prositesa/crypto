"""The market check report (Phase 3, task T15): the whole list of checks, ids, notes, exit codes.

The report is the ``PreflightReport`` of Phase 2, so the exit codes of the ctl apply unchanged: 0
every check PASS or WARN, 1 a check FAILED, 3 nothing failed but a check is UNKNOWN. These tests
run the whole list on healthy facts and on facts with one change, and read the exit code the ctl
would give.
"""

import re
from typing import Any, Final

import pytest

from tests.unit.domain.market_support import FETCHED_UTC_NS
from tests.unit.marketcheck.support import (
    MONDAY_MS,
    NOW,
    SATURDAY_MS,
    WATCHED,
    global_verdict_of,
    healthy_facts,
    input_verdict,
    listing_of,
    make_diagnostics,
    make_health,
    replace_link,
    scored_verdict,
)
from tests.unit.marketdata.support import estimate
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.marketdata.book_sync import SyncCounters
from trader.marketdata.health import StoreCounters
from trader.marketdata.reconcile import ReconcileCounters
from trader.sys.marketcheck.checks import all_checks
from trader.sys.marketcheck.facts import MarketFacts, RestRead, WatchFacts
from trader.sys.marketcheck.report import (
    NV_DEEP_BOOK,
    NV_WEEKEND,
    NV_WINDOW,
    SUBJECT_MARKET,
    evaluate_market_check,
    exchange_weekday,
    not_verified_items,
    weekend_note,
)
from trader.sys.preflight.model import CHECK_ID_PATTERN, CheckStatus, PreflightReport
from trader_domain.market_quality import DataState, InputKind, Reason, aggregate_global

DAY_MS: Final = 86_400_000
FRIDAY_MS: Final = SATURDAY_MS - DAY_MS
SUNDAY_MS: Final = SATURDAY_MS + DAY_MS
SATURDAY_START_MS: Final = FRIDAY_MS - (FRIDAY_MS % DAY_MS) + DAY_MS
"""2026-10-10 00:00:00.000 UTC, the first millisecond of the Saturday."""


def report_of(**overrides: Any) -> PreflightReport:
    return evaluate_market_check(healthy_facts(**overrides))


# --- the list of checks ---------------------------------------------------------------------------


def test_a_healthy_run_passes_every_check_and_exits_zero() -> None:
    report = report_of()
    assert report.subject == SUBJECT_MARKET
    assert report.counts() == {
        CheckStatus.PASS: len(report.checks),
        CheckStatus.WARN: 0,
        CheckStatus.FAIL: 0,
        CheckStatus.UNKNOWN: 0,
    }
    assert report.passed
    assert exit_code_for(report) == EXIT_OK == 0


def test_the_ids_are_valid_unique_and_free_of_symbol_text() -> None:
    results = all_checks(healthy_facts())
    ids = [item.check_id for item in results]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(CHECK_ID_PATTERN, check_id) for check_id in ids)
    symbols = {record.symbol for label in ("fapi", "dapi") for record in listing_of(label).records}
    lowered = [check_id.lower() for check_id in ids]
    for symbol in symbols:
        assert not any(symbol.lower() in check_id for check_id in lowered), symbol
    assert [check_id for check_id in ids if check_id.startswith("MI-Q03.book.")] == [
        f"MI-Q03.book.{index}" for index in range(len(WATCHED))
    ]


def test_every_check_of_the_plan_is_in_the_report() -> None:
    ids = {item.check_id for item in all_checks(healthy_facts())}
    expected = {
        "MD.hub.ready",
        "MD.watch",
        "MD.clock",
        "MD.listing.parse",
        "MD.listing.families",
        "MD.listing.cross",
        "MD.listing.cross.coinm",
        "MD.stream.control",
        "MD.feed.fstream-public",
        "MD.feed.fstream-market",
        "MD.feed.dstream-public",
        "MD.feed.dstream-market",
        "MI-Q01.mark",
        "MI-Q01.book-top",
        "MI-Q02.price",
        "MI-Q03.pu-chain",
        "MI-Q03.top-crosscheck",
        "MI-Q05.candles",
        "MI-Q06.latency",
        "MI-Q06.rest-rtt",
        "MD.loop-lag",
        "MD.reconnects",
        "MD.resume",
        "MD.rest.reconcile",
        "MD.hub.counters",
        "MD.breadth",
    }
    assert expected <= ids
    assert len([item for item in ids if item.startswith("MD.route.")]) == 9


def test_a_non_passing_check_always_carries_a_reason() -> None:
    facts = healthy_facts(ready=False, ready_missing=("proof:USD_M",), clock=None)
    for item in all_checks(facts):
        if item.status is not CheckStatus.PASS:
            assert item.detail.strip()


# --- nothing observed ---------------------------------------------------------------------------


def blind_facts() -> MarketFacts:
    """A run in which the hub showed nothing and every read failed."""
    return healthy_facts(
        ready=False,
        ready_missing=("listing:USD_M", "listing:COIN_M", "mark_heartbeat", "first_verdicts"),
        watch=WatchFacts(requested=(), watched=()),
        clock=None,
        usdm_listing=None,
        coinm_listing=None,
        exchange_ms=None,
        usdm_book=RestRead(failure="UNREACHABLE: scripted"),
        coinm_book=RestRead(failure="UNREACHABLE: scripted"),
        connections=(),
        verdicts=(),
        global_verdict=aggregate_global([], [], None, NOW),
        health=make_health(counters=StoreCounters(), rest_pool=None, lag=None, loop_lag=None),
        diagnostics=make_diagnostics(
            books=(),
            sync=SyncCounters(),
            reconcile=ReconcileCounters(),
            candles=None,
            watched=(),
            clock_estimate=estimate(usable=False),
        ),
    )


def test_a_run_that_observed_nothing_has_no_passing_check_at_all() -> None:
    report = evaluate_market_check(blind_facts())
    assert report.counts()[CheckStatus.PASS] == 0
    assert not report.passed
    assert exit_code_for(report) == EXIT_UNVERIFIED
    for item in report.checks:
        assert item.status in {CheckStatus.UNKNOWN, CheckStatus.FAIL}, item.check_id
        assert item.detail.strip(), item.check_id


# --- exit codes -----------------------------------------------------------------------------------


def test_an_unproven_fact_stops_the_report_with_exit_code_three() -> None:
    report = report_of(ready=False, ready_missing=("proof:USD_M",))
    assert report.unknown
    assert not report.passed
    assert exit_code_for(report) == EXIT_UNVERIFIED == 3


def test_a_failed_check_exits_one_even_beside_an_unknown_one() -> None:
    facts = healthy_facts(ready=False, ready_missing=("proof:USD_M",))
    report = evaluate_market_check(replace_link(facts, "fstream/public", sequence_gaps=1))
    assert report.failed
    assert report.unknown
    assert exit_code_for(report) == EXIT_CHECK_FAILED == 1


def test_quiet_symbols_alone_do_not_stop_the_report() -> None:
    quiet = input_verdict(InputKind.BOOK_TOP, DataState.QUIET, reasons=(Reason.SESSION_CLOSED,))
    verdicts = tuple(
        scored_verdict(item.symbol, [quiet]) if item.symbol == "XAUUSDT" else item
        for item in healthy_facts().verdicts
    )
    report = evaluate_market_check(healthy_facts(verdicts=verdicts))
    assert report.counts()[CheckStatus.WARN] == 1
    assert report.counts()[CheckStatus.FAIL] == 0
    assert exit_code_for(report) == EXIT_OK


def test_ghost_rows_alone_do_not_stop_the_report() -> None:
    counters = StoreCounters(
        tops_applied=5_000, marks_applied=2_000, ghost_rows=8_000, ghost_samples=("EOSUSDT",)
    )
    report = evaluate_market_check(healthy_facts(health=make_health(counters=counters)))
    assert [item.check_id for item in report.with_status(CheckStatus.WARN)] == ["MD.hub.counters"]
    assert exit_code_for(report) == EXIT_OK


def test_a_degraded_global_verdict_alone_warns() -> None:
    breadth = input_verdict(
        InputKind.BREADTH, DataState.LAGGING, reasons=(Reason.BREADTH_DEGRADED,)
    )
    report = evaluate_market_check(healthy_facts(global_verdict=global_verdict_of(breadth)))
    assert [item.check_id for item in report.with_status(CheckStatus.WARN)] == ["MD.breadth"]
    assert exit_code_for(report) == EXIT_OK


def test_a_crossed_book_is_a_failure() -> None:
    crossed = input_verdict(InputKind.PRICE, DataState.CROSSED, reasons=(Reason.CROSSED_TOP,))
    verdicts = tuple(
        scored_verdict(item.symbol, [crossed]) if item.symbol == "BTCUSDT" else item
        for item in healthy_facts().verdicts
    )
    report = evaluate_market_check(healthy_facts(verdicts=verdicts))
    assert "MI-Q02.price" in {item.check_id for item in report.failed}
    assert exit_code_for(report) == EXIT_CHECK_FAILED


def test_a_stale_feed_while_connected_is_a_failure() -> None:
    stale = input_verdict(InputKind.MARK, DataState.STALE, reasons=(Reason.HEARTBEAT_MISSING,))
    verdicts = tuple(
        scored_verdict(item.symbol, [stale]) if item.symbol == "ETHUSDT" else item
        for item in healthy_facts().verdicts
    )
    report = evaluate_market_check(healthy_facts(verdicts=verdicts))
    assert {item.check_id for item in report.failed} == {"MI-Q01.mark"}


# --- the notes ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("exchange_ms", "weekend"),
    [
        (FRIDAY_MS, False),
        (SATURDAY_START_MS - 1, False),
        (SATURDAY_START_MS, True),
        (SATURDAY_MS, True),
        (SUNDAY_MS, True),
        (SATURDAY_START_MS + 2 * DAY_MS - 1, True),
        (SATURDAY_START_MS + 2 * DAY_MS, False),
        (MONDAY_MS, False),
    ],
)
def test_the_weekend_note_appears_exactly_on_a_saturday_or_sunday_of_the_exchange(
    exchange_ms: int, weekend: bool
) -> None:
    facts = healthy_facts(exchange_ms=exchange_ms)
    note = weekend_note(facts)
    assert (note is not None) is weekend
    ids = [item.item_id for item in not_verified_items(facts)]
    assert (NV_WEEKEND in ids) is weekend
    if note is not None:
        assert "rates and TradFi sessions are weekend values" in note.reason


def test_the_weekend_note_comes_first_and_says_which_day() -> None:
    notes = not_verified_items(healthy_facts(exchange_ms=SATURDAY_MS))
    assert [item.item_id for item in notes] == [NV_WEEKEND, NV_WINDOW, NV_DEEP_BOOK]
    assert "Saturday" in notes[0].reason
    sunday = not_verified_items(healthy_facts(exchange_ms=SUNDAY_MS))
    assert "Sunday" in sunday[0].reason


def test_without_an_exchange_time_the_host_clock_decides_the_day() -> None:
    saturday_ns = SATURDAY_MS * 1_000_000
    assert exchange_weekday(healthy_facts(exchange_ms=None, created_utc_ns=saturday_ns)) == 5
    monday_ns = MONDAY_MS * 1_000_000
    assert exchange_weekday(healthy_facts(exchange_ms=None, created_utc_ns=monday_ns)) == 0
    assert weekend_note(healthy_facts(exchange_ms=None, created_utc_ns=saturday_ns)) is not None


def test_the_exchange_time_wins_over_the_host_clock() -> None:
    facts = healthy_facts(exchange_ms=MONDAY_MS, created_utc_ns=FETCHED_UTC_NS)  # host: Saturday
    assert exchange_weekday(facts) == 0
    assert weekend_note(facts) is None


def test_an_absurd_exchange_time_falls_back_to_the_host_clock() -> None:
    facts = healthy_facts(exchange_ms=10**30, created_utc_ns=FETCHED_UTC_NS)
    assert exchange_weekday(facts) == 5


def test_a_day_that_cannot_be_determined_is_not_assumed_to_be_a_weekday() -> None:
    facts = healthy_facts(exchange_ms=10**30, created_utc_ns=10**30)
    assert exchange_weekday(facts) is None
    note = weekend_note(facts)
    assert note is not None
    assert "could not be determined" in note.reason


def test_the_window_and_deep_book_notes_are_always_there_and_never_change_the_verdict() -> None:
    report = report_of(exchange_ms=MONDAY_MS)
    assert [item.item_id for item in report.not_verified] == [NV_WINDOW, NV_DEEP_BOOK]
    assert "60 s were observed" in report.not_verified[0].reason
    assert report.passed
