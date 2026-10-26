"""The candle store repairs its series (Phase 3, task T14): holes, overdue bars, re-checks.

The store never fetches; it hands out ``FetchTask`` values (``poll``) and takes the answers back
(``complete``, ``fail``). These tests play the keeper by hand against the synthetic exchange of
``candlekit``: a minute that the stream missed becomes ONE read of at most 499 bars (1 or 2 weight),
a bar that is overdue is looked up once, each closed hour is compared with REST once, and a series
is read again after a reconnect. What the facts say about all of it is checked through the real
``evaluate_candles`` of the data-quality model.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.marketdata.candlekit import (
    DAY_START_MS,
    GRACE_MS,
    HOUR,
    MINUTE,
    SYMBOL,
    TICK,
    Rig,
    candle_of,
    coarse_bar,
    make_rig,
    minute_candle,
)
from tests.unit.marketdata.support import make_policy
from trader.marketdata.candle_store import (
    IN_FLIGHT_MAX_NS,
    LOOKUP_LIMIT,
    CandleSettings,
    ExchangeNow,
    FetchTask,
    TaskKind,
    TaskResult,
)
from trader_domain.candles import (
    PAGE_LIMIT,
    CandleSource,
    Timeframe,
    bar_close_ms,
    kline_weight,
)
from trader_domain.clock import NS_PER_S
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import (
    BarLookup,
    DataState,
    InputVerdict,
    Reason,
    SeriesFacts,
    evaluate_candles,
)

Q = DAY_START_MS + 8 * HOUR  # 08:00:00 UTC
S = NS_PER_S
QUARTER = 15 * MINUTE


def facts_of(rig: Rig, timeframe: Timeframe) -> SeriesFacts:
    found = rig.store.series_facts(SYMBOL)
    assert found is not None
    return next(item for item in found if item.timeframe is timeframe)


def verdict_of(rig: Rig, *, extra_ns: int = 0) -> InputVerdict:
    return evaluate_candles(
        rig.store.series_facts(SYMBOL) or (),
        rig.exchange.now_ms,
        make_policy(),
        rig.clock.monotonic_ns() + extra_ns,
    )


def error(fault: MarketRestFault, retry_after_ns: int | None = None) -> MarketRestError:
    return MarketRestError(fault, "scripted", retry_after_ns=retry_after_ns)


def only(tasks: tuple[FetchTask, ...], kind: TaskKind) -> FetchTask:
    chosen = [task for task in tasks if task.kind is kind]
    assert len(chosen) == 1, tasks
    return chosen[0]


def two_blocks(missing: int) -> Rig:
    """1m history of minutes 0..9 and, after ``missing`` minutes, five more; clock just after."""
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M1, Q, 10)
    second = Q + (10 + missing) * MINUTE
    rig.history(Timeframe.M1, second, 5)
    rig.go_to(second + 5 * MINUTE + 1_000)
    return rig


def seeded(*, hide_quarter: bool = False) -> Rig:
    """Every decision frame has history up to the bar of Q; the minutes reach Q + 29m.

    The clock is at Q; a test moves it to Q + 30m, when the 15m bar of Q + 15m closes.
    """
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M1, Q - 60 * MINUTE, 90)
    rig.history(Timeframe.M15, Q - 10 * QUARTER, 11)
    rig.history(Timeframe.H1, Q - 10 * HOUR, 11)
    rig.history(Timeframe.H4, Q - 10 * 4 * HOUR, 11)
    if hide_quarter:
        rig.exchange.hidden.add((Timeframe.M15, Q + QUARTER))
    return rig


# --- a hole is one read --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("missing", "limit", "weight"),
    [
        (1, 2, 1),
        (3, 4, 1),
        (97, 98, 1),
        (98, 99, 1),
        (99, 100, 2),
        (200, 201, 2),
        (498, 499, 2),
        (600, 499, 2),
    ],
)
def test_a_hole_is_one_read_of_two_to_499_bars_that_costs_one_or_two(
    missing: int, limit: int, weight: int
) -> None:
    rig = two_blocks(missing)
    last_missing = Q + (10 + missing - 1) * MINUTE
    task = only(rig.polled(), TaskKind.GAP)
    assert task.timeframe is Timeframe.M1
    assert task.symbol == SYMBOL
    assert task.target_ms == last_missing
    assert task.end_ms == bar_close_ms(last_missing, Timeframe.M1)
    assert task.limit == limit
    assert PAGE_LIMIT >= task.limit >= LOOKUP_LIMIT
    assert task.weight == weight == kline_weight(limit)


def test_one_hole_is_one_read_at_a_time_and_a_read_that_is_given_back_is_issued_again() -> None:
    rig = two_blocks(5)
    first = only(rig.polled(), TaskKind.GAP)
    assert rig.polled() == ()  # the read is on its way
    assert rig.store.in_flight() == 1
    rig.store.abandon(first)
    again = only(rig.polled(), TaskKind.GAP)
    assert again.ticket != first.ticket
    assert again.target_ms == first.target_ms


def test_the_read_fills_the_hole_and_the_series_is_complete_again() -> None:
    rig = two_blocks(5)
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is not None
    task = only(rig.polled(), TaskKind.GAP)
    assert rig.store.complete(task, rig.exchange.page_for(task)) is TaskResult.APPLIED
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps, coverage.incomplete) == (20, (), False)
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None
    assert [t for t in rig.polled() if t.kind is TaskKind.GAP] == []
    filled = rig.store.closed(SYMBOL, Timeframe.M1)[10]
    assert filled == minute_candle(Q + 10 * MINUTE, source=CandleSource.REST)


def test_a_hole_wider_than_one_page_is_filled_page_after_page_newest_first() -> None:
    rig = two_blocks(600)
    gaps = [t for t in rig.service() if t.kind is TaskKind.GAP]
    # 499 missing bars first, then the 101 that remain and one bar that is held
    assert [(t.limit, t.target_ms) for t in gaps] == [
        (499, Q + 609 * MINUTE),
        (102, Q + 110 * MINUTE),
    ]
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert (coverage.count, coverage.gaps) == (615, ())


def test_the_deadline_of_a_partly_filled_hole_counts_from_the_first_sight() -> None:
    rig = two_blocks(600)
    first_seen = facts_of(rig, Timeframe.M1).hole_since_mono_ns
    task = only(rig.polled(), TaskKind.GAP)
    rig.advance(5_000)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns == first_seen


def test_the_coarser_frames_wait_for_the_minutes_and_then_need_no_read_of_their_own() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 15, skip=[Q + 5 * MINUTE])
    assert len(rig.store.closed(SYMBOL, Timeframe.M5)) == 2  # the bucket with the hole is not built
    assert rig.store.closed(SYMBOL, Timeframe.M15) == ()
    tasks = rig.polled()
    assert [(t.kind, t.timeframe) for t in tasks] == [(TaskKind.GAP, Timeframe.M1)]
    rig.store.complete(tasks[0], rig.exchange.page_for(tasks[0]))
    assert len(rig.store.closed(SYMBOL, Timeframe.M5)) == 3
    assert len(rig.store.closed(SYMBOL, Timeframe.M3)) == 5
    assert len(rig.store.closed(SYMBOL, Timeframe.M15)) == 1
    assert rig.polled() == ()


def test_a_closing_message_that_comes_late_fills_the_hole_without_any_read() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 3)
    rig.live_minute(Q + 4 * MINUTE)  # minute 3 is missing for now
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is not None
    rig.feed(Q + 3 * MINUTE)  # and now its closing message arrives
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None
    assert rig.polled() == ()
    assert [b.open_time_ms for b in rig.store.closed(SYMBOL, Timeframe.M1)] == [
        Q + n * MINUTE for n in range(5)
    ]


# --- a hole the exchange cannot fill -------------------------------------------------------------


def test_a_bar_the_exchange_does_not_have_leaves_the_hole_a_fault_that_is_not_read_again() -> None:
    rig = make_rig(start_ms=Q)
    rig.exchange.hidden.add((Timeframe.M1, Q + 5 * MINUTE))
    rig.run_minutes(Q, 15, skip=[Q + 5 * MINUTE])
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.complete(task, rig.exchange.page_for(task))
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert len(coverage.gaps) == 1
    assert coverage.incomplete
    assert rig.store.counters.absent_gaps == 1
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is not None
    assert [t for t in rig.polled() if t.timeframe is Timeframe.M1] == []


def test_an_unmendable_hole_is_a_gap_for_the_model_after_the_deadline() -> None:
    rig = make_rig(start_ms=Q + 1_000)
    rig.history(Timeframe.M1, Q - 30 * MINUTE, 30)
    rig.history(Timeframe.H1, Q - 11 * HOUR, 11)
    rig.history(Timeframe.H4, Q - 11 * 4 * HOUR, 11)
    rig.history(Timeframe.M15, Q - 11 * QUARTER, 9)  # up to Q - 3 bars
    rig.history(Timeframe.M15, Q - QUARTER, 1)  # and the bar before Q: one bar is missing
    rig.exchange.hidden.add((Timeframe.M15, Q - 2 * QUARTER))
    assert facts_of(rig, Timeframe.M15).hole_since_mono_ns is not None
    task = only(rig.polled(), TaskKind.GAP)
    assert (task.timeframe, task.target_ms) == (Timeframe.M15, Q - 2 * QUARTER)
    rig.store.complete(task, rig.exchange.page_for(task))  # the exchange has no such bar
    assert rig.store.counters.absent_gaps == 1
    deadline = make_policy().backfill_deadline_s
    early = verdict_of(rig)
    assert (early.state, Reason.BACKFILL_PENDING in early.reasons) == (DataState.LAGGING, True)
    late = verdict_of(rig, extra_ns=(deadline + 1) * S)
    assert (late.state, Reason.SERIES_INCOMPLETE in late.reasons) == (DataState.GAP, True)


def test_the_coarser_frames_are_read_themselves_when_the_minutes_cannot_be_mended() -> None:
    rig = make_rig(start_ms=Q)
    rig.exchange.hidden.add((Timeframe.M1, Q + 5 * MINUTE))
    rig.run_minutes(Q, 15, skip=[Q + 5 * MINUTE])
    rig.service()
    fives = {b.open_time_ms: b for b in rig.store.closed(SYMBOL, Timeframe.M5)}
    assert fives[Q + 5 * MINUTE].source is CandleSource.REST  # read from REST, not aggregated
    assert fives[Q].source is CandleSource.AGGREGATED


# --- failures ------------------------------------------------------------------------------------


def test_a_failed_read_is_tried_again_after_two_seconds_then_four() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert rig.polled() == ()
    rig.advance(1_999)
    assert rig.polled() == ()
    rig.advance(1)
    second = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(second, error(MarketRestFault.TIMEOUT))
    rig.advance(3_999)
    assert rig.polled() == ()
    rig.advance(1)
    third = only(rig.polled(), TaskKind.GAP)
    assert rig.store.counters.tasks_failed == 2
    rig.store.complete(third, rig.exchange.page_for(third))
    assert rig.store.counters.tasks_done == 1


def test_the_wait_after_failures_stops_growing_at_thirty_seconds() -> None:
    rig = two_blocks(5)
    rig.usable = False  # time passes: no exchange time, so no overdue bars to look up
    for _ in range(8):
        task = only(rig.polled(), TaskKind.GAP)
        rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
        rig.advance(30_000)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    rig.advance(29_999)
    assert rig.polled() == ()
    rig.advance(1)
    only(rig.polled(), TaskKind.GAP)


def test_a_refusal_that_names_its_wait_is_waited_out_in_full() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(task, error(MarketRestFault.THROTTLED, 40 * S))
    rig.advance(39_999)
    assert rig.polled() == ()
    rig.advance(1)
    only(rig.polled(), TaskKind.GAP)


def test_a_request_the_exchange_rejects_is_not_repeated() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(task, error(MarketRestFault.REJECTED))
    rig.advance(3_600_000)
    assert [t for t in rig.polled() if t.kind is TaskKind.GAP] == []
    assert rig.store.counters.absent_gaps == 1


def test_a_failure_the_shell_cannot_name_is_a_failure_like_any_other() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.fail(task, None)
    assert rig.polled() == ()
    rig.advance(2_000)
    only(rig.polled(), TaskKind.GAP)


def test_a_read_that_never_comes_back_is_written_off_after_two_minutes() -> None:
    rig = two_blocks(5)
    rig.usable = False  # time passes: no exchange time, so no overdue bars to look up
    only(rig.polled(), TaskKind.GAP)
    rig.clock.advance_ns(IN_FLIGHT_MAX_NS)
    assert rig.polled() == ()  # exactly the limit: still on its way
    rig.clock.advance_ns(1)
    only(rig.polled(), TaskKind.GAP)
    assert rig.store.counters.tasks_lost == 1


def test_a_read_is_written_off_after_exactly_120_seconds_and_not_after_a_dozen() -> None:
    """Review B-16 (T14-09): the test above takes the limit from the constant."""
    assert IN_FLIGHT_MAX_NS == 120 * S
    rig = two_blocks(5)
    rig.usable = False
    only(rig.polled(), TaskKind.GAP)
    rig.clock.advance_ns(119 * S)
    assert rig.polled() == ()  # 119 s: still on its way
    assert rig.store.counters.tasks_lost == 0
    assert rig.store.in_flight() == 1
    rig.clock.advance_ns(1 * S + 1)
    only(rig.polled(), TaskKind.GAP)
    assert rig.store.counters.tasks_lost == 1


def test_the_deadline_of_a_hole_counts_from_the_oldest_hole_not_the_newest() -> None:
    """Review B-16 (T14-31): a younger hole must not postpone the GAP verdict of the first one."""
    first = DAY_START_MS + 8 * HOUR
    rig = make_rig(start_ms=first)
    rig.run_minutes(first, 5, skip=(first + 2 * MINUTE,))
    oldest = facts_of(rig, Timeframe.M1).hole_since_mono_ns
    assert oldest is not None
    rig.run_minutes(first + 5 * MINUTE, 6, skip=(first + 7 * MINUTE,))
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert len(coverage.gaps) == 2
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns == oldest


def test_an_answer_for_a_symbol_that_is_gone_is_dropped() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.store.untrack(SYMBOL)
    assert rig.store.complete(task, rig.exchange.page_for(task)) is TaskResult.DROPPED


def test_an_answer_for_another_series_is_refused_and_nothing_is_taken_from_it() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    page = rig.exchange.page_for(task)
    wrong = KlinePage(
        venue=page.venue,
        symbol="ETHUSDT",
        interval=page.interval,
        bars=page.bars,
        forming_dropped=False,
        requested_limit=page.requested_limit,
        end_ms=page.end_ms,
        fetched_utc_ns=page.fetched_utc_ns,
    )
    assert rig.store.complete(task, wrong) is TaskResult.DROPPED
    assert rig.store.counters.bad_pages == 1
    assert rig.store.count(SYMBOL, Timeframe.M1) == 15


def test_a_bar_beyond_the_end_of_the_read_is_not_taken() -> None:
    rig = two_blocks(5)
    task = only(rig.polled(), TaskKind.GAP)
    rig.exchange.ignore_end = True  # an exchange that answers with the newest bars whatever the end
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.counters.beyond_end == 5
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert coverage.count == 15
    assert len(coverage.gaps) == 1  # the hole is still there: nothing that was asked for came


def test_a_forming_bar_in_an_answer_is_never_taken_as_closed() -> None:
    rig = make_rig(start_ms=Q + 10 * MINUTE + 30_000)
    rig.exchange.bad_forming = True
    rig.exchange.ignore_end = True
    rig.history(Timeframe.M1, Q, 8)
    rig.store.request_recheck([SYMBOL])
    task = only(rig.polled(), TaskKind.RECHECK)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.closed(SYMBOL, Timeframe.M1)[-1].open_time_ms == Q + 9 * MINUTE
    assert rig.store.counters.beyond_end >= 1


# --- the clock -----------------------------------------------------------------------------------


def test_without_an_exchange_time_only_the_holes_are_read() -> None:
    rig = two_blocks(5)
    rig.usable = False
    rig.store.request_recheck([SYMBOL])
    tasks = rig.polled()
    assert [t.kind for t in tasks] == [TaskKind.GAP]
    assert rig.store.counters.clock_unusable == 1


# --- an overdue bar is looked up once ------------------------------------------------------------


def test_the_bar_is_overdue_only_after_the_grace_and_then_it_is_looked_up() -> None:
    rig = seeded()
    close = Q + 2 * QUARTER - 1  # the close of the bar of Q + 15m
    rig.go_to(close + GRACE_MS - 1)
    assert rig.polled() == ()
    rig.advance(1)
    task = only(rig.polled(), TaskKind.DUE)
    assert (task.timeframe, task.target_ms, task.limit) == (Timeframe.M15, Q + QUARTER, 2)
    assert task.end_ms == close
    assert task.weight == 1


def test_a_bar_that_is_found_is_filled_and_shown_as_filled_late_until_the_next_one() -> None:
    rig = seeded()
    rig.go_to(Q + 30 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.latest(SYMBOL, Timeframe.M15) == candle_of(
        coarse_bar(Timeframe.M15, Q + QUARTER), Timeframe.M15, source=CandleSource.REST
    )
    assert rig.store.counters.lookups_found == 1
    fact = facts_of(rig, Timeframe.M15)
    assert (fact.lookup, fact.latest_closed_open_ms) == (BarLookup.FOUND, Q + QUARTER)
    assert rig.polled() == ()  # one look-up per overdue bar
    verdict = verdict_of(rig)
    assert (verdict.state, Reason.BAR_FILLED_LATE in verdict.reasons) == (DataState.LAGGING, True)


def test_the_late_fill_is_forgotten_when_the_next_bar_closes_on_time() -> None:
    rig = seeded()
    rig.go_to(Q + 30 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    rig.store.complete(task, rig.exchange.page_for(task))
    rig.run_minutes(Q + 30 * MINUTE, 15)  # the stream is back and the next bar is built on time
    fact = facts_of(rig, Timeframe.M15)
    assert (fact.lookup, fact.latest_closed_open_ms) == (BarLookup.NOT_ASKED, Q + 2 * QUARTER)


def test_a_bar_the_exchange_does_not_have_is_shown_as_missing_and_not_looked_up_again() -> None:
    rig = seeded(hide_quarter=True)
    rig.go_to(Q + 30 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.counters.lookups_missing == 1
    fact = facts_of(rig, Timeframe.M15)
    assert (fact.lookup, fact.latest_closed_open_ms) == (BarLookup.NOT_FOUND, Q)
    verdict = verdict_of(rig)
    assert (verdict.state, Reason.BAR_MISSING in verdict.reasons) == (DataState.STALE, True)
    rig.advance(60_000)
    assert [t for t in rig.polled() if t.timeframe is Timeframe.M15] == []


def test_an_overdue_bar_that_was_not_looked_up_yet_is_lagging_for_the_model() -> None:
    rig = seeded()
    rig.go_to(Q + 30 * MINUTE + 9_000)
    verdict = verdict_of(rig)
    assert (verdict.state, Reason.BAR_OVERDUE in verdict.reasons) == (DataState.LAGGING, True)


def test_a_look_up_that_fails_is_tried_again_after_the_backoff() -> None:
    rig = seeded()
    rig.go_to(Q + 30 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert rig.polled() == ()
    rig.advance(2_000)
    only(rig.polled(), TaskKind.DUE)


def test_a_rejected_look_up_is_not_asked_again_for_that_bar() -> None:
    rig = seeded()
    rig.go_to(Q + 30 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    rig.store.fail(task, error(MarketRestFault.REJECTED))
    rig.advance(30_000)
    assert [t for t in rig.polled() if t.timeframe is Timeframe.M15] == []


def test_a_minute_that_is_overdue_is_looked_up_too() -> None:
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M1, Q - 60 * MINUTE, 68)  # up to Q + 7m
    rig.go_to(Q + 10 * MINUTE + 9_000)
    task = only(rig.polled(), TaskKind.DUE)
    assert (task.timeframe, task.target_ms) == (Timeframe.M1, Q + 9 * MINUTE)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.count(SYMBOL, Timeframe.M1) == 70
    assert facts_of(rig, Timeframe.M1).lookup is BarLookup.FOUND


def test_a_coarser_frame_waits_while_the_minutes_are_behind() -> None:
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M1, Q - 60 * MINUTE, 60)  # the minutes end at Q - 1m: behind
    rig.history(Timeframe.M15, Q - 10 * QUARTER, 10)
    rig.go_to(Q + 30 * MINUTE + 9_000)
    assert {t.timeframe for t in rig.polled()} == {Timeframe.M1}  # the minute is looked up first


def test_a_frame_with_no_bars_is_not_looked_up_at_all() -> None:
    rig = make_rig(start_ms=Q + HOUR)
    assert rig.polled() == ()


# --- each closed hour is compared with REST once -------------------------------------------------


@pytest.mark.parametrize(("timeframe", "minutes"), [(Timeframe.H1, 60), (Timeframe.H4, 240)])
def test_a_closed_hour_or_four_hours_is_compared_with_rest_after_the_grace(
    timeframe: Timeframe, minutes: int
) -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, minutes)

    def of_frame() -> list[FetchTask]:
        return [t for t in rig.polled() if t.kind is TaskKind.VERIFY and t.timeframe is timeframe]

    assert of_frame() == []  # just closed: not yet due
    rig.go_to(Q + minutes * MINUTE - 1 + GRACE_MS - 1)
    assert of_frame() == []
    rig.advance(1)
    (task,) = of_frame()
    assert (task.timeframe, task.target_ms, task.limit) == (timeframe, Q, 2)
    assert task.end_ms == bar_close_ms(Q, timeframe)
    rig.store.complete(task, rig.exchange.page_for(task))
    counters = rig.store.counters
    assert (counters.verified_ok, counters.verify_replaced, counters.verify_missing) == (1, 0, 0)
    held = rig.store.latest(SYMBOL, timeframe)
    assert held is not None
    assert held.source is CandleSource.AGGREGATED
    assert not facts_of(rig, timeframe).rest_mismatch
    assert of_frame() == []  # once


def hour_with_exchange_bar(bar: KlineBar) -> tuple[Rig, FetchTask]:
    rig = make_rig(start_ms=Q)
    rig.exchange.replaced[(Timeframe.H1, Q)] = bar
    rig.run_minutes(Q, 60)
    rig.go_to(Q + HOUR + GRACE_MS)
    return rig, only(rig.polled(), TaskKind.VERIFY)


def test_a_difference_beyond_the_tolerance_replaces_the_bar_by_the_rest_bar_and_is_counted() -> (
    None
):
    exchange_bar = coarse_bar(Timeframe.H1, Q)
    different = replace(exchange_bar, volume=exchange_bar.volume * 2)
    rig, task = hour_with_exchange_bar(different)
    rig.store.complete(task, rig.exchange.page_for(task))
    held = rig.store.latest(SYMBOL, Timeframe.H1)
    assert held is not None
    assert held.source is CandleSource.REST
    assert held.volume == different.volume
    counters = rig.store.counters
    assert (counters.verify_replaced, counters.verified_ok) == (1, 0)
    assert facts_of(rig, Timeframe.H1).rest_mismatch
    rig.run_minutes(Q + HOUR, 60)  # the next hour closes: the correction is history
    assert not facts_of(rig, Timeframe.H1).rest_mismatch


def test_the_model_shows_a_corrected_bar_as_a_warning() -> None:
    exchange_bar = coarse_bar(Timeframe.H1, Q)
    rig, task = hour_with_exchange_bar(replace(exchange_bar, volume=exchange_bar.volume * 2))
    rig.store.complete(task, rig.exchange.page_for(task))
    assert Reason.REST_MISMATCH_REPLACED in verdict_of(rig).reasons


def test_a_difference_of_one_tick_of_price_is_tolerated() -> None:
    exchange_bar = coarse_bar(Timeframe.H1, Q)
    rig, task = hour_with_exchange_bar(replace(exchange_bar, low=exchange_bar.low - TICK))
    rig.store.complete(task, rig.exchange.page_for(task))
    held = rig.store.latest(SYMBOL, Timeframe.H1)
    assert held is not None
    assert held.source is CandleSource.AGGREGATED
    assert rig.store.counters.verified_ok == 1


def test_a_difference_of_more_than_one_tick_of_price_is_not() -> None:
    exchange_bar = coarse_bar(Timeframe.H1, Q)
    rig, task = hour_with_exchange_bar(replace(exchange_bar, low=exchange_bar.low - 2 * TICK))
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.counters.verify_replaced == 1


@pytest.mark.parametrize(("factor", "replaced"), [("1.0009", False), ("1.0011", True)])
def test_a_volume_within_a_tenth_of_a_percent_is_tolerated_and_beyond_it_is_not(
    factor: str, replaced: bool
) -> None:
    exchange_bar = coarse_bar(Timeframe.H1, Q)
    rig, task = hour_with_exchange_bar(
        replace(exchange_bar, volume=exchange_bar.volume * Decimal(factor))
    )
    rig.store.complete(task, rig.exchange.page_for(task))
    assert (rig.store.counters.verify_replaced == 1) is replaced


def test_a_bar_that_rest_does_not_have_is_counted_and_the_aggregate_stays() -> None:
    rig = make_rig(start_ms=Q)
    rig.exchange.hidden.add((Timeframe.H1, Q))
    rig.run_minutes(Q, 60)
    rig.go_to(Q + HOUR + GRACE_MS)
    task = only(rig.polled(), TaskKind.VERIFY)
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.counters.verify_missing == 1
    held = rig.store.latest(SYMBOL, Timeframe.H1)
    assert held is not None
    assert held.source is CandleSource.AGGREGATED
    assert rig.polled() == ()


def test_only_the_two_newest_closes_wait_for_their_comparison() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 180)  # three hours close without a keeper
    rig.go_to(Q + 3 * HOUR + GRACE_MS + 1)
    done = [t for t in rig.service() if t.kind is TaskKind.VERIFY]
    assert [t.target_ms for t in done] == [Q + HOUR, Q + 2 * HOUR]


def test_a_failed_comparison_is_tried_again_and_a_rejected_one_is_dropped() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 60)
    rig.go_to(Q + HOUR + GRACE_MS + 1)
    task = only(rig.polled(), TaskKind.VERIFY)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert [t for t in rig.polled() if t.kind is TaskKind.VERIFY] == []
    rig.advance(2_000)
    again = only(rig.polled(), TaskKind.VERIFY)
    rig.store.fail(again, error(MarketRestFault.REJECTED))
    rig.advance(60_000)
    assert [t for t in rig.polled() if t.kind is TaskKind.VERIFY] == []


# --- after a reconnect ---------------------------------------------------------------------------


def test_a_series_is_read_again_after_a_reconnect_and_the_missed_bars_come_back() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 10)
    rig.go_to(Q + 16 * MINUTE + 1_000)  # six minutes with no stream
    assert rig.store.request_recheck([SYMBOL, "UNKNOWNUSDT"]) == 1
    assert facts_of(rig, Timeframe.M15).hole_since_mono_ns == rig.clock.monotonic_ns()
    task = only(rig.polled(), TaskKind.RECHECK)
    assert (task.timeframe, task.limit) == (Timeframe.M1, 8)  # six missed bars and two known
    assert task.target_ms == Q + 15 * MINUTE
    rig.store.complete(task, rig.exchange.page_for(task))
    assert rig.store.count(SYMBOL, Timeframe.M1) == 16
    assert all(f.hole_since_mono_ns is None for f in rig.store.series_facts(SYMBOL) or ())
    assert len(rig.store.closed(SYMBOL, Timeframe.M15)) == 1  # the quarter hour closed meanwhile
    assert rig.polled() == ()


def test_a_recheck_marks_a_symbol_once_while_it_is_pending() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 3)
    rig.store.request_recheck([SYMBOL])
    rig.store.request_recheck([SYMBOL])
    assert rig.store.counters.rechecks == 1


def test_a_series_with_no_bars_has_nothing_to_read_again() -> None:
    rig = make_rig(start_ms=Q)
    rig.store.request_recheck([SYMBOL])
    assert rig.polled() == ()
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None  # the bootstrap reads it all


def test_a_pending_recheck_becomes_a_gap_for_the_model_after_the_deadline() -> None:
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M15, Q - 11 * QUARTER, 11)
    rig.history(Timeframe.H1, Q - 11 * HOUR, 11)
    rig.history(Timeframe.H4, Q - 11 * 4 * HOUR, 11)
    rig.history(Timeframe.M1, Q - 30 * MINUTE, 30)
    assert verdict_of(rig).state is DataState.FRESH
    rig.store.request_recheck([SYMBOL])
    pending = verdict_of(rig)
    assert (pending.state, Reason.BACKFILL_PENDING in pending.reasons) == (DataState.LAGGING, True)
    deadline = make_policy().backfill_deadline_s
    later = verdict_of(rig, extra_ns=(deadline + 1) * S)
    assert (later.state, Reason.SERIES_INCOMPLETE in later.reasons) == (DataState.GAP, True)


def test_a_failed_recheck_is_tried_again_and_a_rejected_one_is_dropped() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 5)
    rig.go_to(Q + 8 * MINUTE)
    rig.store.request_recheck([SYMBOL])
    task = only(rig.polled(), TaskKind.RECHECK)
    rig.store.fail(task, error(MarketRestFault.SERVER_ERROR))
    assert rig.polled() == ()
    rig.advance(2_000)
    again = only(rig.polled(), TaskKind.RECHECK)
    rig.store.fail(again, error(MarketRestFault.REJECTED))
    assert facts_of(rig, Timeframe.M1).hole_since_mono_ns is None


# --- the facts -----------------------------------------------------------------------------------


def test_a_series_that_is_current_and_whole_is_fresh_for_the_model() -> None:
    rig = make_rig(start_ms=Q)
    rig.history(Timeframe.M15, Q - 11 * QUARTER, 11)
    rig.history(Timeframe.H1, Q - 11 * HOUR, 11)
    rig.history(Timeframe.H4, Q - 11 * 4 * HOUR, 11)
    assert verdict_of(rig).state is DataState.FRESH


def test_a_series_without_history_is_unknown_for_the_model() -> None:
    rig = make_rig(start_ms=Q)
    assert verdict_of(rig).state is DataState.UNKNOWN


# --- more than one hole, a late message, the settings --------------------------------------------


def test_with_two_holes_the_newest_is_read_first() -> None:
    rig = make_rig(start_ms=Q)
    for first, count in ((0, 5), (8, 4), (20, 5)):  # holes: 5 to 7 and 12 to 19
        rig.history(Timeframe.M1, Q + first * MINUTE, count)
    rig.go_to(Q + 25 * MINUTE + 1_000)
    first_task = only(rig.polled(), TaskKind.GAP)
    assert first_task.target_ms == Q + 19 * MINUTE  # the hole nearest to now
    assert first_task.limit == 9  # eight missing bars and one that is held
    rig.store.complete(first_task, rig.exchange.page_for(first_task))
    second_task = only(rig.polled(), TaskKind.GAP)
    assert second_task.target_ms == Q + 7 * MINUTE
    assert second_task.limit == 4


def test_a_closing_message_that_arrives_after_the_grace_is_a_late_fill_until_the_next_bar() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 14)
    rig.live_minute(Q + 14 * MINUTE, lag_ms=GRACE_MS + 2_000)  # the last minute is ten seconds late
    fact = facts_of(rig, Timeframe.M15)
    assert (fact.lookup, fact.latest_closed_open_ms) == (BarLookup.FOUND, Q)
    assert rig.store.counters.late_fills >= 1
    verdict = verdict_of(rig)
    assert Reason.BAR_FILLED_LATE in verdict.reasons
    rig.run_minutes(Q + 15 * MINUTE, 15)  # the next quarter closes on time
    assert facts_of(rig, Timeframe.M15).lookup is BarLookup.NOT_ASKED


def test_a_closing_message_within_the_grace_is_not_late() -> None:
    rig = make_rig(start_ms=Q)
    rig.run_minutes(Q, 14)
    rig.live_minute(Q + 14 * MINUTE, lag_ms=GRACE_MS - 2_000)
    assert facts_of(rig, Timeframe.M15).lookup is BarLookup.NOT_ASKED


def test_the_settings_of_the_store_are_checked() -> None:
    policy = make_policy()
    settings = CandleSettings.from_policy(policy, 30)
    assert (settings.min_days, settings.bar_close_grace_ms) == (30, 8_000)
    assert settings.volume_tolerance == Decimal("0.001")
    for bad in (
        {"min_days": 0, "bar_close_grace_ms": 8_000, "volume_tolerance": Decimal("0.001")},
        {"min_days": 30, "bar_close_grace_ms": 0, "volume_tolerance": Decimal("0.001")},
        {"min_days": 30, "bar_close_grace_ms": 8_000, "volume_tolerance": Decimal(1)},
        {"min_days": 30, "bar_close_grace_ms": 8_000, "volume_tolerance": Decimal(-1)},
        {"min_days": 30, "bar_close_grace_ms": 8_000, "volume_tolerance": Decimal("NaN")},
        {"min_days": 30, "bar_close_grace_ms": 8_000, "volume_tolerance": 0.001},
        {"min_days": True, "bar_close_grace_ms": 8_000, "volume_tolerance": Decimal("0.001")},
    ):
        with pytest.raises(ValueError, match="must be"):
            CandleSettings(**bad)


def test_an_exchange_time_cannot_be_negative() -> None:
    assert ExchangeNow(now_ms=0, uncertainty_ms=0).now_ms == 0
    for now_ms, uncertainty_ms in ((-1, 0), (0, -1), (1.5, 0), (True, 0)):
        with pytest.raises(ValueError, match="non-negative"):
            ExchangeNow(now_ms=now_ms, uncertainty_ms=uncertainty_ms)  # type: ignore[arg-type]
