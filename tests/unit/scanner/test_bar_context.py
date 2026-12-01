"""OP7-C knowledge part 6: the NIS-C01 context gates (zero-weight DATA).

BATCH-3.md 7.0 B (lines 654-660), primary T1, read at the evaluated bar s from the closed bars up
to s-1 only: CTX_DN and CTX_UP, the EXT components (RSI14 >= 70 / <= 30, (C - EMA20) / ATRr >= 2 /
<= -2) with the 50-bar high and low, RANGE (ER20 < 0.30 and neither CTX) with the 0.25 ATRr edge,
and the major trend from the last completed higher-timeframe bar (15m and 1h -> 4h, 4h -> 1d; 1d
reads UNKNOWN). Hand goldens at every threshold edge, the indicator seeds, the declared windows and
their prefix rule, the data hygiene, a leakage canary, ATRr against ``bar_primitives`` and the
product against the independent reference (``oracles.scan_reference.reference_bar_context``) on
generated series.

Unless a test says otherwise a series is built from closes by ``_closes``: each bar opens at the
close before, its range is the span (10) and holds both closes, so every true range is exactly the
span and ATRr equals it whatever the closes do (no step is wider than the span).

UNRUN-PENDING-LINUX: these tests run on the Linux legs only (no test runs on the Windows host).

Mutations (listed for the Linux leg, not run here); each must turn the named nodes RED:
* '<=' to '<' at -1.0 ATRr: test_the_move_edge_at_one_atr[dn-at-minus-one]; '>=' to '>' at +1.0:
  test_the_move_edge_at_one_atr[up-at-plus-one].
* the EMA20 side dropped (CTX without C[s-1] < EMA20, or > EMA20):
  test_the_ema20_side_decides_the_context[dn-close-on-ema],
  test_the_ema20_side_decides_the_context[up-close-on-ema].
* RSI seeded with the first change instead of the means of the first 14:
  test_rsi_edges[rsi-at-70], test_rsi_edges[rsi-at-30].
* ER over 19 bars: test_efficiency_edges[er-at-0.30].
* the forming higher-timeframe bar read (h the 4h bar holding s, not the last completed one):
  test_the_forming_htf_bar_is_never_read.
* 4h mapped to 4h: test_the_major_timeframe_mapping[4h-reads-1d].
* the deque slice restored in ``_series_head`` (``bars[:count]``):
  test_a_deque_input_gives_the_same_context (and the deque tests of test_bar_primitives.py and
  test_donchian_break.py).
* taker_net unbounded (no taker-buy <= volume check): test_bar_primitives.py
  test_a_taker_buy_volume_above_the_volume_voids_the_taker_net.
"""

from collections import deque
from collections.abc import Iterator, Sequence
from dataclasses import fields, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.scanner.oracles.scan_reference import (
    CONTEXT_KEYS,
    MAJOR_KEYS,
    RefKline,
    reference_bar_context,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.scan_features import (
    ATR_WINDOW_BARS,
    BAR_CONTEXT_VERSION,
    CONTEXT_MIN_BARS,
    CONTEXT_WINDOW_BARS,
    MAJOR_MIN_BARS,
    MAJOR_TIMEFRAME,
    MAJOR_WINDOW_BARS,
    BarContext,
    ContextValues,
    MajorReading,
    bar_context,
    bar_primitives,
)
from trader_domain.scan_vocab import BarState, ExtensionArm, MajorTrend, MarketContext, ValueLabel

M1: Final = Timeframe.M1
M15: Final = Timeframe.M15
H1: Final = Timeframe.H1
H4: Final = Timeframe.H4
D1: Final = Timeframe.D1
HOUR_MS: Final = H1.milliseconds
BASE_MS: Final = 20_740 * D1.milliseconds
"""A UTC day boundary (2026-10-14): the 15m, 1h, 4h and 1d buckets all start on it."""
SYMBOL: Final = "ALTUSDT"
TICK: Final = Decimal("0.01")
NO_HTF: Final[tuple[Candle, ...]] = ()
H_OPEN_MS: Final = BASE_MS + 15 * H4.milliseconds
"""The 4h bar 15 (60h .. 64h): the last completed one at s = 64h .. 67h."""
LAG_TAIL: Final = ("23.5", "148", "73.5", "110.75")
"""After flat 100 closes: EMA50 97, 99, 98, 98.5 (each deviation is a multiple of 25.5 = 51 / 2,
so every EMA50 step is a whole or half number)."""

Prices = tuple[Decimal, Decimal, Decimal, Decimal]


def _bar(timeframe: Timeframe, index: int, prices: Prices, *, closed: bool = True) -> Candle:
    """A REST trade candle of ALTUSDT: bar ``index`` of ``timeframe`` counted from BASE_MS."""
    open_, high, low, close = prices
    start = BASE_MS + index * timeframe.milliseconds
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
        volume=Decimal(10),
        quote_volume=Decimal(1000),
        trades=1,
        taker_buy_volume=Decimal(6),
        taker_buy_quote_volume=Decimal(600),
        closed=closed,
    )


def _level(text: str) -> Prices:
    """A bar with all four prices at ``text``."""
    price = Decimal(text)
    return (price, price, price, price)


def _path(start: str, steps: Sequence[str]) -> list[Decimal]:
    """``start``, then each close the step after the one before."""
    closes = [Decimal(start)]
    for step in steps:
        closes.append(closes[-1] + Decimal(step))
    return closes


def _closes(
    closes: Sequence[Decimal], *, span: str = "10", timeframe: Timeframe = H1, first: int = 0
) -> list[Candle]:
    """One bar per close from bar ``first`` on. A bar opens at the close before (the first at its
    own close) and its range is ``span``, centred on both closes, so its true range is the span."""
    width = Decimal(span)
    bars: list[Candle] = []
    previous = closes[0]
    for offset, close in enumerate(closes):
        assert abs(close - previous) <= width
        low = min(previous, close) - (width - abs(close - previous)) / 2
        bars.append(_bar(timeframe, first + offset, (previous, low + width, low, close)))
        previous = close
    return bars


def _flat(count: int, *, first: int = 0, timeframe: Timeframe = H1) -> list[Candle]:
    """``count`` bars (100, 105, 95, 100)."""
    return _closes([Decimal(100)] * count, timeframe=timeframe, first=first)


def _htf(closes: Sequence[Decimal], *, last: int = 15, timeframe: Timeframe = H4) -> list[Candle]:
    """Higher-timeframe bars ending at bar ``last``; each opens at the close before and reaches 1
    beyond both closes."""
    first = last - len(closes) + 1
    bars: list[Candle] = []
    previous = closes[0]
    for offset, close in enumerate(closes):
        high, low = max(previous, close) + 1, min(previous, close) - 1
        bars.append(_bar(timeframe, first + offset, (previous, high, low, close)))
        previous = close
    return bars


def _tail(texts: Sequence[str], flat: int) -> list[Decimal]:
    return [Decimal(100)] * flat + [Decimal(text) for text in texts]


def _read(
    bars: Sequence[Candle],
    htf: Sequence[Candle] = NO_HTF,
    *,
    at: int | None = None,
    timeframe: Timeframe = H1,
) -> BarContext:
    """The context at bar ``at`` of ``timeframe`` (default: the bar after the last one given)."""
    moment = bars[-1].open_time_ms + timeframe.milliseconds
    if at is not None:
        moment = BASE_MS + at * timeframe.milliseconds
    return bar_context(bars, timeframe, moment, htf_bars=htf)


def _values(result: BarContext) -> ContextValues:
    assert result.state is BarState.OK
    assert result.values is not None
    return result.values


# --- the record and one full reading ---------------------------------------------------------


def test_the_record_is_versioned_exact_data() -> None:
    result = _read(_flat(50))
    assert result.version == BAR_CONTEXT_VERSION == "bar-context/1"
    assert result.label is ValueLabel.EXACT


def test_a_flat_series_is_a_range_with_every_value_exact() -> None:
    """50 bars (100, 105, 95, 100): ATRr 10, no move, EMA20 100, no RSI (no close changed), ER 0
    (zero path), 50-bar high 105 and low 95, the close 0.5 ATRr from both, edge tolerance 2.5. No
    higher-timeframe input: the major trend is UNKNOWN at h, the 4h bar before the one holding s
    (s = 50h, h = 44h)."""
    result = _read(_flat(50))
    assert result == BarContext(
        open_time_ms=BASE_MS + 50 * HOUR_MS,
        state=BarState.OK,
        clean_bars=50,
        values=ContextValues(
            atr_ref=Fraction(10),
            close=Fraction(100),
            move_atr=Fraction(0),
            ema20=Fraction(100),
            ema_gap_atr=Fraction(0),
            rsi14=None,
            efficiency=Fraction(0),
            high_50=Fraction(105),
            low_50=Fraction(95),
            top_distance_atr=Fraction(1, 2),
            bottom_distance_atr=Fraction(1, 2),
            edge_tolerance=Fraction(5, 2),
            context=MarketContext.RANGE,
            ext_up=frozenset(),
            ext_down=frozenset(),
        ),
        major=MajorReading(
            timeframe=H4,
            open_time_ms=BASE_MS + 44 * HOUR_MS,
            state=BarState.UNKNOWN,
            clean_bars=0,
            close=None,
            ema50=None,
            ema50_before=None,
            trend=None,
        ),
    )


def test_a_flat_window_has_no_value_in_atr_units() -> None:
    """Bars with H = L = C: ATRr 0, so no move, gap or edge distance in ATR units and no CTX; the
    zero path gives ER 0, so RANGE."""
    still = [_bar(H1, index, _level("100")) for index in range(50)]
    values = _values(_read(still))
    assert (values.atr_ref, values.edge_tolerance) == (Fraction(0), Fraction(0))
    assert (values.move_atr, values.ema_gap_atr) == (None, None)
    assert (values.top_distance_atr, values.bottom_distance_atr) == (None, None)
    assert values.context is MarketContext.RANGE
    assert (values.ext_up, values.ext_down) == (frozenset(), frozenset())


# --- CTX (T1): the move and the EMA20 side ---------------------------------------------------


@pytest.mark.parametrize(
    ("steps", "move", "context"),
    [
        pytest.param(
            ("-1", "-1", "-2", "-1", "-2", "-1", "-2"),
            Fraction(-1),
            MarketContext.CTX_DN,
            id="dn-at-minus-one",
        ),
        pytest.param(
            ("-1", "-1", "-2", "-1", "-2", "-1", "-1.99"),
            Fraction(-999, 1000),
            MarketContext.NEITHER,
            id="dn-above-minus-one",
        ),
        pytest.param(
            ("1", "1", "2", "1", "2", "1", "2"),
            Fraction(1),
            MarketContext.CTX_UP,
            id="up-at-plus-one",
        ),
        pytest.param(
            ("1", "1", "2", "1", "2", "1", "1.99"),
            Fraction(999, 1000),
            MarketContext.NEITHER,
            id="up-below-plus-one",
        ),
    ],
)
def test_the_move_edge_at_one_atr(
    steps: tuple[str, ...], move: Fraction, context: MarketContext
) -> None:
    """C[s-8] = 100 after flat bars, then seven steps: (C[s-1] - C[s-8]) / 10. The close is on the
    far side of EMA20 (a mean of closes nearer 100), and the monotone move gives ER 1, so a move
    short of the edge reads NEITHER."""
    values = _values(_read(_closes(_path("100", ["0"] * 49 + list(steps)))))
    assert values.move_atr == move
    assert values.efficiency == 1
    assert values.context is context


@pytest.mark.parametrize(
    ("start", "steps", "context"),
    [
        pytest.param(
            "80",
            ("10.5", "11.5", "12.5", "-18", "-9.5", "0", "0", "0", "0", "0"),
            MarketContext.RANGE,
            id="dn-close-on-ema",
        ),
        pytest.param(
            "80",
            ("10.5", "11.5", "12.5", "-18", "-9.5", "0", "0", "0", "0", "-0.01"),
            MarketContext.CTX_DN,
            id="dn-close-below-ema",
        ),
        pytest.param(
            "120",
            ("-10.5", "-11.5", "-12.5", "18", "9.5", "0", "0", "0", "0", "0"),
            MarketContext.RANGE,
            id="up-close-on-ema",
        ),
        pytest.param(
            "120",
            ("-10.5", "-11.5", "-12.5", "18", "9.5", "0", "0", "0", "0", "0.01"),
            MarketContext.CTX_UP,
            id="up-close-above-ema",
        ),
    ],
)
def test_the_ema20_side_decides_the_context(
    start: str, steps: tuple[str, ...], context: MarketContext
) -> None:
    """Span 20 (ATRr 20). After 53 flat closes at 80 the deviations 10.5, 21, 31.5, 10.5 (each a
    multiple of 10.5 = 21 / 2) move EMA20 to 81, 83, 86, 87 exactly, and the closes stay at 87:
    C[s-1] = EMA20[s-1] = 87 with C[s-8] = 114.5, a move of -27.5 / 20 = -1.375 ATRr. A close equal
    to EMA20 is not below it, so the context is not CTX_DN (ER 7 / 62: RANGE); one tick lower it is.
    The mirror from 120 gives EMA20 113 and a move of +1.375."""
    values = _values(_read(_closes(_path(start, ["0"] * 52 + list(steps)), span="20")))
    assert values.context is context
    if steps[-1] == "0":
        assert values.ema20 == values.close
        assert values.ema20 == (87 if start == "80" else 113)
        assert values.move_atr == (Fraction(-11, 8) if start == "80" else Fraction(11, 8))
        assert values.efficiency == Fraction(7, 62)


def test_a_ctx_is_never_a_range() -> None:
    """ER20 = 11 / 151 (thirteen 5-point swings, then seven steps of -1.5) is below 0.30, but the
    move is -10.5 / 10 and the close 94.5 is below EMA20: CTX_DN, not RANGE."""
    values = _values(
        _read(_closes(_path("100", ["0"] * 29 + ["5", "-5"] * 6 + ["5"] + ["-1.5"] * 7)))
    )
    assert values.efficiency == Fraction(11, 151)
    assert values.move_atr == Fraction(-21, 20)
    assert values.close < values.ema20
    assert values.context is MarketContext.CTX_DN


def test_ema20_is_seeded_by_the_mean_of_its_first_twenty_closes() -> None:
    """The window is the 50 closes 100, 101 .. 119, then 119 thirty times: the seed is the mean
    109.5 (TA-Lib's documented seed, not the first close), then 30 steps of weight 2 / 21."""
    values = _values(_read(_closes(_path("100", ["1"] * 19 + ["0"] * 30))))
    assert values.ema20 == Fraction(119) - Fraction(19, 2) * Fraction(19, 21) ** 30


# --- EXT components --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("steps", "rsi", "ext_up", "ext_down"),
    [
        pytest.param(
            ["1"] * 7 + ["-1"] * 3 + ["0"] * 39,
            Fraction(70),
            {ExtensionArm.RSI},
            set(),
            id="rsi-at-70",
        ),
        pytest.param(
            ["0.99"] + ["1"] * 6 + ["-1"] * 3 + ["0"] * 39,
            Fraction(69900, 999),
            set(),
            set(),
            id="rsi-below-70",
        ),
        pytest.param(
            ["-1"] * 7 + ["1"] * 3 + ["0"] * 39,
            Fraction(30),
            set(),
            {ExtensionArm.RSI},
            id="rsi-at-30",
        ),
        pytest.param(
            ["-0.99"] + ["-1"] * 6 + ["1"] * 3 + ["0"] * 39,
            Fraction(30000, 999),
            set(),
            set(),
            id="rsi-above-30",
        ),
    ],
)
def test_rsi_edges(
    steps: list[str], rsi: Fraction, ext_up: set[ExtensionArm], ext_down: set[ExtensionArm]
) -> None:
    """50 closes, 49 changes. Seed: the means of the first 14 gains and losses (7 and 3 points,
    then 0.99 for one of the 7, or the mirror), then 35 unchanged closes scale both by (13 / 14)^35
    and keep their ratio: RSI = 100 x 7 / 10 = 70, 100 x 6.99 / 9.99, 30, 100 x 3 / 9.99. Seeded
    with the first change alone the 70 case would read about 80. The close stays within 0.001 ATRr
    of EMA20, so no EMA_GAP."""
    values = _values(_read(_closes(_path("100", steps))))
    assert values.rsi14 == rsi
    assert values.ext_up == frozenset(ext_up)
    assert values.ext_down == frozenset(ext_down)


_GAP_HISTORY: Final = (Decimal(1000), Decimal(1016), Decimal(984), Decimal(1000))
"""A bar of true range 32 at 1000: ATRr 32, EMA20 1000 before the evaluated window's last bar."""


@pytest.mark.parametrize(
    ("last", "ext_up", "ext_down", "context"),
    [
        pytest.param(
            ("1000", "1081", "984", "1081"),
            {ExtensionArm.RSI, ExtensionArm.EMA_GAP},
            set(),
            MarketContext.CTX_UP,
            id="gap-at-plus-two",
        ),
        pytest.param(
            ("1000", "1080.99", "984", "1080.99"),
            {ExtensionArm.RSI},
            set(),
            MarketContext.CTX_UP,
            id="gap-below-plus-two",
        ),
        pytest.param(
            ("1000", "1016", "919", "919"),
            set(),
            {ExtensionArm.RSI, ExtensionArm.EMA_GAP},
            MarketContext.CTX_DN,
            id="gap-at-minus-two",
        ),
        pytest.param(
            ("1000", "1016", "919.01", "919.01"),
            set(),
            {ExtensionArm.RSI},
            MarketContext.CTX_DN,
            id="gap-above-minus-two",
        ),
    ],
)
def test_the_ema_gap_edges(
    last: tuple[str, str, str, str],
    ext_up: set[ExtensionArm],
    ext_down: set[ExtensionArm],
    context: MarketContext,
) -> None:
    """49 bars (1000, 1016, 984, 1000), then s-1 closing 81 away with true range 97: ATRr = (13 x
    32 + 97) / 14 = 513 / 14, EMA20 = 1000 + 2 / 21 x 81, so (C - EMA20) / ATRr = (19 / 21 x 81) x
    14 / 513 = 2 exactly; one tick less gives 1.9998. The only change of the window is that last
    one, so RSI14 is 100 (or 0) and its component is met on that side too."""
    bars = [_bar(H1, index, _GAP_HISTORY) for index in range(49)]
    open_, high, low, close = (Decimal(text) for text in last)
    bars.append(_bar(H1, 49, (open_, high, low, close)))
    values = _values(_read(bars))
    assert values.ext_up == frozenset(ext_up)
    assert values.ext_down == frozenset(ext_down)
    assert values.context is context


def test_the_gap_edge_bar_gives_every_value_exactly() -> None:
    bars = [_bar(H1, index, _GAP_HISTORY) for index in range(49)]
    bars.append(_bar(H1, 49, (Decimal(1000), Decimal(1081), Decimal(984), Decimal(1081))))
    assert _values(_read(bars)) == ContextValues(
        atr_ref=Fraction(513, 14),
        close=Fraction(1081),
        move_atr=Fraction(42, 19),
        ema20=Fraction(7054, 7),
        ema_gap_atr=Fraction(2),
        rsi14=Fraction(100),
        efficiency=Fraction(1),
        high_50=Fraction(1081),
        low_50=Fraction(984),
        top_distance_atr=Fraction(0),
        bottom_distance_atr=Fraction(1358, 513),
        edge_tolerance=Fraction(513, 56),
        context=MarketContext.CTX_UP,
        ext_up=frozenset({ExtensionArm.RSI, ExtensionArm.EMA_GAP}),
        ext_down=frozenset(),
    )


def test_the_fifty_bar_extremes_are_the_fifty_bars_before_s() -> None:
    """s = 60: s-51 is bar 9 and s-50 bar 10. A wider bar 9 changes nothing; a wider bar 10 sets
    the 50-bar high and low."""
    bars = _flat(60)
    bars[9] = _bar(H1, 9, (Decimal(100), Decimal(130), Decimal(70), Decimal(100)))
    values = _values(_read(bars))
    assert (values.high_50, values.low_50) == (Fraction(105), Fraction(95))
    bars[10] = _bar(H1, 10, (Decimal(100), Decimal(120), Decimal(80), Decimal(100)))
    values = _values(_read(bars))
    assert (values.high_50, values.low_50) == (Fraction(120), Fraction(80))


# --- RANGE ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first_up", "efficiency", "context"),
    [
        pytest.param("0.5", Fraction(3, 10), MarketContext.NEITHER, id="er-at-0.30"),
        pytest.param("0.49", Fraction(299, 999), MarketContext.RANGE, id="er-below-0.30"),
    ],
)
def test_efficiency_edges(first_up: str, efficiency: Fraction, context: MarketContext) -> None:
    """The last 20 changes are thirteen of +0.5 (the first may be +0.49) and seven of -0.5: ER20 =
    3 / 10 (not below 0.30: no RANGE) or 2.99 / 9.99. The change before them is -0.5, so ER over
    19 bars (5 / 19) or 21 bars (5 / 21) would read RANGE at the edge. The move is -3.5 / 10: no
    CTX."""
    steps = ["0"] * 27 + ["0.5", "-0.5", first_up] + ["0.5"] * 12 + ["-0.5"] * 7
    values = _values(_read(_closes(_path("100", steps))))
    assert values.efficiency == efficiency
    assert values.move_atr == Fraction(-7, 20)
    assert values.context is context


def test_range_edges_are_within_a_quarter_atr_of_the_extremes() -> None:
    """50-bar high 105, low 95, ATRr 10: a pattern's high counts at the top edge within 2.5 of 105
    on either side, its low at the bottom edge within 2.5 of 95."""
    values = _values(_read(_flat(50)))
    assert values.edge_tolerance == Fraction(5, 2)
    for price, edge in (("107.5", True), ("107.51", False), ("102.5", True), ("102.49", False)):
        assert values.at_top_edge(Decimal(price)) is edge, price
    for price, edge in (("92.5", True), ("92.49", False), ("97.5", True), ("97.51", False)):
        assert values.at_bottom_edge(Decimal(price)) is edge, price
    for bad in ("107.5", 107.5, Decimal("NaN"), Decimal(-1)):
        with pytest.raises(ValueError, match=r"pattern_high"):
            values.at_top_edge(bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match=r"pattern_low"):
            values.at_bottom_edge(bad)  # type: ignore[arg-type]


# --- the major trend -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tail", "ema50", "trend"),
    [
        pytest.param(
            ("74.5", "73.5", "149"), Fraction(100), MajorTrend.MAJ_FLAT, id="up-ema-back-at-h-3"
        ),
        pytest.param(
            ("74.5", "73.5", "149.01"),
            Fraction(255001, 2550),
            MajorTrend.MAJ_UP,
            id="up-ema-just-rising",
        ),
        pytest.param(
            ("125.5", "126.5", "51"), Fraction(100), MajorTrend.MAJ_FLAT, id="dn-ema-back-at-h-3"
        ),
        pytest.param(
            ("125.5", "126.5", "50.99"),
            Fraction(254999, 2550),
            MajorTrend.MAJ_DN,
            id="dn-ema-just-falling",
        ),
        pytest.param(
            ("151", "127.5", "77.5"), Fraction(102), MajorTrend.MAJ_FLAT, id="rising-close-below"
        ),
        pytest.param(
            ("49", "72.5", "122.5"), Fraction(98), MajorTrend.MAJ_FLAT, id="falling-close-above"
        ),
    ],
)
def test_major_trend_edges(tail: tuple[str, str, str], ema50: Fraction, trend: MajorTrend) -> None:
    """68 flat 4h closes at 100 (EMA50 100 at h-3), then three closes whose deviations are
    multiples of 25.5: EMA50 99, 98, 100 (back at its h-3 level: not rising, although C[h] = 149
    is above it), or 100 + 0.02 / 51 one cent higher; the mirror; EMA50 102, 103, 102 rising with
    the close 77.5 below it; 98, 97, 98 falling with the close 122.5 above it."""
    major = _read(_flat(60, first=4), _htf(_tail(tail, 68))).major
    assert major == MajorReading(
        timeframe=H4,
        open_time_ms=H_OPEN_MS,
        state=BarState.OK,
        clean_bars=71,
        close=Fraction(Decimal(tail[-1])),
        ema50=ema50,
        ema50_before=Fraction(100),
        trend=trend,
    )


def test_rising_is_read_over_exactly_three_htf_bars() -> None:
    """EMA50 is 100 at h-4, then 97, 99, 98 and 98.5 at h: above its h-3 value (rising over 3)
    but below its h-2 and h-4 values (a 2- or 4-bar slope would not rise); C[h] = 110.75."""
    major = _read(_flat(60, first=4), _htf(_tail(LAG_TAIL, 67))).major
    assert (major.ema50, major.ema50_before) == (Fraction(197, 2), Fraction(97))
    assert major.trend is MajorTrend.MAJ_UP


def test_the_forming_htf_bar_is_never_read() -> None:
    """At s = 64h, 65h and 67h the last completed 4h bar is bar 15 (60h, closing 64h - 1 ms); the
    4h bar 16 (64h) opens at s or holds it and is never read, even marked closed with wild values
    as in a stored series. At 68h it has completed and is read."""
    signal = _flat(70)
    htf = _htf(_tail(("74.5", "73.5", "149"), 68))
    wild = _bar(H4, 16, (Decimal(149), Decimal(9999), Decimal(149), Decimal(9000)))
    for index in (64, 65, 67):
        moment = BASE_MS + index * HOUR_MS
        expected = bar_context(signal, H1, moment, htf_bars=htf).major
        assert (expected.open_time_ms, expected.trend) == (H_OPEN_MS, MajorTrend.MAJ_FLAT)
        for extra in (wild, replace(wild, closed=False)):
            assert bar_context(signal, H1, moment, htf_bars=[*htf, extra]).major == expected
    read = bar_context(signal, H1, BASE_MS + 68 * HOUR_MS, htf_bars=[*htf, wild]).major
    assert read.open_time_ms == BASE_MS + 16 * H4.milliseconds
    assert read.close == 9000
    assert read.trend is MajorTrend.MAJ_UP


def test_the_mapping_is_pinned() -> None:
    assert dict(MAJOR_TIMEFRAME) == {M15: H4, H1: H4, H4: D1}


@pytest.mark.parametrize(
    ("timeframe", "higher"),
    [
        pytest.param(M15, H4, id="15m-reads-4h"),
        pytest.param(H1, H4, id="1h-reads-4h"),
        pytest.param(H4, D1, id="4h-reads-1d"),
    ],
)
def test_the_major_timeframe_mapping(timeframe: Timeframe, higher: Timeframe) -> None:
    """s opens at day 12 (a boundary of every timeframe here); h is the higher bar just before the
    one holding s. The lag closes give MAJ_UP; the same closes on any other timeframe are a mixed
    series and read UNKNOWN."""
    moment = BASE_MS + 12 * D1.milliseconds
    at = 12 * D1.milliseconds // timeframe.milliseconds
    signal = _flat(60, first=at - 60, timeframe=timeframe)
    last = 12 * D1.milliseconds // higher.milliseconds - 1
    major = bar_context(
        signal, timeframe, moment, htf_bars=_htf(_tail(LAG_TAIL, 67), last=last, timeframe=higher)
    ).major
    assert (major.timeframe, major.open_time_ms) == (higher, moment - higher.milliseconds)
    assert (major.state, major.trend) == (BarState.OK, MajorTrend.MAJ_UP)
    other = H4 if higher is D1 else D1
    wrong = _htf(
        _tail(LAG_TAIL, 67), last=12 * D1.milliseconds // other.milliseconds - 1, timeframe=other
    )
    misread = bar_context(signal, timeframe, moment, htf_bars=wrong).major
    assert (misread.state, misread.clean_bars, misread.trend) == (BarState.UNKNOWN, 0, None)


@pytest.mark.parametrize("timeframe", [D1, M1, Timeframe.M3, Timeframe.M5, Timeframe.M30])
def test_a_timeframe_without_a_higher_one_reads_unknown(timeframe: Timeframe) -> None:
    """1d needs 1w bars (``Timeframe`` has none); the card maps no other timeframe. The signal
    reading itself is formed."""
    at = 12 * D1.milliseconds // timeframe.milliseconds
    result = _read(
        _flat(60, first=at - 60, timeframe=timeframe),
        _htf(_tail(LAG_TAIL, 67)),
        at=at,
        timeframe=timeframe,
    )
    assert result.state is BarState.OK
    assert result.major == MajorReading(
        timeframe=None,
        open_time_ms=None,
        state=BarState.UNKNOWN,
        clean_bars=0,
        close=None,
        ema50=None,
        ema50_before=None,
        trend=None,
    )


def test_major_hygiene() -> None:
    """53 clean 4h bars of the symbol of the clean bar s-1 end at h; fewer from the start of the
    input is the warm-up; a gap, a forming, foreign or mark-price bar is UNKNOWN; without a clean
    bar s-1 there is no symbol to read for."""
    assert MAJOR_MIN_BARS == 53
    signal = _flat(60, first=4)
    htf = _htf(_tail(("74.5", "73.5", "149.01"), 68))
    assert _read(signal, htf).major.trend is MajorTrend.MAJ_UP
    least = _read(signal, htf[-MAJOR_MIN_BARS:]).major
    assert (least.state, least.clean_bars, least.trend) == (BarState.OK, 53, MajorTrend.MAJ_UP)
    short = _read(signal, htf[-(MAJOR_MIN_BARS - 1) :]).major
    assert (short.state, short.clean_bars, short.trend) == (BarState.INSUFFICIENT, 52, None)
    cases: list[tuple[list[Candle], int]] = [
        ([*htf[:40], *htf[41:]], 30),
        ([*htf[:-1], replace(htf[-1], closed=False)], 0),
        ([*htf[:-10], replace(htf[-10], closed=False), *htf[-9:]], 9),
        ([*htf[:-1], replace(htf[-1], symbol="BTCUSDT")], 0),
        ([replace(bar, symbol="BTCUSDT") for bar in htf], 0),
        ([*htf[:-5], replace(htf[-5], kind=CandleKind.MARK), *htf[-4:]], 4),
    ]
    for case, clean in cases:
        major = _read(signal, case).major
        assert (major.state, major.clean_bars, major.trend) == (BarState.UNKNOWN, clean, None)
        assert major.open_time_ms == H_OPEN_MS
    for anchorless in (signal[:-1], [*signal[:-1], replace(signal[-1], closed=False)]):
        result = _read(anchorless, htf, at=64)
        assert (result.state, result.clean_bars) == (BarState.UNKNOWN, 0)
        assert (result.major.state, result.major.clean_bars) == (BarState.UNKNOWN, 0)
        assert result.major.open_time_ms == H_OPEN_MS


# --- data hygiene ------------------------------------------------------------------------------


def test_warm_up_is_insufficient_until_fifty_clean_bars() -> None:
    assert CONTEXT_MIN_BARS == 50
    short = _read(_flat(49))
    assert (short.state, short.clean_bars, short.values) == (BarState.INSUFFICIENT, 49, None)
    assert _read(_flat(50)).state is BarState.OK
    later = _flat(49, first=5)
    assert _read(later).state is BarState.INSUFFICIENT
    older = _read([_flat(1)[0], *later])
    assert (older.state, older.clean_bars) == (BarState.UNKNOWN, 49)


def test_a_gap_or_a_bad_bar_in_the_run_is_unknown() -> None:
    """s = 80: the clean run ends at s-1 = 79 and stops at the first gap or bad bar before it."""
    bars = _flat(80)
    stray = _bar(M1, 74 * 60 + 30, _level("100"))
    cases: list[tuple[list[Candle], int]] = [
        ([bar for bar in bars if bar is not bars[60]], 19),
        ([bar for bar in bars if bar is not bars[30]], 49),
        ([*bars[:-1], replace(bars[-1], closed=False)], 0),
        ([*bars[:70], replace(bars[70], closed=False), *bars[71:]], 9),
        ([*bars[:75], replace(bars[75], symbol="BTCUSDT"), *bars[76:]], 4),
        ([*bars[:72], replace(bars[72], kind=CandleKind.MARK), *bars[73:]], 7),
        ([*bars[:77], _bar(M1, 77 * 60, _level("100")), *bars[78:]], 2),
        ([*bars[:75], stray, *bars[75:]], 5),
    ]
    for case, clean in cases:
        result = _read(case, at=80)
        assert (result.state, result.clean_bars, result.values) == (BarState.UNKNOWN, clean, None)
    gap_far = _read([bar for bar in bars if bar is not bars[29]], at=80)
    assert (gap_far.state, gap_far.clean_bars) == (BarState.OK, 50)
    absent = _read(bars[:-1], at=80)
    assert (absent.state, absent.clean_bars) == (BarState.UNKNOWN, 0)
    other = bar_context(bars, H4, BASE_MS + 80 * HOUR_MS, htf_bars=NO_HTF)
    assert (other.state, other.clean_bars) == (BarState.UNKNOWN, 0)
    empty = bar_context([], H1, BASE_MS, htf_bars=NO_HTF)
    assert (empty.state, empty.clean_bars) == (BarState.UNKNOWN, 0)


def test_bad_arguments_are_refused() -> None:
    bars = _flat(60, first=4)
    htf = _htf(_tail(LAG_TAIL, 67))
    moment = BASE_MS + 64 * HOUR_MS
    flag = True
    with pytest.raises(TypeError, match=r"Timeframe"):
        bar_context(bars, "1h", moment, htf_bars=htf)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"int"):
        bar_context(bars, H1, flag, htf_bars=htf)
    with pytest.raises(ValueError, match=r"int"):
        bar_context(bars, H1, float(moment), htf_bars=htf)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"Candle"):
        bar_context([*bars, "bar"], H1, moment, htf_bars=htf)  # type: ignore[list-item]
    with pytest.raises(TypeError, match=r"Candle"):
        bar_context(bars, H1, moment, htf_bars=[*htf, "bar"])  # type: ignore[list-item]
    for unordered in ([*bars[:-2], bars[-1], bars[-2]], [*bars, bars[-1]]):
        with pytest.raises(ValueError, match=r"ascending"):
            bar_context(unordered, H1, moment, htf_bars=htf)
    with pytest.raises(ValueError, match=r"ascending"):
        bar_context([*bars, replace(bars[-1], symbol="BTCUSDT")], H1, moment, htf_bars=htf)
    with pytest.raises(ValueError, match=r"ascending"):
        bar_context(bars, H1, moment, htf_bars=[*htf[:-2], htf[-1], htf[-2]])
    daily = _flat(60, first=-48, timeframe=D1)
    with pytest.raises(ValueError, match=r"ascending"):
        bar_context(daily, D1, BASE_MS + 12 * D1.milliseconds, htf_bars=[htf[1], htf[0]])


def test_a_deque_input_gives_the_same_context() -> None:
    """Review r3b: ``_series_head`` sliced its input, and a ``collections.deque`` (the store of
    ``regime_v1.BarSeries``) takes integer indexes only, so it raised TypeError."""
    bars = _flat(60, first=4)
    htf = _htf(_tail(LAG_TAIL, 67))
    moment = BASE_MS + 64 * HOUR_MS
    expected = bar_context(bars, H1, moment, htf_bars=htf)
    assert expected.state is BarState.OK
    assert expected.major.trend is MajorTrend.MAJ_UP
    assert bar_context(deque(bars), H1, moment, htf_bars=deque(htf)) == expected


# --- generated series: the leakage canary, ATRr, the windows, the reference ---------------------


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def _segment_step(index: int, draws: Iterator[int]) -> Decimal:
    """+4 a bar on 60 .. 99, +0.25 .. +0.35 on 100 .. 139, -4 on 140 .. 179 and alternating +-1
    elsewhere, each with noise of at most 0.1 (on a 0.05 grid)."""
    noise = Decimal(next(draws) % 5 - 2) / 20
    if 60 <= index < 100:
        return 4 + noise
    if 100 <= index < 140:
        return Decimal("0.3") + Decimal(next(draws) % 3 - 1) / 20
    if 140 <= index < 180:
        return -4 + noise
    return (1 if index % 2 else -1) + noise


def _signal_walk(seed: int) -> list[Candle]:
    """Closed 1h bars -40 .. 247 from 1000: a range, an up trend, a drift, a down trend and a range
    again (``_segment_step``); every range is 10 plus a wick of 0 .. 3 above (true range 10 .. 13,
    so ATRr stays in 10 .. 13: a trend step moves 2 ATRr in 7 bars, a drift step 0.25 ATRr).
    Hygiene faults after 199: a gap at 200, a forming bar at 215, a foreign symbol at 225, a
    mark-price bar at 235 and a stray 1m bar inside hour 240."""
    draws = _draws(seed)
    close = Decimal(1000)
    bars: list[Candle] = []
    for index in range(-40, 248):
        step = _segment_step(index, draws)
        previous, close = close, close + step
        low = min(previous, close) - (10 - abs(step)) / 2
        high = low + 10 + Decimal(next(draws) % 7) / 2
        bar = _bar(H1, index, (previous, high, low, close))
        if index == 200:
            continue
        if index == 215:
            bar = replace(bar, closed=False)
        elif index == 225:
            bar = replace(bar, symbol="BTCUSDT")
        elif index == 235:
            bar = replace(bar, kind=CandleKind.MARK)
        bars.append(bar)
        if index == 240:
            bars.append(_bar(M1, 240 * 60 + 30, (close, close, close, close)))
    return bars


def _htf_walk(seed: int) -> list[Candle]:
    """Closed 4h bars -60 .. 61: flat at exactly 1000 until -1 (EMA50 1000: MAJ_FLAT), up 8 a bar
    on 0 .. 24 (MAJ_UP), down 12 a bar from 25 (MAJ_DN once the closes have stayed below EMA50 for
    three bars), noise of at most 0.1 on the trends; a forming bar at 54 and a foreign symbol at
    58. The 53-bar warm-up ends at h = -8, so h = -11 .. -9 (s = -39 .. -29) is INSUFFICIENT."""
    draws = _draws(seed + 500)
    close = Decimal(1000)
    bars: list[Candle] = []
    for index in range(-60, 62):
        noise = Decimal(next(draws) % 5 - 2) / 20
        step = Decimal(0)
        if index >= 0:
            step = 8 + noise if index < 25 else -12 + noise
        previous, close = close, close + step
        high, low = max(previous, close) + 1, min(previous, close) - 1
        bar = _bar(H4, index, (previous, high, low, close))
        if index == 54:
            bar = replace(bar, closed=False)
        elif index == 58:
            bar = replace(bar, symbol="BTCUSDT")
        bars.append(bar)
    return bars


def test_bars_at_or_after_s_and_htf_bars_after_h_change_nothing() -> None:
    """The leakage canary (BATCH-3.md 7.0 D 11): the reading at s from the bars before s and the
    4h bars up to h only equals the reading with any later bars, perturbed, forming or foreign,
    the forming 4h bar holding s (marked closed or not) and later 4h bars. A stray before s is
    covered by the separate hygiene control."""
    bars = _signal_walk(3)
    htf = _htf_walk(3)
    for index in (30, 90, 130, 170, 199):
        moment = BASE_MS + index * HOUR_MS
        last_major = BASE_MS + (index // 4 - 1) * H4.milliseconds
        head = [bar for bar in bars if bar.open_time_ms < moment]
        htf_head = [bar for bar in htf if bar.open_time_ms <= last_major]
        expected = bar_context(head, H1, moment, htf_bars=htf_head)
        assert expected.state is BarState.OK
        assert (expected.major.state, expected.major.open_time_ms) == (BarState.OK, last_major)
        wild = (Decimal(1), Decimal(9999), Decimal(1), Decimal(9000))
        tails: list[list[Candle]] = [
            [bar for bar in bars if bar.open_time_ms >= moment],
            [_bar(H1, index + offset, wild) for offset in range(4)],
            [replace(_bar(H1, index, wild), closed=False)],
            [replace(_bar(H1, index, wild), symbol="BTCUSDT"), _bar(M1, index * 60 + 1, wild)],
        ]
        htf_tails: list[list[Candle]] = [
            [bar for bar in htf if bar.open_time_ms > last_major],
            [_bar(H4, index // 4, wild)],
            [replace(_bar(H4, index // 4, wild), closed=False), _bar(H4, index // 4 + 1, wild)],
        ]
        for tail in tails:
            for htf_tail in htf_tails:
                result = bar_context([*head, *tail], H1, moment, htf_bars=[*htf_head, *htf_tail])
                assert result == expected, index


def test_atr_ref_is_the_atr_bar_primitives_gives_the_bar_s() -> None:
    bars = _signal_walk(4)
    for index in range(10, 200, 7):
        moment = BASE_MS + index * HOUR_MS
        values = _values(bar_context(bars, H1, moment, htf_bars=NO_HTF))
        primitives = bar_primitives(bars, H1, moment, tick=TICK)
        assert primitives.classes is not None
        assert values.atr_ref == primitives.classes.atr_ref, index


def test_the_readings_replay_exactly_from_the_declared_windows() -> None:
    """Rising closes with an impulse at each retained window's first close: the last 150 clean
    bars up to s-1 give exactly the reading of all 200; 149 drop the impulse and move the EMA20
    seed. The last 300 clean 4h bars up to h reproduce all 320; 299 move the EMA50 seed."""
    assert CONTEXT_WINDOW_BARS == ATR_WINDOW_BARS == 150
    assert MAJOR_WINDOW_BARS == 300
    bars = _closes(_path("100", ["0.3"] * 49 + ["0.4", "0.2"] + ["0.3"] * 148), first=-136)
    whole = _values(_read(bars))
    assert _values(_read(bars[-150:])) == whole
    assert _values(_read(bars[-149:])).ema20 != whole.ema20
    htf = _htf(_path("100", ["1"] * 19 + ["1.1", "0.9"] + ["1"] * 298))
    major = _read(bars, htf).major
    assert (major.state, major.clean_bars, major.trend) == (BarState.OK, 320, MajorTrend.MAJ_UP)
    assert _read(bars, htf[-300:]).major == replace(major, clean_bars=300)
    assert _read(bars, htf[-299:]).major.ema50 != major.ema50


def test_a_bar_before_s_but_after_its_reference_bar_voids_the_context() -> None:
    """The extra 1m bar at 79h30 is inside the last 1h interval before s=80h. Ignoring it only
    for context would let context and bar_primitives disagree on the same dirty series."""
    bars = [*_flat(80), _bar(M1, 79 * 60 + 30, _level("100")), *_flat(1, first=80)]
    result = _read(bars, at=80)
    assert (result.state, result.clean_bars, result.values) == (BarState.UNKNOWN, 0, None)
    assert bar_primitives(_flat(81), H1, BASE_MS + 80 * HOUR_MS, tick=TICK).clean_for_entries
    assert not bar_primitives(bars, H1, BASE_MS + 80 * HOUR_MS, tick=TICK).clean_for_entries
    assert _row(result) == reference_bar_context(
        [_ref(bar) for bar in bars], H1.value, BASE_MS + 80 * HOUR_MS, []
    )


def test_major_ema50_is_seeded_by_the_mean_of_fifty_closes() -> None:
    """50 closes 100..149 seed 124.5; the next three closes are 149. A first-close seed changes
    both pinned levels, so the control detects that seed regression."""
    closes = _path("100", ["1"] * 49) + [Decimal(149)] * 3
    major = _read(_flat(60, first=4), _htf(closes)).major
    seed = Fraction(249, 2)
    assert major.state is BarState.OK
    assert major.ema50_before == seed
    assert major.ema50 == 149 - (149 - seed) * Fraction(49, 51) ** 3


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


def _row(result: BarContext) -> dict[str, object]:
    row: dict[str, object] = dict.fromkeys(CONTEXT_KEYS)
    if result.values is not None:
        row.update(
            {part.name: _plain(getattr(result.values, part.name)) for part in fields(result.values)}
        )
    row["state"] = result.state.value
    row["clean_bars"] = result.clean_bars
    row.update(
        {
            f"major_{part.name}": _plain(getattr(result.major, part.name))
            for part in fields(result.major)
        }
    )
    return row


def test_the_compared_keys_are_every_output_field() -> None:
    assert [part.name for part in fields(ContextValues)] == list(CONTEXT_KEYS)
    assert [part.name for part in fields(MajorReading)] == list(MAJOR_KEYS)


def test_product_equals_the_reference_on_generated_series() -> None:
    """Every s from -45 to 250 on two walks: both states and the major states in all three values,
    every context token (RANGE before 60, CTX_UP in the up trend, NEITHER in the drift, CTX_DN in
    the down trend) and every major trend (MAJ_FLAT on the flat 4h start, MAJ_UP, MAJ_DN)."""
    states: set[BarState] = set()
    majors: set[BarState] = set()
    contexts: set[MarketContext] = set()
    trends: set[MajorTrend] = set()
    for seed in (1, 2):
        bars = _signal_walk(seed)
        htf = _htf_walk(seed)
        refs = [_ref(bar) for bar in bars]
        htf_refs = [_ref(bar) for bar in htf]
        for index in range(-45, 251):
            moment = BASE_MS + index * HOUR_MS
            result = bar_context(bars, H1, moment, htf_bars=htf)
            expected = reference_bar_context(refs, H1.value, moment, htf_refs)
            assert _row(result) == expected, (seed, index)
            states.add(result.state)
            majors.add(result.major.state)
            if result.values is not None:
                contexts.add(result.values.context)
            if result.major.trend is not None:
                trends.add(result.major.trend)
    assert states == set(BarState)
    assert majors == set(BarState)
    assert contexts == set(MarketContext)
    assert trends == set(MajorTrend)
