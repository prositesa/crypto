"""Actual owned history, original clock readings and detached observation DATA."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk.test_owned_clock_source import (
    MS,
    ControlledClock,
    ControlledSource,
    _empty,
    _install,
)
from trader.admin.ctl.clock_service import _OwnedExchangeTime
from trader_domain.clock import ClockOffsetState, OffsetObservation, OffsetReason
from trader_domain.clock_service import ObservedExchangeTime, OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.risk.clock_source import ClockSourceView


def test_observe_captures_once_before_one_original_mono_then_utc_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    controller = repo.clock_source()
    reader: ObservedExchangeTime = _OwnedExchangeTime(controller, clock)
    original_capture = controller.capture
    original = original_capture()
    root = repo._capture_root()
    calls = source.calls
    source.forbid = True
    clock.trace.clear()

    def capture() -> ClockSourceView:
        clock.trace.append(("capture", None))
        return original_capture()

    monkeypatch.setattr(controller, "capture", capture)
    expected = original.snapshot.project(host_utc_ns=clock.utc, monotonic_ns=clock.mono)
    observed = reader.observe()

    assert clock.trace == [("capture", None), ("M", clock.mono), ("U", clock.utc)]
    assert observed.source is original.source is VenueId.BINANCE
    assert observed.point == expected
    assert observed.point is not expected
    assert observed.point.selected_sample is not expected.selected_sample
    assert observed.point.estimate is not expected.estimate
    assert source.calls == calls
    assert repo._capture_root() is root


def test_one_observation_keeps_its_captured_history_during_later_invalidation() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    controller = repo.clock_source()
    reader = _OwnedExchangeTime(controller, clock)
    before = controller.capture()
    expected = before.snapshot.project(host_utc_ns=clock.utc, monotonic_ns=clock.mono)
    invalidated = False

    def invalidate_once() -> None:
        nonlocal invalidated
        if not invalidated:
            invalidated = True
            controller.invalidate()

    clock.guard = invalidate_once
    observed = reader.observe()
    clock.guard = None
    assert invalidated
    assert observed.point == expected
    assert observed.point.selected_sample is not None
    assert controller.capture().snapshot.invalidated
    later = reader.observe()
    assert later.point.selected_sample is None
    assert later.point.estimate.reasons == (OffsetReason.INVALIDATED,)
    assert observed.point == expected


@pytest.mark.parametrize("absence", ["no-sample", "invalidated", "stale", "clock-stepped"])
def test_unavailable_anchor_preserves_original_projection_without_time_fallback(
    absence: str,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    controller = repo.clock_source()
    if absence != "no-sample":
        _install(repo)
    if absence == "invalidated":
        controller.invalidate()
    elif absence == "stale":
        elapsed = (controller.capture().snapshot.policy.max_sample_age_s + 1) * 1_000_000_000
        clock.utc += elapsed
        clock.mono += elapsed
    elif absence == "clock-stepped":
        clock.mono -= 1
    original = controller.capture()
    expected = original.snapshot.project(host_utc_ns=clock.utc, monotonic_ns=clock.mono)
    calls = source.calls
    observed = _OwnedExchangeTime(controller, clock).observe()
    assert observed.source is VenueId.BINANCE
    assert observed.point == expected
    assert observed.point.selected_sample is None
    assert observed.point.estimate.offset_ns is None
    assert observed.point.estimate.state is ClockOffsetState.NO_TRADE
    assert source.calls == calls


def test_offset_alarm_remains_observed_data_with_its_original_signing_usability() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    controller = repo.clock_source()
    policy = controller.capture().snapshot.policy
    source.answer = clock.utc // MS + policy.offset_alarm_ms + 1
    _install(repo)
    observed = _OwnedExchangeTime(controller, clock).observe()
    assert observed.point.selected_sample is not None
    assert observed.point.estimate.state is ClockOffsetState.NO_TRADE
    assert OffsetReason.OFFSET_ALARM in observed.point.estimate.reasons
    assert observed.point.estimate.usable_for_signing


def test_observation_uses_the_recorded_utc_read_even_when_clock_moves_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    controller = repo.clock_source()
    original = controller.capture()
    utc, mono = clock.utc, clock.mono
    original_utc = clock.now_utc_ns

    def utc_then_advance() -> int:
        result = original_utc()
        clock.utc += MS
        clock.mono += MS
        return result

    monkeypatch.setattr(clock, "now_utc_ns", utc_then_advance)
    clock.trace.clear()
    observed = _OwnedExchangeTime(controller, clock).observe()
    assert clock.trace == [("M", mono), ("U", utc)]
    assert observed.point == original.snapshot.project(host_utc_ns=utc, monotonic_ns=mono)
    assert observed.point.host_utc_ns != clock.utc


def test_legacy_methods_keep_their_original_read_orders_and_values() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    reader = _OwnedExchangeTime(repo.clock_source(), clock)
    observed = reader.observe()
    estimate = observed.point.estimate
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    for operation, expected, order in (
        (reader.estimate, estimate, ["M", "U"]),
        (reader.corrected_utc_ns, clock.utc + estimate.offset_ns, ["M", "U", "U"]),
        (
            reader.signing_timestamp_ms,
            (clock.utc + estimate.offset_ns - estimate.uncertainty_ns) // MS,
            ["M", "U", "U"],
        ),
    ):
        clock.trace.clear()
        assert operation() == expected
        assert [name for name, _ in clock.trace] == order


def test_observation_detaches_nested_data_and_requires_native_source_and_readings() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    original = _OwnedExchangeTime(repo.clock_source(), clock).observe()
    observed = OwnedExchangeObservation(original.source, original.point)
    assert observed == original
    assert observed.point is not original.point
    assert observed.point.selected_sample is not original.point.selected_sample
    assert observed.point.estimate is not original.point.estimate
    with pytest.raises(TypeError, match="source"):
        OwnedExchangeObservation(cast("VenueId", "binance"), original.point)
    invalid_utc: object = True
    with pytest.raises(TypeError, match="host readings"):
        OwnedExchangeObservation(
            original.source,
            OffsetObservation(
                cast("int", invalid_utc),
                original.point.monotonic_ns,
                original.point.selected_sample,
                original.point.estimate,
            ),
        )
