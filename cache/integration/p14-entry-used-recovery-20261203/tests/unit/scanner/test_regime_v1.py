"""Regime v1 (task OP7, K12, K13, LE8): the M§14 mapping table, the LE8 hysteresis and the flip
budget as named sequences, the classifier version, the forming-bar guard, the indicators against
the Decimal reference on FX-6, the label scores and the calendar."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.scanner.oracles.goldens import fx6_bars, quarter_bars
from tests.unit.scanner.oracles.regime_reference import (
    Series,
    hour_reference,
    moves_reference,
)
from tests.unit.scanner.support import candle, fx6_candles
from trader_domain.btc_state import BtcState
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.regime_v1 import (
    FORMULA_TAG,
    GROUP_TIMEFRAME,
    LABEL_MAP,
    SCORED_GROUPS,
    BarSeries,
    EventPhase,
    GroupTrack,
    HourIndicators,
    MarketLabel,
    QuarterMoves,
    RegimeChange,
    RegimeContext,
    RegimeGroup,
    RegimeParams,
    RegimeReason,
    RegimeState,
    RegimeStep,
    SessionTag,
    classifier_version,
    classify_close,
    group_memberships,
    hour_indicators,
    hour_indicators_of,
    is_weekend,
    label_scores,
    new_hour_series,
    new_quarter_series,
    new_regime_state,
    quarter_moves,
    quarter_moves_of,
    session_tags,
    step_regime,
)
from trader_domain.scan_vocab import ValueLabel

HOUR: Final = 3_600_000
DAY: Final = 86_400_000
H0: Final = 1_800_000_000_000 - 1_800_000_000_000 % DAY
"""A whole UTC day (2027-01-15, a Friday) as the SYNTHETIC time axis of the machine tests."""
PARAMS: Final = RegimeParams()
HIGH: Final = Decimal("0.95")
LOW: Final = Decimal("0.10")


def run_1h(
    values: Sequence[Decimal | None],
    group: RegimeGroup = RegimeGroup.TREND_UP,
    *,
    start: int = H0,
    state: RegimeState | None = None,
) -> tuple[RegimeState, list[tuple[int, RegimeChange, RegimeGroup]]]:
    """One 1h step per value (the membership of ``group``; the others unknown)."""
    current = state or new_regime_state("ALTUSDT", PARAMS)
    seen: list[tuple[int, RegimeChange, RegimeGroup]] = []
    for index, value in enumerate(values):
        close = start + (index + 1) * HOUR
        step = step_regime(
            current, PARAMS, timeframe=Timeframe.H1, close_ms=close, memberships={group: value}
        )
        current = step.state
        seen += [(t.at_ms, t.change, t.group) for t in step.transitions]
    return current, seen


# --- the M§14 table ------------------------------------------------------------------------------


def test_every_m14_label_maps_to_exactly_one_group_or_tag() -> None:
    assert len(MarketLabel) == 21
    assert set(LABEL_MAP) == set(MarketLabel)
    assert LABEL_MAP[MarketLabel.UNKNOWN] is RegimeGroup.UNKNOWN
    tags = {label for label, target in LABEL_MAP.items() if isinstance(target, SessionTag)}
    assert tags == {MarketLabel.ASIAN_SESSION, MarketLabel.EUROPEAN_SESSION, MarketLabel.US_SESSION}
    expected = {
        RegimeGroup.TREND_UP: {MarketLabel.STRONG_UPTREND, MarketLabel.UPTREND},
        RegimeGroup.TREND_DOWN: {MarketLabel.DOWNTREND, MarketLabel.STRONG_DOWNTREND},
        RegimeGroup.RANGE: {MarketLabel.RANGE, MarketLabel.LOW_VOLATILITY},
        RegimeGroup.EXPANSION: {
            MarketLabel.BREAKOUT, MarketLabel.HIGH_VOLATILITY, MarketLabel.LIQUIDITY_EXPANSION,
        },
        RegimeGroup.STRESS: {
            MarketLabel.PANIC, MarketLabel.CHAOTIC, MarketLabel.SHORT_SQUEEZE,
            MarketLabel.LONG_SQUEEZE,
        },
        RegimeGroup.EVENT: {MarketLabel.NEWS, MarketLabel.POST_NEWS},
        RegimeGroup.THIN: {MarketLabel.WEEKEND, MarketLabel.LIQUIDITY_CONTRACTION},
    }  # fmt: skip
    for group, labels in expected.items():
        assert {label for label, target in LABEL_MAP.items() if target is group} == labels
    assert set(SCORED_GROUPS) == set(expected)
    assert {group for group, tf in GROUP_TIMEFRAME.items() if tf is Timeframe.M15} == {
        RegimeGroup.STRESS, RegimeGroup.EVENT,
    }  # fmt: skip


# --- the LE8 hysteresis (named sequences) --------------------------------------------------------


def test_a_group_enters_on_the_third_close_at_or_above_0_70() -> None:
    """M10-45 and M10-46: three closes, and 0.70 inclusive (0.695 is below)."""
    _, two = run_1h([Decimal("0.70")] * 2)
    assert two == []
    state, three = run_1h([Decimal("0.70")] * 3)
    assert three == [(H0 + 3 * HOUR, RegimeChange.ENTER, RegimeGroup.TREND_UP)]
    assert state.primary is RegimeGroup.TREND_UP
    _, near = run_1h([Decimal("0.695")] * 5)
    assert near == []
    _, broken = run_1h([HIGH, HIGH, Decimal("0.6999"), HIGH, HIGH])
    assert broken == []


def test_an_unknown_membership_resets_the_streak_and_holds_an_active_group() -> None:
    _, interrupted = run_1h([HIGH, HIGH, None, HIGH, HIGH])
    assert interrupted == []
    state, seen = run_1h([HIGH] * 3 + [None] * 10)
    assert seen == [(H0 + 3 * HOUR, RegimeChange.ENTER, RegimeGroup.TREND_UP)]
    assert state.primary is RegimeGroup.TREND_UP


def test_a_group_exits_at_or_below_0_40_only_after_four_hours() -> None:
    """M10-47: the minimum dwell of 4 h."""
    _, early = run_1h([HIGH] * 3 + [Decimal("0.40")] * 3)
    assert [change for _, change, _ in early] == [RegimeChange.ENTER]
    _, held = run_1h([HIGH] * 3 + [Decimal("0.41")] * 10)
    assert [change for _, change, _ in held] == [RegimeChange.ENTER]
    state, seen = run_1h([HIGH] * 3 + [Decimal("0.40")] * 4)
    assert seen[-1] == (H0 + 7 * HOUR, RegimeChange.EXIT, RegimeGroup.TREND_UP)
    assert state.primary is RegimeGroup.UNKNOWN


def test_more_than_three_flips_in_seven_days_lock_the_scope_for_seven_days() -> None:
    """M10-48: the flip budget; a flip is an exit; the lock ends after 7 days and counts restart."""
    episode = [HIGH] * 3 + [LOW] * 4
    state, seen = run_1h(episode * 3)
    assert [change for _, change, _ in seen].count(RegimeChange.EXIT) == 3
    assert state.locked_until_ms is None
    state, seen = run_1h(episode * 4)
    lock_at = H0 + 28 * HOUR
    assert seen[-2:] == [
        (lock_at, RegimeChange.EXIT, RegimeGroup.TREND_UP),
        (lock_at, RegimeChange.LOCK, RegimeGroup.UNKNOWN),
    ]
    assert state.locked_until_ms == lock_at + 7 * DAY
    assert state.active == frozenset()
    step = step_regime(
        state,
        PARAMS,
        timeframe=Timeframe.H1,
        close_ms=lock_at + HOUR,
        memberships={RegimeGroup.TREND_UP: HIGH},
    )
    assert step.reading.reason is RegimeReason.REGIME_UNSTABLE
    assert step.reading.primary is RegimeGroup.UNKNOWN
    locked, during = run_1h([HIGH] * 100, start=lock_at, state=state)
    assert during == []
    assert locked.active == frozenset()
    after = lock_at + 7 * DAY - HOUR
    state, unlocked = run_1h([HIGH] * 4, start=after, state=locked)
    assert unlocked[0] == (lock_at + 7 * DAY, RegimeChange.UNLOCK, RegimeGroup.UNKNOWN)
    assert unlocked[-1] == (lock_at + 7 * DAY + 2 * HOUR, RegimeChange.ENTER, RegimeGroup.TREND_UP)


def test_flips_older_than_seven_days_do_not_count() -> None:
    episode = [HIGH] * 3 + [LOW] * 4
    state, _ = run_1h(episode * 3)
    gap_start = H0 + 21 * HOUR + 7 * DAY
    state, seen = run_1h(episode, start=gap_start, state=state)
    assert RegimeChange.LOCK not in [change for _, change, _ in seen]


def test_a_flip_exactly_seven_days_old_no_longer_counts() -> None:
    """The flip window is (close - 7 days, close]: the first exit (H0 + 7 h) drops out at exactly
    H0 + 7 h + 7 days, one hour earlier it still counts."""
    episode = [HIGH] * 3 + [LOW] * 4
    three, _ = run_1h(episode * 3)
    _, exact = run_1h(episode, start=H0 + 7 * DAY, state=three)
    assert RegimeChange.LOCK not in [change for _, change, _ in exact]
    _, inside = run_1h(episode, start=H0 + 7 * DAY - HOUR, state=three)
    assert inside[-1] == (H0 + 7 * HOUR + 7 * DAY - HOUR, RegimeChange.LOCK, RegimeGroup.UNKNOWN)


QUIET_HOUR: Final = HourIndicators(
    er10=Decimal("0.2"), adx14=Decimal(18), z24=Decimal("0.2"), donchian_position=Decimal("0.5"),
    vol_ratio=Decimal("1.0"),
)  # fmt: skip
"""A quiet market: RANGE about 0.87, every other market group below 0.70."""
QUIET_MOVES: Final = QuarterMoves(low=Decimal("-0.5"), high=Decimal("0.5"))


def test_scheduled_calendar_groups_never_count_as_flips() -> None:
    """Review round 2: five scheduled events in a week (EVENT) and a nightly low hour-of-week
    volume (THIN) are a schedule, not instability; they used to lock the scope for 7 days."""
    monday = H0 + 3 * DAY
    events = [monday + day * DAY + 12 * HOUR + 15 * 60_000 for day in range(5)]

    def phase(close: int) -> EventPhase:
        for start in events:
            if start < close <= start + 45 * 60_000:
                return EventPhase.NEWS
            if start + 45 * 60_000 < close <= start + 105 * 60_000:
                return EventPhase.POST_NEWS
        return EventPhase.NONE

    def context(close: int) -> RegimeContext:
        night = 2 <= ((close - HOUR) // HOUR) % 24 <= 6
        percentile = Decimal("0.05") if night else Decimal("0.5")
        return RegimeContext(event_phase=phase(close), volume_percentile=percentile)

    state = new_regime_state("MARKET", PARAMS)
    seen: list[tuple[RegimeChange, RegimeGroup]] = []
    step = None
    for index in range(1, 7 * 96 + 1):
        close = monday + index * 900_000
        timeframes = (Timeframe.H1, Timeframe.M15) if close % HOUR == 0 else (Timeframe.M15,)
        for timeframe in timeframes:
            step = classify_close(
                state, PARAMS, timeframe=timeframe, close_ms=close, hour=QUIET_HOUR,
                moves=QUIET_MOVES, context=context(close),
            )  # fmt: skip
            state = step.state
            seen += [(t.change, t.group) for t in step.transitions]
    assert step is not None
    assert seen.count((RegimeChange.EXIT, RegimeGroup.EVENT)) == 5
    assert seen.count((RegimeChange.EXIT, RegimeGroup.THIN)) >= 5
    assert RegimeChange.LOCK not in {change for change, _ in seen}
    assert state.track(RegimeGroup.EVENT).exits == state.track(RegimeGroup.THIN).exits == ()
    assert step.reading.reason is RegimeReason.OK


def _mixed(
    hours: Sequence[tuple[Decimal | None, Decimal | None]],
    stress: Decimal | None,
    *,
    start: int = H0,
    state: RegimeState | None = None,
) -> tuple[RegimeState, list[tuple[int, RegimeChange, RegimeGroup]], list[RegimeStep]]:
    """Per hour: three 15m closes and the whole-hour close of STRESS (``stress``), and the 1h
    close of TREND_UP and RANGE (``hours``: the pair of their memberships)."""
    current = state or new_regime_state("MARKET", PARAMS)
    seen: list[tuple[int, RegimeChange, RegimeGroup]] = []
    steps: list[RegimeStep] = []
    for index, (trend, ranging) in enumerate(hours):
        for quarter in (1, 2, 3, 4):
            close = start + index * HOUR + quarter * 900_000
            if quarter == 4:
                members = {RegimeGroup.TREND_UP: trend, RegimeGroup.RANGE: ranging}
                hourly = step_regime(
                    current, PARAMS, timeframe=Timeframe.H1, close_ms=close, memberships=members
                )
                current = hourly.state
                steps.append(hourly)
                seen += [(t.at_ms, t.change, t.group) for t in hourly.transitions]
            fast = step_regime(
                current, PARAMS, timeframe=Timeframe.M15, close_ms=close,
                memberships={RegimeGroup.STRESS: stress},
            )  # fmt: skip
            current = fast.state
            steps.append(fast)
            seen += [(t.at_ms, t.change, t.group) for t in fast.transitions]
    return current, seen, steps


def test_a_lock_resets_the_market_groups_and_keeps_a_running_stress_episode() -> None:
    """At the lock the market groups (RANGE here, and TREND_UP) are reset and frozen; STRESS keeps
    its episode inside the state and in ``active``, while the published primary of the locked scope
    is UNKNOWN (LR-8 (a)); the state's own primary stays STRESS, so the unlock resumes from it."""
    episode = [(HIGH, HIGH)] * 3 + [(LOW, HIGH)] * 4
    plain, seen, steps = _mixed(episode * 4, None)
    lock_at = H0 + 28 * HOUR
    assert seen[-1] == (lock_at, RegimeChange.LOCK, RegimeGroup.UNKNOWN)
    assert plain.active == frozenset()
    assert plain.track(RegimeGroup.RANGE) == GroupTrack(group=RegimeGroup.RANGE)
    assert plain.track(RegimeGroup.TREND_UP) == GroupTrack(group=RegimeGroup.TREND_UP)
    locked_reading = steps[-1].reading
    assert (locked_reading.primary, locked_reading.reason) == (
        RegimeGroup.UNKNOWN, RegimeReason.REGIME_UNSTABLE,
    )  # fmt: skip
    assert locked_reading.active == frozenset()
    stressed, seen, steps = _mixed(episode * 4, HIGH)
    assert (H0 + 45 * 60_000, RegimeChange.ENTER, RegimeGroup.STRESS) in seen
    assert stressed.active == frozenset({RegimeGroup.STRESS})
    assert stressed.primary is RegimeGroup.STRESS
    assert steps[-1].reading.primary is RegimeGroup.UNKNOWN
    assert steps[-1].reading.active == frozenset({RegimeGroup.STRESS})
    assert steps[-1].reading.reason is RegimeReason.REGIME_UNSTABLE
    held = step_regime(
        stressed, PARAMS, timeframe=Timeframe.M15, close_ms=lock_at + 900_000,
        memberships={RegimeGroup.STRESS: HIGH},
    )  # fmt: skip
    assert (held.reading.primary, held.reading.reason) == (
        RegimeGroup.UNKNOWN, RegimeReason.REGIME_UNSTABLE,
    )  # fmt: skip
    assert held.reading.active == frozenset({RegimeGroup.STRESS})
    assert held.transitions == ()
    frozen, during, steps = _mixed([(HIGH, HIGH)] * 6, LOW, start=lock_at, state=stressed)
    assert during == [(lock_at + 900_000, RegimeChange.EXIT, RegimeGroup.STRESS)]
    assert frozen.active == frozenset()
    assert steps[-1].reading.primary is RegimeGroup.UNKNOWN
    assert steps[-1].reading.active == frozenset()


def test_the_counts_restart_when_the_lock_ends() -> None:
    """STRESS runs during the lock; its exits there never carry over into the next window."""
    episode = [(HIGH, HIGH)] * 3 + [(LOW, HIGH)] * 4
    locked, _, _ = _mixed(episode * 4, None)
    unlock_at = H0 + 28 * HOUR + 7 * DAY
    stress_episode = [HIGH] * 3 + [LOW] * 16
    state = locked
    seen: list[tuple[int, RegimeChange, RegimeGroup]] = []
    close = unlock_at - 15 * HOUR
    for value in stress_episode * 4:
        close += 900_000
        if close % HOUR == 0:
            hourly = step_regime(
                state, PARAMS, timeframe=Timeframe.H1, close_ms=close,
                memberships={},
            )  # fmt: skip
            state = hourly.state
            seen += [(t.at_ms, t.change, t.group) for t in hourly.transitions]
        fast = step_regime(
            state, PARAMS, timeframe=Timeframe.M15, close_ms=close,
            memberships={RegimeGroup.STRESS: value},
        )  # fmt: skip
        state = fast.state
        seen += [(t.at_ms, t.change, t.group) for t in fast.transitions]
    changes = [(change, group) for _, change, group in seen]
    assert changes.count((RegimeChange.EXIT, RegimeGroup.STRESS)) == 4
    assert (RegimeChange.UNLOCK, RegimeGroup.UNKNOWN) in changes
    assert (RegimeChange.LOCK, RegimeGroup.UNKNOWN) not in changes
    assert len(state.track(RegimeGroup.STRESS).exits) == 1


CRASH: Final = QuarterMoves(low=Decimal(-8), high=Decimal(0))
STEADY_DOWN: Final = HourIndicators(
    er10=Decimal("0.6"), adx14=Decimal(40), z24=Decimal(-3), donchian_position=Decimal(0),
    vol_ratio=Decimal("1.0"),
)  # fmt: skip
"""A steady downtrend: CHAOTIC 0, so STRESS can only be carried by the 15m moves."""


def test_missing_15m_moves_never_end_a_stress_episode() -> None:
    """Review round 2: STRESS entered on PANIC holds while the 15m bars are missing (it used to
    fall back to CHAOTIC 0 and exit, counting a flip); it exits once the moves are back and calm."""
    state = new_regime_state("ALTUSDT", PARAMS)
    seen: list[tuple[int, RegimeChange, RegimeGroup]] = []

    def quarter(index: int, moves: QuarterMoves | None) -> None:
        nonlocal state
        step = classify_close(
            state, PARAMS, timeframe=Timeframe.M15, close_ms=H0 + index * 900_000,
            hour=STEADY_DOWN, moves=moves, context=RegimeContext(),
        )  # fmt: skip
        state = step.state
        seen.extend((t.at_ms, t.change, t.group) for t in step.transitions)

    for index in range(1, 4):
        quarter(index, CRASH)
    assert seen == [(H0 + 3 * 900_000, RegimeChange.ENTER, RegimeGroup.STRESS)]
    for index in range(4, 40):
        quarter(index, None)
    assert len(seen) == 1
    assert state.track(RegimeGroup.STRESS).exits == ()
    quarter(40, QUIET_MOVES)
    assert seen[-1] == (H0 + 40 * 900_000, RegimeChange.EXIT, RegimeGroup.STRESS)


def test_missing_hour_indicators_or_percentile_never_end_an_expansion() -> None:
    """EXPANSION holds while the 1h indicators are missing (INSUFFICIENT_DATA) and while the volume
    percentile it was read with is missing; it exits when both are back and low."""
    hot = replace(QUIET_HOUR, vol_ratio=Decimal("2.0"))
    tuesday = H0 + 4 * DAY
    state = new_regime_state("ALTUSDT", PARAMS)
    seen: list[tuple[int, RegimeChange, RegimeGroup]] = []
    readings = []
    plan = (
        [(hot, Decimal("0.5"))] * 8 + [(None, None)] * 3 + [(QUIET_HOUR, None)] * 3
        + [(QUIET_HOUR, Decimal("0.5"))]
    )  # fmt: skip
    for index, (hour, percentile) in enumerate(plan, start=1):
        step = classify_close(
            state, PARAMS, timeframe=Timeframe.H1, close_ms=tuesday + index * HOUR, hour=hour,
            moves=None, context=RegimeContext(volume_percentile=percentile),
        )  # fmt: skip
        state = step.state
        readings.append(step.reading)
        seen += [
            (t.at_ms, t.change, t.group)
            for t in step.transitions
            if t.group is RegimeGroup.EXPANSION
        ]
    assert seen == [
        (tuesday + 3 * HOUR, RegimeChange.ENTER, RegimeGroup.EXPANSION),
        (tuesday + 15 * HOUR, RegimeChange.EXIT, RegimeGroup.EXPANSION),
    ]
    assert readings[9].reason is RegimeReason.INSUFFICIENT_DATA
    assert RegimeGroup.EXPANSION in readings[13].active


def test_evidence_that_arrives_during_an_episode_also_holds_it() -> None:
    """STRESS enters on CHAOTIC before the 15m moves exist; the moves arrive and PANIC carries it;
    when the moves go missing again it holds (the basis grew), and exits once they are back."""
    wild = HourIndicators(
        er10=Decimal("0.1"), adx14=Decimal(10), z24=Decimal(0),
        donchian_position=Decimal("0.5"), vol_ratio=Decimal("2.5"),
    )  # fmt: skip
    state = new_regime_state("ALTUSDT", PARAMS)
    seen: list[tuple[int, RegimeChange]] = []
    step_moves: list[QuarterMoves | None] = [None] * 3 + [CRASH] * 7 + [None] * 20 + [QUIET_MOVES]
    plan = [(wild if index < 3 else STEADY_DOWN, moves) for index, moves in enumerate(step_moves)]
    for index, (hour, moves) in enumerate(plan, start=1):
        step = classify_close(
            state, PARAMS, timeframe=Timeframe.M15, close_ms=H0 + index * 900_000, hour=hour,
            moves=moves, context=RegimeContext(),
        )  # fmt: skip
        state = step.state
        seen += [(index, t.change) for t in step.transitions if t.group is RegimeGroup.STRESS]
    assert seen == [(3, RegimeChange.ENTER), (31, RegimeChange.EXIT)]


def test_an_input_a_scope_never_had_does_not_hold_a_group() -> None:
    """No stickiness: STRESS carried by CHAOTIC on a scope without 15m moves exits normally."""
    wild = HourIndicators(
        er10=Decimal("0.1"), adx14=Decimal(10), z24=Decimal(0),
        donchian_position=Decimal("0.5"), vol_ratio=Decimal("2.5"),
    )  # fmt: skip
    state = new_regime_state("ALTUSDT", PARAMS)
    seen: list[RegimeChange] = []
    for index in range(1, 24):
        hour = wild if index <= 3 else STEADY_DOWN
        step = classify_close(
            state, PARAMS, timeframe=Timeframe.M15, close_ms=H0 + index * 900_000, hour=hour,
            moves=None, context=RegimeContext(),
        )  # fmt: skip
        state = step.state
        seen += [t.change for t in step.transitions if t.group is RegimeGroup.STRESS]
    assert seen == [RegimeChange.ENTER, RegimeChange.EXIT]


def test_the_groups_of_one_timeframe_move_only_on_its_closes() -> None:
    state = new_regime_state("MARKET", PARAMS)
    both = {RegimeGroup.STRESS: HIGH, RegimeGroup.RANGE: HIGH}
    for index in range(3):
        close = H0 + (index + 1) * HOUR
        state = step_regime(
            state, PARAMS, timeframe=Timeframe.H1, close_ms=close, memberships=both
        ).state
    assert state.active == frozenset({RegimeGroup.RANGE})
    fast = {RegimeGroup.STRESS: HIGH, RegimeGroup.RANGE: LOW}
    quarters = [H0 + 3 * HOUR + (index + 1) * 900_000 for index in range(3)]
    for close in quarters[:2]:
        state = step_regime(
            state, PARAMS, timeframe=Timeframe.M15, close_ms=close, memberships=fast
        ).state
    step = step_regime(
        state, PARAMS, timeframe=Timeframe.M15, close_ms=quarters[2], memberships=fast
    )
    assert step.state.active == frozenset({RegimeGroup.RANGE, RegimeGroup.STRESS})
    assert step.reading.primary is RegimeGroup.STRESS
    assert step.reading.label is ValueLabel.UNCALIBRATED


def test_steps_must_be_on_the_timeframe_and_in_time_order() -> None:
    state = new_regime_state("ALTUSDT", PARAMS)
    with pytest.raises(ValueError, match="not on a close"):
        step_regime(state, PARAMS, timeframe=Timeframe.H1, close_ms=H0 + 900_000, memberships={})
    with pytest.raises(ValueError, match="1h or a 15m"):
        step_regime(state, PARAMS, timeframe=Timeframe.M5, close_ms=H0, memberships={})
    state = step_regime(state, PARAMS, timeframe=Timeframe.H1, close_ms=H0, memberships={}).state
    with pytest.raises(ValueError, match="time order"):
        step_regime(state, PARAMS, timeframe=Timeframe.H1, close_ms=H0, memberships={})
    with pytest.raises(ValueError, match="non-empty"):
        new_regime_state("", PARAMS)


# --- the classifier version ----------------------------------------------------------------------


def test_the_classifier_version_names_the_formula_and_every_parameter() -> None:
    version = classifier_version(PARAMS)
    assert version.startswith("rgm_")
    assert version == classifier_version(RegimeParams())
    variants = [
        RegimeParams(enter_threshold=Decimal("0.71")),
        RegimeParams(enter_bars=2),
        RegimeParams(exit_threshold=Decimal("0.39")),
        RegimeParams(min_dwell_ms=3 * HOUR),
        RegimeParams(max_flips=4),
        RegimeParams(lock_ms=DAY),
        RegimeParams(flip_window_ms=DAY),
    ]
    assert len({classifier_version(p) for p in variants} | {version}) == len(variants) + 1


def test_the_formula_tag_and_default_classifier_are_pinned() -> None:
    """LR-10 8 (c): the tag and the id of the default classifier are pinned, so a change of the
    published reading (LR-8 (a): UNKNOWN during a lock) cannot keep the version of the earlier
    readings (labels.2 was rgm_K8CV2F1AVTWD1WGDGFZZNNCYNB) and relabel their stored states."""
    assert FORMULA_TAG == "regime_v1.labels.3"
    assert classifier_version(RegimeParams()) == "rgm_91M37YDM007NG9XYRJEZA1T83A"
    assert new_regime_state("ALTUSDT", RegimeParams()).classifier_version == (
        "rgm_91M37YDM007NG9XYRJEZA1T83A"
    )


def test_a_state_is_never_relabelled_by_another_classifier() -> None:
    state, seen = run_1h([HIGH] * 3)
    assert seen
    other = RegimeParams(enter_bars=2)
    with pytest.raises(ValueError, match="never relabel"):
        step_regime(state, other, timeframe=Timeframe.H1, close_ms=H0 + 10 * HOUR, memberships={})
    step = step_regime(
        state, PARAMS, timeframe=Timeframe.H1, close_ms=H0 + 4 * HOUR, memberships={}
    )
    assert step.reading.classifier_version == state.classifier_version
    with pytest.raises(ValueError, match="below enter"):
        RegimeParams(exit_threshold=Decimal("0.70"))
    with pytest.raises(ValueError, match="in \\[0, 1\\]"):
        RegimeParams(enter_threshold=Decimal("1.1"))


# --- indicators -----------------------------------------------------------------------------------


@pytest.mark.parametrize("symbol", ["BTCUSDT", "AVAXUSDT"])
def test_hour_indicators_match_the_reference_on_fx6(symbol: str) -> None:
    candles = fx6_candles(symbol)
    reference = Series(fx6_bars(symbol), HOUR)
    series = new_hour_series()
    compared = 0
    for index, bar in enumerate(candles):
        series.add(bar)
        close = bar.open_time_ms + HOUR
        got = hour_indicators_of(series, close)
        if index % 7 and index != len(candles) - 1:
            continue
        expected = hour_reference(reference, close)
        if expected is None:
            assert got is None
            continue
        assert got is not None
        assert (got.er10, got.adx14, got.z24, got.donchian_position, got.vol_ratio) == (
            expected.er10, expected.adx14, expected.z24, expected.position, expected.ratio,
        )  # fmt: skip
        compared += 1
        if index in {200, 497}:
            assert hour_indicators(candles, close) == got
    assert compared == len(
        [i for i in range(168, len(candles)) if i % 7 == 0 or i == len(candles) - 1]
    )


def test_the_15m_moves_match_the_reference_on_fx4() -> None:
    bars = quarter_bars("2025-10-10")
    reference = Series(bars, 900_000)
    series = new_quarter_series()
    seen = 0
    for start, o, h, low, c in bars:
        series.add(candle("BTCUSDT", Timeframe.M15, start, (str(o), str(h), str(low), str(c))))
        moves = quarter_moves_of(series, start + 900_000)
        expected = moves_reference(reference, start + 900_000)
        assert (None if moves is None else (moves.low, moves.high)) == expected
        seen += moves is not None
    assert seen > 0


def test_a_forming_or_future_bar_is_never_read() -> None:
    """M10-49: only bars closed by the close are read; a forming bar is refused outright."""
    candles = fx6_candles("BTCUSDT")
    close = candles[300].open_time_ms + HOUR
    assert hour_indicators(candles, close) == hour_indicators(candles[:301], close)
    series = new_hour_series()
    for bar in candles[:301]:
        series.add(bar)
    with pytest.raises(ValueError, match="after as_of_ms"):
        hour_indicators_of(series, close - 1)
    with pytest.raises(ValueError, match="closed 1h TRADE"):
        series.add(replace(candles[301], closed=False))
    with pytest.raises(ValueError, match="closed 1h TRADE"):
        series.add(replace(candles[301], kind=CandleKind.MARK))
    assert not series.add(candles[100])
    assert hour_indicators_of(BarSeries(Timeframe.H1, 400), close) is None
    with pytest.raises(ValueError, match="ascending"):
        hour_indicators([candles[2], candles[1]], close)
    assert quarter_moves([], close) is None


def test_a_gap_restarts_the_run() -> None:
    candles = fx6_candles("ETHUSDT")
    series = new_hour_series()
    for bar in candles[:200]:
        series.add(bar)
    series.add(candles[210])
    assert len(series.bars) == 1
    assert hour_indicators_of(series, candles[210].open_time_ms + HOUR) is None


def test_a_stale_series_reads_no_indicators() -> None:
    """When the bar feed stalls, the series' newest bar is not the one that closed last: the
    indicators are None and the close reads INSUFFICIENT_DATA (never classified on old bars)."""
    candles = fx6_candles("BTCUSDT")
    series = new_hour_series()
    for bar in candles[:300]:
        series.add(bar)
    close = candles[299].open_time_ms + HOUR
    assert hour_indicators_of(series, close) is not None
    assert hour_indicators_of(series, close + HOUR) is None
    assert hour_indicators_of(series, close + 2 * HOUR) is None
    bars = quarter_bars("2020-03-12")
    quarters = new_quarter_series()
    for start, o, h, low, c in bars[:150]:
        quarters.add(candle("BTCUSDT", Timeframe.M15, start, (str(o), str(h), str(low), str(c))))
    last = bars[149][0] + 900_000
    assert quarter_moves_of(quarters, last) is not None
    assert quarter_moves_of(quarters, last + 30 * 60_000) is None
    step = classify_close(
        new_regime_state("BTCUSDT", PARAMS), PARAMS, timeframe=Timeframe.H1,
        close_ms=close + 2 * HOUR, hour=hour_indicators_of(series, close + 2 * HOUR), moves=None,
        context=RegimeContext(),
    )  # fmt: skip
    assert step.reading.reason is RegimeReason.INSUFFICIENT_DATA


# --- labels, groups and the calendar ------------------------------------------------------------


def _hour(**fields: str) -> HourIndicators:
    values = {"er10": "0.5", "adx14": "40", "z24": "3", "donchian_position": "1", "vol_ratio": "1"}
    values.update(fields)
    return HourIndicators(**{key: Decimal(value) for key, value in values.items()})


def test_label_scores_follow_the_written_formulas() -> None:
    tuesday = H0 + 4 * DAY + 10 * HOUR
    scores = label_scores(_hour(), None, RegimeContext(), tuesday)
    assert scores[MarketLabel.STRONG_UPTREND] == Decimal(1)
    assert scores[MarketLabel.UPTREND] == Decimal(1)
    assert scores[MarketLabel.DOWNTREND] == Decimal("0.5")
    assert scores[MarketLabel.RANGE] == Decimal(0)
    assert scores[MarketLabel.PANIC] is None
    assert scores[MarketLabel.WEEKEND] == Decimal(0)
    # a label read from one context fact alone is unknown without it (review round 2)
    assert scores[MarketLabel.NEWS] is None
    assert scores[MarketLabel.LIQUIDITY_EXPANSION] is None
    quiet = label_scores(
        _hour(), None, RegimeContext(event_phase=EventPhase.NONE, volume_percentile=Decimal("0.5")),
        tuesday,
    )  # fmt: skip
    assert quiet[MarketLabel.NEWS] == Decimal(0)
    assert quiet[MarketLabel.LIQUIDITY_EXPANSION] == Decimal(0)
    groups = group_memberships(scores)
    assert groups[RegimeGroup.TREND_UP] == Decimal(1)
    assert groups[RegimeGroup.STRESS] is not None  # CHAOTIC is known from the 1h indicators
    assert groups[RegimeGroup.EVENT] is None


def test_context_facts_raise_only_their_labels_and_a_missing_one_adds_nothing() -> None:
    moment = H0 + 4 * DAY + 10 * HOUR
    crash = QuarterMoves(low=Decimal(-7), high=Decimal(0))
    plain = label_scores(None, crash, RegimeContext(), moment)
    assert plain[MarketLabel.PANIC] == Decimal(1)
    assert plain[MarketLabel.LONG_SQUEEZE] == Decimal("0.5")
    assert plain[MarketLabel.CHAOTIC] is None
    rich = label_scores(
        None,
        crash,
        RegimeContext(
            btc_state=BtcState.SHOCK_DOWN,
            forced_sell_ratio=Decimal(5),
            event_phase=EventPhase.NEWS,
            volume_percentile=Decimal("0.05"),
        ),
        moment,
    )
    assert rich[MarketLabel.LONG_SQUEEZE] == Decimal(1)
    assert rich[MarketLabel.NEWS] == Decimal(1)
    assert rich[MarketLabel.LIQUIDITY_CONTRACTION] == Decimal("0.75")
    shock_only = label_scores(
        None,
        QuarterMoves(low=Decimal(0), high=Decimal(0)),
        RegimeContext(btc_state=BtcState.SHOCK_DOWN),
        moment,
    )
    assert shock_only[MarketLabel.PANIC] == Decimal(1)
    with pytest.raises(ValueError, match="volume_percentile"):
        RegimeContext(volume_percentile=Decimal("1.5"))
    with pytest.raises(TypeError):
        RegimeContext(btc_state="SHOCK_DOWN")  # type: ignore[arg-type]


def test_weekends_and_sessions_are_utc_calendar_facts() -> None:
    saturday_noon = H0 + DAY + 12 * HOUR
    assert is_weekend(saturday_noon)
    assert is_weekend(H0 + 3 * DAY)  # the bar ending at Monday 00:00 is Sunday's last hour
    assert not is_weekend(H0 + 3 * DAY + HOUR)
    assert session_tags(H0 + 1 * HOUR) == frozenset({SessionTag.ASIAN})
    assert session_tags(H0 + 8 * HOUR) == frozenset({SessionTag.ASIAN, SessionTag.EUROPEAN})
    assert session_tags(H0 + 15 * HOUR) == frozenset({SessionTag.EUROPEAN, SessionTag.US})
    assert session_tags(H0 + 23 * HOUR) == frozenset()


def test_without_the_hour_indicators_only_a_conservative_primary_shows() -> None:
    state = new_regime_state("ALTUSDT", PARAMS)
    memberships: dict[RegimeGroup, Decimal | None] = {
        RegimeGroup.TREND_UP: HIGH,
        RegimeGroup.THIN: None,
    }
    for index in range(3):
        state = step_regime(
            state,
            PARAMS,
            timeframe=Timeframe.H1,
            close_ms=H0 + (index + 1) * HOUR,
            memberships=memberships,
        ).state
    blind = step_regime(
        state,
        PARAMS,
        timeframe=Timeframe.H1,
        close_ms=H0 + 4 * HOUR,
        memberships={},
        indicators_known=False,
    )
    assert blind.reading.reason is RegimeReason.INSUFFICIENT_DATA
    assert blind.reading.primary is RegimeGroup.UNKNOWN
    assert RegimeGroup.TREND_UP in blind.reading.active
    weekend_state = new_regime_state("ALTUSDT", PARAMS)
    saturday = H0 + DAY
    step = blind
    for index in range(3):
        step = classify_close(
            weekend_state, PARAMS, timeframe=Timeframe.H1, close_ms=saturday + (index + 1) * HOUR,
            hour=None, moves=None, context=RegimeContext(),
        )  # fmt: skip
        weekend_state = step.state
    assert step.reading.reason is RegimeReason.INSUFFICIENT_DATA
    assert step.reading.primary is RegimeGroup.THIN
