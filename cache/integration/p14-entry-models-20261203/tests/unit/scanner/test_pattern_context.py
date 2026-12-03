"""Hand edges, independent Fraction replay and leakage controls for r5d (Linux pending).

Every pivot fixture is published by the existing SwingEngine via swing_pivots(). Controls
name the causal changes they detect; no mutation kill is claimed before Linux execution.
Mutation/node table: completed-state check -> test_record_contract_refusals[potential];
prior >= changed to > -> test_prior_trend_three_atr_boundary; yearly thirds strict ->
test_yearly_thirds_and_short_history; volume 1.1/strictness -> test_volume_shape_edges;
current volume in baseline -> test_breakout_volume_uses_only_thirty_prior_bars;
future +2 volume -> test_extreme_volume_waits_for_two_closed_bars;
BTC >= -> test_btc_sma_equality_is_bear; NearOpp <= -> test_near_opposing_strict_edges;
future rows consumed -> test_future_perturbations_do_not_change_context.
"""

from dataclasses import asdict, replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from typing import Any, Final, cast

import pytest

from tests.unit.scanner.oracles.pattern_reference import RefBar, RefPivot, reference_context
from tests.unit.scanner.support import candle
from tests.unit.scanner.test_swing_pivots import BASE_MS, GOLDEN, HOUR_MS
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.pattern_context import (
    FORMULA_TAG,
    ContextState,
    MarketProxy,
    PatternRecord,
    PatternSide,
    PatternState,
    VolumeFlag,
    VolumeShape,
    YearBand,
    pattern_context,
    pattern_size,
    prior_trend,
)
from trader_domain.swing_pivots import (
    DEFAULT_ZIGZAG,
    PivotMode,
    SwingDegree,
    SwingPivot,
    SwingSpec,
    swing_pivots,
)

SYMBOL: Final = "ALTUSDT"
DAY: Final = Timeframe.D1.milliseconds


def _fixture(scale: str = "1") -> tuple[PatternRecord, list[Candle]]:
    factor = Decimal(scale)
    bars = [
        candle(
            SYMBOL,
            Timeframe.H1,
            BASE_MS + index * HOUR_MS,
            cast("tuple[str, str, str, str]", tuple(str(Decimal(value) * factor) for value in row)),
        )
        for index, row in enumerate(GOLDEN)
    ]
    pivots = swing_pivots(bars, DEFAULT_ZIGZAG)
    origin, *structure = pivots
    pattern = PatternRecord(
        pattern_type="REVERSAL_TOP",
        symbol=SYMBOL,
        timeframe=Timeframe.H1,
        degree=SwingDegree.BASE,
        state=PatternState.COMPLETE,
        side=PatternSide.TOP,
        pivots=tuple(structure),
        trend_origin=origin,
        breakout_level=Decimal(125) * factor,
        invalidation_level=Decimal(138) * factor,
        min_target=Decimal(100) * factor,
        max_target=origin.price,
        breakout_bar=bars[-1],
        atr=Decimal(10),
        as_of_open_ms=bars[-1].open_time_ms,
    )
    return pattern, bars


def _daily(
    pattern: PatternRecord, count: int, *, low: str = "56", high: str = "146", btc: bool = False
) -> list[Candle]:
    end = pattern.breakout_bar.open_time_ms // DAY * DAY
    return [
        candle(
            "BTCUSDT" if btc else SYMBOL,
            Timeframe.D1,
            end - (count - index) * DAY,
            ("100", high, low, "100"),
        )
        for index in range(count)
    ]


def _volume(bar: Candle, value: str) -> Candle:
    amount = Decimal(value)
    return replace(bar, volume=amount, taker_buy_volume=amount / 2)


def _ref_bar(bar: Candle) -> RefBar:
    return RefBar(
        bar.symbol,
        bar.timeframe.milliseconds,
        bar.open_time_ms,
        bar.closed,
        bar.kind.value,
        Fraction(bar.high),
        Fraction(bar.low),
        Fraction(bar.close),
        Fraction(bar.volume),
        Fraction(bar.taker_buy_volume),
    )


def _ref_pivot(pivot: SwingPivot) -> RefPivot:
    return RefPivot(
        pivot.pivot_type.value, Fraction(pivot.price), pivot.pivot_open_ms, pivot.confirm_open_ms
    )


def test_record_state_size_and_genuine_pivots() -> None:
    pattern, bars = _fixture()
    assert FORMULA_TAG == "pattern_context.1"
    assert pattern.complete
    assert not replace(pattern, state=PatternState.FORMING).complete
    assert [pivot.price for pivot in pattern.pivots] == [Decimal(130), Decimal(88), Decimal(138)]
    size = pattern_size(pattern)
    assert (size.height_pct, size.height_atr, size.width_bars) == (Fraction(40), Fraction(5), 12)
    context = pattern_context(pattern, bars)
    assert context.state is ContextState.OK
    assert context.extreme_volume[-1][1] is not None


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"pattern_type": "potential top"}, id="grammar"),
        pytest.param({"pattern_type": "TOP__A"}, id="empty-token"),
        pytest.param({"state": "COMPLETE"}, id="state-enum"),
        pytest.param({"degree": "BASE"}, id="degree-enum"),
        pytest.param({"side": "TOP"}, id="side-enum"),
        pytest.param({"pivots": ()}, id="empty-pivots"),
        pytest.param({"as_of_open_ms": True}, id="boolean-time"),
        pytest.param({"atr": Decimal(0)}, id="atr-zero"),
        pytest.param({"atr": Decimal("NaN")}, id="atr-nan"),
        pytest.param({"atr": Decimal("1E32")}, id="atr-large"),
        pytest.param({"atr": Decimal("1E-1000033")}, id="atr-small"),
        pytest.param({"atr": Decimal("1" * 35 + "E-10")}, id="atr-digits"),
        pytest.param({"max_target": Decimal(91)}, id="full-retracement"),
        pytest.param({"min_target": Decimal(126)}, id="target-direction"),
        pytest.param({"invalidation_level": Decimal(124)}, id="invalidation-direction"),
        pytest.param({"breakout_level": Decimal(116)}, id="potential"),
        pytest.param({"volume_flags": (VolumeFlag.HEAVY, VolumeFlag.HEAVY)}, id="duplicate-flag"),
        pytest.param({"volume_flags": ("HEAVY",)}, id="flag-enum"),
    ],
)
def test_record_contract_refusals(change: dict[str, Any]) -> None:
    pattern, _ = _fixture()
    with pytest.raises((TypeError, ValueError)):
        replace(pattern, **change)


def test_record_refuses_wrong_run_order_origin_and_unclosed_breakout() -> None:
    pattern, bars = _fixture()
    other = swing_pivots([replace(bar, symbol="OTHERUSDT") for bar in bars], DEFAULT_ZIGZAG)
    for change in (
        {"pivots": (pattern.pivots[0], other[2])},
        {"pivots": tuple(reversed(pattern.pivots))},
        {"pivots": (*pattern.pivots, pattern.pivots[-1])},
        {"trend_origin": pattern.pivots[0]},
        {"breakout_bar": replace(bars[-1], closed=False)},
        {"breakout_bar": replace(bars[-1], kind=CandleKind.MARK)},
    ):
        with pytest.raises(ValueError, match=r"pivots|origin|breakout"):
            replace(pattern, **change)


def test_prior_trend_three_atr_boundary() -> None:
    pattern, _ = _fixture("0.75")  # Published first high97.5 minus prior low67.5 =30.
    assert prior_trend(pattern).net_move == 30
    assert prior_trend(pattern).price_passed
    assert prior_trend(pattern).passed
    assert not prior_trend(replace(pattern, atr=Decimal("10.000000001"))).passed


def test_higher_degree_trend_is_the_alternative_to_the_price_test() -> None:
    pattern, _ = _fixture()
    # Constant10 true ranges: 5-unit close steps with 5-unit wicks. Successive completed
    # highs and lows both rise10, exceeding the higher-degree state's 2.5 tolerance.
    closes = [100] * 14 + [
        *range(105, 151, 5),
        *range(145, 109, -5),
        *range(115, 161, 5),
        *range(155, 119, -5),
        *range(125, 171, 5),
        *range(165, 129, -5),
    ]
    bars = [
        candle(
            SYMBOL,
            Timeframe.H1,
            BASE_MS + index * HOUR_MS,
            (str(close), str(close + 5), str(close - 5), str(close)),
        )
        for index, close in enumerate(closes)
    ]
    spec = SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=SwingDegree.INTERMEDIATE)
    higher = swing_pivots(bars, spec)
    bo = replace(
        pattern.breakout_bar,
        open_time_ms=bars[-1].open_time_ms,
        close_time_ms=bars[-1].close_time_ms,
    )
    pattern = replace(pattern, atr=Decimal(20), breakout_bar=bo, as_of_open_ms=bo.open_time_ms)
    reading = prior_trend(pattern, higher_pivots=higher)
    assert not reading.price_passed
    assert reading.higher_state.value == "UP"
    assert reading.passed
    with pytest.raises(ValueError, match=r"next degree"):
        prior_trend(pattern, higher_pivots=pattern.pivots)


def test_bottom_record_uses_its_own_direction() -> None:
    pattern, rows = _fixture()
    bars = [
        replace(
            row, open=300 - row.open, high=300 - row.low, low=300 - row.high, close=300 - row.close
        )
        for row in rows
    ]
    origin, *structure = swing_pivots(bars, DEFAULT_ZIGZAG)
    bottom = replace(
        pattern,
        side=PatternSide.BOTTOM,
        pivots=tuple(structure),
        trend_origin=origin,
        breakout_level=Decimal(175),
        invalidation_level=Decimal(162),
        min_target=Decimal(200),
        max_target=origin.price,
        breakout_bar=bars[-1],
    )
    assert bottom.complete
    assert prior_trend(bottom).net_move == 40
    assert prior_trend(bottom).passed
    assert pattern_context(bottom, bars).state is ContextState.OK


@pytest.mark.parametrize(
    ("low", "high", "band", "position"),
    [
        ("86", "176", YearBand.MIDDLE, Fraction(1, 3)),
        ("56", "146", YearBand.HIGH, Fraction(2, 3)),
        ("87", "177", YearBand.LOW, Fraction(29, 90)),
    ],
)
def test_yearly_thirds_and_short_history(
    low: str, high: str, band: YearBand, position: Fraction
) -> None:
    pattern, bars = _fixture()
    daily = _daily(pattern, 365, low=low, high=high)
    result = pattern_context(pattern, bars, daily_bars=daily)
    assert (result.year_band, result.year_pos) == (band, position)
    short = pattern_context(pattern, bars, daily_bars=daily[1:])
    assert (short.year_band, short.year_pos) == (YearBand.SHORT_HISTORY, None)


@pytest.mark.parametrize(
    ("left", "middle", "right", "shape"),
    [
        ("11", "10", "11", VolumeShape.U),
        ("10", "11", "10", VolumeShape.DOME),
        ("10.999", "10", "11", VolumeShape.NEITHER),
    ],
)
def test_volume_shape_edges(left: str, middle: str, right: str, shape: VolumeShape) -> None:
    pattern, bars = _fixture()
    # Pattern bars17..29 inclusive: thirds [17..20], [21..24], [25..29].
    rows = [
        _volume(bar, left if index < 21 else middle if index < 25 else right)
        if 17 <= index <= 29
        else _volume(bar, "10")
        for index, bar in enumerate(bars)
    ]
    pattern = replace(pattern, breakout_bar=rows[-1])
    assert pattern_context(pattern, rows).volume_shape is shape


def test_breakout_volume_uses_only_thirty_prior_bars() -> None:
    pattern, bars = _fixture()
    rows = [_volume(bar, "10") for bar in bars]
    pattern = replace(pattern, breakout_bar=rows[-1])
    assert pattern_context(pattern, rows).breakout_heavy is False
    rows[-1] = _volume(rows[-1], "10.0001")
    pattern = replace(pattern, breakout_bar=rows[-1])
    assert pattern_context(pattern, rows).breakout_heavy is True
    rows[-1] = replace(rows[-1], taker_buy_volume=Decimal(100))
    pattern = replace(pattern, breakout_bar=rows[-1])
    assert pattern_context(pattern, rows).taker_share is None
    rows = [_volume(bar, "0") for bar in bars]
    rows[1] = _volume(rows[1], "1000")
    rows[-1] = _volume(rows[-1], "1")
    pattern = replace(pattern, breakout_bar=rows[-1])
    # A wrong baseline including BO and dropping prior bar1 would turn this into HEAVY.
    assert pattern_context(pattern, rows).breakout_heavy is False


def test_extreme_volume_waits_for_two_closed_bars() -> None:
    pattern, bars = _fixture()
    # Last pivot29 confirms31, so both right bars are now closed. A fractal N1 can confirm
    # earlier: obtain its pivots through the same genuine engine, never fabricate a record.
    fractal = swing_pivots(bars, SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=1))
    pair = next(
        (a, b)
        for a, b in pairwise(fractal)
        if a.pivot_type.value == "LOW"
        and b.pivot_type.value == "HIGH"
        and b.confirm_open_ms == b.pivot_open_ms + HOUR_MS
    )
    origin, high = pair
    snapshot_index = (high.confirm_open_ms - BASE_MS) // HOUR_MS
    before = replace(
        pattern,
        state=PatternState.FORMING,
        pivots=(high,),
        trend_origin=origin,
        max_target=origin.price,
        min_target=origin.price,
        breakout_level=high.price,
        invalidation_level=high.price,
        breakout_bar=bars[snapshot_index],
        as_of_open_ms=bars[snapshot_index].open_time_ms,
    )
    assert pattern_context(before, bars).extreme_volume == ((high.pivot_open_ms, None),)
    after = replace(
        before,
        breakout_bar=bars[snapshot_index + 1],
        as_of_open_ms=bars[snapshot_index + 1].open_time_ms,
    )
    assert pattern_context(after, bars).extreme_volume[0][1] is not None


def test_btc_sma_equality_is_bear() -> None:
    pattern, bars = _fixture()
    btc = _daily(pattern, 200, btc=True)
    result = pattern_context(pattern, bars, btc_daily_bars=btc)
    assert (result.proxy, result.with_trend) == (MarketProxy.BEAR, True)
    btc[-1] = replace(btc[-1], close=Decimal(101))
    result = pattern_context(pattern, bars, btc_daily_bars=btc)
    assert (result.proxy, result.with_trend) == (MarketProxy.BULL, False)
    assert pattern_context(pattern, bars, btc_daily_bars=btc[1:]).proxy is MarketProxy.INSUFFICIENT


def test_daily_hygiene_and_zero_range_are_not_imputed() -> None:
    pattern, bars = _fixture()
    daily = _daily(pattern, 365)
    assert (
        pattern_context(pattern, bars, daily_bars=[*daily[:10], *daily[11:]]).state
        is ContextState.UNKNOWN
    )
    dirty = [*daily[:-1], replace(daily[-1], closed=False)]
    assert pattern_context(pattern, bars, daily_bars=dirty).state is ContextState.UNKNOWN
    mixed = [*daily[:-1], replace(daily[-1], symbol="OTHERUSDT")]
    assert pattern_context(pattern, bars, daily_bars=mixed).state is ContextState.UNKNOWN
    flat = _daily(pattern, 365, low="100", high="100")
    result = pattern_context(pattern, bars, daily_bars=flat)
    assert (result.year_band, result.year_pos) == (YearBand.UNKNOWN, None)


def test_apex_is_an_explicit_coordinate_and_never_imputed() -> None:
    pattern, bars = _fixture()
    assert pattern_context(pattern, bars).apex_fraction is None
    assert pattern_context(
        pattern, bars, apex_open_ms=BASE_MS + 45 * HOUR_MS
    ).apex_fraction == Fraction(1, 2)
    for apex in (pattern.pivots[0].pivot_open_ms, BASE_MS, True):
        with pytest.raises(ValueError, match=r"apex_open_ms"):
            pattern_context(pattern, bars, apex_open_ms=apex)


def _opposing(bars: list[Candle], shift: str) -> SwingPivot:
    delta = Decimal(shift)
    moved = [
        replace(
            row,
            open=row.open + delta,
            high=row.high + delta,
            low=row.low + delta,
            close=row.close + delta,
        )
        for row in bars
    ]
    return swing_pivots(moved, DEFAULT_ZIGZAG)[2]  # LOW88 +shift, confirmed25.


def test_near_opposing_strict_edges() -> None:
    pattern, bars = _fixture()
    pattern = replace(pattern, atr=Decimal("2.9"))
    obstacle = _opposing(bars, "22.2")  # 116 -110.2 =5.8, exactly5% and2ATR.
    result = pattern_context(pattern, bars, opposing_pivots=(obstacle,))
    assert (result.near_pct, result.near_atr, result.near) == (Fraction(5), Fraction(2), False)
    assert (
        pattern_context(
            replace(pattern, atr=Decimal("2.900000001")), bars, opposing_pivots=(obstacle,)
        ).near
        is True
    )
    assert (
        pattern_context(pattern, bars, opposing_pivots=(_opposing(bars, "22.200000001"),)).near
        is True
    )


@pytest.mark.parametrize("fault", ["gap", "forming", "symbol", "kind", "duplicate"])
def test_consumed_data_faults_are_unknown(fault: str) -> None:
    pattern, bars = _fixture()
    if fault == "gap":
        bars.pop(18)
    elif fault == "duplicate":
        bars.insert(18, bars[18])
    elif fault == "forming":
        bars[18] = replace(bars[18], closed=False)
    elif fault == "symbol":
        bars[18] = replace(bars[18], symbol="OTHERUSDT")
    else:
        bars[18] = replace(bars[18], kind=CandleKind.MARK)
    assert pattern_context(pattern, bars).state is ContextState.UNKNOWN


def test_future_perturbations_do_not_change_context() -> None:
    pattern, bars = _fixture()
    daily, btc = _daily(pattern, 365), _daily(pattern, 200, btc=True)
    expected = pattern_context(pattern, bars, daily_bars=daily, btc_daily_bars=btc)
    future = replace(
        bars[-1],
        open_time_ms=bars[-1].open_time_ms + HOUR_MS,
        close_time_ms=bars[-1].close_time_ms + HOUR_MS,
        closed=False,
        symbol="OTHERUSDT",
    )
    day = pattern.breakout_bar.open_time_ms // DAY * DAY
    future_day = candle("OTHERUSDT", Timeframe.D1, day, ("100", "999", "1", "100"))
    assert (
        pattern_context(
            pattern,
            [*bars, future],
            daily_bars=[*daily, future_day],
            btc_daily_bars=[*btc, future_day],
        )
        == expected
    )


@pytest.mark.parametrize("seed", range(6))
def test_product_matches_independent_fraction_reference(seed: int) -> None:
    pattern, bars = _fixture()
    rows = [
        _volume(bar, str(1 + (index * (seed + 3) + seed) % 23)) for index, bar in enumerate(bars)
    ]
    pattern = replace(pattern, breakout_bar=rows[-1])
    daily, btc = _daily(pattern, 365), _daily(pattern, 200, btc=True)
    apex = BASE_MS + 45 * HOUR_MS
    result = pattern_context(
        pattern,
        rows,
        daily_bars=daily,
        btc_daily_bars=btc,
        opposing_pivots=pattern.pivots,
        apex_open_ms=apex,
    )
    expected = reference_context(
        [_ref_bar(row) for row in rows],
        start_ms=pattern.pivots[0].pivot_open_ms,
        breakout_ms=rows[-1].open_time_ms,
        frame_ms=HOUR_MS,
        symbol=SYMBOL,
        side="TOP",
        breakout_level=Fraction(pattern.breakout_level),
        atr=Fraction(pattern.atr),
        pivots=[_ref_pivot(pivot) for pivot in pattern.pivots],
        daily=[_ref_bar(row) for row in daily],
        btc=[_ref_bar(row) for row in btc],
        opposing=[_ref_pivot(pivot) for pivot in pattern.pivots],
        apex_ms=apex,
    )
    actual = asdict(result)
    actual.pop("volume_flags")  # The reference compares primitive features, not flag packing.
    assert actual == expected
    assert result.apex_fraction == Fraction(14, 28)
