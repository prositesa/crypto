"""W5-P01 Weis wave builder and WYK-F03 wave effort (P10 OP7-C knowledge part 3, slice r3d).

The rules of BATCH-5 6.1 and BATCH-7 WYK-F03 as ``trader_domain.weis_waves`` states them. W5-P01
acceptance test 1 (the book's three-tick listing, pp.141-143) stays OPEN: the book's data is
third-party and is not copied here; the golden replays below are synthetic with hand-computed
running totals. Acceptance test 2 is the leakage canary, test 3 the properties (directions
alternate, the length against R, the exact volume identity, equal closes hold the extreme), and
the product is compared field by field with the independent Fraction reference
(``oracles.wave_reference``) on generated series.

Every test here is UNRUN-PENDING-LINUX until the coordinator's Linux legs run it.
"""

from collections.abc import Iterator, Sequence
from dataclasses import fields, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final

import pytest

from tests.unit.scanner.oracles.wave_reference import (
    RefBar,
    RefConfig,
    RefEffort,
    RefOwn,
    RefResult,
    RefTail,
    reference_waves,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.weis_waves import (
    ABSORPTION_LEN,
    ABSORPTION_WVR,
    COARSE_MULT,
    DEFAULT_PARAMS,
    DOMINANCE_WAVES,
    EFFORT_LOOKBACK,
    K_R,
    M_COST,
    M_TICK,
    READY_WAVES,
    WAVES_FORMULA_TAG,
    ProvisionalWave,
    ScaleReading,
    WaveBuilder,
    WaveDirection,
    WaveEffort,
    WaveParams,
    WavePhase,
    WaveRecord,
    WaveReplay,
    WaveScale,
    WaveStep,
    build_waves,
    reading_id,
    reversal_size,
)

SYMBOL: Final = "ALTUSDT"
MINUTE: Final = 60_000
DAY: Final = 86_400_000
DAY0: Final = 20_400 * DAY
"""A UTC day boundary (2025-11-08); any would do."""
ONE: Final = Decimal(1)
ZERO: Final = Decimal(0)
UP: Final = WaveDirection.UP
DOWN: Final = WaveDirection.DOWN
BASE: Final = WaveScale.BASE
COARSE: Final = WaveScale.COARSE


def bar(minute: int, close: str, volume: str = "1", taker: str = "0") -> Candle:
    """A closed 1m TRADE bar opening ``minute`` minutes after DAY0, its four prices the close."""
    price, amount, bought = Decimal(close), Decimal(volume), Decimal(taker)
    open_ms = DAY0 + minute * MINUTE
    return Candle(
        symbol=SYMBOL,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + MINUTE - 1,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=amount,
        quote_volume=amount * price,
        trades=1,
        taker_buy_volume=bought,
        taker_buy_quote_volume=bought * price,
        closed=True,
    )


def zigzag(closes: Sequence[str], volumes: Sequence[str]) -> list[Candle]:
    """Bars at minutes 0, 1, 2, ... with these closes and volumes."""
    return [bar(i, c, v) for i, (c, v) in enumerate(zip(closes, volumes, strict=True))]


def replay(
    bars: Sequence[Candle],
    *,
    atr: str = "1",
    tick: str = "1",
    cost: str = "0",
    params: WaveParams = DEFAULT_PARAMS,
) -> WaveReplay:
    """``build_waves`` with one ATR_d for DAY0 and the two days after it. With the defaults the
    BASE reversal size is the tick floor 3 (0.08 x 1 < 3 x 1) and the COARSE one 7.5."""
    days = {DAY0 + k * DAY: Decimal(atr) for k in range(3)}
    return build_waves(
        bars,
        symbol=SYMBOL,
        atr_by_day=days,
        tick=Decimal(tick),
        cost_rt=Decimal(cost),
        params=params,
    )


def new_builder(tick: str = "1", cost: str = "0") -> WaveBuilder:
    return WaveBuilder(symbol=SYMBOL, tick=Decimal(tick), cost_rt=Decimal(cost))


def of(waves: Sequence[WaveRecord], scale: WaveScale) -> list[WaveRecord]:
    return [wave for wave in waves if wave.scale is scale]


def at(minute: int) -> int:
    return DAY0 + minute * MINUTE


BASE_ID: Final = reading_id(DEFAULT_PARAMS, BASE, ONE, ZERO)


def first_effort(wv: str, wv_bar: str, divergence_b: bool | None) -> WaveEffort:
    """The effort of a wave with fewer than two earlier waves: only WV, WVbar and (b) known."""
    return WaveEffort(
        wv=Decimal(wv),
        wv_bar=Decimal(wv_bar),
        wv_r=None,
        harmony=None,
        divergence_a=None,
        divergence_b=divergence_b,
        absorption=None,
        dominance_flip=None,
    )


# --- frozen defaults and the reading id ---------------------------------------------------------


def test_frozen_defaults_and_version_tag_are_the_cards() -> None:
    assert WAVES_FORMULA_TAG == "weis_waves.w5p01.1"
    assert (
        Decimal("0.08"),
        Decimal(3),
        Decimal(2),
        Decimal("2.5"),
    ) == (K_R, M_TICK, M_COST, COARSE_MULT)
    assert (READY_WAVES, EFFORT_LOOKBACK, DOMINANCE_WAVES) == (2, 10, 4)
    assert (Decimal("1.5"), Decimal("0.5")) == (ABSORPTION_WVR, ABSORPTION_LEN)
    assert WaveParams() == DEFAULT_PARAMS


def test_reading_id_pins_the_scale_and_every_r_parameter() -> None:
    coarse = reading_id(DEFAULT_PARAMS, COARSE, ONE, ZERO)
    assert BASE_ID.startswith("wvr_")
    assert coarse.startswith("wvr_")
    assert coarse != BASE_ID
    changed = (
        reading_id(WaveParams(k_r=Decimal("0.05")), BASE, ONE, ZERO),
        reading_id(WaveParams(m_tick=Decimal(4)), BASE, ONE, ZERO),
        reading_id(WaveParams(m_cost=Decimal(1)), BASE, ONE, ZERO),
        reading_id(DEFAULT_PARAMS, BASE, Decimal("0.5"), ZERO),
        reading_id(DEFAULT_PARAMS, BASE, ONE, Decimal("0.002")),
    )
    assert BASE_ID not in changed
    assert len(set(changed)) == len(changed)
    assert reading_id(WaveParams(coarse_mult=Decimal(3)), BASE, ONE, ZERO) == BASE_ID
    assert reading_id(WaveParams(coarse_mult=Decimal(3)), COARSE, ONE, ZERO) != coarse


def test_reversal_size_takes_the_largest_floor_and_the_coarse_multiple() -> None:
    def size(scale: WaveScale, atr: str, tick: str, cost: str, close: str) -> Decimal:
        return reversal_size(
            DEFAULT_PARAMS,
            scale,
            atr_d=Decimal(atr),
            tick=Decimal(tick),
            cost_rt=Decimal(cost),
            close=Decimal(close),
        )

    assert size(BASE, "100", "0.01", "0.0035", "10") == Decimal(8)
    assert size(BASE, "1", "1", "0", "100") == Decimal(3)
    assert size(BASE, "0.1", "0.0001", "0.0035", "10") == Decimal("0.07")
    assert size(COARSE, "0.1", "0.0001", "0.0035", "10") == Decimal("0.175")
    assert size(COARSE, "1", "1", "0", "100") == Decimal("7.5")


def test_parameters_and_inputs_are_validated() -> None:
    with pytest.raises(ValueError, match="k_r"):
        WaveParams(k_r=ZERO)
    with pytest.raises(ValueError, match="m_tick"):
        WaveParams(m_tick=Decimal(-1))
    with pytest.raises(ValueError, match="coarse_mult"):
        WaveParams(coarse_mult=Decimal("0.5"))
    with pytest.raises(ValueError, match="symbol"):
        WaveBuilder(symbol="", tick=ONE, cost_rt=ZERO)
    with pytest.raises(ValueError, match="tick"):
        WaveBuilder(symbol=SYMBOL, tick=ZERO, cost_rt=ZERO)
    with pytest.raises(ValueError, match="cost_rt"):
        WaveBuilder(symbol=SYMBOL, tick=ONE, cost_rt=Decimal("-0.1"))
    builder = new_builder()
    with pytest.raises(ValueError, match="atr_d"):
        builder.step(bar(0, "100"), Decimal(-1))
    with pytest.raises(TypeError):
        builder.step("bar", ONE)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        replay([bar(0, "100"), "bar"])  # type: ignore[list-item]


# --- golden replay: hand-computed running totals (BASE R = 3) -----------------------------------

GOLDEN: Final = (
    ("100", "10", "6"),
    ("101", "5", "1"),
    ("103", "7", "4"),
    ("102", "4", "2"),
    ("103", "6", "3"),
    ("101", "3", "1"),
    ("100", "8", "2"),
    ("101", "2", "1"),
    ("99", "9", "3"),
    ("99", "1", "0"),
    ("101", "4", "4"),
    ("102", "5", "5"),
    ("104", "6", "3"),
    ("103", "2", "1"),
    ("104", "3", "2"),
    ("101", "7", "0"),
)
"""(close, volume, taker-buy volume) at minutes 0..15; bar 8 has a low wick 98.5, bar 13 a high
wick 105. Bar 2 directs UP (3 from 100); bar 4 is an equal close; bar 6 completes the first
(discarded) wave; bar 11 confirms the down-wave 103 -> 99, bar 15 the up-wave 99 -> 104."""

RUNNING: Final = (
    (WavePhase.SEEKING, "0", "10", None),
    (WavePhase.SEEKING, "0", "15", None),
    (WavePhase.DISCARDING, "0", "22", None),
    (WavePhase.DISCARDING, "4", "22", None),
    (WavePhase.DISCARDING, "0", "32", None),
    (WavePhase.DISCARDING, "3", "32", None),
    (WavePhase.RUNNING, "0", "32", "11"),
    (WavePhase.RUNNING, "2", "32", "11"),
    (WavePhase.RUNNING, "0", "32", "22"),
    (WavePhase.RUNNING, "0", "32", "23"),
    (WavePhase.RUNNING, "4", "32", "23"),
    (WavePhase.RUNNING, "0", "32", "9"),
    (WavePhase.RUNNING, "0", "32", "15"),
    (WavePhase.RUNNING, "2", "32", "15"),
    (WavePhase.RUNNING, "0", "32", "20"),
    (WavePhase.RUNNING, "0", "32", "7"),
)
"""BASE after each golden bar: (phase, held Vp, discarded first wave, provisional Vc), by hand:
bar 3 holds 4; the equal close of bar 4 takes it: 22 + 4 + 6 = 32; bar 6 starts the down-wave
with 3 + 8 = 11; bar 8 takes the held 2: 11 + 2 + 9 = 22; bar 9 (equal) 23; bar 11 starts the
up-wave with 4 + 5 = 9; then 15, held 2, 15 + 2 + 3 = 20; bar 15 starts the down-wave with 7.
Every row adds up to the consumed volume (64 after bar 11, 82 after bar 15) with the waves."""


def golden_bars() -> list[Candle]:
    bars = [bar(i, close, volume, taker) for i, (close, volume, taker) in enumerate(GOLDEN)]
    bars[8] = replace(bars[8], low=Decimal("98.5"))
    bars[13] = replace(bars[13], high=Decimal(105))
    return bars


GOLDEN_DOWN: Final = WaveRecord(
    symbol=SYMBOL,
    scale=BASE,
    direction=DOWN,
    r_id=BASE_ID,
    r=Decimal(3),
    atr_d=ONE,
    start_open_ms=at(5),
    end_open_ms=at(9),
    confirm_open_ms=at(11),
    known_ms=at(12) - 1,
    from_px=Decimal(103),
    to_px=Decimal(99),
    confirm_px=Decimal(102),
    len_px=Decimal(4),
    len_pct=Decimal("3.883495145631"),
    len_atr=Decimal(4),
    len_r=Decimal("1.333333333333"),
    dur_bars=5,
    dur_min=5,
    active_min=5,
    vol=Decimal(23),
    vol_quote=Decimal(2295),
    tb_vol=Decimal(7),
    tb_share=Decimal("0.304347826087"),
    net=Decimal("-0.391304347826"),
    vol_per_min=Decimal("4.6"),
    pace=Decimal("0.6"),
    speed=Decimal("0.8"),
    hl_ext=Decimal("98.5"),
    effort=first_effort("23", "4.6", None),
)
"""Bars 5..9 (after the extreme bar 4 of the first wave, through the equal close 99 of bar 9):
volume 3 + 8 + 2 + 9 + 1 = 23, taker 1 + 2 + 1 + 3 + 0 = 7, quote 303 + 800 + 202 + 891 + 99;
set or held: bar 6 (start), 8, 9 of 5 bars; the lowest low is bar 8's wick."""

GOLDEN_UP: Final = replace(
    GOLDEN_DOWN,
    direction=UP,
    start_open_ms=at(10),
    end_open_ms=at(14),
    confirm_open_ms=at(15),
    known_ms=at(16) - 1,
    from_px=Decimal(99),
    to_px=Decimal(104),
    confirm_px=Decimal(101),
    len_px=Decimal(5),
    len_pct=Decimal("5.050505050505"),
    len_atr=Decimal(5),
    len_r=Decimal("1.666666666667"),
    vol=Decimal(20),
    vol_quote=Decimal(2056),
    tb_vol=Decimal(15),
    tb_share=Decimal("0.75"),
    net=Decimal("0.5"),
    vol_per_min=Decimal(4),
    speed=ONE,
    hl_ext=Decimal(105),
    effort=first_effort("20", "4", divergence_b=True),
)
"""Bars 10..14: volume 4 + 5 + 6 + 2 + 3 = 20, taker 4 + 5 + 3 + 1 + 2 = 15, quote 404 + 510 +
624 + 206 + 312; set or held: bar 11 (start), 12, 14; the highest high is bar 13's wick. The
down-wave before it carried 23 > 20: WYK-F03 divergence (b)."""


def test_golden_replay_running_totals_held_and_discarded_volume() -> None:
    builder = new_builder()
    for index, candle in enumerate(golden_bars()):
        builder.step(candle, ONE)
        reading = builder.reading(BASE)
        provisional = None if reading.provisional is None else reading.provisional.vol
        phase, held, discarded, running = RUNNING[index]
        expected = (
            phase,
            Decimal(held),
            Decimal(discarded),
            None if running is None else Decimal(running),
        )
        assert (reading.phase, reading.held_volume, reading.discarded_volume, provisional) == (
            expected
        ), index


def test_golden_replay_emits_exactly_the_hand_computed_waves() -> None:
    result = replay(golden_bars())
    assert result.waves == (GOLDEN_DOWN, GOLDEN_UP)
    assert result.base.confirmed == 2
    assert result.coarse.phase is WavePhase.SEEKING
    assert result.coarse.discarded_volume == Decimal(82)
    assert result.resets == 0
    assert result.ready is False


def test_a_completed_wave_exists_only_from_the_close_of_its_confirm_bar() -> None:
    builder = new_builder()
    steps = [builder.step(candle, ONE) for candle in golden_bars()[:12]]
    assert [len(step.confirmed) for step in steps] == [0] * 11 + [1]
    assert steps[11].confirmed == (GOLDEN_DOWN,)
    assert all(step.consumed and not step.reset for step in steps)


def test_the_running_wave_is_a_separate_provisional_record() -> None:
    builder = new_builder()
    for candle in golden_bars()[:11]:
        builder.step(candle, ONE)
    reading = builder.reading(BASE)
    assert reading.provisional == ProvisionalWave(
        symbol=SYMBOL,
        scale=BASE,
        direction=DOWN,
        r_id=BASE_ID,
        r=Decimal(3),
        atr_d=ONE,
        start_open_ms=at(5),
        from_px=Decimal(103),
        extreme_px=Decimal(99),
        extreme_open_ms=at(9),
        last_open_ms=at(10),
        vol=Decimal(23),
        held_vol=Decimal(4),
        dur_bars=6,
    )
    assert reading.confirmed == 0


def test_an_equal_close_holds_the_extreme_and_takes_the_held_volume() -> None:
    builder = new_builder()
    for candle in zigzag(["100", "103", "100", "99", "101", "99"], ["1", "1", "5", "2", "3", "4"]):
        builder.step(candle, ONE)
    reading = builder.reading(BASE)
    assert reading.provisional is not None
    assert (reading.provisional.extreme_px, reading.provisional.extreme_open_ms) == (
        Decimal(99),
        at(5),
    )
    assert (reading.provisional.vol, reading.held_volume) == (Decimal(14), ZERO)


# --- R frozen per wave, the cost floor and the coarse scale -------------------------------------


def test_r_is_frozen_for_a_wave_when_atr_d_changes_mid_wave() -> None:
    closes = ["100", "104", "100", "98", "101", "102", "106", "101", "98"]
    bars = [bar(1437 + i, close) for i, close in enumerate(closes)]
    days = {DAY0: Decimal(50), DAY0 + DAY: Decimal(100)}
    params = WaveParams()
    result = build_waves(
        bars, symbol=SYMBOL, atr_by_day=days, tick=Decimal("0.01"), cost_rt=ZERO, params=params
    )
    waves = of(result.waves, BASE)
    assert [(w.direction, w.r, w.atr_d, w.confirm_open_ms) for w in waves] == [
        (DOWN, Decimal(4), Decimal(50), at(1442)),
        (UP, Decimal(8), Decimal(100), at(1445)),
    ]
    assert (waves[0].from_px, waves[0].to_px, waves[1].to_px) == (
        Decimal(104),
        Decimal(98),
        Decimal(106),
    )


def test_the_cost_floor_binds_and_is_frozen_at_the_wave_start_close() -> None:
    closes = ["10.00", "10.07", "10.00", "9.95", "10.019", "10.020", "9.95", "9.94986"]
    result = replay(zigzag(closes, ["1"] * len(closes)), atr="0.1", tick="0.0001", cost="0.0035")
    waves = of(result.waves, BASE)
    assert [(w.direction, w.r, w.confirm_open_ms) for w in waves] == [
        (DOWN, Decimal("0.07"), at(5)),
        (UP, Decimal("0.07014"), at(7)),
    ]
    assert result.base.provisional is not None
    assert result.base.provisional.r == Decimal("0.06964902")


def test_the_coarse_scale_runs_on_c_mult_times_r() -> None:
    closes = ["100", "108", "100", "108", "100", "104", "101", "109"]
    volumes = [str(i + 1) for i in range(len(closes))]
    result = replay(zigzag(closes, volumes))
    base, coarse = of(result.waves, BASE), of(result.waves, COARSE)
    assert [w.confirm_open_ms for w in base] == [at(m) for m in (3, 4, 5, 6, 7)]
    assert [(w.direction, w.r, w.confirm_open_ms, w.vol) for w in coarse] == [
        (DOWN, Decimal("7.5"), at(3), Decimal(3)),
        (UP, Decimal("7.5"), at(4), Decimal(4)),
        (DOWN, Decimal("7.5"), at(7), Decimal(5)),
    ]
    assert {w.r_id for w in coarse} == {reading_id(DEFAULT_PARAMS, COARSE, ONE, ZERO)}
    assert [w.scale for w in result.waves[-2:]] == [BASE, COARSE]
    assert result.coarse.provisional is not None
    assert (result.coarse.provisional.vol, result.coarse.held_volume) == (Decimal(21), ZERO)


# --- continuity and readiness -------------------------------------------------------------------


def wide(count: int, first: int = 0) -> list[Candle]:
    """A 100 / 108 zigzag from minute ``first``; every move is 8, above both BASE R 3 and COARSE
    R 7.5. The second bar sets the direction, the third ends the first wave (discarded) and from
    the fourth bar on both scales confirm a wave at every bar: after bars 1..6 each scale has
    confirmed 0, 0, 0, 1, 2, 3 waves."""
    return [bar(first + i, "100" if i % 2 == 0 else "108") for i in range(count)]


def test_ready_waits_for_two_new_waves_on_each_scale() -> None:
    builder = new_builder()
    steps = [builder.step(candle, ONE) for candle in wide(6)]
    assert [step.ready for step in steps] == [False, False, False, False, True, True]
    assert [len(step.confirmed) for step in steps] == [0, 0, 0, 2, 2, 2]


def test_ready_needs_the_coarse_scale_too() -> None:
    builder = new_builder()
    narrow = zigzag(["100", "104"] * 4, ["1"] * 8)
    steps = [builder.step(candle, ONE) for candle in narrow]
    assert builder.reading(BASE).confirmed == 5
    assert builder.reading(COARSE).phase is WavePhase.SEEKING
    assert not any(step.ready for step in steps)


def confirmed_counts(builder: WaveBuilder) -> tuple[int, int]:
    """(BASE, COARSE) waves confirmed since the last (re)initialisation."""
    return (builder.reading(BASE).confirmed, builder.reading(COARSE).confirmed)


def test_a_gap_reinitialises_and_readiness_starts_again() -> None:
    builder = new_builder()
    for candle in wide(6):
        builder.step(candle, ONE)
    assert builder.ready
    assert confirmed_counts(builder) == (3, 3)
    steps: list[WaveStep] = []
    counts: list[tuple[int, int]] = []
    for candle in wide(6, first=7):
        steps.append(builder.step(candle, ONE))
        counts.append(confirmed_counts(builder))
    assert (steps[0].consumed, steps[0].reset, steps[0].ready) == (True, True, False)
    assert counts == [(0, 0), (0, 0), (0, 0), (1, 1), (2, 2), (3, 3)]
    assert [step.reset for step in steps] == [True] + [False] * 5
    assert [step.ready for step in steps] == [False, False, False, False, True, True]


@pytest.mark.parametrize(
    "odd",
    [
        "forming",
        "foreign_symbol",
        "mark_kind",
        "zero_close",
        "no_atr_day",
    ],
)
def test_an_unusable_bar_invalidates_and_is_not_consumed(odd: str) -> None:
    builder = new_builder()
    for candle in wide(4):
        builder.step(candle, ONE)
    following = bar(4, "100")
    atr: Decimal | None = ONE
    if odd == "forming":
        following = replace(following, closed=False)
    elif odd == "foreign_symbol":
        following = replace(following, symbol="OTHERUSDT")
    elif odd == "mark_kind":
        following = replace(following, kind=CandleKind.MARK)
    elif odd == "zero_close":
        following = bar(4, "0")
    else:
        atr = None
    step = builder.step(following, atr)
    assert (step.consumed, step.reset, step.confirmed, step.ready) == (False, True, (), False)
    assert builder.reading(BASE) == ScaleReading(
        scale=BASE,
        phase=WavePhase.INVALID,
        provisional=None,
        held_volume=ZERO,
        discarded_volume=ZERO,
        confirmed=0,
    )
    again = builder.step(bar(4, "100"), ONE)
    assert (again.consumed, again.reset) == (True, False)
    assert builder.reading(BASE).phase is WavePhase.SEEKING


def test_another_timeframe_invalidates() -> None:
    builder = new_builder()
    for candle in wide(4):
        builder.step(candle, ONE)
    three = replace(bar(6, "100"), timeframe=Timeframe.M3, close_time_ms=at(9) - 1)
    step = builder.step(three, ONE)
    assert (step.consumed, step.reset) == (False, True)
    assert builder.reading(COARSE).phase is WavePhase.INVALID


def test_a_repeated_bar_reinitialises_from_itself() -> None:
    builder = new_builder()
    bars = wide(4)
    for candle in bars:
        builder.step(candle, ONE)
    step = builder.step(bars[-1], ONE)
    assert (step.consumed, step.reset) == (True, True)
    reading = builder.reading(BASE)
    assert (reading.phase, reading.discarded_volume, reading.confirmed) == (
        WavePhase.SEEKING,
        ONE,
        0,
    )


def test_waves_run_through_utc_day_boundaries() -> None:
    bars = [bar(1436 + i, "100" if i % 2 == 0 else "108") for i in range(8)]
    result = replay(bars)
    assert result.resets == 0
    assert len(of(result.waves, BASE)) == 5
    assert of(result.waves, BASE)[1].confirm_open_ms == at(1440)


# --- WYK-F03 on confirmed waves -----------------------------------------------------------------


def single_bar_waves(volumes: Sequence[str], low: str = "100", high: str = "103") -> list[Candle]:
    """A low / high zigzag whose emitted wave k (from 1) is the single bar k + 1 carrying
    ``volumes[k - 1]``: wave 1 is DOWN, then they alternate; one more bar confirms the last."""
    count = len(volumes) + 3
    closes = [low if i % 2 == 0 else high for i in range(count)]
    return zigzag(closes, ["1", "1", *volumes, "1"])


def efforts(bars: Sequence[Candle]) -> list[WaveEffort]:
    return [wave.effort for wave in of(replay(bars).waves, BASE)]


def test_wvr_needs_ten_earlier_waves() -> None:
    rows = efforts(single_bar_waves(["10"] * 10 + ["25"]))
    assert [row.wv_r for row in rows[:10]] == [None] * 10
    assert rows[10].wv_r == Decimal("2.5")
    assert rows[10].wv_bar == Decimal(25)


def test_wvr_excludes_the_current_wave() -> None:
    earlier = ["10"] * 5 + ["20"] * 5
    rows = efforts(single_bar_waves([*earlier, "30"]))
    assert rows[10].wv_r == Decimal(2)
    assert rows[10].wv == Decimal(30)


def test_a_zero_median_effort_has_no_wvr_and_no_absorption() -> None:
    """WYK-F03 with the ten waves before wave 11 all of zero volume: the median WV is 0, so the
    guard ``wv_median > 0`` of ``_effort`` leaves WVr and absorption None (r3d re-review MINOR).
    Two mutants, each RED on this test's own node id,
    tests/unit/scanner/test_weis_waves.py::test_a_zero_median_effort_has_no_wvr_and_no_absorption
    (1) the guard removed: ``_ratio`` divides by the zero median (ZeroDivisionError); (2) 0 for WVr
    and False for absorption in place of None."""
    rows = efforts(single_bar_waves(["0"] * 10 + ["5"]))
    assert len(rows) == 11
    assert [row.wv for row in rows] == [ZERO] * 10 + [Decimal(5)]
    assert rows[10].wv_r is None
    assert rows[10].absorption is None


def absorption_bars(current_volume: str, current_low: str) -> list[Candle]:
    """Ten waves of length 6 and volume 10 (100 / 106), then a down-wave 106 -> ``current_low``
    carrying ``current_volume``, confirmed back at 106."""
    closes = ["100" if i % 2 == 0 else "106" for i in range(12)] + [current_low, "106"]
    return zigzag(closes, ["1", "1"] + ["10"] * 10 + [current_volume, "1"])


@pytest.mark.parametrize(
    ("volume", "low", "absorbed"),
    [
        ("15", "103", True),
        ("14.999", "103", False),
        ("15", "102", False),
        ("40", "103", True),
    ],
)
def test_absorption_at_its_edges(volume: str, low: str, absorbed: bool) -> None:
    rows = efforts(absorption_bars(volume, low))
    assert len(rows) == 11
    assert all(row.absorption is None for row in rows[:10])
    assert rows[10].absorption is absorbed
    assert rows[10].wv_r == Decimal(volume) / 10


def flag_bars(levels: Sequence[str], volumes: Sequence[str]) -> list[Candle]:
    """Seven bars: the first wave and then waves 1..4 (single bars 2..5) with ``volumes``."""
    return zigzag(levels, ["1", "1", *volumes, "1"])


ADVANCE: Final = ("100", "103", "100", "104", "101", "105", "102")
"""Up-wave 2 ends at 104, up-wave 4 at 105 (a higher high); down-wave 3 sits between them."""
FLAT_ADVANCE: Final = ("100", "103", "100", "104", "101", "104", "101")
DECLINE: Final = ("100", "97", "100", "96", "99", "95", "98")
"""The mirror: down-wave 2 ends at 96, down-wave 4 at 95 (a lower low)."""


@pytest.mark.parametrize(
    ("levels", "previous_same", "between", "current", "flags"),
    [
        (ADVANCE, "10", "8", "12", (True, False, False)),
        (ADVANCE, "10", "8", "10", (True, False, False)),
        (ADVANCE, "10", "10", "10", (False, False, False)),
        (ADVANCE, "10", "8", "9", (False, True, False)),
        (ADVANCE, "10", "13", "12", (False, False, True)),
        (FLAT_ADVANCE, "10", "8", "9", (False, False, False)),
        (DECLINE, "10", "8", "12", (True, False, False)),
        (DECLINE, "10", "8", "9", (False, True, False)),
        (DECLINE, "10", "13", "12", (False, False, True)),
    ],
)
def test_harmony_and_divergence_at_their_edges(
    levels: tuple[str, ...],
    previous_same: str,
    between: str,
    current: str,
    flags: tuple[bool, bool, bool],
) -> None:
    rows = efforts(flag_bars(levels, ["5", previous_same, between, current]))
    assert len(rows) == 4
    last = rows[3]
    assert (last.harmony, last.divergence_a, last.divergence_b) == flags
    first, second = rows[0], rows[1]
    assert (first.harmony, first.divergence_a, first.divergence_b) == (None, None, None)
    assert (second.harmony, second.divergence_a) == (None, None)
    assert second.divergence_b is (Decimal(5) > Decimal(previous_same))


@pytest.mark.parametrize(
    ("fifth", "flip"),
    [("20", True), ("14", False), ("13", False)],
)
def test_dominance_flip_over_the_last_four_waves(fifth: str, flip: bool) -> None:
    rows = efforts(single_bar_waves(["10", "12", "10", "12", fifth]))
    assert [row.dominance_flip for row in rows[:4]] == [None] * 4
    assert rows[4].dominance_flip is flip


def test_a_zero_dominance_sum_before_is_no_flip() -> None:
    rows = efforts(single_bar_waves(["10", "10", "10", "10", "30"]))
    assert rows[4].dominance_flip is False


def test_the_effort_history_restarts_after_a_gap() -> None:
    first = single_bar_waves(["10"] * 11)
    later = [
        replace(
            c,
            open_time_ms=c.open_time_ms + 30 * MINUTE,
            close_time_ms=c.close_time_ms + 30 * MINUTE,
        )
        for c in single_bar_waves(["10"] * 3)
    ]
    result = replay([*first, *later])
    waves = of(result.waves, BASE)
    assert result.resets == 1
    assert waves[10].effort.wv_r == ONE
    assert [w.effort.wv_r for w in waves[11:]] == [None] * 3
    assert waves[11].effort.divergence_b is None


# --- generated series ---------------------------------------------------------------------------

START: Final = 1240
"""Generated series start 200 minutes before the first UTC day boundary."""
CONFIGS: Final = (
    ("0.5", "0", WaveParams()),
    ("0.5", "0.002", WaveParams(k_r=Decimal("0.05"))),
    ("0.25", "0.02", WaveParams(coarse_mult=Decimal(3))),
)
"""(tick, cost_rt, params) by seed: the ATR term, the tick floor and the cost floor each bind."""


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def generated(seed: int, length: int, *, oddities: bool) -> list[Candle]:
    """A walk on a 0.5 grid between 60 and 140 (equal closes are common), volumes in quarters with
    10% zero bars, 1% missing minutes and, with ``oddities``, rare forming and foreign bars."""
    draws = _draws(seed)
    level, minute = 200, START
    bars: list[Candle] = []
    for _ in range(length):
        minute += 2 if next(draws) % 100 == 0 else 1
        level = min(280, max(120, level + next(draws) % 13 - 6))
        volume = "0" if next(draws) % 10 == 0 else str(Decimal(next(draws) % 40 + 1) / 4)
        candle = bar(minute, str(Decimal(level) / 2), volume)
        candle = replace(
            candle,
            high=candle.close + Decimal(next(draws) % 3) / 2,
            low=candle.close - Decimal(next(draws) % 3) / 2,
            taker_buy_volume=candle.volume * (next(draws) % 5) / 4,
        )
        roll = next(draws) % 200
        if oddities and roll == 0:
            bars.append(replace(candle, closed=False))
        elif oddities and roll == 1:
            bars.append(replace(candle, symbol="OTHERUSDT"))
        bars.append(candle)
    return bars


def generated_days(seed: int) -> dict[int, Decimal]:
    """ATR_d 20 then 30; every fifth seed has no ATR_d for the second day (a data gap)."""
    days = {DAY0: Decimal(20), DAY0 + DAY: Decimal(30)}
    if seed % 5 == 4:
        del days[DAY0 + DAY]
    return days


def generated_replay(seed: int, bars: Sequence[Candle]) -> WaveReplay:
    tick, cost, params = CONFIGS[seed % len(CONFIGS)]
    return build_waves(
        bars,
        symbol=SYMBOL,
        atr_by_day=generated_days(seed),
        tick=Decimal(tick),
        cost_rt=Decimal(cost),
        params=params,
    )


def _plain(value: object) -> object:
    if isinstance(value, Decimal):
        return Fraction(value)
    if isinstance(value, StrEnum):
        return value.value
    return value


def product_rows(result: WaveReplay) -> list[tuple[dict[str, object], dict[str, object]]]:
    return [
        (
            {f.name: _plain(getattr(wave, f.name)) for f in fields(RefOwn)},
            {f.name: _plain(getattr(wave.effort, f.name)) for f in fields(RefEffort)},
        )
        for wave in result.waves
    ]


def reference_rows(result: RefResult) -> list[tuple[dict[str, object], dict[str, object]]]:
    return [
        (
            {f.name: getattr(wave.own, f.name) for f in fields(RefOwn)},
            {f.name: getattr(wave.effort, f.name) for f in fields(RefEffort)},
        )
        for wave in result.waves
    ]


def tail(reading: ScaleReading) -> tuple[object, ...]:
    running = reading.provisional
    return (
        reading.phase.value,
        Fraction(reading.held_volume),
        Fraction(reading.discarded_volume),
        None if running is None else Fraction(running.vol),
        None if running is None else Fraction(running.r),
        reading.confirmed,
    )


def reference_tail(reference: RefTail) -> tuple[object, ...]:
    return (
        reference.phase,
        reference.held,
        reference.discarded,
        reference.provisional_vol,
        reference.provisional_r,
        reference.confirmed,
    )


def reference_of(seed: int, bars: Sequence[Candle]) -> RefResult:
    tick, cost, params = CONFIGS[seed % len(CONFIGS)]
    config = RefConfig(
        symbol=SYMBOL,
        k_r=Fraction(params.k_r),
        m_tick=Fraction(params.m_tick),
        m_cost=Fraction(params.m_cost),
        coarse_mult=Fraction(params.coarse_mult),
        tick=Fraction(tick),
        cost_rt=Fraction(cost),
    )
    refs = [
        RefBar(
            symbol=c.symbol,
            kind=c.kind.value,
            timeframe=c.timeframe.value,
            open_ms=c.open_time_ms,
            closed=c.closed,
            close=Fraction(c.close),
            high=Fraction(c.high),
            low=Fraction(c.low),
            volume=Fraction(c.volume),
            quote=Fraction(c.quote_volume),
            taker=Fraction(c.taker_buy_volume),
        )
        for c in bars
    ]
    days = {day: Fraction(value) for day, value in generated_days(seed).items()}
    return reference_waves(refs, days, config)


def test_product_equals_the_reference_on_generated_series() -> None:
    emitted = {BASE: 0, COARSE: 0}
    with_ratio = 0
    for seed in range(15):
        bars = generated(seed, 400, oddities=True)
        product, reference = generated_replay(seed, bars), reference_of(seed, bars)
        assert product_rows(product) == reference_rows(reference), seed
        assert tail(product.base) == reference_tail(reference.tails["BASE"]), seed
        assert tail(product.coarse) == reference_tail(reference.tails["COARSE"]), seed
        assert (product.ready, product.resets) == (reference.ready, reference.resets), seed
        for wave in product.waves:
            emitted[wave.scale] += 1
            with_ratio += wave.effort.wv_r is not None
    assert emitted[BASE] > 100
    assert emitted[COARSE] > 20
    assert with_ratio > 0


# --- W5-P01 acceptance test 2: the leakage canary -----------------------------------------------


def _perturbed(bars: Sequence[Candle]) -> list[Candle]:
    """The same minutes with other closes and volumes."""
    return [
        replace(
            candle,
            open=candle.close + 3,
            high=candle.close + 4,
            low=candle.close + 3,
            close=candle.close + 3,
            volume=candle.volume * 2,
            taker_buy_volume=ZERO,
        )
        for candle in bars
    ]


def test_leakage_canary_future_bars_never_change_a_confirmed_wave() -> None:
    for seed in range(4):
        bars = generated(seed, 300, oddities=False)
        full = generated_replay(seed, bars).waves
        extended = generated_replay(seed, [*bars, *_perturbed(wide(40, first=START + 400))]).waves
        for cut in (40, 97, 150, 233, 299):
            moment = bars[cut - 1].open_time_ms
            head = generated_replay(seed, bars[:cut]).waves
            changed = generated_replay(seed, [*bars[:cut], *_perturbed(bars[cut:])]).waves
            assert all(wave.confirm_open_ms <= moment for wave in head)
            for waves in (full, extended, changed):
                assert tuple(w for w in waves if w.confirm_open_ms <= moment) == head, (seed, cut)


# --- W5-P01 acceptance test 3: properties -------------------------------------------------------


def _chained(waves: Sequence[WaveRecord]) -> list[tuple[WaveRecord, WaveRecord]]:
    """Consecutive waves of one scale and one run (the next starts after the previous extreme)."""
    pairs: list[tuple[WaveRecord, WaveRecord]] = []
    for scale in WaveScale:
        rows = of(waves, scale)
        pairs.extend(
            (before, after)
            for before, after in pairwise(rows)
            if after.start_open_ms == before.end_open_ms + MINUTE
        )
    return pairs


def test_properties_directions_alternate_and_lengths_reach_r() -> None:
    chained = 0
    for seed in range(6):
        waves = generated_replay(seed, generated(seed, 400, oddities=True)).waves
        for wave in waves:
            assert abs(wave.to_px - wave.confirm_px) >= wave.r
            assert wave.len_px == abs(wave.to_px - wave.from_px)
            assert wave.end_open_ms < wave.confirm_open_ms
        for before, after in _chained(waves):
            assert after.direction is not before.direction
            assert after.from_px == before.to_px
            assert after.len_px >= before.r
            chained += 1
    assert chained > 100


def test_property_equal_closes_hold_the_extreme() -> None:
    for seed in range(6):
        bars = generated(seed, 400, oddities=False)
        closes = {candle.open_time_ms: candle.close for candle in bars}
        for wave in generated_replay(seed, bars).waves:
            assert closes[wave.end_open_ms] == wave.to_px
            for moment in range(wave.end_open_ms + MINUTE, wave.confirm_open_ms, MINUTE):
                if wave.direction is UP:
                    assert closes[moment] < wave.to_px
                else:
                    assert closes[moment] > wave.to_px


def test_property_volume_identity_after_every_bar() -> None:
    """Since the last (re)initialisation: consumed volume == the emitted waves' volume + the
    provisional Vc + the held Vp + the discarded first wave, exactly, on each scale."""
    for seed in range(6):
        tick, cost, params = CONFIGS[seed % len(CONFIGS)]
        builder = WaveBuilder(
            symbol=SYMBOL, tick=Decimal(tick), cost_rt=Decimal(cost), params=params
        )
        days = generated_days(seed)
        consumed = ZERO
        emitted = {BASE: ZERO, COARSE: ZERO}
        for candle in generated(seed, 400, oddities=True):
            step = builder.step(candle, days.get(candle.open_time_ms - candle.open_time_ms % DAY))
            if not step.consumed or step.reset:
                consumed, emitted = ZERO, {BASE: ZERO, COARSE: ZERO}
            consumed += candle.volume if step.consumed else ZERO
            for wave in step.confirmed:
                emitted[wave.scale] += wave.vol
            for scale in WaveScale:
                reading = builder.reading(scale)
                running = ZERO if reading.provisional is None else reading.provisional.vol
                total = emitted[scale] + running + reading.held_volume + reading.discarded_volume
                assert total == consumed, (seed, candle.open_time_ms, scale)
