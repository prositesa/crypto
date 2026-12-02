"""L0 read/refresh ports for an owned clock, not source or ENTRY authority.

The Phase 4 additive producer maps real core publication results to these small
inspection values. Observations retain detached arithmetic sample data, never a
core repository object or import token. Current runtime consumers remain
separately migrated prerequisites.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from trader_domain.clock import (
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetEstimate,
    OffsetObservation,
    OffsetReason,
    OffsetSample,
)
from trader_domain.venues import VenueId


class ClockRefreshResult(StrEnum):
    """Whether a measured candidate actually won its whole-root publication."""

    INSTALLED = "INSTALLED"
    STALE = "STALE"


class OwnedRoundStop(StrEnum):
    """Actual reason a round ended; no stale candidate receives install credit."""

    COMPLETE = "COMPLETE"
    SOURCE_ABORT = "SOURCE_ABORT"
    FAILURE_LIMIT = "FAILURE_LIMIT"
    OWNER_CHANGED = "OWNER_CHANGED"


def _copy_estimate(original: OffsetEstimate) -> OffsetEstimate:
    if type(original) is not OffsetEstimate:
        raise TypeError("an exact OffsetEstimate is required")
    try:
        state, reasons = original.state, original.reasons
        optional = (
            original.offset_ns,
            original.uncertainty_ns,
            original.rtt_ns,
            original.sample_age_ns,
        )
        usable, held = original.samples_usable, original.samples_held
    except AttributeError as exc:
        raise ValueError("original offset estimate fields must be complete") from exc
    if type(state) is not ClockOffsetState or type(reasons) is not tuple:
        raise TypeError("offset state and ordered reasons must retain their native types")
    if any(type(reason) is not OffsetReason for reason in reasons):
        raise TypeError("offset reasons must be native OffsetReason values")
    if any(value is not None and type(value) is not int for value in optional):
        raise TypeError("offset estimate scalars require native integers or None")
    if any(value is not None and value < 0 for value in optional[1:]):
        raise ValueError("uncertainty, round trip and age cannot be negative")
    if type(usable) is not int or type(held) is not int or usable < 0 or held < 0:
        raise ValueError("offset estimate counts must be native nonnegative integers")
    return OffsetEstimate(state, tuple(reason for reason in reasons), *optional, usable, held)


@dataclass(frozen=True, slots=True)
class OwnedClockRound:
    """Historical counts and a detached projection, never a publication lease."""

    attempted: int
    installed: int
    stale_candidates: int
    failed: int
    rejected: int
    stop: OwnedRoundStop
    estimate: OffsetEstimate

    def __post_init__(self) -> None:
        counts = (self.attempted, self.installed, self.stale_candidates, self.failed, self.rejected)
        if any(type(count) is not int or count < 0 for count in counts):
            raise ValueError("round counts must be native nonnegative integers")
        if self.attempted != self.installed + self.stale_candidates + self.failed + self.rejected:
            raise ValueError("round attempts must partition into their actual outcomes")
        if type(self.stop) is not OwnedRoundStop:
            raise TypeError("round stop must be a native OwnedRoundStop")
        object.__setattr__(self, "estimate", _copy_estimate(self.estimate))


@dataclass(frozen=True, slots=True)
class OwnedExchangeObservation:
    """One actual source and detached point projection, not ENTRY authority.

    The host readings retain their actual sequential observation; they are not
    simultaneous. A missing selected sample stays missing, including its
    original estimate/reasons. No current clock read or fallback occurs here.
    """

    source: VenueId
    point: OffsetObservation

    def __post_init__(self) -> None:
        if type(self.source) is not VenueId:
            raise TypeError("observation source must be an exact VenueId")
        point = self.point
        if type(point) is not OffsetObservation:
            raise TypeError("an exact OffsetObservation is required")
        if type(point.host_utc_ns) is not int or type(point.monotonic_ns) is not int:
            raise TypeError("observation host readings must be native integer nanoseconds")
        sample = point.selected_sample
        if sample is not None:
            if type(sample) is not OffsetSample:
                raise TypeError("observation sample must be an exact OffsetSample or None")
            sample = OffsetSample(
                sample.offset_ns,
                sample.rtt_ns,
                sample.uncertainty_ns,
                sample.anchor_utc_ns,
                sample.anchor_mono_ns,
                sample.server_time_ms,
            )
        object.__setattr__(
            self,
            "point",
            OffsetObservation(
                point.host_utc_ns, point.monotonic_ns, sample, _copy_estimate(point.estimate)
            ),
        )


class OwnedExchangeTime(Protocol):
    """Read-only clock source; signing usability is distinct from ENTRY health."""

    def estimate(self) -> OffsetEstimate:
        """Project captured owned history at the current injected host readings."""
        ...

    def corrected_utc_ns(self) -> int:
        """Read later host UTC plus offset, or raise when correction is unavailable."""
        ...

    def signing_timestamp_ms(self) -> int:
        """Read later UTC plus offset minus uncertainty, then floor to milliseconds."""
        ...


@runtime_checkable
class ObservedExchangeTime(OwnedExchangeTime, Protocol):
    """Additive read port; existing corrected/signing consumers need not adopt it."""

    def observe(self) -> OwnedExchangeObservation:
        """Project one captured owned history at the actual mono-then-UTC readings."""
        ...


class OwnedClockService(Protocol):
    """Required producer/read facade; no core types or mutable estimator alias."""

    @property
    def source(self) -> VenueId:
        """The fixed source configured by actual composition."""
        ...

    @property
    def policy(self) -> ClockOffsetPolicy:
        """A detached original policy, not a configuration mutation path."""
        ...

    @property
    def exchange_time(self) -> OwnedExchangeTime:
        """The read-only corrected/signing facade."""
        ...

    @property
    def clock_refused(self) -> Callable[[], None]:
        """The stable actual handler installed on this owner's read clients."""
        ...

    def estimate(self) -> OffsetEstimate:
        """Project owned captured history without a request."""
        ...

    def invalidate(self) -> None:
        """Publish authoritative invalidation without waiting a measurement lease."""
        ...

    async def refresh_once(self) -> ClockRefreshResult:
        """Use the fixed metered sync path for one actual candidate."""
        ...

    async def refresh_round(self) -> OwnedClockRound:
        """Use the fixed sync lifecycle and report only actual install credit."""
        ...

    async def calibrate_adapter(self) -> OffsetEstimate:
        """Use the adapter's kept-session/warm-up lifecycle and original error rules."""
        ...


@runtime_checkable
class ClockOffsetSnapshotReader(Protocol):
    """Read the owned immutable estimator snapshot; no refresh, clock read or authority."""

    def offset_snapshot(self) -> ClockOffsetSnapshot:
        """Capture the actual current estimator namespace without projecting an estimate."""
        ...
