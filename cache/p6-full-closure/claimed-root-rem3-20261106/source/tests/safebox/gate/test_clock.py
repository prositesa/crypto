"""The exchange clock estimators and the fail-closed clock row with its Kraken exception (SI5)."""

import threading

import pytest

from tests.safebox.gate.fakes import FakeClock
from trader_safebox.gate.clock import (
    KRAKEN_CLOCK_MAX_AGE_S,
    ClockError,
    ClockVerdict,
    ExchangeClocks,
)
from trader_safebox.wire import GateEffect, Venue

MS = 1_000_000
S = 1_000_000_000


class Probes:
    def __init__(self) -> None:
        self.calls: list[Venue] = []

    def __call__(self, venue: Venue) -> None:
        self.calls.append(venue)


def sample(
    clocks: ExchangeClocks, clock: FakeClock, venue: Venue, *, offset_ms: int, rtt_ms: int
) -> None:
    clocks.add_sample(
        venue,
        server_ms=clock.utc_ns // MS + offset_ms,
        sent_utc_ns=clock.utc_ns - rtt_ms * MS // 2,
        received_utc_ns=clock.utc_ns + rtt_ms * MS // 2,
        sent_mono_ns=clock.mono_ns - rtt_ms * MS // 2,
        received_mono_ns=clock.mono_ns + rtt_ms * MS // 2,
    )


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT, Venue.OKX])
def test_unknown_offset_holds_reducing_refuses_the_rest_and_probes_once(venue: Venue) -> None:
    clock, probes = FakeClock(), Probes()
    clocks = ExchangeClocks(clock, probes)
    assert clocks.verdict(venue, GateEffect.RISK_REDUCING) is ClockVerdict.HOLD
    assert clocks.verdict(venue, GateEffect.RISK_INCREASING) is ClockVerdict.NOT_READY
    assert clocks.verdict(venue, GateEffect.SETTING) is ClockVerdict.NOT_READY
    assert probes.calls == [venue]  # one immediate probe, paced
    with pytest.raises(ClockError):
        clocks.corrected_ms(venue)  # never the uncorrected host clock
    with pytest.raises(ClockError):
        clocks.sign_basis_ms(venue)


def test_kraken_signs_at_once_without_a_sample_except_increasing_and_settings() -> None:
    clock, probes = FakeClock(), Probes()
    clocks = ExchangeClocks(clock, probes)
    assert clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING) is ClockVerdict.SIGN
    assert clocks.verdict(Venue.KRAKEN, GateEffect.RISK_INCREASING) is ClockVerdict.NOT_READY
    assert clocks.verdict(Venue.KRAKEN, GateEffect.SETTING) is ClockVerdict.NOT_READY
    assert clocks.sign_basis_ms(Venue.KRAKEN) == clock.utc_ns // MS  # host-clock nonce basis
    assert probes.calls == [Venue.KRAKEN]


def test_kraken_probe_pacing_and_the_quiet_time_after_a_relay_block() -> None:
    clock, probes = FakeClock(), Probes()
    clocks = ExchangeClocks(clock, probes)
    clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING)
    clock.advance(9 * S)
    clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING)
    assert len(probes.calls) == 1
    clock.advance(1 * S)
    clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING)
    assert len(probes.calls) == 2
    clocks.note_relay_block(Venue.KRAKEN)
    clock.advance(599 * S)
    clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING)
    assert len(probes.calls) == 2
    clock.advance(1 * S)
    clocks.verdict(Venue.KRAKEN, GateEffect.RISK_REDUCING)
    assert len(probes.calls) == 3


def test_the_estimate_is_the_lowest_uncertainty_of_the_last_ten() -> None:
    clock = FakeClock()
    clocks = ExchangeClocks(clock, Probes())
    sample(clocks, clock, Venue.BINANCE, offset_ms=40, rtt_ms=200)
    sample(clocks, clock, Venue.BINANCE, offset_ms=25, rtt_ms=10)
    sample(clocks, clock, Venue.BINANCE, offset_ms=90, rtt_ms=300)
    assert clocks.verdict(Venue.BINANCE, GateEffect.RISK_INCREASING) is ClockVerdict.SIGN
    assert clocks.corrected_ms(Venue.BINANCE) == clock.utc_ns // MS + 25
    for _ in range(10):
        sample(clocks, clock, Venue.BINANCE, offset_ms=70, rtt_ms=100)
    assert clocks.corrected_ms(Venue.BINANCE) == clock.utc_ns // MS + 70


def test_kraken_offset_ages_out_or_is_too_uncertain() -> None:
    clock = FakeClock()
    clocks = ExchangeClocks(clock, Probes())
    sample(clocks, clock, Venue.KRAKEN, offset_ms=5, rtt_ms=40)
    assert clocks.known(Venue.KRAKEN)
    assert clocks.sign_basis_ms(Venue.KRAKEN) == clock.utc_ns // MS + 5
    clock.advance(KRAKEN_CLOCK_MAX_AGE_S * S + 21 * MS)  # the sample was received at +20 ms
    assert not clocks.known(Venue.KRAKEN)
    sample(clocks, clock, Venue.KRAKEN, offset_ms=5, rtt_ms=1_000)  # uncertainty 501 ms
    assert not clocks.known(Venue.KRAKEN)
    assert clocks.verdict(Venue.KRAKEN, GateEffect.RISK_INCREASING) is ClockVerdict.NOT_READY


def test_a_wall_clock_step_drops_every_sample() -> None:
    clock = FakeClock()
    clocks = ExchangeClocks(clock, Probes())
    sample(clocks, clock, Venue.BINANCE, offset_ms=5, rtt_ms=10)
    sample(clocks, clock, Venue.BYBIT, offset_ms=5, rtt_ms=10)
    clock.utc_ns += 2 * S  # the host's UTC jumps, monotonic does not
    assert not clocks.known(Venue.BINANCE)
    assert not clocks.known(Venue.BYBIT)


def test_hold_ends_when_a_sample_arrives_or_times_out() -> None:
    clock = FakeClock()
    clocks = ExchangeClocks(clock, Probes())
    timer = threading.Timer(0.05, sample, (clocks, clock, Venue.OKX), {"offset_ms": 1, "rtt_ms": 2})
    timer.start()
    assert clocks.wait_known(Venue.OKX, 5_000)
    timer.join()
    stepping = FakeClock(step_ns=3 * S)
    assert not ExchangeClocks(stepping, Probes()).wait_known(Venue.OKX, 2_000)


@pytest.mark.parametrize(
    ("sent_mono", "received_mono", "server_ms"), [(10, 5, 1), (5, 10, -1), (-1, 10, 1)]
)
def test_impossible_samples_are_refused(sent_mono: int, received_mono: int, server_ms: int) -> None:
    clocks = ExchangeClocks(FakeClock(), Probes())
    with pytest.raises(ClockError):
        clocks.add_sample(
            Venue.BINANCE,
            server_ms=server_ms,
            sent_utc_ns=1,
            received_utc_ns=2,
            sent_mono_ns=sent_mono,
            received_mono_ns=received_mono,
        )
