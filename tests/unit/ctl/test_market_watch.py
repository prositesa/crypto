"""``market watch`` as a user runs it (Phase 3, task T17).

The hub is the real one over fakes (``market_support.ScenarioMarketWiring``): captured listings, a
fake stream transport, virtual time that a pump moves while the command waits. What is pinned: the
plan line comes before the first request, a block of lines is printed every interval and none at
the end of the window, the final verdict is the report of the market check over the whole window,
and Ctrl+C is the NORMAL way to stop: the window ends there, the hub is closed, the verdict of the
seconds observed is printed and the exit code is that verdict's (not 4). A real SIGINT is not sent;
``cancel_at_beat`` cancels the main task of the command, which is what ``asyncio.run`` does on the
first Ctrl+C.
"""

import asyncio
import re
from types import SimpleNamespace
from typing import cast

import pytest

from tests.unit.ctl.leak_support import canary
from tests.unit.ctl.market_support import MarketResult, make_wiring, run_market_ctl
from tests.unit.domain.market_support import FETCHED_UTC_NS
from tests.unit.marketcheck.support import (
    excluded_of,
    global_verdict_of,
    input_verdict,
    make_health,
    scored_verdict,
)
from tests.unit.marketdata.hubrig import make_hub, run_hub
from trader.admin.ctl import market_observe
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_NOT_RUN,
    EXIT_OK,
    EXIT_UNVERIFIED,
)
from trader.admin.ctl.market_observe import take_sample
from trader.admin.ctl.market_plan import check_plan
from trader.admin.ctl.market_render_observe import WatchSample
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.marketdata.health import HubHealth
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.market_quality import (
    DataState,
    GlobalVerdict,
    InputKind,
    LinkPhase,
    SymbolVerdict,
)

WATCH = ["market", "watch", "--seconds", "20", "--interval-s", "5", "--symbols", "BTCUSDT"]
BLOCK_HEAD = re.compile(r"^\d\d:\d\d:\d\d \+\s*(\d+) s  (OK|DEGRADED|NO_TRADE|UNKNOWN)  gate ")


def blocks_of(result: MarketResult) -> list[int]:
    """The elapsed seconds of every block the watch printed, in order."""
    return [
        int(match.group(1))
        for line in result.stdout.splitlines()
        if (match := BLOCK_HEAD.match(line))
    ]


def exit_code_line(result: MarketResult) -> int:
    match = re.search(r"^\s*exit code (\d)$", result.stdout, re.MULTILINE)
    assert match is not None
    return int(match.group(1))


def report_of(*statuses: CheckStatus) -> PreflightReport:
    checks = tuple(
        CheckResult(
            check_id=f"T.check{index}",
            title="a check",
            status=status,
            observed="seen",
            required="wanted",
            detail="" if status is CheckStatus.PASS else "the reason",
        )
        for index, status in enumerate(statuses)
    )
    return PreflightReport(subject="test", created_utc_ns=FETCHED_UTC_NS, checks=checks)


# --- the blocks -----------------------------------------------------------------------------------


def test_a_block_is_printed_every_interval_and_none_at_the_end_of_the_window() -> None:
    result = run_market_ctl(WATCH, make_wiring(sessions=True))
    assert result.stderr == ""
    assert blocks_of(result) == [5, 10, 15]  # the window ends at 20 s: no block there


def test_each_block_has_the_states_the_worst_symbols_the_feed_and_the_pipes() -> None:
    result = run_market_ctl(WATCH, make_wiring(sessions=True))
    lines = result.stdout.splitlines()
    firsts = [index for index, line in enumerate(lines) if BLOCK_HEAD.match(line)]
    assert len(firsts) == 3
    for index in firsts:
        block = " ".join(lines[index : index + 5])
        assert " FRESH " in block
        assert " QUIET " in block
        assert "EXCLUDED 2" in block
        assert "worst " in block
        assert "feed " in block
        assert "lag p50" in block
        assert "msgs/s" in block
        assert "fstream/public" in block
        assert "pipes " in block
        assert "reconnects 0" in block
        assert "resyncs 0" in block


def test_the_output_is_ascii_append_only_and_fits_the_width() -> None:
    result = run_market_ctl(WATCH, make_wiring(sessions=True))
    assert result.stdout.isascii()
    assert "\r" not in result.stdout
    assert "\x1b" not in result.stdout
    lines = result.stdout.splitlines()
    assert all(len(line) <= 100 for line in lines), max(lines, key=len)


def test_the_header_names_the_window_the_interval_and_the_watch_set() -> None:
    result = run_market_ctl(WATCH, make_wiring(sessions=True))
    assert "window 20 s, a block every 5 s" in result.stdout
    assert "WATCH   1 symbol: BTCUSDT" in result.stdout
    assert "Ctrl+C ends the window early" in result.stdout


def test_an_interval_longer_than_the_window_prints_no_block_only_the_verdict() -> None:
    result = run_market_ctl(
        ["market", "watch", "--seconds", "10", "--interval-s", "30", "--symbols", "BTCUSDT"],
        make_wiring(sessions=True),
    )
    assert blocks_of(result) == []
    assert "WATCH ENDED after 10 s: the window elapsed" in result.stdout
    assert "RESULT" in result.stdout


def test_an_interval_that_divides_the_window_prints_one_block_less_than_the_division() -> None:
    result = run_market_ctl(
        ["market", "watch", "--seconds", "12", "--interval-s", "4", "--symbols", "BTCUSDT"],
        make_wiring(sessions=True),
    )
    assert blocks_of(result) == [4, 8]


def test_a_watch_of_a_family_names_its_symbols() -> None:
    result = run_market_ctl(
        ["market", "watch", "--seconds", "8", "--interval-s", "4", "--families", "coinm"],
        make_wiring(sessions=True),
    )
    assert "BTCUSD_PERP" in result.stdout.split("WATCH ENDED", 1)[0]


def test_the_default_watch_set_is_the_reference_set() -> None:
    result = run_market_ctl(
        ["market", "watch", "--seconds", "8", "--interval-s", "4"], make_wiring(sessions=True)
    )
    head = result.stdout.split("WATCH ENDED", 1)[0]
    for symbol in ("BTCUSDT", "ETHUSDT", "XAUUSDT", "BTCUSDT_261225", "BTCUSD_PERP"):
        assert symbol in head


# --- before the first request ---------------------------------------------------------------------


def test_the_plan_line_is_printed_before_the_first_request_and_says_the_window() -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(WATCH, wiring)
    plan = check_plan(wiring.market_settings(), seconds=20, symbols=("BTCUSDT",))
    printed = "\n".join(plan.lines()) + "\n"
    assert wiring.stdout_at_runtime == printed
    assert result.stdout.startswith(printed)
    assert "for 20 seconds. No key. No order." in printed
    assert wiring.events[:3] == ["market_settings", "runtime", "closed"]


# --- the end of the window ------------------------------------------------------------------------


def test_the_final_verdict_is_the_report_of_the_market_check_over_the_window() -> None:
    wiring = make_wiring(sessions=True)
    result = run_market_ctl(WATCH, wiring)
    assert "WATCH ENDED after 20 s: the window elapsed. Final verdict:" in result.stdout
    verdict = result.stdout.split("Final verdict:", 1)[1]
    assert "MARKET CHECK " in verdict
    assert "window 20 s" in verdict
    for check_id in ("MD.hub.ready", "MD.watch", "MI-Q03.book.0", "MD.breadth"):
        assert check_id in verdict
    assert verdict.count("RESULT") == 1
    assert exit_code_line(result) == result.code


def test_the_hub_is_started_and_stopped_by_the_command_and_nothing_is_left() -> None:
    wiring = make_wiring(sessions=True)
    run_market_ctl(WATCH, wiring)
    hub = wiring.rig.hub
    assert not hub.running
    assert hub.live_tasks == 0
    assert hub.leaked_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"


@pytest.mark.parametrize(
    ("statuses", "code"),
    [
        ((CheckStatus.PASS,), EXIT_OK),
        ((CheckStatus.PASS, CheckStatus.WARN), EXIT_OK),
        ((CheckStatus.FAIL,), EXIT_CHECK_FAILED),
        ((CheckStatus.UNKNOWN,), EXIT_UNVERIFIED),
        ((CheckStatus.UNKNOWN, CheckStatus.FAIL), EXIT_CHECK_FAILED),
    ],
)
def test_the_exit_code_is_that_of_the_final_report(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[CheckStatus, ...], code: int
) -> None:
    monkeypatch.setattr(
        market_observe, "evaluate_market_check", lambda _facts: report_of(*statuses)
    )
    result = run_market_ctl(WATCH, make_wiring(sessions=True))
    assert result.code == code
    assert exit_code_line(result) == code


# --- Ctrl+C ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("beat", [12, 18])
def test_ctrl_c_ends_the_window_prints_the_verdict_and_is_not_an_error(
    monkeypatch: pytest.MonkeyPatch, beat: int
) -> None:
    monkeypatch.setattr(
        market_observe, "evaluate_market_check", lambda _facts: report_of(CheckStatus.PASS)
    )
    wiring = make_wiring(sessions=True)
    wiring.cancel_at_beat = beat
    result = run_market_ctl(
        ["market", "watch", "--seconds", "600", "--interval-s", "5", "--symbols", "BTCUSDT"], wiring
    )
    assert result.code == EXIT_OK  # the code of the final state, not 4
    assert result.code != EXIT_NOT_RUN
    assert result.stderr == ""
    assert "WATCH ENDED after" in result.stdout
    assert "stopped by Ctrl+C. Final verdict:" in result.stdout
    assert "RESULT" in result.stdout
    assert blocks_of(result)  # the blocks before Ctrl+C were printed
    assert max(blocks_of(result)) < beat
    ended = int(re.search(r"WATCH ENDED after (\d+) s", result.stdout).group(1))  # type: ignore[union-attr]
    assert beat - 3 <= ended <= beat + 1  # the window ended where the cancel came


def test_ctrl_c_closes_the_hub_and_every_session() -> None:
    wiring = make_wiring(sessions=True)
    wiring.cancel_at_beat = 14
    run_market_ctl(
        ["market", "watch", "--seconds", "600", "--interval-s", "5", "--symbols", "BTCUSDT"], wiring
    )
    hub = wiring.rig.hub
    assert not hub.running
    assert hub.live_tasks == 0
    assert hub.leaked_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"


@pytest.mark.parametrize(
    ("status", "code"),
    [(CheckStatus.FAIL, EXIT_CHECK_FAILED), (CheckStatus.UNKNOWN, EXIT_UNVERIFIED)],
)
def test_after_ctrl_c_the_exit_code_follows_the_final_state(
    monkeypatch: pytest.MonkeyPatch, status: CheckStatus, code: int
) -> None:
    monkeypatch.setattr(market_observe, "evaluate_market_check", lambda _facts: report_of(status))
    wiring = make_wiring(sessions=True)
    wiring.cancel_at_beat = 14
    result = run_market_ctl(
        ["market", "watch", "--seconds", "600", "--interval-s", "5", "--symbols", "BTCUSDT"], wiring
    )
    assert result.code == code
    assert exit_code_line(result) == code


def test_ctrl_c_before_the_first_observation_is_not_verified_and_not_an_error() -> None:
    wiring = make_wiring(sessions=True)
    wiring.cancel_at_beat = 1  # the hub is still starting
    result = run_market_ctl(WATCH, wiring)
    assert result.code == EXIT_UNVERIFIED
    assert result.stderr == ""
    assert "Stopped by Ctrl+C before the first observation" in result.stdout
    assert "RESULT" not in result.stdout
    assert not wiring.rig.hub.running
    assert wiring.rig.hub.live_tasks == 0
    assert wiring.rig.transport.live_sessions == ()
    assert wiring.events[-1] == "closed"


def test_a_second_ctrl_c_is_the_interrupt_of_asyncio_run_and_exits_four() -> None:
    wiring = make_wiring(sessions=True)
    wiring.runtime_error = KeyboardInterrupt()
    result = run_market_ctl(WATCH, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stderr == "error: interrupted; nothing was changed\n"


def test_a_run_that_cannot_start_exits_four_and_shows_only_the_type_of_the_error() -> None:
    secret = canary("DETAIL")
    wiring = make_wiring(sessions=True)
    wiring.runtime_error = RuntimeError(f"the transport cannot be built {secret}")
    result = run_market_ctl(WATCH, wiring)
    assert result.code == EXIT_NOT_RUN
    assert result.stderr == "error: unexpected RuntimeError; no detail is shown\n"
    assert secret not in result.stdout + result.stderr


# --- the sample the blocks are made of ------------------------------------------------------------


def test_the_sample_names_the_worst_symbols_first_and_counts_every_state() -> None:
    rig = make_hub()

    async def scenario() -> None:
        await rig.boot(12)
        await rig.hold(10, marks=("BTCUSDT",))  # every other mark price stops: they turn STALE
        runtime = MarketRuntime(
            hub=rig.hub,
            rest=rig.rest,
            clock=rig.clock,
            waiter=rig.waiter,
            policy=rig.policy,
            exchange_time=rig.parts.clock_service.exchange_time,
        )
        started = rig.clock.monotonic_ns() - 10 * NS_PER_S
        sample = take_sample(runtime, started)
        assert sample.elapsed_s == 10.0
        by_state = dict(sample.counts)
        assert by_state[DataState.STALE] > 0
        assert sum(by_state.values()) + sample.excluded == len(rig.hub.view.symbols(None))
        assert len(sample.worst) == 3
        ranks = [item.state.rank for item in sample.worst]
        assert ranks == sorted(ranks, reverse=True)
        assert all(item.state.rank >= DataState.LAGGING.rank for item in sample.worst)
        names = [item.symbol for item in sample.worst]
        assert names == sorted(names)  # equal states are listed by symbol
        assert all(item.reason for item in sample.worst)
        assert {item.link for item in sample.links} == {
            "fstream/public",
            "fstream/market",
            "dstream/public",
            "dstream/market",
        }
        assert all(item.phase is LinkPhase.LIVE for item in sample.links)
        assert sample.excluded == 2  # the SETTLING and the PENDING_TRADING contract

    run_hub(rig, scenario)


def test_the_sample_of_a_healthy_hub_has_no_worst_symbol() -> None:
    rig = make_hub()

    async def scenario() -> None:
        await rig.boot(12)
        await rig.hold(6)
        runtime = MarketRuntime(
            hub=rig.hub,
            rest=rig.rest,
            clock=rig.clock,
            waiter=rig.waiter,
            policy=rig.policy,
            exchange_time=rig.parts.clock_service.exchange_time,
        )
        sample = take_sample(runtime, rig.clock.monotonic_ns())
        assert sample.worst == ()
        assert sample.elapsed_s == 0.0
        assert dict(sample.counts)[DataState.FRESH] > 0
        assert sample.global_state.value == "OK"
        assert sample.gate_open

    run_hub(rig, scenario)


def test_cancelling_the_loop_that_runs_a_block_does_not_leave_the_cancel_pending() -> None:
    async def main() -> bool:
        task = asyncio.current_task()
        assert task is not None
        task.cancel()
        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            market_observe._consume_cancellation()
        await asyncio.sleep(0)  # an await after the consumed cancel must work
        return task.cancelling() == 0

    assert asyncio.run(main()) is True


# --- the worst symbols, by rank -------------------------------------------------------------


class ScriptedView:
    """The read side of a hub that answers with the verdicts it was given."""

    def __init__(self, verdicts: list[SymbolVerdict]) -> None:
        self._by_symbol = {item.symbol: item for item in verdicts}

    def symbols(self, family: object) -> tuple[str, ...]:
        del family
        return tuple(sorted(self._by_symbol))

    def verdict(self, symbol: str) -> SymbolVerdict:
        return self._by_symbol[symbol]

    def global_verdict(self) -> GlobalVerdict:
        return global_verdict_of()


class ScriptedHub:
    def __init__(self, verdicts: list[SymbolVerdict]) -> None:
        self.view = ScriptedView(verdicts)

    def health(self) -> HubHealth:
        return make_health()


def sample_of(verdicts: list[SymbolVerdict]) -> WatchSample:
    clock = ManualClock(FETCHED_UTC_NS, 10 * NS_PER_S)
    runtime = SimpleNamespace(hub=ScriptedHub(verdicts), clock=clock)
    return take_sample(cast("MarketRuntime", runtime), 4 * NS_PER_S)


def verdict_in(symbol: str, state: DataState) -> SymbolVerdict:
    if state is DataState.FRESH:
        return scored_verdict(symbol)
    return scored_verdict(symbol, [input_verdict(InputKind.MARK, state)])


def test_the_worst_symbols_are_ranked_by_state_then_by_symbol_and_only_three_are_named() -> None:
    sample = sample_of(
        [
            verdict_in("BTCUSDT", DataState.STALE),
            verdict_in("ETHUSDT", DataState.DISCONNECTED),
            verdict_in("XAUUSDT", DataState.LAGGING),
            verdict_in("BTCUSDC", DataState.UNKNOWN),
            verdict_in("BTCUSD_PERP", DataState.FRESH),
            verdict_in("ETHUSD_PERP", DataState.STALE),
            excluded_of("OMGUSDT"),
        ]
    )
    assert [(item.symbol, item.state) for item in sample.worst] == [
        ("BTCUSDC", DataState.UNKNOWN),
        ("ETHUSDT", DataState.DISCONNECTED),
        ("BTCUSDT", DataState.STALE),  # equal to ETHUSD_PERP: listed by symbol
    ]
    counts = dict(sample.counts)
    assert counts[DataState.STALE] == 2
    assert counts[DataState.LAGGING] == 1
    assert counts[DataState.FRESH] == 1
    assert sample.excluded == 1
    assert sum(counts.values()) == 6  # an excluded symbol is never scored


def test_a_symbol_that_is_only_lagging_or_better_is_never_named_as_worst_of_a_healthy_feed() -> (
    None
):
    sample = sample_of(
        [verdict_in("BTCUSDT", DataState.FRESH), verdict_in("ETHUSDT", DataState.FRESH)]
    )
    assert sample.worst == ()
    lagging = sample_of([verdict_in("BTCUSDT", DataState.LAGGING)])
    assert [(item.symbol, item.state) for item in lagging.worst] == [("BTCUSDT", DataState.LAGGING)]


def test_all_lists_every_scored_symbol_in_the_final_verdict_and_the_default_does_not() -> None:
    plain = run_market_ctl(WATCH, make_wiring(sessions=True))
    every = run_market_ctl([*WATCH, "--all"], make_wiring(sessions=True))

    def rows(result: MarketResult) -> int:
        verdict = result.stdout.split("Final verdict:", 1)[1].split("CHECKS", 1)[0]
        table = [
            item for item in verdict.splitlines() if re.match(r"^  [A-Z0-9_]+ +[A-Z]+ +", item)
        ]
        return len([item for item in table if not item.startswith("  SYMBOL ")])

    assert rows(plain) == 1  # the watched symbol alone: everything else is FRESH
    assert rows(every) == 13  # every scored symbol of the small universe
