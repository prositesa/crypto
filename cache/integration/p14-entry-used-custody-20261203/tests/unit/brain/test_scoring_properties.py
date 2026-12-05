"""Properties of the targets, labels, scores and weights (brain plan task B3; property file 2 of 4).

The label properties P-LA1..P-LA7 on generated 1m and 1h bar series (the test report's section 6
is not in the repository; these are the seven label rules of brain plan B3 and mutations
M48-M53, written as properties):

* P-LA1 no look-ahead: bars after the horizon end never change a direction label, and bars that
  are not closed at ``as_of`` never change the frozen targets.
* P-LA2 the reference is the open of the first 1m bar at or after the receipt (no latency credit).
* P-LA3 timing: PENDING before the end plus the embargo, and once resolved never changed by a
  later ``now`` (never partial).
* P-LA4 a missing bar inside the window is VOID (GAP) when a later bar exists, else PENDING;
  never a class.
* P-LA5 a record written after ``as_of + max_record_lag`` is EXCLUDED_LATE, whatever the bars.
* P-LA6 the class agrees with an exact oracle: ``1 - 1/q <= ln q <= q - 1`` brackets the log
  return of the price ratio ``q`` (cases inside the rounding band are skipped).
* P-LA7 barriers: the outcome agrees with a brute-force walk in fractions, AMBIGUOUS is scored
  as STOP_FIRST at -1 R, and bars after the deciding bar change nothing.

Scores and weights: the Brier score is the exact sum of squares in 0..2; a snapshot is the same
bytes whatever the order of its observations; the Murphy decomposition adds up exactly; the
weights are never negative, sum to at most 1 (exactly 1 when a free brain is in the pool), keep
the local cap, move by at most the step cap, and are equal below the n_eff floor.

Inputs are built by construction; oracles use ``fractions.Fraction``; no ``max_examples``.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Final

from hypothesis import assume, example, given
from hypothesis import strategies as st

from tests.unit.brain.score_builders import T0, brain, candle, cell, hours, observation
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_outputs import EntryKind, PlanSide
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_scoring import Probs, ScoreKind, brier3, cell_score, murphy_decomposition
from trader_domain.brain_targets import (
    HOUR_MS,
    MIN_TARGET_BARS,
    MINUTE_MS,
    BarrierOutcome,
    BarrierPlan,
    BarrierTarget,
    DirectionTarget,
    LabelStatus,
    VoidReason,
    barrier_label,
    direction_label,
    frozen_targets_of,
    log_return,
    outcome_class,
    reference_open_ms,
)
from trader_domain.brain_weights import BrainSkill, WeightSnapshot, weight_snapshot
from trader_domain.candles import Candle, Timeframe

F = Fraction
HORIZON_S: Final = 900
WINDOW_BARS: Final = HORIZON_S * 1_000 // MINUTE_MS
EMBARGO_MS: Final = 120_000
LAG_MS: Final = 360_000
GRID: Final = F(1, 10**9)
CLASSES: Final = (OutcomeClass.UP, OutcomeClass.FLAT, OutcomeClass.DOWN)

# --- generated minute bars ------------------------------------------------------------------------

SEEDS: Final = st.integers(min_value=0, max_value=2**64 - 1)
LCG_MULTIPLIER: Final = 6_364_136_223_846_793_005
LCG_INCREMENT: Final = 1_442_695_040_888_963_407
Row = tuple[Decimal, Decimal, Decimal, Decimal]


def rows_from_seed(seed: int, count: int) -> list[Row]:
    """``count`` consistent (open, high, low, close) rows around 100 in cents, spread out of one
    drawn seed by a 64-bit linear congruential sequence (one draw instead of four per bar keeps
    the file inside its time budget; the seed is printed on failure)."""
    state = seed
    rows: list[Row] = []

    def next_value(low: int, high: int) -> int:
        nonlocal state
        state = (state * LCG_MULTIPLIER + LCG_INCREMENT) % 2**64
        return low + (state >> 33) % (high - low + 1)

    cents = Decimal(100)
    for _ in range(count):
        open_, close = next_value(9_000, 11_000), next_value(9_000, 11_000)
        high = max(open_, close) + next_value(0, 150)
        low = max(1, min(open_, close) - next_value(0, 150))
        rows.append((open_ / cents, high / cents, low / cents, close / cents))
    return rows


def bar_rows(count: int) -> st.SearchStrategy[list[Row]]:
    return SEEDS.map(lambda seed: rows_from_seed(seed, count))


def minute_bars(rows: list[Row], start_ms: int) -> list[Candle]:
    return [candle(start_ms + index * MINUTE_MS, row) for index, row in enumerate(rows)]


@st.composite
def labelled(draw: st.DrawFn) -> tuple[DirectionTarget, list[Candle], int]:
    """A target received in the first three minutes, bars from T0 covering its window, and the
    number of bars after the window."""
    receipt = T0 + draw(st.integers(min_value=0, max_value=3 * MINUTE_MS))
    theta = Decimal(draw(st.integers(min_value=1, max_value=50_000_000))) / 10**9
    target = DirectionTarget(
        as_of_ms=T0, receipt_ms=receipt, recorded_ms=receipt, horizon_s=HORIZON_S, theta=theta
    )
    first = (reference_open_ms(receipt) - T0) // MINUTE_MS
    after = draw(st.integers(min_value=0, max_value=3))
    rows = draw(bar_rows(first + WINDOW_BARS + after))
    return target, minute_bars(rows, T0), after


def ready_of(target: DirectionTarget) -> int:
    return reference_open_ms(target.receipt_ms) + HORIZON_S * 1_000 + EMBARGO_MS


# --- P-LA1 ----------------------------------------------------------------------------------------


@given(labelled(), bar_rows(4))
def test_pla1_bars_after_the_horizon_end_change_nothing(
    case: tuple[DirectionTarget, list[Candle], int], replacement: list[Row]
) -> None:
    target, bars, after = case
    now = ready_of(target) + HOUR_MS
    label = direction_label(target, bars, now)
    assert label.status is LabelStatus.RESOLVED
    kept = bars[: len(bars) - after]
    end = kept[-1].open_time_ms + MINUTE_MS
    future = minute_bars(replacement, end)
    assert direction_label(target, kept, now) == label
    assert direction_label(target, kept + future, now) == label


BASE_CLOSES: Final = [
    Decimal(1000 + (index * 37) % 61 - (index * 11) % 23) for index in range(MIN_TARGET_BARS + 8)
]
END_MS: Final = T0 + 300 * HOUR_MS
BASE_HOURS: Final = hours(BASE_CLOSES, end_ms=END_MS)
BASE_TARGETS: Final = frozen_targets_of(BASE_HOURS, END_MS)


@given(bar_rows(3), st.integers(min_value=0, max_value=HOUR_MS - 1), st.booleans())
def test_pla1_bars_not_closed_at_as_of_never_change_the_targets(
    rows: list[Row], into_hour: int, flagged_closed: bool
) -> None:
    assert BASE_TARGETS is not None
    later = [
        candle(END_MS + index * HOUR_MS, row, timeframe=Timeframe.H1, closed=flagged_closed)
        for index, row in enumerate(rows)
    ]
    assert frozen_targets_of(BASE_HOURS + later, END_MS + into_hour) == BASE_TARGETS


# --- P-LA2 and P-LA3 --------------------------------------------------------------------------


@given(labelled())
def test_pla2_the_reference_is_the_first_minute_at_or_after_receipt(
    case: tuple[DirectionTarget, list[Candle], int],
) -> None:
    target, bars, _after = case
    ref_open = reference_open_ms(target.receipt_ms)
    assert 0 <= ref_open - target.receipt_ms < MINUTE_MS
    assert ref_open % MINUTE_MS == 0
    label = direction_label(target, bars, ready_of(target))
    reference_bar = next(bar for bar in bars if bar.open_time_ms == ref_open)
    end_bar = next(bar for bar in bars if bar.open_time_ms == label.end_ms - MINUTE_MS)
    assert label.p_ref == reference_bar.open
    assert label.p_end == end_bar.close


@given(labelled(), st.integers(min_value=1, max_value=10 * HOUR_MS))
def test_pla3_pending_until_the_embargo_ends_then_never_changed(
    case: tuple[DirectionTarget, list[Candle], int], delta: int
) -> None:
    target, bars, _after = case
    ready = ready_of(target)
    assert direction_label(target, bars, ready - delta).status is LabelStatus.PENDING
    resolved = direction_label(target, bars, ready)
    assert resolved.status is LabelStatus.RESOLVED
    assert direction_label(target, bars, ready + delta) == resolved


# --- P-LA4 and P-LA5 --------------------------------------------------------------------------


@given(labelled(), st.data())
def test_pla4_a_missing_window_bar_is_never_a_class(
    case: tuple[DirectionTarget, list[Candle], int], data: st.DataObject
) -> None:
    target, bars, after = case
    first = (reference_open_ms(target.receipt_ms) - T0) // MINUTE_MS
    missing = data.draw(st.integers(min_value=first, max_value=first + WINDOW_BARS - 1))
    holed = bars[:missing] + bars[missing + 1 :]
    label = direction_label(target, holed, ready_of(target))
    assert label.outcome is None
    assert label.log_return is None
    if missing < len(bars) - 1:
        assert (label.status, label.void_reason) == (LabelStatus.VOID, VoidReason.GAP)
    else:
        assert after == 0
        assert label.status is LabelStatus.PENDING


@given(
    labelled(),
    st.integers(min_value=1, max_value=10 * HOUR_MS),
    st.integers(min_value=0, max_value=2 * HOUR_MS),
)
def test_pla5_a_late_record_is_excluded_whatever_the_bars(
    case: tuple[DirectionTarget, list[Candle], int], late_by: int, when: int
) -> None:
    target, bars, _after = case
    late = DirectionTarget(
        as_of_ms=target.as_of_ms,
        receipt_ms=target.receipt_ms,
        recorded_ms=target.as_of_ms + LAG_MS + late_by,
        horizon_s=target.horizon_s,
        theta=target.theta,
    )
    label = direction_label(late, bars, ready_of(target) - HOUR_MS + when)
    assert label.status is LabelStatus.EXCLUDED_LATE
    assert label.outcome is None


# --- P-LA6 ----------------------------------------------------------------------------------------


@given(
    st.integers(min_value=1, max_value=10**8),
    st.integers(min_value=1, max_value=10**8),
    st.integers(min_value=1, max_value=10**8),
)
@example(10_000, 10_101, 9_950_331)
@example(10_000, 10_050, 9_950_331)
@example(10_101, 10_000, 9_950_331)
def test_pla6_the_class_agrees_with_an_exact_bracket(ref: int, end: int, theta_units: int) -> None:
    theta = F(theta_units, 10**9)
    ratio = F(end, ref)
    lower, upper = 1 - 1 / ratio, ratio - 1
    half = GRID / 2
    if lower >= theta:
        expected = OutcomeClass.UP
    elif upper <= -theta:
        expected = OutcomeClass.DOWN
    else:
        assume(upper < theta - half and lower > -theta + half)
        expected = OutcomeClass.FLAT
    r = log_return(Decimal(end), Decimal(ref))
    assert outcome_class(r, Decimal(theta_units) / 10**9) is expected


# --- P-LA7 ----------------------------------------------------------------------------------------

HOLD_S: Final = 600
HOLD_BARS: Final = HOLD_S * 1_000 // MINUTE_MS


def oracle_walk(
    rows: list[Row], long: bool, stop: Fraction, target: Fraction
) -> tuple[BarrierOutcome, int | None, Fraction | None]:
    """(outcome, index of the deciding bar, r multiple) of a MARKET plan entered at bar 0."""
    fill = F(rows[0][0])
    low, high = (stop, target) if long else (target, stop)
    if not low < fill < high:
        return BarrierOutcome.NOT_FILLED, None, None
    risk = abs(fill - stop)
    for index, (_open, bar_high, bar_low, _close) in enumerate(rows[:HOLD_BARS]):
        stop_hit = F(bar_low) <= stop if long else F(bar_high) >= stop
        target_hit = F(bar_high) >= target if long else F(bar_low) <= target
        if stop_hit:
            return (
                (BarrierOutcome.AMBIGUOUS if target_hit else BarrierOutcome.STOP_FIRST),
                index,
                F(-1),
            )
        if target_hit:
            return BarrierOutcome.TP_FIRST, index, abs(target - fill) / risk
    last = F(rows[HOLD_BARS - 1][3])
    return BarrierOutcome.TIMEOUT, HOLD_BARS - 1, ((last - fill) if long else (fill - last)) / risk


@given(
    bar_rows(HOLD_BARS + 2),
    bar_rows(2),
    st.booleans(),
    st.integers(min_value=1, max_value=300),
    st.integers(min_value=1, max_value=300),
)
def test_pla7_barriers_agree_with_a_brute_force_walk(
    rows: list[Row],
    replacement: list[Row],
    long: bool,
    stop_cents: int,
    target_cents: int,
) -> None:
    stop = F(100) - F(stop_cents, 100) if long else F(100) + F(stop_cents, 100)
    target = F(100) + F(target_cents, 100) if long else F(100) - F(target_cents, 100)
    plan = BarrierPlan(
        side=PlanSide.LONG if long else PlanSide.SHORT,
        entry_kind=EntryKind.MARKET,
        entry=Decimal(100),
        stop=Decimal(stop.numerator) / stop.denominator,
        take_profit=Decimal(target.numerator) / target.denominator,
        max_hold_s=HOLD_S,
        fill_window_s=0,
    )
    barrier = BarrierTarget(plan=plan, as_of_ms=T0, receipt_ms=T0, recorded_ms=T0)
    now = T0 + HOLD_S * 1_000 + EMBARGO_MS
    label = barrier_label(barrier, minute_bars(rows, T0), now)
    outcome, index, r_multiple = oracle_walk(rows, long, stop, target)
    assert label.status is LabelStatus.RESOLVED
    assert label.outcome is outcome
    if outcome is BarrierOutcome.AMBIGUOUS:
        assert label.scored_as is BarrierOutcome.STOP_FIRST
        assert label.ambiguous
    if r_multiple is not None:
        assert label.r_multiple is not None
        assert abs(F(label.r_multiple) - r_multiple) <= GRID / 2
    if index is not None:
        changed = rows[: index + 1] + replacement
        assert barrier_label(barrier, minute_bars(changed, T0), now) == label


# --- scores ---------------------------------------------------------------------------------------

PERCENTS: Final = st.integers(min_value=0, max_value=100)


@st.composite
def triplets(draw: st.DrawFn) -> Probs:
    up = draw(PERCENTS)
    flat = draw(st.integers(min_value=0, max_value=100 - up))
    return F(up, 100), F(flat, 100), F(100 - up - flat, 100)


@given(triplets(), st.sampled_from(CLASSES))
@example((F(1), F(0), F(0)), OutcomeClass.UP)
@example((F(1), F(0), F(0)), OutcomeClass.DOWN)
def test_brier_is_the_exact_sum_of_squares(probs: Probs, outcome: OutcomeClass) -> None:
    observed = [F(1) if klass is outcome else F(0) for klass in CLASSES]
    oracle = sum(((p - o) * (p - o) for p, o in zip(probs, observed, strict=True)), F(0))
    score = brier3(probs, outcome)
    assert score == oracle
    assert 0 <= score <= 2


ROW: Final = st.tuples(
    triplets(), st.sampled_from(CLASSES), st.sampled_from(("BTCUSDT", "ETHUSDT")), st.booleans()
)


@given(st.lists(ROW, min_size=1, max_size=8))
def test_a_snapshot_is_the_same_bytes_in_any_order(
    rows: list[tuple[Probs, OutcomeClass, str, bool]],
) -> None:
    observations = [
        observation(
            T0 + index * 900_000,
            outcome,
            None if abstains else probs,
            symbol=symbol,
            kind=ScoreKind.ABSTAIN if abstains else ScoreKind.FORECAST,
        )
        for index, (probs, outcome, symbol, abstains) in enumerate(rows)
    ]
    as_of = T0 + 20 * HOUR_MS
    first = cell_score(cell(), observations, as_of_ms=as_of, cadence_s=900)
    second = cell_score(cell(), observations[::-1], as_of_ms=as_of, cadence_s=900)
    assert first.canonical() == second.canonical()
    if all(abstains for *_, abstains in rows):
        assert first.skill_all.mean == 0
        assert first.mean_brier == first.mean_brier_clim


@given(st.lists(st.tuples(triplets(), st.sampled_from(CLASSES)), min_size=1, max_size=15))
def test_the_murphy_decomposition_adds_up_exactly(rows: list[tuple[Probs, OutcomeClass]]) -> None:
    murphy = murphy_decomposition(rows)
    assert murphy is not None
    mean = sum((brier3(p, o) for p, o in rows), F(0)) / len(rows)
    assert murphy.reliability - murphy.resolution + murphy.uncertainty == mean
    assert murphy.reliability >= 0
    assert murphy.resolution >= 0


# --- weights --------------------------------------------------------------------------------------

PROVIDERS: Final = (
    ProviderId.AGY_CLI,
    ProviderId.CLAUDE_CLI,
    ProviderId.CODEX_CLI,
    ProviderId.GROK_CLI,
    ProviderId.OLLAMA,
)
CAP: Final = Decimal("0.15")
STEP: Final = Decimal("0.1")


@st.composite
def pools(draw: st.DrawFn, providers: tuple[ProviderId, ...]) -> list[BrainSkill]:
    return [
        brain(
            provider,
            str(Decimal(draw(st.integers(min_value=-1_000, max_value=1_000))) / 10_000),
            str(draw(st.integers(min_value=0, max_value=600))),
            sd=str(Decimal(draw(st.integers(min_value=0, max_value=3_000))) / 10_000),
        )
        for provider in providers
    ]


def is_free(snapshot: WeightSnapshot) -> bool:
    return any(not m.excluded and m.provider is not ProviderId.OLLAMA for m in snapshot.members)


@given(st.data())
def test_weights_are_shares_that_keep_every_cap(data: st.DataObject) -> None:
    chosen = tuple(
        data.draw(st.lists(st.sampled_from(PROVIDERS), min_size=1, max_size=4, unique=True))
    )
    before = weight_snapshot(
        data.draw(pools(chosen)), previous=None, w_clim=Decimal("0.25"), as_of_ms=T0
    )
    after = weight_snapshot(
        data.draw(pools(chosen)), previous=before, w_clim=Decimal("0.25"), as_of_ms=T0
    )
    for snapshot in (before, after):
        total = sum(m.weight for m in snapshot.members)
        assert all(m.weight >= 0 for m in snapshot.members)
        assert total <= 1
        if is_free(snapshot) and all(not m.excluded for m in snapshot.members):
            assert total == 1
        for member in snapshot.members:
            if member.provider is ProviderId.OLLAMA and member.local_capped:
                assert member.weight <= CAP
    targets_total = sum(m.target for m in after.members)
    # The hard local cap wins over the step cap: a local model that was free yesterday and is
    # capped today drops to the cap at once (test_weights pins that case).
    cap_kept = all(before.weight_of(m.provider) <= CAP for m in after.members if m.local_capped)
    if targets_total == 1 and sum(m.weight for m in before.members) == 1 and cap_kept:
        moves = [abs(m.weight - before.weight_of(m.provider)) for m in after.members]
        assert max(moves) <= STEP


@given(st.lists(st.sampled_from(PROVIDERS[:4]), min_size=1, max_size=4, unique=True), st.data())
def test_below_the_floor_every_weight_is_equal(
    chosen: list[ProviderId], data: st.DataObject
) -> None:
    skills = [
        brain(
            provider,
            str(Decimal(data.draw(st.integers(-1_000, 1_000))) / 10_000),
            str(data.draw(st.integers(0, 149))),
        )
        for provider in chosen
    ]
    snapshot = weight_snapshot(skills, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    share = F(1, len(chosen))
    assert all(abs(F(m.weight) - share) <= GRID for m in snapshot.members)
    assert sum(m.weight for m in snapshot.members) == 1
