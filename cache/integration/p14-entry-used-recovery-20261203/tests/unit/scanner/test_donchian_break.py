"""S5 DONCHIAN_BREAK, the L0 producer of OP7-C (PLAN LR-2 S5 and LR-10 item 2 (a)-(d)).

The token of one closed bar: UP when its close is strictly above the highest high of the 20 closed
bars before it, DOWN when strictly below their lowest low, INSIDE otherwise; close-based, never
wick-based, and the channel excludes the evaluated bar. LR-10 2(d) tests (1)-(3), their DOWN
mirrors, the warm-up at 19 and 20 prior bars, a gap, a forming bar, mixed series, a leakage canary,
the refusal of bars out of ascending open time (review r2b), a ``deque`` input (review r3b) and
the product against the independent reference (``oracles.scan_reference``) on generated series.

UNRUN-PENDING-LINUX for the r3b test. Mutation (listed for the Linux leg, not run here): the deque
slice restored in ``_series_head`` (``bars[:count]``) turns
test_a_deque_input_gives_the_same_token RED.
"""

from collections import Counter, deque
from collections.abc import Iterator, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.scanner.oracles.scan_reference import RefBar, reference_donchian
from tests.unit.scanner.support import candle
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.regime_v1 import DONCHIAN_BARS
from trader_domain.scan_features import donchian_break
from trader_domain.scan_vocab import DonchianToken

H1: Final = Timeframe.H1
HOUR_MS: Final = H1.milliseconds
BASE_MS: Final = 497_778 * HOUR_MS
"""2026-10 hour boundary; any bucket boundary would do."""
SYMBOL: Final = "ALTUSDT"
FLAT: Final = ("100", "110", "90", "100")
"""A channel bar: open 100, high 110, low 90, close 100."""


def _bar(index: int, prices: tuple[str, str, str, str], timeframe: Timeframe = H1) -> Candle:
    return candle(SYMBOL, timeframe, BASE_MS + index * HOUR_MS, prices)


def _series(evaluated: tuple[str, str, str, str], prior: int = DONCHIAN_BARS) -> list[Candle]:
    """``prior`` flat channel bars then the evaluated bar (index ``prior``)."""
    bars = [_bar(index, FLAT) for index in range(prior)]
    bars.append(_bar(prior, evaluated))
    return bars


def _token(bars: Sequence[Candle], index: int | None = None) -> DonchianToken:
    moment = bars[-1].open_time_ms if index is None else BASE_MS + index * HOUR_MS
    return donchian_break(bars, H1, moment)


# --- LR-10 2(d) (1)-(3) and their DOWN mirrors --------------------------------------------------


def test_1_a_high_above_the_channel_with_a_close_inside_is_inside() -> None:
    assert _token(_series(("100", "125", "95", "109"))) is DonchianToken.INSIDE


def test_2_a_close_equal_to_the_channel_high_is_inside() -> None:
    assert _token(_series(("100", "125", "95", "110"))) is DonchianToken.INSIDE


def test_3_a_close_above_the_channel_but_below_its_own_high_is_up() -> None:
    assert _token(_series(("100", "130", "95", "111"))) is DonchianToken.UP


def test_1_mirror_a_low_below_the_channel_with_a_close_inside_is_inside() -> None:
    assert _token(_series(("100", "105", "75", "91"))) is DonchianToken.INSIDE


def test_2_mirror_a_close_equal_to_the_channel_low_is_inside() -> None:
    assert _token(_series(("100", "105", "75", "90"))) is DonchianToken.INSIDE


def test_3_mirror_a_close_below_the_channel_but_above_its_own_low_is_down() -> None:
    assert _token(_series(("100", "105", "70", "89"))) is DonchianToken.DOWN


def test_a_close_inside_without_any_wick_break_is_inside() -> None:
    assert _token(_series(("100", "104", "96", "100"))) is DonchianToken.INSIDE


# --- the channel is exactly the 20 bars before the evaluated bar --------------------------------


def test_the_oldest_of_the_20_bars_is_inside_the_channel() -> None:
    """The 20th bar back holds the channel high (and low): a 19-bar channel would break."""
    bars = _series(("100", "130", "95", "115"))
    bars[0] = _bar(0, ("100", "120", "90", "100"))
    assert _token(bars) is DonchianToken.INSIDE
    bars[-1] = _bar(DONCHIAN_BARS, ("100", "105", "70", "85"))
    bars[0] = _bar(0, ("100", "110", "80", "100"))
    assert _token(bars) is DonchianToken.INSIDE


def test_the_21st_bar_back_is_outside_the_channel() -> None:
    """A higher high (lower low) 21 bars back does not stop a break of the 20-bar channel."""
    bars = [_bar(0, ("100", "150", "50", "100"))]
    bars.extend(_bar(index, FLAT) for index in range(1, DONCHIAN_BARS + 1))
    bars.append(_bar(DONCHIAN_BARS + 1, ("100", "130", "95", "115")))
    assert _token(bars) is DonchianToken.UP
    bars[-1] = _bar(DONCHIAN_BARS + 1, ("100", "105", "70", "85"))
    assert _token(bars) is DonchianToken.DOWN


# --- UNKNOWN ------------------------------------------------------------------------------------


def test_warm_up_19_prior_bars_is_unknown_and_20_is_formed() -> None:
    assert _token(_series(("100", "130", "95", "115"), prior=19)) is DonchianToken.UNKNOWN
    assert _token(_series(("100", "104", "96", "100"), prior=19)) is DonchianToken.UNKNOWN
    assert _token(_series(("100", "130", "95", "115"), prior=20)) is DonchianToken.UP
    assert _token(_series(("100", "104", "96", "100"), prior=20)) is DonchianToken.INSIDE
    assert donchian_break([], H1, BASE_MS) is DonchianToken.UNKNOWN


def test_a_missing_bar_is_unknown_even_with_enough_older_bars() -> None:
    bars = _series(("100", "130", "95", "115"), prior=30)
    del bars[25]
    assert _token(bars) is DonchianToken.UNKNOWN
    whole = _series(("100", "130", "95", "115"), prior=30)
    assert _token(whole) is DonchianToken.UP


def test_an_absent_evaluated_bar_is_unknown() -> None:
    bars = _series(("100", "130", "95", "115"))
    assert _token(bars, index=DONCHIAN_BARS + 1) is DonchianToken.UNKNOWN


def test_a_forming_bar_is_unknown() -> None:
    """M10-49: neither the evaluated bar nor a channel bar may be a forming bar."""
    bars = _series(("100", "130", "95", "115"))
    assert _token([*bars[:-1], replace(bars[-1], closed=False)]) is DonchianToken.UNKNOWN
    inside = _series(("100", "104", "96", "100"))
    assert _token([*inside[:-1], replace(inside[-1], closed=False)]) is DonchianToken.UNKNOWN
    for index in (0, 10, DONCHIAN_BARS - 1):
        changed = list(bars)
        changed[index] = replace(changed[index], closed=False)
        assert _token(changed) is DonchianToken.UNKNOWN
    assert _token(bars) is DonchianToken.UP


def test_mixed_timeframes_symbols_or_kinds_are_unknown() -> None:
    bars = _series(("100", "130", "95", "115"))
    assert _token(bars) is DonchianToken.UP
    minute = list(bars)
    minute[5] = _bar(5, FLAT, Timeframe.M1)
    assert _token(minute) is DonchianToken.UNKNOWN
    assert donchian_break(bars, Timeframe.M15, bars[-1].open_time_ms) is DonchianToken.UNKNOWN
    other = list(bars)
    other[3] = replace(other[3], symbol="BTCUSDT")
    assert _token(other) is DonchianToken.UNKNOWN
    mark = list(bars)
    mark[7] = replace(mark[7], kind=CandleKind.MARK)
    assert _token(mark) is DonchianToken.UNKNOWN


def test_bad_arguments_are_refused() -> None:
    bars = _series(FLAT)
    flag = True
    with pytest.raises(TypeError, match=r"Timeframe"):
        donchian_break(bars, "1h", bars[-1].open_time_ms)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"int"):
        donchian_break(bars, H1, flag)
    with pytest.raises(ValueError, match=r"int"):
        donchian_break(bars, H1, float(bars[-1].open_time_ms))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"Candle"):
        donchian_break([*bars, "bar"], H1, bars[-1].open_time_ms)  # type: ignore[list-item]


def test_bars_out_of_ascending_open_time_are_refused() -> None:
    """Review r2b MINOR: the last two bars swapped used to give a silent UNKNOWN where a lookup by
    open time (the reference) gives a token; now any bar that does not open strictly after the bar
    before it is refused, also after the evaluated bar and on a repeated open time."""
    bars = [_bar(index, FLAT) for index in range(DONCHIAN_BARS)]
    bars += [_bar(DONCHIAN_BARS + 1, ("100", "130", "95", "115")), _bar(DONCHIAN_BARS, FLAT)]
    evaluated = BASE_MS + (DONCHIAN_BARS + 1) * HOUR_MS
    refs = [_ref(bar) for bar in bars]
    assert reference_donchian(refs, H1.value, evaluated) == "UP"
    with pytest.raises(ValueError, match=r"ascending"):
        donchian_break(bars, H1, evaluated)
    ordered = sorted(bars, key=lambda bar: bar.open_time_ms)
    assert donchian_break(ordered, H1, evaluated) is DonchianToken.UP
    with pytest.raises(ValueError, match=r"ascending"):
        donchian_break([*ordered, ordered[-1]], H1, evaluated)
    with pytest.raises(ValueError, match=r"ascending"):
        donchian_break(
            [*ordered[:5], replace(ordered[5], symbol="BTCUSDT"), *ordered[5:]], H1, evaluated
        )
    later = [*ordered, _bar(DONCHIAN_BARS + 3, FLAT), _bar(DONCHIAN_BARS + 2, FLAT)]
    with pytest.raises(ValueError, match=r"ascending"):
        donchian_break(later, H1, evaluated)


def test_a_deque_input_gives_the_same_token() -> None:
    """Review r3b: ``_series_head`` sliced its input, and a ``collections.deque`` (the store of
    ``regime_v1.BarSeries``) takes integer indexes only, so the token raised TypeError on it."""
    up = _series(("100", "130", "95", "115"))
    assert _token(deque(up)) is _token(up) is DonchianToken.UP
    inside = _series(("100", "104", "96", "100"))
    assert _token(deque(inside)) is _token(inside) is DonchianToken.INSIDE
    assert _token(deque(up[1:])) is DonchianToken.UNKNOWN


# --- leakage canary -----------------------------------------------------------------------------


def test_bars_after_the_evaluated_bar_change_nothing() -> None:
    bars = _series(("100", "130", "95", "115"))
    evaluated = len(bars) - 1
    expected = _token(bars, evaluated)
    assert expected is DonchianToken.UP
    tails = [
        [_bar(evaluated + 1, ("50", "200", "1", "2"))],
        [_bar(evaluated + 1, ("150", "200", "149", "199")), _bar(evaluated + 3, FLAT)],
        [replace(_bar(evaluated + 1, ("100", "500", "1", "300")), closed=False)],
        [_bar(evaluated + 1, FLAT, Timeframe.M1), replace(_bar(evaluated + 2, FLAT), symbol="X")],
    ]
    for tail in tails:
        assert _token([*bars, *tail], evaluated) is expected
    inside = _series(("100", "104", "96", "100"))
    for tail in tails:
        assert _token([*inside, *tail], evaluated) is DonchianToken.INSIDE


# --- the product against the independent reference ----------------------------------------------


def _ref(bar: Candle) -> RefBar:
    return RefBar(
        series=(bar.symbol, bar.kind.value, bar.timeframe.value),
        open_ms=bar.open_time_ms,
        length_ms=bar.timeframe.milliseconds,
        high=Fraction(str(bar.high)),
        low=Fraction(str(bar.low)),
        close=Fraction(str(bar.close)),
        closed=bar.closed,
    )


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def _generated(seed: int, length: int) -> list[Candle]:
    """A walk of 1h bars on a 0.5 grid with rare gaps (2%) and a rare forming bar (1%)."""
    draws = _draws(seed)
    level = 200
    bars: list[Candle] = []
    for index in range(length):
        if next(draws) % 100 < 2:
            continue
        open_ = level
        close = max(4, open_ + next(draws) % 25 - 12)
        high = max(open_, close) + next(draws) % 7
        low = max(1, min(open_, close) - next(draws) % 7)
        level = close
        prices = tuple(str(Decimal(value) / 2) for value in (open_, high, low, close))
        bar = _bar(index, (prices[0], prices[1], prices[2], prices[3]))
        if next(draws) % 100 < 1:
            bar = replace(bar, closed=False)
        bars.append(bar)
    return bars


def test_product_equals_the_reference_on_generated_series() -> None:
    counts: Counter[DonchianToken] = Counter()
    for seed in range(12):
        bars = _generated(seed, 120)
        refs = [_ref(bar) for bar in bars]
        for index in range(125):
            moment = BASE_MS + index * HOUR_MS
            token = donchian_break(bars, H1, moment)
            assert token.value == reference_donchian(refs, H1.value, moment), (seed, index)
            counts[token] += 1
    assert set(counts) == set(DonchianToken), counts
