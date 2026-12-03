"""Real test-only TA-Lib ATR14 comparisons for the original CRP3 public input.

The fixture's first true ranges are all 14, so the different first-range seed
policies agree. The final two ranges, 28 and 29, produce exact ATRs 15 and 16.
For pinned C 0.8.3 binary64 FMA, alpha=0x12492492492492/2**56 and
beta=0x1db6db6db6db6e/2**53: the three rounded steps are 14, 15, 16.
Each pre-round residual is strictly below half an ULP. This is a bounded
closed-form comparison, not a claim that arbitrary Fraction and float paths
are bit-identical. Only this test converts original prices to float arrays.
"""

import importlib
import math
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from importlib.metadata import version

import numpy as np
import pytest

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.scan_features import bar_primitives
from trader_domain.scan_vocab import BarState

_START_MS = 1_800_000_000_000
_MINUTE_MS = 60_000


def _bar(index: int, *, span: int = 14) -> Candle:
    open_ms = _START_MS + index * _MINUTE_MS
    return Candle(
        symbol="BTCUSDT",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + _MINUTE_MS - 1,
        open=Decimal(1000),
        high=Decimal(1000 + span),
        low=Decimal(1000),
        close=Decimal(1000),
        volume=Decimal(1),
        quote_volume=Decimal(1000),
        trades=1,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=True,
    )


def _history(count: int, *, start: int = 0) -> tuple[Candle, ...]:
    spans = (14,) * (count - 2) + (28, 29)
    return tuple(_bar(start + index, span=span) for index, span in enumerate(spans))


def _oracle_atr(bars: Sequence[Candle], *, nan_high_index: int | None = None) -> tuple[float, ...]:
    # The mandatory real package must import successfully; there is no skip or fallback.
    talib = importlib.import_module("talib")
    high = np.asarray([float(bar.high) for bar in bars], dtype=np.float64)
    low = np.asarray([float(bar.low) for bar in bars], dtype=np.float64)
    close = np.asarray([float(bar.close) for bar in bars], dtype=np.float64)
    if nan_high_index is not None:
        high[nan_high_index] = np.nan
    values = talib.ATR(high, low, close, timeperiod=14)
    return tuple(float(value) for value in values)


def _native_atr(bars: Sequence[Candle], evaluated: Candle) -> Fraction:
    result = bar_primitives(bars, Timeframe.M1, evaluated.open_time_ms, tick=Decimal("0.01"))
    assert result.state is BarState.OK
    assert result.classes is not None
    return result.classes.atr_ref


def test_real_oracle_has_the_selected_wrapper_c_version_and_default_atr_policy() -> None:
    talib = importlib.import_module("talib")
    assert version("TA-Lib") == "0.8.3"
    c_version = talib.__ta_version__
    assert isinstance(c_version, bytes)
    assert c_version.split()[0] == b"0.8.3"
    assert talib.get_compatibility() == 0
    assert talib.get_unstable_period("ATR") == 0


@pytest.mark.parametrize("count", [21, 50, 150])
def test_original_crp3_atr_matches_the_real_oracle_at_the_preceding_boundary(count: int) -> None:
    prior = _history(count)
    evaluated = _bar(count, span=50_000)
    oracle = _oracle_atr(prior)
    assert oracle[-1] == 16.0
    assert _native_atr((*prior, evaluated), evaluated) == Fraction.from_float(oracle[-1])
    assert _native_atr((*prior, replace(evaluated, high=Decimal(2000))), evaluated) == 16


def test_prices_after_the_evaluated_bar_cannot_change_the_original_atr() -> None:
    prior = _history(150)
    evaluated = _bar(150)
    baseline = _native_atr((*prior, evaluated), evaluated)
    for span in (1, 100_000):
        future = tuple(_bar(index, span=span) for index in range(151, 155))
        assert _native_atr((*prior, evaluated, *future), evaluated) == baseline
    assert baseline == Fraction.from_float(_oracle_atr(prior)[-1]) == 16


def test_only_the_last_150_original_preceding_bars_seed_the_replay_atr() -> None:
    prior = _history(150, start=50)
    evaluated = _bar(200)
    baseline = _native_atr((*prior, evaluated), evaluated)
    for span in (1, 10_000):
        older = tuple(_bar(index, span=span) for index in range(50))
        assert _native_atr((*older, *prior, evaluated), evaluated) == baseline
    assert baseline == Fraction.from_float(_oracle_atr(prior)[-1]) == 16


@pytest.mark.parametrize("count", [13, 14, 15, 20])
def test_oracle_nan_lookback_and_native_insufficient_warmup_remain_distinct(count: int) -> None:
    prior = tuple(_bar(index) for index in range(count))
    evaluated = _bar(count)
    oracle = _oracle_atr(prior)
    assert len(oracle) == count
    assert all(math.isnan(value) for value in oracle[:14])
    if count >= 15:
        assert oracle[-1] == 14.0
    result = bar_primitives(
        (*prior, evaluated), Timeframe.M1, evaluated.open_time_ms, tick=Decimal("0.01")
    )
    assert result.state is BarState.INSUFFICIENT
    assert result.clean_bars == count + 1
    assert result.classes is None


def test_real_oracle_internal_nan_does_not_create_an_accepted_native_price() -> None:
    prior = _history(50)
    oracle = _oracle_atr(prior, nan_high_index=30)
    assert all(math.isfinite(value) for value in oracle[14:30])
    assert all(math.isnan(value) for value in oracle[30:])
    with pytest.raises(ValueError, match="high must be a finite Decimal"):
        replace(prior[30], high=Decimal("NaN"))


@pytest.mark.parametrize("fault", ["gap", "forming", "mark"])
def test_finite_oracle_arrays_do_not_override_native_source_availability(fault: str) -> None:
    prior = _history(50)
    if fault == "gap":
        unavailable = prior[:-1]
    elif fault == "forming":
        unavailable = (*prior[:-1], replace(prior[-1], closed=False))
    else:
        unavailable = (*prior[:-1], replace(prior[-1], kind=CandleKind.MARK))
    assert math.isfinite(_oracle_atr(unavailable)[-1])
    evaluated = _bar(50)
    result = bar_primitives(
        (*unavailable, evaluated), Timeframe.M1, evaluated.open_time_ms, tick=Decimal("0.01")
    )
    assert result.state is BarState.UNKNOWN
    assert result.classes is None
