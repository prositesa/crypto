"""Write-path and stream-lag latency measurement: the pure kernel (L0).

"How long does one fresh-connection read of the exchange clock take, and how late do the public
stream frames reach this process?" This module holds the arithmetic and the records of that
measurement and nothing else. It is pure: no I/O, no clock read, no asyncio, no configuration and
no default interval. Every moment arrives as an argument, so the shell that will own the probe can
call it with its own ``Clock`` and a test can drive it step by step.

Owner document: master-prompt.md M§55 (abnormal latency means NO TRADE) and M§73 (no invented
    data); the Phase 12/13 design, task BT17 "Paper feeds and latency measurement" and its latency
    table 4.4 (L_see, L_order); research/binance.md BX-TIME-03 (GET /fapi/v1/time, weight 1).
Filled in: Phase 13 (BT17, slice a: the measurement kernel only).

What is here:

* ``FreshProbeSample``: one timed GET of the exchange server time on a NEW connection. A sample
  marked as made on a reused (kept-alive) connection is refused at construction: such a round trip
  has no TCP and TLS handshake in it, so it is not the write-path figure this measurement is for.
* ``probe_due``, ``next_probe_due_mono_ns``, ``probes_per_window`` and
  ``probe_weight_per_window``: the schedule and the request-weight accounting of the probe, at
  ``PROBE_WEIGHT`` (1) per probe. The interval is an explicit positive-int argument.
* ``stream_lag_ns``: the lag of one stream frame on the exchange clock, exact integer nanoseconds,
  or None (UNKNOWN) when the clock estimate is not usable.
* ``LatencyAccumulator``: bounded per-component samples of one half-open exchange-clock window
  ``[start_ms, end_ms)`` with counters for what was refused, unknown, outside or dropped.
* ``ComponentSummary`` and ``summarize``: n, min, p50, p90, p99, max by nearest rank in exact
  integers, independent of the order the samples arrived in.
* ``WeeklyLatencyMeasurement``: the record of one week, with ``measurement_ref`` = the canonical
  SHA-256 of its canonical form.

Runtime integration still required (BT17 is NOT complete with this module):

* The split of the round trip into connect_ms, tls_ms and ttfb_ms is UNMEASURED. The transport
  seam reports one elapsed figure per request; the hook that would time the TCP connect, the TLS
  handshake and the first byte separately is blocked on a change to the shared transport, which
  this slice does not own. Only the exact whole round trip is recorded here.
* The closing SIMPLIFY-P12-P13 amendment requires measuring the original RestRttWindow on the
  router first. Reuse it if it includes DNS/TCP/TLS setup and add only the measured SafeBox hop.
  This kernel authorizes no probe service, transport flag or configuration key. Its scheduling
  functions have no default interval and remain unused unless the measurement proves a gap.
* Consume the existing LagMonitor and OP4 original-coordinate aggTrade events with WatchControl
  pins. Do not create another lag monitor, subscription owner or public stream.

Engineering bounds in this module carry the words "Engineering bound, no document id" in their
docstring.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS, OffsetEstimate

PROBE_WEIGHT: Final = 1
"""BX-TIME-03: the request weight of one GET /fapi/v1/time, the probe's only request."""

HTTP_OK: Final = 200
MIN_HTTP_STATUS: Final = 100
MAX_HTTP_STATUS: Final = 599
PERCENT_FULL: Final = 100
P50: Final = 50
P90: Final = 90
P99: Final = 99

MS_PER_WEEK: Final = 7 * 86_400 * 1_000
"""The span of a ``WeeklyLatencyMeasurement`` window: seven days of exchange-clock milliseconds."""

MEASUREMENT_SCHEMA: Final = "latency_measurement.v1"
"""The name of the canonical form ``measurement_ref`` is the digest of."""


class StreamKind(StrEnum):
    """The public streams whose lag is measured (BT17): closed set."""

    BOOK_TICKER = "book_ticker"
    AGG_TRADE = "agg_trade"
    MARK_PRICE = "mark_price"


class LatencyComponent(StrEnum):
    """What one distribution of a measurement describes: closed set, in canonical order."""

    FRESH_ROUND_TRIP = "fresh_round_trip"
    LAG_BOOK_TICKER = "lag_book_ticker"
    LAG_AGG_TRADE = "lag_agg_trade"
    LAG_MARK_PRICE = "lag_mark_price"


LAG_COMPONENT_OF: Final[Mapping[StreamKind, LatencyComponent]] = MappingProxyType(
    {
        StreamKind.BOOK_TICKER: LatencyComponent.LAG_BOOK_TICKER,
        StreamKind.AGG_TRADE: LatencyComponent.LAG_AGG_TRADE,
        StreamKind.MARK_PRICE: LatencyComponent.LAG_MARK_PRICE,
    }
)


class SampleOutcome(StrEnum):
    """What the accumulator did with one offered observation: closed set."""

    KEPT = "kept"
    REFUSED = "refused"
    UNKNOWN = "unknown"
    OUTSIDE = "outside"
    DROPPED = "dropped"


def _is_int(value: object) -> bool:
    """True for an exact ``int``; a ``bool`` is not an int here."""
    return type(value) is int


def _require_ints(what: str, *values: object) -> None:
    if not all(_is_int(value) for value in values):
        raise ValueError(f"{what}: every number is an int (a bool is refused)")


def _require_positive(what: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{what} must be a positive int")


# ---------------------------------------------------------------------------------------------
# The fresh-connection probe: one sample, the schedule and the weight
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class FreshProbeSample:
    """One timed GET of the exchange server time on a NEW connection.

    ``start_mono_ns`` is the monotonic reading before the connection is opened and
    ``end_mono_ns`` the reading when the whole response is available; ``round_trip_ns`` is exactly
    their difference (stated, then checked, so a caller cannot record a figure that the readings
    do not support). ``server_time_ms`` is the exchange clock of a 200 response and None for any
    other status. ``connection_reused`` says whether the request went over a connection that had
    carried an earlier request.

    Raises:
        ValueError: a number is not an exact int (a bool included), ``connection_reused`` is not a
            bool or is True, a reading is negative, the end is before the start, the round trip
            is not ``end - start``, the status is outside 100 to 599, a 200 has no positive
            server time, or another status carries a server time.
    """

    start_mono_ns: int
    end_mono_ns: int
    round_trip_ns: int
    http_status: int
    server_time_ms: int | None
    connection_reused: bool

    def __post_init__(self) -> None:
        """Refuse a sample that is not a consistent fresh-connection measurement."""
        _require_ints(
            "probe sample",
            self.start_mono_ns,
            self.end_mono_ns,
            self.round_trip_ns,
            self.http_status,
        )
        if type(self.connection_reused) is not bool:
            raise ValueError("probe sample: connection_reused is a bool")
        if self.connection_reused:
            raise ValueError("probe sample refused: made on a reused (kept-alive) connection")
        if self.start_mono_ns < 0 or self.end_mono_ns < self.start_mono_ns:
            raise ValueError("probe sample: readings are not negative and the end is not earlier")
        if self.round_trip_ns < 0 or self.round_trip_ns != self.end_mono_ns - self.start_mono_ns:
            raise ValueError("probe sample: round_trip_ns is exactly end - start, never negative")
        if not MIN_HTTP_STATUS <= self.http_status <= MAX_HTTP_STATUS:
            raise ValueError("probe sample: HTTP status outside 100 to 599")
        if self.http_status == HTTP_OK:
            _require_positive("probe sample: server_time_ms of a 200", self.server_time_ms)
        elif self.server_time_ms is not None:
            raise ValueError("probe sample: only a 200 carries a server time")


def probe_due(last_start_mono_ns: int | None, now_mono_ns: int, interval_ns: int) -> bool:
    """True when the next probe may start at ``now_mono_ns``.

    The first probe (``last_start_mono_ns`` None) is due at once; afterwards a probe is due when
    at least ``interval_ns`` has passed since the START of the last one.

    Raises:
        ValueError: a number is not an exact int, ``interval_ns`` is not positive, a reading is
            negative, or ``now_mono_ns`` is before the last start (a monotonic clock never goes
            backwards; such a reading is refused, never read as "due" or "not due").
    """
    _require_positive("interval_ns", interval_ns)
    _require_ints("probe schedule", now_mono_ns)
    if now_mono_ns < 0:
        raise ValueError("probe schedule: a monotonic reading is not negative")
    if last_start_mono_ns is None:
        return True
    _require_ints("probe schedule", last_start_mono_ns)
    if last_start_mono_ns < 0:
        raise ValueError("probe schedule: a monotonic reading is not negative")
    if now_mono_ns < last_start_mono_ns:
        raise ValueError("probe schedule: the monotonic reading went backwards")
    return now_mono_ns - last_start_mono_ns >= interval_ns


def next_probe_due_mono_ns(last_start_mono_ns: int, interval_ns: int) -> int:
    """The earliest monotonic reading at which ``probe_due`` is True after a probe started.

    Raises:
        ValueError: a number is not an exact int, the interval is not positive or the reading is
            negative.
    """
    _require_positive("interval_ns", interval_ns)
    _require_ints("probe schedule", last_start_mono_ns)
    if last_start_mono_ns < 0:
        raise ValueError("probe schedule: a monotonic reading is not negative")
    return last_start_mono_ns + interval_ns


def probes_per_window(window_ns: int, interval_ns: int) -> int:
    """The most probes that can START inside any half-open window of ``window_ns``.

    Starts are at least ``interval_ns`` apart, so a window of length W holds at most
    ``ceil(W / interval)`` of them (integer arithmetic): 12 per hour and 2016 per week at 300 s.

    Raises:
        ValueError: an argument is not a positive exact int.
    """
    _require_positive("window_ns", window_ns)
    _require_positive("interval_ns", interval_ns)
    return -(-window_ns // interval_ns)


def probe_weight_per_window(window_ns: int, interval_ns: int) -> int:
    """The most request weight the probe spends in a window: ``PROBE_WEIGHT`` per probe.

    Raises:
        ValueError: an argument is not a positive exact int.
    """
    return probes_per_window(window_ns, interval_ns) * PROBE_WEIGHT


# ---------------------------------------------------------------------------------------------
# Stream lag
# ---------------------------------------------------------------------------------------------


def stream_lag_ns(received_utc_ns: int, estimate: OffsetEstimate, event_ms: int) -> int | None:
    """Nanoseconds from a frame's exchange event time ``E`` to its receipt, on the exchange clock.

    ``estimate.offset_ns`` is the exchange clock minus the host clock, so the host reading at
    receipt plus the offset is the exchange time of receipt and the lag is that minus ``E``:
    ``received_utc_ns + offset_ns - event_ms * NS_PER_MS``. This is the exact-integer form of
    ``market_quality.corrected_lag_ms`` (the same value in nanoseconds). It can be negative by up
    to the estimate's uncertainty; that is kept, never clamped. The plan's latency table (PLAN
    4.4) writes L_see as ``rt - E - clock offset`` with the offset taken as host minus exchange; the
    real ``OffsetEstimate.offset_ns`` is exchange minus host, as in ``corrected_lag_ms``, so here it
    is added: the same quantity with the opposite sign convention.

    Returns None (the caller counts UNKNOWN) unless ``estimate.usable_for_signing`` and its
    ``offset_ns`` is not None: without a usable offset the host clock alone proves nothing.

    Raises:
        ValueError: ``received_utc_ns`` or ``event_ms`` is not an exact int, or is not positive;
            ``estimate`` is not exactly an ``OffsetEstimate`` (a subclass or a look-alike is
            refused, never read).
    """
    _require_positive("received_utc_ns", received_utc_ns)
    _require_positive("event_ms", event_ms)
    if type(estimate) is not OffsetEstimate:
        raise ValueError("stream_lag_ns takes an OffsetEstimate")
    offset_ns = estimate.offset_ns
    if not estimate.usable_for_signing or offset_ns is None:
        return None
    return received_utc_ns + offset_ns - event_ms * NS_PER_MS


# ---------------------------------------------------------------------------------------------
# Summaries (nearest rank, exact integers)
# ---------------------------------------------------------------------------------------------


def nearest_rank_ns(sorted_values: tuple[int, ...], percent: int) -> int | None:
    """The nearest-rank percentile of ascending ``sorted_values``, or None when empty.

    The rank is ``ceil(percent * n / 100)`` in integer arithmetic, the rule of
    ``market_quality.nearest_rank_percentile``; the result is always one of the values.

    Raises:
        ValueError: ``percent`` is not an int from 1 to 100.
    """
    if not _is_int(percent) or not 0 < percent <= PERCENT_FULL:
        raise ValueError("percent must be an int from 1 to 100")
    if not sorted_values:
        return None
    return sorted_values[-(-percent * len(sorted_values) // PERCENT_FULL) - 1]


@dataclass(frozen=True, slots=True, kw_only=True)
class ComponentSummary:
    """One component's distribution over a window, in integer nanoseconds.

    ``n`` counts the kept samples; ``refused`` invalid observations (a probe status other than
    200, a frame with an impossible time or an estimate that is not an ``OffsetEstimate``);
    ``outside`` valid observations whose exchange time is not in the window; ``unknown`` in-window
    frames received without a usable clock offset; ``dropped`` valid in-window samples that arrived
    after the bound was reached. With ``dropped`` above zero the percentiles describe only the
    first ``n`` samples offered.

    Raises:
        ValueError: a count is not a non-negative exact int, the statistics are not all None for
            ``n == 0`` or not ascending exact ints otherwise.
    """

    component: LatencyComponent
    n: int
    min_ns: int | None
    p50_ns: int | None
    p90_ns: int | None
    p99_ns: int | None
    max_ns: int | None
    refused: int
    unknown: int
    outside: int
    dropped: int

    def __post_init__(self) -> None:
        """Refuse a summary whose numbers cannot come from ``summarize``."""
        if type(self.component) is not LatencyComponent:
            raise ValueError("summary: component is a LatencyComponent")
        counts = (self.n, self.refused, self.unknown, self.outside, self.dropped)
        _require_ints("summary counts", *counts)
        if min(counts) < 0:
            raise ValueError("summary: a count is not negative")
        stats = (self.min_ns, self.p50_ns, self.p90_ns, self.p99_ns, self.max_ns)
        if self.n == 0:
            if any(value is not None for value in stats):
                raise ValueError("summary: an empty component has no statistics")
            return
        _require_ints("summary statistics", *stats)
        numbers = [value for value in stats if value is not None]
        if numbers != sorted(numbers):
            raise ValueError("summary: min, p50, p90, p99 and max are ascending")

    def view(self) -> dict[str, object]:
        """The canonical-JSON-ready form of this summary (integers, None and text only)."""
        return {
            "component": self.component.value,
            "n": self.n,
            "min_ns": self.min_ns,
            "p50_ns": self.p50_ns,
            "p90_ns": self.p90_ns,
            "p99_ns": self.p99_ns,
            "max_ns": self.max_ns,
            "refused": self.refused,
            "unknown": self.unknown,
            "outside": self.outside,
            "dropped": self.dropped,
        }


def summarize(
    component: LatencyComponent,
    values_ns: Iterable[int],
    *,
    refused: int = 0,
    unknown: int = 0,
    outside: int = 0,
    dropped: int = 0,
) -> ComponentSummary:
    """The summary of ``values_ns`` (any order): n, min, p50, p90, p99, max by nearest rank.

    Raises:
        ValueError: a value is not an exact int, or a count is refused by ``ComponentSummary``.
    """
    values = tuple(values_ns)
    _require_ints("summary values", *values)
    ordered = tuple(sorted(values))
    return ComponentSummary(
        component=component,
        n=len(ordered),
        min_ns=ordered[0] if ordered else None,
        p50_ns=nearest_rank_ns(ordered, P50),
        p90_ns=nearest_rank_ns(ordered, P90),
        p99_ns=nearest_rank_ns(ordered, P99),
        max_ns=ordered[-1] if ordered else None,
        refused=refused,
        unknown=unknown,
        outside=outside,
        dropped=dropped,
    )


# ---------------------------------------------------------------------------------------------
# The bounded accumulator of one window
# ---------------------------------------------------------------------------------------------


class _Bucket:
    """The kept samples and the counters of one component."""

    __slots__ = ("dropped", "outside", "refused", "unknown", "values")

    def __init__(self) -> None:
        self.values: list[int] = []
        self.refused = 0
        self.unknown = 0
        self.outside = 0
        self.dropped = 0


class LatencyAccumulator:
    """Samples of every component inside one half-open exchange-clock window, bounded in size.

    The window is ``[window_start_ms, window_end_ms)`` in exchange milliseconds: an observation
    belongs to it by its exchange time (the server time of a probe, the event time ``E`` of a
    frame), so ``window_start_ms`` is inside and ``window_end_ms`` is the first instant of the next
    window. Each component keeps at most ``max_samples`` values; a later valid in-window sample is
    dropped and counted, never silently lost and never displacing a kept one. Every offered
    observation ends in exactly one counter, decided in this order: a malformed observation is
    REFUSED; a valid one whose exchange time is not in the window is OUTSIDE (a frame's ``E`` is
    known without the clock offset, so a frame of another window is never this window's UNKNOWN);
    an in-window frame without a usable offset is UNKNOWN; the rest is KEPT, or DROPPED at the
    bound. Not thread safe.

    Raises:
        ValueError: a bound is not a positive exact int or the window is empty or reversed.
    """

    def __init__(self, *, window_start_ms: int, window_end_ms: int, max_samples: int) -> None:
        """Create an empty accumulator for one window."""
        _require_positive("window_start_ms", window_start_ms)
        _require_positive("window_end_ms", window_end_ms)
        _require_positive("max_samples", max_samples)
        if window_end_ms <= window_start_ms:
            raise ValueError("the window end is after its start")
        self._start_ms = window_start_ms
        self._end_ms = window_end_ms
        self._max_samples = max_samples
        self._buckets = {component: _Bucket() for component in LatencyComponent}

    @property
    def window_start_ms(self) -> int:
        """The first exchange millisecond of the window (inside)."""
        return self._start_ms

    @property
    def window_end_ms(self) -> int:
        """The first exchange millisecond after the window (outside)."""
        return self._end_ms

    @property
    def max_samples(self) -> int:
        """The most samples one component keeps."""
        return self._max_samples

    def _in_window(self, exchange_ms: int) -> bool:
        return self._start_ms <= exchange_ms < self._end_ms

    def _keep(self, bucket: _Bucket, exchange_ms: int, value_ns: int | None) -> SampleOutcome:
        """Count one valid observation: OUTSIDE, then UNKNOWN (no value), then KEPT or DROPPED."""
        if not self._in_window(exchange_ms):
            bucket.outside += 1
            return SampleOutcome.OUTSIDE
        if value_ns is None:
            bucket.unknown += 1
            return SampleOutcome.UNKNOWN
        if len(bucket.values) >= self._max_samples:
            bucket.dropped += 1
            return SampleOutcome.DROPPED
        bucket.values.append(value_ns)
        return SampleOutcome.KEPT

    def add_probe(self, sample: FreshProbeSample) -> SampleOutcome:
        """Offer one probe sample; only a 200 inside the window is kept.

        Raises:
            ValueError: ``sample`` is not a ``FreshProbeSample``.
        """
        if type(sample) is not FreshProbeSample:
            raise ValueError("add_probe takes a FreshProbeSample")
        bucket = self._buckets[LatencyComponent.FRESH_ROUND_TRIP]
        if sample.http_status != HTTP_OK or sample.server_time_ms is None:
            bucket.refused += 1
            return SampleOutcome.REFUSED
        return self._keep(bucket, sample.server_time_ms, sample.round_trip_ns)

    def add_stream_frame(
        self,
        kind: StreamKind,
        *,
        received_utc_ns: int,
        estimate: OffsetEstimate,
        event_ms: int,
    ) -> SampleOutcome:
        """Offer one stream frame; its lag is kept when ``E`` is inside and the offset is usable.

        A frame whose times are not positive exact ints, or whose ``estimate`` is not exactly an
        ``OffsetEstimate``, is REFUSED and counted. Window membership by ``E`` is decided next,
        BEFORE the offset: a frame of another window is OUTSIDE whether its offset is usable or
        not. Only an in-window frame received without a usable clock offset is UNKNOWN.

        Raises:
            ValueError: ``kind`` is not a ``StreamKind``.
        """
        if type(kind) is not StreamKind:
            raise ValueError("add_stream_frame takes a StreamKind")
        bucket = self._buckets[LAG_COMPONENT_OF[kind]]
        try:
            lag_ns = stream_lag_ns(received_utc_ns, estimate, event_ms)
        except ValueError:
            bucket.refused += 1
            return SampleOutcome.REFUSED
        return self._keep(bucket, event_ms, lag_ns)

    def summary(self, component: LatencyComponent) -> ComponentSummary:
        """The summary of one component as it stands now."""
        bucket = self._buckets[component]
        return summarize(
            component,
            bucket.values,
            refused=bucket.refused,
            unknown=bucket.unknown,
            outside=bucket.outside,
            dropped=bucket.dropped,
        )

    def summaries(self) -> tuple[ComponentSummary, ...]:
        """Every component's summary, in the order of ``LatencyComponent``."""
        return tuple(self.summary(component) for component in LatencyComponent)


# ---------------------------------------------------------------------------------------------
# The weekly record
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class WeeklyLatencyMeasurement:
    """The measured distributions of one week: DATA, not a latency model and not a permission.

    The window is the half-open exchange-clock week ``[window_start_ms, window_start_ms +
    MS_PER_WEEK)``; ``probe_interval_ns`` is the interval the probe ran at; ``components`` holds
    exactly one summary per ``LatencyComponent``, in that enum's order. ``measurement_ref`` names
    the record by content: two records with the same numbers have the same reference.

    The counters of each summary belong to THIS week: an observation is judged by its exchange
    time (a probe's server time, a frame's event time ``E``) before anything else but its own
    validity, so a frame of another week is in ``outside``, never in this week's ``unknown``, even
    when it arrived without a usable clock offset; ``unknown`` counts only frames of this week. A
    malformed observation stays in ``refused`` wherever its time lies.

    Raises:
        ValueError: the window is not exactly one week, the interval is not a positive exact
            int, or ``components`` is not one ``ComponentSummary`` per component in order.
    """

    window_start_ms: int
    window_end_ms: int
    probe_interval_ns: int
    components: tuple[ComponentSummary, ...]

    def __post_init__(self) -> None:
        """Refuse a record that is not one complete week of every component."""
        _require_positive("window_start_ms", self.window_start_ms)
        _require_positive("window_end_ms", self.window_end_ms)
        _require_positive("probe_interval_ns", self.probe_interval_ns)
        if self.window_end_ms - self.window_start_ms != MS_PER_WEEK:
            raise ValueError("a weekly measurement covers exactly one week")
        if type(self.components) is not tuple or any(
            type(summary) is not ComponentSummary for summary in self.components
        ):
            raise ValueError("components is a tuple of ComponentSummary")
        if tuple(summary.component for summary in self.components) != tuple(LatencyComponent):
            raise ValueError("components holds every LatencyComponent once, in order")

    @property
    def max_probe_weight(self) -> int:
        """The most request weight the probe can have spent in this week."""
        return probe_weight_per_window(MS_PER_WEEK * NS_PER_MS, self.probe_interval_ns)

    def canonical_form(self) -> dict[str, object]:
        """The canonical-JSON-ready form ``measurement_ref`` is the digest of."""
        return {
            "schema": MEASUREMENT_SCHEMA,
            "window_start_ms": self.window_start_ms,
            "window_end_ms": self.window_end_ms,
            "probe_interval_ns": self.probe_interval_ns,
            "components": [summary.view() for summary in self.components],
        }

    @property
    def measurement_ref(self) -> str:
        """The lower-case hex SHA-256 of the canonical bytes of ``canonical_form()``."""
        return canonical_sha256(self.canonical_form())


def weekly_measurement(
    accumulator: LatencyAccumulator, *, probe_interval_ns: int
) -> WeeklyLatencyMeasurement:
    """The weekly record of what ``accumulator`` holds now.

    Raises:
        ValueError: the accumulator's window is not exactly one week or the interval is refused.
    """
    return WeeklyLatencyMeasurement(
        window_start_ms=accumulator.window_start_ms,
        window_end_ms=accumulator.window_end_ms,
        probe_interval_ns=probe_interval_ns,
        components=accumulator.summaries(),
    )
