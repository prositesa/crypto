"""B4-R01 = WYK-F01 = B8-R01 swing pivots and the B4-R05 trend state (OP7-C knowledge part 2).

The hand goldens hold the ATR at exactly 10: every bar spans 10 and holds the previous close, so
every true range is 10 (the opening-tie goldens hold it at 15). They pin an up-down-up series with
its exact confirm bars, the threshold exactly at k x ATR on both sides, the close confirmation,
equal highs, an outside bar, the ATR of the confirm bar, the warm-up, the unpublished first-bar
candidate, the initial-direction tie rule (both opening candidates passing at one bar: the earlier
one first, the HIGH on one bar), the re-initialisation after a gap, a forming bar or a foreign
bar, and the fractal edges; then the trend state at its tol edges and the alignment, with its
refusal of readings of mixed confirm prices, and the validation of a ``SwingPivot`` built by hand
(a record no engine could publish is refused where it is built). The product is compared with the
independent reference (``oracles.swing_reference``) on generated series, its ATR with
``risk_stats.wilder_atr`` at every bar, and it passes the WYK-F01 truncation invariance and a
leakage canary. The WYK-F01 per-swing measures are in ``test_swing_measures``.

Mutations of round 4 (r3c re-review MINORs), not run here (Linux only):
  * ``alignment`` accepting mixed confirm prices (its ``len({...confirm_price...}) != 1`` check
    deleted): ``::test_alignment_refuses_readings_of_mixed_confirm_prices`` fails.
  * ``SwingPivot.__post_init__`` deleted (no validation):
    ``::test_a_swing_pivot_no_engine_could_publish_is_refused`` fails for every id.

Mutations of round 5 (r4b review MINOR 1, the ATR exponent reach), not run here (Linux only); the
prefix is ``tests/unit/scanner/test_swing_pivots.py``:
  * ATR exponent bound removed (in ``_atr_in_reach``, ``return floor <= atr.adjusted() <=
    _ATR_TOP`` -> ``return True``):
    ``::test_a_swing_pivot_no_engine_could_publish_is_refused[atr-exponent-tiny]``,
    ``[atr-exponent-huge]`` and ``[fractal-atr-below-the-reading]`` fail.
  * The zigzag floor at -70 (the review's suggestion, ``_ZIGZAG_ATR_FLOOR =
    -(DECIMAL_MAX_EXPONENT + DECIMAL_MAX_DIGITS)``):
    ``::test_an_engine_publishes_a_zigzag_atr_at_its_floor`` (the engine raises ValueError on its
    own pivot, ATR 6.63E-71) and
    ``::test_a_pivot_at_the_candle_bounds_is_accepted_and_read_exactly`` (1E-71 refused) fail,
    and so does
    ``test_swing_measures.py::test_a_swing_from_an_origin_atr_at_its_floor_has_an_exact_len``
    (its origin refused).
  * The zigzag floor for every spec (``floor = _ZIGZAG_ATR_FLOOR``):
    ``::test_a_pivot_at_the_candle_bounds_is_accepted_and_read_exactly`` fails (the fractal ATR
    9.99E-72 refused).
  * The top at 30 (``_ATR_TOP = DECIMAL_MAX_EXPONENT``):
    ``::test_a_pivot_at_the_candle_bounds_is_accepted_and_read_exactly`` fails (the 34-digit ATR
    at the adjusted exponent 31 refused).
  * The 34-digit check deleted (``and len(atr.as_tuple().digits) <= _ATR_RESULT.prec`` removed):
    ``::test_a_swing_pivot_no_engine_could_publish_is_refused[atr-35-digits]`` fails; its value
    sits at the adjusted exponent 24, inside the reach, so the exponent bound does not refuse it
    too (lesson 46).
"""

from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.scanner.oracles.scan_reference import RefBar
from tests.unit.scanner.oracles.swing_reference import RefPivot, reference_swings
from tests.unit.scanner.support import candle
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.risk_stats import ATR_PERIOD, BarClock, wilder_atr
from trader_domain.swing_pivots import (
    ATR_BARS,
    DEFAULT_FRACTAL,
    DEFAULT_ZIGZAG,
    FORMULA_TAG,
    FRACTAL_BARS,
    K_BASE,
    K_INTERMEDIATE,
    K_MAJOR,
    K_MINOR,
    LADDER,
    TREND_TOL_ATR,
    ConfirmPrice,
    PivotMode,
    PivotType,
    SwingDegree,
    SwingEngine,
    SwingPivot,
    SwingSpec,
    TrendReading,
    TrendState,
    _prominence,
    alignment,
    swing_pivots,
    trend_state,
)

H1: Final = Timeframe.H1
HOUR_MS: Final = H1.milliseconds
BASE_MS: Final = 497_778 * HOUR_MS
"""2026-10 hour boundary; any bucket boundary would do."""
SYMBOL: Final = "ALTUSDT"
CLOSE_BASE: Final = SwingSpec(
    mode=PivotMode.ZIGZAG_ATR, degree=SwingDegree.BASE, confirm_price=ConfirmPrice.CLOSE
)
MINOR: Final = SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=SwingDegree.MINOR)
MINOR_CLOSE: Final = SwingSpec(
    mode=PivotMode.ZIGZAG_ATR, degree=SwingDegree.MINOR, confirm_price=ConfirmPrice.CLOSE
)

Row = tuple[str, str, str, str]
"""(open, high, low, close)."""
WARM: Final[Row] = ("95", "100", "90", "95")
GOLDEN: Final[tuple[Row, ...]] = (
    ("97", "102", "92", "97"),
    ("97", "104", "94", "100"),
    ("100", "100", "90", "90"),
    ("90", "100", "90", "95"),
    *((WARM,) * 10),
    ("95", "105", "95", "105"),
    ("105", "115", "105", "115"),
    ("115", "125", "115", "125"),
    ("125", "130", "120", "122"),
    ("122", "127", "117", "117"),
    ("117", "121", "111", "112"),
    ("112", "114", "104", "105"),
    ("105", "108", "98", "99"),
    ("99", "101", "91", "92"),
    ("92", "98", "88", "97"),
    ("97", "105", "95", "104"),
    ("104", "112", "102", "111"),
    ("111", "121", "111", "120"),
    ("120", "130", "120", "129"),
    ("129", "136", "126", "135"),
    ("135", "138", "128", "129"),
    ("129", "131", "121", "122"),
    ("122", "125", "115", "116"),
)
"""Bars 0..31 with ATR 10 from bar 13 on (k 2.0: a reach of 20). Bar 2 holds the opening low 90
(bar 15's high 115 is 25 above it), bar 17 the high 130 (bar 20's low 104 is 26 below), bar 23
the low 88 (bar 25's high 112 is 24 above), bar 29 the high 138 (bar 31's low 115 is 23 below)."""


def _at(index: int) -> int:
    return BASE_MS + index * HOUR_MS


def _index(open_ms: int) -> int:
    return (open_ms - BASE_MS) // HOUR_MS


def _bars(rows: Sequence[Row], start: int = 0) -> list[Candle]:
    return [candle(SYMBOL, H1, _at(start + index), row) for index, row in enumerate(rows)]


def _wilder(bars: Sequence[Candle]) -> Decimal | None:
    clock = BarClock(bars[-1].open_time_ms + HOUR_MS, 0)
    return wilder_atr(bars, timeframe=H1, clock=clock).atr


def _turns(pivots: Sequence[SwingPivot]) -> list[tuple[str, int, int]]:
    return [
        (pivot.pivot_type.value, _index(pivot.pivot_open_ms), _index(pivot.confirm_open_ms))
        for pivot in pivots
    ]


def _confirmations(spec: SwingSpec, rows: Sequence[Row]) -> list[tuple[str, int, int]]:
    return _turns(swing_pivots(_bars(rows), spec))


def _rounded(value: Fraction) -> Fraction:
    return Fraction(round(value * 10**9), 10**9)


# --- the frozen defaults ------------------------------------------------------------------------


def test_the_frozen_defaults_and_the_degree_ladder() -> None:
    ladder = [K_BASE, K_MINOR, K_INTERMEDIATE, K_MAJOR]
    assert ladder == [Decimal(2), Decimal("1.5"), Decimal(3), Decimal(6)]
    assert [degree.k for degree in SwingDegree] == ladder
    assert LADDER == (SwingDegree.MINOR, SwingDegree.INTERMEDIATE, SwingDegree.MAJOR)
    assert FRACTAL_BARS == 3
    assert Decimal("0.25") == TREND_TOL_ATR
    assert ATR_BARS == ATR_PERIOD == 14
    assert DEFAULT_ZIGZAG.k == K_BASE
    assert DEFAULT_ZIGZAG.confirm_price is ConfirmPrice.EXTREME
    assert DEFAULT_FRACTAL.fractal_bars == FRACTAL_BARS
    assert DEFAULT_FRACTAL.k is None
    assert FORMULA_TAG == "swing_pivots.1"


@pytest.mark.parametrize(
    ("valid", "change"),
    [
        pytest.param(DEFAULT_ZIGZAG, {"degree": None}, id="zigzag-without-degree"),
        pytest.param(DEFAULT_ZIGZAG, {"fractal_bars": 3}, id="zigzag-with-n"),
        pytest.param(DEFAULT_ZIGZAG, {"degree": "BASE"}, id="zigzag-text-degree"),
        pytest.param(DEFAULT_ZIGZAG, {"confirm_price": "CLOSE"}, id="zigzag-text-confirm"),
        pytest.param(DEFAULT_ZIGZAG, {"mode": "ZIGZAG_ATR"}, id="text-mode"),
        pytest.param(DEFAULT_FRACTAL, {"degree": SwingDegree.MINOR}, id="fractal-with-degree"),
        pytest.param(DEFAULT_FRACTAL, {"confirm_price": ConfirmPrice.CLOSE}, id="fractal-close"),
        pytest.param(DEFAULT_FRACTAL, {"fractal_bars": 0}, id="fractal-zero"),
        pytest.param(DEFAULT_FRACTAL, {"fractal_bars": True}, id="fractal-bool"),
        pytest.param(DEFAULT_FRACTAL, {"fractal_bars": None}, id="fractal-without-n"),
    ],
)
def test_a_spec_mixing_the_modes_is_refused(valid: SwingSpec, change: dict[str, Any]) -> None:
    assert replace(valid) == valid
    with pytest.raises(ValueError, match=r"FRACTAL"):
        replace(valid, **change)


def test_bad_arguments_are_refused() -> None:
    bars = _bars(GOLDEN[:3])
    engine = SwingEngine(DEFAULT_ZIGZAG)
    with pytest.raises(TypeError, match=r"SwingSpec"):
        SwingEngine("BASE")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"Candle"):
        engine.push("bar")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"Candle"):
        swing_pivots([*bars, "bar"], DEFAULT_ZIGZAG)  # type: ignore[list-item]
    assert swing_pivots(bars, DEFAULT_ZIGZAG) == ()


# --- Mode A hand goldens ------------------------------------------------------------------------


def test_golden_up_down_up_exact_confirm_bars() -> None:
    engine = SwingEngine(DEFAULT_ZIGZAG)
    outputs = [engine.push(bar) for bar in _bars(GOLDEN)]
    published = {index: rows for index, rows in enumerate(outputs) if rows}
    assert {
        index: [
            (
                pivot.pivot_type,
                pivot.price,
                _index(pivot.pivot_open_ms),
                _index(pivot.confirm_open_ms),
                pivot.prominence,
            )
            for pivot in rows
        ]
        for index, rows in published.items()
    } == {
        15: [(PivotType.LOW, Decimal(90), 2, 15, None)],
        20: [(PivotType.HIGH, Decimal(130), 17, 20, Decimal(4))],
        25: [(PivotType.LOW, Decimal(88), 23, 25, Decimal("4.2"))],
        31: [(PivotType.HIGH, Decimal(138), 29, 31, Decimal(5))],
    }
    for rows in published.values():
        for pivot in rows:
            assert pivot.atr == Decimal(10)
            assert pivot.spec == DEFAULT_ZIGZAG
            assert (pivot.symbol, pivot.timeframe, pivot.kind) == (SYMBOL, H1, CandleKind.TRADE)
            assert pivot.run_open_ms == BASE_MS
            assert not pivot.readable_at(pivot.confirm_open_ms - HOUR_MS)
            assert pivot.readable_at(pivot.confirm_open_ms)
    assert engine.atr == Decimal(10)


def test_golden_trend_is_unknown_until_two_highs_and_two_lows_then_mixed() -> None:
    engine = SwingEngine(DEFAULT_ZIGZAG)
    pivots: list[SwingPivot] = []
    states: list[TrendState] = []
    for bar in _bars(GOLDEN):
        pivots.extend(engine.push(bar))
        states.append(engine.trend().state)
    assert states[:31] == [TrendState.UNKNOWN] * 31
    reading = engine.trend()
    assert reading == TrendReading(state=TrendState.MIXED, spec=DEFAULT_ZIGZAG, tol=Decimal("2.5"))
    assert trend_state(pivots, DEFAULT_ZIGZAG, as_of_open_ms=_at(31)) == reading
    assert trend_state(pivots, DEFAULT_ZIGZAG, as_of_open_ms=_at(30)).state is TrendState.UNKNOWN


EQ_HIGH_19: Final[Row] = ("117", "120", "110", "111")
"""Bar 19 with its low exactly 130 - 2 x 10 and its close one above that."""
NEAR_HIGH_19: Final[Row] = ("117", "120.5", "110.5", "111")
AFTER_19: Final[Row] = ("111", "114", "104", "105")
EQ_LOW_25: Final[Row] = ("104", "108", "98", "107")
"""Bar 25 with its high exactly 88 + 2 x 10 and its close one below that."""
NEAR_LOW_25: Final[Row] = ("104", "107.5", "97.5", "107")


def test_a_drop_of_exactly_k_atr_confirms_a_high() -> None:
    exact = [*GOLDEN[:19], EQ_HIGH_19, AFTER_19]
    near = [*GOLDEN[:19], NEAR_HIGH_19, AFTER_19]
    assert _confirmations(DEFAULT_ZIGZAG, exact) == [("LOW", 2, 15), ("HIGH", 17, 19)]
    assert _confirmations(DEFAULT_ZIGZAG, near) == [("LOW", 2, 15), ("HIGH", 17, 20)]


def test_a_rise_of_exactly_k_atr_confirms_a_low() -> None:
    exact = [*GOLDEN[:25], EQ_LOW_25]
    near = [*GOLDEN[:25], NEAR_LOW_25]
    assert _confirmations(DEFAULT_ZIGZAG, exact) == [
        ("LOW", 2, 15),
        ("HIGH", 17, 20),
        ("LOW", 23, 25),
    ]
    assert _confirmations(DEFAULT_ZIGZAG, near) == [("LOW", 2, 15), ("HIGH", 17, 20)]


def test_the_close_confirmation_waits_for_the_close() -> None:
    """The Dow variant: bar 19's low reaches the threshold but its close stays one above it."""
    assert _confirmations(CLOSE_BASE, [*GOLDEN[:19], EQ_HIGH_19, AFTER_19]) == [
        ("LOW", 2, 15),
        ("HIGH", 17, 20),
    ]
    assert _confirmations(CLOSE_BASE, [*GOLDEN[:25], EQ_LOW_25]) == [
        ("LOW", 2, 15),
        ("HIGH", 17, 20),
    ]
    assert _confirmations(CLOSE_BASE, GOLDEN) == _confirmations(DEFAULT_ZIGZAG, GOLDEN)


EQUAL_HIGH_ROWS: Final[tuple[Row, ...]] = (
    ("122", "130", "120", "125"),
    ("125", "127", "117", "118"),
    ("118", "120", "110", "111"),
)
"""Bar 18 repeats the high 130 of bar 17; bar 20's low reaches 130 - 20."""


def test_an_equal_high_keeps_the_first_bar_as_the_pivot() -> None:
    assert _confirmations(DEFAULT_ZIGZAG, [*GOLDEN[:18], *EQUAL_HIGH_ROWS]) == [
        ("LOW", 2, 15),
        ("HIGH", 17, 20),
    ]


OUTSIDE_17: Final[Row] = ("125", "131", "108", "110")
"""A new high 131 and a low 23 below it (a true range of 23 lifts the ATR to 153/14)."""
AFTER_OUTSIDE: Final[Row] = ("110", "112", "102", "103")


def test_an_outside_bar_never_confirms_its_own_extreme() -> None:
    engine = SwingEngine(DEFAULT_ZIGZAG)
    outputs = [engine.push(bar) for bar in _bars([*GOLDEN[:17], OUTSIDE_17, AFTER_OUTSIDE])]
    assert outputs[17] == ()
    (high,) = outputs[18]
    assert (high.pivot_type, high.price) == (PivotType.HIGH, Decimal(131))
    assert (_index(high.pivot_open_ms), _index(high.confirm_open_ms)) == (17, 18)


WIDE_18: Final[Row] = ("122", "130", "109", "110")
"""An equal high and a low 21 below it; its true range of 21 lifts the ATR to 151/14."""


def test_the_threshold_uses_the_atr_of_the_confirm_bar() -> None:
    """21 is below 2 x ATR(18) = 21.57...; with ATR(17) = 10 the reach would be 20."""
    bars = _bars([*GOLDEN[:18], WIDE_18, AFTER_OUTSIDE])
    engine = SwingEngine(DEFAULT_ZIGZAG)
    outputs = [engine.push(bar) for bar in bars]
    assert outputs[18] == ()
    (high,) = outputs[19]
    assert (_index(high.pivot_open_ms), _index(high.confirm_open_ms)) == (17, 19)
    assert high.atr == _wilder(bars[:20])
    assert high.atr != _wilder(bars[:19])


WARM_ROWS: Final[tuple[Row, ...]] = (
    ("100", "105", "95", "100"),
    ("100", "130", "100", "130"),
    ("130", "130", "100", "100"),
    *((("100", "105", "95", "100"),) * 11),
)
"""True ranges 10, 30, 30 and eleven of 10: the ATR forms at bar 13 at 180/14."""


def test_no_pivot_is_confirmed_before_the_atr_is_formed() -> None:
    bars = _bars(WARM_ROWS)
    engine = SwingEngine(DEFAULT_ZIGZAG)
    outputs: list[tuple[SwingPivot, ...]] = []
    readings: list[Decimal | None] = []
    for bar in bars:
        outputs.append(engine.push(bar))
        readings.append(engine.atr)
    assert outputs[:13] == [()] * 13
    assert readings[:13] == [None] * 13
    assert _wilder(bars[:13]) is None
    (high,) = outputs[13]
    assert (high.pivot_type, high.price) == (PivotType.HIGH, Decimal(130))
    assert (_index(high.pivot_open_ms), _index(high.confirm_open_ms)) == (1, 13)
    assert high.atr == readings[13] == _wilder(bars)
    assert high.prominence is None


PHANTOM_ROWS: Final[tuple[Row, ...]] = (
    ("130", "130", "120", "120"),
    *((("120", "125", "115", "120"),) * 13),
    ("120", "120", "110", "110"),
    ("110", "112", "102", "103"),
    ("103", "113", "103", "112"),
    ("112", "122", "112", "121"),
)
"""Bar 0 holds the highest high; bar 14's low is 20 below it; bar 15 holds the low 102."""


def test_a_candidate_on_the_first_bar_of_a_run_turns_the_engine_but_is_not_published() -> None:
    engine = SwingEngine(DEFAULT_ZIGZAG)
    outputs = [engine.push(bar) for bar in _bars(PHANTOM_ROWS)]
    assert outputs[:17] == [()] * 17
    (low,) = outputs[17]
    assert (low.pivot_type, low.price) == (PivotType.LOW, Decimal(102))
    assert (_index(low.pivot_open_ms), _index(low.confirm_open_ms)) == (15, 17)
    assert low.prominence is None


TIE_ATR: Final = Decimal(15)
"""The ATR of the opening-tie goldens at their bar 13: true ranges summing to 210."""
TIE_HIGH_EARLIER: Final[tuple[Row, ...]] = (
    ("100", "105", "95", "100"),
    ("100", "120", "100", "120"),
    ("120", "140", "120", "138"),
    ("138", "138", "118", "120"),
    ("120", "120", "100", "100"),
    ("100", "100", "80", "80"),
    ("80", "80", "60", "62"),
    ("62", "82", "62", "80"),
    ("80", "100", "80", "100"),
    *((("100", "104", "96", "100"),) * 5),
)
"""Bar 0 sits inside both later extremes: the high 140 at bar 2, then the low 60 at bar 6. True
ranges 10, eight of 20 and five of 8: the ATR forms at bar 13 at 15 (k 2.0: a reach of 30). Bar 13
is 44 below the high and 44 above the low (40 by its close): both candidates pass at the first bar
with an ATR; the highest high after the low (104 at bar 9) is only 8 above bar 13's low."""
TIE_LOW_EARLIER: Final[tuple[Row, ...]] = (
    ("100", "105", "95", "100"),
    ("100", "100", "80", "80"),
    ("80", "80", "60", "62"),
    ("62", "82", "62", "80"),
    ("80", "100", "80", "100"),
    ("100", "120", "100", "120"),
    ("120", "140", "120", "138"),
    ("138", "138", "118", "120"),
    ("120", "120", "100", "100"),
    *((("100", "104", "96", "100"),) * 5),
)
"""The mirror of ``TIE_HIGH_EARLIER`` (each price p read as 200 - p, so the same true ranges): the
low 60 at bar 2, then the high 140 at bar 6, both passing at bar 13."""
TIE_OUTSIDE_BAR: Final[tuple[Row, ...]] = (
    *((("100", "105", "95", "100"),) * 3),
    ("100", "140", "60", "100"),
    *((("100", "105", "95", "100"),) * 10),
    ("100", "100", "85", "85"),
    ("85", "85", "70", "70"),
    ("70", "85", "70", "85"),
    ("85", "100", "85", "100"),
)
"""Bar 3, after the first bar, holds both the highest high 140 and the lowest low 60 of the run.
True ranges three of 10, 80 and ten of 10: the ATR forms at bar 13 at 15, and the true ranges of
15 after it keep it there. Bar 13 is 45 from both extremes (40 by its close): both pass on one bar.
The down leg after the HIGH starts after bar 3 (the low 95 of bar 4), so the outside bar's low 60
is never published; that leg's low 70 (bar 15) is confirmed at bar 17, exactly 30 above it."""
TiePublished = dict[int, list[tuple[PivotType, Decimal, int, int, Decimal | None]]]
"""Output bar -> (type, price, pivot bar, confirm bar, prominence) of each published pivot."""


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            TIE_HIGH_EARLIER,
            {
                13: [
                    (PivotType.HIGH, Decimal(140), 2, 13, None),
                    (PivotType.LOW, Decimal(60), 6, 13, Decimal("5.333333333")),
                ]
            },
            id="high-earlier",
        ),
        pytest.param(
            TIE_LOW_EARLIER,
            {
                13: [
                    (PivotType.LOW, Decimal(60), 2, 13, None),
                    (PivotType.HIGH, Decimal(140), 6, 13, Decimal("5.333333333")),
                ]
            },
            id="low-earlier",
        ),
        pytest.param(
            TIE_OUTSIDE_BAR,
            {
                13: [(PivotType.HIGH, Decimal(140), 3, 13, None)],
                17: [(PivotType.LOW, Decimal(70), 15, 17, Decimal("4.666666667"))],
            },
            id="outside-bar",
        ),
    ],
)
def test_both_opening_candidates_passing_at_one_bar_open_with_the_earlier_one(
    rows: tuple[Row, ...], expected: TiePublished
) -> None:
    """The initial-direction tie rule: when both opening candidates pass at one bar and lie on two
    bars, the one on the earlier bar is published first and the other follows at that bar by the
    turn. When both lie on one bar, the HIGH is taken and that bar's low is dropped (the next leg
    starts after the pivot bar): only a later low follows. No candidate is on the run's first
    bar, so every taken one is published."""
    bars = _bars(rows)
    head = bars[:ATR_BARS]
    opening = head[-1]
    assert _wilder(head[:-1]) is None
    assert _wilder(head) == TIE_ATR
    top = max(head, key=lambda bar: bar.high)
    bottom = min(head, key=lambda bar: bar.low)
    assert top is not head[0]
    assert bottom is not head[0]
    reach = K_BASE * TIE_ATR
    for spec in (DEFAULT_ZIGZAG, CLOSE_BASE):
        by_close = spec.confirm_price is ConfirmPrice.CLOSE
        assert top.high - (opening.close if by_close else opening.low) >= reach, spec
        assert (opening.close if by_close else opening.high) - bottom.low >= reach, spec
        engine = SwingEngine(spec)
        outputs = [engine.push(bar) for bar in bars]
        published = [pivot for found in outputs for pivot in found]
        assert {
            index: [
                (
                    pivot.pivot_type,
                    pivot.price,
                    _index(pivot.pivot_open_ms),
                    _index(pivot.confirm_open_ms),
                    pivot.prominence,
                )
                for pivot in found
            ]
            for index, found in enumerate(outputs)
            if found
        } == expected, spec
        assert all(pivot.atr == TIE_ATR for pivot in published), spec
        k = spec.k
        assert k is not None
        reference, _ = reference_swings(
            [_ref(bar) for bar in bars], k=Fraction(k), by_close=by_close, fractal_bars=None
        )
        assert [_as_ref(pivot) for pivot in published] == reference, spec


BREAK_ROW: Final[Row] = ("116", "120", "110", "115")


def _breaker(kind: str) -> list[Candle]:
    bar = candle(SYMBOL, H1, _at(32), BREAK_ROW)
    if kind == "forming":
        return [replace(bar, closed=False)]
    if kind == "symbol":
        return [replace(bar, symbol="BTCUSDT")]
    if kind == "kind":
        return [replace(bar, kind=CandleKind.MARK)]
    if kind == "timeframe":
        return [candle(SYMBOL, Timeframe.M1, _at(32), BREAK_ROW)]
    return []


@pytest.mark.parametrize("breaker", ["gap", "forming", "symbol", "kind", "timeframe"])
def test_a_break_in_the_series_reinitialises_the_engine(breaker: str) -> None:
    first = _bars(GOLDEN)
    second = _bars(GOLDEN, start=33)
    engine = SwingEngine(DEFAULT_ZIGZAG)
    seen = [pivot for bar in first for pivot in engine.push(bar)]
    assert engine.trend().state is TrendState.MIXED
    for bar in _breaker(breaker):
        assert engine.push(bar) == ()
        assert engine.trend().state is TrendState.UNKNOWN
        assert engine.atr is None
    for bar in second:
        seen.extend(engine.push(bar))
        if bar is second[0]:
            assert engine.trend().state is TrendState.UNKNOWN
            assert engine.atr is None
    assert seen == [*swing_pivots(first, DEFAULT_ZIGZAG), *swing_pivots(second, DEFAULT_ZIGZAG)]
    assert [
        (_index(pivot.pivot_open_ms), _index(pivot.confirm_open_ms), _index(pivot.run_open_ms))
        for pivot in seen
    ] == [
        (2, 15, 0),
        (17, 20, 0),
        (23, 25, 0),
        (29, 31, 0),
        (35, 48, 33),
        (50, 53, 33),
        (56, 58, 33),
        (62, 64, 33),
    ]
    assert seen[4].prominence is None
    assert engine.trend().state is TrendState.MIXED


# --- Mode B hand goldens ------------------------------------------------------------------------


FRACTAL_ROWS: Final[tuple[Row, ...]] = (
    *((("100", "105", "95", "100"),) * 12),
    ("100", "108", "98", "106"),
    ("106", "112", "102", "110"),
    ("110", "112", "104", "105"),
    ("105", "109", "99", "100"),
    ("100", "104", "94", "95"),
    ("95", "100", "94", "99"),
    ("99", "104", "97", "103"),
    ("103", "107", "100", "106"),
)
"""Bar 13 holds the high 112 that bar 14 repeats on its right; bar 16 the low 94 that bar 17
repeats on its right; the flat bars repeat each other on the left."""


@pytest.mark.parametrize(
    ("bars", "expected"),
    [
        pytest.param(3, [("HIGH", 13, 16), ("LOW", 16, 19)], id="N3"),
        pytest.param(2, [("HIGH", 13, 15), ("LOW", 16, 18)], id="N2"),
    ],
)
def test_fractal_golden(bars: int, expected: list[tuple[str, int, int]]) -> None:
    spec = SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=bars)
    candles = _bars(FRACTAL_ROWS)
    engine = SwingEngine(spec)
    outputs = [engine.push(bar) for bar in candles]
    pivots = [pivot for rows in outputs for pivot in rows]
    assert _turns(pivots) == expected
    assert [index for index, rows in enumerate(outputs) if rows] == [row[2] for row in expected]
    high, low = pivots
    assert (high.price, low.price) == (Decimal(112), Decimal(94))
    assert high.prominence is None
    assert high.atr == _wilder(candles[: expected[0][2] + 1])
    assert low.atr == _wilder(candles[: expected[1][2] + 1])
    assert low.prominence is not None
    assert Fraction(low.prominence) == _rounded(Fraction(18) / Fraction(low.atr))


FLAT: Final[Row] = ("100", "105", "95", "100")
PEAK: Final[Row] = ("100", "120", "100", "110")
PEAK_RIGHT: Final[Row] = ("110", "112", "102", "110")


def test_a_fractal_needs_its_n_bars_on_both_sides_inside_the_run() -> None:
    spec = SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=7)
    short = _bars([*((FLAT,) * 6), PEAK, *((PEAK_RIGHT,) * 7)])
    assert swing_pivots(short, spec) == ()
    full = _bars([*((FLAT,) * 7), PEAK, *((PEAK_RIGHT,) * 7)])
    assert _turns(swing_pivots(full, spec)) == [("HIGH", 7, 14)]
    assert swing_pivots(full[:-1], spec) == ()
    assert swing_pivots([*full[:10], *full[11:]], spec) == ()
    forming = [*full[:-1], replace(full[-1], closed=False)]
    assert swing_pivots(forming, spec) == ()


# --- B4-R05: the trend state and the alignment ---------------------------------------------------


def _pivot(kind: PivotType, price: str, confirm: int, atr: str = "10") -> SwingPivot:
    """A MINOR pivot one bar before its confirm bar, in a run opening at bar -1 (a pivot on its
    run's first bar is never published, so ``SwingPivot`` refuses one)."""
    return SwingPivot(
        pivot_type=kind,
        price=Decimal(price),
        pivot_open_ms=_at(confirm - 1),
        confirm_open_ms=_at(confirm),
        spec=MINOR,
        atr=Decimal(atr),
        prominence=None,
        symbol=SYMBOL,
        timeframe=H1,
        kind=CandleKind.TRADE,
        run_open_ms=_at(-1),
    )


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"price": Decimal("1" * 20 + "." + "1" * 21)}, id="price-41-digits"),
        pytest.param({"price": Decimal("1E+31")}, id="price-exponent-31"),
        pytest.param({"price": Decimal("1E-31")}, id="price-exponent-minus-31"),
        pytest.param({"price": Decimal("NaN")}, id="price-nan"),
        pytest.param({"price": Decimal(-1)}, id="price-negative-trade"),
        pytest.param({"price": 100}, id="price-int"),
        pytest.param({"atr": Decimal(0)}, id="atr-zero"),
        pytest.param({"atr": Decimal(-10)}, id="atr-negative"),
        pytest.param({"atr": Decimal("Infinity")}, id="atr-infinite"),
        pytest.param({"atr": Decimal("1" * 35 + "E-10")}, id="atr-35-digits"),
        pytest.param({"atr": Decimal("9" * 34 + "E-105")}, id="atr-exponent-tiny"),
        pytest.param({"atr": Decimal("1E+32")}, id="atr-exponent-huge"),
        pytest.param(
            {"spec": DEFAULT_FRACTAL, "atr": Decimal("1E-1000033")},
            id="fractal-atr-below-the-reading",
        ),
        pytest.param({"atr": 10}, id="atr-int"),
        pytest.param({"prominence": Decimal("-0.5")}, id="prominence-negative"),
        pytest.param({"prominence": Decimal("NaN")}, id="prominence-nan"),
        pytest.param({"pivot_open_ms": _at(-1)}, id="pivot-on-the-run-first-bar"),
        pytest.param({"run_open_ms": _at(2)}, id="run-after-the-pivot"),
        pytest.param({"confirm_open_ms": _at(1)}, id="pivot-confirms-itself"),
        pytest.param({"confirm_open_ms": _at(0)}, id="confirm-before-the-pivot"),
        pytest.param({"pivot_open_ms": _at(1) + 1}, id="pivot-off-the-bar-boundary"),
        pytest.param({"run_open_ms": -HOUR_MS}, id="run-negative"),
        pytest.param({"confirm_open_ms": True}, id="confirm-bool"),
        pytest.param({"pivot_type": "HIGH"}, id="text-pivot-type"),
        pytest.param({"spec": "MINOR"}, id="text-spec"),
        pytest.param({"timeframe": "1h"}, id="text-timeframe"),
        pytest.param({"kind": "TRADE"}, id="text-kind"),
        pytest.param({"symbol": ""}, id="empty-symbol"),
    ],
)
def test_a_swing_pivot_no_engine_could_publish_is_refused(change: dict[str, Any]) -> None:
    """r3c re-review MINOR: a hand-built record is validated where it is built. Before round 4 a
    price beyond the ``Candle`` bounds was accepted here and raised ``decimal.Inexact`` only inside
    ``trend_state``; a zero ATR or a pivot on its run's first bar was accepted silently."""
    valid = _pivot(PivotType.HIGH, "100", 2)
    assert replace(valid) == valid
    assert (valid.run_open_ms, valid.pivot_open_ms, valid.confirm_open_ms) == (
        _at(-1),
        _at(1),
        _at(2),
    )
    with pytest.raises(ValueError, match=r"a SwingPivot needs"):
        replace(valid, **change)


def test_a_pivot_at_the_candle_bounds_is_accepted_and_read_exactly() -> None:
    """The healthy edges of the validation: a 40-digit price with the adjusted exponent 30, a
    negative PREMIUM price, a zero prominence and the ATR at each end of its reach (round 5): a
    34-digit ATR at the adjusted exponent 31, a zigzag ATR of 1E-71 (the floor -71) and a fractal
    ATR below that floor and at the reading's least exponent -1000032. ``trend_state`` reads
    40-digit highs exactly (the steps are 0, so RANGE), and fractal pivots at the reading's least
    ATR too (the tolerance 2.5E-1000033 is exact). The 34-digit ATR of round 4, ``"1" * 34``,
    has the adjusted exponent 33, which no engine publishes: it is refused now."""
    big = "9" * 31 + "." + "9" * 9
    small = "0." + "0" * 29 + "1" * 10
    edge = _pivot(PivotType.HIGH, big, 2)
    assert edge.price == Decimal(big)
    assert len(edge.price.as_tuple().digits) == 40
    assert edge.price.adjusted() == 30
    assert replace(edge, price=Decimal(small)).price.adjusted() == -30
    premium = replace(edge, kind=CandleKind.PREMIUM, price=Decimal("-0.0005"))
    assert premium.price == Decimal("-0.0005")
    top = Decimal("9" * 34 + "E-2")
    assert (len(top.as_tuple().digits), top.adjusted()) == (34, 31)
    assert replace(edge, atr=top).atr == top
    assert replace(edge, atr=Decimal("1E-71")).atr.adjusted() == -71
    below = Decimal("9" * 34 + "E-105")
    assert below.adjusted() == -72
    fractal = replace(edge, spec=DEFAULT_FRACTAL)
    assert replace(fractal, atr=below).atr == below
    assert replace(fractal, atr=Decimal("1E-1000032")).atr.adjusted() == -1000032
    assert replace(edge, prominence=Decimal(0)).prominence == 0
    rows = _four((big, big), ("1", "1"))
    reading = trend_state(rows, MINOR, as_of_open_ms=_at(4))
    assert reading == TrendReading(state=TrendState.RANGE, spec=MINOR, tol=Decimal("2.5"))
    deep = [
        replace(row, spec=DEFAULT_FRACTAL, atr=Decimal("1E-1000032"))
        for row in _four(("100", "100"), ("90", "90"))
    ]
    assert trend_state(deep, DEFAULT_FRACTAL, as_of_open_ms=_at(4)) == TrendReading(
        state=TrendState.RANGE, spec=DEFAULT_FRACTAL, tol=Decimal("2.5E-1000033")
    )


TINY_LOW: Final = "1E-30"
TINY_SPIKE: Final = "1" + "0" * 38 + "1E-69"
"""1E-30 + 1E-69: 40 digits at the adjusted exponent -30, one least price step above 1E-30."""


def test_an_engine_publishes_a_zigzag_atr_at_its_floor() -> None:
    """The zigzag floor of ``SwingPivot`` is reached (round 5). Bars 0-13 are flat at 1E-30: the
    ATR formed at bar 13 is zero, so nothing is tested. Bar 14 spikes one price step (1E-69): its
    true range makes the ATR 1E-69 / 14; the opening LOW of bar 0 passes (the spike is 14 x ATR
    above it) and, on the run's first bar, only turns the engine to a HIGH leg on bar 14. Bar 15
    is flat again (true range 0): the ATR falls to 13/196 x 1E-69 = 6.63E-71, and the spike high
    of bar 14 is 1E-69 above bar 15's low, more than 2 x ATR, so it is published at bar 15 with
    that ATR, the adjusted exponent -71. Mutant: the zigzag floor at -70 (the engine raises
    ValueError on its own pivot)."""
    flat: Row = (TINY_LOW, TINY_LOW, TINY_LOW, TINY_LOW)
    spike: Row = (TINY_LOW, TINY_SPIKE, TINY_LOW, TINY_LOW)
    candles = _bars([*((flat,) * 14), spike, flat])
    pivots = swing_pivots(candles, DEFAULT_ZIGZAG)
    assert _turns(pivots) == [("HIGH", 14, 15)]
    (pivot,) = pivots
    assert pivot.price == Decimal(TINY_SPIKE)
    assert pivot.prominence is None
    assert pivot.atr == _wilder(candles)
    assert Decimal("6.63E-71") < pivot.atr < Decimal("6.64E-71")
    assert pivot.atr.adjusted() == -71


@pytest.mark.parametrize(
    ("distance", "atr", "expected"),
    [
        pytest.param("0", "3E-300", "0.000000000", id="zero"),
        pytest.param("1", "3", "0.333333333", id="below-half"),
        pytest.param("1.0000000005", "1", "1.000000000", id="half-even-down"),
        pytest.param("1.0000000015", "1", "1.000000002", id="half-even-up"),
        pytest.param("1.0000000006", "1", "1.000000001", id="above-half"),
    ],
)
def test_prominence_rounds_half_even_once(distance: str, atr: str, expected: str) -> None:
    """Keep the existing 1E-9 rule, including both ties and a zero distance."""
    assert _prominence(Decimal(distance), Decimal(atr)).as_tuple() == Decimal(expected).as_tuple()


def test_a_fractal_publishes_prominence_beyond_the_exact_context_precision() -> None:
    """Exercise the publication arithmetic with accepted large-N fractal inputs directly.

    This does not replay the long Wilder decay. ``_publish`` receives that already-computed
    ATR, and its first opposite pair is one price unit apart. 1 / 3E-300 rounded to 1E-9 is a
    coefficient of 309 threes at exponent -9. The old ``scaleb`` raised ``Inexact`` in the
    200-digit context; a context widened to 309 would still have a smaller limit than the
    accepted ATR range. First-pivot None and the normal publication stamps stay unchanged.
    """
    n = 10_000
    spec = SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=n)
    engine = SwingEngine(spec)
    low = candle(SYMBOL, H1, _at(n + 1), ("100", "100", "100", "100"))
    high = candle(SYMBOL, H1, _at(n + 2), ("101", "101", "101", "101"))
    low_confirm = replace(low, open_time_ms=_at(2 * n + 1), close_time_ms=_at(2 * n + 2) - 1)
    high_confirm = replace(high, open_time_ms=_at(2 * n + 2), close_time_ms=_at(2 * n + 3) - 1)
    atr = Decimal("3E-300")
    first = engine._publish(PivotType.LOW, low, low_confirm, atr, _at(0))
    second = engine._publish(PivotType.HIGH, high, high_confirm, atr, _at(0))
    assert first.prominence is None
    expected = Decimal((0, (3,) * 309, -9))
    assert second.prominence == expected
    assert second.prominence.as_tuple() == expected.as_tuple()
    assert second.atr == atr
    assert second.spec == spec
    assert second.pivot_open_ms == high.open_time_ms
    assert second.confirm_open_ms == high_confirm.open_time_ms
    assert second.readable_at(high_confirm.open_time_ms)


def _four(highs: tuple[str, str], lows: tuple[str, str]) -> list[SwingPivot]:
    return [
        _pivot(PivotType.HIGH, highs[0], 1),
        _pivot(PivotType.LOW, lows[0], 2),
        _pivot(PivotType.HIGH, highs[1], 3),
        _pivot(PivotType.LOW, lows[1], 4),
    ]


def test_trend_state_at_its_tol_edges() -> None:
    """tol = 0.25 x 10 = 2.5; the edges are inclusive for RANGE and exclusive for UP and DOWN."""
    cases = [
        (("100", "103"), ("90", "93"), TrendState.UP),
        (("100", "102.6"), ("90", "92.6"), TrendState.UP),
        (("100", "102.5"), ("90", "93"), TrendState.MIXED),
        (("100", "97"), ("90", "87"), TrendState.DOWN),
        (("100", "97.5"), ("90", "87"), TrendState.MIXED),
        (("100", "102.5"), ("90", "87.5"), TrendState.RANGE),
        (("100", "101"), ("90", "91"), TrendState.RANGE),
        (("100", "100"), ("90", "90"), TrendState.RANGE),
        (("100", "103"), ("90", "91"), TrendState.MIXED),
        (("100", "103"), ("90", "87"), TrendState.MIXED),
    ]
    for highs, lows, expected in cases:
        reading = trend_state(_four(highs, lows), MINOR, as_of_open_ms=_at(4))
        assert reading.state is expected, (highs, lows)
        assert reading.tol == Decimal("2.5")


def test_tol_is_a_quarter_of_the_atr_at_the_latest_confirmation() -> None:
    rows = _four(("100", "104"), ("90", "94"))
    rows[3] = _pivot(PivotType.LOW, "94", 4, atr="20")
    reading = trend_state(rows, MINOR, as_of_open_ms=_at(4))
    assert reading == TrendReading(state=TrendState.RANGE, spec=MINOR, tol=Decimal(5))
    rows[3] = _pivot(PivotType.LOW, "94", 4)
    assert trend_state(rows, MINOR, as_of_open_ms=_at(4)).state is TrendState.UP


def test_trend_reads_only_confirmed_pivots_and_the_last_two_of_each_side() -> None:
    rows = [
        _pivot(PivotType.HIGH, "80", 1),
        _pivot(PivotType.LOW, "95", 2),
        _pivot(PivotType.HIGH, "100", 3),
        _pivot(PivotType.LOW, "90", 4),
        _pivot(PivotType.HIGH, "103", 5),
        _pivot(PivotType.LOW, "93", 6),
    ]
    states = [trend_state(rows, MINOR, as_of_open_ms=_at(index)).state for index in range(7)]
    assert states == [
        TrendState.UNKNOWN,
        TrendState.UNKNOWN,
        TrendState.UNKNOWN,
        TrendState.UNKNOWN,
        TrendState.MIXED,
        TrendState.MIXED,
        TrendState.UP,
    ]
    assert trend_state([], MINOR, as_of_open_ms=_at(6)) == TrendReading(
        state=TrendState.UNKNOWN, spec=MINOR, tol=None
    )


def test_trend_state_refuses_foreign_or_unordered_pivots() -> None:
    rows = _four(("100", "103"), ("90", "93"))
    assert trend_state(rows, MINOR, as_of_open_ms=_at(4)).state is TrendState.UP
    other_symbol = [*rows[:3], replace(rows[3], symbol="BTCUSDT")]
    other_run = [*rows[:3], replace(rows[3], run_open_ms=_at(1))]
    unordered = [rows[1], rows[0], rows[2], rows[3]]
    flag = True
    with pytest.raises(ValueError, match=r"spec"):
        trend_state(rows, DEFAULT_ZIGZAG, as_of_open_ms=_at(4))
    with pytest.raises(ValueError, match=r"one run"):
        trend_state(other_symbol, MINOR, as_of_open_ms=_at(4))
    with pytest.raises(ValueError, match=r"one run"):
        trend_state(other_run, MINOR, as_of_open_ms=_at(4))
    with pytest.raises(ValueError, match=r"order"):
        trend_state(unordered, MINOR, as_of_open_ms=_at(4))
    with pytest.raises(ValueError, match=r"int"):
        trend_state(rows, MINOR, as_of_open_ms=flag)
    with pytest.raises(TypeError, match=r"SwingPivot"):
        trend_state([*rows, "pivot"], MINOR, as_of_open_ms=_at(4))  # type: ignore[list-item]
    with pytest.raises(TypeError, match=r"SwingSpec"):
        trend_state(rows, "MINOR", as_of_open_ms=_at(4))  # type: ignore[arg-type]


def _reading(
    state: TrendState, degree: SwingDegree, confirm: ConfirmPrice = ConfirmPrice.EXTREME
) -> TrendReading:
    tol = None if state is TrendState.UNKNOWN else Decimal("2.5")
    spec = SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=degree, confirm_price=confirm)
    return TrendReading(state=state, spec=spec, tol=tol)


def test_alignment_sums_the_signs_and_an_unknown_degree_makes_it_unknown() -> None:
    up, down, flat, mixed, unknown = (
        TrendState.UP,
        TrendState.DOWN,
        TrendState.RANGE,
        TrendState.MIXED,
        TrendState.UNKNOWN,
    )
    cases = [
        ((up, up, up), 3),
        ((down, down, down), -3),
        ((up, flat, mixed), 1),
        ((up, down, flat), 0),
        ((mixed, down, down), -2),
        ((unknown, up, up), None),
        ((up, up, unknown), None),
        ((unknown, up, down), None),
    ]
    for states, expected in cases:
        minor, intermediate, major = (
            _reading(state, degree) for state, degree in zip(states, LADDER, strict=True)
        )
        assert alignment(minor, intermediate, major) == expected, states


def test_alignment_refuses_other_rungs_or_order() -> None:
    minor, intermediate, major = (_reading(TrendState.UP, degree) for degree in LADDER)
    assert alignment(minor, intermediate, major) == 3
    base = _reading(TrendState.UP, SwingDegree.BASE)
    fractal = TrendReading(state=TrendState.UP, spec=DEFAULT_FRACTAL, tol=Decimal("2.5"))
    with pytest.raises(ValueError, match=r"MINOR"):
        alignment(major, intermediate, minor)
    with pytest.raises(ValueError, match=r"MINOR"):
        alignment(base, intermediate, major)
    with pytest.raises(ValueError, match=r"MINOR"):
        alignment(minor, intermediate, fractal)
    with pytest.raises(TypeError, match=r"TrendReading"):
        alignment(minor, intermediate, "UP")  # type: ignore[arg-type]


def test_alignment_refuses_readings_of_mixed_confirm_prices() -> None:
    """r3c re-review MINOR: EXTREME and CLOSE readings are of different primitives, so A refuses
    to sum them; before round 4 the mixed triples below returned 3, 1 and 3. One confirm price of
    either kind is accepted (the healthy controls)."""
    extreme = [_reading(TrendState.UP, degree) for degree in LADDER]
    close = [_reading(TrendState.UP, degree, ConfirmPrice.CLOSE) for degree in LADDER]
    assert alignment(extreme[0], extreme[1], extreme[2]) == 3
    assert alignment(close[0], close[1], close[2]) == 3
    down = _reading(TrendState.DOWN, SwingDegree.MAJOR, ConfirmPrice.CLOSE)
    assert alignment(close[0], close[1], down) == 1
    with pytest.raises(ValueError, match=r"one confirm price"):
        alignment(extreme[0], close[1], extreme[2])
    with pytest.raises(ValueError, match=r"one confirm price"):
        alignment(extreme[0], extreme[1], down)
    with pytest.raises(ValueError, match=r"one confirm price"):
        alignment(close[0], extreme[1], close[2])


# --- generated series: the reference, the ATR, truncation invariance and the leakage canary ------


SEGMENT: Final = 50
"""Bars per leg of the generated walk."""


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def _generated(seed: int, length: int, *, faults: bool) -> list[Candle]:
    """1h bars on a 0.5 grid: legs of 50 bars alternating up and down, a step of 3..9 half-units
    in the leg's direction and wicks of 0..3, the open at the previous close; with ``faults``,
    rare gaps (2%), forming bars (1%) and MARK bars (1%)."""
    draws = _draws(seed)
    level = 4000
    bars: list[Candle] = []
    for index in range(length):
        sign = 1 if (index // SEGMENT) % 2 == 0 else -1
        open_ = level
        close = open_ + sign * (3 + next(draws) % 7)
        high = max(open_, close) + next(draws) % 4
        low = min(open_, close) - next(draws) % 4
        level = close
        fault = next(draws) % 100 if faults else 100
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


def _ref(bar: Candle) -> RefBar:
    return RefBar(
        series=(bar.symbol, bar.kind.value, bar.timeframe.value),
        open_ms=bar.open_time_ms,
        length_ms=bar.timeframe.milliseconds,
        high=Fraction(bar.high),
        low=Fraction(bar.low),
        close=Fraction(bar.close),
        closed=bar.closed,
    )


def _as_ref(pivot: SwingPivot) -> RefPivot:
    return RefPivot(
        kind=pivot.pivot_type.value,
        price=Fraction(pivot.price),
        pivot_open_ms=pivot.pivot_open_ms,
        confirm_open_ms=pivot.confirm_open_ms,
        atr=Fraction(pivot.atr),
        prominence=None if pivot.prominence is None else Fraction(pivot.prominence),
        run_open_ms=pivot.run_open_ms,
    )


SPECS: Final = (
    *(
        SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=degree, confirm_price=price)
        for degree in SwingDegree
        for price in ConfirmPrice
    ),
    *(SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=bars) for bars in (2, 3, 5)),
)


def _spec_id(spec: object) -> str:
    assert isinstance(spec, SwingSpec)
    if spec.degree is None:
        return f"fractal-{spec.fractal_bars}"
    return f"zigzag-{spec.degree.value}-{spec.confirm_price.value}"


@pytest.mark.parametrize("spec", SPECS, ids=_spec_id)
def test_product_equals_the_reference_on_generated_series(spec: SwingSpec) -> None:
    k = None if spec.k is None else Fraction(spec.k)
    by_close = spec.confirm_price is ConfirmPrice.CLOSE
    clean: Counter[str] = Counter()
    for seed in range(6):
        bars = _generated(seed, 240, faults=seed % 2 == 1)
        expected, states = reference_swings(
            [_ref(bar) for bar in bars], k=k, by_close=by_close, fractal_bars=spec.fractal_bars
        )
        engine = SwingEngine(spec)
        published: list[SwingPivot] = []
        for index, bar in enumerate(bars):
            published.extend(engine.push(bar))
            assert engine.trend().state.value == states[index], (seed, index)
        assert [_as_ref(pivot) for pivot in published] == expected, seed
        if seed % 2 == 0:
            clean.update(pivot.pivot_type.value for pivot in published)
    assert clean["HIGH"] > 0, clean
    assert clean["LOW"] > 0, clean


def test_the_engine_atr_is_wilder_atr_at_every_bar() -> None:
    for seed in range(3):
        bars = _generated(seed, 120, faults=False)
        engine = SwingEngine(DEFAULT_FRACTAL)
        for index, bar in enumerate(bars):
            engine.push(bar)
            assert engine.atr == _wilder(bars[: index + 1]), (seed, index)
        assert engine.atr is not None


@pytest.mark.parametrize("spec", [DEFAULT_ZIGZAG, MINOR_CLOSE, DEFAULT_FRACTAL], ids=_spec_id)
def test_truncation_invariance(spec: SwingSpec) -> None:
    """WYK-F01: the pivots confirmed by bar t are the same on bars[:t + 1] and on the series."""
    for seed in (0, 1):
        bars = _generated(seed, 160, faults=seed == 1)
        full = swing_pivots(bars, spec)
        if seed == 0:
            assert full
        for index, bar in enumerate(bars):
            head = swing_pivots(bars[: index + 1], spec)
            assert head == tuple(p for p in full if p.confirm_open_ms <= bar.open_time_ms), (
                seed,
                index,
            )


def _futures(cut: int) -> list[list[Candle]]:
    spike = candle(SYMBOL, H1, _at(cut + 1), ("2000", "9000", "1", "5"))
    crash = _bars([("2000", "2000", "100", "100"), *((("100", "100", "1", "1"),) * 19)], cut + 1)
    return [
        [spike],
        crash,
        [replace(spike, closed=False), *crash[1:]],
        [replace(spike, kind=CandleKind.MARK), *crash[1:]],
    ]


@pytest.mark.parametrize("spec", [DEFAULT_ZIGZAG, MINOR_CLOSE, DEFAULT_FRACTAL], ids=_spec_id)
def test_leakage_canary_future_bars_change_no_pivot_or_trend_up_to_the_cut(
    spec: SwingSpec,
) -> None:
    bars = _generated(0, 160, faults=False)
    for cut in (40, 75, 110, 140):
        moment = bars[cut].open_time_ms
        engine = SwingEngine(spec)
        past = [pivot for bar in bars[: cut + 1] for pivot in engine.push(bar)]
        reading = engine.trend()
        for future in _futures(cut):
            changed = swing_pivots([*bars[: cut + 1], *future], spec)
            kept = [pivot for pivot in changed if pivot.readable_at(moment)]
            assert kept == past, (cut, future[0])
            assert trend_state(kept, spec, as_of_open_ms=moment) == reading, cut
