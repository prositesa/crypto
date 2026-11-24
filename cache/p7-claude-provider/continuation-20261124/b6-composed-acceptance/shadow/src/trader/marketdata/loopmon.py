"""The two lag monitors: how late the events are, and how late the event loop itself runs.

"Is the data late because the network is slow, or because our own process is?" Two numbers answer
it. ``LagMonitor`` measures the EVENT lag: the host time at receipt, corrected by the clock offset
to the exchange, minus the event time ``E`` of the frame (rules MD-05 and MD-06, decision D13). It
knows its own uncertainty, which on the user's link is about +/-147 ms, the width of the REST round
trip, so it never claims more than that. ``LoopLagMonitor`` measures the LOOP lag: a ticker task
asks the waiter to wake it every 100 ms and records how much later than that it actually ran (rule
MD-08). A blocked loop (a ping flood, a huge parse, a debugger) looks like a dead network from the
inside, and this monitor is what tells the two apart.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q06: latency, the p95 of the lag); the Phase 3
    design of 2026-10-10 (decisions D4 and D13, rules MD-05 to MD-08, task T10 and the chunk A
    review finding that a ping flood stalls the loop).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The statistics themselves are pure and live in ``trader_domain.market_quality`` (``LatencyTracker``,
``SampleWindow``, ``evaluate_latency``, ``evaluate_loop_lag``); this module is the shell that feeds
them. All time comes from the injected ``Clock`` and ``Waiter``: nothing here sleeps, and the loop
ends when its stop event is set or when the task is cancelled (``CancelledError`` is never caught).
"""

import asyncio
from typing import Final

from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
from trader_domain.market_ports import Waiter
from trader_domain.market_quality import (
    LagStats,
    LatencyTracker,
    QualityPolicy,
    SampleWindow,
    WindowStats,
    corrected_lag_ms,
    uncertainty_ms_of,
)

LOOP_TICK_NS: Final = 100 * NS_PER_MS
"""Phase 3 rule MD-08: the loop ticker asks to be woken every 100 ms (timers are quantised to about
15.6 ms on Windows, so a tick below 100 ms would only measure the quantisation)."""


class LagMonitor:
    """The event lag of the stream: percentiles of a window and an offset-free baseline.

    ``set_estimate`` is called with every new clock offset estimate (``ClockOffsetEstimator
    .estimate()``); an estimate that is not usable, or None, makes the absolute lag unknown:
    ``lag_ms`` returns None and ``uncertainty_ms`` is None, and
    ``trader_domain.market_quality.evaluate_latency`` then answers UNKNOWN, never PASS (D13).
    ``observe`` records one sample; it is the only place a sample is added. Not thread safe: one
    owner, the asyncio loop of the hub.
    """

    def __init__(self, policy: QualityPolicy) -> None:
        """Create a monitor with the window and the baseline of ``policy`` and no clock estimate."""
        self._tracker = LatencyTracker(
            policy.lag_window_s * NS_PER_S, policy.lag_baseline_s * NS_PER_S
        )
        self._offset_ns: int | None = None
        self._uncertainty_ms: float | None = None
        self.unmeasured = 0

    @property
    def usable(self) -> bool:
        """True while a clock estimate allows the absolute lag to be computed."""
        return self._offset_ns is not None

    @property
    def uncertainty_ms(self) -> float | None:
        """The uncertainty of the clock estimate in ms, or None when it is not usable."""
        return self._uncertainty_ms

    @property
    def rejected(self) -> int:
        """Samples refused because the lag was not a finite number."""
        return self._tracker.rejected

    def set_estimate(self, estimate: OffsetEstimate | None) -> None:
        """Take the newest clock estimate; None or an unusable one clears the offset."""
        uncertainty = None if estimate is None else uncertainty_ms_of(estimate)
        if estimate is None or estimate.offset_ns is None or uncertainty is None:
            self._offset_ns = None
            self._uncertainty_ms = None
            return
        self._offset_ns = estimate.offset_ns
        self._uncertainty_ms = uncertainty

    def lag_ms(self, received_utc_ns: int, event_ms: int) -> float | None:
        """Milliseconds from ``event_ms`` (exchange time) to the receipt; None without a clock."""
        if self._offset_ns is None:
            return None
        return corrected_lag_ms(received_utc_ns, self._offset_ns, event_ms)

    def observe(self, received_mono_ns: int, received_utc_ns: int, event_ms: int) -> float | None:
        """Record the lag of one received element and return it (None: no usable clock estimate).

        A sample taken without a usable estimate is not recorded, only counted in ``unmeasured``.
        """
        lag = self.lag_ms(received_utc_ns, event_ms)
        if lag is None:
            self.unmeasured += 1
            return None
        self._tracker.add(received_mono_ns, lag)
        return lag

    def stats(self, now_mono_ns: int) -> LagStats:
        """The lag percentiles of the window ending at ``now_mono_ns`` and the baseline excess."""
        return self._tracker.stats(now_mono_ns)


class LoopLagMonitor:
    """Measures how late the event loop runs a task that asks to wake every ``period_ns``.

    ``run`` is meant to be a task of the hub's task group. It waits on the ``Waiter`` for the next
    tick, reads the ``Clock`` when it wakes, and records the difference in milliseconds (never
    negative). After a tick the next one is due ``period_ns`` after the moment it actually woke, so
    a stall of 2 s is ONE sample of about 2000 ms and not a ramp of catch-up samples. ``stats``
    gives the count and the p50, p95 and p99 of the window (MD-08 judges the p99). Not thread safe.
    """

    def __init__(
        self, clock: Clock, waiter: Waiter, *, window_ns: int, period_ns: int = LOOP_TICK_NS
    ) -> None:
        """Create a monitor; ``window_ns`` is the span of the percentiles."""
        if type(period_ns) is not int or period_ns <= 0:
            raise ValueError("period_ns must be a positive int")
        self._clock = clock
        self._waiter = waiter
        self._period_ns = period_ns
        self._window = SampleWindow(window_ns)
        self._ticks = 0
        self._running = False

    @property
    def period_ns(self) -> int:
        """The wake-up period."""
        return self._period_ns

    @property
    def ticks(self) -> int:
        """How many wake-ups were measured."""
        return self._ticks

    @property
    def running(self) -> bool:
        """True while ``run`` is active."""
        return self._running

    def record(self, expected_mono_ns: int, woke_mono_ns: int) -> float:
        """Record one wake-up and return its delay in milliseconds (zero if it was early)."""
        delay_ms = max(0, woke_mono_ns - expected_mono_ns) / NS_PER_MS
        self._window.add(woke_mono_ns, delay_ms)
        self._ticks += 1
        return delay_ms

    def stats(self, now_mono_ns: int | None = None) -> WindowStats:
        """Count and percentiles (ms) of the delays in the window ending now."""
        moment = self._clock.monotonic_ns() if now_mono_ns is None else now_mono_ns
        return self._window.stats(moment)

    async def run(self, stop: asyncio.Event) -> None:
        """Tick until ``stop`` is set (noticed within one period) or the task is cancelled.

        Raises:
            RuntimeError: the monitor is already running (one ticker per monitor).
        """
        if self._running:
            raise RuntimeError("the loop lag monitor is already running")
        self._running = True
        try:
            expected = self._clock.monotonic_ns() + self._period_ns
            while not stop.is_set():
                await self._waiter.wait_until(expected)
                woke = self._clock.monotonic_ns()
                self.record(expected, woke)
                expected = woke + self._period_ns
        finally:
            self._running = False
