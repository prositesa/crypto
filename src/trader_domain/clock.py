"""The one clock module.

Code rule (Step 1b, GLOSSARY.md 0.5 "Time"): the host clock is read in exactly this module.
Every other module takes a ``Clock`` (dependency injection) and never calls ``datetime.now``,
``time.time`` or ``time.monotonic`` itself; ruff bans those calls everywhere else
(``flake8-tidy-imports.banned-api`` in pyproject.toml, ``TID251``).

Time is UTC only and timezone-aware. Stored timestamps are integer nanoseconds since the Unix
epoch (``ts_utc_ns``). A monotonic reading accompanies them where ordering matters (GL 0.5);
it has an arbitrary origin and is only comparable with other readings of the same clock.

Clock offset against exchange time (Phase 2, AR-P-02): the second half of this module estimates how
far the host clock is from the exchange clock (BX-DC-10, BX-TIME-01 to 04, GLOSSARY D-23). The
Windows Time service on the user's PC is not synchronised (BX-TIME-04), so a signed request made
with the raw host clock can be refused with ``-1021`` and an entry made on a skewed clock is
unsafe. The estimator is pure arithmetic over an injected ``Clock`` and an injected
``TimeSource``; it never reads the host clock itself and never sleeps.

Owner document: GLOSSARY.md 0.5 and ARCHITECTURE.md section 6 (``trader_domain``, L0);
    research/binance.md 4.1 and BX-CFG-03 for the offset estimator.
Filled in: Phase 1 (AR-P-01, Step 1b); the offset estimator in Phase 2 (AR-P-02).
"""

import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

NS_PER_US = 1_000
NS_PER_MS = 1_000_000
NS_PER_S = 1_000_000_000
SECONDS_PER_DAY = 86_400
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def utc_datetime_from_ns(ts_utc_ns: int) -> datetime:
    """Convert ``ts_utc_ns`` to an aware UTC datetime (microseconds, truncated)."""
    return _EPOCH + timedelta(microseconds=ts_utc_ns // NS_PER_US)


def ns_from_utc_datetime(moment: datetime) -> int:
    """Convert an aware datetime to ``ts_utc_ns``. A naive datetime is refused.

    Raises:
        ValueError: ``moment`` has no timezone.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("naive datetime refused: time is timezone-aware UTC")
    delta = moment - _EPOCH
    return (
        delta.days * SECONDS_PER_DAY + delta.seconds
    ) * NS_PER_S + delta.microseconds * NS_PER_US


class Clock(Protocol):
    """What the rest of the code base may know about time."""

    def now_utc_ns(self) -> int:
        """Nanoseconds since the Unix epoch, UTC."""
        ...

    def now_utc(self) -> datetime:
        """The same instant as an aware UTC datetime."""
        ...

    def monotonic_ns(self) -> int:
        """A monotonic reading in nanoseconds (arbitrary origin, never goes backwards)."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockBracketRead:
    """Three supplied native readings, not trusted source or publication authority.

    A manually constructed record can retain reversed order for a checker to
    refuse. The concrete SystemClock method refuses its own reversed bracket.
    """

    monotonic_before_ns: int
    host_utc_ns: int
    monotonic_after_ns: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int
            for value in (self.monotonic_before_ns, self.host_utc_ns, self.monotonic_after_ns)
        ):
            raise TypeError("clock bracket readings must be native integer nanoseconds")


class SystemClock:
    """The host clock. Constructed once by the composition root, never at import time."""

    def now_utc_ns(self) -> int:
        """Nanoseconds since the Unix epoch, UTC, from the host clock."""
        return time.time_ns()

    def now_utc(self) -> datetime:
        """The host clock as an aware UTC datetime."""
        return utc_datetime_from_ns(self.now_utc_ns())

    def monotonic_ns(self) -> int:
        """The host monotonic clock in nanoseconds."""
        return time.monotonic_ns()

    def boottime_ns(self) -> int:
        """Linux boot time including suspend, for persistent power diagnostics only."""
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    def read_bracket(self) -> ClockBracketRead:
        """Read native mono/UTC/mono directly, with no overridable method dispatch."""
        before = time.monotonic_ns()
        utc = time.time_ns()
        after = time.monotonic_ns()
        if any(type(value) is not int for value in (before, utc, after)):
            raise TypeError("native clock readings must be integer nanoseconds")
        if after < before:
            raise ValueError("native monotonic clock moved backwards within its bracket")
        return ClockBracketRead(
            monotonic_before_ns=before, host_utc_ns=utc, monotonic_after_ns=after
        )


class ManualClock:
    """Deterministic clock for tests and for ``SimExchange``: time moves only when told to."""

    def __init__(self, start_utc_ns: int, start_monotonic_ns: int = 0) -> None:
        """Create a clock showing ``start_utc_ns`` and the monotonic reading given."""
        self._utc_ns = start_utc_ns
        self._monotonic_ns = start_monotonic_ns

    def now_utc_ns(self) -> int:
        """The manually controlled UTC time in nanoseconds."""
        return self._utc_ns

    def now_utc(self) -> datetime:
        """The manually controlled UTC time as an aware datetime."""
        return utc_datetime_from_ns(self._utc_ns)

    def monotonic_ns(self) -> int:
        """The manually controlled monotonic reading."""
        return self._monotonic_ns

    def advance_ns(self, delta_ns: int) -> None:
        """Move both readings forward by ``delta_ns`` nanoseconds.

        Raises:
            ValueError: ``delta_ns`` is negative (monotonic readings never go backwards).
        """
        if delta_ns < 0:
            raise ValueError("a clock cannot be advanced by a negative amount")
        self._utc_ns += delta_ns
        self._monotonic_ns += delta_ns

    def step_utc_ns(self, delta_ns: int) -> None:
        """Jump the wall clock by ``delta_ns`` (either sign); the monotonic reading is untouched.

        This is what an operator fixing the Windows Time service, or a bad NTP step, does to a
        real host: ``now_utc_ns`` jumps, ``monotonic_ns`` does not. It exists so that tests and
        ``SimExchange`` (EXECUTION 11, fault "clock jump") can reproduce it deterministically.
        """
        self._utc_ns += delta_ns


# ---------------------------------------------------------------------------------------------
# Clock offset against exchange time (BX-DC-10, BX-TIME-01 to 04, GLOSSARY D-23)
# ---------------------------------------------------------------------------------------------

SERVER_TIME_RESOLUTION_NS: Final = NS_PER_MS
"""BX-TIME-03: ``serverTime`` of ``GET /fapi/v1/time`` is an integer number of milliseconds."""

PPM_DIVISOR: Final = 1_000_000
_HALF: Final = 2

DEFAULT_OFFSET_ALARM_MS: Final = 500
"""BX-CFG-03 ``time.offset_alarm_ms``: at or above it, new intents are blocked (NTC.CLOCK_SKEW).

The alarm is judged on the worst case the measurement allows: the estimator blocks when the offset
estimate, or the estimate plus its uncertainty, reaches the alarm
(``OffsetReason.OFFSET_UNRESOLVED``), because a measurement that cannot tell "below the alarm" from
"at or above it" must not read as "below" (review finding F1, DP-HC05).

BX-CFG-03 proposed 300 ms ("to be calibrated by evidence"); the default is 500 ms since 2026-10-10.
From the user's PC the shortest round trip to ``fapi`` is 291 ms, so one probe bounds the offset
only to about +/-146 ms. At the 300 ms alarm such a link reads OK only while the PC clock is within
about 150 ms of the exchange; the PC was 157 to 301 ms off when the default was changed (a bound of
[+11, +302] ms), so the state could not be OK. At 500 ms the link reads OK for any |offset| under
250 ms and DEGRADED (still usable) up to about 354 ms. The PC has since converged to about 50 ms,
so the choice between 300 and 500 can be revisited with current numbers. Signing is not affected:
the timestamp is offset-corrected, so it is never ahead of the exchange, and a raw PC clock inside
the allowed region is at most 500 ms ahead, against the 1000 ms the exchange tolerates
(BX-TIME-01)."""
DEFAULT_RESYNC_INTERVAL_S: Final = 300
"""BX-CFG-03 ``time.resync_interval_s``: a sample older than this is overdue for a new round."""
DEFAULT_SAMPLE_COUNT: Final = 8
"""Probes per round and samples kept. Engineering default: the depth of the RFC 5905 clock filter.
Proposed key ``time.sample_count``; no document states a number."""
DEFAULT_MAX_SAMPLE_AGE_S: Final = 900
"""Oldest sample that may still be used: three resync intervals. Proposed key
``time.max_sample_age_s``; no document states a number."""
DEFAULT_MAX_UNCERTAINTY_MS: Final = 1000
"""An estimate this uncertain cannot be used to sign: BX-TIME-01 refuses a timestamp 1000 ms ahead
of the exchange. Proposed key ``time.max_uncertainty_ms``."""
DEFAULT_DEGRADED_FRACTION: Final = 0.5
"""Share of the alarm (or of the uncertainty cap) at which the state turns DEGRADED. Proposed key
``time.degraded_fraction``; no document states a number."""
DEFAULT_DRIFT_BOUND_PPM: Final = 100
"""Assumed worst relative drift between the wall clock and the monotonic clock of this PC. The
estimator adds ``age * drift`` to the uncertainty and treats a larger disagreement as a clock step.
Proposed key ``time.drift_bound_ppm``; an engineering bound to be calibrated by evidence."""
WALL_CLOCK_ALLOWANCE_NS: Final = 20 * NS_PER_MS
"""Reading noise tolerated when comparing the wall clock with the monotonic clock: above the 15.6 ms
tick of the oldest Windows system clock. Engineering bound, not a document id."""
MAX_SAMPLE_COUNT: Final = 64
MAX_CONSECUTIVE_FAILURES: Final = 3
"""A round stops after this many probe failures in a row, so a dead network is not hammered."""


class ClockOffsetState(StrEnum):
    """What the rest of the program may do with the clock (BX-CFG-03; NTC.CLOCK_SKEW)."""

    OK = "OK"
    DEGRADED = "DEGRADED"  # usable, but near a limit or overdue for a new round: warn
    NO_TRADE = "NO_TRADE"  # new intents blocked (NTC.CLOCK_SKEW); reads and exits continue


class OffsetReason(StrEnum):
    """Why the state is not OK, or why a probe was refused."""

    NO_SAMPLE = "NO_SAMPLE"  # no probe has succeeded yet
    INVALIDATED = "INVALIDATED"  # ``invalidate()``: sleep, resume or clock step noticed elsewhere
    SAMPLES_STALE = "SAMPLES_STALE"  # every sample is older than ``max_sample_age_s``
    CLOCK_STEPPED = "CLOCK_STEPPED"  # wall clock and monotonic clock disagree since the sample
    OFFSET_ALARM = "OFFSET_ALARM"  # |offset| >= ``offset_alarm_ms``
    OFFSET_UNRESOLVED = "OFFSET_UNRESOLVED"  # |offset| < alarm <= |offset| + uncertainty
    UNCERTAINTY_TOO_LARGE = "UNCERTAINTY_TOO_LARGE"  # >= ``max_uncertainty_ms``
    OFFSET_NEAR_ALARM = "OFFSET_NEAR_ALARM"
    UNCERTAINTY_ELEVATED = "UNCERTAINTY_ELEVATED"
    RESYNC_OVERDUE = "RESYNC_OVERDUE"  # newest usable sample is older than ``resync_interval_s``
    SERVER_TIME_INVALID = "SERVER_TIME_INVALID"  # probe answer is not a positive integer
    RTT_NEGATIVE = "RTT_NEGATIVE"  # the monotonic clock went backwards during a probe


_NO_TRADE_REASONS: Final = frozenset(
    {
        OffsetReason.NO_SAMPLE,
        OffsetReason.INVALIDATED,
        OffsetReason.SAMPLES_STALE,
        OffsetReason.CLOCK_STEPPED,
        OffsetReason.OFFSET_ALARM,
        OffsetReason.OFFSET_UNRESOLVED,
        OffsetReason.UNCERTAINTY_TOO_LARGE,
    }
)


class TimeSourceError(Exception):
    """The exchange time could not be read (network, rate limit, unusable answer).

    ``abort_round`` is set by a source that must not be asked again now (HTTP 429 or 418, BX-RL-03).
    """

    def __init__(self, message: str, *, abort_round: bool = False) -> None:
        """Create the error; ``message`` must not contain a secret or a response body."""
        super().__init__(message)
        self.abort_round = abort_round


class SampleRejectedError(ValueError):
    """A probe answered, but the answer cannot become a sample. ``reason`` says why."""

    def __init__(self, reason: OffsetReason, message: str) -> None:
        """Create the error with its reason code."""
        super().__init__(message)
        self.reason = reason


class ClockOffsetUnavailableError(RuntimeError):
    """There is no usable offset: fail closed instead of signing with an unknown clock."""


class TimeSource(Protocol):
    """Reads the exchange clock once (``GET /fapi/v1/time``, BX-TIME-03), synchronously."""

    def server_time_ms(self) -> int:
        """Exchange time in milliseconds since the Unix epoch."""
        ...


class AsyncTimeSource(Protocol):
    """The asynchronous form of ``TimeSource``; ``ExchangeAdapter.server_time_ms`` fits it."""

    async def server_time_ms(self) -> int:
        """Exchange time in milliseconds since the Unix epoch."""
        ...


class ClockOffsetPolicy(BaseModel):
    """Thresholds of the estimator. Every number is a configuration key (class H, AI reach NEVER).

    ``offset_alarm_ms`` and ``resync_interval_s`` are the documented keys ``time.offset_alarm_ms``
    and ``time.resync_interval_s`` (BX-CFG-03). The others are proposed keys in the same
    ``time.`` namespace (``time.sample_count``, ``time.max_sample_age_s``,
    ``time.max_uncertainty_ms``, ``time.degraded_fraction``, ``time.drift_bound_ppm``); they are
    not yet in the configuration registry, so the caller passes them in.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    sample_count: int = Field(default=DEFAULT_SAMPLE_COUNT, gt=0, le=MAX_SAMPLE_COUNT)
    offset_alarm_ms: int = Field(default=DEFAULT_OFFSET_ALARM_MS, gt=0)
    resync_interval_s: int = Field(default=DEFAULT_RESYNC_INTERVAL_S, gt=0)
    max_sample_age_s: int = Field(default=DEFAULT_MAX_SAMPLE_AGE_S, gt=0)
    max_uncertainty_ms: int = Field(default=DEFAULT_MAX_UNCERTAINTY_MS, gt=0)
    degraded_fraction: float = Field(
        default=DEFAULT_DEGRADED_FRACTION, gt=0, lt=1, allow_inf_nan=False
    )
    drift_bound_ppm: int = Field(default=DEFAULT_DRIFT_BOUND_PPM, ge=0)

    @model_validator(mode="after")
    def _age_covers_resync(self) -> "ClockOffsetPolicy":
        if self.max_sample_age_s < self.resync_interval_s:
            raise ValueError("max_sample_age_s must not be below resync_interval_s")
        return self


@dataclass(frozen=True, slots=True)
class OffsetSample:
    """One probe: how far the exchange clock was ahead of the host clock, and how sure we are.

    ``offset_ns`` is exchange time minus host UTC at the middle of the round trip. The exchange
    read its clock somewhere inside the round trip, so the error is at most ``rtt_ns / 2`` plus
    the millisecond resolution of the answer: that is ``uncertainty_ns``. The anchor pair ties the
    sample to both host clocks at the moment the answer arrived; a later disagreement between the
    two clocks means the wall clock was stepped and the sample no longer applies.

    The round trip is whatever the source took between the two host readings. A source that opens
    a connection for every probe (a plain ``HttpTransport.send`` never reuses one, AR-D-06) has
    DNS, TCP and TLS set-up inside it, before the exchange reads its clock: the midpoint then lies
    BEFORE the exchange's reading, the offset is biased toward "exchange ahead" by half the set-up
    time, and ``uncertainty_ns`` is correspondingly large. The Binance adapter avoids that for its
    clock rounds: a throw-away warm-up opens one kept connection (an ``HttpSession``) and the
    samples are taken on it; a probe that has to open a new connection anyway (the old one
    dropped) is simply a wider sample. In every case the bound stays true, whatever the source
    did between the two readings; the bias is why the alarm is judged on ``|offset| +
    uncertainty`` (see ``ClockOffsetEstimator.estimate``).
    """

    offset_ns: int
    rtt_ns: int
    uncertainty_ns: int
    anchor_utc_ns: int
    anchor_mono_ns: int
    server_time_ms: int

    def __post_init__(self) -> None:
        """Refuse a sample that no honest probe could have produced."""
        numbers = (
            self.offset_ns,
            self.rtt_ns,
            self.uncertainty_ns,
            self.anchor_utc_ns,
            self.anchor_mono_ns,
            self.server_time_ms,
        )
        if any(type(number) is not int for number in numbers):
            raise ValueError("every field of an OffsetSample is an int")
        if self.rtt_ns < 0 or self.uncertainty_ns < 0 or self.anchor_mono_ns < 0:
            raise ValueError("rtt, uncertainty and the monotonic anchor are never negative")
        if self.server_time_ms <= 0:
            raise ValueError("server time is a positive number of milliseconds")


@dataclass(frozen=True, slots=True)
class OffsetEstimate:
    """The estimator's answer at one instant. ``offset_ns`` is None when no sample is usable."""

    state: ClockOffsetState
    reasons: tuple[OffsetReason, ...]
    offset_ns: int | None
    uncertainty_ns: int | None
    rtt_ns: int | None
    sample_age_ns: int | None
    samples_usable: int
    samples_held: int

    @property
    def max_abs_offset_ns(self) -> int | None:
        """The largest ``|true offset|`` the measurement allows: ``|offset| + uncertainty``.

        None when no sample is usable. This is the figure the alarm is judged on.
        """
        if self.offset_ns is None or self.uncertainty_ns is None:
            return None
        return abs(self.offset_ns) + self.uncertainty_ns

    @property
    def usable_for_signing(self) -> bool:
        """True when a corrected timestamp can be produced (an alarm alone does not stop reads)."""
        return (
            self.offset_ns is not None
            and self.uncertainty_ns is not None
            and OffsetReason.UNCERTAINTY_TOO_LARGE not in self.reasons
        )


@dataclass(frozen=True, slots=True)
class OffsetObservation:
    """One supplied host reading and the exact sample selected for its estimate.

    This is arithmetic evidence, not source authentication or entry permission.
    In particular, signing usability can coexist with a NO_TRADE offset alarm.
    """

    host_utc_ns: int
    monotonic_ns: int
    selected_sample: OffsetSample | None
    estimate: OffsetEstimate


def _detached_offset_sample(sample: OffsetSample) -> OffsetSample:
    if type(sample) is not OffsetSample:
        raise ValueError("an exact OffsetSample is required")
    return OffsetSample(
        offset_ns=sample.offset_ns,
        rtt_ns=sample.rtt_ns,
        uncertainty_ns=sample.uncertainty_ns,
        anchor_utc_ns=sample.anchor_utc_ns,
        anchor_mono_ns=sample.anchor_mono_ns,
        server_time_ms=sample.server_time_ms,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockOffsetSnapshot:
    """Detached estimator originals for pure projection of supplied host readings.

    Export has the estimator's SINGLE OWNER contract. A composition owner must
    couple actual producer changes to its publication; this object alone proves
    neither cross-thread consistency nor a governing source generation.
    """

    policy: ClockOffsetPolicy
    samples: tuple[OffsetSample, ...]
    invalidated: bool

    def __post_init__(self) -> None:
        """Revalidate and detach originals, including nested frozen objects."""
        if type(self.policy) is not ClockOffsetPolicy:
            raise ValueError("an exact ClockOffsetPolicy is required")
        raw = self.policy.model_dump(mode="python", warnings="error")
        if set(self.policy.__dict__) != set(raw):
            raise ValueError("clock policy has unknown original fields")
        policy = ClockOffsetPolicy.model_validate(raw, strict=True)
        if type(self.samples) is not tuple or len(self.samples) > policy.sample_count:
            raise ValueError("samples must be a tuple within the original policy bound")
        if type(self.invalidated) is not bool:
            raise ValueError("invalidated state must be an explicit boolean")
        if self.invalidated and self.samples:
            raise ValueError("invalidated state must be explicit and have no samples")
        samples = tuple(_detached_offset_sample(sample) for sample in self.samples)
        object.__setattr__(self, "policy", policy)
        object.__setattr__(self, "samples", samples)

    def project(self, *, host_utc_ns: int, monotonic_ns: int) -> OffsetObservation:
        """Use CURRENT host UTC plus selected offset semantics, without a clock read.

        A backwards monotonic reading retains the original CLOCK_STEPPED result.
        No anchored-monotonic substitute or implicit host-time fallback is used.
        """
        if type(host_utc_ns) is not int or type(monotonic_ns) is not int:
            raise ValueError("host readings must be integer nanoseconds")
        observed = _project_offset(
            self.policy, self.samples, host_utc_ns, monotonic_ns, invalidated=self.invalidated
        )
        selected = observed.selected_sample
        return OffsetObservation(
            host_utc_ns,
            monotonic_ns,
            None if selected is None else _detached_offset_sample(selected),
            observed.estimate,
        )

    def project_bracket(
        self, *, host_utc_ns: int, monotonic_before_ns: int, monotonic_after_ns: int
    ) -> "OffsetBracketObservation":
        """Project one supplied UTC observation over its whole monotonic bracket.

        This proves arithmetic over detached originals, not that a producer took
        trusted readings or that an entry may be published. Existing point and
        estimator read semantics are unchanged; this method reads no clock.
        """
        return _project_offset_bracket(self, host_utc_ns, monotonic_before_ns, monotonic_after_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class OffsetBracketObservation:
    """Required arithmetic evidence for one supplied closed monotonic bracket.

    Sample intervals are integer half-open pairs aligned with ``snapshot.samples``;
    None means empty. Proof flags grant no source or entry authority. In particular,
    no selected sample supplies no positive selection/state-reasons witness, and
    stable state/reasons do not mean constant sample age or uncertainty.
    """

    snapshot: ClockOffsetSnapshot
    before: OffsetObservation
    after: OffsetObservation
    sample_usable_intervals_ns: tuple[tuple[int, int] | None, ...]
    selected_sample_index: int | None
    selection_stable: bool
    usable_membership_stable: bool
    state_reasons_stable: bool
    uncertainty_bounds_ns: tuple[int, int] | None


def _bracket_snapshot(original: ClockOffsetSnapshot) -> ClockOffsetSnapshot:
    """Own complete original fields before validation can fill policy defaults."""
    if type(original) is not ClockOffsetSnapshot:
        raise ValueError("an exact ClockOffsetSnapshot is required")
    try:
        policy = original.policy
        samples = original.samples
        invalidated = original.invalidated
    except AttributeError as exc:
        raise ValueError("clock snapshot original fields are incomplete") from exc
    if type(policy) is not ClockOffsetPolicy:
        raise ValueError("an exact ClockOffsetPolicy is required")
    raw = dict(policy.__dict__)
    if (
        any(type(key) is not str for key in raw)
        or set(raw) != set(ClockOffsetPolicy.model_fields)
        or policy.__pydantic_extra__ is not None
        or policy.__pydantic_private__ is not None
    ):
        raise ValueError("clock policy requires exactly its complete declared original fields")
    for name, value in raw.items():
        expected = float if name == "degraded_fraction" else int
        if type(value) is not expected:
            raise ValueError("clock policy original scalar types must be exact")
    copied_policy = ClockOffsetPolicy.model_validate(raw, strict=True)
    try:
        return ClockOffsetSnapshot(policy=copied_policy, samples=samples, invalidated=invalidated)
    except AttributeError as exc:
        raise ValueError("clock sample original fields are incomplete") from exc


def _offset_ceil_div(numerator: int, denominator: int) -> int:
    """Integer ceiling, including the negative divisor used when drift exceeds Q."""
    return -((-numerator) // denominator)


def _sample_usable_interval(
    policy: ClockOffsetPolicy, sample: OffsetSample, host_utc_ns: int
) -> tuple[int, int] | None:
    """Solve the CURRENT age/skew predicates exactly at one fixed observed UTC."""
    drift = policy.drift_bound_ppm
    delta = host_utc_ns - sample.anchor_utc_ns
    lower = max(
        0,
        _offset_ceil_div(PPM_DIVISOR * (delta - WALL_CLOCK_ALLOWANCE_NS), PPM_DIVISOR + drift),
    )
    upper = policy.max_sample_age_s * NS_PER_S
    other = PPM_DIVISOR * (delta + WALL_CLOCK_ALLOWANCE_NS)
    if drift < PPM_DIVISOR:
        upper = min(upper, other // (PPM_DIVISOR - drift))
    elif drift == PPM_DIVISOR:
        if other < 0:
            return None
    else:
        lower = max(lower, _offset_ceil_div(other, PPM_DIVISOR - drift))
    if lower > upper:
        return None
    return sample.anchor_mono_ns + lower, sample.anchor_mono_ns + upper + 1


def _interval_covers(interval: tuple[int, int] | None, first: int, last: int) -> bool:
    return interval is not None and interval[0] <= first and last < interval[1]


def _interval_disjoint(interval: tuple[int, int] | None, first: int, last: int) -> bool:
    return interval is None or interval[1] <= first or interval[0] > last


def _bracket_selected_index(
    samples: tuple[OffsetSample, ...],
    intervals: tuple[tuple[int, int] | None, ...],
    first: int,
    last: int,
) -> int | None:
    """Prove selection throughout, including competitors absent at both endpoints."""
    ranks = tuple(
        (sample.rtt_ns, -sample.anchor_mono_ns, index) for index, sample in enumerate(samples)
    )
    selected = min(
        (
            index
            for index, interval in enumerate(intervals)
            if _interval_covers(interval, first, first)
        ),
        key=lambda index: ranks[index],
        default=None,
    )
    if selected is None or not _interval_covers(intervals[selected], first, last):
        return None
    best_rank = ranks[selected]
    if any(
        rank < best_rank and not _interval_disjoint(interval, first, last)
        for rank, interval in zip(ranks, intervals, strict=True)
    ):
        return None
    return selected


def _project_offset_bracket(
    original: ClockOffsetSnapshot, host_utc_ns: int, first: int, last: int
) -> OffsetBracketObservation:
    if any(type(reading) is not int for reading in (host_utc_ns, first, last)):
        raise ValueError("host readings must be exact integer nanoseconds")
    if last < first:
        raise ValueError("the monotonic bracket must be ordered")
    snapshot = _bracket_snapshot(original)
    before = snapshot.project(host_utc_ns=host_utc_ns, monotonic_ns=first)
    after = snapshot.project(host_utc_ns=host_utc_ns, monotonic_ns=last)
    intervals = tuple(
        _sample_usable_interval(snapshot.policy, sample, host_utc_ns) for sample in snapshot.samples
    )
    selected = _bracket_selected_index(snapshot.samples, intervals, first, last)
    bounds = None
    if selected is not None:
        chosen = snapshot.samples[selected]
        if before.selected_sample != chosen or after.selected_sample != chosen:
            raise ValueError("point selection disagrees with the bracket proof")
        minimum = before.estimate.uncertainty_ns
        maximum = after.estimate.uncertainty_ns
        if minimum is None or maximum is None:
            raise ValueError("a selected sample must retain its uncertainty")
        bounds = minimum, maximum
    return OffsetBracketObservation(
        snapshot=snapshot,
        before=before,
        after=after,
        sample_usable_intervals_ns=intervals,
        selected_sample_index=selected,
        selection_stable=selected is not None,
        usable_membership_stable=all(
            _interval_covers(interval, first, last) or _interval_disjoint(interval, first, last)
            for interval in intervals
        ),
        state_reasons_stable=(
            selected is not None
            and before.estimate.state is after.estimate.state
            and before.estimate.reasons == after.estimate.reasons
        ),
        uncertainty_bounds_ns=bounds,
    )


def _offset_allowance_ns(policy: ClockOffsetPolicy, elapsed_ns: int) -> int:
    return WALL_CLOCK_ALLOWANCE_NS + elapsed_ns * policy.drift_bound_ppm // PPM_DIVISOR


def _sample_cause(
    policy: ClockOffsetPolicy, sample: OffsetSample, mono_now: int, utc_now: int
) -> OffsetReason | None:
    age_ns = mono_now - sample.anchor_mono_ns
    if age_ns < 0:
        return OffsetReason.CLOCK_STEPPED
    if age_ns > policy.max_sample_age_s * NS_PER_S:
        return OffsetReason.SAMPLES_STALE
    skew_ns = (utc_now - sample.anchor_utc_ns) - age_ns
    if abs(skew_ns) > _offset_allowance_ns(policy, age_ns):
        return OffsetReason.CLOCK_STEPPED
    return None


def _estimate_without_sample(
    samples: tuple[OffsetSample, ...], causes: set[OffsetReason], *, invalidated: bool
) -> OffsetEstimate:
    if samples:
        reasons = tuple(sorted(causes, key=list(OffsetReason).index))
    elif invalidated:
        reasons = (OffsetReason.INVALIDATED,)
    else:
        reasons = (OffsetReason.NO_SAMPLE,)
    return OffsetEstimate(
        state=ClockOffsetState.NO_TRADE,
        reasons=reasons,
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=len(samples),
    )


def _estimate_from(
    policy: ClockOffsetPolicy, best: OffsetSample, usable: int, mono_now: int, held: int
) -> OffsetEstimate:
    age_ns = mono_now - best.anchor_mono_ns
    uncertainty_ns = best.uncertainty_ns + age_ns * policy.drift_bound_ppm // PPM_DIVISOR
    alarm_ns = policy.offset_alarm_ms * NS_PER_MS
    cap_ns = policy.max_uncertainty_ms * NS_PER_MS
    reasons: list[OffsetReason] = []
    if abs(best.offset_ns) >= alarm_ns:
        reasons.append(OffsetReason.OFFSET_ALARM)
    elif abs(best.offset_ns) + uncertainty_ns >= alarm_ns:
        # The true offset lies in offset +/- uncertainty: it may be at or above the alarm, and
        # the measurement cannot exclude it. Fail closed (review finding F1).
        reasons.append(OffsetReason.OFFSET_UNRESOLVED)
    elif abs(best.offset_ns) >= int(alarm_ns * policy.degraded_fraction):
        reasons.append(OffsetReason.OFFSET_NEAR_ALARM)
    if uncertainty_ns >= cap_ns:
        reasons.append(OffsetReason.UNCERTAINTY_TOO_LARGE)
    elif uncertainty_ns >= int(cap_ns * policy.degraded_fraction):
        reasons.append(OffsetReason.UNCERTAINTY_ELEVATED)
    if age_ns >= policy.resync_interval_s * NS_PER_S:
        reasons.append(OffsetReason.RESYNC_OVERDUE)
    if any(reason in _NO_TRADE_REASONS for reason in reasons):
        state = ClockOffsetState.NO_TRADE
    elif reasons:
        state = ClockOffsetState.DEGRADED
    else:
        state = ClockOffsetState.OK
    return OffsetEstimate(
        state=state,
        reasons=tuple(reasons),
        offset_ns=best.offset_ns,
        uncertainty_ns=uncertainty_ns,
        rtt_ns=best.rtt_ns,
        sample_age_ns=age_ns,
        samples_usable=usable,
        samples_held=held,
    )


def _project_offset(
    policy: ClockOffsetPolicy,
    samples: tuple[OffsetSample, ...],
    utc_now: int,
    mono_now: int,
    *,
    invalidated: bool,
) -> OffsetObservation:
    usable: list[OffsetSample] = []
    causes: set[OffsetReason] = set()
    for sample in samples:
        cause = _sample_cause(policy, sample, mono_now, utc_now)
        if cause is None:
            usable.append(sample)
        else:
            causes.add(cause)
    if not usable:
        estimate = _estimate_without_sample(samples, causes, invalidated=invalidated)
        selected = None
    else:
        best = min(usable, key=lambda sample: (sample.rtt_ns, -sample.anchor_mono_ns))
        estimate = _estimate_from(policy, best, len(usable), mono_now, len(samples))
        selected = best
    return OffsetObservation(utc_now, mono_now, selected, estimate)


@dataclass(frozen=True, slots=True)
class RoundReport:
    """What one measuring round did. ``attempted`` is at most ``sample_count``."""

    attempted: int
    accepted: int
    failed: int
    rejected: int
    estimate: OffsetEstimate


@dataclass(frozen=True, slots=True)
class _ProbeStart:
    mono_ns: int
    utc_ns: int


class _RoundCounts:
    """Counters of one measuring round (private helper of ``ClockOffsetEstimator``)."""

    def __init__(self) -> None:
        self.attempted = 0
        self.accepted = 0
        self.failed = 0
        self.rejected = 0
        self.stopped = False
        self._consecutive_failures = 0

    def note_success(self) -> None:
        self.accepted += 1
        self._consecutive_failures = 0

    def note_failure(self, *, abort: bool) -> None:
        self.failed += 1
        self._consecutive_failures += 1
        if abort or self._consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            self.stopped = True

    def report(self, estimate: OffsetEstimate) -> RoundReport:
        return RoundReport(
            attempted=self.attempted,
            accepted=self.accepted,
            failed=self.failed,
            rejected=self.rejected,
            estimate=estimate,
        )


class ClockOffsetEstimator:
    """Minimum-RTT clock offset estimator over an injected ``Clock`` and ``TimeSource``.

    Of the last ``sample_count`` probes the one with the smallest round trip is used (ties: the
    newest), because the smallest round trip bounds the error the most (a probe that opens a
    connection has the set-up time inside its round trip: see ``OffsetSample``). Its
    uncertainty is ``(rtt + 1 ms) / 2`` when taken, plus ``age * drift_bound_ppm`` as it ages. A
    sample is dropped when it is older than ``max_sample_age_s`` or when the wall clock and the
    monotonic clock have disagreed by more than the drift allowance since it was taken (a clock
    step, or a sleep that the monotonic clock did not count).

    The state is a pure function of the held samples and the two host clocks (see ``estimate``).
    Not thread safe: one owner, normally the asyncio loop of ``core``.
    """

    def __init__(self, clock: Clock, policy: ClockOffsetPolicy | None = None) -> None:
        """Create an estimator with no samples: its state is NO_TRADE until a probe succeeds."""
        self._clock = clock
        self._policy = policy if policy is not None else ClockOffsetPolicy()
        self._samples: deque[OffsetSample] = deque(maxlen=self._policy.sample_count)
        self._invalidated = False

    @property
    def policy(self) -> ClockOffsetPolicy:
        """The thresholds in force."""
        return self._policy

    @property
    def samples(self) -> tuple[OffsetSample, ...]:
        """The held samples, oldest first (a copy)."""
        return tuple(self._samples)

    def snapshot(self) -> ClockOffsetSnapshot:
        """Export detached originals under the existing single-owner discipline.

        This performs no clock read and grants no publication/entry authority.
        Later record/invalidate calls cannot change the exported snapshot.
        """
        return ClockOffsetSnapshot(
            policy=self._policy, samples=tuple(self._samples), invalidated=self._invalidated
        )

    # -- measuring ---------------------------------------------------------------------------

    def probe_once(self, source: TimeSource) -> OffsetSample:
        """Measure one candidate without installing it or changing held samples.

        Existing source/rejection errors propagate. This operation does not
        isolate unrelated callers that mutate a shared estimator.
        """
        start = self._probe_start()
        server_time_ms = source.server_time_ms()
        return self._probe_finish(start, server_time_ms)

    async def probe_once_async(self, source: AsyncTimeSource) -> OffsetSample:
        """Await one candidate without installation, including on cancellation."""
        start = self._probe_start()
        server_time_ms = await source.server_time_ms()
        return self._probe_finish(start, server_time_ms)

    def record(self, sample: OffsetSample) -> None:
        """Hold a sample that was measured elsewhere (for example by the adapter itself)."""
        self._samples.append(sample)
        self._invalidated = False

    def invalidate(self) -> None:
        """Forget every sample: call after a sleep or resume, or when a clock step is known.

        The state is NO_TRADE (INVALIDATED) until a new probe succeeds (BX-DC-10: measure "after
        every sleep/resume").
        """
        self._samples.clear()
        self._invalidated = True

    def measure_once(self, source: TimeSource) -> OffsetSample:
        """Probe ``source`` once and hold the sample.

        Raises:
            TimeSourceError: the source could not answer (propagated).
            SampleRejectedError: the answer cannot become a sample; nothing is held.
        """
        start = self._probe_start()
        server_time_ms = source.server_time_ms()
        sample = self._probe_finish(start, server_time_ms)
        self.record(sample)
        return sample

    async def measure_once_async(self, source: AsyncTimeSource) -> OffsetSample:
        """The asynchronous form of ``measure_once``."""
        start = self._probe_start()
        server_time_ms = await source.server_time_ms()
        sample = self._probe_finish(start, server_time_ms)
        self.record(sample)
        return sample

    def measure_round(self, source: TimeSource) -> RoundReport:
        """Probe ``sample_count`` times (fewer if the source keeps failing) and report."""
        counts = _RoundCounts()
        while counts.attempted < self._policy.sample_count and not counts.stopped:
            counts.attempted += 1
            try:
                self.measure_once(source)
            except TimeSourceError as error:
                counts.note_failure(abort=error.abort_round)
            except SampleRejectedError:
                counts.rejected += 1
            else:
                counts.note_success()
        return counts.report(self.estimate())

    async def measure_round_async(self, source: AsyncTimeSource) -> RoundReport:
        """The asynchronous form of ``measure_round``."""
        counts = _RoundCounts()
        while counts.attempted < self._policy.sample_count and not counts.stopped:
            counts.attempted += 1
            try:
                await self.measure_once_async(source)
            except TimeSourceError as error:
                counts.note_failure(abort=error.abort_round)
            except SampleRejectedError:
                counts.rejected += 1
            else:
                counts.note_success()
        return counts.report(self.estimate())

    def _probe_start(self) -> _ProbeStart:
        return _ProbeStart(mono_ns=self._clock.monotonic_ns(), utc_ns=self._clock.now_utc_ns())

    def _probe_finish(self, start: _ProbeStart, server_time_ms: int) -> OffsetSample:
        utc_ns = self._clock.now_utc_ns()
        mono_ns = self._clock.monotonic_ns()
        if type(server_time_ms) is not int or server_time_ms <= 0:
            raise SampleRejectedError(
                OffsetReason.SERVER_TIME_INVALID, "exchange time is not a positive integer"
            )
        rtt_ns = mono_ns - start.mono_ns
        if rtt_ns < 0:
            raise SampleRejectedError(
                OffsetReason.RTT_NEGATIVE, "the monotonic clock went backwards during a probe"
            )
        wall_ns = utc_ns - start.utc_ns
        if abs(wall_ns - rtt_ns) > self._allowance_ns(rtt_ns):
            raise SampleRejectedError(
                OffsetReason.CLOCK_STEPPED, "the wall clock stepped during a probe"
            )
        midpoint_utc_ns = utc_ns - rtt_ns // _HALF
        exchange_ns = server_time_ms * NS_PER_MS + SERVER_TIME_RESOLUTION_NS // _HALF
        return OffsetSample(
            offset_ns=exchange_ns - midpoint_utc_ns,
            rtt_ns=rtt_ns,
            uncertainty_ns=(rtt_ns + SERVER_TIME_RESOLUTION_NS + 1) // _HALF,
            anchor_utc_ns=utc_ns,
            anchor_mono_ns=mono_ns,
            server_time_ms=server_time_ms,
        )

    def _allowance_ns(self, elapsed_ns: int) -> int:
        return _offset_allowance_ns(self._policy, elapsed_ns)

    # -- answering ---------------------------------------------------------------------------

    def estimate(self) -> OffsetEstimate:
        """The offset, its uncertainty and the state, evaluated now.

        NO_TRADE when: no usable sample (never measured, invalidated, all stale, or the wall clock
        stepped since); ``|offset| >= offset_alarm_ms`` (equality blocks: GLOSSARY clears the
        condition only when the offset is below the alarm); ``|offset| + uncertainty >=
        offset_alarm_ms`` (OFFSET_UNRESOLVED: the true offset lies somewhere in offset +/-
        uncertainty, so an estimate that cannot exclude the alarm does not count as below it); or
        the uncertainty has grown to ``max_uncertainty_ms``. Otherwise DEGRADED when ``|offset|``
        or the uncertainty reaches ``degraded_fraction`` of those limits, or the newest sample is
        older than ``resync_interval_s``. Otherwise OK.

        Guarantee (property-tested): whenever the true offset is at or above the alarm in
        magnitude, the state is NO_TRADE, however lopsided the latency of the probes was. Signing
        is not stopped by an alarm.
        """
        mono_now = self._clock.monotonic_ns()
        utc_now = self._clock.now_utc_ns()
        return _project_offset(
            self._policy, tuple(self._samples), utc_now, mono_now, invalidated=self._invalidated
        ).estimate

    def corrected_utc_ns(self) -> int:
        """Host UTC plus the estimated offset: the best estimate of exchange time now.

        Raises:
            ClockOffsetUnavailableError: no usable sample, or the uncertainty is at its cap.
        """
        estimate = self.estimate()
        if not estimate.usable_for_signing or estimate.offset_ns is None:
            raise ClockOffsetUnavailableError(
                "no usable clock offset: " + ", ".join(reason.value for reason in estimate.reasons)
            )
        return self._clock.now_utc_ns() + estimate.offset_ns

    def signing_timestamp_ms(self) -> int:
        """The ``timestamp`` for a signed request, in milliseconds.

        Corrected time minus the uncertainty, so the timestamp is never ahead of the exchange
        (BX-TIME-01 refuses one 1000 ms ahead) at a cost of at most the uncertainty out of the
        ``recvWindow`` (5000 ms, BX-CFG-02). An alarm does not stop signing: the correction
        absorbs the offset.

        Raises:
            ClockOffsetUnavailableError: no usable sample, or the uncertainty is at its cap.
        """
        estimate = self.estimate()
        if (
            not estimate.usable_for_signing
            or estimate.offset_ns is None
            or estimate.uncertainty_ns is None
        ):
            raise ClockOffsetUnavailableError(
                "no usable clock offset: " + ", ".join(reason.value for reason in estimate.reasons)
            )
        moment_ns = self._clock.now_utc_ns() + estimate.offset_ns - estimate.uncertainty_ns
        return moment_ns // NS_PER_MS


# ---------------------------------------------------------------------------------------------
# Fake exchange clock for tests and SimExchange
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FakeProbe:
    """One scripted probe of ``FakeTimeSource``. Times are nanoseconds of ``ManualClock`` time."""

    uplink_ns: int = 0
    downlink_ns: int = 0
    fail: bool = False  # raise ``TimeSourceError`` after the uplink
    abort_round: bool = False  # the raised error asks the round to stop
    server_jump_ns: int = 0  # the exchange clock jumps by this much before it answers
    reported_ms: int | None = None  # answer this instead of the real exchange time


class FakeTimeSource:
    """A scripted exchange clock driven by a ``ManualClock`` (no host clock, no sleeping).

    The exchange clock is perfect and independent of the host wall clock: it moves with the
    monotonic reading of the clock, so ``ManualClock.step_utc_ns`` changes the true offset exactly
    as a stepped Windows clock would. Each call plays the next ``FakeProbe`` (the last one repeats
    when the script runs out): the uplink time passes, the exchange reads its clock, the downlink
    time passes. ``true_offset_ns`` is the exact answer an estimator should approach.
    """

    def __init__(
        self,
        clock: ManualClock,
        *,
        true_offset_ns: int,
        probes: Sequence[FakeProbe] = (FakeProbe(),),
    ) -> None:
        """Start the exchange clock ``true_offset_ns`` ahead of the host wall clock."""
        if not probes:
            raise ValueError("a FakeTimeSource needs at least one probe")
        self._clock = clock
        self._probes = tuple(probes)
        self._origin_mono_ns = clock.monotonic_ns()
        self._origin_server_ns = clock.now_utc_ns() + true_offset_ns
        self.calls = 0

    @property
    def server_now_ns(self) -> int:
        """The exact exchange time now, in nanoseconds since the Unix epoch."""
        return self._origin_server_ns + (self._clock.monotonic_ns() - self._origin_mono_ns)

    @property
    def true_offset_ns(self) -> int:
        """Exchange time minus host wall-clock time, exactly, now."""
        return self.server_now_ns - self._clock.now_utc_ns()

    def host_sleeps(self, duration_ns: int) -> None:
        """The PC sleeps: the wall clock and the exchange move on, the monotonic clock does not.

        On Windows the monotonic reading may not count sleep, so a resume looks like a wall-clock
        step to the estimator; the true offset is unchanged.
        """
        self._clock.step_utc_ns(duration_ns)
        self._origin_server_ns += duration_ns

    def server_time_ms(self) -> int:
        """Play the next scripted probe and return the exchange time in milliseconds."""
        probe = self._probes[min(self.calls, len(self._probes) - 1)]
        self.calls += 1
        self._clock.advance_ns(probe.uplink_ns)
        self._origin_server_ns += probe.server_jump_ns
        if probe.fail:
            raise TimeSourceError("scripted failure", abort_round=probe.abort_round)
        answer_ms = self.server_now_ns // NS_PER_MS
        self._clock.advance_ns(probe.downlink_ns)
        return answer_ms if probe.reported_ms is None else probe.reported_ms


class FakeAsyncTimeSource:
    """``FakeTimeSource`` seen through the ``AsyncTimeSource`` protocol."""

    def __init__(self, inner: FakeTimeSource) -> None:
        """Wrap a scripted source."""
        self._inner = inner

    async def server_time_ms(self) -> int:
        """Play the next scripted probe (it never really waits)."""
        return self._inner.server_time_ms()
