"""OP7-C knowledge part 1: the closed-bar candle and bar primitives (zero-weight DATA).

NIS-C00 7.0 A (BATCH-3.md 643-652) and W5-P04 (BATCH-5.md 673-686, the merge of VSA-P0 and
HS1-P01), with CANON E11 winning over W5-P04's 0.5 on a zero range and the close class read from
the close location in use (CLV_TR on a jump bar, CLV otherwise). Hand-computed goldens at every
boundary of the card numbers, the reference scales from the bars before only, the exact ATR against
``risk_stats.wilder_atr``, the data hygiene (warm-up, gap, forming and mixed bars, the clean count
and its 50-bar rule), a leakage canary and the product against the independent reference
(``oracles.scan_reference.reference_bar_primitives``) on generated series. Review r3b MINORs (round
4): a ``deque`` input and a taker-buy volume above the volume.

Unless a test says otherwise the evaluated bar follows 21 reference bars (O 100, H 105, L 95,
C 102): every true range is 10, so ATRr = 10, BREF = 2 and C(t-1) = 102, H(t-1) = 105,
L(t-1) = 95.

Mutations (listed for the Linux leg, not run here); each must turn the named nodes RED:
* CLV 0.5 on a zero range (W5-P04 literal instead of CANON E11):
  test_a_zero_range_bar_has_no_close_location.
* the close class from the raw CLV on a jump bar (review r3; ``_close_class(clv)`` instead of
  ``_close_class(close_location)``): test_clv_tr_applies_only_above_a_tenth_of_an_atr_jump,
  test_the_close_class_reads_clv_tr_on_a_jump_bar[gap-down-clv-high-clv-tr-low],
  test_the_close_class_reads_clv_tr_on_a_jump_bar[clv-tr-at-0.67],
  test_the_close_class_reads_clv_tr_on_a_jump_bar[clv-tr-at-0.33].
* the close location from CLV_TR on a zero-range jump bar (E11 not applied to it):
  test_a_zero_range_bar_has_no_close_location.
* the evaluated bar inside its own percentile window: test_rng_pct_edges[at-0.2],
  test_rng_pct_edges[above-0.2], test_rng_pct_edges[ties], test_rng_pct_edges[at-0.8],
  test_rng_pct_edges[below-0.8].
* the evaluated bar inside its own BREF window; BREF over 19 or over 21 bars:
  test_bref_is_the_median_body_of_exactly_twenty_prior_bars.
* '<' for '<=' at the DOJI body edges: test_doji_edges[b-at-a-tenth-of-r-and-a-quarter-bref],
  test_doji_edges[b-at-a-tenth-of-r], test_doji_edges[b-at-a-quarter-bref]; '>' for '>=' at
  R = 0.3 ATRr: test_doji_edges[r-at-0.3-atr].
* '>' for '>=' at either LONG edge: test_size_class_edges[long-at-both-edges].
* ATR including the evaluated bar: test_atr_ref_excludes_the_evaluated_bar,
  test_atr_ref_equals_risk_stats_wilder_atr_on_the_same_series.
* the quote volumes in the taker net (base/quote mixing):
  test_taker_net_reads_base_volumes_and_a_zero_volume_voids_it_only.
* the clean count ignoring a gap (no open-time check in the run):
  test_a_gap_inside_the_span_is_unknown_and_the_clean_count_stops_at_it,
  test_fifty_clean_bars_clear_the_entry_rule.
* taker_net unbounded (no taker-buy <= volume check):
  test_a_taker_buy_volume_above_the_volume_voids_the_taker_net.
* the deque slice restored in ``_series_head`` (``bars[:count]``):
  test_a_deque_input_gives_the_same_primitives.
"""

from collections import deque
from collections.abc import Iterator, Sequence
from dataclasses import fields, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.scanner.oracles.scan_reference import (
    PRIMITIVE_KEYS,
    RefKline,
    reference_bar_primitives,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.risk_stats import BarClock, VolQuality, wilder_atr
from trader_domain.scan_features import (
    ATR_WINDOW_BARS,
    BAR_PRIMITIVES_VERSION,
    MIN_CLEAN_BARS,
    PRIMITIVE_SPAN_BARS,
    BarPrimitives,
    BarRanges,
    CandleAnatomy,
    CandleClasses,
    bar_primitives,
)
from trader_domain.scan_vocab import (
    BarDirection,
    BarState,
    CandleColour,
    CandleShape,
    CandleSize,
    CloseClass,
    RangeClass,
    ValueLabel,
)

H1: Final = Timeframe.H1
HOUR_MS: Final = H1.milliseconds
MINUTE_MS: Final = Timeframe.M1.milliseconds
BASE_MS: Final = 497_778 * HOUR_MS
"""2026-10 hour boundary; any bucket boundary would do."""
SYMBOL: Final = "ALTUSDT"
TICK: Final = Decimal("0.01")
REFERENCE: Final = ("100", "105", "95", "102")
"""A reference bar: R 10, B 2, close 102 inside the next one's range (every true range is 10)."""
PRIOR: Final = PRIMITIVE_SPAN_BARS - 1
"""21 bars before the evaluated one: the least that forms the primitives."""
THIRTY_FOUR_DIGITS: Final = Context(prec=34, rounding=ROUND_HALF_EVEN)
"""The result context of ``risk_stats.wilder_atr``."""

Prices = tuple[str, str, str, str]


def _kline(
    index: int,
    prices: Prices,
    *,
    flow: tuple[str, str] = ("10", "6"),
    timeframe: Timeframe = H1,
    offset_ms: int = 0,
) -> Candle:
    """A closed REST trade candle of ALTUSDT at hour ``index`` (plus ``offset_ms``); ``flow`` is
    (base volume, taker-buy base volume). The quote volumes are 100 and 97 times the base ones, so
    a base/quote mix changes the taker net."""
    open_, high, low, close = (Decimal(text) for text in prices)
    base, buy = (Decimal(text) for text in flow)
    start = BASE_MS + index * HOUR_MS + offset_ms
    return Candle(
        symbol=SYMBOL,
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=start,
        close_time_ms=start + timeframe.milliseconds - 1,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=base,
        quote_volume=base * 100,
        trades=1,
        taker_buy_volume=buy,
        taker_buy_quote_volume=buy * 97,
        closed=True,
    )


def _series(
    evaluated: Prices, prior: int = PRIOR, *, flow: tuple[str, str] = ("10", "6")
) -> list[Candle]:
    """``prior`` reference bars, then the evaluated bar (index ``prior``)."""
    bars = [_kline(index, REFERENCE) for index in range(prior)]
    bars.append(_kline(prior, evaluated, flow=flow))
    return bars


def _custom(priors: Sequence[Prices], evaluated: Prices) -> list[Candle]:
    bars = [_kline(index, prices) for index, prices in enumerate(priors)]
    bars.append(_kline(len(priors), evaluated))
    return bars


def _evaluate(
    bars: Sequence[Candle], index: int | None = None, tick: Decimal = TICK
) -> BarPrimitives:
    moment = bars[-1].open_time_ms if index is None else BASE_MS + index * HOUR_MS
    return bar_primitives(bars, H1, moment, tick=tick)


def _parts(result: BarPrimitives) -> tuple[CandleAnatomy, CandleClasses, BarRanges]:
    assert result.state is BarState.OK
    assert result.anatomy is not None
    assert result.classes is not None
    assert result.ranges is not None
    return result.anatomy, result.classes, result.ranges


def _ok(evaluated: Prices, tick: Decimal = TICK) -> tuple[CandleAnatomy, CandleClasses, BarRanges]:
    return _parts(_evaluate(_series(evaluated), tick=tick))


def _void(result: BarPrimitives, state: BarState, clean: int) -> None:
    assert result.state is state
    assert result.clean_bars == clean
    assert (result.anatomy, result.classes, result.ranges) == (None, None, None)


# --- the anatomy, the reference scales and the version ------------------------------------------


def test_one_bar_gives_every_primitive_exactly() -> None:
    """R 9, B 3, U 2, D 4; TR 9 (C(t-1) inside the range); CLV 7/9; 9 is below all 20 window
    ranges of 10, so rng_pct is 0."""
    bars = _series(("101", "106", "97", "104"))
    assert _evaluate(bars) == BarPrimitives(
        open_time_ms=bars[-1].open_time_ms,
        state=BarState.OK,
        clean_bars=PRIMITIVE_SPAN_BARS,
        anatomy=CandleAnatomy(
            bar_range=Fraction(9),
            body=Fraction(3),
            upper_shadow=Fraction(2),
            lower_shadow=Fraction(4),
            top=Fraction(104),
            bottom=Fraction(101),
            mid=Fraction(205, 2),
            colour=CandleColour.WHITE,
        ),
        classes=CandleClasses(
            atr_ref=Fraction(10),
            body_ref=Fraction(2),
            sizes=frozenset(),
            shapes=frozenset(),
            near_high=False,
            near_low=False,
            eq_tolerance=Fraction(1, 2),
            eps_o=Fraction(1, 5),
            buf=Fraction(2),
            data_check=False,
        ),
        ranges=BarRanges(
            range_atr=Fraction(9, 10),
            true_range_atr=Fraction(9, 10),
            true_range_up_atr=Fraction(2, 5),
            true_range_down_atr=Fraction(1, 2),
            clv=Fraction(7, 9),
            clv_tr=None,
            close_location=Fraction(7, 9),
            range_pct=Fraction(0),
            range_class=RangeClass.NARROW,
            close_class=CloseClass.HIGH,
            outside=False,
            inside=False,
            direction=BarDirection.UP,
            taker_net=Fraction(1, 5),
        ),
    )


@pytest.mark.parametrize(
    ("prices", "colour"),
    [
        (("101", "106", "97", "104"), CandleColour.WHITE),
        (("104", "106", "97", "101"), CandleColour.BLACK),
        (("101", "106", "97", "101"), CandleColour.NEITHER),
    ],
)
def test_the_colour_is_the_close_against_the_open(prices: Prices, colour: CandleColour) -> None:
    anatomy, _, _ = _ok(prices)
    assert anatomy.colour is colour
    assert anatomy.body == abs(Fraction(prices[3]) - Fraction(prices[0]))


def test_the_record_is_versioned_exact_data() -> None:
    result = _evaluate(_series(REFERENCE))
    assert result.version == BAR_PRIMITIVES_VERSION == "bar-primitives/1"
    assert result.label is ValueLabel.EXACT


def test_atr_ref_excludes_the_evaluated_bar() -> None:
    """The bar's own true range is 24: an ATR through it would be (13 x 10 + 24) / 14 = 11."""
    _, classes, ranges = _ok(("100", "120", "96", "110"))
    assert classes.atr_ref == 10
    assert ranges.true_range_atr == Fraction(24, 10)


def test_bref_is_the_median_body_of_exactly_twenty_prior_bars() -> None:
    """Window bodies (t-20 .. t-1): ten of 3 (t-20 among them) and ten of 1, so BREF is 2. Over
    t-19 .. t-1 it would be 1, over t-21 .. t-1 (t-21 has body 3) 3, and with the evaluated bar
    (body 1) inside the window 1."""
    one: Prices = ("100", "102", "98", "101")
    three: Prices = ("99", "102", "98", "102")
    window = [three] + [one, three] * 9 + [one]
    assert window.count(three) == 10
    assert window.count(one) == 10
    _, classes, _ = _parts(_evaluate(_custom([three, *window], one)))
    assert classes.body_ref == 2
    assert classes.atr_ref == 4


def test_atr_ref_runs_over_the_last_150_bars_only() -> None:
    """Bars 0..49 have true range 40 and bars 50..200 true range 10: the 150 bars before bar 200
    give exactly 10; one more bar, or the whole run, would not."""
    wide: Prices = ("100", "120", "80", "102")
    bars = [_kline(index, wide) for index in range(50)]
    bars.extend(_kline(index, REFERENCE) for index in range(50, 201))
    result = _evaluate(bars)
    _, classes, _ = _parts(result)
    assert classes.atr_ref == 10
    assert result.clean_bars == 201
    assert ATR_WINDOW_BARS == 150


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def _walk(seed: int, length: int) -> list[Candle]:
    """Contiguous closed 1h trade bars on a 0.05 grid: opening jumps, varied ranges and bodies, an
    occasional zero volume."""
    draws = _draws(seed)
    level = 2000
    bars: list[Candle] = []
    for index in range(length):
        open_ = max(40, level + next(draws) % 61 - 30)
        close = max(40, open_ + next(draws) % 81 - 40)
        high = max(open_, close) + next(draws) % 25
        low = max(20, min(open_, close) - next(draws) % 25)
        level = close
        volume = next(draws) % 40
        taker = next(draws) % (volume + 1)
        text = [str(Decimal(value) / 20) for value in (open_, high, low, close)]
        bars.append(
            _kline(
                index,
                (text[0], text[1], text[2], text[3]),
                flow=(str(volume), str(taker)),
            )
        )
    return bars


def test_atr_ref_equals_risk_stats_wilder_atr_on_the_same_series() -> None:
    """The exact ATR rounded to 34 digits (half-even) is ``wilder_atr`` of the same 150 (or fewer)
    contiguous bars before the evaluated one; on equal true ranges both are exactly 10."""
    bars = _walk(5, 200)
    for index in range(PRIOR, len(bars), 9):
        _, classes, _ = _parts(_evaluate(bars, index))
        history = bars[max(0, index - ATR_WINDOW_BARS) : index]
        clock = BarClock(exchange_now_ms=history[-1].close_time_ms + 1, uncertainty_ms=0)
        estimate = wilder_atr(history, timeframe=H1, clock=clock)
        assert estimate.quality is VolQuality.OK
        assert estimate.bars == len(history)
        exact = classes.atr_ref
        rounded = THIRTY_FOUR_DIGITS.divide(Decimal(exact.numerator), Decimal(exact.denominator))
        assert rounded == estimate.atr, index
    flat = _series(REFERENCE)
    _, classes, _ = _parts(_evaluate(flat))
    clock = BarClock(exchange_now_ms=flat[-2].close_time_ms + 1, uncertainty_ms=0)
    estimate = wilder_atr(flat[:-1], timeframe=H1, clock=clock)
    assert classes.atr_ref == 10
    assert estimate.atr == Decimal(10)


# --- NIS-C00 7.0 A: size classes, flags, shapes, tolerances, the data check ----------------------


@pytest.mark.parametrize(
    ("prices", "sizes"),
    [
        pytest.param(
            ("100", "102", "97", "100.5"),
            {CandleSize.DOJI},
            id="b-at-a-tenth-of-r-and-a-quarter-bref",
        ),
        pytest.param(("100", "101", "97", "100.4"), {CandleSize.DOJI}, id="b-at-a-tenth-of-r"),
        pytest.param(("100", "101", "97", "100.41"), {CandleSize.SMALL}, id="b-above-a-tenth-of-r"),
        pytest.param(("100", "105", "95", "100.5"), {CandleSize.DOJI}, id="b-at-a-quarter-bref"),
        pytest.param(
            ("100", "105", "95", "100.51"), {CandleSize.SMALL}, id="b-above-a-quarter-bref"
        ),
        pytest.param(("100", "101", "98", "100.1"), {CandleSize.DOJI}, id="r-at-0.3-atr"),
        pytest.param(("100", "100.99", "98", "100.1"), {CandleSize.SMALL}, id="r-below-0.3-atr"),
    ],
)
def test_doji_edges(prices: Prices, sizes: set[CandleSize]) -> None:
    """DOJI: R > 0, B <= min(0.10 R, 0.25 BREF = 0.5), R >= 0.3 ATRr = 3."""
    _, classes, _ = _ok(prices)
    assert classes.sizes == frozenset(sizes)


@pytest.mark.parametrize(
    ("prices", "sizes"),
    [
        pytest.param(("100", "105", "95", "101"), {CandleSize.SMALL}, id="small-at-half-bref"),
        pytest.param(("100", "105", "95", "101.01"), set(), id="above-half-bref"),
        pytest.param(("100", "104", "98.8", "102.6"), {CandleSize.LONG}, id="long-at-both-edges"),
        pytest.param(("100", "104", "98.82", "102.59"), set(), id="long-body-below-1.3-bref"),
        pytest.param(("100", "104.01", "98.8", "102.6"), set(), id="long-body-below-half-r"),
        pytest.param(("100", "105", "95", "104"), {CandleSize.XLONG}, id="xlong-at-2-bref"),
        pytest.param(("100", "105", "95", "103.99"), set(), id="below-2-bref"),
        pytest.param(
            ("100", "105", "99", "104.5"), {CandleSize.LONG, CandleSize.XLONG}, id="long-and-xlong"
        ),
    ],
)
def test_size_class_edges(prices: Prices, sizes: set[CandleSize]) -> None:
    """SMALL: not DOJI, B <= 0.5 BREF = 1; LONG: B >= 1.3 BREF = 2.6 and B >= 0.5 R; XLONG:
    B >= 2.0 BREF = 4. The classes are predicates: a bar may meet two or none."""
    _, classes, _ = _ok(prices)
    assert classes.sizes == frozenset(sizes)


@pytest.mark.parametrize(
    ("prices", "near_high", "near_low"),
    [
        (("100", "105", "95", "103.5"), True, False),
        (("100", "105", "95", "103.49"), False, False),
        (("100", "105", "95", "96.5"), False, True),
        (("100", "105", "95", "96.51"), False, False),
    ],
)
def test_near_high_and_near_low_edges(prices: Prices, near_high: bool, near_low: bool) -> None:
    """NEARHI: H - C <= 0.15 R = 1.5; NEARLO: C - L <= 1.5."""
    _, classes, _ = _ok(prices)
    assert (classes.near_high, classes.near_low) == (near_high, near_low)


@pytest.mark.parametrize(
    ("prices", "shapes"),
    [
        pytest.param(("100", "102", "92", "102"), {CandleShape.UMBRELLA}, id="umbrella"),
        pytest.param(("100", "103", "94", "103"), {CandleShape.UMBRELLA}, id="d-at-2b"),
        pytest.param(("100", "103.01", "94", "103.01"), set(), id="d-below-2b"),
        pytest.param(("100", "103", "93", "102"), {CandleShape.UMBRELLA}, id="u-at-a-tenth-r"),
        pytest.param(("100", "103.01", "93", "102"), set(), id="u-above-a-tenth-r"),
        pytest.param(("100", "101.5", "94", "101.5"), {CandleShape.UMBRELLA}, id="r-at-0.75-atr"),
        pytest.param(("100", "101.5", "94.01", "101.5"), set(), id="r-below-0.75-atr"),
        pytest.param(("100", "100.5", "90.5", "100.5"), set(), id="a-doji-is-no-umbrella"),
        pytest.param(
            ("100", "106.4", "98.4", "98.4"), {CandleShape.INV_UMBRELLA}, id="inv-r-at-0.8"
        ),
        pytest.param(("100", "106.39", "98.4", "98.4"), set(), id="inv-r-below-0.8-above-0.75"),
        pytest.param(("100", "106", "97", "97"), {CandleShape.INV_UMBRELLA}, id="inv-u-at-2b"),
        pytest.param(("100", "106", "96.99", "96.99"), set(), id="inv-u-below-2b"),
        pytest.param(("100", "107", "97", "98"), {CandleShape.INV_UMBRELLA}, id="inv-d-at-a-tenth"),
        pytest.param(("100", "107", "96.99", "98"), set(), id="inv-d-above-a-tenth"),
    ],
)
def test_umbrella_edges(prices: Prices, shapes: set[CandleShape]) -> None:
    """UMBRELLA: D >= 2.0 B, U <= 0.10 R, D >= 0.55 R, R >= 0.75 ATRr = 7.5, not DOJI;
    INV_UMBRELLA mirrors it with R >= 0.8 ATRr = 8. D >= 0.55 R has no edge of its own: D >= 2 B
    and U <= 0.10 R already give D >= 0.6 R."""
    _, classes, _ = _ok(prices)
    assert classes.shapes == frozenset(shapes)


def test_a_doji_shaped_like_an_umbrella_is_a_doji() -> None:
    _, classes, _ = _ok(("100", "100.5", "90.5", "100.5"))
    assert classes.sizes == frozenset({CandleSize.DOJI})


@pytest.mark.parametrize(
    ("tick", "eq_tolerance", "eps_o", "buf"),
    [
        (Decimal("0.01"), Fraction(1, 2), Fraction(1, 5), Fraction(2)),
        (Decimal(5), Fraction(10), Fraction(5), Fraction(10)),
        (Decimal(1), Fraction(2), Fraction(1), Fraction(2)),
    ],
)
def test_tolerances_take_the_larger_of_ticks_and_atr(
    tick: Decimal, eq_tolerance: Fraction, eps_o: Fraction, buf: Fraction
) -> None:
    """EQ: max(2 ticks, 0.05 ATRr = 0.5); eps_o: max(tick, 0.02 ATRr = 0.2); buf: max(2 ticks,
    0.2 ATRr = 2)."""
    _, classes, _ = _ok(REFERENCE, tick=tick)
    assert (classes.eq_tolerance, classes.eps_o, classes.buf) == (eq_tolerance, eps_o, buf)


@pytest.mark.parametrize(
    ("prices", "flag"),
    [
        (("107", "108", "106", "107.5"), False),
        (("107.01", "108", "106", "107.5"), True),
        (("96.99", "98", "96", "97.5"), True),
        (("97", "98", "96", "97.5"), False),
    ],
)
def test_data_check_above_half_an_atr_jump(prices: Prices, flag: bool) -> None:
    """|O - C(t-1)| > 0.5 ATRr = 5 goes through the data check first (C06 step 3)."""
    _, classes, _ = _ok(prices)
    assert classes.data_check is flag


# --- W5-P04 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("close", "clv", "close_class"),
    [
        ("96.6", Fraction("0.33"), CloseClass.LOW),
        ("96.62", Fraction("0.331"), CloseClass.MID),
        ("103.4", Fraction("0.67"), CloseClass.HIGH),
        ("103.38", Fraction("0.669"), CloseClass.MID),
    ],
)
def test_clv_class_edges(close: str, clv: Fraction, close_class: CloseClass) -> None:
    """R = 20, opening at C(t-1) = 102 (no jump, so CLV is the close location in use):
    CLV = (C - 90) / 20; LOW <= 0.33, HIGH >= 0.67, MID between."""
    _, _, ranges = _ok(("102", "110", "90", close))
    assert ranges.clv == clv
    assert ranges.clv_tr is None
    assert ranges.close_location == clv
    assert ranges.close_class is close_class


def test_a_zero_range_bar_has_no_close_location() -> None:
    """CANON E11 wins over W5-P04's 0.5: no CLV, no close location, no close class, no
    NEARHI/NEARLO. A jump does not give one back: VSA-P0 (BATCH-2.md 'Close location') makes a
    bar with H = L ZERO_RANGE, and E11 makes that NULL canon-wide, so its measured CLV_TR 0
    (TR 2 against C(t-1) = 102, |O - C(t-1)| = 2 > 1) is not a close class. The rest is formed.
    Without a jump (O = C(t-1) = 102) nothing is measured: no CLV_TR either, TR 0."""
    anatomy, classes, ranges = _ok(("100", "100", "100", "100"))
    assert anatomy.bar_range == 0
    assert ranges.clv is None
    assert ranges.close_location is None
    assert ranges.close_class is None
    assert (classes.near_high, classes.near_low) == (None, None)
    assert classes.sizes == frozenset({CandleSize.SMALL})
    assert classes.shapes == frozenset()
    assert ranges.true_range_atr == Fraction(1, 5)
    assert ranges.clv_tr == 0
    assert ranges.range_atr == 0
    assert ranges.direction is BarDirection.DOWN
    _, _, still = _ok(("102", "102", "102", "102"))
    assert (still.clv, still.clv_tr, still.close_location, still.close_class) == (
        None,
        None,
        None,
        None,
    )
    assert still.true_range_atr == 0
    assert still.direction is BarDirection.UNCHANGED


def test_clv_tr_applies_only_above_a_tenth_of_an_atr_jump() -> None:
    """C(t-1) = 102 is below the bar's low 103: TR = 106 - 102 = 4 (not H - L = 3), TRu = 4,
    TRd = -1; CLV_TR = (105 - 102) / 4 when |O - C(t-1)| > 0.1 ATRr = 1, else None. The close
    class reads the location in use: CLV 2/3 (MID) at the edge, CLV_TR 3/4 (HIGH) above it."""
    _, _, at_edge = _ok(("103", "106", "103", "105"))
    assert at_edge.clv_tr is None
    assert at_edge.clv == Fraction(2, 3)
    assert at_edge.close_location == Fraction(2, 3)
    assert at_edge.close_class is CloseClass.MID
    _, _, above = _ok(("103.01", "106", "103", "105"))
    assert above.clv_tr == Fraction(3, 4)
    assert above.clv == Fraction(2, 3)
    assert above.close_location == Fraction(3, 4)
    assert above.close_class is CloseClass.HIGH
    assert above.true_range_atr == Fraction(2, 5)
    assert above.range_atr == Fraction(3, 10)
    assert above.true_range_up_atr == Fraction(2, 5)
    assert above.true_range_down_atr == Fraction(-1, 10)


@pytest.mark.parametrize(
    ("prices", "clv", "clv_tr", "close_class"),
    [
        pytest.param(
            ("98", "98.5", "97", "98.4"),
            Fraction(14, 15),
            Fraction(7, 25),
            CloseClass.LOW,
            id="gap-down-clv-high-clv-tr-low",
        ),
        pytest.param(
            ("103.01", "112", "103", "108.7"),
            Fraction(19, 30),
            Fraction(67, 100),
            CloseClass.HIGH,
            id="clv-tr-at-0.67",
        ),
        pytest.param(
            ("103.01", "112", "103", "108.69"),
            Fraction(569, 900),
            Fraction(669, 1000),
            CloseClass.MID,
            id="clv-tr-below-0.67",
        ),
        pytest.param(
            ("100.99", "101", "92", "95.3"),
            Fraction(11, 30),
            Fraction(33, 100),
            CloseClass.LOW,
            id="clv-tr-at-0.33",
        ),
        pytest.param(
            ("100.99", "101", "92", "95.31"),
            Fraction(331, 900),
            Fraction(331, 1000),
            CloseClass.MID,
            id="clv-tr-above-0.33",
        ),
    ],
)
def test_the_close_class_reads_clv_tr_on_a_jump_bar(
    prices: Prices, clv: Fraction, clv_tr: Fraction, close_class: CloseClass
) -> None:
    """W5-P04: "CLV_TR ... used whenever |O - C(t-1)| > 0.1 A" (here 1, every bar opens more than
    1 from C(t-1) = 102), so the close class is the class of CLV_TR, not of the raw CLV.
    Gap down: TR = 102 - 97 = 5, CLV_TR = 1.4 / 5, CLV = 1.4 / 1.5. Gap up: TR = 112 - 102 = 10,
    CLV_TR = (C - 102) / 10, CLV = (C - 103) / 9. Gap down to 92 .. 101: TR = 102 - 92 = 10,
    CLV_TR = (C - 92) / 10, CLV = (C - 92) / 9."""
    _, _, ranges = _ok(prices)
    assert ranges.clv == clv
    assert ranges.clv_tr == clv_tr
    assert ranges.close_location == clv_tr
    assert ranges.close_class is close_class


def _width(width: int) -> Prices:
    """A bar of true range ``width`` (even) around 100, closing at 100."""
    half = width // 2
    return ("99.5", str(100 + half), str(100 - half), "100")


@pytest.mark.parametrize(
    ("window", "range_pct", "range_class"),
    [
        pytest.param([4] * 4 + [16] * 16, Fraction(1, 5), RangeClass.NARROW, id="at-0.2"),
        pytest.param([4] * 5 + [16] * 15, Fraction(1, 4), RangeClass.NORMAL, id="above-0.2"),
        pytest.param([4] * 3 + [10] * 2 + [16] * 15, Fraction(1, 5), RangeClass.NARROW, id="ties"),
        pytest.param([4] * 16 + [16] * 4, Fraction(4, 5), RangeClass.WIDE, id="at-0.8"),
        pytest.param([4] * 15 + [16] * 5, Fraction(3, 4), RangeClass.NORMAL, id="below-0.8"),
    ],
)
def test_rng_pct_edges(window: list[int], range_pct: Fraction, range_class: RangeClass) -> None:
    """The evaluated true range is 10; rng_pct = (window ranges below + half those equal) / 20
    over t-20 .. t-1 (t-20 is a 4 in every case, so a window shifted onto the evaluated bar moves
    the value)."""
    priors = [_width(10)] + [_width(width) for width in window]
    _, _, ranges = _parts(_evaluate(_custom(priors, ("99.5", "105", "95", "100"))))
    assert ranges.true_range_atr is not None
    assert ranges.range_pct == range_pct
    assert ranges.range_class is range_class


@pytest.mark.parametrize(
    ("prices", "outside", "inside", "direction"),
    [
        (("100", "105.01", "94.99", "101"), True, False, BarDirection.DOWN),
        (("100", "105", "95", "101"), False, True, BarDirection.DOWN),
        (("100", "105.01", "95", "102.01"), False, False, BarDirection.UP),
        (("100", "105", "95", "102"), False, True, BarDirection.UNCHANGED),
    ],
)
def test_outside_inside_and_direction(
    prices: Prices, outside: bool, inside: bool, direction: BarDirection
) -> None:
    """OUTSIDE: H > 105 and L < 95; INSIDE: H <= 105 and L >= 95; direction against 102."""
    _, _, ranges = _ok(prices)
    assert (ranges.outside, ranges.inside, ranges.direction) == (outside, inside, direction)


def test_taker_net_reads_base_volumes_and_a_zero_volume_voids_it_only() -> None:
    """net = 2 x 7 / 10 - 1 = 0.4 from the base volumes (the quote ones, 1000 and 679, would give
    another value); a zero volume gives None and leaves every other output formed."""
    _, _, ranges = _parts(_evaluate(_series(REFERENCE, flow=("10", "7"))))
    assert ranges.taker_net == Fraction(2, 5)
    result = _evaluate(_series(("101", "106", "97", "104"), flow=("0", "0")))
    anatomy, classes, quiet = _parts(result)
    assert quiet.taker_net is None
    assert quiet.clv == Fraction(7, 9)
    assert classes.sizes == frozenset()
    assert anatomy.body == 3
    silent = [
        replace(bar, volume=Decimal(0), taker_buy_volume=Decimal(0)) for bar in _series(REFERENCE)
    ]
    silent[-1] = _kline(PRIOR, REFERENCE)
    _, _, formed = _parts(_evaluate(silent))
    assert formed.taker_net == Fraction(1, 5)


@pytest.mark.parametrize(
    ("flow", "net"),
    [
        pytest.param(("10", "11"), None, id="above-the-volume"),
        pytest.param(("10", "10.000001"), None, id="just-above-the-volume"),
        pytest.param(("10", "10"), Fraction(1), id="all-bought"),
        pytest.param(("10", "0"), Fraction(-1), id="none-bought"),
    ],
)
def test_a_taker_buy_volume_above_the_volume_voids_the_taker_net(
    flow: tuple[str, str], net: Fraction | None
) -> None:
    """Review r3b: the Candle validation (Phase 3, not edited here) lets a taker-buy volume exceed
    the volume, and such a bar gave 2 x 11 / 10 - 1 = 1.2, an impossible imbalance reported as EXACT
    DATA. It voids the taker net only: the other outputs are formed. The valid range is -1 .. 1."""
    _, classes, ranges = _parts(_evaluate(_series(REFERENCE, flow=flow)))
    assert ranges.taker_net == net
    assert ranges.clv == Fraction(7, 10)
    assert classes.atr_ref == 10


def test_a_deque_input_gives_the_same_primitives() -> None:
    """Review r3b: ``_series_head`` sliced its input, and a ``collections.deque`` (the store of
    ``regime_v1.BarSeries``) takes integer indexes only, so the primitives raised TypeError on
    it."""
    bars = _walk(9, 40)
    for index in (PRIOR, 30, 39):
        expected = _evaluate(bars, index)
        assert expected.state is BarState.OK
        assert _evaluate(deque(bars), index) == expected


def test_a_zero_reference_scale_gives_no_size_class_or_shape() -> None:
    """Flat bars before: ATRr 0 and BREF 0, so no class, no shape and no value in ATR units.
    Bodiless bars of range 10 before: ATRr 10 but BREF 0, so no class and no shape."""
    flat: Prices = ("100", "100", "100", "100")
    _, classes, ranges = _parts(_evaluate(_custom([flat] * PRIOR, ("100", "101", "99", "100.5"))))
    assert (classes.atr_ref, classes.body_ref) == (Fraction(0), Fraction(0))
    assert (classes.sizes, classes.shapes) == (None, None)
    assert ranges.range_atr is None
    assert ranges.true_range_atr is None
    assert ranges.true_range_up_atr is None
    assert ranges.true_range_down_atr is None
    assert ranges.clv == Fraction(3, 4)
    assert ranges.range_pct == 1
    assert classes.eq_tolerance == Fraction(1, 50)
    bodiless: Prices = ("100", "105", "95", "100")
    _, scaled, scaled_ranges = _parts(
        _evaluate(_custom([bodiless] * PRIOR, ("100", "101", "99", "100.5")))
    )
    assert (scaled.atr_ref, scaled.body_ref) == (Fraction(10), Fraction(0))
    assert (scaled.sizes, scaled.shapes) == (None, None)
    assert scaled_ranges.range_atr == Fraction(1, 5)


# --- data hygiene -------------------------------------------------------------------------------


def test_warm_up_is_insufficient_until_twenty_one_prior_bars() -> None:
    _void(_evaluate(_series(REFERENCE, prior=PRIOR - 1)), BarState.INSUFFICIENT, PRIOR)
    _void(_evaluate(_series(REFERENCE, prior=0)), BarState.INSUFFICIENT, 1)
    assert _evaluate(_series(REFERENCE)).state is BarState.OK
    later_start = [_kline(index, REFERENCE) for index in range(5, 5 + PRIOR)]
    _void(_evaluate(later_start), BarState.INSUFFICIENT, PRIOR)
    _void(_evaluate([_kline(0, REFERENCE), *later_start]), BarState.UNKNOWN, PRIOR)


def _without(length: int, *missing: int) -> list[Candle]:
    return [_kline(index, REFERENCE) for index in range(length) if index not in missing]


def test_a_gap_inside_the_span_is_unknown_and_the_clean_count_stops_at_it() -> None:
    """Evaluated bar 79: a gap at 58 (its 21st predecessor) voids it; a gap at 57 does not."""
    _void(_evaluate(_without(80, 70)), BarState.UNKNOWN, 9)
    _void(_evaluate(_without(80, 58)), BarState.UNKNOWN, 21)
    older = _evaluate(_without(80, 57))
    assert older.state is BarState.OK
    assert older.clean_bars == 22
    assert _evaluate(_without(80, 70), 69).clean_bars == 70
    assert _evaluate(_without(80)).clean_bars == 80


def test_fifty_clean_bars_clear_the_entry_rule() -> None:
    """NIS-C00: new entries need 50 clean bars after a gap."""
    assert MIN_CLEAN_BARS == 50
    short = _evaluate(_without(80, 30))
    assert (short.state, short.clean_bars, short.clean_for_entries) == (BarState.OK, 49, False)
    enough = _evaluate(_without(80, 29))
    assert (enough.state, enough.clean_bars, enough.clean_for_entries) == (BarState.OK, 50, True)
    assert _evaluate(_series(REFERENCE)).clean_for_entries is False


def test_forming_mixed_and_absent_bars_are_unknown() -> None:
    bars = _series(REFERENCE)
    _void(_evaluate([*bars[:-1], replace(bars[-1], closed=False)]), BarState.UNKNOWN, 0)
    forming = list(bars)
    forming[-6] = replace(forming[-6], closed=False)
    _void(_evaluate(forming), BarState.UNKNOWN, 5)
    other = list(bars)
    other[-4] = replace(other[-4], symbol="BTCUSDT")
    _void(_evaluate(other), BarState.UNKNOWN, 3)
    mark = list(bars)
    mark[-8] = replace(mark[-8], kind=CandleKind.MARK)
    _void(_evaluate(mark), BarState.UNKNOWN, 7)
    minute = list(bars)
    minute[-10] = _kline(PRIOR - 9, REFERENCE, timeframe=Timeframe.M1)
    _void(_evaluate(minute), BarState.UNKNOWN, 9)
    half_past = _kline(PRIOR - 2, REFERENCE, timeframe=Timeframe.M1, offset_ms=30 * MINUTE_MS)
    between = [*bars[:-2], half_past, *bars[-2:]]
    _void(_evaluate(between), BarState.UNKNOWN, 2)
    marks = [replace(bar, kind=CandleKind.MARK) for bar in bars]
    _void(_evaluate(marks), BarState.UNKNOWN, 0)
    _void(_evaluate(bars, PRIOR + 1), BarState.UNKNOWN, 0)
    _void(bar_primitives([], H1, BASE_MS, tick=TICK), BarState.UNKNOWN, 0)
    _void(bar_primitives(bars, Timeframe.H4, bars[-1].open_time_ms, tick=TICK), BarState.UNKNOWN, 0)
    assert _evaluate(bars).state is BarState.OK


def test_bad_arguments_are_refused() -> None:
    bars = _series(REFERENCE)
    moment = bars[-1].open_time_ms
    flag = True
    with pytest.raises(TypeError, match=r"Timeframe"):
        bar_primitives(bars, "1h", moment, tick=TICK)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"int"):
        bar_primitives(bars, H1, flag, tick=TICK)
    with pytest.raises(ValueError, match=r"int"):
        bar_primitives(bars, H1, float(moment), tick=TICK)  # type: ignore[arg-type]
    for tick in (Decimal(0), Decimal("-0.01"), Decimal("NaN"), "0.01", 1):
        with pytest.raises(ValueError, match=r"tick"):
            bar_primitives(bars, H1, moment, tick=tick)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"Candle"):
        bar_primitives([*bars, "bar"], H1, moment, tick=TICK)  # type: ignore[list-item]
    for unordered in (
        [*bars[:-2], bars[-1], bars[-2]],
        [*bars, bars[-1]],
        [*bars, _kline(PRIOR + 3, REFERENCE), _kline(PRIOR + 2, REFERENCE)],
    ):
        with pytest.raises(ValueError, match=r"ascending"):
            bar_primitives(unordered, H1, moment, tick=TICK)


# --- leakage canary -----------------------------------------------------------------------------


def test_bars_after_the_evaluated_bar_change_nothing() -> None:
    bars = _walk(7, 60)
    for index in (PRIOR, 30, 45, 58):
        head = bars[: index + 1]
        expected = _evaluate(head, index)
        assert expected.state is BarState.OK
        tails = [
            [_kline(index + 1, ("50", "500", "1", "2"), flow=("0", "0"))],
            [replace(_kline(index + 1, ("100", "900", "1", "800")), closed=False)],
            [
                replace(_kline(index + 1, REFERENCE), symbol="BTCUSDT"),
                replace(_kline(index + 3, REFERENCE), kind=CandleKind.MARK),
            ],
            [_kline(index + 1, REFERENCE, timeframe=Timeframe.M1)],
            bars[index + 1 :],
            [replace(bar, high=bar.high * 3, volume=Decimal(0)) for bar in bars[index + 1 :]],
        ]
        for tail in tails:
            assert _evaluate([*head, *tail], index) == expected, index


# --- the product against the independent reference ----------------------------------------------


def _ref(bar: Candle) -> RefKline:
    return RefKline(
        series=(bar.symbol, bar.kind.value, bar.timeframe.value),
        open_ms=bar.open_time_ms,
        length_ms=bar.timeframe.milliseconds,
        open=Fraction(str(bar.open)),
        high=Fraction(str(bar.high)),
        low=Fraction(str(bar.low)),
        close=Fraction(str(bar.close)),
        volume=Fraction(str(bar.volume)),
        taker_buy=Fraction(str(bar.taker_buy_volume)),
        closed=bar.closed,
    )


def _plain(value: object) -> object:
    """Enums by value and member sets as sorted value tuples, as the reference spells them."""
    if isinstance(value, frozenset):
        return tuple(sorted(member.value for member in value))
    if isinstance(value, StrEnum):
        return value.value
    return value


def _flat(result: BarPrimitives) -> dict[str, object]:
    row: dict[str, object] = dict.fromkeys(PRIMITIVE_KEYS)
    parts: list[CandleAnatomy | CandleClasses | BarRanges | None] = [
        result.anatomy,
        result.classes,
        result.ranges,
    ]
    for part in parts:
        if part is not None:
            row.update({field.name: _plain(getattr(part, field.name)) for field in fields(part)})
    row["state"] = result.state.value
    row["clean_bars"] = result.clean_bars
    row["clean_for_entries"] = result.clean_for_entries
    return row


def test_the_compared_keys_are_every_output_field() -> None:
    names = [
        field.name for field in (*fields(CandleAnatomy), *fields(CandleClasses), *fields(BarRanges))
    ]
    assert sorted(names) == sorted(PRIMITIVE_KEYS)
    assert len(set(names)) == len(names)


def _rough(seed: int, length: int) -> list[Candle]:
    """``_walk`` with hygiene faults after bar 30: fixed ones (a gap at 40, a forming bar at 55, a
    taker-buy volume above the volume at 65, a foreign symbol at 70, a mark-price bar at 85, a 1m
    bar after 95) and rare drawn ones."""
    draws = _draws(seed + 1000)
    bars: list[Candle] = []
    for index, bar in enumerate(_walk(seed, length)):
        roll = next(draws) % 200 if index > 30 else 200
        if index == 40 or roll < 3:
            continue
        kept = bar
        if index == 55 or roll in {3, 4}:
            kept = replace(bar, closed=False)
        elif index == 70 or roll in {5, 6}:
            kept = replace(bar, symbol="BTCUSDT")
        elif index == 85 or roll in {7, 8}:
            kept = replace(bar, kind=CandleKind.MARK)
        elif index == 65 or roll in {11, 12}:
            kept = replace(bar, taker_buy_volume=bar.volume + 1)
        bars.append(kept)
        if index == 95 or roll in {9, 10}:
            minute = (str(bar.open), str(bar.high), str(bar.low), str(bar.close))
            bars.append(_kline(index, minute, timeframe=Timeframe.M1, offset_ms=30 * MINUTE_MS))
    return bars


def test_product_equals_the_reference_on_generated_series() -> None:
    states: set[BarState] = set()
    for seed, tick in ((1, "0.05"), (2, "0.05"), (3, "1"), (4, "0.01")):
        bars = _rough(seed, 110)
        refs = [_ref(bar) for bar in bars]
        unit = Decimal(tick)
        for index in range(113):
            moment = BASE_MS + index * HOUR_MS
            result = bar_primitives(bars, H1, moment, tick=unit)
            expected = reference_bar_primitives(refs, H1.value, moment, Fraction(unit))
            assert _flat(result) == expected, (seed, index)
            states.add(result.state)
    assert states == set(BarState)
