"""The exchange clock estimators of the gate (task SI5).

Owner document: .cache/si-design/PLAN.md 4.5 (the fail-closed row "Clock offset unknown for
    venue v", QR-05, PC2-06 (g)) and 6.D Clock (the Kraken row: offset = serverTime - (t_send +
    t_recv) / 2, uncertainty = RTT / 2 + 1 ms, the lowest-uncertainty sample of the last 10,
    KRAKEN_CLOCK_MAX_AGE_S 180 and KRAKEN_CLOCK_MAX_UNCERTAINTY_MS 500, the probe pacing).

Nothing is signed on a venue without a usable offset, because no timestamp it would accept can be
made: sbox probes the venue's keyless time endpoint at once; a RISK_REDUCING request is held for
at most 2,000 ms (journal state WAITING_CLOCK) and signed as soon as one sample makes the offset
usable; past that, and for every other request, the answer is NOT_READY(CLOCK), never a GUARD
refusal. KRAKEN is the exception: its signature carries no timestamp, so with no usable Kraken
offset everything except RISK_INCREASING and SETTING writes is signed at once with the host-clock
nonce basis, and those two are NOT_READY(CLOCK).

The offset is anchored on the host UTC clock as the plan states; a wall-clock step (the host's
UTC minus its monotonic clock moving by more than WALL_STEP_TOLERANCE_MS) drops every sample of
every venue, which makes the offsets unknown until the next probe answers.
"""

import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_safebox.vault.clock import Clock
from trader_safebox.wire import GateEffect, Venue

CLOCK_HOLD_MS: Final = 2_000
SAMPLES_KEPT: Final = 10
KRAKEN_CLOCK_MAX_UNCERTAINTY_MS: Final = 500
KRAKEN_CLOCK_MAX_AGE_S: Final = 180
KRAKEN_PROBE_INTERVAL_S: Final = 10
KRAKEN_PROBE_QUIET_S: Final = 600
WALL_STEP_TOLERANCE_MS: Final = 1_000
"""A detected wall-clock step: PLAT-20's 1 s bound on |local - exchange|."""
_NS_PER_MS: Final = 1_000_000
_NS_PER_S: Final = 1_000_000_000
_UNCERTAINTY_FLOOR_NS: Final = _NS_PER_MS


class ClockError(ValueError):
    """A fixed refusal: no usable offset, or an impossible sample."""


class ClockVerdict(StrEnum):
    SIGN = "SIGN"
    HOLD = "HOLD"
    NOT_READY = "NOT_READY"


@dataclass(frozen=True, slots=True)
class Sample:
    offset_ns: int
    uncertainty_ns: int
    taken_mono_ns: int
    wall_minus_mono_ns: int


class _VenueClock:
    __slots__ = ("probe_started_ns", "quiet_until_ns", "samples")

    def __init__(self) -> None:
        self.samples: deque[Sample] = deque(maxlen=SAMPLES_KEPT)
        self.probe_started_ns: int | None = None
        self.quiet_until_ns: int | None = None


class ExchangeClocks:
    """One estimator per venue; ``probe`` starts one keyless time read and never blocks."""

    def __init__(self, clock: Clock, probe: Callable[[Venue], None]) -> None:
        self._clock = clock
        self._probe = probe
        self._condition = threading.Condition()
        self._venues = {venue: _VenueClock() for venue in Venue}

    # --- samples ----------------------------------------------------------------------------

    def add_sample(
        self,
        venue: Venue,
        *,
        server_ms: int,
        sent_utc_ns: int,
        received_utc_ns: int,
        sent_mono_ns: int,
        received_mono_ns: int,
    ) -> None:
        """One keyless time read or one signed response's server time (6.D Clock)."""
        values = (server_ms, sent_utc_ns, received_utc_ns, sent_mono_ns, received_mono_ns)
        if (
            any(type(value) is not int or value < 0 for value in values)
            or received_mono_ns < sent_mono_ns
        ):
            raise ClockError("impossible clock sample")
        midpoint_utc = (sent_utc_ns + received_utc_ns) // 2
        midpoint_mono = (sent_mono_ns + received_mono_ns) // 2
        sample = Sample(
            offset_ns=server_ms * _NS_PER_MS - midpoint_utc,
            uncertainty_ns=(received_mono_ns - sent_mono_ns) // 2 + _UNCERTAINTY_FLOOR_NS,
            taken_mono_ns=received_mono_ns,
            wall_minus_mono_ns=midpoint_utc - midpoint_mono,
        )
        with self._condition:
            state = self._venues[venue]
            if state.samples and _stepped(state.samples[-1], sample.wall_minus_mono_ns):
                state.samples.clear()
            state.samples.append(sample)
            state.probe_started_ns = None
            self._condition.notify_all()

    def probe_failed(self, venue: Venue) -> None:
        """The probe answered nothing usable; a new one may start (pacing still applies)."""
        with self._condition:
            self._venues[venue].probe_started_ns = None

    def note_relay_block(self, venue: Venue) -> None:
        """A Cloudflare 429, 1015 or 403 on the relay IP: no Kraken probe for 600 s (6.D)."""
        with self._condition:
            state = self._venues[venue]
            state.quiet_until_ns = self._clock.monotonic_ns() + KRAKEN_PROBE_QUIET_S * _NS_PER_S

    # --- the estimate -----------------------------------------------------------------------

    def _usable(self, venue: Venue) -> Sample | None:
        state = self._venues[venue]
        if not state.samples:
            return None
        now_mono = self._clock.monotonic_ns()
        newest = state.samples[-1]
        if _stepped(newest, self._clock.now_utc_ns() - now_mono):
            for each in self._venues.values():
                each.samples.clear()
            return None
        if venue is Venue.KRAKEN and (
            now_mono - newest.taken_mono_ns > KRAKEN_CLOCK_MAX_AGE_S * _NS_PER_S
            or newest.uncertainty_ns > KRAKEN_CLOCK_MAX_UNCERTAINTY_MS * _NS_PER_MS
        ):
            return None
        return min(state.samples, key=lambda sample: sample.uncertainty_ns)

    def known(self, venue: Venue) -> bool:
        with self._condition:
            return self._usable(venue) is not None

    def corrected_ms(self, venue: Venue) -> int:
        """The exchange-corrected UTC in ms for a signature; never the uncorrected host clock."""
        with self._condition:
            best = self._usable(venue)
            if best is None:
                raise ClockError("clock offset unknown")
            return (self._clock.now_utc_ns() + best.offset_ns) // _NS_PER_MS

    def kraken_nonce_basis_ms(self) -> int:
        """Kraken's nonce basis: the corrected now, or the host now while the offset is unknown
        (6.D: the nonce never needs the exchange clock; the signer keeps max(hwm + 1, basis))."""
        with self._condition:
            best = self._usable(Venue.KRAKEN)
            offset = 0 if best is None else best.offset_ns
            return (self._clock.now_utc_ns() + offset) // _NS_PER_MS

    def sign_basis_ms(self, venue: Venue) -> int:
        """What the signer gets: Kraken's nonce basis, else the corrected time (or ClockError)."""
        if venue is Venue.KRAKEN:
            return self.kraken_nonce_basis_ms()
        return self.corrected_ms(venue)

    # --- the fail-closed row ----------------------------------------------------------------

    def _start_probe(self, venue: Venue) -> bool:
        state = self._venues[venue]
        now = self._clock.monotonic_ns()
        if venue is Venue.KRAKEN:
            if state.quiet_until_ns is not None and now < state.quiet_until_ns:
                return False
            pace = KRAKEN_PROBE_INTERVAL_S * _NS_PER_S
        else:
            pace = CLOCK_HOLD_MS * _NS_PER_MS
        if state.probe_started_ns is not None and now - state.probe_started_ns < pace:
            return False
        state.probe_started_ns = now
        return True

    def verdict(self, venue: Venue, effect: GateEffect) -> ClockVerdict:
        """SIGN, HOLD (a RISK_REDUCING request, not Kraken) or NOT_READY; probes when unknown."""
        with self._condition:
            if self._usable(venue) is not None:
                return ClockVerdict.SIGN
            start = self._start_probe(venue)
        if start:
            self._probe(venue)
        if venue is Venue.KRAKEN:
            if effect in {GateEffect.RISK_INCREASING, GateEffect.SETTING}:
                return ClockVerdict.NOT_READY
            return ClockVerdict.SIGN
        return ClockVerdict.HOLD if effect is GateEffect.RISK_REDUCING else ClockVerdict.NOT_READY

    def wait_known(self, venue: Venue, timeout_ms: int) -> bool:
        """Wait at most ``timeout_ms`` (the 2,000 ms hold) for a usable offset."""
        deadline = self._clock.monotonic_ns() + timeout_ms * _NS_PER_MS
        with self._condition:
            while self._usable(venue) is None:
                remaining = deadline - self._clock.monotonic_ns()
                if remaining <= 0:
                    return False
                self._condition.wait(remaining / _NS_PER_S)
            return True


def _stepped(sample: Sample, wall_minus_mono_ns: int) -> bool:
    return abs(wall_minus_mono_ns - sample.wall_minus_mono_ns) > WALL_STEP_TOLERANCE_MS * _NS_PER_MS
