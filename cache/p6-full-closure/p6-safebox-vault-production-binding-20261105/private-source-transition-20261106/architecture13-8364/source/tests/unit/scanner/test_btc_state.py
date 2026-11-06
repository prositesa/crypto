"""BtcState (task OP7, K20, Q8): the veto table, the latch, the calm test, warm-up and gaps, the
mid reference, and the input checks. The crash-day goldens are in test_scanner_goldens.py."""

import math
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.scanner.support import candle, minute_candle
from trader_domain.btc_state import (
    BtcParams,
    BtcReading,
    BtcState,
    BtcStateMachine,
    btc_vetoes_entry,
)
from trader_domain.candles import Timeframe
from trader_domain.exchange_models import PositionDirection

T0: Final = 1_800_000_000_000
"""A whole hour (SYNTHETIC time axis)."""
MINUTE: Final = 60_000
BASE: Final = Decimal(100_000)
UP: Final = BASE * Decimal("1.0001")
DOWN: Final = BASE * Decimal("0.9999")
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT


def calm(bars: int = 1440, params: BtcParams | None = None) -> BtcStateMachine:
    """A machine fed ``bars`` calm 1m bars ending at T0 (closes +-1 bps), each with its mid."""
    machine = BtcStateMachine(params)
    for index in range(bars):
        bar = minute_candle(
            "BTCUSDT", T0 - (bars - index) * MINUTE, str(UP if index % 2 == 0 else DOWN)
        )
        assert machine.bar(bar)
        assert machine.mid(bar.close_time_ms, bar.close)
    return machine


def flat_minutes(
    machine: BtcStateMachine, first_open: int, minutes: int, price: Decimal
) -> list[tuple[int, BtcState]]:
    """Feed ``minutes`` bars at ``price`` with their mids; the state at each mid."""
    states: list[tuple[int, BtcState]] = []
    for minute in range(minutes):
        bar = minute_candle("BTCUSDT", first_open + minute * MINUTE, str(price))
        machine.bar(bar)
        machine.mid(bar.close_time_ms, price)
        states.append((bar.close_time_ms, machine.evaluate(bar.close_time_ms).state))
    return states


def reading(state: BtcState, *, down: bool = False, up: bool = False) -> BtcReading:
    """A reading with only the fields the veto reads."""
    return BtcReading(
        as_of_ms=T0, state=state, z_60=None, z_300=None, z_3600=None, sigma_1m=None,
        vol_ratio=None, down_latched=down, up_latched=up, last_down_ms=None, last_up_ms=None,
    )  # fmt: skip


# --- the veto -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "down", "up", "long_vetoed", "short_vetoed"),
    [
        (BtcState.SHOCK_DOWN, True, False, True, False),
        (BtcState.SHOCK_UP, False, True, False, True),
        (BtcState.SHOCK_UP, True, True, True, True),
        (BtcState.CALM, False, False, False, False),
        (BtcState.NORMAL, False, False, False, False),
        (BtcState.UNKNOWN, False, False, True, True),
    ],
)
def test_the_veto_table(
    state: BtcState, down: bool, up: bool, long_vetoed: bool, short_vetoed: bool
) -> None:
    """M10-23: SHOCK_DOWN blocks non-BTC longs, SHOCK_UP non-BTC shorts, CALM and NORMAL nothing,
    UNKNOWN both (fail closed); BTC itself is never vetoed."""
    value = reading(state, down=down, up=up)
    assert btc_vetoes_entry(value, is_btc=False, side=LONG) is long_vetoed
    assert btc_vetoes_entry(value, is_btc=False, side=SHORT) is short_vetoed
    assert not btc_vetoes_entry(value, is_btc=True, side=LONG)
    assert not btc_vetoes_entry(value, is_btc=True, side=SHORT)


def test_the_veto_needs_a_side() -> None:
    with pytest.raises(ValueError, match="LONG or SHORT"):
        btc_vetoes_entry(reading(BtcState.CALM), is_btc=False, side=PositionDirection.FLAT)


# --- parameters ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"k_shock": Decimal("2.9")},
        {"k_shock": Decimal("6.1")},
        {"k_shock": 4},
        {"hold_s": 299},
        {"hold_s": 3601},
        {"calm_vol_ratio": Decimal(0)},
        {"sigma_half_life_bars": 0},
        {"sigma_min_bars": 1},
        {"mid_max_age_ms": 0},
    ],
)
def test_parameters_outside_their_range_are_refused(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"lies in|must be"):
        BtcParams(**fields)  # type: ignore[arg-type]


def test_the_default_parameters_are_the_plan_numbers() -> None:
    params = BtcParams()
    assert (params.k_shock, params.hold_s, params.sigma_half_life_bars) == (Decimal(4), 900, 360)
    assert params.sigma_min_bars == 1440
    assert (params.calm_z_short, params.calm_z_long, params.calm_vol_ratio) == (
        Decimal("1.5"), Decimal(2), Decimal("1.3"),
    )  # fmt: skip


# --- warm-up, calm, latch -------------------------------------------------------------------


def test_the_state_is_unknown_until_1440_bars() -> None:
    cold = calm(1439)
    assert cold.evaluate(T0 - 1).state is BtcState.UNKNOWN
    assert cold.evaluate(T0 - 1).sigma_1m is None
    warm = calm(1440)
    first = warm.evaluate(T0 - 1)
    assert first.state is BtcState.UNKNOWN
    assert warm.mid(T0 + 10_000, DOWN)
    assert warm.evaluate(T0 + 10_000).state is BtcState.CALM


def test_calm_needs_the_three_calm_conditions() -> None:
    machine = calm()
    machine.mid(T0 + 10_000, DOWN)
    value = machine.evaluate(T0 + 10_000)
    assert value.state is BtcState.CALM
    assert value.z_300 is not None
    assert abs(value.z_300) <= Decimal("1.5")
    assert value.vol_ratio == Decimal("1.000000000")
    # a move of 1.7 sigma x sqrt 5 against the calm close of both references (UP) makes
    # |z_300| = 1.7 > 1.5 and |z_60| = 3.8 < 4: NORMAL, and no shock
    sigma = value.sigma_1m
    assert sigma is not None
    moved = UP * Decimal(math.exp(-1.7 * float(sigma) * math.sqrt(5)))
    machine.mid(T0 + 20_000, moved.quantize(Decimal("0.01")))
    second = machine.evaluate(T0 + 20_000)
    assert second.z_300 is not None
    assert Decimal("1.5") < abs(second.z_300) < Decimal(4)
    assert second.state is BtcState.NORMAL


def test_a_shock_latches_for_hold_s_and_expires_exclusively() -> None:
    machine = calm()
    shocked = DOWN * Decimal("0.99")
    assert machine.mid(T0 + 30_000, shocked)
    first = machine.evaluate(T0 + 30_000)
    assert first.state is BtcState.SHOCK_DOWN
    assert first.down_latched
    assert first.last_down_ms == T0 + 30_000
    assert first.z_60 is not None
    assert first.z_60 <= -4
    # the 300 s window still reaches the pre-shock close for five minutes: the last satisfaction
    # is the mid at T0 + 299 999; the latch then holds for exactly 900 s
    states = flat_minutes(machine, T0, 19, shocked)
    assert all(state is BtcState.SHOCK_DOWN for _, state in states)
    last = machine.evaluate(states[-1][0]).last_down_ms
    assert last == T0 + 299_999
    machine.mid(last + 899_999, shocked)
    assert machine.evaluate(last + 899_999).state is BtcState.SHOCK_DOWN
    machine.mid(last + 900_000, shocked)
    after = machine.evaluate(last + 900_000)
    assert not after.down_latched
    assert after.state is not BtcState.SHOCK_DOWN


def test_a_rise_latches_shock_up_and_the_newer_latch_shows() -> None:
    machine = calm()
    machine.mid(T0 + 30_000, UP * Decimal("1.01"))
    assert machine.evaluate(T0 + 30_000).state is BtcState.SHOCK_UP
    machine.mid(T0 + 40_000, DOWN * Decimal("0.98"))
    both = machine.evaluate(T0 + 40_000)
    assert both.down_latched
    assert both.up_latched
    assert both.state is BtcState.SHOCK_DOWN
    assert btc_vetoes_entry(both, is_btc=False, side=LONG)
    assert btc_vetoes_entry(both, is_btc=False, side=SHORT)


def test_a_stale_mid_reads_unknown_unless_a_latch_holds() -> None:
    machine = calm()
    machine.mid(T0 + 10_000, DOWN)
    assert machine.evaluate(T0 + 15_000).state is BtcState.CALM
    assert machine.evaluate(T0 + 15_001).state is BtcState.UNKNOWN
    machine.mid(T0 + 30_000, DOWN * Decimal("0.99"))
    assert machine.evaluate(T0 + 59_999).state is BtcState.SHOCK_DOWN


def test_a_missing_bar_skips_its_returns_and_keeps_the_window() -> None:
    """Review round 2: a gap no longer restarts the 1440-bar warm-up (that vetoed every alt entry
    for a day); the return across the gap never enters the window, the next one does."""
    machine = calm()
    machine.mid(T0 + 10_000, DOWN)
    before = machine.evaluate(T0 + 10_000)
    assert before.sigma_1m is not None
    jump = minute_candle("BTCUSDT", T0 + MINUTE, str(UP * Decimal("1.02")))
    assert machine.bar(jump)
    machine.mid(jump.close_time_ms + 10_000, jump.close)
    after_gap = machine.evaluate(jump.close_time_ms + 10_000)
    assert after_gap.sigma_1m == before.sigma_1m
    assert after_gap.state is not BtcState.UNKNOWN
    flat = minute_candle("BTCUSDT", T0 + 2 * MINUTE, str(jump.close))
    assert machine.bar(flat)
    machine.mid(flat.close_time_ms + 10_000, flat.close)
    after_flat = machine.evaluate(flat.close_time_ms + 10_000)
    assert after_flat.sigma_1m is not None
    # one more return of 0 at age 0: every older square ages by one, so sigma falls a little
    assert Decimal("0.99") * before.sigma_1m < after_flat.sigma_1m < before.sigma_1m


def test_a_late_bar_fills_its_gap_and_equals_the_in_order_value() -> None:
    """A late bar is accepted (no backfill path was needed) and the window is the in-order one."""
    late, ordered = calm(), calm()
    first = minute_candle("BTCUSDT", T0, str(UP))
    second = minute_candle("BTCUSDT", T0 + MINUTE, str(DOWN))
    assert late.bar(second)
    assert late.bar(first)
    assert not late.bar(first)
    assert ordered.bar(first)
    assert ordered.bar(second)
    for machine in (late, ordered):
        machine.mid(T0 + 2 * MINUTE + 5_000, DOWN)
    assert late.evaluate(T0 + 2 * MINUTE + 5_000) == ordered.evaluate(T0 + 2 * MINUTE + 5_000)
    too_old = minute_candle("BTCUSDT", T0 + MINUTE - 2 * 1440 * MINUTE, str(UP))
    assert not late.bar(too_old)


def test_one_reordered_bar_never_leaves_the_state_unknown() -> None:
    """The reviewer's case: bar m + 1 arrives before bar m; with fresh mids the state stays known
    in every minute."""
    machine = calm()
    states = []
    for minute in range(6):
        opened = T0 + minute * MINUTE
        bars = [minute_candle("BTCUSDT", opened - MINUTE, str(UP if minute % 2 else DOWN))]
        if minute == 3:
            bars = [minute_candle("BTCUSDT", opened, str(DOWN)), bars[0]]
        for bar in bars:
            machine.bar(bar)
        for second in range(0, 60, 10):
            machine.mid(opened + second * 1_000, DOWN)
            states.append(machine.evaluate(opened + second * 1_000).state)
    assert BtcState.UNKNOWN not in states[6:]


def test_a_mid_two_minutes_after_the_last_bar_has_no_sigma() -> None:
    """The sigma of minute m is the one after bar m - 1, or after bar m - 2 while m - 1 is late;
    an older one is never used."""
    machine = calm()
    machine.mid(T0 + MINUTE + 10_000, DOWN)
    assert machine.evaluate(T0 + MINUTE + 10_000).sigma_1m is not None
    machine.mid(T0 + 2 * MINUTE + 10_000, DOWN)
    stale = machine.evaluate(T0 + 2 * MINUTE + 10_000)
    assert stale.sigma_1m is None
    assert stale.state is BtcState.UNKNOWN


def test_the_reference_is_the_last_mid_of_its_second_with_e_at_or_before_the_target() -> None:
    machine = calm()
    machine.mid(T0 + 1_100, BASE)
    machine.mid(T0 + 1_900, BASE * Decimal("1.001"))
    # at T0 + 61 500 the 60 s target is T0 + 1 500: the last mid of second T0 + 1 s has E 1 900 >
    # 1 500, so the reference is the last mid of the second before (the calm close at T0 - 1)
    machine.mid(T0 + 61_500, BASE)
    value = machine.evaluate(T0 + 61_500)
    assert value.sigma_1m is not None
    expected = math.log(float(BASE / DOWN)) / float(value.sigma_1m)
    assert value.z_60 is not None
    assert float(value.z_60) == pytest.approx(expected, rel=1e-6)


# --- input checks ---------------------------------------------------------------------------------


def test_bars_and_mids_are_checked() -> None:
    machine = calm(3)
    with pytest.raises(ValueError, match="closed 1m TRADE"):
        machine.bar(candle("BTCUSDT", Timeframe.M15, T0, ("1", "1", "1", "1")))
    with pytest.raises(ValueError, match="another symbol"):
        machine.bar(minute_candle("ETHUSDT", T0, "1"))
    assert not machine.bar(minute_candle("BTCUSDT", T0 - 2 * MINUTE, "1"))
    assert not machine.mid(T0 - 70_000, BASE)
    with pytest.raises(ValueError, match="above zero"):
        machine.mid(T0, Decimal(0))
    # a now before the newest mid (the exchange E leads the corrected clock) reads at that mid
    assert machine.evaluate(T0 - 70_000) == machine.evaluate(T0 - 1)
    with pytest.raises(ValueError, match="now_ms"):
        machine.evaluate(-1)
