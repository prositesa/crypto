"""The helpers of the hub tests: later tasks of the phase build on them, so they are tested too."""

import asyncio

import pytest

from tests.unit.marketdata.support import (
    EVENT_MS,
    MS,
    NOW,
    REGISTRY_VALUES,
    ManualWaiter,
    S,
    World,
    estimate,
    make_policy,
    make_settings,
    receipt_at,
    run_async,
)
from trader.config.keys import PHASE_3_HUB_KEYS, PHASE_3_KEYS
from trader_domain.clock import ManualClock
from trader_domain.market_quality import QualityPolicy


def test_the_registry_values_hold_every_key_the_hub_reads_with_its_default() -> None:
    names = {key.name for key in (*PHASE_3_KEYS, *PHASE_3_HUB_KEYS)}
    assert set(REGISTRY_VALUES) == names
    assert REGISTRY_VALUES["data.exchange_info.refresh_s"] == 300
    assert REGISTRY_VALUES["data.max_msg_age_ms"] == 10_000


def test_the_policy_and_the_settings_follow_the_registry_and_accept_an_override() -> None:
    assert isinstance(make_policy(), QualityPolicy)
    assert make_policy().max_msg_age_ms == 10_000
    assert make_policy(max_msg_age_ms=500).max_msg_age_ms == 500
    assert make_settings().exchange_info_refresh_s == 300
    assert make_settings(exchange_info_refresh_s=60).exchange_info_refresh_s == 60


def test_the_fixtures_give_a_manual_clock_and_a_world(clock: ManualClock, world: World) -> None:
    assert clock.monotonic_ns() == NOW
    assert world.clock.monotonic_ns() == NOW
    assert world.store.symbols(None) == ("BTCUSDT", "BTCUSD_PERP", "ETHUSDT")
    assert world.lag.usable


def test_a_receipt_without_a_lag_is_the_clock_and_with_a_lag_is_the_event_time_plus_it() -> None:
    clock = ManualClock(5 * S, NOW)
    plain = receipt_at(clock)
    assert (plain.mono_ns, plain.utc_ns) == (NOW, 5 * S)
    late = receipt_at(clock, late_ms=250)
    assert late.utc_ns == (EVENT_MS + 250) * MS


def test_the_estimate_helper_makes_usable_missing_and_too_uncertain_estimates() -> None:
    good = estimate(offset_ms=-120, uncertainty_ms=150)
    assert good.usable_for_signing
    assert (good.offset_ns, good.uncertainty_ns) == (-120 * MS, 150 * MS)
    assert not estimate(usable=False).usable_for_signing
    too_much = estimate(too_uncertain=True)
    assert too_much.offset_ns is not None
    assert not too_much.usable_for_signing


def test_the_manual_waiter_moves_the_clock_to_the_deadline_and_adds_the_overshoot() -> None:
    clock = ManualClock(0, 1_000)
    waiter = ManualWaiter(clock, overshoots=[7], overshoot_ns=3)

    async def scenario() -> list[int]:
        readings = []
        for deadline in (1_100, 1_300, 1_200):
            await waiter.wait_until(deadline)
            readings.append(clock.monotonic_ns())
        return readings

    # the first wait overshoots by 7, the next by 3, and a deadline in the past does not move it
    assert run_async(scenario()) == [1_107, 1_303, 1_303]
    assert waiter.deadlines == [1_100, 1_300, 1_200]


def test_the_async_runner_returns_the_result_and_leaves_no_loop_behind() -> None:
    async def scenario() -> int:
        await asyncio.sleep(0)
        return 41 + 1

    assert run_async(scenario()) == 42
    with pytest.raises(RuntimeError):
        asyncio.get_running_loop()
