"""OP18 prerequisite: the worst-intrabar mark path and a SYNTHETIC X-M4 cascade.

The goldens pin ``worst_intrabar_path`` (4 events per closed 1m bar, adverse extreme first) and
``liquidation_path_events`` (PM-1 on the mark path: ``LP < S < mark`` for a long, mirrored for a
short). The SYNTHETIC X-M4 cascade drives a falling mark with a rising liquidation price through
the real ``PositionManager.handle`` with the in-memory journal, risk and execution doubles of
``test_manager_runtime``; the execution double's acknowledgements are completed by explicit
``ExecutionProgress`` reports. Every golden is a plain function so its mutant test runs the SAME
body against one mutant and shows it turns RED.

This is HOST evidence of a prerequisite only: no SimExchange, no fault injection beyond the
doubles, no real-kill harness, no archive or tape data, and not OP18 acceptance. All numbers are
SYNTHETIC; X-M4 stays SYNTHETIC until a real cascade is recorded on the router tape (PLAN OP18).
"""

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal

import pytest

from tests.unit.position.support import FILL_NS, HOUR_NS, make_facts
from tests.unit.position.test_manager_runtime import _runtime, _trade
from tests.unit.risk.support import TRADE_ID
from trader.positions import manager as manager_module
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagementEvent,
)
from trader_domain import manage_campaign
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_campaign import (
    LIQUIDATION_PATH,
    LiquidationPathEvent,
    MarkPathEvent,
    PathBreach,
    PathLeg,
    PathObservation,
    liquidation_path_events,
    worst_intrabar_path,
)
from trader_domain.manage_eval import decide_manage
from trader_domain.manage_vocab import (
    ExitProfile,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
)

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
MINUTE_MS = 60_000
SYMBOL = "BTCUSDT"
BAR0_MS = -(-(FILL_NS + HOUR_NS) // NS_PER_MS // MINUTE_MS) * MINUTE_MS
"""The first minute boundary at or after the runtime doubles' clock (fill + 1 h)."""


def _bar(kind: CandleKind, open_ms: int, o: str, h: str, low: str, c: str) -> Candle:
    return Candle(
        symbol=SYMBOL,
        timeframe=Timeframe.M1,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + MINUTE_MS - 1,
        open=D(o),
        high=D(h),
        low=D(low),
        close=D(c),
        volume=D(0) if kind is CandleKind.MARK else D(5),
        quote_volume=D(0) if kind is CandleKind.MARK else D(500),
        trades=0 if kind is CandleKind.MARK else 7,
        taker_buy_volume=D(0) if kind is CandleKind.MARK else D(2),
        taker_buy_quote_volume=D(0) if kind is CandleKind.MARK else D(200),
        closed=True,
    )


def _pair(open_ms: int, o: str, h: str, low: str, c: str) -> tuple[Candle, Candle]:
    """The trade bar 0.05 above the mark bar of the same minute."""
    shift = D("0.05")
    trade = [str(D(value) + shift) for value in (o, h, low, c)]
    return (
        _bar(CandleKind.TRADE, open_ms, *trade),
        _bar(CandleKind.MARK, open_ms, o, h, low, c),
    )


# ---------------------------------------------------------------------------------------------
# (1) Worst intrabar order: goldens and the best-order mutant
# ---------------------------------------------------------------------------------------------


def _events(*rows: tuple[int, PathLeg, str, str]) -> tuple[MarkPathEvent, ...]:
    return tuple(
        MarkPathEvent(at_ms=BAR0_MS + at, leg=leg, price=D(price), mark=D(mark))
        for at, leg, price, mark in rows
    )


def golden_long_path() -> None:
    """A long meets the low before the high: open, low, high, close, inside the bar."""
    kline, mark = _pair(BAR0_MS, "100", "101", "99", "100.5")
    assert worst_intrabar_path(LONG, kline, mark) == _events(
        (0, PathLeg.OPEN, "100.05", "100"),
        (20_000, PathLeg.LOW, "99.05", "99"),
        (40_000, PathLeg.HIGH, "101.05", "101"),
        (59_999, PathLeg.CLOSE, "100.55", "100.5"),
    )


def golden_short_path() -> None:
    """A short meets the high before the low: open, high, low, close, inside the bar."""
    kline, mark = _pair(BAR0_MS, "100", "101", "99", "100.5")
    assert worst_intrabar_path(SHORT, kline, mark) == _events(
        (0, PathLeg.OPEN, "100.05", "100"),
        (20_000, PathLeg.HIGH, "101.05", "101"),
        (40_000, PathLeg.LOW, "99.05", "99"),
        (59_999, PathLeg.CLOSE, "100.55", "100.5"),
    )


PATH_GOLDENS = (golden_long_path, golden_short_path)


@pytest.mark.parametrize("golden", PATH_GOLDENS)
def test_worst_intrabar_path_goldens(golden: object) -> None:
    assert callable(golden)
    golden()


@pytest.mark.parametrize("side", [LONG, SHORT])
def test_adverse_extreme_comes_first_inside_the_bar(side: PositionDirection) -> None:
    kline, mark = _pair(BAR0_MS, "100", "101", "99", "100.5")
    path = worst_intrabar_path(side, kline, mark)
    marks = [event.mark for event in path]
    adverse = marks.index(min(marks) if side is LONG else max(marks))
    favourable = marks.index(max(marks) if side is LONG else min(marks))
    assert adverse < favourable
    times = [event.at_ms for event in path]
    assert times == sorted(set(times))
    assert kline.open_time_ms == times[0]
    assert times[-1] == kline.close_time_ms


@pytest.mark.parametrize("golden", PATH_GOLDENS)
def test_mutant_best_order_turns_the_path_goldens_red(
    golden: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The best order (favourable extreme first) is the mutant the goldens must kill."""
    assert callable(golden)
    best = {
        LONG: (PathLeg.OPEN, PathLeg.HIGH, PathLeg.LOW, PathLeg.CLOSE),
        SHORT: (PathLeg.OPEN, PathLeg.LOW, PathLeg.HIGH, PathLeg.CLOSE),
    }
    monkeypatch.setattr(manage_campaign, "_WORST_ORDER", best)
    with pytest.raises(AssertionError):
        golden()


def test_path_refuses_what_is_not_one_closed_1m_trade_and_mark_pair() -> None:
    kline, mark = _pair(BAR0_MS, "100", "101", "99", "100.5")
    with pytest.raises(ValueError, match="LONG or SHORT"):
        worst_intrabar_path(PositionDirection.FLAT, kline, mark)
    with pytest.raises(ValueError, match="kline is a TRADE bar"):
        worst_intrabar_path(LONG, mark, mark)
    with pytest.raises(ValueError, match="mark kline is a MARK bar"):
        worst_intrabar_path(LONG, kline, kline)
    with pytest.raises(ValueError, match="closed bar"):
        worst_intrabar_path(LONG, kline, replace(mark, closed=False))
    later = _pair(BAR0_MS + MINUTE_MS, "100", "101", "99", "100.5")[1]
    with pytest.raises(ValueError, match="same symbol and minute"):
        worst_intrabar_path(LONG, kline, later)
    with pytest.raises(ValueError, match="same symbol and minute"):
        worst_intrabar_path(LONG, kline, replace(mark, symbol="ETHUSDT"))
    five = replace(mark, timeframe=Timeframe.M5, open_time_ms=0, close_time_ms=5 * MINUTE_MS - 1)
    with pytest.raises(ValueError, match="1m bar"):
        worst_intrabar_path(LONG, kline, five)


# ---------------------------------------------------------------------------------------------
# (2) PM-1 on the mark path: goldens and the side-blind mutant
# ---------------------------------------------------------------------------------------------


def _seen(at: int, mark: str, stop: str, lp: str) -> PathObservation:
    return PathObservation(at_ms=at, mark=D(mark), stop=D(stop), liquidation_price=D(lp))


def _report(index: int, seen: PathObservation, breach: PathBreach) -> LiquidationPathEvent:
    return LiquidationPathEvent(
        index=index,
        at_ms=seen.at_ms,
        mark=seen.mark,
        stop=seen.stop,
        liquidation_price=seen.liquidation_price,
        breach=breach,
    )


def golden_long_check() -> None:
    """Long: LP < S < mark, strict; the stop breach wins when both fail."""
    rows = (
        _seen(0, "99", "98", "95"),
        _seen(1, "99", "98", "98"),
        _seen(2, "98", "98", "95"),
        _seen(3, "97", "98", "95"),
        _seen(4, "97", "98", "99"),
    )
    assert liquidation_path_events(LONG, rows) == (
        _report(1, rows[1], PathBreach.STOP_NOT_BEYOND_LIQUIDATION),
        _report(2, rows[2], PathBreach.MARK_THROUGH_STOP),
        _report(3, rows[3], PathBreach.MARK_THROUGH_STOP),
        _report(4, rows[4], PathBreach.STOP_NOT_BEYOND_LIQUIDATION),
    )


def golden_short_check() -> None:
    """Short: mark < S < LP, strict (the long's healthy row is a short's double breach)."""
    rows = (
        _seen(0, "101", "102", "105"),
        _seen(1, "101", "105", "105"),
        _seen(2, "102", "102", "105"),
        _seen(3, "103", "102", "105"),
        _seen(4, "99", "98", "95"),
    )
    assert liquidation_path_events(SHORT, rows) == (
        _report(1, rows[1], PathBreach.STOP_NOT_BEYOND_LIQUIDATION),
        _report(2, rows[2], PathBreach.MARK_THROUGH_STOP),
        _report(3, rows[3], PathBreach.MARK_THROUGH_STOP),
        _report(4, rows[4], PathBreach.STOP_NOT_BEYOND_LIQUIDATION),
    )


CHECK_GOLDENS = (golden_long_check, golden_short_check)


@pytest.mark.parametrize("golden", CHECK_GOLDENS)
def test_liquidation_path_check_goldens(golden: object) -> None:
    assert callable(golden)
    golden()
    assert all(event.label == LIQUIDATION_PATH for event in liquidation_path_events(LONG, ()))


def test_mutant_side_blind_check_turns_the_short_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(manage_campaign, "_side_sign", lambda _side: 1)
    golden_long_check()
    with pytest.raises(AssertionError):
        golden_short_check()


def test_check_refuses_a_flat_side_and_a_foreign_observation() -> None:
    with pytest.raises(ValueError, match="LONG or SHORT"):
        liquidation_path_events(PositionDirection.FLAT, ())
    with pytest.raises(TypeError, match="PathObservation"):
        liquidation_path_events(LONG, [object()])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="positive finite Decimal"):
        _seen(0, "0", "98", "95")


# ---------------------------------------------------------------------------------------------
# (3) SYNTHETIC X-M4 cascade through PositionManager.handle
# ---------------------------------------------------------------------------------------------

BUFFER = D("0.50")
"""The PM-1 buffer of the SYNTHETIC cascade (a price distance, as LiquidationFacts carries it)."""
SYNTHETIC_X_M4 = (
    # mark open, high, low, close; the liquidation price in force during the bar
    (("99.80", "99.90", "99.40", "99.50"), "95.00"),
    (("99.50", "99.60", "99.00", "99.20"), "97.70"),
    (("99.20", "99.30", "98.80", "98.90"), "98.10"),
    (("98.90", "98.95", "97.60", "97.70"), "98.50"),
    (("97.70", "97.80", "96.00", "96.20"), "98.50"),
    (("96.20", "96.30", "94.00", "94.10"), "98.50"),
)
"""SYNTHETIC: a falling mark and a liquidation price lifted bar by bar (by less than the buffer)
for the support long (entry 100.00, stop 98.00, 10 units). Not a recorded X-M4 tape."""


@dataclass(frozen=True, slots=True)
class CascadeRun:
    observations: tuple[PathObservation, ...]
    exits_decided: tuple[ManageReason, ...]
    exits_blocked: int
    stops_sent: tuple[tuple[ManageReason, Decimal], ...]
    closed: bool


async def _synthetic_x_m4_cascade() -> CascadeRun:
    """Drive SYNTHETIC_X_M4 bar by bar, 4 worst-order mark events per bar, through the real
    ``PositionManager.handle``. The stop in force when each mark arrives is observed BEFORE the
    manager reacts; every acknowledged request is then completed by the execution report the
    exchange would give (a confirmed stop; a full fill of an exit)."""
    manager, clock, risk, execution, _journal = _runtime()
    await manager.open(_trade())
    observations: list[PathObservation] = []
    exits: list[ManageReason] = []
    stops: list[tuple[ManageReason, Decimal]] = []
    blocked = 0
    sequence = 0
    for minute, (prices, lp) in enumerate(SYNTHETIC_X_M4):
        kline, mark_kline = _pair(BAR0_MS + minute * MINUTE_MS, *prices)
        for event in worst_intrabar_path(LONG, kline, mark_kline):
            record = manager.snapshot(TRADE_ID)
            if record.closed:
                break
            observations.append(
                PathObservation(
                    at_ms=event.at_ms,
                    mark=event.mark,
                    stop=record.state.stop,
                    liquidation_price=D(lp),
                )
            )
            clock.now = event.at_ms * NS_PER_MS
            sent_before = len(execution.calls)
            risk_before = len(risk.calls)
            result = await manager.handle(
                ManagementEvent(
                    trade_ref=TRADE_ID,
                    sequence=sequence,
                    event_ref=f"xm4:{sequence}",
                    kind=EventKind.MARK,
                    expected_state_ver=record.state.state_ver,
                    facts=make_facts(
                        now_ns=clock.now,
                        mark=event.mark,
                        liquidation=LiquidationFacts(price=D(lp), buffer=BUFFER),
                    ),
                    availability=ExecutionAvailability.ACTIVE,
                )
            )
            sequence += 1
            assert len(risk.calls) - risk_before == len(execution.calls) - sent_before
            sent = execution.calls[sent_before:]
            decided = result.decision.steps if result.decision is not None else ()
            for step in decided:
                if step.action in {ManageAction.CLOSE, ManageAction.REDUCE}:
                    exits.append(step.reason)
                    if not any(c.step == step for c in sent):
                        blocked += 1
            for command in sorted(sent, key=lambda c: c.step.action is ManageAction.TIGHTEN_STOP):
                if manager.snapshot(TRADE_ID).closed:
                    break
                step = command.step
                if step.action is ManageAction.TIGHTEN_STOP:
                    assert step.stop is not None
                    stops.append((step.reason, step.stop))
                    report = ExecutionProgress(
                        intent_id=command.intent.intent_id,
                        sequence=1,
                        state=DispatchState.COMPLETED,
                        confirmed_stop=step.stop,
                    )
                else:
                    assert step.quantity is not None
                    report = ExecutionProgress(
                        intent_id=command.intent.intent_id,
                        sequence=1,
                        state=DispatchState.COMPLETED,
                        cumulative_filled=step.quantity,
                    )
                await manager.progress(TRADE_ID, report)
    return CascadeRun(
        observations=tuple(observations),
        exits_decided=tuple(exits),
        exits_blocked=blocked,
        stops_sent=tuple(stops),
        closed=manager.snapshot(TRADE_ID).closed,
    )


def golden_synthetic_x_m4_cascade() -> CascadeRun:
    """SYNTHETIC X-M4: no LIQUIDATION_PATH on the mark path, the stop restored beyond the rising
    liquidation price twice, then a reduce-only CLOSE when no admissible stop is left; no
    exit decided was blocked, and the trade is flat before the mark reaches the liquidation
    price."""
    run = asyncio.run(_synthetic_x_m4_cascade())
    assert liquidation_path_events(LONG, run.observations) == ()
    assert run.stops_sent == (
        (ManageReason.LIQUIDATION_BUFFER, D("98.20")),
        (ManageReason.LIQUIDATION_BUFFER, D("98.60")),
    )
    assert run.exits_decided == (ManageReason.LIQUIDATION_BUFFER,)
    assert run.exits_blocked == 0
    assert run.closed
    # Bars 1 to 3 (12 events) and the open of bar 4, where the CLOSE fills.
    assert len(run.observations) == 13
    return run


def test_synthetic_x_m4_cascade_has_no_liquidation_path_and_never_blocks_an_exit() -> None:
    golden_synthetic_x_m4_cascade()


def test_mutant_manager_without_liquidation_rule_turns_the_synthetic_x_m4_cascade_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The manager variant that never sees the liquidation facts (PM-1 skipped) keeps the stop
    at 98.00 while the liquidation price rises past it: the SAME cascade reports
    LIQUIDATION_PATH events, so its golden turns RED."""

    def without_pm1(
        profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
    ) -> ManageDecision:
        return decide_manage(profile, state, replace(facts, liquidation=None), filters)

    monkeypatch.setattr(manager_module, "decide_manage", without_pm1)
    run = asyncio.run(_synthetic_x_m4_cascade())
    reported = liquidation_path_events(LONG, run.observations)
    assert reported
    assert reported[0].breach is PathBreach.STOP_NOT_BEYOND_LIQUIDATION
    assert reported[0].stop == D("98.00")
    assert reported[0].liquidation_price == D("98.10")
    assert run.stops_sent == ()
    with pytest.raises(AssertionError):
        golden_synthetic_x_m4_cascade()
