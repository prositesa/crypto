"""Coin statistics are shared; each mapped instrument keeps its own price-unit ATR.

All prices here are explicit synthetic closed series. The current default method
is used with enough H1/D1 history; no mapping, fee or source authority is donated.
"""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.risk.stats_support import (
    CLOCK,
    LAST_1D_OPEN,
    LAST_1H_OPEN,
    completeness_of,
    synthetic_bars,
)
from tests.unit.risk.support import make_method
from trader_domain import risk_evaluate
from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries, VolEstimate, VolQuality, vol_estimate
from trader_domain.venues import InstrumentKey

D = Decimal
_ONE: Final = D(1)
_HOURS: Final = 2160
_DAYS: Final = 400
_DECISION_COUNT: Final = 40
_ATR_PERIOD: Final = 14
_PATTERN: Final = (0, 1, -1, 2)
_TARGET: Final = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
_OTHER_TARGET: Final = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")


@pytest.fixture(scope="module")
def references() -> tuple[CoinSeries, ...]:
    rows: list[CoinSeries] = []
    for coin, price in (("BTC", D(100)), ("ETH", D(50))):
        symbol = f"{coin}USDT"
        hourly = synthetic_bars(
            symbol,
            Timeframe.H1,
            tuple(price + D(_PATTERN[index % len(_PATTERN)]) for index in range(_HOURS)),
            last_open_ms=LAST_1H_OPEN,
        )
        daily = synthetic_bars(
            symbol,
            Timeframe.D1,
            tuple(price + D(_PATTERN[index % len(_PATTERN)]) for index in range(_DAYS)),
            last_open_ms=LAST_1D_OPEN,
        )
        rows.append(
            CoinSeries(
                coin=coin,
                key=InstrumentKey(ContractVenue.USD_M, symbol),
                family=ContractFamily.CRYPTO_PERPETUAL,
                underlying=UnderlyingKind.COIN,
                bars_1h=hourly,
                bars_1d=daily,
                completeness_1h=completeness_of(hourly),
            )
        )
    return tuple(rows)


def _bars(key: InstrumentKey, half_range: Decimal = _ONE) -> tuple[Candle, ...]:
    bars = synthetic_bars(
        key.symbol,
        Timeframe.H1,
        (D(100),) * _DECISION_COUNT,
        last_open_ms=LAST_1H_OPEN,
    )
    return tuple(
        replace(bar, high=bar.close + half_range, low=bar.close - half_range) for bar in bars
    )


def _derive(
    references: tuple[CoinSeries, ...],
    links: Mapping[InstrumentKey, InstrumentKey] | None,
    *,
    bars: Mapping[InstrumentKey, tuple[Candle, ...]] | None = None,
) -> DerivedInputs:
    return derive_inputs(
        references,
        decision_bars={item.key: _bars(item.key) for item in references} if bars is None else bars,
        timeframe=Timeframe.H1,
        clock=CLOCK,
        method=make_method(),
        instrument_references=links,
    )


def test_none_empty_and_identity_links_retain_the_complete_reference_result(
    references: tuple[CoinSeries, ...],
) -> None:
    original = derive_inputs(
        references,
        decision_bars={item.key: _bars(item.key) for item in references},
        timeframe=Timeframe.H1,
        clock=CLOCK,
        method=make_method(),
    )
    for links in (None, {}, {item.key: item.key for item in references}):
        result = _derive(references, links)
        assert result == original
        assert result.derived_hash == original.derived_hash
        assert len(result.instruments) == len(references)


def test_one_coin_has_one_statistics_column_and_each_actual_instrument_has_its_own_atr(
    references: tuple[CoinSeries, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = references[0].key
    bars = {item.key: _bars(item.key) for item in references}
    bars[_TARGET], bars[_OTHER_TARGET] = _bars(_TARGET, D(3)), _bars(_OTHER_TARGET, D(7))
    original = _derive(references, None, bars=bars)
    actual_vol = vol_estimate
    calls: list[str] = []

    def counted(item: CoinSeries, *, clock: BarClock, method: RiskMethod) -> VolEstimate:
        calls.append(item.coin)
        return actual_vol(item, clock=clock, method=method)

    monkeypatch.setattr(risk_evaluate, "vol_estimate", counted)
    result = _derive(references, {_TARGET: ref, ref: ref, _OTHER_TARGET: ref}, bars=bars)
    assert sorted(calls) == sorted(item.coin for item in references)
    assert result.cvar_model == original.cvar_model
    assert result.stress_moves == original.stress_moves
    assert result.scenario_set_hash == original.scenario_set_hash
    assert result.cvar_model.matrix.coins == tuple(sorted(item.coin for item in references))
    reference, inverse, bybit = (result.instrument(key) for key in (ref, _TARGET, _OTHER_TARGET))
    assert reference is not None
    assert inverse is not None
    assert bybit is not None
    assert reference.volatility.quality is VolQuality.OK
    assert inverse.volatility is reference.volatility
    assert bybit.volatility is reference.volatility
    assert reference.atr.atr == D(2)
    assert inverse.atr.atr == D(6)
    assert bybit.atr.atr == D(14)
    assert len(result.instruments) == len(references) + 2


def test_actual_price_units_scale_atr_without_scaling_coin_volatility(
    references: tuple[CoinSeries, ...],
) -> None:
    ref = references[0].key
    bars = {item.key: _bars(item.key) for item in references}
    bars[_TARGET] = _bars(_TARGET)
    original = _derive(references, {_TARGET: ref}, bars=bars)
    factor = D(1000)
    bars[_TARGET] = tuple(
        replace(
            bar,
            open=bar.open * factor,
            high=bar.high * factor,
            low=bar.low * factor,
            close=bar.close * factor,
        )
        for bar in bars[_TARGET]
    )
    result = _derive(references, {_TARGET: ref}, bars=bars)
    before, after = original.instrument(_TARGET), result.instrument(_TARGET)
    assert before is not None
    assert after is not None
    assert before.atr.atr is not None
    assert after.atr.atr is not None
    assert Fraction(after.atr.atr) == Fraction(factor) * Fraction(before.atr.atr)
    assert after.volatility == before.volatility
    assert result.cvar_model == original.cvar_model


@pytest.mark.parametrize("present", [False, True])
def test_missing_or_empty_actual_bars_do_not_borrow_the_reference_atr(
    references: tuple[CoinSeries, ...], *, present: bool
) -> None:
    bars = {item.key: _bars(item.key) for item in references}
    if present:
        bars[_TARGET] = ()
    result = _derive(references, {_TARGET: references[0].key}, bars=bars)
    row = result.instrument(_TARGET)
    assert row is not None
    assert row.volatility.quality is VolQuality.OK
    assert row.atr.quality is VolQuality.INSUFFICIENT
    assert row.atr.atr is None


@pytest.mark.parametrize("fault", ["reference", "remap", "target-type", "reference-type"])
def test_invalid_reference_association_refuses_before_statistics(
    references: tuple[CoinSeries, ...], monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    ref = references[0].key
    target = _TARGET
    if fault == "reference":
        ref = InstrumentKey(ContractVenue.USD_M, "MISSINGUSDT")
    elif fault == "remap":
        target = references[1].key
    elif fault == "target-type":
        target = replace(target)
        object.__setattr__(target, "segment", target.segment.value)
    else:
        ref = replace(ref)
        object.__setattr__(ref, "segment", ref.segment.value)

    def forbidden(*_args: object, **_kwargs: object) -> VolEstimate:
        pytest.fail("invalid association reached statistics")

    monkeypatch.setattr(risk_evaluate, "vol_estimate", forbidden)
    with pytest.raises(ValueError, match=r"."):
        _derive(references, {target: ref})


@pytest.mark.parametrize("fault", ["symbol", "timeframe", "key", "duplicate"])
def test_mapped_bars_require_actual_key_and_timeframe(
    references: tuple[CoinSeries, ...], fault: str
) -> None:
    bars = {item.key: _bars(item.key) for item in references}
    actual = _bars(_TARGET)
    if fault == "symbol":
        actual = tuple(replace(bar, symbol="OTHERUSDT") for bar in actual)
    elif fault == "timeframe":
        actual = synthetic_bars(
            _TARGET.symbol,
            Timeframe.D1,
            (D(100),) * _DECISION_COUNT,
            last_open_ms=LAST_1D_OPEN,
        )
    elif fault == "key":
        key = replace(_TARGET)
        object.__setattr__(key, "segment", key.segment.value)
        bars[key] = actual
    if fault == "duplicate":
        supplied: Mapping[InstrumentKey, tuple[Candle, ...]] = _RepeatedBars(bars)
    else:
        if fault != "key":
            bars[_TARGET] = actual
        supplied = bars
    with pytest.raises(ValueError, match=r"."):
        _derive(references, {_TARGET: references[0].key}, bars=supplied)


class _RepeatedBars(Mapping[InstrumentKey, tuple[Candle, ...]]):
    def __init__(self, bars: Mapping[InstrumentKey, tuple[Candle, ...]]) -> None:
        self._bars = bars

    def __getitem__(self, key: InstrumentKey) -> tuple[Candle, ...]:
        return self._bars[key]

    def __iter__(self) -> Iterator[InstrumentKey]:
        return iter((*self._bars, next(iter(self._bars))))

    def __len__(self) -> int:
        return len(self._bars) + 1


def test_explicit_reference_map_preserves_original_negative_quality(
    references: tuple[CoinSeries, ...],
) -> None:
    bars = {item.key: _bars(item.key) for item in references}
    actual = _bars(_TARGET)
    bars[_TARGET] = (*actual[:-1], replace(actual[-1], closed=False))
    result = _derive(references, {_TARGET: references[0].key}, bars=bars)
    row = result.instrument(_TARGET)
    assert row is not None
    assert row.atr.quality is VolQuality.INCOMPLETE
    assert row.atr.atr is None
    assert row.volatility.quality is VolQuality.OK


def test_wilder_atr_uses_actual_ranges_and_does_not_relabel_reference_bars(
    references: tuple[CoinSeries, ...],
) -> None:
    bars = {item.key: _bars(item.key) for item in references}
    actual = _bars(_TARGET)
    widened = D(5)
    bars[_TARGET] = (*actual[:-1], replace(actual[-1], high=D(100) + widened))
    result = _derive(references, {_TARGET: references[0].key}, bars=bars)
    row = result.instrument(_TARGET)
    assert row is not None
    assert row.atr.atr is not None
    # Previous true ranges are exactly 2; only the final high makes the range 6.
    expected = (Fraction(2) * (_ATR_PERIOD - 1) + Fraction(6)) / _ATR_PERIOD
    assert abs(Fraction(row.atr.atr) - expected) < Fraction(1, 10**30)
    assert actual[-1].high == D(101)
