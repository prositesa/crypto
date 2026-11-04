"""Clock offset to the exchange: measured on a schedule, handed to the lag monitor.

"How far is this PC's clock from the exchange's, and how sure are we?" The lag of every stream
element (rules MD-05 and MD-06) is the host time at receipt, corrected by that offset, minus the
event time of the element; without a usable offset the absolute lag is UNKNOWN and never PASS
(decision D13). ``ClockSync`` refreshes the required owned clock service
from ``GET /fapi/v1/time`` and keeps the ``LagMonitor`` told about the newest estimate.

Owner document: research/binance.md BX-TIME-01 to BX-TIME-03 and BX-CFG-03 (the exchange time, the
    offset alarm, the resync interval ``time.resync_interval_s``); MARKET_INTELLIGENCE.md section
    11 (MD-05 and MD-06); the Phase 3 design of 2026-10-10 (decision D13 and task T13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Only the public time read is made; nothing is signed.

The schedule (one weight per probe, ``GET /fapi/v1/time``):

* a ROUND of ``sample_count`` probes (the estimator's own policy, 8 by default) every
  ``time.resync_interval_s`` (300 s), and at once when there is no usable estimate or after an
  invalidation;
* in between, ONE probe every ``data.verify_interval_s`` (60 s). It keeps a fresh small REST
  round trip for the model (rule MD-07 counts samples for ``data.verify_max_age_s`` only, and a
  round every 300 s alone would leave the window empty for two minutes of every five) and adds a
  clock sample for free;
* a failed round or probe waits 5 s, then 10 s and so on up to 60 s before the next try, and a
  throttled or banned answer (429, 418, a budget refusal) ends the round at once (``abort_round``).

The estimate is read once per second and given to the lag monitor, so an estimate that has aged out
(or been invalidated by a clock step that the estimator noticed itself) stops being used within a
second. The NO_TRADE state of the estimator belongs to Power (``NTC.CLOCK_SKEW``, Phase 19); here it
only makes the absolute lag UNKNOWN. Not thread safe: one owner, the asyncio loop of the hub.
"""

from dataclasses import dataclass, replace
from typing import Final, Literal

from trader.marketdata.loopmon import LagMonitor
from trader_domain.clock import (
    NS_PER_S,
    Clock,
    OffsetEstimate,
    SampleRejectedError,
    TimeSourceError,
)
from trader_domain.clock_service import (
    ClockRefreshResult,
    OwnedClockRound,
    OwnedClockService,
    OwnedRoundStop,
)
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault, Waiter

TICK_NS: Final = NS_PER_S
"""Engineering bound, no document id: the estimate is handed to the lag monitor this often."""

RETRY_INITIAL_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: the first wait after a round or a probe that failed."""

RETRY_MAX_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the longest wait after repeated failures."""

RETRY_MAX_EXPONENT: Final = 4
"""Engineering bound, no document id: the wait stops doubling after this many failures."""

_ABORTING_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


class RestTimeSource:
    """The exchange clock as the estimator wants it, read through the ``MarketRest`` port."""

    def __init__(self, rest: MarketRest) -> None:
        """Wrap a REST port."""
        self._rest = rest

    async def server_time_ms(self) -> int:
        """The exchange time in milliseconds.

        Raises:
            TimeSourceError: the read failed; a throttle, a ban or a budget refusal asks the
                estimator to stop the round (``abort_round``).
        """
        try:
            return await self._rest.fetch_server_time()
        except MarketRestError as error:
            raise TimeSourceError(
                f"the exchange time could not be read: {error.fault.value}",
                abort_round=error.fault in _ABORTING_FAULTS,
            ) from error


@dataclass(slots=True)
class ClockSyncCounters:
    """What the clock keeper did, as plain counts (a copy is handed out)."""

    rounds: int = 0
    rounds_without_sample: int = 0
    probes: int = 0
    probe_failures: int = 0
    probes_rejected: int = 0
    samples_accepted: int = 0
    invalidations: int = 0
    stale_candidates: int = 0


class ClockSync:
    """Keeps the clock estimate fresh and the lag monitor told (see the module docstring)."""

    def __init__(
        self,
        clock_service: OwnedClockService,
        lag: LagMonitor,
        clock: Clock,
        waiter: Waiter,
        *,
        probe_interval_s: int,
    ) -> None:
        """Create the keeper; nothing is measured before ``run`` or ``measure_now``.

        ``probe_interval_s`` is ``data.verify_interval_s``: the spacing of the single probes.
        """
        if type(probe_interval_s) is not int or probe_interval_s < 1:
            raise ValueError("probe_interval_s must be an int of at least 1")
        self._clock_service = clock_service
        self._lag = lag
        self._clock = clock
        self._waiter = waiter
        self._probe_interval_ns = probe_interval_s * NS_PER_S
        self._counters = ClockSyncCounters()
        self._last_round_ns: int | None = None
        self._last_measure_ns: int | None = None
        self._next_attempt_ns = 0
        self._failures = 0
        self._stale_retry: Literal["round", "probe"] | None = None

    @property
    def counters(self) -> ClockSyncCounters:
        """A copy of the counters."""
        return replace(self._counters)

    @property
    def last_round_mono_ns(self) -> int | None:
        """When the newest round that gave a sample ended, or None."""
        return self._last_round_ns

    def estimate(self) -> OffsetEstimate:
        """The estimator's answer now (the lag monitor gets the same one every second)."""
        return self._clock_service.estimate()

    def invalidate(self) -> None:
        """Forget every sample (a resume, a clock step) and measure again at once.

        The lag monitor loses its offset immediately, so the absolute lag is UNKNOWN until the new
        round has a usable estimate (never PASS on an old offset).
        """
        self._clock_service.invalidate()
        self._lag.set_estimate(None)
        self._last_round_ns = None
        self._next_attempt_ns = 0
        self._failures = 0
        self._stale_retry = None
        self._counters.invalidations += 1

    async def run(self) -> None:
        """Measure on schedule and hand the estimate on, once per second, until cancelled."""
        while True:
            now = self._clock.monotonic_ns()
            await self.step(now)
            await self._waiter.wait_until(now + TICK_NS)

    async def step(self, now_mono_ns: int) -> None:
        """One turn: measure if one is due, then give the lag monitor the newest estimate."""
        if now_mono_ns >= self._next_attempt_ns:
            await self._measure_if_due(now_mono_ns)
        self._lag.set_estimate(self._clock_service.estimate())

    async def measure_now(self) -> OwnedClockRound:
        """Run one full round now, whatever the schedule says."""
        report = await self._round()
        self._lag.set_estimate(report.estimate)
        return report

    async def _measure_if_due(self, now: int) -> None:
        if self._stale_retry == "round":
            await self._round()
            return
        interval_ns = self._clock_service.policy.resync_interval_s * NS_PER_S
        usable = self._clock_service.estimate().usable_for_signing
        last_round = self._last_round_ns
        if last_round is None or not usable or now - last_round >= interval_ns:
            await self._round()
        elif self._stale_retry == "probe" or (
            self._last_measure_ns is None or now - self._last_measure_ns >= self._probe_interval_ns
        ):
            await self._probe()

    async def _round(self) -> OwnedClockRound:
        self._stale_retry = None
        report = await self._clock_service.refresh_round()
        now = self._clock.monotonic_ns()
        self._counters.rounds += 1
        self._counters.samples_accepted += report.installed
        self._counters.probes += report.attempted
        self._counters.probe_failures += report.failed
        self._counters.probes_rejected += report.rejected
        self._counters.stale_candidates += report.stale_candidates
        self._last_measure_ns = now
        if report.stop is OwnedRoundStop.OWNER_CHANGED:
            self._stale_retry = "round"
        if (
            report.stop is not OwnedRoundStop.OWNER_CHANGED
            and report.installed
            and report.estimate.usable_for_signing
        ):
            self._last_round_ns = now
            self._failures = 0
        else:
            if not report.installed:
                self._counters.rounds_without_sample += 1
            self._fail(now)
        return report

    async def _probe(self) -> None:
        self._stale_retry = None
        now = self._clock.monotonic_ns()
        self._counters.probes += 1
        try:
            result = await self._clock_service.refresh_once()
        except TimeSourceError:
            self._counters.probe_failures += 1
            self._fail(now)
        except SampleRejectedError:
            self._counters.probes_rejected += 1
            self._fail(now)
        else:
            if result is ClockRefreshResult.STALE:
                self._counters.stale_candidates += 1
                # This new outcome waits a full delay after the actual await.
                # Physical failures/rejections retain their original start anchor.
                now = self._clock.monotonic_ns()
                self._stale_retry = "probe"
                self._fail(now)
            elif result is ClockRefreshResult.INSTALLED:
                self._counters.samples_accepted += 1
                self._failures = 0
            else:
                raise TypeError("unknown owned clock refresh result")
        self._last_measure_ns = now

    def _fail(self, now: int) -> None:
        """Wait 5 s, then 10 s, 20 s ... up to 60 s before the next try."""
        self._failures += 1
        exponent = min(self._failures - 1, RETRY_MAX_EXPONENT)
        self._next_attempt_ns = now + min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)
