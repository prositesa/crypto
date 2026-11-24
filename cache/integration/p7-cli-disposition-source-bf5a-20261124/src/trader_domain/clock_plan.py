"""Precompile actual clock predicates; no source ownership or ENTRY authority.

Compilation owns originals and uses the public projection outside any lock. The
final arithmetic checker reads only separately retained flat operands. Direct
DTO construction is untrusted; a real future owner must compile its own actual
sources. A matching NO_TRADE branch is still NO_TRADE, and chronology against an
earlier evaluation is deliberately the future temporal compiler's obligation.
"""

from dataclasses import dataclass
from enum import StrEnum

from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockBracketRead,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetReason,
)


class ClockDependency(StrEnum):
    """Required actual consumer projection, never an entry permission switch."""

    SELECTED_BRANCH = "SELECTED_BRANCH"
    SELECTED_BRANCH_AND_USABLE_SET = "SELECTED_BRANCH_AND_USABLE_SET"


class ClockMismatch(StrEnum):
    """A final arithmetic mismatch, not a risk verdict or source-change proof."""

    READ_ORDER_CHANGED = "READ_ORDER_CHANGED"
    SELECTED_SAMPLE_CHANGED = "SELECTED_SAMPLE_CHANGED"
    HEALTH_COMPONENT_CHANGED = "HEALTH_COMPONENT_CHANGED"
    USABLE_SET_CHANGED = "USABLE_SET_CHANGED"


type ClockMatch = tuple[int, int, int, int, int, bool]


@dataclass(frozen=True, slots=True)
class _ClockSampleScalars:
    rank: tuple[int, int, int]
    offset_ns: int
    uncertainty_ns: int
    anchor_utc_ns: int
    anchor_mono_ns: int
    server_time_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _ClockPlanOperands:
    samples: tuple[_ClockSampleScalars, ...]
    selected: int
    dependency: ClockDependency
    reference_mask: int
    health_age_interval: tuple[int, int]
    ppm_divisor: int
    drift_ppm: int
    wall_allowance_ns: int
    max_age_ns: int
    resync_ns: int
    alarm_ns: int
    cap_ns: int
    cap_elevated_threshold_ns: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class CompiledClockPlan:
    """Owned math values, not an authenticated or directly trusted certificate.

    Outward original/model metadata is separate from the flat operands used by
    check_clock_plan. A consumer must not accept request-supplied plan objects.
    """

    source_snapshot: ClockOffsetSnapshot
    reference: ClockBracketRead
    dependency: ClockDependency
    selected_sample_index: int
    reference_usable_mask: int
    reference_state: ClockOffsetState
    reference_reasons: tuple[OffsetReason, ...]
    health_age_interval_ns: tuple[int, int]
    _operands: _ClockPlanOperands


def _reading(value: ClockBracketRead) -> tuple[int, int, int]:
    if type(value) is not ClockBracketRead:
        raise TypeError("an exact ClockBracketRead is required")
    try:
        before, utc, after = (
            value.monotonic_before_ns,
            value.host_utc_ns,
            value.monotonic_after_ns,
        )
    except AttributeError as exc:
        raise ValueError("clock reading original fields are incomplete") from exc
    if any(type(item) is not int for item in (before, utc, after)):
        raise TypeError("clock readings must retain native integer scalar types")
    return before, utc, after


def _ceil_div(numerator: int, denominator: int) -> int:
    return -((-numerator) // denominator)


def _keep_uncertainty(
    interval: tuple[int, int], initial: int, drift: int, threshold: int, *, truth: bool
) -> tuple[int, int]:
    """Intersect one actually consumed uncertainty branch, including zero drift."""
    if threshold <= initial:
        crossing = 0
    elif drift == 0:
        if truth:
            raise ValueError("the reference uncertainty branch is impossible")
        return interval
    else:
        crossing = _ceil_div((threshold - initial) * PPM_DIVISOR, drift)
    lower, until = interval
    return (max(lower, crossing), until) if truth else (lower, min(until, crossing))


def _health_component(
    snapshot: ClockOffsetSnapshot, selected: int, uncertainty: int, age: int
) -> tuple[tuple[int, int], int | None]:
    policy, sample = snapshot.policy, snapshot.samples[selected]
    interval = (0, policy.max_sample_age_s * NS_PER_S + 1)
    offset = abs(sample.offset_ns)
    alarm, cap = policy.offset_alarm_ms * NS_PER_MS, policy.max_uncertainty_ms * NS_PER_MS
    if offset < alarm:
        threshold = alarm - offset
        interval = _keep_uncertainty(
            interval,
            sample.uncertainty_ns,
            policy.drift_bound_ppm,
            threshold,
            truth=uncertainty >= threshold,
        )
    # No alarm-near float product is needed: its fixed label already came from
    # the actual reference projection, and only UNRESOLVED can replace it.
    too_large = uncertainty >= cap
    interval = _keep_uncertainty(
        interval, sample.uncertainty_ns, policy.drift_bound_ppm, cap, truth=too_large
    )
    elevated = None
    if not too_large:
        # Exactly the actually consumed original elif. Do NOT evaluate this for
        # TOO_LARGE: unbounded integer inputs can overflow an unconsumed float.
        elevated = int(cap * policy.degraded_fraction)
        interval = _keep_uncertainty(
            interval,
            sample.uncertainty_ns,
            policy.drift_bound_ppm,
            elevated,
            truth=uncertainty >= elevated,
        )
    resync = policy.resync_interval_s * NS_PER_S
    lower, until = interval
    interval = (max(lower, resync), until) if age >= resync else (lower, min(until, resync))
    return interval, elevated


def _covers(interval: tuple[int, int] | None, first: int, last: int) -> bool:
    return interval is not None and interval[0] <= first and last < interval[1]


def _disjoint(interval: tuple[int, int] | None, first: int, last: int) -> bool:
    return interval is None or interval[1] <= first or interval[0] > last


def compile_clock_plan(
    snapshot: ClockOffsetSnapshot, *, reference: ClockBracketRead, dependency: ClockDependency
) -> CompiledClockPlan:
    """Validate originals and compile a full selected-reason age component.

    The reference public oracle and all model construction occur here, outside
    publication. No stable actual selected/reason branch means no plan.
    """
    if type(snapshot) is not ClockOffsetSnapshot:
        raise TypeError("an exact ClockOffsetSnapshot is required before projection")
    if type(dependency) is not ClockDependency:
        raise TypeError("an explicit exact ClockDependency is required")
    first, utc, last = _reading(reference)
    if last < first:
        raise ValueError("the reference clock bracket is reversed")
    try:
        observed = snapshot.project_bracket(
            host_utc_ns=utc, monotonic_before_ns=first, monotonic_after_ns=last
        )
    except AttributeError as exc:
        raise ValueError("clock snapshot original fields are incomplete") from exc
    selected = observed.selected_sample_index
    if selected is None or not observed.state_reasons_stable:
        raise ValueError("the reference has no stable selected sample and ordered-reason branch")
    if dependency is ClockDependency.SELECTED_BRANCH_AND_USABLE_SET and not (
        observed.usable_membership_stable
    ):
        raise ValueError("the reference usable set is not stable")
    source = observed.snapshot
    uncertainty = observed.before.estimate.uncertainty_ns
    if uncertainty is None:
        raise ValueError("the selected reference must retain uncertainty")
    chosen = source.samples[selected]
    ages = first - chosen.anchor_mono_ns, last - chosen.anchor_mono_ns
    component, elevated = _health_component(source, selected, uncertainty, ages[0])
    if not (component[0] <= ages[0] <= ages[1] < component[1]):
        raise ValueError("reference ages are outside the complete ordered-reason component")
    mask = sum(
        1 << index
        for index, interval in enumerate(observed.sample_usable_intervals_ns)
        if _covers(interval, first, first)
    )
    rows = tuple(
        _ClockSampleScalars(
            rank=(sample.rtt_ns, -sample.anchor_mono_ns, index),
            offset_ns=sample.offset_ns,
            uncertainty_ns=sample.uncertainty_ns,
            anchor_utc_ns=sample.anchor_utc_ns,
            anchor_mono_ns=sample.anchor_mono_ns,
            server_time_ms=sample.server_time_ms,
        )
        for index, sample in enumerate(source.samples)
    )
    policy = source.policy
    operands = _ClockPlanOperands(
        samples=rows,
        selected=selected,
        dependency=dependency,
        reference_mask=mask,
        health_age_interval=(component[0], component[1]),
        ppm_divisor=PPM_DIVISOR,
        drift_ppm=policy.drift_bound_ppm,
        wall_allowance_ns=WALL_CLOCK_ALLOWANCE_NS,
        max_age_ns=policy.max_sample_age_s * NS_PER_S,
        resync_ns=policy.resync_interval_s * NS_PER_S,
        alarm_ns=policy.offset_alarm_ms * NS_PER_MS,
        cap_ns=policy.max_uncertainty_ms * NS_PER_MS,
        cap_elevated_threshold_ns=elevated,
    )
    return CompiledClockPlan(
        source_snapshot=source,
        reference=ClockBracketRead(
            monotonic_before_ns=first, host_utc_ns=utc, monotonic_after_ns=last
        ),
        dependency=dependency,
        selected_sample_index=selected,
        reference_usable_mask=mask,
        reference_state=observed.before.estimate.state,
        reference_reasons=observed.before.estimate.reasons,
        health_age_interval_ns=component,
        _operands=operands,
    )


def _usable_interval(
    row: _ClockSampleScalars, values: _ClockPlanOperands, utc: int
) -> tuple[int, int] | None:
    delta, q, drift = utc - row.anchor_utc_ns, values.ppm_divisor, values.drift_ppm
    lower = max(0, _ceil_div(q * (delta - values.wall_allowance_ns), q + drift))
    upper = values.max_age_ns
    other = q * (delta + values.wall_allowance_ns)
    if drift < q:
        upper = min(upper, other // (q - drift))
    elif drift == q:
        if other < 0:
            return None
    else:
        lower = max(lower, _ceil_div(other, q - drift))
    if lower > upper:
        return None
    return row.anchor_mono_ns + lower, row.anchor_mono_ns + upper + 1


def _membership(values: _ClockPlanOperands, utc: int, first: int, last: int) -> tuple[bool, bool]:
    """Only scalar membership arithmetic; no projection or model access."""
    stable, original = True, True
    for index, row in enumerate(values.samples):
        interval = _usable_interval(row, values, utc)
        covers, disjoint = _covers(interval, first, last), _disjoint(interval, first, last)
        stable = stable and (covers or disjoint)
        expected = bool(values.reference_mask & (1 << index))
        original = original and (covers if expected else disjoint)
    return stable, original


def check_clock_plan(
    plan: CompiledClockPlan, *, reading: ClockBracketRead
) -> ClockMatch | ClockMismatch:
    """Check only flat owned scalars; a match supplies no chronology or ENTRY.

    The tuple is T, uncertainty(M0), uncertainty(M1), floor(T/ms), ceil(upper/ms),
    final membership stability. Its projected integers need not be BarClock-valid.
    """
    if type(plan) is not CompiledClockPlan:
        raise TypeError("an exact privately prepared CompiledClockPlan is required")
    first, utc, last = _reading(reading)
    if last < first:
        return ClockMismatch.READ_ORDER_CHANGED
    values = plan._operands  # noqa: SLF001 - same-module owned flat operands
    chosen = values.samples[values.selected]
    if not _covers(_usable_interval(chosen, values, utc), first, last):
        return ClockMismatch.SELECTED_SAMPLE_CHANGED
    if any(
        row.rank < chosen.rank and not _disjoint(_usable_interval(row, values, utc), first, last)
        for row in values.samples
    ):
        return ClockMismatch.SELECTED_SAMPLE_CHANGED
    age_first, age_last = first - chosen.anchor_mono_ns, last - chosen.anchor_mono_ns
    if not (values.health_age_interval[0] <= age_first <= age_last < values.health_age_interval[1]):
        return ClockMismatch.HEALTH_COMPONENT_CHANGED
    stable, original = _membership(values, utc, first, last)
    if values.dependency is ClockDependency.SELECTED_BRANCH_AND_USABLE_SET and not original:
        return ClockMismatch.USABLE_SET_CHANGED
    minimum = chosen.uncertainty_ns + age_first * values.drift_ppm // values.ppm_divisor
    maximum = chosen.uncertainty_ns + age_last * values.drift_ppm // values.ppm_divisor
    corrected = utc + chosen.offset_ns
    return (
        corrected,
        minimum,
        maximum,
        corrected // NS_PER_MS,
        _ceil_div(maximum, NS_PER_MS),
        stable,
    )
