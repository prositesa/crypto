"""Pure timing DATA controls; no clock-domain, native or financial authority."""

from __future__ import annotations

import pytest

from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader.agent.brain.timing import deadline_at_exchange
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_records import ExchangeTimingV1, OriginalDeadlineV1
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId


def owned_point(
    clock: ManualClock, *, source: VenueId = VenueId.BINANCE, missing_offset: bool = False
) -> ExchangeTimingV1:
    """Declared inputs retain the production port's documented mono-then-UTC order."""
    mono, host = clock.monotonic_ns(), clock.now_utc_ns()
    sample = OffsetSample(0, 0, 0, host, mono, host // NS_PER_MS)
    snapshot = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=() if missing_offset else (sample,),
        invalidated=missing_offset,
    )
    return ExchangeTimingV1.from_owned(
        OwnedExchangeObservation(source, snapshot.project(host_utc_ns=host, monotonic_ns=mono))
    )


def origin_and_deadline(clock: ManualClock, *, span_ms: int = 1) -> OriginalDeadlineV1:
    origin = owned_point(clock)
    assert origin.exchange_ms is not None
    return deadline_at_exchange(origin, origin.exchange_ms + span_ms)


def test_original_host_axis_preserves_submillisecond_origin_without_floor_renewal() -> None:
    clock = ManualClock(NS_PER_S + NS_PER_MS // 3)
    original = origin_and_deadline(clock)
    origin = original.origin.observation
    assert origin is not None
    clock.advance_ns(NS_PER_MS // 4)
    result = assess_owned_call_timing(original, owned_point(clock))
    assert result.state is CallTimingState.IN_WINDOW
    assert result.deadline_mono_ns == (
        origin.monotonic_ns + original.deadline_utc_ns - origin.host_utc_ns
    )
    assert original.origin.exchange_ms is not None
    floor_projection = (
        origin.monotonic_ns + (original.deadline_exch_ms - original.origin.exchange_ms) * NS_PER_MS
    )
    assert result.deadline_mono_ns is not None
    assert result.deadline_mono_ns < floor_projection


def test_new_sample_and_current_exchange_crossing_do_not_renew_or_expire_original_mono() -> None:
    clock = ManualClock(NS_PER_S + NS_PER_MS // 3)
    original = origin_and_deadline(clock)
    clock.advance_ns(NS_PER_MS // 4)
    sent = owned_point(clock)
    step = WALL_CLOCK_ALLOWANCE_NS // 2
    assert 0 < step <= WALL_CLOCK_ALLOWANCE_NS
    clock.step_utc_ns(step)
    received = owned_point(clock)
    assert received.exchange_ms is not None
    assert received.exchange_ms > original.deadline_exch_ms
    assert original.origin.observation is not None
    assert received.observation is not None
    assert received.observation.selected_sample != original.origin.observation.selected_sample
    result = assess_owned_call_timing(original, received, after=sent)
    assert result.state is CallTimingState.IN_WINDOW
    assert result.reason is None


@pytest.mark.parametrize("source_missing", [True, False])
def test_genuine_point_unavailability_is_unknown(source_missing: bool) -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    point = (
        ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
        if source_missing
        else owned_point(clock, missing_offset=True)
    )
    result = assess_owned_call_timing(original, point)
    assert result.state is CallTimingState.UNKNOWN
    assert result.reason == ("SOURCE_UNAVAILABLE" if source_missing else "OFFSET_UNAVAILABLE")


def test_fresh_receipt_cannot_supply_missing_original_dispatch_point() -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    result = assess_owned_call_timing(
        original, owned_point(clock), after=ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
    )
    assert result.state is CallTimingState.UNKNOWN
    assert result.reason == "SOURCE_UNAVAILABLE"


def test_different_owned_venue_and_regressed_point_order_remain_unknown() -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    other = next(source for source in VenueId if source is not VenueId.BINANCE)
    result = assess_owned_call_timing(original, owned_point(clock, source=other))
    assert result.state is CallTimingState.UNKNOWN
    assert result.reason == "SOURCE_CHANGED"
    earlier = owned_point(clock)
    clock.advance_ns(NS_PER_MS // 4)
    later = owned_point(clock)
    result = assess_owned_call_timing(original, earlier, after=later)
    assert result.state is CallTimingState.UNKNOWN
    assert result.reason == "MONOTONIC_ORDER_UNAVAILABLE"


def test_expired_original_mono_is_late_despite_an_earlier_current_exchange_label() -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    origin = original.origin.observation
    assert origin is not None
    duration = original.deadline_utc_ns - origin.host_utc_ns
    clock.advance_ns(duration + 1)
    clock.step_utc_ns(-duration)
    point = owned_point(clock)
    assert point.exchange_ms is not None
    assert point.exchange_ms <= original.deadline_exch_ms
    result = assess_owned_call_timing(original, point)
    assert result.state is CallTimingState.LATE
    assert result.reason == "ORIGINAL_DEADLINE_ELAPSED"


def test_existing_explicit_call_window_only_adds_a_cap_and_supplies_no_domain_proof() -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    origin = original.origin.observation
    assert origin is not None
    duration = original.deadline_utc_ns - origin.host_utc_ns
    window = OriginalCallWindowV1(
        issued_mono_ns=origin.monotonic_ns,
        expires_mono_ns=origin.monotonic_ns + duration // 2,
        boot_id="01234567-0123-4567-89ab-0123456789ab",
        time_namespace="kernel-global",
    )
    clock.advance_ns(duration // 2)
    point = owned_point(clock)
    assert assess_owned_call_timing(original, point).state is CallTimingState.IN_WINDOW
    result = assess_owned_call_timing(original, point, original_window=window)
    assert result.state is CallTimingState.LATE
    assert result.reason == "ORIGINAL_CALL_WINDOW_ELAPSED"


def test_codec_readable_deadline_with_no_actual_creator_axis_remains_unknown() -> None:
    clock = ManualClock(NS_PER_S)
    original = origin_and_deadline(clock)
    # The public codec deliberately requires only a known origin. This is valid
    # external DATA, not a frozen-model mutation or an inferred creator contract.
    other_axis = OriginalDeadlineV1(
        deadline_utc_ns=original.deadline_utc_ns + 1,
        deadline_exch_ms=original.deadline_exch_ms,
        origin=original.origin,
    )
    result = assess_owned_call_timing(other_axis, owned_point(clock))
    assert result.state is CallTimingState.UNKNOWN
    assert result.reason == "ORIGINAL_AXIS_UNAVAILABLE"
