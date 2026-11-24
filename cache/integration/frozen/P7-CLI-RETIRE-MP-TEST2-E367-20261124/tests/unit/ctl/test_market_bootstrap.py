"""``market bootstrap`` as a user runs it (Phase 3, task T17).

Without ``--run`` the command reads the two listings and prints the plan of the history reads: the
numbers are those of the planner of task T6 (``plan_history``) over the tier of task T14
(``tier_of``), and no klines request is made. With ``--run`` the plan is printed before the first
page, then run paced to ``intel.history.weight_per_min`` into a store that lives in memory
only; a 429 stops it;
the output has the per-frame table, the coverage, the holes, the budget and the cross-check of one
stored series against a fresh REST read. The exchange is the synthetic minute market of
``tests.unit.marketdata.candlekit`` (its structure is the captured one).
"""

import re
from typing import Final

import pytest

from tests.unit.ctl.market_support import (
    MarketResult,
    ScenarioMarketWiring,
    make_wiring,
    run_market_ctl,
)
from tests.unit.marketdata.candlekit import DAY_START_MS, HOUR, MINUTE
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED, EXIT_USAGE
from trader.admin.ctl.market_plan import bootstrap_first_lines, bootstrap_first_plan
from trader.marketdata.history import tier_of
from trader_domain.candles import HistoryPlan, HistoryScope, Timeframe, plan_history
from trader_domain.clock import NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault

S: Final = NS_PER_S
THROTTLE: Final = MarketRestError(MarketRestFault.THROTTLED, "too many requests", http_status=429)
DOWN: Final = MarketRestError(MarketRestFault.TIMEOUT, "the read timed out")
REFUSED_FOR_7_S: Final = MarketRestError(
    MarketRestFault.BUDGET_REFUSED, "the local budget refused", retry_after_ns=7 * S
)
WATCH_SYMBOLS: Final = (
    "BTCUSDT",
    "ETHUSDT",
    "XAUUSDT",
    "BTCUSDT_261225",
    "BTCUSD_PERP",
    "BTCUSDC",
)
"""The reference symbols the listing of the test hub holds (one per role, BTCUSDC "if listed")."""
TRADING_IN_THE_RIG: Final = 13


def flat(result: MarketResult) -> str:
    return " ".join(result.stdout.split())


def bootstrap(
    *args: str, wiring: ScenarioMarketWiring | None = None
) -> tuple[MarketResult, ScenarioMarketWiring]:
    used = make_wiring(sessions=True) if wiring is None else wiring
    return run_market_ctl(["market", "bootstrap", *args], used), used


def klines_calls(wiring: ScenarioMarketWiring) -> int:
    assert wiring.exchange is not None
    return len(wiring.exchange.calls)


def planned(scope: HistoryScope, wiring: ScenarioMarketWiring) -> tuple[list[str], HistoryPlan]:
    """The plan the planner makes for the symbols of the test hub (an independent computation)."""
    records = [
        record
        for listing in wiring.rig.rest.listings.values()
        for record in listing.records
        if record.is_trading
    ]
    symbols = (
        list(WATCH_SYMBOLS) if scope is HistoryScope.WATCH else sorted(r.symbol for r in records)
    )
    tier = tier_of(scope, symbols, 30)
    now_ms = wiring.rig.clock.now_utc_ns() // 1_000_000
    plan = plan_history([tier], now_ms, uncertainty_ms=1_000)
    return symbols, plan


# --- the plan, without --run ----------------------------------------------------------------------


def test_without_run_only_the_two_listings_are_read_and_no_page() -> None:
    result, wiring = bootstrap()
    assert result.code == EXIT_OK
    assert result.stderr == ""
    assert sorted(call.name for call in wiring.rig.rest.calls) == ["listing", "listing"]
    assert klines_calls(wiring) == 0
    assert wiring.rig.events == []  # no connection either
    assert "Nothing was read but the two listings. Add --run" in flat(result)


def test_the_plan_line_says_two_requests_and_comes_before_the_first() -> None:
    result, wiring = bootstrap()
    printed = "\n".join(bootstrap_first_plan(run=False).lines()) + "\n"
    assert printed.startswith(
        "This command makes 2 REST requests (weight 2) and opens no WebSocket"
    )
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)


def test_the_three_scopes_are_printed_with_the_arithmetic_of_the_planner() -> None:
    result, wiring = bootstrap()
    text = flat(result)
    for scope, frames, pages, weight in (
        (HistoryScope.WATCH, 8, 84, 168),
        (HistoryScope.UNIVERSE, 3, 39, 78),
        (HistoryScope.UNIVERSE_FULL, 8, 104, 208),
    ):
        symbols, plan = planned(scope, wiring)
        assert len(plan.pages) == pages
        assert plan.total_weight == weight
        assert (
            f"scope {scope.value}: {len(symbols)} symbols x {frames} frames = {pages} requests, "
            f"weight {weight}, about "
        ) in text


def test_the_watch_scope_is_six_symbols_of_fourteen_pages_and_twenty_eight_weight() -> None:
    # MARKET_INTELLIGENCE: 30 days of 15m is six pages, of 1h two, of 4h one, the rest one each
    result, _ = bootstrap("--scope", "watch")
    text = flat(result)
    assert (
        "scope watch: 6 symbols x 8 frames = 84 requests, weight 168, about 17 s at 600/min" in text
    )
    assert "scope universe:" not in text
    for symbol in WATCH_SYMBOLS:
        assert symbol in text


def test_the_time_is_said_in_seconds_up_to_two_minutes_and_in_minutes_beyond() -> None:
    from trader.admin.ctl.market_render_history import duration_text  # noqa: PLC0415

    assert duration_text(17) == "17 s"
    assert duration_text(120) == "120 s"
    assert duration_text(121) == "2.0 min"
    assert duration_text(492) == "8.2 min"  # the universe in three frames: 4,914 weight at 600
    assert duration_text(1_310.4) == "21.8 min"  # all eight frames: 13,104 weight at 600


def test_a_scope_can_be_chosen_and_its_frames_narrowed() -> None:
    result, wiring = bootstrap("--scope", "universe", "--frames", "1h,4h")
    text = flat(result)
    assert (
        f"scope universe: {TRADING_IN_THE_RIG} symbols x 2 frames = {TRADING_IN_THE_RIG * 2} "
        f"requests, weight {TRADING_IN_THE_RIG * 4}"
    ) in text
    assert "frames: 1h, 4h" in text
    assert klines_calls(wiring) == 0


def test_the_frames_of_the_plan_are_those_asked_for_in_every_scope_that_has_them() -> None:
    result, _ = bootstrap("--frames", "1m")
    text = flat(result)
    assert "scope watch:" in text
    assert "scope universe-full:" in text
    assert "scope universe:" not in text  # 1m is not a frame of the plain universe


def test_frames_that_leave_nothing_of_the_named_scope_are_a_usage_error() -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(
        ["market", "bootstrap", "--scope", "universe", "--frames", "1m"], wiring
    )
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert wiring.events == []


def test_a_listing_that_cannot_be_read_is_not_verified_and_nothing_is_planned() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.listing_errors = {}
    wiring.rig.rest.broken = {"listing": DOWN}
    result, _ = bootstrap("--run", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert klines_calls(wiring) == 0
    text = flat(result)
    assert "A listing was not read" in text or "listing" in text
    assert re.search(r"\[UNKNOWN\]\s+MD\.bootstrap\.plan", result.stdout)
    assert "Reading" not in text


def test_a_429_on_a_listing_says_how_long_to_wait_and_reads_nothing_more() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.failures = {"listing": [THROTTLE]}
    result, _ = bootstrap(wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert [call.name for call in wiring.rig.rest.calls] == ["listing"]
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert "HTTP 429" in flat(result)


# --- --run ----------------------------------------------------------------------------------------


def test_run_without_a_scope_runs_the_watch_scope_and_reads_every_page_of_the_plan() -> None:
    result, wiring = bootstrap("--run")
    assert result.code == EXIT_OK, result.stdout
    _, plan = planned(HistoryScope.WATCH, wiring)
    assert plan.total_weight == 168
    pages = klines_calls(wiring)
    assert pages == 84 + 1  # the pages of the plan and the one fresh read of the cross-check
    text = flat(result)
    assert "84 of 84 pages read" in text
    assert "weight charged 168 of 168 planned" in text
    assert "Reading 84 pages of scope watch now" in text
    assert [call.name for call in wiring.rig.rest.calls].count("time") == 1


def test_the_plan_is_printed_before_the_first_page_is_read() -> None:
    result, wiring = bootstrap("--run")
    assert wiring.stdout_at_runtime == "\n".join(bootstrap_first_lines(run=True)) + "\n"
    assert bootstrap_first_plan(run=True).requests == 3
    head, tail = result.stdout.split("Reading 84 pages", 1)
    assert "scope watch: 6 symbols x 8 frames = 84 requests, weight 168" in head
    assert "progress " not in head
    assert "progress 1/84 pages" in tail


TOTAL: Final = re.compile(r"(\d+) REST requests, weight (\d+) in all")
STATED: Final = re.compile(r"makes (\d+) REST requests \(weight (\d+)\)")


@pytest.mark.parametrize("scope", ["watch", "universe"])
def test_no_printed_number_is_below_what_the_run_asks_for(scope: str) -> None:
    """Hardening finding H7-F2: line 1 of ``--run`` said '3 REST requests (weight 3)' and then
    the run read every page of the plan plus one cross-check page. Now line 1 states only the
    three first requests as such, points at the plan, and the plan states the exact total."""
    result, wiring = bootstrap("--run", "--scope", scope)
    assert result.code == EXIT_OK, result.stdout
    made = len(wiring.rig.rest.calls)
    first_line = " ".join(result.stdout.split("\n\n", 1)[0].split())
    assert first_line.startswith(
        "This command first makes 3 REST requests (weight 3) for the two listings and the "
        "exchange time, then reads the pages of the plan printed below"
    )
    assert "plus 1 page (weight 2) to check a series" in first_line
    for stated in STATED.findall(first_line):  # no sentence of line 1 claims a smaller total
        assert stated == ("3", "3")
    [(requests, weight)] = TOTAL.findall(flat(result))
    pages = klines_calls(wiring) - 1
    assert int(requests) == made == 3 + pages + 1
    assert int(weight) == 3 + 2 * pages + 2


def test_the_pages_are_the_pages_of_the_plan_newest_first_with_an_end_time() -> None:
    _, wiring = bootstrap("--run", "--frames", "1h", "--scope", "watch")
    calls = wiring.exchange.calls  # type: ignore[union-attr]
    pages = [call for call in calls if call.end_ms is not None]
    assert [call for call in calls if call.end_ms is None] == calls[-1:]  # the cross-check, last
    assert {(call.symbol, call.timeframe) for call in pages} == {(s, "1h") for s in WATCH_SYMBOLS}
    assert all(call.limit == 499 for call in pages)  # every page has an explicit end
    by_symbol: dict[str, list[int]] = {}
    for call in pages:
        by_symbol.setdefault(call.symbol, []).append(call.end_ms)  # type: ignore[arg-type]
    for ends in by_symbol.values():
        assert len(ends) == 2  # 30 days of 1h bars: two pages
        assert ends[0] > ends[1]  # the newest page first, the older one ends before it begins
        assert ends[0] - ends[1] == 499 * HOUR  # contiguous


def test_the_table_shows_how_the_series_of_each_frame_ended_and_what_they_hold() -> None:
    result, _ = bootstrap("--run")
    lines = result.stdout.splitlines()
    rows = {
        line.split()[0]: line.split()
        for line in lines
        if re.match(r"^  (1m|3m|5m|15m|30m|1h|4h|1d)\s+\d", line)
    }
    assert set(rows) == {frame.value for frame in Timeframe}
    for frame, columns in rows.items():
        assert columns[1:4] == ["6", "6", "0"], frame  # six series, six complete, none short
    assert int(rows["15m"][7]) == 6 * 6 * 499  # six symbols, six pages of 499 bars
    assert int(rows["1h"][7]) == 6 * 2 * 499
    assert int(rows["1d"][7]) == 6 * 499
    assert "GAPS none: no hole in any stored series" in flat(result)


def test_one_stored_series_is_compared_with_a_fresh_rest_read() -> None:
    result, _ = bootstrap("--run", "--frames", "1h")
    text = flat(result)
    assert "CROSS BTCUSDT 1h against a fresh REST read: 498 bars compared, 0 differ" in text
    assert re.search(r"\[PASS\]\s+MD\.bootstrap\.crosscheck", result.stdout)


def test_the_run_is_paced_and_charged_to_the_plan_and_the_report_says_so() -> None:
    result, _ = bootstrap("--run")
    text = flat(result)
    assert re.search(r"at most (\d+) in any minute \(pace 600\)", text)
    assert int(re.search(r"at most (\d+) in any minute", text).group(1)) <= 600  # type: ignore[union-attr]
    assert re.search(r"\[PASS\]\s+MD\.bootstrap\.weight", result.stdout)
    assert re.search(r"\[PASS\]\s+MD\.bootstrap\.pages", result.stdout)
    assert "At most about 5 MB of bars are held in memory" in text


def test_a_run_longer_than_a_minute_keeps_to_the_pace_of_the_registry() -> None:
    wiring = make_wiring(sessions=True)
    wiring.history_overrides = {"weight_per_min": 10}  # 24 weight of 1h pages: more than a minute
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_OK, result.stdout[-3000:]
    exchange = wiring.exchange
    assert exchange is not None
    pages = [call for call in exchange.calls if call.end_ms is not None]
    assert len(pages) == 12
    assert exchange.peak_weight_in(60 * S) <= 10 + 2  # the pages, plus the cross-check read
    span_s = (pages[-1].at_mono_ns - pages[0].at_mono_ns) / S
    assert span_s >= 60  # 24 weight at 10 a minute takes at least a minute
    text = flat(result)
    assert re.search(r"at most (\d+) in any minute \(pace 10\)", text)
    assert int(re.search(r"at most (\d+) in any minute", text).group(1)) <= 10  # type: ignore[union-attr]
    assert "about 2.4 min at 10/min" in text


def test_progress_is_printed_about_every_tenth_of_the_pages() -> None:
    result, _ = bootstrap("--run")
    steps = re.findall(r"^progress (\d+)/84 pages \((\d+)%\)", result.stdout, re.MULTILINE)
    assert 8 <= len(steps) <= 12
    assert [int(done) for done, _ in steps] == sorted(int(done) for done, _ in steps)
    assert int(steps[-1][0]) == 84
    assert int(steps[-1][1]) == 100


def test_a_429_stops_the_run_and_says_how_long_to_wait() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.fail_at = {5: THROTTLE}  # type: ignore[union-attr]
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert klines_calls(wiring) < 12 // 2 + 4  # nothing new started after the stop
    text = flat(result)
    assert "STOPPED THROTTLED: wait at least 30 s" in text
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert re.search(r"\[UNKNOWN\]\s+MD\.bootstrap\.pages", result.stdout)
    assert "[PASS]    MD.bootstrap.pages" not in result.stdout


def test_a_refusal_of_the_local_budget_is_waited_out_and_the_run_completes() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.fail_at = {3: REFUSED_FOR_7_S}  # type: ignore[union-attr]
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_OK, result.stdout[-2000:]
    assert "1 refusals of the local budget waited out" in flat(result)
    assert "12 of 12 pages read" in flat(result)


def test_a_new_listing_has_a_short_history_and_that_is_not_an_error() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.first_open_ms = DAY_START_MS + 4 * HOUR  # type: ignore[union-attr]
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_OK, result.stdout[-2000:]
    rows = [line.split() for line in result.stdout.splitlines() if re.match(r"^  1h\s+\d", line)]
    assert len(rows) == 1
    assert rows[0][1:4] == ["6", "0", "6"]  # six series, none complete, six short


def test_a_hole_in_a_stored_series_is_reported_and_fails_the_run() -> None:
    wiring = make_wiring(sessions=True)
    hole = DAY_START_MS + 5 * HOUR
    wiring.exchange.hidden.add((Timeframe.H1, hole))  # type: ignore[union-attr]
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert re.search(r"\[FAIL\]\s+MD\.bootstrap\.gaps", result.stdout)
    assert "runs of missing bars" in flat(result)
    assert "1h 1 bars from 2026-10-10 05:00:00 UTC" in flat(result)


def test_without_the_exchange_time_the_pages_cannot_be_planned_and_none_is_read() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.broken = {"time": DOWN}
    result, _ = bootstrap("--run", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert klines_calls(wiring) == 0
    assert "exchange time" in flat(result)
    assert "Reading" not in flat(result)


def test_a_failed_page_series_fails_the_run_and_the_others_are_kept() -> None:
    wiring = make_wiring(sessions=True)
    wiring.exchange.fail_at = {  # type: ignore[union-attr]
        1: MarketRestError(MarketRestFault.REJECTED, "invalid symbol", exchange_code=-1121)
    }
    result, _ = bootstrap("--run", "--frames", "1h", wiring=wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert re.search(r"\[FAIL\]\s+MD\.bootstrap\.pages", result.stdout)
    assert "1 series failed" in flat(result)


def test_the_output_is_ascii_and_fits_the_width() -> None:
    result, _ = bootstrap("--run")
    lines = result.stdout.splitlines()
    assert result.stdout.isascii()
    assert all(len(line) <= 100 for line in lines), max(lines, key=len)


def test_the_hub_is_never_started_and_the_command_leaves_nothing_behind() -> None:
    _, wiring = bootstrap("--run", "--frames", "1h")
    assert not wiring.rig.hub.running
    assert wiring.rig.hub.live_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"
    assert MINUTE == 60_000


@pytest.mark.parametrize("words", [["--run", "--scope"], ["--scope", "everything"]])
def test_a_bad_line_sends_nothing(words: list[str]) -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(["market", "bootstrap", *words], wiring)
    assert result.code == EXIT_USAGE
    assert wiring.rig.rest.calls == []
    assert wiring.events == []


@pytest.mark.parametrize("scope", [scope.value for scope in HistoryScope])
def test_without_run_no_page_is_read_in_any_scope(scope: str) -> None:
    result, wiring = bootstrap("--scope", scope)
    assert result.code == EXIT_OK
    assert klines_calls(wiring) == 0
    assert [call.name for call in wiring.rig.rest.calls] == ["listing", "listing"]
    assert "Reading" not in flat(result)
    assert "progress " not in result.stdout


def test_a_429_on_the_exchange_time_of_a_run_says_how_long_to_wait_and_reads_no_page() -> None:
    wiring = make_wiring(sessions=True)
    wiring.rig.rest.failures = {"time": [THROTTLE]}
    result, _ = bootstrap("--run", wiring=wiring)
    assert result.code == EXIT_UNVERIFIED
    assert klines_calls(wiring) == 0
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout
    assert "HTTP 429" in flat(result)
    assert re.search(r"\[UNKNOWN\]\s+MD\.bootstrap\.plan", result.stdout)
