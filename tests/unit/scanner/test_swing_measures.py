"""WYK-F01 per-swing measures over the zigzag pivots (OP7-C knowledge part 4).

The hand goldens build the pivots of one run directly (every pivot confirmed one bar after its own
bar, the ATR 10 unless stated) and pin Len, Dur, Spd, L, D, the pull-back P_{i-1}, G, S, SOT and the
WYK-F01 label of every swing: S at +4, -4, a mixed +1, every term at +1, -1 and 0 (a staircase where
all four tie); SOT True, False on its first step only and None before three thrusts; the label at
UP, DOWN and SIDEWAYS (a higher high with a lower low, equal highs or lows, a lower high with a
higher low) and beside the B4-R05 state it is not; the ATR of the swing start; the half-even 1E-9
rounding; the mirror of a down swing. One golden runs the engine over the GOLDEN bars of
``test_swing_pivots``; a gap between two copies of them pins the continuity reset. The product is
compared with the independent Fraction reference (``oracles.swing_reference.reference_measures``)
on generated series, and passes the WYK-F01 truncation invariance (the card's own Test) and a
leakage canary that appends or perturbs the bars after a cut.

Mutations, not run here (Linux only); each names the node ids that fail for that exact text
(prefix ``tests/unit/scanner/test_swing_measures.py``):
  * M1 the ATR at the confirmation instead of the swing start: in ``_swing``,
    ``Fraction(origin.atr)`` -> ``Fraction(pivot.atr)``:
    ``::test_len_and_speed_use_the_atr_of_the_swing_start`` and
    ``::test_len_and_speed_round_half_even_to_nine_places`` (its second swing).
  * M2 an S tie counted as +1: in ``_order``, ``if left > right:`` -> ``if left >= right:``:
    ``::test_strength_golden_every_edge`` (S -3 -> -2 and +1 -> +2) and
    ``::test_a_regular_staircase_ties_every_term`` (S 0 -> +4).
  * M3 the depth term read after the confirmation (look-ahead): ``_strength`` compares
    ``P_i = sig (X_s - X_{s+1})`` (``_rise(run, end, 0, -1)``, the next pivot) with ``P_{i-1}``
    instead of ``P_{i-1}`` with ``P_{i-2}``: ``::test_strength_golden_every_edge`` (S +4 -> +2 at
    s 5), ``::test_truncation_invariance[zigzag-BASE-EXTREME]`` and ``[zigzag-MINOR-CLOSE]`` and
    ``::test_leakage_canary_future_bars_change_no_measure_up_to_the_cut[zigzag-BASE-EXTREME]`` and
    ``[zigzag-MINOR-CLOSE]`` (by an assertion, or by an IndexError where ``X_{s+1}`` is not in
    the run yet).
  * M4 SOT over two impulses: in ``_shortening``,
    ``current.thrust < previous.thrust < earlier.thrust`` -> ``current.thrust < previous.thrust``:
    ``::test_strength_golden_every_edge`` (s 7) and
    ``::test_shortening_of_thrust_needs_three_falling_thrusts`` (s 10 and 11).
  * M5 SIDEWAYS read as the previous label: in ``_label``, ``return SwingTrend.SIDEWAYS`` ->
    ``return _label(run, end - 1)``: ``::test_trend_label_golden`` (s 4 UP, s 6 DOWN) and
    ``::test_engine_golden_measures_and_the_label_beside_b4_r05`` (s 3 None).
  * M6 ``alignment`` accepting mixed confirm prices: see ``test_swing_pivots`` (its module text).
  * M7 no continuity reset (``_runs`` returning ``[tuple(rows)]``):
    ``::test_a_continuity_reset_restarts_the_history`` (7 measures instead of 6).
  * M8 no mirror (``_toward`` returning ``step``):
    ``::test_a_down_swing_is_the_mirror_of_an_up_swing`` for every id, and every hand golden with
    a down swing.

Round 5 (r4b review MINOR 1, the ATR exponent reach of ``SwingPivot``), not run here either:
  * M9 the zigzag ATR floor at -70 (``_ZIGZAG_ATR_FLOOR = -(DECIMAL_MAX_EXPONENT +
    DECIMAL_MAX_DIGITS)``): ``::test_a_swing_from_an_origin_atr_at_its_floor_has_an_exact_len``
    (its origin pivot, ATR 1E-71, is refused where it is built).
  * M10 the 1E-9 scaling of ``_nine_places`` in the ambient context (``.scaleb(-MEASURE_PLACES)``
    without ``_EXACT``: 28 digits): the same test (its 112-digit Len is rounded).
  * The ATR exponent bound removed: see ``test_swing_pivots`` (its module text).
"""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.scanner.oracles.swing_reference import (
    RefMeasure,
    reference_measures,
    reference_swings,
)
from tests.unit.scanner.support import candle
from tests.unit.scanner.test_swing_pivots import (
    CLOSE_BASE,
    GOLDEN,
    H1,
    HOUR_MS,
    MINOR_CLOSE,
    SYMBOL,
    _at,
    _bars,
    _draws,
    _futures,
    _ref,
    _spec_id,
)
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.swing_pivots import (
    DEFAULT_FRACTAL,
    DEFAULT_ZIGZAG,
    FORMULA_TAG,
    MEASURE_PLACES,
    MEASURE_TAG,
    ConfirmPrice,
    PivotMode,
    PivotType,
    SwingDegree,
    SwingMeasure,
    SwingPivot,
    SwingSpec,
    SwingTrend,
    TrendState,
    swing_measures,
    swing_pivots,
    trend_state,
)

LOW: Final = PivotType.LOW
HIGH: Final = PivotType.HIGH
UP: Final = SwingTrend.UP
DOWN: Final = SwingTrend.DOWN
SIDEWAYS: Final = SwingTrend.SIDEWAYS

PivotRow = tuple[PivotType, str, int]
"""(type, price, pivot bar) of a hand-built pivot."""
Expected = tuple[
    str,
    int,
    str,
    str,
    str | None,
    str | None,
    str | None,
    int | None,
    bool | None,
    SwingTrend | None,
]
"""(Len, Dur, Spd, L, D, P_{i-1}, G, S, SOT, label) of one swing, the numbers as texts."""


def _line(rows: Sequence[PivotRow], *, run: int = 0, atrs: Sequence[str] = ()) -> list[SwingPivot]:
    """DEFAULT_ZIGZAG pivots of one run opening at bar ``run``, each confirmed one bar after its
    own bar, with the ATR ``atrs[s]`` (10 when ``atrs`` is empty)."""
    return [
        SwingPivot(
            pivot_type=kind,
            price=Decimal(price),
            pivot_open_ms=_at(bar),
            confirm_open_ms=_at(bar + 1),
            spec=DEFAULT_ZIGZAG,
            atr=Decimal(atrs[index] if atrs else "10"),
            prominence=None,
            symbol=SYMBOL,
            timeframe=H1,
            kind=CandleKind.TRADE,
            run_open_ms=_at(run),
        )
        for index, (kind, price, bar) in enumerate(rows)
    ]


def _decimal(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


def _values(row: Expected) -> tuple[object, ...]:
    length, duration, speed, projection, thrust, pullback, step, strength, sot, trend = row
    return (
        Decimal(length),
        duration,
        Decimal(speed),
        Decimal(projection),
        _decimal(thrust),
        _decimal(pullback),
        _decimal(step),
        strength,
        sot,
        trend,
    )


def _expected(rows: Sequence[Expected]) -> list[tuple[object, ...]]:
    return [_values(row) for row in rows]


def _observed(measures: Sequence[SwingMeasure]) -> list[tuple[object, ...]]:
    return [
        (
            measure.length,
            measure.duration,
            measure.speed,
            measure.projection,
            measure.thrust,
            measure.pullback,
            measure.origin_step,
            measure.strength,
            measure.sot,
            measure.trend,
        )
        for measure in measures
    ]


# --- the constants -------------------------------------------------------------------------------


def test_the_measure_constants_and_tags() -> None:
    assert MEASURE_PLACES == 9
    assert MEASURE_TAG == "swing_measures.1"
    assert FORMULA_TAG == "swing_pivots.1"
    assert [label.value for label in SwingTrend] == ["UP", "DOWN", "SIDEWAYS"]
    assert {label.value for label in SwingTrend} != {state.value for state in TrendState}


# --- hand goldens --------------------------------------------------------------------------------


def test_engine_golden_measures_and_the_label_beside_b4_r05() -> None:
    """The four GOLDEN pivots (LOW 90 at 2, HIGH 130 at 17, LOW 88 at 23, HIGH 138 at 29, ATR 10)
    make three swings: 40 over 15 bars, 42 over 6 and 50 over 6. The last one has a higher high
    and a lower low: the WYK-F01 label is SIDEWAYS where the B4-R05 state is MIXED."""
    pivots = swing_pivots(_bars(GOLDEN), DEFAULT_ZIGZAG)
    assert len(pivots) == 4
    measures = swing_measures(pivots, DEFAULT_ZIGZAG)
    assert _observed(measures) == _expected(
        [
            ("4", 15, "0.266666667", "40", None, None, None, None, None, None),
            ("4.2", 6, "0.7", "42", "2", "40", None, None, None, None),
            ("5", 6, "0.833333333", "50", "8", "42", "-2", None, None, SIDEWAYS),
        ]
    )
    for index, measure in enumerate(measures):
        assert measure.origin == pivots[index]
        assert measure.pivot == pivots[index + 1]
        assert not measure.readable_at(measure.pivot.confirm_open_ms - HOUR_MS)
        assert measure.readable_at(measure.pivot.confirm_open_ms)
    assert trend_state(pivots, DEFAULT_ZIGZAG, as_of_open_ms=_at(31)).state is TrendState.MIXED


STRONG_WEAK: Final[tuple[PivotRow, ...]] = (
    (LOW, "100", 1),
    (HIGH, "120", 3),
    (LOW, "110", 5),
    (HIGH, "130", 8),
    (LOW, "125", 10),
    (HIGH, "160", 12),
    (LOW, "140", 15),
    (HIGH, "165", 20),
)
"""An uptrend whose fifth swing is strong in every term and whose seventh is weak in every term."""


def test_strength_golden_every_edge() -> None:
    """S term by term (L, D, Spd, the depth): s 4 against s 2: 5 < 10, -15 < -10, 1/4 < 1/2 and
    the depths 20 = 20, so -1 -1 -1 0 = -3; s 5 against s 3: 35 > 20, 30 > 10, 7/4 > 2/3 and the
    depths 5 < 10, so +4; s 6 against s 4: 20 > 5, -15 = -15, 2/3 > 1/4 and the depths 35 > 20,
    so +1 0 +1 -1 = +1; s 7 against s 5: 25 < 35, 5 < 30, 1/2 < 7/4 and the depths 20 > 5, so -4.
    SOT at s 6 (-15 < -15 is false) and s 7 (5 < 30 but 30 < 10 is false) is False."""
    measures = swing_measures(_line(STRONG_WEAK), DEFAULT_ZIGZAG)
    assert _observed(measures) == _expected(
        [
            ("2", 2, "1", "20", None, None, None, None, None, None),
            ("1", 2, "0.5", "10", "-10", "20", None, None, None, None),
            ("2", 3, "0.666666667", "20", "10", "10", "10", None, None, UP),
            ("0.5", 2, "0.25", "5", "-15", "20", "-10", -3, None, UP),
            ("3.5", 2, "1.75", "35", "30", "5", "15", 4, None, UP),
            ("2", 3, "0.666666667", "20", "-15", "35", "-30", 1, False, UP),
            ("2.5", 5, "0.5", "25", "5", "20", "15", -4, False, UP),
        ]
    )


STAIRS: Final[tuple[PivotRow, ...]] = (
    (LOW, "90", 1),
    (HIGH, "110", 3),
    (LOW, "100", 5),
    (HIGH, "120", 7),
    (LOW, "110", 9),
    (HIGH, "130", 11),
    (LOW, "120", 13),
    (HIGH, "140", 15),
)
"""A regular staircase: every up swing 20 and every down swing 10 over 2 bars."""


def test_a_regular_staircase_ties_every_term() -> None:
    """Every term of S ties from s 4 on, so S is 0 (never +4); D never falls, so SOT is False."""
    measures = swing_measures(_line(STAIRS), DEFAULT_ZIGZAG)
    up_swing: Expected = ("2", 2, "1", "20", "10", "10", "10", 0, False, UP)
    down_swing: Expected = ("1", 2, "0.5", "10", "-10", "20", "-10", 0, False, UP)
    assert _observed(measures) == _expected(
        [
            ("2", 2, "1", "20", None, None, None, None, None, None),
            ("1", 2, "0.5", "10", "-10", "20", None, None, None, None),
            ("2", 2, "1", "20", "10", "10", "10", None, None, UP),
            (*down_swing[:8], None, UP),
            (*up_swing[:8], None, UP),
            down_swing,
            up_swing,
        ]
    )


THRUST: Final[tuple[PivotRow, ...]] = (
    (LOW, "100", 1),
    (HIGH, "130", 2),
    (LOW, "120", 3),
    (HIGH, "160", 4),
    (LOW, "150", 5),
    (HIGH, "180", 6),
    (LOW, "170", 7),
    (HIGH, "190", 8),
    (LOW, "180", 9),
    (HIGH, "215", 10),
    (LOW, "205", 11),
    (HIGH, "235", 12),
)
"""Up-swing thrusts 30, 20, 10, 25, 20 and down-swing thrusts -20, -30, -20, -10, -25."""


def test_shortening_of_thrust_needs_three_falling_thrusts() -> None:
    """SOT: None before three same-direction thrusts (to s 5: the first up swing has no D); True
    at s 7 (10 < 20 < 30); False at s 6, 8 and 9; False at s 10 (-25 < -10 but -10 < -20 is
    false) and s 11 (20 < 25 but 25 < 10 is false), where two falling thrusts are not enough."""
    measures = swing_measures(_line(THRUST), DEFAULT_ZIGZAG)
    assert [measure.thrust for measure in measures] == [
        None,
        Decimal(-20),
        Decimal(30),
        Decimal(-30),
        Decimal(20),
        Decimal(-20),
        Decimal(10),
        Decimal(-10),
        Decimal(25),
        Decimal(-25),
        Decimal(20),
    ]
    assert [measure.sot for measure in measures] == [
        None,
        None,
        None,
        None,
        None,
        False,
        True,
        False,
        False,
        False,
        False,
    ]


LABELS: Final[tuple[PivotRow, ...]] = (
    (LOW, "100", 1),
    (HIGH, "120", 2),
    (LOW, "105", 3),
    (HIGH, "125", 4),
    (LOW, "95", 5),
    (HIGH, "115", 6),
    (LOW, "95", 7),
    (HIGH, "115", 8),
    (LOW, "90", 9),
    (HIGH, "112", 10),
    (LOW, "93", 11),
)
"""Higher highs and lows, then a lower low, lower highs, equal lows, equal highs, a lower high
with a higher low."""
NEAR: Final[tuple[PivotRow, ...]] = (
    (LOW, "100", 1),
    (HIGH, "120", 2),
    (LOW, "101", 3),
    (HIGH, "121", 4),
)
"""Highs and lows each one higher: within the B4-R05 tol of 2.5."""


def test_trend_label_golden() -> None:
    """The label from the last two highs and lows, no tolerance: SIDEWAYS is computed afresh at
    every confirmation (s 4 after UP, s 6 after DOWN), and an equal high or low is SIDEWAYS. A
    step of one is UP for WYK-F01 and RANGE for B4-R05."""
    labels = [measure.trend for measure in swing_measures(_line(LABELS), DEFAULT_ZIGZAG)]
    assert labels == [None, None, UP, SIDEWAYS, DOWN, SIDEWAYS, SIDEWAYS, SIDEWAYS, DOWN, SIDEWAYS]
    near = _line(NEAR)
    assert [measure.trend for measure in swing_measures(near, DEFAULT_ZIGZAG)] == [None, None, UP]
    reading = trend_state(near, DEFAULT_ZIGZAG, as_of_open_ms=_at(5))
    assert reading.state is TrendState.RANGE


ATR_START: Final[tuple[PivotRow, ...]] = ((LOW, "100", 1), (HIGH, "130", 4), (LOW, "112", 6))


def test_len_and_speed_use_the_atr_of_the_swing_start() -> None:
    """Len = |move| / the ATR published with the origin: 30 / 8 and 18 / 12, not 30 / 12 and
    18 / 15 (the ATRs at the end pivots' confirmations)."""
    pivots = _line(ATR_START, atrs=("8", "12", "15"))
    measures = swing_measures(pivots, DEFAULT_ZIGZAG)
    assert [(m.length, m.duration, m.speed) for m in measures] == [
        (Decimal("3.75"), 3, Decimal("1.25")),
        (Decimal("1.5"), 2, Decimal("0.75")),
    ]
    assert [m.origin.atr for m in measures] == [Decimal(8), Decimal(12)]


def test_len_and_speed_round_half_even_to_nine_places() -> None:
    """1 / 2E9 = 0.5E-9 rounds to 0 and 3 / 2E9 = 1.5E-9 to 2E-9 (half to even, both ways)."""
    rows: tuple[PivotRow, ...] = ((LOW, "100", 1), (HIGH, "101", 2), (LOW, "98", 3))
    measures = swing_measures(_line(rows, atrs=("2000000000", "2000000000", "10")), DEFAULT_ZIGZAG)
    assert [(m.length, m.speed) for m in measures] == [
        (Decimal(0), Decimal(0)),
        (Decimal("2E-9"), Decimal("2E-9")),
    ]
    assert [m.length.as_tuple().exponent for m in measures] == [-9, -9]


def test_a_swing_from_an_origin_atr_at_its_floor_has_an_exact_len() -> None:
    """r4b review MINOR 1 (round 5): the largest swing over the least origin ATR that a
    ``SwingPivot`` accepts completes exactly. The PREMIUM prices -B and +B (B = 1E+31 - 1E-9, 40
    digits at the adjusted exponent 30) are 2B apart over the origin ATR 1E-71 (the zigzag floor,
    the adjusted exponent -71) and one bar: Len = Spd = 2B x 1E+71, whose 1E-9 integer
    (2E+40 - 2) x 1E+71 has 112 digits, inside the 200 of ``_EXACT``. Mutants: M9 and M10."""
    big = "9" * 31 + "." + "9" * 9
    low, high = _line(((LOW, "1", 1), (HIGH, big, 2)), atrs=("1E-71", "10"))
    pivots = [
        replace(low, kind=CandleKind.PREMIUM, price=Decimal("-" + big)),
        replace(high, kind=CandleKind.PREMIUM),
    ]
    (measure,) = swing_measures(pivots, DEFAULT_ZIGZAG)
    exact = Decimal("1" + "9" * 39 + "8E+62")
    assert (measure.length, measure.duration, measure.speed) == (exact, 1, exact)
    digits = (1, *(9,) * 39, 8, *(0,) * 71)
    assert measure.length.as_tuple() == (0, digits, -9)
    assert measure.speed.as_tuple() == (0, digits, -9)
    assert measure.projection == Decimal("1" + "9" * 31 + "." + "9" * 8 + "8")
    assert measure.origin.atr.adjusted() == -71


def _mirrored(rows: Sequence[PivotRow]) -> list[PivotRow]:
    """Each price p read as 400 - p, each HIGH as a LOW and each LOW as a HIGH."""
    flip = {LOW: HIGH, HIGH: LOW}
    return [(flip[kind], str(400 - Decimal(price)), bar) for kind, price, bar in rows]


@pytest.mark.parametrize(
    "rows",
    [
        pytest.param(STRONG_WEAK, id="strong-weak"),
        pytest.param(STAIRS, id="stairs"),
        pytest.param(THRUST, id="thrust"),
        pytest.param(LABELS, id="labels"),
    ],
)
def test_a_down_swing_is_the_mirror_of_an_up_swing(rows: tuple[PivotRow, ...]) -> None:
    """The card's 'mirror for downtrends': the mirrored series has the same measures and S and
    SOT, with UP and DOWN exchanged in the label."""
    swap = {UP: DOWN, DOWN: UP, SIDEWAYS: SIDEWAYS, None: None}
    plain = swing_measures(_line(rows), DEFAULT_ZIGZAG)
    mirror = swing_measures(_line(_mirrored(rows)), DEFAULT_ZIGZAG)
    assert len(plain) == len(mirror) == len(rows) - 1
    assert [row[:-1] for row in _observed(mirror)] == [row[:-1] for row in _observed(plain)]
    assert [measure.trend for measure in mirror] == [swap[measure.trend] for measure in plain]
    assert {measure.pivot.pivot_type for measure in mirror} == {LOW, HIGH}


def test_a_continuity_reset_restarts_the_history() -> None:
    """GOLDEN, a gap at bar 32, GOLDEN again from bar 33: two runs of four pivots, so 3 + 3
    swings with the same values; no swing joins the runs and the second run's first label is
    None again."""
    first = _bars(GOLDEN)
    second = _bars(GOLDEN, start=33)
    pivots = swing_pivots([*first, *second], DEFAULT_ZIGZAG)
    assert [pivot.run_open_ms for pivot in pivots] == [_at(0)] * 4 + [_at(33)] * 4
    measures = swing_measures(pivots, DEFAULT_ZIGZAG)
    assert len(measures) == 6
    assert measures == (
        *swing_measures(pivots[:4], DEFAULT_ZIGZAG),
        *swing_measures(pivots[4:], DEFAULT_ZIGZAG),
    )
    assert _observed(measures[3:]) == _observed(measures[:3])
    assert measures[3].origin == pivots[4]
    assert all(m.origin.run_open_ms == m.pivot.run_open_ms for m in measures)
    assert measures[3].trend is None


def test_swing_measures_refuses_what_is_not_one_zigzag_series() -> None:
    rows = _line(STRONG_WEAK)
    later = _line(((LOW, "100", 31), (HIGH, "120", 33)), run=30)
    assert len(swing_measures(rows, DEFAULT_ZIGZAG)) == 7
    assert len(swing_measures([*rows, *later], DEFAULT_ZIGZAG)) == 8
    assert swing_measures([], DEFAULT_ZIGZAG) == ()
    assert swing_measures(rows[:1], DEFAULT_ZIGZAG) == ()
    late_confirm = replace(rows[2], confirm_open_ms=_at(30))
    two_highs = _line(((LOW, "100", 1), (HIGH, "120", 3), (HIGH, "125", 5)))
    with pytest.raises(ValueError, match=r"ZIGZAG_ATR"):
        swing_measures([], DEFAULT_FRACTAL)
    with pytest.raises(ValueError, match=r"of this spec"):
        swing_measures(rows, CLOSE_BASE)
    with pytest.raises(ValueError, match=r"one series"):
        swing_measures([*rows[:3], replace(rows[3], symbol="BTCUSDT"), *rows[4:]], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"one series"):
        swing_measures([*rows[:3], replace(rows[3], kind=CandleKind.MARK)], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"one series"):
        swing_measures([*rows[:3], replace(rows[3], timeframe=Timeframe.M1)], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"contiguous"):
        swing_measures([*rows[:2], *later, *rows[2:]], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"published order"):
        swing_measures([rows[0], rows[3], rows[2], rows[1]], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"published order"):
        swing_measures([rows[0], rows[1], late_confirm, rows[3]], DEFAULT_ZIGZAG)
    with pytest.raises(ValueError, match=r"alternate"):
        swing_measures(two_highs, DEFAULT_ZIGZAG)
    with pytest.raises(TypeError, match=r"SwingSpec"):
        swing_measures(rows, "BASE")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"SwingPivot"):
        swing_measures([*rows, "pivot"], DEFAULT_ZIGZAG)  # type: ignore[list-item]


# --- generated series: the reference, truncation invariance and the leakage canary ---------------


def _walk(seed: int, length: int, *, faults: bool) -> list[Candle]:
    """1h bars on a 0.5 grid, in half-units: legs of 6..12 bars alternating up and down (up
    first), each bar a step of 4..8 in the leg's direction from the previous close (the open) with
    wicks of 0..2. Every true range is 4..12, so the ATR is too; no leg pulls back more than 4
    (below every reach, at least 1.5 x 4), and BASE (reach at most 24) and MINOR (18) confirm each
    turn within the first 6 bars of the next leg: one pivot per leg turn once the opening has
    resolved (by the end of the second full leg after the ATR forms at bar 13), so a clean run of
    200 bars (at least 16 legs of at most 12 bars) holds more than the 7 pivots a SOT needs.
    With ``faults``, on average: gaps (2 in 300 bars), forming bars and MARK bars (1 in 300
    each)."""
    draws: Iterator[int] = _draws(seed + 100)
    level = 10_000
    sign = -1
    left = 0
    bars: list[Candle] = []
    for index in range(length):
        if left == 0:
            sign = -sign
            left = 6 + next(draws) % 7
        left -= 1
        open_ = level
        close = open_ + sign * (4 + next(draws) % 5)
        high = max(open_, close) + next(draws) % 3
        low = min(open_, close) - next(draws) % 3
        level = close
        fault = next(draws) % 300 if faults else 300
        if fault < 2:
            continue
        prices = tuple(str(Decimal(value) / 2) for value in (open_, high, low, close))
        bar = candle(SYMBOL, H1, _at(index), (prices[0], prices[1], prices[2], prices[3]))
        if fault < 3:
            bar = replace(bar, closed=False)
        elif fault < 4:
            bar = replace(bar, kind=CandleKind.MARK)
        bars.append(bar)
    return bars


def _fraction(value: Decimal | None) -> Fraction | None:
    return None if value is None else Fraction(value)


def _as_ref(measure: SwingMeasure) -> RefMeasure:
    return RefMeasure(
        kind=measure.pivot.pivot_type.value,
        pivot_open_ms=measure.pivot.pivot_open_ms,
        confirm_open_ms=measure.pivot.confirm_open_ms,
        origin_open_ms=measure.origin.pivot_open_ms,
        run_open_ms=measure.pivot.run_open_ms,
        length=Fraction(measure.length),
        duration=measure.duration,
        speed=Fraction(measure.speed),
        projection=Fraction(measure.projection),
        thrust=_fraction(measure.thrust),
        pullback=_fraction(measure.pullback),
        origin_step=_fraction(measure.origin_step),
        strength=measure.strength,
        sot=measure.sot,
        trend=None if measure.trend is None else measure.trend.value,
    )


ZIGZAGS: Final = tuple(
    SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=degree, confirm_price=price)
    for degree in SwingDegree
    for price in ConfirmPrice
)


@pytest.mark.parametrize("spec", ZIGZAGS, ids=_spec_id)
def test_product_equals_the_reference_on_generated_series(spec: SwingSpec) -> None:
    k = spec.k
    assert k is not None
    by_close = spec.confirm_price is ConfirmPrice.CLOSE
    for seed in range(4):
        bars = _walk(seed, 300, faults=seed % 2 == 1)
        pivots, _ = reference_swings(
            [_ref(bar) for bar in bars], k=Fraction(k), by_close=by_close, fractal_bars=None
        )
        expected = reference_measures(pivots, HOUR_MS)
        measures = swing_measures(swing_pivots(bars, spec), spec)
        assert [_as_ref(measure) for measure in measures] == expected, seed
        if seed % 2 == 0 and spec.degree in {SwingDegree.BASE, SwingDegree.MINOR}:
            assert any(measure.strength is not None for measure in measures), seed
            assert any(measure.sot is not None for measure in measures), seed
            assert any(measure.trend is not None for measure in measures), seed


@pytest.mark.parametrize("spec", [DEFAULT_ZIGZAG, MINOR_CLOSE], ids=_spec_id)
def test_truncation_invariance(spec: SwingSpec) -> None:
    """WYK-F01 Test: the measures confirmed by bar t are the same on bars[:t + 1] and on the
    whole series."""
    for seed in (0, 1):
        bars = _walk(seed, 200, faults=seed == 1)
        full = swing_measures(swing_pivots(bars, spec), spec)
        if seed == 0:
            assert any(measure.strength is not None for measure in full)
        for index, bar in enumerate(bars):
            head = swing_measures(swing_pivots(bars[: index + 1], spec), spec)
            assert head == tuple(m for m in full if m.readable_at(bar.open_time_ms)), (
                seed,
                index,
            )


def _shifted(bars: Sequence[Candle], by: Decimal) -> list[Candle]:
    return [
        replace(bar, open=bar.open + by, high=bar.high + by, low=bar.low + by, close=bar.close + by)
        for bar in bars
    ]


@pytest.mark.parametrize("spec", [DEFAULT_ZIGZAG, MINOR_CLOSE], ids=_spec_id)
def test_leakage_canary_future_bars_change_no_measure_up_to_the_cut(spec: SwingSpec) -> None:
    """Appended (a spike, a crash, a forming or a MARK bar, the true future) or perturbed (the
    true future lifted by 25) bars change no measure readable at the cut."""
    bars = _walk(2, 260, faults=False)
    for cut in (60, 120, 180, 240):
        moment = bars[cut].open_time_ms
        assert moment == _at(cut)
        past = swing_measures(swing_pivots(bars[: cut + 1], spec), spec)
        if cut == 240:
            assert any(measure.strength is not None for measure in past)
        futures = [*_futures(cut), bars[cut + 1 :], _shifted(bars[cut + 1 :], Decimal(25))]
        for future in futures:
            changed = swing_measures(swing_pivots([*bars[: cut + 1], *future], spec), spec)
            kept = tuple(measure for measure in changed if measure.readable_at(moment))
            assert kept == past, (cut, future[0])
