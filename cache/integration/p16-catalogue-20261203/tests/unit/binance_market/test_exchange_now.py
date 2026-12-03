"""Actual owned ExchangeNow measurements plus one untrusted L0 arithmetic input."""

import asyncio
from dataclasses import dataclass

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.scripted import ScriptedTransport, response
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.market_client import ExchangeNow, exchange_now_from_owned
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetState,
    ClockOffsetUnavailableError,
    ManualClock,
    OffsetEstimate,
)
from trader_domain.clock_service import ClockRefreshResult

START_NS = 1_791_619_231 * NS_PER_S
START_MONO_NS = 100 * NS_PER_S
OFFSET_NS = -120 * NS_PER_MS
RTT_NS = 293 * NS_PER_MS


def unmeasured(
    *, policy: ClockOffsetPolicy | None = None
) -> tuple[ManualClock, BinanceClockBundle, ScriptedTransport]:
    """A complete native owner, with no installed/imported sample."""
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    transport = ScriptedTransport(clock)
    settings = BinanceReadSettings(
        futures_origin="https://owned-time.example.invalid",
        clock_policy=policy or ClockOffsetPolicy(),
        sync_clock_on_connect=False,
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=(),
        ledgers=(),
    )
    return clock, bundle, transport


def measured(
    offset_ns: int = OFFSET_NS, *, uncertainty_ns: int = (RTT_NS + NS_PER_MS) // 2
) -> tuple[ManualClock, BinanceClockBundle]:
    """Choose real RTT from independent u=(RTT+Q)/2; never import a sample."""
    assert uncertainty_ns >= NS_PER_MS // 2
    clock, bundle, transport = unmeasured()
    rtt = 2 * uncertainty_ns - NS_PER_MS
    transport.uplink_ns = rtt // 2
    transport.downlink_ns = rtt - rtt // 2
    transport.on(
        "/fapi/v1/time",
        lambda _req: response(fixtures.time_body((clock.now_utc_ns() + offset_ns) // NS_PER_MS)),
    )
    assert asyncio.run(bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
    sample = bundle.repository.clock_source().capture().snapshot.samples[0]
    assert sample.rtt_ns == rtt
    assert sample.uncertainty_ns == uncertainty_ns
    return clock, bundle


def test_an_owner_that_was_never_measured_gives_no_reading() -> None:
    clock, bundle, _transport = unmeasured()
    read = exchange_now_from_owned(clock, bundle.exchange_time)
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_the_reading_is_host_utc_plus_the_offset_and_the_uncertainty_rounded_up() -> None:
    clock, bundle = measured()
    read = exchange_now_from_owned(clock, bundle.exchange_time)
    estimate = bundle.service.estimate()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    reading = read()
    assert reading.now_ms == (clock.now_utc_ns() + estimate.offset_ns) // NS_PER_MS
    assert (
        (reading.uncertainty_ms - 1) * NS_PER_MS
        < estimate.uncertainty_ns
        <= reading.uncertainty_ms * NS_PER_MS
    )
    assert reading.uncertainty_ms >= 147


def test_the_reading_follows_the_clock() -> None:
    clock, bundle = measured()
    read = exchange_now_from_owned(clock, bundle.exchange_time)
    first = read()
    clock.advance_ns(2 * NS_PER_S)
    second = read()
    assert second.now_ms - first.now_ms == 2000
    assert second.uncertainty_ms >= first.uncertainty_ms


def test_an_invalidated_owner_gives_no_reading() -> None:
    clock, bundle = measured()
    read = exchange_now_from_owned(clock, bundle.exchange_time)
    assert isinstance(read(), ExchangeNow)
    bundle.service.invalidate()
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_samples_that_are_too_old_give_no_reading() -> None:
    clock, bundle = measured()
    read = exchange_now_from_owned(clock, bundle.exchange_time)
    clock.advance_ns((bundle.service.policy.max_sample_age_s + 1) * NS_PER_S)
    with pytest.raises(ClockOffsetUnavailableError):
        read()


def test_an_actual_measurement_at_its_uncertainty_cap_gives_no_reading() -> None:
    cap = ClockOffsetPolicy().max_uncertainty_ms * NS_PER_MS
    clock, bundle = measured(offset_ns=0, uncertainty_ns=cap)
    with pytest.raises(ClockOffsetUnavailableError):
        exchange_now_from_owned(clock, bundle.exchange_time)()


def test_a_large_offset_is_still_a_reading_because_the_correction_absorbs_it() -> None:
    clock, bundle = measured(offset_ns=2 * NS_PER_S)
    estimate = bundle.service.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.usable_for_signing
    reading = exchange_now_from_owned(clock, bundle.exchange_time)()
    assert reading.now_ms == clock.now_utc_ns() // NS_PER_MS + 2000


@pytest.mark.parametrize(
    ("uncertainty_ns", "expected_ms"),
    [
        (NS_PER_MS // 2, 1),
        (NS_PER_MS - 1, 1),
        (NS_PER_MS, 1),
        (NS_PER_MS + 1, 2),
        (147 * NS_PER_MS - 1, 147),
    ],
)
def test_actual_measurable_uncertainty_is_rounded_up_never_down(
    uncertainty_ns: int, expected_ms: int
) -> None:
    clock, bundle = measured(offset_ns=0, uncertainty_ns=uncertainty_ns)
    assert exchange_now_from_owned(clock, bundle.exchange_time)().uncertainty_ms == expected_ms


@dataclass(frozen=True)
class UntrustedArithmeticReader:
    """ONLY a readonly L0 stub, never repository/producer/runtime authority."""

    def estimate(self) -> OffsetEstimate:
        """1ns is deliberately below the actual probe's500000ns resolution floor."""
        return OffsetEstimate(ClockOffsetState.OK, (), 0, 1, 0, 0, 1, 1)

    def corrected_utc_ns(self) -> int:
        """The helper must keep its own established later UTC arithmetic."""
        raise AssertionError("unexpected delegation")

    def signing_timestamp_ms(self) -> int:
        """No signer/source can be inferred from this arithmetic fixture."""
        raise AssertionError("unexpected signer")


def test_literal_one_nanosecond_ceiling_is_untrusted_l0_arithmetic_only() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    reading = exchange_now_from_owned(clock, UntrustedArithmeticReader())()
    assert reading.uncertainty_ms == 1
    assert reading.now_ms == START_NS // NS_PER_MS
