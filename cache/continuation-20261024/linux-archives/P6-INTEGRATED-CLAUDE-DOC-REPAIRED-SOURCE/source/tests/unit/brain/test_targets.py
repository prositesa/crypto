"""Targets and outcome labels of the brain (brain plan task B3).

Every golden is typed in and was computed outside the module (Python's ``decimal`` at 40 digits:
``ln(1.01) = 0.009950331``, ``ln(117.5 / 103) = 0.131709345``). The cases pin what the
mutations M48 (the forming bar included), M49 (the horizon end one bar late), M50 (a label before
the embargo), M51 (a late record scored), M52 (a gap scored as FLAT) and M53 (the reference
re-read from the store) change.
"""

from decimal import Decimal
from typing import Final

import pytest

from tests.unit.brain.score_builders import (
    T0,
    alternating_closes,
    candle,
    flat_minute,
    hours,
    minutes,
    stepped_minutes,
)
from trader_domain.brain_outputs import EntryKind, PlanSide
from trader_domain.brain_pack import ClassCounts, OutcomeClass, PackSession, RegimeBucket
from trader_domain.brain_targets import (
    HOUR_MS,
    MIN_TARGET_BARS,
    MINUTE_MS,
    TARGET_HISTORY_HOURS,
    TARGET_VERSION,
    BarrierOutcome,
    BarrierPlan,
    BarrierTarget,
    DirectionTarget,
    LabelPolicy,
    LabelReference,
    LabelStatus,
    SessionSpan,
    VoidReason,
    barrier_label,
    direction_label,
    fix_reference,
    frozen_targets_of,
    log_return,
    outcome_class,
    reference_open_ms,
    regime_of,
    sigma_of_horizon,
    theta_of,
    tp_first_event,
)
from trader_domain.candles import Candle, CandleKind, Timeframe

LN_1_01: Final = Decimal("0.009950331")
END_MS: Final = T0 + 200 * HOUR_MS


# --- target primitives ----------------------------------------------------------------------------


def test_the_target_version_is_one() -> None:
    assert TARGET_VERSION == 1


def test_log_return_goldens() -> None:
    assert log_return(Decimal(2), Decimal(1)) == Decimal("0.693147181")
    assert log_return(Decimal("117.5"), Decimal(103)) == Decimal("0.131709345")
    assert log_return(Decimal(1), Decimal(2)) == Decimal("-0.693147181")
    assert log_return(Decimal(100), Decimal(100)) == 0


@pytest.mark.parametrize(("end", "ref"), [(Decimal(0), Decimal(1)), (Decimal(1), Decimal(-1))])
def test_log_return_refuses_a_price_that_is_not_above_zero(end: Decimal, ref: Decimal) -> None:
    with pytest.raises(ValueError, match="above zero"):
        log_return(end, ref)


def test_log_return_refuses_a_float() -> None:
    with pytest.raises(ValueError, match="Decimal"):
        log_return(2.0, Decimal(1))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("r", "expected"),
    [
        ("0.01", OutcomeClass.UP),
        ("0.009999999", OutcomeClass.FLAT),
        ("0", OutcomeClass.FLAT),
        ("-0.009999999", OutcomeClass.FLAT),
        ("-0.01", OutcomeClass.DOWN),
        ("-0.5", OutcomeClass.DOWN),
    ],
)
def test_the_class_bounds_are_inclusive_at_theta(r: str, expected: OutcomeClass) -> None:
    assert outcome_class(Decimal(r), Decimal("0.01")) is expected


def test_the_class_needs_a_positive_theta() -> None:
    with pytest.raises(ValueError, match="theta"):
        outcome_class(Decimal(0), Decimal(0))


@pytest.mark.parametrize(
    ("horizon_s", "theta", "sigma_h"),
    [(900, "0.00086", "0.002"), (3_600, "0.00172", "0.004"), (14_400, "0.00344", "0.008")],
)
def test_theta_is_043_sigma_h(horizon_s: int, theta: str, sigma_h: str) -> None:
    assert theta_of(Decimal("0.004"), horizon_s) == Decimal(theta)
    assert sigma_of_horizon(Decimal("0.004"), horizon_s) == Decimal(sigma_h)


def test_theta_refuses_a_horizon_that_is_not_a_brain_horizon() -> None:
    with pytest.raises(ValueError, match="horizon_s"):
        theta_of(Decimal("0.004"), 7_200)


@pytest.mark.parametrize(
    ("z24", "ratio", "bucket"),
    [
        ("1", "1", RegimeBucket.UP_NORMAL),
        ("0.999999999", "1", RegimeBucket.RANGE_NORMAL),
        ("-1", "1.3", RegimeBucket.DOWN_HIGH),
        ("-0.999999999", "1.299999999", RegimeBucket.RANGE_NORMAL),
        ("2.5", "1.3", RegimeBucket.UP_HIGH),
        ("0", "2", RegimeBucket.RANGE_HIGH),
        ("-3", "0.5", RegimeBucket.DOWN_NORMAL),
    ],
)
def test_regime_bucket_v0(z24: str, ratio: str, bucket: RegimeBucket) -> None:
    assert regime_of(Decimal(z24), Decimal(ratio)) is bucket


# --- frozen targets -------------------------------------------------------------------------------


def test_the_minimum_series_gives_the_golden_targets() -> None:
    bars = hours(alternating_closes(MIN_TARGET_BARS), end_ms=END_MS)
    frozen = frozen_targets_of(bars, END_MS)
    assert frozen is not None
    stats = frozen.stats
    assert stats.sigma_1h == LN_1_01
    assert stats.theta_1h == Decimal("0.004278642")
    assert stats.theta_4h == Decimal("0.008557285")
    assert stats.ret_1h == -LN_1_01
    assert stats.ret_4h == 0
    assert stats.ret_24h == 0
    assert stats.z24 == 0
    assert stats.vol_ratio == 1
    assert stats.atr14_1h == 1
    assert stats.clim_1h == ClassCounts(up=2, flat=0, down=2)
    assert stats.clim_4h == ClassCounts(up=0, flat=1, down=0)
    assert frozen.regime is RegimeBucket.RANGE_NORMAL


def test_atr14_counts_the_gap_terms_of_the_true_range() -> None:
    """Review BR-MUT-12 (T7): the last hour opens at 110 after a close of 101 (high 111, low 109):
    its true range is 10, not 2; the 13 hours before have a true range of 1: ATR14 = 23 / 14."""
    bars = hours(alternating_closes(MIN_TARGET_BARS), end_ms=END_MS)
    gapped = candle(bars[-1].open_time_ms, ("110", "111", "109", "110"), timeframe=Timeframe.H1)
    frozen = frozen_targets_of([*bars[:-1], gapped], END_MS)
    assert frozen is not None
    assert frozen.stats.atr14_1h == Decimal("1.642857143")


def test_one_bar_fewer_gives_insufficient_data() -> None:
    bars = hours(alternating_closes(MIN_TARGET_BARS - 1), end_ms=END_MS)
    assert frozen_targets_of(bars, END_MS) is None


def test_a_rising_series_is_an_up_regime_and_every_window_is_up() -> None:
    closes = [Decimal(100 + index) for index in range(MIN_TARGET_BARS + 30)]
    frozen = frozen_targets_of(hours(closes, end_ms=END_MS), END_MS)
    assert frozen is not None
    assert frozen.regime is RegimeBucket.UP_NORMAL
    assert frozen.stats.z24 >= 1
    assert frozen.stats.clim_1h.flat == frozen.stats.clim_1h.down == 0
    assert frozen.stats.clim_4h.flat == frozen.stats.clim_4h.down == 0


def test_the_forming_bar_is_never_read() -> None:
    """Mutation M48: a bar that has not closed by as_of changes nothing."""
    bars = hours(alternating_closes(MIN_TARGET_BARS), end_ms=END_MS)
    expected = frozen_targets_of(bars, END_MS)
    crazy = ("100", "1000", "1", "999")
    forming = candle(END_MS, crazy, timeframe=Timeframe.H1, closed=False)
    assert frozen_targets_of([*bars, forming], END_MS) == expected
    # Flagged closed by the stream but not yet closed at as_of: still not read.
    early = candle(END_MS, crazy, timeframe=Timeframe.H1)
    assert frozen_targets_of([*bars, early], END_MS + 30 * MINUTE_MS) == expected
    # Once it has closed, it is read.
    assert frozen_targets_of([*bars, early], END_MS + HOUR_MS) != expected


def test_stale_data_gives_insufficient_data() -> None:
    bars = hours(alternating_closes(MIN_TARGET_BARS + 5), end_ms=END_MS)
    assert frozen_targets_of(bars, END_MS + HOUR_MS) is None


def test_only_the_trailing_run_of_consecutive_bars_counts() -> None:
    bars = hours(alternating_closes(MIN_TARGET_BARS + 10), end_ms=END_MS)
    assert frozen_targets_of(bars[:5] + bars[6:], END_MS) is not None
    assert frozen_targets_of(bars[:-20] + bars[-19:], END_MS) is None


def test_bars_older_than_the_history_bound_change_nothing() -> None:
    """A thousandfold crash older than ``TARGET_HISTORY_HOURS`` returns is not read: its EWMA
    weight would be about 2^-38, enough to move a sigma of 1E-4 by more than a percent."""
    quiet = [
        Decimal(100) if index % 2 else Decimal("100.01")
        for index in range(TARGET_HISTORY_HOURS + 40)
    ]
    bars = hours([Decimal(100_000), *quiet], end_ms=END_MS)
    expected = frozen_targets_of(bars, END_MS)
    assert expected is not None
    assert expected.stats.sigma_1h < Decimal("0.0002")
    assert frozen_targets_of(bars[-(TARGET_HISTORY_HOURS + 1) :], END_MS) == expected


def test_targets_refuse_bars_of_another_timeframe_kind_or_order() -> None:
    bars = hours(alternating_closes(MIN_TARGET_BARS), end_ms=END_MS)
    with pytest.raises(ValueError, match="1h"):
        frozen_targets_of([flat_minute(T0)], END_MS)
    with pytest.raises(ValueError, match="TRADE"):
        frozen_targets_of(
            [candle(T0, ("1", "1", "1", "1"), timeframe=Timeframe.H1, kind=CandleKind.MARK)],
            END_MS,
        )
    with pytest.raises(ValueError, match="ascending"):
        frozen_targets_of([bars[1], bars[0]], END_MS)


# --- direction labels -----------------------------------------------------------------------------

AS_OF: Final = T0
RECEIPT: Final = T0 + 150_000
"""2.5 minutes after the pack: the reference bar is bar 3 (it opens at T0 + 3 min)."""
REF_OPEN: Final = T0 + 3 * MINUTE_MS
END: Final = REF_OPEN + 900_000
READY: Final = END + 120_000
BARS: Final = stepped_minutes(T0, 25)
"""Bar i opens at 100 + i and closes at 100.5 + i: P_ref = 103, P_end = close of bar 17."""


def target(*, recorded_ms: int = RECEIPT + 1_000, theta: str = "0.01") -> DirectionTarget:
    return DirectionTarget(
        as_of_ms=AS_OF,
        receipt_ms=RECEIPT,
        recorded_ms=recorded_ms,
        horizon_s=900,
        theta=Decimal(theta),
    )


def test_the_reference_is_the_first_minute_at_or_after_receipt() -> None:
    assert reference_open_ms(T0) == T0
    assert reference_open_ms(T0 + 1) == T0 + MINUTE_MS
    assert reference_open_ms(T0 + MINUTE_MS - 1) == T0 + MINUTE_MS
    assert reference_open_ms(RECEIPT) == REF_OPEN


def test_a_resolved_label_uses_the_reference_open_and_the_horizon_close() -> None:
    """Mutation M49: the close of the bar that ENDS at P_ref time + h, not one bar later."""
    label = direction_label(target(), BARS, READY)
    assert label.status is LabelStatus.RESOLVED
    assert label.void_reason is None
    assert label.p_ref == Decimal(103)
    assert label.p_end == Decimal("117.5")
    assert label.log_return == Decimal("0.131709345")
    assert label.outcome is OutcomeClass.UP
    assert (label.ref_open_ms, label.end_ms, label.ready_ms) == (REF_OPEN, END, READY)


def test_the_label_is_pending_until_the_end_plus_the_embargo() -> None:
    """Mutation M50: one millisecond before the embargo ends the label is still PENDING."""
    pending = direction_label(target(), BARS, READY - 1)
    assert pending.status is LabelStatus.PENDING
    assert pending.outcome is None
    assert pending.log_return is None
    no_embargo = LabelPolicy(embargo_s=0)
    assert direction_label(target(), BARS, END, policy=no_embargo).status is LabelStatus.RESOLVED
    assert direction_label(target(), BARS, END - 1, policy=no_embargo).status is (
        LabelStatus.PENDING
    )


def test_a_late_record_is_excluded_whatever_the_bars_say() -> None:
    """Mutation M51: a record written after as_of + max_record_lag is never scored."""
    late = direction_label(target(recorded_ms=AS_OF + 360_001), BARS, READY)
    assert late.status is LabelStatus.EXCLUDED_LATE
    assert late.outcome is None
    on_time = direction_label(target(recorded_ms=AS_OF + 360_000), BARS, READY)
    assert on_time.status is LabelStatus.RESOLVED


def test_a_gap_is_void_never_flat() -> None:
    """Mutation M52: a missing minute inside the window with later bars present is VOID."""
    flat_bars = [flat_minute(T0 + index * MINUTE_MS) for index in range(25)]
    assert direction_label(target(), flat_bars, READY).outcome is OutcomeClass.FLAT
    holed = flat_bars[:10] + flat_bars[11:]
    label = direction_label(target(), holed, READY)
    assert label.status is LabelStatus.VOID
    assert label.void_reason is VoidReason.GAP
    assert label.outcome is None
    missing_reference = flat_bars[:3] + flat_bars[4:]
    assert direction_label(target(), missing_reference, READY).void_reason is VoidReason.GAP


def test_a_missing_tail_is_pending_until_void_after() -> None:
    short = BARS[:17]
    assert direction_label(target(), short, READY).status is LabelStatus.PENDING
    week = 604_800_000
    assert direction_label(target(), short, END + week - 1).status is LabelStatus.PENDING
    void = direction_label(target(), short, END + week)
    assert (void.status, void.void_reason) == (LabelStatus.VOID, VoidReason.UNRESOLVED)


def test_a_forming_end_bar_is_never_read() -> None:
    """Mutation M48 on the label side: an end bar not marked closed is not there yet."""
    forming = candle(END - MINUTE_MS, ("117", "117.5", "117", "117.5"), closed=False)
    bars = [*BARS[:17], forming]
    assert direction_label(target(), bars, READY).status is LabelStatus.PENDING


def test_the_frozen_reference_is_used_not_the_bar() -> None:
    """Mutation M53: the reference fixed once is never re-read from the store."""
    reference = LabelReference(ref_open_ms=REF_OPEN, p_ref=Decimal(50))
    label = direction_label(target(), BARS, READY, reference=reference)
    assert label.p_ref == Decimal(50)
    assert label.log_return == Decimal("0.854415328")
    other = LabelReference(ref_open_ms=REF_OPEN + MINUTE_MS, p_ref=Decimal(50))
    with pytest.raises(ValueError, match="reference"):
        direction_label(target(), BARS, READY, reference=other)


def test_fix_reference_waits_for_the_reference_bar_to_close() -> None:
    assert fix_reference(BARS, RECEIPT, REF_OPEN + MINUTE_MS - 1) is None
    fixed = fix_reference(BARS, RECEIPT, REF_OPEN + MINUTE_MS)
    assert fixed == LabelReference(ref_open_ms=REF_OPEN, p_ref=Decimal(103))
    assert fix_reference(BARS[:3], RECEIPT, READY) is None


def test_a_closed_session_voids_the_label() -> None:
    closed = SessionSpan(
        start_ms=END - MINUTE_MS, end_ms=END + HOUR_MS, session=PackSession.NO_TRADING
    )
    label = direction_label(target(), BARS, READY, sessions=[closed])
    assert (label.status, label.void_reason) == (LabelStatus.VOID, VoidReason.SESSION_CLOSED)
    unknown = SessionSpan(start_ms=T0, end_ms=REF_OPEN + 1, session=PackSession.UNKNOWN)
    assert direction_label(target(), BARS, READY, sessions=[unknown]).status is LabelStatus.VOID
    before = SessionSpan(start_ms=T0, end_ms=REF_OPEN, session=PackSession.NO_TRADING)
    after = SessionSpan(start_ms=END, end_ms=END + HOUR_MS, session=PackSession.NO_TRADING)
    regular = SessionSpan(start_ms=T0, end_ms=END + HOUR_MS, session=PackSession.REGULAR)
    label = direction_label(target(), BARS, READY, sessions=[before, after, regular])
    assert label.status is LabelStatus.RESOLVED


@pytest.mark.parametrize(
    ("p_end", "expected"),
    [("103.6", OutcomeClass.UP), ("103.5", OutcomeClass.FLAT), ("102.4", OutcomeClass.DOWN)],
)
def test_the_label_class_uses_the_frozen_theta(p_end: str, expected: OutcomeClass) -> None:
    """theta 0.005: ln(103.6/103) = 0.005808, ln(103.5/103) = 0.004843, ln(102.4/103) < -0.0058."""
    flat = ("103", "103", "103", "103")
    high, low = max(Decimal(103), Decimal(p_end)), min(Decimal(103), Decimal(p_end))
    end_bar = ("103", str(high), str(low), p_end)
    bars = minutes(T0, [flat] * 17 + [end_bar])
    assert direction_label(target(theta="0.005"), bars, READY).outcome is expected


def test_the_label_refuses_bars_that_are_not_last_price_minutes() -> None:
    with pytest.raises(ValueError, match="1m"):
        direction_label(target(), hours([Decimal(1)], end_ms=END_MS), READY)
    with pytest.raises(ValueError, match="TRADE"):
        direction_label(target(), [candle(T0, ("1", "1", "1", "1"), kind=CandleKind.INDEX)], READY)
    with pytest.raises(ValueError, match="ascending"):
        direction_label(target(), [BARS[1], BARS[0]], READY)


def test_a_target_refuses_times_before_the_pack_and_bad_horizons() -> None:
    with pytest.raises(ValueError, match="receipt_ms"):
        DirectionTarget(
            as_of_ms=T0, receipt_ms=T0 - 1, recorded_ms=T0, horizon_s=900, theta=Decimal(1)
        )
    with pytest.raises(ValueError, match="horizon_s"):
        DirectionTarget(as_of_ms=T0, receipt_ms=T0, recorded_ms=T0, horizon_s=60, theta=Decimal(1))


@pytest.mark.parametrize(
    "fields",
    [{"embargo_s": 901}, {"embargo_s": -1}, {"void_after_s": 86_399}, {"max_record_lag_s": 1_201}],
)
def test_the_label_policy_refuses_values_out_of_range(fields: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="must be an integer"):
        LabelPolicy(**fields)


# --- barrier labels -------------------------------------------------------------------------------

B_RECEIPT: Final = T0 + 30_000
"""The reference bar of the barrier cases is bar 1 (it opens at T0 + 1 min)."""
FLAT_ROW: Final = ("100", "100.4", "99.6", "100")


def plan(
    side: PlanSide = PlanSide.LONG,
    kind: EntryKind = EntryKind.MARKET,
    prices: tuple[str, str, str] = ("100", "99", "102"),
    fill_window_s: int = 0,
) -> BarrierTarget:
    entry, stop, take_profit = (Decimal(value) for value in prices)
    return BarrierTarget(
        plan=BarrierPlan(
            side=side,
            entry_kind=kind,
            entry=entry,
            stop=stop,
            take_profit=take_profit,
            max_hold_s=600,
            fill_window_s=fill_window_s,
        ),
        as_of_ms=T0,
        receipt_ms=B_RECEIPT,
        recorded_ms=B_RECEIPT + 1_000,
    )


def b_ready(barrier: BarrierTarget) -> int:
    windows = barrier.plan.fill_window_s + barrier.plan.max_hold_s
    return T0 + MINUTE_MS + windows * 1_000 + 120_000


def walk(rows: list[tuple[str, str, str, str]]) -> list[Candle]:
    """Bar 0 is before the reference; ``rows`` start at the reference bar."""
    return minutes(T0, [FLAT_ROW, *rows])


def test_take_profit_first() -> None:
    barrier = plan()
    rows = [
        ("100", "100.5", "99.5", "100.2"),
        ("100.2", "101", "100", "100.8"),
        ("100.8", "102.5", "100.6", "102.1"),
    ]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.status is LabelStatus.RESOLVED
    assert label.outcome is label.scored_as is BarrierOutcome.TP_FIRST
    assert not label.ambiguous
    assert (label.fill_open_ms, label.fill_price) == (T0 + MINUTE_MS, Decimal(100))
    assert label.exit_open_ms == T0 + 3 * MINUTE_MS
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (Decimal(2), Decimal(2), Decimal("0.5"))
    assert tp_first_event(label) is True


def test_stop_first() -> None:
    barrier = plan()
    rows = [
        ("100", "100.5", "99.5", "100.2"),
        ("100.2", "101", "100", "100.8"),
        ("100.8", "101", "98.9", "99"),
    ]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.STOP_FIRST
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (Decimal(-1), Decimal(1), Decimal(1))
    assert tp_first_event(label) is False


def test_both_barriers_in_one_bar_are_ambiguous_and_scored_as_stop_first() -> None:
    barrier = plan()
    rows = [("100", "100.5", "99.5", "100.2"), ("100.2", "102.5", "98.5", "101")]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.AMBIGUOUS
    assert label.scored_as is BarrierOutcome.STOP_FIRST
    assert label.ambiguous
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (Decimal(-1), Decimal(2), Decimal(1))
    assert tp_first_event(label) is False


def test_no_touch_within_max_hold_is_a_timeout() -> None:
    barrier = plan()
    rows = [FLAT_ROW] * 9 + [("100", "100.8", "99.8", "100.7")]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.TIMEOUT
    assert label.exit_open_ms == T0 + 10 * MINUTE_MS
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (
        Decimal("0.7"),
        Decimal("0.8"),
        Decimal("0.4"),
    )
    assert tp_first_event(label) is False


@pytest.mark.parametrize(
    "row",
    [
        ("98.5", "99", "98.5", "98.8"),
        # Review BR-MUT-12 (T13): a reference exactly AT the stop or the take-profit is outside
        # (a fill there would carry zero risk or no reward).
        ("99", "99.5", "98.9", "99.2"),
        ("102", "102.5", "101.5", "102"),
    ],
)
def test_a_market_entry_outside_its_barriers_is_not_filled(row: tuple[str, str, str, str]) -> None:
    barrier = plan()  # LONG at MARKET, stop 99, take-profit 102
    label = barrier_label(barrier, walk([row]), b_ready(barrier))
    assert label.outcome is BarrierOutcome.NOT_FILLED
    assert label.fill_price is None
    assert label.r_multiple is None
    assert tp_first_event(label) is None


def test_a_limit_entry_fills_at_its_price_then_takes_profit() -> None:
    barrier = plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    rows = [
        ("100", "100.4", "99.8", "100.1"),
        ("100.1", "100.2", "99.4", "99.6"),
        ("99.6", "101.2", "99.6", "101"),
    ]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.TP_FIRST
    assert (label.fill_open_ms, label.fill_price) == (T0 + 2 * MINUTE_MS, Decimal("99.5"))
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (Decimal(3), Decimal(3), Decimal("0.2"))


def test_a_stop_on_the_limit_fill_bar_decides() -> None:
    barrier = plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    rows = [("100", "100.4", "99.8", "100.1"), ("100.1", "100.2", "98.9", "99.2")]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.STOP_FIRST
    assert label.exit_open_ms == label.fill_open_ms == T0 + 2 * MINUTE_MS


def test_a_take_profit_on_the_limit_fill_bar_does_not_count() -> None:
    barrier = plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    rows = [("100.1", "101.5", "99.4", "99.6"), ("99.6", "99.7", "98.8", "98.9")]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.STOP_FIRST
    assert label.mfe_r == 0


def test_a_limit_never_touched_is_not_filled() -> None:
    barrier = plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    label = barrier_label(barrier, walk([FLAT_ROW] * 5), b_ready(barrier))
    assert label.outcome is BarrierOutcome.NOT_FILLED
    assert tp_first_event(label) is None


def test_a_short_plan_mirrors_a_long_one() -> None:
    barrier = plan(PlanSide.SHORT, prices=("100", "101", "98"))
    rows = [("100", "100.5", "99.5", "99.8"), ("99.8", "100", "97.9", "98.1")]
    label = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert label.outcome is BarrierOutcome.TP_FIRST
    assert (label.r_multiple, label.mfe_r, label.mae_r) == (Decimal(2), Decimal(2), Decimal("0.5"))


def test_a_barrier_label_waits_for_the_window_even_after_a_touch() -> None:
    barrier = plan()
    rows = [("100", "102.5", "99.9", "102")]
    assert barrier_label(barrier, walk(rows), b_ready(barrier) - 1).status is LabelStatus.PENDING
    assert barrier_label(barrier, walk(rows), b_ready(barrier)).status is LabelStatus.RESOLVED


def test_a_limit_label_waits_for_its_fill_window_and_its_hold() -> None:
    """Review BR-MUT-12 (T15): the window is the fill window PLUS max_hold, so a LIMIT label is
    never ready (nor partially resolved) 300 s early, even after it filled and took profit."""
    barrier = plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    rows = [
        ("100", "100.4", "99.8", "100.1"),
        ("100.1", "100.2", "99.4", "99.6"),
        ("99.6", "101.2", "99.6", "101"),
    ]
    assert b_ready(barrier) == T0 + MINUTE_MS + 900_000 + 120_000
    early = barrier_label(barrier, walk(rows), b_ready(barrier) - 1)
    assert (early.status, early.ready_ms) == (LabelStatus.PENDING, b_ready(barrier))
    ready = barrier_label(barrier, walk(rows), b_ready(barrier))
    assert (ready.status, ready.outcome) == (LabelStatus.RESOLVED, BarrierOutcome.TP_FIRST)


def test_a_gap_on_the_walked_path_voids_and_one_after_the_decision_does_not() -> None:
    barrier = plan()
    rows = [FLAT_ROW, FLAT_ROW, ("100", "102.5", "99.9", "102"), FLAT_ROW, FLAT_ROW, FLAT_ROW]
    bars = walk(rows)
    holed = bars[:2] + bars[3:]
    label = barrier_label(barrier, holed, b_ready(barrier))
    assert (label.status, label.void_reason) == (LabelStatus.VOID, VoidReason.GAP)
    after = bars[:5] + bars[6:]
    assert barrier_label(barrier, after, b_ready(barrier)).outcome is BarrierOutcome.TP_FIRST


def test_a_barrier_label_of_a_late_record_is_excluded() -> None:
    barrier = BarrierTarget(
        plan=plan().plan, as_of_ms=T0, receipt_ms=B_RECEIPT, recorded_ms=T0 + 360_001
    )
    label = barrier_label(barrier, walk([("100", "102.5", "99.9", "102")]), b_ready(barrier))
    assert label.status is LabelStatus.EXCLUDED_LATE
    assert tp_first_event(label) is None


def test_a_closed_session_on_the_walked_span_voids_the_barrier_label() -> None:
    barrier = plan()
    rows = [FLAT_ROW, ("100", "102.5", "99.9", "102")]
    during = SessionSpan(
        start_ms=T0 + 2 * MINUTE_MS, end_ms=T0 + 3 * MINUTE_MS, session=PackSession.NO_TRADING
    )
    label = barrier_label(barrier, walk(rows), b_ready(barrier), sessions=[during])
    assert (label.status, label.void_reason) == (LabelStatus.VOID, VoidReason.SESSION_CLOSED)
    later = SessionSpan(
        start_ms=T0 + 3 * MINUTE_MS, end_ms=T0 + HOUR_MS, session=PackSession.NO_TRADING
    )
    assert barrier_label(barrier, walk(rows), b_ready(barrier), sessions=[later]).outcome is (
        BarrierOutcome.TP_FIRST
    )


def test_a_frozen_reference_sets_the_market_fill() -> None:
    barrier = plan()
    rows = [("100", "100.5", "99.5", "100.2"), ("100.2", "102.5", "100", "102")]
    reference = LabelReference(ref_open_ms=T0 + MINUTE_MS, p_ref=Decimal("100.5"))
    label = barrier_label(barrier, walk(rows), b_ready(barrier), reference=reference)
    assert label.fill_price == Decimal("100.5")
    assert label.r_multiple == Decimal(1)


@pytest.mark.parametrize(
    ("side", "kind", "prices", "fill_window_s", "message"),
    [
        (PlanSide.NONE, EntryKind.MARKET, ("100", "99", "102"), 0, "LONG or SHORT"),
        (PlanSide.LONG, EntryKind.NONE, ("100", "99", "102"), 0, "MARKET"),
        (PlanSide.LONG, EntryKind.MARKET, ("100", "101", "102"), 0, "stop < entry"),
        (PlanSide.SHORT, EntryKind.MARKET, ("100", "99", "98"), 0, "take_profit < entry"),
        (PlanSide.LONG, EntryKind.MARKET, ("100", "99", "102"), 60, "MARKET entry"),
        (PlanSide.LONG, EntryKind.LIMIT, ("100", "99", "102"), 0, "fill_window_s"),
        (PlanSide.LONG, EntryKind.LIMIT, ("100", "99", "102"), 90, "whole minutes"),
    ],
)
def test_a_barrier_plan_refuses_a_plan_that_cannot_be_walked(
    side: PlanSide,
    kind: EntryKind,
    prices: tuple[str, str, str],
    fill_window_s: int,
    message: str,
) -> None:
    entry, stop, take_profit = (Decimal(value) for value in prices)
    with pytest.raises(ValueError, match=message):
        BarrierPlan(
            side=side,
            entry_kind=kind,
            entry=entry,
            stop=stop,
            take_profit=take_profit,
            max_hold_s=600,
            fill_window_s=fill_window_s,
        )
