"""P10's genuine, pinned, test-only TA-Lib comparison (no runtime replacement).

Hand goldens are identified as such. Actual C execution, both on Linux x86 and
native test2, remains mandatory; a handwritten Fraction recurrence is not a
TA-Lib result. Public context/window/hygiene tests also bind the comparisons to
the existing closed-candle consumers, not merely private numeric helpers.
"""

from __future__ import annotations

import itertools
import json
import math
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.scanner.oracles.talib_reference import (
    Envelope,
    TalibReference,
    adx_seed_envelopes,
    ema_envelopes,
    rsi_envelopes,
    wilder_envelopes,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.regime_v1 import _adx
from trader_domain.scan_features import (
    _ema_levels,
    _prices,
    _wilder_atr,
    _wilder_rsi,
    bar_context,
    donchian_break,
)
from trader_domain.scan_vocab import BarState, DonchianToken

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

DATA = Path(__file__).with_name("data") / "talib"


@pytest.fixture(scope="module")
def native() -> Iterator[TalibReference]:
    oracle = TalibReference(DATA)
    try:
        yield oracle
    finally:
        oracle.close()


@pytest.fixture(scope="module")
def hand() -> dict[str, Any]:
    document: dict[str, Any] = json.loads((DATA / "goldens.json").read_text(encoding="utf-8"))
    return document


def _bar(index: int, close: Decimal, *, timeframe: Timeframe = Timeframe.H1) -> Candle:
    start = index * timeframe.milliseconds
    return Candle(
        symbol="ALTUSDT",
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=start,
        close_time_ms=start + timeframe.milliseconds - 1,
        open=close,
        high=close + Decimal(2),
        low=max(close - Decimal(2), Decimal(0)),
        close=close,
        volume=Decimal(10),
        quote_volume=Decimal(1000),
        trades=1,
        taker_buy_volume=Decimal(5),
        taker_buy_quote_volume=Decimal(500),
        closed=True,
    )


def _bars(
    values: Sequence[float], *, timeframe: Timeframe = Timeframe.H1, first: int = 0
) -> list[Candle]:
    return [
        _bar(first + index, Decimal(value), timeframe=timeframe)
        for index, value in enumerate(values)
    ]


def _varied(size: int) -> list[float]:
    # Binary-exact positive prices and changes; no input-conversion tolerance.
    return [100.0 + ((17 * index) % 23 - 11) / 4 + index / 8 for index in range(size)]


def _matches(actual: float, exact: Fraction, bound: Envelope) -> None:
    assert math.isfinite(actual)
    assert bound.contains(exact), "the product rational is outside the operation-derived bound"
    assert bound.contains(actual), "the actual C result is outside the operation-derived bound"


def _spans(bars: Sequence[Candle]) -> list[float]:
    values = [float(bars[0].high - bars[0].low)]
    for before, after in itertools.pairwise(bars):
        values.append(
            float(
                max(
                    after.high - after.low,
                    abs(after.high - before.close),
                    abs(after.low - before.close),
                )
            )
        )
    return values


def _bridge_atr(native: TalibReference, bars: Sequence[Candle]) -> tuple[float, ...]:
    """Dummy prior H=L=C=close0 makes native TR0 equal product's high0-low0.

    The original first close is inside its high/low by Candle's constructor.
    Native index14 therefore maps to original index13. Raw ATR is also tested
    separately, so this explicit seed bridge cannot conceal the disagreement.
    """
    close = float(bars[0].close)
    result = native.atr(
        [close, *(float(bar.high) for bar in bars)],
        [close, *(float(bar.low) for bar in bars)],
        [close, *(float(bar.close) for bar in bars)],
        14,
    )
    assert result.begin == 14
    return result.values


@pytest.mark.parametrize(("period", "key"), [(20, "ema20_unit_ramp"), (50, "ema50_unit_ramp")])
def test_actual_ema_matches_hand_ramp_seed_and_every_step(
    native: TalibReference, hand: dict[str, Any], period: int, key: str
) -> None:
    golden = hand[key]
    values = [float(index) for index in range(golden["closes_first"], golden["closes_last"] + 1)]
    expected = [Fraction(value) for value in golden["exact"]]
    result = native.series("EMA", values, period)
    assert result.begin == golden["begin"]
    assert len(result.values) == len(expected)
    product = _ema_levels([Fraction(value) for value in values], period)
    assert product == expected
    for actual, exact, bound in zip(
        result.values, expected, ema_envelopes(values, period), strict=True
    ):
        _matches(actual, exact, bound)


def test_raw_atr_seed_difference_and_explicit_seed_bridge(
    native: TalibReference, hand: dict[str, Any]
) -> None:
    golden = hand["atr_first_range_30_then_2"]
    bars = [_bar(index, Decimal(golden["close"])) for index in range(golden["bars"])]
    bars = [replace(bar, high=Decimal(101), low=Decimal(99)) for bar in bars]
    bars[0] = replace(bars[0], high=Decimal(golden["first_high"]), low=Decimal(golden["first_low"]))
    raw = native.atr(
        [float(bar.high) for bar in bars],
        [float(bar.low) for bar in bars],
        [float(bar.close) for bar in bars],
    )
    assert raw.begin == golden["raw_begin"]
    assert raw.values == tuple(float(value) for value in golden["raw_exact"])
    expected = [Fraction(value) for value in golden["bridge_exact"]]
    assert golden["bridge_original_begin"] == 13
    product = [_wilder_atr([_prices(bar) for bar in bars[:end]]) for end in range(14, 17)]
    assert product == expected
    assert product[1] != Fraction(raw.values[0])
    for actual, exact, bound in zip(
        _bridge_atr(native, bars), expected, wilder_envelopes(_spans(bars), 14), strict=True
    ):
        _matches(actual, exact, bound)


@pytest.mark.parametrize(
    ("direction", "key"), [(1, "rsi14_up"), (-1, "rsi14_down"), (0, "rsi14_flat")]
)
def test_rsi_hand_edges_and_flat_unknown_policy(
    native: TalibReference, hand: dict[str, Any], direction: int, key: str
) -> None:
    values = [100.0 + direction * index for index in range(20)]
    golden = hand[key]
    result = native.series("RSI", values, 14)
    assert result.begin == golden["begin"]
    expected = Fraction(golden["native_exact"] if direction == 0 else golden["exact"])
    assert result.values == (float(expected),) * 6
    assert _wilder_rsi([Fraction(value) for value in values]) == (
        None if direction == 0 else expected
    )


def test_native_near_zero_rsi_policy_does_not_replace_exact_small_moves(
    native: TalibReference, hand: dict[str, Any]
) -> None:
    # 2^-50 is exactly representable in binary64 and in accepted <=40-digit
    # Candle Decimals. TA utility.h's TA_EPSILON is1e-14, not product policy.
    values = [index * 2.0**-50 for index in range(1, 21)]
    bars = _bars(values)
    golden = hand["rsi14_tiny_positive_change"]
    assert native.series("RSI", values, 14).values == (float(golden["native_exact"]),) * 6
    assert _wilder_rsi([Fraction(bar.close) for bar in bars]) == Fraction(golden["product_exact"])


@pytest.mark.parametrize("size", [50, 83, 150, 223])
def test_public_context_matches_actual_native_on_its_declared_prior_window(
    native: TalibReference, size: int
) -> None:
    bars = _bars(_varied(size))
    moment = size * Timeframe.H1.milliseconds
    result = bar_context(bars, Timeframe.H1, moment, htf_bars=())
    assert result.state is BarState.OK
    assert result.values is not None
    window = bars[-150:]
    closes = [float(bar.close) for bar in window]
    ema = native.series("EMA", closes, 20)
    rsi = native.series("RSI", closes, 14)
    _matches(ema.values[-1], result.values.ema20, ema_envelopes(closes, 20)[-1])
    assert result.values.rsi14 is not None
    _matches(rsi.values[-1], result.values.rsi14, rsi_envelopes(closes)[-1])
    _matches(
        _bridge_atr(native, window)[-1],
        result.values.atr_ref,
        wilder_envelopes(_spans(window), 14)[-1],
    )


def test_public_major_ema50_reads_completed_h_and_h_minus_three(native: TalibReference) -> None:
    higher = _bars(_varied(307), timeframe=Timeframe.H4)
    moment = 307 * Timeframe.H4.milliseconds
    lower = _bars(_varied(150), first=moment // Timeframe.H1.milliseconds - 150)
    major = bar_context(lower, Timeframe.H1, moment, htf_bars=higher).major
    assert major.state is BarState.OK
    assert major.open_time_ms == moment - Timeframe.H4.milliseconds
    closes = [float(bar.close) for bar in higher[-300:]]
    actual = native.series("EMA", closes, 50)
    bounds = ema_envelopes(closes, 50)
    assert major.ema50 is not None
    assert major.ema50_before is not None
    _matches(actual.values[-1], major.ema50, bounds[-1])
    _matches(actual.values[-4], major.ema50_before, bounds[-4])


@pytest.mark.parametrize(
    ("close", "expected"),
    [
        ("120", DonchianToken.INSIDE),
        ("120.25", DonchianToken.UP),
        ("81", DonchianToken.INSIDE),
        ("80.75", DonchianToken.DOWN),
    ],
)
def test_donchian_native_max_min_excludes_the_breakout_bar(
    native: TalibReference, hand: dict[str, Any], close: str, expected: DonchianToken
) -> None:
    prior = [_bar(index, Decimal(100)) for index in range(20)]
    prior = [
        replace(bar, high=Decimal(101 + index), low=Decimal(81 + index))
        for index, bar in enumerate(prior)
    ]
    high = native.series("MAX", [float(bar.high) for bar in prior], 20)
    low = native.series("MIN", [float(bar.low) for bar in prior], 20)
    assert high.begin == low.begin == 19
    assert high.values == (float(hand["donchian20"]["high"]),)
    assert low.values == (float(hand["donchian20"]["low"]),)
    evaluated = replace(_bar(20, Decimal(close)), high=Decimal(1000), low=Decimal(1))
    assert donchian_break([*prior, evaluated], Timeframe.H1, evaluated.open_time_ms) is expected


@pytest.mark.parametrize(
    ("name", "period", "short", "ready"),
    [
        ("EMA", 20, 19, 20),
        ("EMA", 50, 49, 50),
        ("RSI", 14, 14, 15),
        ("MAX", 20, 19, 20),
        ("MIN", 20, 19, 20),
    ],
)
def test_actual_native_warmup_is_an_empty_extent_not_an_imputed_value(
    native: TalibReference, name: str, period: int, short: int, ready: int
) -> None:
    empty = native.series(name, [100.0] * short, period)
    assert empty.begin == 0
    assert empty.values == ()
    first = native.series(name, [100.0] * ready, period)
    assert first.begin == ready - 1
    assert len(first.values) == 1


def test_atr_warmup_consumes_one_bar_but_product_has_fourteen_ranges(
    native: TalibReference,
) -> None:
    assert native.atr([101.0] * 14, [99.0] * 14, [100.0] * 14).values == ()
    assert native.atr([101.0] * 15, [99.0] * 15, [100.0] * 15).values == (2.0,)
    assert _bridge_atr(
        native,
        [
            replace(_bar(index, Decimal(100)), high=Decimal(101), low=Decimal(99))
            for index in range(14)
        ],
    ) == (2.0,)


def test_nan_and_short_history_are_distinct_from_valid_numeric_comparison(
    native: TalibReference,
) -> None:
    values = _varied(60)
    values[30] = math.nan
    result = native.series("EMA", values, 20)
    assert all(math.isfinite(value) for value in result.values[:11])
    assert all(math.isnan(value) for value in result.values[11:])
    with pytest.raises(ValueError, match="finite"):
        replace(_bar(0, Decimal(100)), close=Decimal("NaN"))
    short = bar_context(
        _bars(_varied(49)), Timeframe.H1, 49 * Timeframe.H1.milliseconds, htf_bars=()
    )
    assert short.state is BarState.INSUFFICIENT
    assert short.values is None


@pytest.mark.parametrize("problem", ["gap", "forming", "symbol", "kind", "timeframe"])
def test_dirty_causal_window_is_unknown_and_never_filled_for_the_oracle(problem: str) -> None:
    bars = _bars(_varied(60))
    if problem == "gap":
        del bars[-2]
    elif problem == "forming":
        bars[-1] = replace(bars[-1], closed=False)
    elif problem == "symbol":
        bars[-1] = replace(bars[-1], symbol="OTHERUSDT")
    elif problem == "kind":
        bars[-1] = replace(bars[-1], kind=CandleKind.MARK)
    else:
        bars[-1] = replace(
            bars[-1],
            timeframe=Timeframe.M15,
            close_time_ms=bars[-1].open_time_ms + Timeframe.M15.milliseconds - 1,
        )
    result = bar_context(bars, Timeframe.H1, 60 * Timeframe.H1.milliseconds, htf_bars=())
    assert result.state is BarState.UNKNOWN
    assert result.values is None


def test_future_values_and_older_seed_history_cannot_change_causal_comparison(
    native: TalibReference,
) -> None:
    bars = _bars(_varied(170))
    moment = 170 * Timeframe.H1.milliseconds
    original = bar_context(bars, Timeframe.H1, moment, htf_bars=())
    cut = bar_context(bars[-150:], Timeframe.H1, moment, htf_bars=())
    assert original.values == cut.values
    poisoned = [_bar(index, Decimal(1_000_000)) for index in range(170, 175)]
    assert (
        bar_context([*bars, *poisoned], Timeframe.H1, moment, htf_bars=()).values == original.values
    )
    closes = [float(bar.close) for bar in bars[-150:]]
    extended = [*closes, 1_000_000.0, 1.0]
    for name, period in (("EMA", 20), ("RSI", 14), ("MAX", 20), ("MIN", 20)):
        before = native.series(name, closes, period)
        after = native.series(name, extended, period)
        assert after.begin == before.begin
        assert after.values[: len(before.values)] == before.values


def test_zero_range_and_flat_public_context_keep_absent_scales(native: TalibReference) -> None:
    bars = [
        replace(_bar(index, Decimal(100)), high=Decimal(100), low=Decimal(100))
        for index in range(60)
    ]
    result = bar_context(bars, Timeframe.H1, 60 * Timeframe.H1.milliseconds, htf_bars=())
    assert result.state is BarState.OK
    assert result.values is not None
    assert result.values.atr_ref == 0
    assert result.values.rsi14 is None
    assert result.values.ema_gap_atr is None
    assert result.values.move_atr is None
    assert native.atr([100.0] * 60, [100.0] * 60, [100.0] * 60).values == (0.0,) * 46
    assert native.series("RSI", [100.0] * 60, 14).values == (0.0,) * 46


@pytest.mark.parametrize("direction", [-1, 0, 1])
def test_adx_flat_and_unidirectional_hand_goldens(
    native: TalibReference, hand: dict[str, Any], direction: int
) -> None:
    bars = _bars([100.0 + direction * index for index in range(50)])
    actual = native.adx(
        [float(bar.high) for bar in bars],
        [float(bar.low) for bar in bars],
        [float(bar.close) for bar in bars],
    )
    exact = Fraction(hand["adx14_flat_or_trend"]["flat" if direction == 0 else "trend"])
    assert actual.begin == 27
    assert actual.values == (float(exact),) * 23
    assert _adx(bars) == Decimal(exact.numerator) / Decimal(exact.denominator)


def test_nonuniform_adx_seed_difference_has_a_hand_derived_nonzero_native_result(
    native: TalibReference, hand: dict[str, Any]
) -> None:
    # DM+14 on transition1, DM-14 on transition14, all other DM zero.
    # Product's full14 seed has equal plus/minus, hence DX/ADX zero.
    # C's initial13 seed is smoothed BEFORE transition14: plus13/minus14,
    # so every exact subsequent DX/ADX is100/27, not zero.
    closes = [100.0, *([114.0] * 13), *([100.0] * 15)]
    bars = _bars(closes)
    highs, lows = [float(bar.high) for bar in bars], [float(bar.low) for bar in bars]
    result = native.adx(highs, lows, closes)
    golden = hand["adx14_seed_difference"]
    exact = Fraction(golden["native_exact"])
    assert result.begin == golden["native_begin"]
    assert _adx(bars) == Decimal(golden["product_exact"])
    bounds = adx_seed_envelopes(highs, lows, closes)
    for actual, bound in zip(result.values, bounds, strict=True):
        _matches(actual, exact, bound)
        assert not bound.contains(Fraction(0))


def test_adx_short_history_and_bounded_window_prefix(native: TalibReference) -> None:
    bars = _bars(_varied(180))
    assert _adx(bars[:28]) is None
    assert _adx(bars[:29]) is not None
    short = native.adx(
        [float(bar.high) for bar in bars[:27]],
        [float(bar.low) for bar in bars[:27]],
        [float(bar.close) for bar in bars[:27]],
    )
    assert short.begin == 0
    assert short.values == ()
    first = native.adx(
        [float(bar.high) for bar in bars[:28]],
        [float(bar.low) for bar in bars[:28]],
        [float(bar.close) for bar in bars[:28]],
    )
    assert first.begin == 27
    assert len(first.values) == 1
    assert _adx(bars) == _adx(bars[-150:])
    tail = bars[-150:]
    before = native.adx(
        [float(bar.high) for bar in tail],
        [float(bar.low) for bar in tail],
        [float(bar.close) for bar in tail],
    )
    extended = [*tail, _bar(180, Decimal(1_000_000))]
    after = native.adx(
        [float(bar.high) for bar in extended],
        [float(bar.low) for bar in extended],
        [float(bar.close) for bar in extended],
    )
    assert after.values[: len(before.values)] == before.values


@pytest.mark.parametrize(("name", "remaining"), [("MAX", (120.0, 121.0)), ("MIN", (101.0, 102.0))])
def test_raw_min_max_leading_nan_expires_with_its_window(
    native: TalibReference, name: str, remaining: tuple[float, float]
) -> None:
    # Native raw-array semantics are recorded, never used to fill a dirty
    # Candle window. C MAX/MIN initializes its first extremum from the leading
    # NaN; the next complete window recomputes after that observation expires.
    values = [math.nan, *(float(index) for index in range(101, 122))]
    result = native.series(name, values, 20)
    assert result.begin == 19
    assert math.isnan(result.values[0])
    assert result.values[1:] == remaining
