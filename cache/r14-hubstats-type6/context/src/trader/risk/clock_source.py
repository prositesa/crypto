"""Detached inputs and inspection values for the memory repository's clock.

The repository owns measurement and publication. These values provide neither a
sample import path nor source authentication, current ENTRY or durable authority.
The original policy graph is checked before any constructor can refill defaults.
"""

from dataclasses import dataclass

from trader_domain.clock import (
    AsyncTimeSource,
    Clock,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    OffsetSample,
)
from trader_domain.venues import VenueId


def _copy_clock_policy(original: ClockOffsetPolicy) -> ClockOffsetPolicy:
    if type(original) is not ClockOffsetPolicy:
        raise TypeError("an exact ClockOffsetPolicy is required")
    try:
        raw = dict(original.__dict__)
        extra = original.__pydantic_extra__
    except AttributeError as exc:
        raise ValueError("clock policy original storage must be complete") from exc
    if (
        set(raw) != set(ClockOffsetPolicy.model_fields)
        or any(type(key) is not str for key in raw)
        or extra is not None
    ):
        raise ValueError("clock policy original fields must be complete and exact")
    for name, value in raw.items():
        expected = float if name == "degraded_fraction" else int
        if type(value) is not expected:
            raise TypeError("clock policy fields require their native scalar types")
    return ClockOffsetPolicy.model_validate(raw, strict=True)


def _copy_clock_sample(original: OffsetSample) -> OffsetSample:
    if type(original) is not OffsetSample:
        raise TypeError("an exact OffsetSample is required")
    try:
        values = (
            original.offset_ns,
            original.rtt_ns,
            original.uncertainty_ns,
            original.anchor_utc_ns,
            original.anchor_mono_ns,
            original.server_time_ms,
        )
    except AttributeError as exc:
        raise ValueError("clock sample original fields must be complete") from exc
    if any(type(value) is not int for value in values):
        raise TypeError("clock sample fields require native integer nanoseconds")
    return OffsetSample(*values)


def _new_clock_snapshot(
    *, policy: ClockOffsetPolicy, samples: tuple[OffsetSample, ...], invalidated: bool
) -> ClockOffsetSnapshot:
    # Validate the ORIGINAL before Snapshot.__post_init__ can refill defaults.
    copied_policy = _copy_clock_policy(policy)
    if type(samples) is not tuple or len(samples) > copied_policy.sample_count:
        raise ValueError("clock samples need an exact tuple within the policy bound")
    if type(invalidated) is not bool:
        raise TypeError("clock invalidation state must be a native boolean")
    return ClockOffsetSnapshot(
        policy=copied_policy,
        samples=tuple(_copy_clock_sample(sample) for sample in samples),
        invalidated=invalidated,
    )


def _copy_clock_snapshot(original: ClockOffsetSnapshot) -> ClockOffsetSnapshot:
    if type(original) is not ClockOffsetSnapshot:
        raise TypeError("an exact ClockOffsetSnapshot is required")
    try:
        policy, samples, invalidated = original.policy, original.samples, original.invalidated
    except AttributeError as exc:
        raise ValueError("clock snapshot original fields must be complete") from exc
    return _new_clock_snapshot(policy=policy, samples=samples, invalidated=invalidated)


@dataclass(frozen=True, slots=True, kw_only=True)
class OwnedClockConfig:
    """Required fixed composition collaborators, not an imported clock history."""

    source: VenueId
    policy: ClockOffsetPolicy
    clock: Clock
    time_source: AsyncTimeSource

    def __post_init__(self) -> None:
        if type(self.source) is not VenueId:
            raise TypeError("clock source must be an exact VenueId")
        policy = _copy_clock_policy(self.policy)
        if not all(
            callable(getattr(self.clock, name, None))
            for name in ("monotonic_ns", "now_utc_ns", "now_utc")
        ) or not callable(getattr(self.time_source, "server_time_ms", None)):
            raise TypeError("explicit clock and asynchronous time-source ports are required")
        object.__setattr__(self, "policy", policy)


def _copy_clock_config(original: OwnedClockConfig) -> OwnedClockConfig:
    if type(original) is not OwnedClockConfig:
        raise TypeError("an exact OwnedClockConfig is required")
    try:
        source, policy = original.source, original.policy
        clock, time_source = original.clock, original.time_source
    except AttributeError as exc:
        raise ValueError("clock configuration original fields must be complete") from exc
    return OwnedClockConfig(source=source, policy=policy, clock=clock, time_source=time_source)


@dataclass(frozen=True, slots=True)
class ClockSourceView:
    """Detached inspection of one past owned publication; never an install token."""

    source: VenueId
    snapshot: ClockOffsetSnapshot

    def __post_init__(self) -> None:
        if type(self.source) is not VenueId:
            raise TypeError("clock source must be an exact VenueId")
        object.__setattr__(self, "snapshot", _copy_clock_snapshot(self.snapshot))


def _copy_clock_view(original: ClockSourceView) -> ClockSourceView:
    if type(original) is not ClockSourceView:
        raise TypeError("an exact ClockSourceView is required")
    try:
        source, snapshot = original.source, original.snapshot
    except AttributeError as exc:
        raise ValueError("clock view original fields must be complete") from exc
    return ClockSourceView(source, snapshot)


@dataclass(frozen=True, slots=True)
class ClockProbeInstalled:
    """A measured sample actually installed; no claim about later freshness."""

    sample: OffsetSample
    view: ClockSourceView

    def __post_init__(self) -> None:
        sample = _copy_clock_sample(self.sample)
        view = _copy_clock_view(self.view)
        object.__setattr__(self, "sample", sample)
        object.__setattr__(self, "view", view)


@dataclass(frozen=True, slots=True)
class ClockInstallStale:
    """A valid measured sample was not installed after its predecessor changed."""

    sample: OffsetSample

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample", _copy_clock_sample(self.sample))
