"""Staged venue startup must reuse the actual durable exchange-clock owner."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data
from tests.unit.sys.venues.mv21_support import make_world, stage_spec
from trader.sys.service.native_venue_clock import NativeVenueClockGate
from trader.sys.venues.registry import stage_registry
from trader_domain.clock import ClockOffsetState, ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


def test_staged_registry_borrows_the_actual_owned_exchange_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path / "market", current) as (capabilities, clock):
                bundle = capabilities._bundle
                service = bundle.service

                gate = NativeVenueClockGate(bundle, clock)
                world = make_world(clock=clock, book=RiskBook.LIVE)
                spec = replace(
                    stage_spec(world, VenueId.BINANCE),
                    clock_alarm_ms=service.policy.offset_alarm_ms,
                    clock_gate=gate,
                    clock_policy=service.policy,
                )
                registry = stage_registry((spec,), clock=clock)
                try:
                    actual = registry.parts(VenueId.BINANCE).clock
                    assert actual is gate
                    assert actual.policy == service.policy
                    assert actual.clock is clock
                    assert await actual.round() == service.estimate()
                    assert actual.estimate() == service.estimate()
                    assert actual.usable() == service.estimate().usable_for_signing
                    assert isinstance(clock, ManualClock)
                    clock.advance_ns((service.policy.max_sample_age_s + 1) * 1_000_000_000)
                    assert actual.estimate() == service.estimate()
                    assert actual.skew() == (service.estimate().state is ClockOffsetState.NO_TRADE)
                    actual.wall_step()
                    assert actual.estimate() == service.estimate()
                    assert not actual.usable()
                finally:
                    registry.close()
                with pytest.raises(ValueError, match="VENUE_CLOCK_OWNER_CHANGED"):
                    stage_registry((spec,), clock=ManualClock(clock.now_utc_ns()))
                foreign = replace(spec, venue=VenueId.BYBIT)
                with pytest.raises(ValueError, match="VENUE_CLOCK_OWNER_CHANGED"):
                    stage_registry((foreign,), clock=clock)
                changed_policy = service.policy.model_copy(
                    update={"offset_alarm_ms": service.policy.offset_alarm_ms + 1}
                )
                with pytest.raises(ValueError, match="VENUE_CLOCK_OWNER_CHANGED"):
                    stage_registry((replace(spec, clock_policy=changed_policy),), clock=clock)

        asyncio.run(scenario())
