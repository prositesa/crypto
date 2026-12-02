"""The hub checks (Phase 3, task T15): readiness, watch set, clock, latencies, REST, counters.

The rules these checks keep: an unusable clock makes the lag UNKNOWN (never PASS, decision D13); a
429 leaves the proofs UNKNOWN; ghost rows (symbols the stream sends and the listing does not hold,
LIVE 2026-10-10: eight of them all day) are a WARN and never a FAIL (decision D23); a flood of
unreadable frames is a FAIL and a few are a WARN.
"""

from dataclasses import replace
from typing import Any, Final

import pytest

from tests.unit.binance_market.rest_support import decoded
from tests.unit.domain.market_support import FETCHED_UTC_NS, load_capture
from tests.unit.marketcheck.support import (
    global_verdict_of,
    healthy_facts,
    input_verdict,
    make_diagnostics,
    make_health,
)
from tests.unit.marketdata.support import estimate
from trader.adapters.binance.parse_market_rest import parse_mark_prices
from trader.marketdata.feeds import FeedCounters
from trader.marketdata.health import RestPoolHealth, StoreCounters
from trader.marketdata.link import HealthFlag
from trader.marketdata.reconcile import ReconcileCounters
from trader.sys.marketcheck.checks_hub import (
    CHECK_CLOCK,
    CHECK_COUNTERS,
    CHECK_LATENCY,
    CHECK_LOOP_LAG,
    CHECK_READY,
    CHECK_RECONCILE,
    CHECK_RECONNECTS,
    CHECK_REST_RTT,
    CHECK_RESUME,
    CHECK_WATCH,
    PARSE_ERROR_FAIL_PERCENT,
    check_clock,
    check_counters,
    check_latency,
    check_loop_lag,
    check_ready,
    check_reconcile,
    check_reconnects,
    check_rest_rtt,
    check_resume,
    check_watch,
)
from trader.sys.marketcheck.facts import MarketFacts, WatchFacts
from trader.sys.preflight.model import CheckStatus
from trader_domain.clock import ClockOffsetState, OffsetEstimate, OffsetReason
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, InputKind, Reason, WindowStats

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN


# --- MD.hub.ready and MD.watch --------------------------------------------------------------------


def test_a_ready_hub_passes() -> None:
    result = check_ready(healthy_facts())
    assert result.check_id == CHECK_READY == "MD.hub.ready"
    assert result.status is PASS


def test_a_hub_that_was_still_waiting_is_unknown_and_names_what_it_waited_for() -> None:
    facts = healthy_facts(ready=False, ready_missing=("proof:COIN_M", "first_verdicts"))
    result = check_ready(facts)
    assert result.status is UNKNOWN
    assert "proof:COIN_M, first_verdicts" in result.detail
    assert result.observed == "missing: proof:COIN_M, first_verdicts"


def test_the_requested_symbols_that_the_hub_took_pass() -> None:
    watch = WatchFacts(requested=("BTCUSDT", "ETHUSDT"), watched=("BTCUSDT", "ETHUSDT"))
    result = check_watch(healthy_facts(watch=watch))
    assert result.check_id == CHECK_WATCH == "MD.watch"
    assert result.status is PASS
    assert result.observed == "2 symbols watched (requested): BTCUSDT, ETHUSDT"


def test_a_requested_symbol_the_hub_refused_is_a_failure_with_the_reason_of_each() -> None:
    watch = WatchFacts(
        requested=("BTCUSDT", "TYPOUSDT", "OMGUSDT", "ETHUSDT"),
        watched=("BTCUSDT",),
        unknown=("TYPOUSDT",),
        not_trading=("OMGUSDT",),
        over_limit=("ETHUSDT",),
    )
    result = check_watch(healthy_facts(watch=watch))
    assert result.status is FAIL
    assert "not listed: TYPOUSDT" in result.detail
    assert "not TRADING: OMGUSDT" in result.detail
    assert "beyond book.max_symbols: ETHUSDT" in result.detail


def test_a_default_set_that_misses_a_role_is_a_warning() -> None:
    watch = WatchFacts(
        requested=(), watched=("BTCUSDT",), missing_roles=("GOLD_TRADIFI",), ambiguous_roles=()
    )
    result = check_watch(healthy_facts(watch=watch))
    assert result.status is WARN
    assert "GOLD_TRADIFI" in result.detail
    assert "default reference set" in result.observed


def test_roles_do_not_warn_when_symbols_were_requested() -> None:
    watch = WatchFacts(
        requested=("BTCUSDT",), watched=("BTCUSDT",), missing_roles=("GOLD_TRADIFI",)
    )
    assert check_watch(healthy_facts(watch=watch)).status is PASS


def test_a_watch_set_of_nothing_is_unknown() -> None:
    result = check_watch(healthy_facts(watch=WatchFacts(requested=(), watched=())))
    assert result.status is UNKNOWN


# --- MD.clock -------------------------------------------------------------------------------------


def test_a_usable_clock_estimate_passes_under_the_clock_id() -> None:
    result = check_clock(healthy_facts())
    assert result.check_id == CHECK_CLOCK == "MD.clock"
    assert result.status is PASS
    assert "offset -129 ms" in result.observed
    assert "+/-146 ms" in result.observed


def test_no_clock_estimate_at_all_is_unknown() -> None:
    result = check_clock(healthy_facts(clock=None))
    assert result.status is UNKNOWN
    assert "no clock estimate" in result.detail


def test_an_estimate_with_no_sample_is_unknown_not_pass() -> None:
    nothing = OffsetEstimate(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.NO_SAMPLE,),
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=0,
    )
    assert check_clock(healthy_facts(clock=nothing)).status is UNKNOWN


def test_a_clock_that_stepped_is_a_failure() -> None:
    stepped = OffsetEstimate(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.CLOCK_STEPPED,),
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=3,
    )
    assert check_clock(healthy_facts(clock=stepped)).status is FAIL


def test_a_degraded_estimate_is_a_warning() -> None:
    degraded = replace(
        estimate(-129, 146), state=ClockOffsetState.DEGRADED, reasons=(OffsetReason.RESYNC_OVERDUE,)
    )
    assert check_clock(healthy_facts(clock=degraded)).status is WARN


# --- MI-Q06.latency and the other global inputs ---------------------------------------------------


def test_normal_lag_passes_with_the_numbers_a_person_needs() -> None:
    result = check_latency(healthy_facts())
    assert result.check_id == CHECK_LATENCY == "MI-Q06.latency"
    assert result.status is PASS
    assert result.observed == (
        "lag p50 100 ms, p95 300 ms over 200 frames; excess over the baseline minimum 20 ms; "
        "clock uncertainty +/-146 ms"
    )


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        (DataState.LAGGING, Reason.LAG_ABOVE_WARN, WARN),
        (DataState.STALE, Reason.LAG_ABOVE_MAX, FAIL),
        (DataState.STALE, Reason.LAG_EXCESS_FAIL, FAIL),
        (DataState.UNKNOWN, Reason.CLOCK_UNUSABLE, UNKNOWN),
        (DataState.UNKNOWN, Reason.LAG_SAMPLES_INSUFFICIENT, UNKNOWN),
    ],
)
def test_the_latency_check_follows_the_hub_verdict_and_unknown_is_never_pass(
    state: DataState, reason: Reason, expected: CheckStatus
) -> None:
    judged = input_verdict(InputKind.LATENCY, state, reasons=(reason,))
    result = check_latency(healthy_facts(global_verdict=global_verdict_of(judged)))
    assert result.status is expected
    assert reason.value in result.detail


def test_an_unusable_clock_shows_no_uncertainty_and_no_lag_sample_is_said() -> None:
    facts = healthy_facts(clock=estimate(usable=False), health=make_health(lag=None))
    assert check_latency(facts).observed == "no lag sample; clock uncertainty n/a"


def test_the_rest_round_trip_is_shown_per_host() -> None:
    result = check_rest_rtt(healthy_facts())
    assert result.check_id == CHECK_REST_RTT == "MI-Q06.rest-rtt"
    assert result.status is PASS
    assert result.observed == "fapi 292 ms, dapi 185 ms"


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        (DataState.LAGGING, Reason.REST_RTT_WARN, WARN),
        (DataState.STALE, Reason.REST_RTT_FAIL, FAIL),
        (DataState.UNKNOWN, Reason.REST_RTT_UNMEASURED, UNKNOWN),
    ],
)
def test_the_rest_round_trip_check_follows_the_hub_verdict(
    state: DataState, reason: Reason, expected: CheckStatus
) -> None:
    evidence = (("rtt_fapi_ms", 4_100),)
    judged = input_verdict(InputKind.REST_RTT, state, reasons=(reason,), evidence=evidence)
    result = check_rest_rtt(healthy_facts(global_verdict=global_verdict_of(judged)))
    assert result.status is expected
    assert "fapi 4100 ms" in result.observed


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        (DataState.FRESH, None, PASS),
        (DataState.LAGGING, Reason.LOOP_LAG_WARN, WARN),
        (DataState.STALE, Reason.LOOP_LAG_FAIL, FAIL),
        (DataState.UNKNOWN, Reason.LOOP_LAG_UNMEASURED, UNKNOWN),
    ],
)
def test_the_loop_lag_check_follows_the_hub_verdict(
    state: DataState, reason: Reason | None, expected: CheckStatus
) -> None:
    judged = input_verdict(InputKind.LOOP_LAG, state, reasons=None if reason is None else (reason,))
    result = check_loop_lag(healthy_facts(global_verdict=global_verdict_of(judged)))
    assert result.check_id == CHECK_LOOP_LAG == "MD.loop-lag"
    assert result.status is expected
    assert result.observed == "p99 5 ms over 600 ticks"


def test_a_loop_without_a_sample_says_so() -> None:
    assert check_loop_lag(healthy_facts(health=make_health(loop_lag=None))).observed == "no sample"
    ticks = WindowStats(n=0, p50=None, p95=None, p99=None)
    assert "n/a" in check_loop_lag(healthy_facts(health=make_health(loop_lag=ticks))).observed


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        (DataState.LAGGING, Reason.RECONNECT_BURST, WARN),
        (DataState.STALE, Reason.RECONNECT_STORM, FAIL),
    ],
)
def test_a_reconnect_burst_warns_and_a_storm_fails(
    state: DataState, reason: Reason, expected: CheckStatus
) -> None:
    judged = input_verdict(InputKind.RECONNECTS, state, reasons=(reason,))
    result = check_reconnects(healthy_facts(global_verdict=global_verdict_of(judged)))
    assert result.check_id == CHECK_RECONNECTS == "MD.reconnects"
    assert result.status is expected


def test_a_pending_resume_is_unknown() -> None:
    judged = input_verdict(InputKind.RESUME, DataState.UNKNOWN, reasons=(Reason.RESYNC_PENDING,))
    result = check_resume(healthy_facts(global_verdict=global_verdict_of(judged)))
    assert result.check_id == CHECK_RESUME == "MD.resume"
    assert result.status is UNKNOWN
    assert "MD-04.RESYNC_PENDING" in result.detail
    assert check_resume(healthy_facts()).status is PASS


# --- MD.rest.reconcile ----------------------------------------------------------------------------


def reconcile_facts(**counter_fields: Any) -> MarketFacts:
    base = ReconcileCounters(passes=4, rows=120, current=110, seeded=10)
    return healthy_facts(diagnostics=make_diagnostics(reconcile=replace(base, **counter_fields)))


def test_proofs_that_agree_with_the_streams_pass() -> None:
    result = check_reconcile(healthy_facts())
    assert result.check_id == CHECK_RECONCILE == "MD.rest.reconcile"
    assert result.status is PASS
    assert "4 passes (0 failed)" in result.observed
    assert "weight used about 40 of 2400 a minute" in result.observed


def test_no_pass_yet_proves_nothing() -> None:
    result = check_reconcile(reconcile_facts(passes=0))
    assert result.status is UNKNOWN
    assert "no reconcile pass completed" in result.detail


def test_a_429_leaves_the_proofs_unknown() -> None:
    result = check_reconcile(reconcile_facts(throttled=1))
    assert result.status is UNKNOWN
    assert "HTTP 429" in result.detail


def test_a_throttled_pool_is_unknown_and_a_banned_one_is_a_failure() -> None:
    pool = RestPoolHealth(
        used_estimate=2_400,
        limit_per_minute=2_400,
        cap_non_protect=1_200,
        own_in_window=10,
        banned=False,
        throttled=True,
    )
    assert check_reconcile(healthy_facts(health=make_health(rest_pool=pool))).status is UNKNOWN
    banned = replace(pool, banned=True, throttled=False)
    result = check_reconcile(healthy_facts(health=make_health(rest_pool=banned)))
    assert result.status is FAIL
    assert "418" in result.detail


def test_a_throttled_read_in_the_failures_is_unknown_too() -> None:
    result = check_reconcile(reconcile_facts(failures={"THROTTLED": 1}))
    assert result.status is UNKNOWN


def test_a_row_with_the_same_id_and_another_top_is_a_failure() -> None:
    result = check_reconcile(reconcile_facts(mismatches=1))
    assert result.status is FAIL
    assert "same update id as the stream" in result.detail


def test_failed_passes_and_streams_behind_rest_are_warnings() -> None:
    assert check_reconcile(reconcile_facts(passes_failed=1)).status is WARN
    behind = check_reconcile(reconcile_facts(gaps=2, books_behind=1))
    assert behind.status is WARN
    assert "2 streams were behind REST and 1 books" in behind.detail


def test_a_host_without_a_proof_yet_is_unknown() -> None:
    facts = healthy_facts(ready=False, ready_missing=("proof:COIN_M",))
    result = check_reconcile(facts)
    assert result.status is UNKNOWN
    assert "proof:COIN_M" in result.detail


def test_a_fail_outranks_an_unknown_in_the_reconcile_check() -> None:
    facts = reconcile_facts(passes=0, mismatches=1)
    assert check_reconcile(facts).status is FAIL


def test_a_hub_without_a_pool_report_still_has_a_reconcile_check() -> None:
    result = check_reconcile(healthy_facts(health=make_health(rest_pool=None)))
    assert result.status is PASS
    assert "pool not reported" in result.observed


# --- MD.hub.counters ------------------------------------------------------------------------------


def counters_facts(frames_per_link: int = 12_000, **fields: Any) -> MarketFacts:
    counters = replace(StoreCounters(tops_applied=5_000, marks_applied=2_000), **fields)
    links = tuple(replace(link, frames=frames_per_link) for link in healthy_facts().connections)
    return healthy_facts(connections=links, health=make_health(counters=counters))


def ghost_names() -> tuple[str, ...]:
    """The symbols of the captured mark price answer that the captured listing does not hold."""
    listed = {row["symbol"] for row in load_capture("fapi")["rows"]}
    batch = parse_mark_prices(
        ContractVenue.USD_M, decoded("premium_index_fapi.json"), FETCHED_UTC_NS
    )
    return tuple(sorted(tick.symbol for tick in batch.value.ticks if tick.symbol not in listed))


def test_clean_counters_pass_and_unread_kinds_are_information_only() -> None:
    result = check_counters(counters_facts(unknown_events=50, duplicate_tops=5))
    assert result.check_id == CHECK_COUNTERS == "MD.hub.counters"
    assert result.status is PASS
    assert "5000 tops and 2000 marks applied" in result.observed
    assert "unread kinds 50" in result.observed


def test_ghost_rows_are_a_warning_and_never_a_failure() -> None:
    names = ghost_names()
    assert names == ("EOSUSDT", "FRONTUSDT", "MATICUSDT")
    result = check_counters(counters_facts(ghost_rows=8_000, ghost_samples=names))
    assert result.status is WARN
    assert "8000 rows of symbols that are not in the listing" in result.detail
    assert "EOSUSDT, FRONTUSDT, MATICUSDT" in result.detail


@pytest.mark.parametrize(
    ("field", "sentence"),
    [
        ("st_mismatches", "3 rows named the other host family (st) and were dropped."),
        ("overage_dropped", "3 elements were older than data.max_msg_age_ms at receipt."),
        ("nonpositive_quotes", "3 tops had a zero price or quantity (judged by MI-Q02)."),
        ("id_regressions", "3 tops went back in update id and were dropped."),
        ("mark_regressions", "3 mark prices went back in event time."),
        ("overflow_resyncs", "3 depth buffers overflowed and were rebuilt."),
    ],
)
def test_each_filtered_or_lost_item_is_a_warning(field: str, sentence: str) -> None:
    result = check_counters(counters_facts(**{field: 3}))
    assert result.status is WARN
    assert result.detail == sentence


def test_dropped_feed_items_are_a_warning() -> None:
    feeds = FeedCounters(
        published=10,
        delivered=5,
        pending=0,
        conflated=0,
        dropped=4,
        rejected=1,
        high_water=3,
        refused_closed=0,
    )
    facts = healthy_facts(health=make_health(feeds=feeds))
    result = check_counters(facts)
    assert result.status is WARN
    assert "5 event feed items were dropped or refused" in result.detail


def test_conflated_items_are_by_design_and_do_not_warn() -> None:
    feeds = FeedCounters(
        published=10,
        delivered=5,
        pending=0,
        conflated=5,
        dropped=0,
        rejected=0,
        high_water=3,
        refused_closed=0,
    )
    assert check_counters(healthy_facts(health=make_health(feeds=feeds))).status is PASS


def test_a_few_unreadable_frames_warn_and_a_flood_fails_at_one_percent_of_the_frames() -> None:
    assert PARSE_ERROR_FAIL_PERCENT == 1
    total = 1_000
    frames_each = total // len(healthy_facts().connections)
    below = counters_facts(frames_each, malformed_frames=9, malformed_samples=("bad frame",))
    at = counters_facts(frames_each, malformed_frames=10, malformed_samples=("bad frame",))
    assert check_counters(below).status is WARN
    flood = check_counters(at)
    assert flood.status is FAIL
    assert "does not understand the wire" in flood.detail
    assert "bad frame" in flood.detail


def test_rejected_mark_rows_count_as_parse_errors() -> None:
    result = check_counters(counters_facts(mark_rows_rejected=2))
    assert result.status is WARN
    assert "2 frames or elements could not be read" in result.detail


def test_a_crashed_hub_task_or_a_leaked_one_is_a_failure() -> None:
    crashed = make_diagnostics(crash_count=1, crash_samples=("publish: ValueError",))
    result = check_counters(healthy_facts(diagnostics=crashed))
    assert result.status is FAIL
    assert "publish: ValueError" in result.detail
    assert (
        check_counters(healthy_facts(diagnostics=make_diagnostics(leaked_tasks=1))).status is FAIL
    )
    flagged = make_diagnostics(flags=frozenset({HealthFlag.TASK_CRASHED}))
    assert check_counters(healthy_facts(diagnostics=flagged)).status is FAIL


def test_a_pipe_that_delivered_nothing_is_unknown() -> None:
    result = check_counters(counters_facts(tops_applied=0, marks_applied=0))
    assert result.status is UNKNOWN
    assert "delivered nothing" in result.detail


def test_the_counters_check_is_ascii() -> None:
    result = check_counters(counters_facts(ghost_rows=1, ghost_samples=("币安人生USDT",)))
    assert result.detail.isascii()
    assert "\\u5e01" in result.detail
