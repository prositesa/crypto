"""Pure supplied clock brackets: exact arithmetic, independent edges and no authority."""

import math
import time
from dataclasses import MISSING, FrozenInstanceError, fields
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetBracketObservation,
    OffsetReason,
    OffsetSample,
)

UTC = 1_800_000_000 * NS_PER_S
MONO = 3 * NS_PER_S
Q = 1_000_000
W = 20 * NS_PER_MS


def _sample(
    *, offset: int = 0, rtt: int = 0, uncertainty: int = 0, utc: int = UTC, mono: int = MONO
) -> OffsetSample:
    return OffsetSample(offset, rtt, uncertainty, utc, mono, UTC // NS_PER_MS)


def _view(*samples: OffsetSample, **policy: Any) -> ClockOffsetSnapshot:
    values = {"max_sample_age_s": 2, "resync_interval_s": 1, "drift_bound_ppm": 0}
    values.update(policy)
    return ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(**values), samples=samples, invalidated=False
    )


def _bracket(
    view: ClockOffsetSnapshot, first: int = MONO, last: int = MONO + 1, *, utc: int = UTC
) -> OffsetBracketObservation:
    return view.project_bracket(host_utc_ns=utc, monotonic_before_ns=first, monotonic_after_ns=last)


def _rational_interval(
    policy: ClockOffsetPolicy, sample: OffsetSample, utc: int
) -> tuple[int, int] | None:
    """Generic rational half-space intersection, not the implementation's p branches."""
    low, high = Fraction(0), Fraction(policy.max_sample_age_s * NS_PER_S)
    delta, ppm = utc - sample.anchor_utc_ns, policy.drift_bound_ppm
    # Independently solve c*a<=rhs for either coefficient sign, then intersect
    # with the exact age domain and only THEN take integer ceil/floor.
    for coefficient, rhs in ((-Q - ppm, -Q * (delta - W)), (Q - ppm, Q * (delta + W))):
        if coefficient > 0:
            high = min(high, Fraction(rhs, coefficient))
        elif coefficient < 0:
            low = max(low, Fraction(rhs, coefficient))
        elif rhs < 0:
            return None
    first, last = math.ceil(low), math.floor(high)
    return (
        None if first > last else (sample.anchor_mono_ns + first, sample.anchor_mono_ns + last + 1)
    )


def _original_usable(policy: ClockOffsetPolicy, sample: OffsetSample, utc: int, mono: int) -> bool:
    age = mono - sample.anchor_mono_ns
    if not 0 <= age <= policy.max_sample_age_s * NS_PER_S:
        return False
    drift = math.floor(Fraction(age * policy.drift_bound_ppm, Q))
    return abs((utc - sample.anchor_utc_ns) - age) <= W + drift


@pytest.mark.parametrize("ppm", [0, 1, Q - 1, Q, Q + 1, 2 * Q + 3])
@pytest.mark.parametrize("delta", [-W - 1, -W, -W + 1, -1, 0, 1, W - 1, W, W + 1, NS_PER_S + W + 1])
def test_signed_interval_matches_fraction_oracle_and_original_boundary_predicate(
    ppm: int, delta: int
) -> None:
    assert PPM_DIVISOR == Q
    assert WALL_CLOCK_ALLOWANCE_NS == W
    sample = _sample(utc=UTC - delta)
    view = _view(sample, drift_bound_ppm=ppm, max_sample_age_s=1)
    expected = _rational_interval(view.policy, sample, UTC)
    result = _bracket(view, MONO - 1, MONO + 1)
    assert result.sample_usable_intervals_ns == (expected,)
    probes = {MONO - 1, MONO, MONO + 1, MONO + NS_PER_S, MONO + NS_PER_S + 1}
    if expected is not None:
        start, until = expected
        probes.update((start - 1, start, start + 1, until - 2, until - 1, until))
    # Local enumeration also checks the unrearranged abs/skew+floor rule; it
    # cannot pass merely because two algebraic implementations share a sign bug.
    probes.update(MONO + age for age in range(17))
    for mono in sorted(probes):
        inside = expected is not None and expected[0] <= mono < expected[1]
        assert inside is _original_usable(view.policy, sample, UTC, mono)
        point = view.project(host_utc_ns=UTC, monotonic_ns=mono)
        assert (point.selected_sample is not None) is inside


@pytest.mark.parametrize("ppm", [0, 37, Q, Q + 17])
def test_returned_endpoints_are_actual_point_results_and_uncertainty_is_bounded(ppm: int) -> None:
    view = _view(_sample(offset=7, uncertainty=11), drift_bound_ppm=ppm)
    result = _bracket(view, MONO + 3, MONO + 13)
    assert result.before == view.project(host_utc_ns=UTC, monotonic_ns=MONO + 3)
    assert result.after == view.project(host_utc_ns=UTC, monotonic_ns=MONO + 13)
    assert result.selection_stable
    assert result.selected_sample_index == 0
    assert result.uncertainty_bounds_ns == (11 + 3 * ppm // Q, 11 + 13 * ppm // Q)


def _interior_view(*, competitor_rtt: int, shift: int = 0) -> ClockOffsetSnapshot:
    wide = _sample(rtt=10, uncertainty=NS_PER_MS, utc=UTC - 10 * NS_PER_MS)
    narrow = _sample(
        rtt=competitor_rtt,
        uncertainty=NS_PER_MS,
        utc=UTC - NS_PER_S - 15 * NS_PER_MS,
        mono=MONO - NS_PER_S + 15 * NS_PER_MS + shift,
    )
    return _view(wide, narrow, max_sample_age_s=1)


def test_better_interior_sample_defeats_equal_endpoints_and_equal_counts() -> None:
    view = _interior_view(competitor_rtt=5)
    result = _bracket(view, MONO + 5 * NS_PER_MS, MONO + 25 * NS_PER_MS)
    assert result.before.selected_sample == result.after.selected_sample == view.samples[0]
    assert result.before.estimate.samples_usable == result.after.estimate.samples_usable == 1
    middle = view.project(host_utc_ns=UTC, monotonic_ns=MONO + 12 * NS_PER_MS)
    assert middle.selected_sample == view.samples[1]
    assert middle.estimate.samples_usable == 2
    assert not result.selection_stable
    assert result.selected_sample_index is None
    assert not result.usable_membership_stable
    assert not result.state_reasons_stable
    assert result.uncertainty_bounds_ns is None


def test_worse_interior_membership_changes_without_changing_selected_sample() -> None:
    view = _interior_view(competitor_rtt=20)
    result = _bracket(view, MONO + 5 * NS_PER_MS, MONO + 25 * NS_PER_MS)
    assert result.selection_stable
    assert result.selected_sample_index == 0
    assert not result.usable_membership_stable
    assert result.state_reasons_stable
    assert result.uncertainty_bounds_ns == (NS_PER_MS, NS_PER_MS)


@pytest.mark.parametrize(
    ("shift", "stable"),
    [
        (15 * NS_PER_MS, False),
        (15 * NS_PER_MS + 1, True),
        (-10 * NS_PER_MS, False),
        (-10 * NS_PER_MS - 1, True),
    ],
)
def test_better_competitor_touching_closed_endpoint_is_not_disjoint(
    shift: int, stable: bool
) -> None:
    result = _bracket(
        _interior_view(competitor_rtt=5, shift=shift), MONO + 5 * NS_PER_MS, MONO + 25 * NS_PER_MS
    )
    assert result.selection_stable is stable
    assert result.selected_sample_index == (0 if stable else None)


@pytest.mark.parametrize("offsets", [(7, 8), (8, 7), (7, 7)])
def test_equal_rtt_and_anchor_preserve_original_tuple_slot(offsets: tuple[int, int]) -> None:
    view = _view(*(_sample(offset=value, rtt=10) for value in offsets))
    result = _bracket(view)
    assert result.selection_stable
    assert result.selected_sample_index == 0
    assert result.before.estimate.offset_ns == offsets[0]
    assert result.usable_membership_stable


def test_equal_rtt_prefers_newer_anchor_before_original_tuple_tie() -> None:
    older = _sample(offset=1, rtt=10, mono=MONO - 1, utc=UTC - 1)
    newer = _sample(offset=2, rtt=10)
    result = _bracket(_view(older, newer))
    assert result.selected_sample_index == 1
    assert result.before.selected_sample == newer


@pytest.mark.parametrize("kind", ["near", "alarm", "unresolved", "elevated", "cap"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_health_exact_ns_edges_keep_actual_reasons_states_and_signing(
    kind: str, delta: int, sign: int
) -> None:
    offset, uncertainty = 0, 0
    policy: dict[str, Any] = {}
    if kind == "near":
        offset = sign * (250 * NS_PER_MS + delta)
        reasons = () if delta < 0 else (OffsetReason.OFFSET_NEAR_ALARM,)
    elif kind == "alarm":
        offset = sign * (500 * NS_PER_MS + delta)
        reasons = (OffsetReason.OFFSET_NEAR_ALARM,) if delta < 0 else (OffsetReason.OFFSET_ALARM,)
    elif kind == "unresolved":
        offset, uncertainty = sign * 499 * NS_PER_MS, NS_PER_MS + delta
        reasons = (
            (OffsetReason.OFFSET_NEAR_ALARM,) if delta < 0 else (OffsetReason.OFFSET_UNRESOLVED,)
        )
    else:
        policy["offset_alarm_ms"] = 2000
        uncertainty = (500 if kind == "elevated" else 1000) * NS_PER_MS + delta
        reasons = (
            (() if delta < 0 else (OffsetReason.UNCERTAINTY_ELEVATED,))
            if kind == "elevated"
            else (
                (OffsetReason.UNCERTAINTY_ELEVATED,)
                if delta < 0
                else (OffsetReason.UNCERTAINTY_TOO_LARGE,)
            )
        )
    result = _bracket(_view(_sample(offset=offset, uncertainty=uncertainty), **policy), MONO, MONO)
    assert result.before.estimate.reasons == reasons
    no_trade = any(
        reason
        in {
            OffsetReason.OFFSET_ALARM,
            OffsetReason.OFFSET_UNRESOLVED,
            OffsetReason.UNCERTAINTY_TOO_LARGE,
        }
        for reason in reasons
    )
    assert result.before.estimate.state is (
        ClockOffsetState.NO_TRADE
        if no_trade
        else ClockOffsetState.DEGRADED
        if reasons
        else ClockOffsetState.OK
    )
    assert result.before.estimate.usable_for_signing is (
        OffsetReason.UNCERTAINTY_TOO_LARGE not in reasons
    )
    assert result.selection_stable
    assert result.state_reasons_stable
    assert result.uncertainty_bounds_ns == (uncertainty, uncertainty)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_exact_resync_age_with_zero_drift(delta: int) -> None:
    view = _view(_sample(utc=UTC - NS_PER_S))
    moment = MONO + NS_PER_S + delta
    result = _bracket(view, moment, moment)
    assert result.before.estimate.reasons == (() if delta < 0 else (OffsetReason.RESYNC_OVERDUE,))
    assert result.uncertainty_bounds_ns == (0, 0)


def test_same_no_trade_state_with_different_ordered_reasons_is_not_stable() -> None:
    view = _view(_sample(offset=500 * NS_PER_MS), drift_bound_ppm=Q)
    result = _bracket(view, MONO + 500 * NS_PER_MS - 1, MONO + 500 * NS_PER_MS)
    assert result.before.estimate.state is result.after.estimate.state is ClockOffsetState.NO_TRADE
    assert result.before.estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    assert result.after.estimate.reasons == (
        OffsetReason.OFFSET_ALARM,
        OffsetReason.UNCERTAINTY_ELEVATED,
    )
    assert result.selection_stable
    assert not result.state_reasons_stable
    assert result.uncertainty_bounds_ns == (500 * NS_PER_MS - 1, 500 * NS_PER_MS)


def test_simultaneous_cap_and_resync_crossing_keeps_bounds_and_reason_order() -> None:
    view = _view(_sample(offset=500 * NS_PER_MS), drift_bound_ppm=Q)
    result = _bracket(view, MONO + NS_PER_S - 1, MONO + NS_PER_S)
    assert result.selection_stable
    assert not result.state_reasons_stable
    assert result.after.estimate.reasons == (
        OffsetReason.OFFSET_ALARM,
        OffsetReason.UNCERTAINTY_TOO_LARGE,
        OffsetReason.RESYNC_OVERDUE,
    )
    assert result.before.estimate.usable_for_signing
    assert not result.after.estimate.usable_for_signing
    assert result.uncertainty_bounds_ns == (NS_PER_S - 1, NS_PER_S)


def test_stable_health_does_not_claim_constant_uncertainty_or_ms_ceiling() -> None:
    result = _bracket(_view(_sample(uncertainty=NS_PER_MS - 1), drift_bound_ppm=Q), MONO, MONO + 2)
    assert result.state_reasons_stable
    assert result.uncertainty_bounds_ns == (NS_PER_MS - 1, NS_PER_MS + 1)
    assert tuple(
        math.ceil(Fraction(value, NS_PER_MS)) for value in result.uncertainty_bounds_ns
    ) == (1, 2)


@pytest.mark.parametrize("invalidated", [False, True])
def test_empty_or_invalidated_gets_no_positive_selected_sample_witness(
    *, invalidated: bool
) -> None:
    view = ClockOffsetSnapshot(policy=ClockOffsetPolicy(), samples=(), invalidated=invalidated)
    result = _bracket(view)
    assert result.before.estimate.reasons == (
        (OffsetReason.INVALIDATED,) if invalidated else (OffsetReason.NO_SAMPLE,)
    )
    assert result.before.selected_sample is result.after.selected_sample is None
    assert result.sample_usable_intervals_ns == ()
    assert result.selected_sample_index is None
    assert not result.selection_stable
    assert not result.state_reasons_stable
    assert result.usable_membership_stable
    assert result.uncertainty_bounds_ns is None


def test_mixed_stale_and_step_reasons_and_negative_supplied_monotonic_are_preserved() -> None:
    stale = _sample(mono=0, utc=UTC - MONO)
    stepped = _sample(utc=UTC + NS_PER_S)
    result = _bracket(_view(stale, stepped, max_sample_age_s=1))
    assert result.before.estimate.reasons == (
        OffsetReason.SAMPLES_STALE,
        OffsetReason.CLOCK_STEPPED,
    )
    negative = _bracket(_view(_sample()), -2, -1)
    assert negative.before.estimate.reasons == (OffsetReason.CLOCK_STEPPED,)
    assert not negative.selection_stable
    assert negative.uncertainty_bounds_ns is None


def test_degenerate_bracket_is_actual_point_without_inventing_constancy_elsewhere() -> None:
    view = _view(_sample(offset=7))
    result = _bracket(view, MONO, MONO)
    assert result.before == result.after == view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert result.before is not result.after
    assert result.before.estimate is not result.after.estimate
    assert result.before.selected_sample is not result.after.selected_sample
    assert result.selection_stable
    assert result.usable_membership_stable
    assert result.state_reasons_stable


@pytest.mark.parametrize("name", ["host_utc_ns", "monotonic_before_ns", "monotonic_after_ns"])
@pytest.mark.parametrize("invalid", [True, "1", 1.0, Decimal(1), Fraction(1)])
def test_supplied_readings_reject_bool_and_coercible_types(name: str, invalid: Any) -> None:
    readings = {"host_utc_ns": UTC, "monotonic_before_ns": MONO, "monotonic_after_ns": MONO}
    readings[name] = invalid
    with pytest.raises(ValueError, match="integer"):
        _view(_sample()).project_bracket(**readings)


@pytest.mark.parametrize("name", ["host_utc_ns", "monotonic_before_ns", "monotonic_after_ns"])
def test_each_reading_is_required_without_fallback(name: str) -> None:
    readings = {"host_utc_ns": UTC, "monotonic_before_ns": MONO, "monotonic_after_ns": MONO}
    del readings[name]
    with pytest.raises(TypeError, match="required"):
        _view().project_bracket(**readings)


def test_reversed_bracket_is_not_normalized() -> None:
    with pytest.raises(ValueError, match="ordered"):
        _bracket(_view(_sample()), MONO + 1, MONO)


@pytest.mark.parametrize("missing", tuple(ClockOffsetPolicy.model_fields))
def test_erased_original_policy_field_cannot_be_default_repaired(missing: str) -> None:
    view = _view(_sample())
    del view.policy.__dict__[missing]
    view.policy.__pydantic_fields_set__.discard(missing)
    with pytest.raises(ValueError, match="complete"):
        _bracket(view)


def test_normal_default_created_policy_does_not_require_all_fields_set() -> None:
    view = _view(_sample())
    policy = ClockOffsetPolicy()
    assert not policy.model_fields_set
    assert set(policy.__dict__) == set(ClockOffsetPolicy.model_fields)
    object.__setattr__(view, "policy", policy)
    assert _bracket(view).selection_stable


@pytest.mark.parametrize(
    "forgery",
    [
        "policy_bool",
        "policy_float",
        "degraded_decimal",
        "unknown",
        "extra",
        "private",
        "policy_type",
    ],
)
def test_new_boundary_revalidates_original_policy_types_and_extras_before_copy(
    forgery: str,
) -> None:
    view = _view(_sample())
    if forgery == "policy_bool":
        view.policy.__dict__["drift_bound_ppm"] = True
    elif forgery == "policy_float":
        view.policy.__dict__["max_sample_age_s"] = 2.0
    elif forgery == "degraded_decimal":
        view.policy.__dict__["degraded_fraction"] = Decimal(".5")
    elif forgery == "unknown":
        view.policy.__dict__["unknown"] = 1
    elif forgery == "extra":
        object.__setattr__(view.policy, "__pydantic_extra__", {"extra": 1})
    elif forgery == "private":
        object.__setattr__(view.policy, "__pydantic_private__", {"private": 1})
    else:
        object.__setattr__(view, "policy", view.policy.model_dump())
    with pytest.raises(ValueError, match=r".+"):
        _bracket(view)


@pytest.mark.parametrize(
    "forgery",
    [
        "samples_list",
        "sample_type",
        "sample_bound",
        "invalidated_int",
        "invalidated_samples",
        "sample_bool",
        "sample_missing",
        "snapshot_missing",
    ],
)
def test_new_boundary_revalidates_original_snapshot_and_sample_shapes(forgery: str) -> None:
    view = _view(_sample())
    if forgery == "samples_list":
        object.__setattr__(view, "samples", list(view.samples))
    elif forgery == "sample_type":
        object.__setattr__(view, "samples", (object(),))
    elif forgery == "sample_bound":
        view.policy.__dict__["sample_count"] = 1
        object.__setattr__(view, "samples", (view.samples[0], view.samples[0]))
    elif forgery == "invalidated_int":
        object.__setattr__(view, "invalidated", 1)
    elif forgery == "invalidated_samples":
        object.__setattr__(view, "invalidated", True)
    elif forgery == "sample_bool":
        object.__setattr__(view.samples[0], "rtt_ns", True)
    elif forgery == "sample_missing":
        object.__delattr__(view.samples[0], "rtt_ns")
    else:
        object.__delattr__(view, "samples")
    with pytest.raises(ValueError, match=r".+"):
        _bracket(view)


def test_unbound_method_rejects_duck_typed_snapshot_instead_of_manufacturing_evidence() -> None:
    original: Any = object()
    with pytest.raises(ValueError, match="exact ClockOffsetSnapshot"):
        ClockOffsetSnapshot.project_bracket(
            original, host_utc_ns=UTC, monotonic_before_ns=MONO, monotonic_after_ns=MONO
        )


def test_snapshot_before_and_after_own_mutually_detached_graphs() -> None:
    view = _view(_sample(offset=7))
    result = _bracket(view, MONO, MONO)
    assert result.before.selected_sample is not None
    assert result.after.selected_sample is not None
    assert result.snapshot is not view
    assert result.snapshot.policy is not view.policy
    assert result.snapshot.samples[0] is not view.samples[0]
    assert result.before.selected_sample is not result.snapshot.samples[0]
    assert result.after.selected_sample is not result.snapshot.samples[0]
    object.__setattr__(view.samples[0], "offset_ns", 900 * NS_PER_MS)
    view.policy.__dict__["offset_alarm_ms"] = 1
    assert result.snapshot.samples[0].offset_ns == 7
    object.__setattr__(result.before.selected_sample, "offset_ns", 33)
    object.__setattr__(result.before.estimate, "offset_ns", 44)
    assert result.after.selected_sample.offset_ns == 7
    assert result.after.estimate.offset_ns == 7
    assert result.snapshot.project(host_utc_ns=UTC, monotonic_ns=MONO).estimate.offset_ns == 7
    with pytest.raises(FrozenInstanceError):
        result.selection_stable = False  # type: ignore[misc]
    assert all(
        field.default is MISSING and field.default_factory is MISSING
        for field in fields(OffsetBracketObservation)
    )


def test_projection_never_reads_hidden_clock_and_uses_current_u_plus_offset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NoRead:
        def now_utc_ns(self) -> int:
            raise AssertionError("hidden UTC read")

        def monotonic_ns(self) -> int:
            raise AssertionError("hidden monotonic read")

        def now_utc(self) -> datetime:
            raise AssertionError("hidden datetime read")

    def bomb() -> int:
        raise AssertionError("hidden system clock read")

    estimator = ClockOffsetEstimator(NoRead())
    estimator.record(_sample(offset=7))
    view = estimator.snapshot()
    with monkeypatch.context() as patch:
        patch.setattr(time, "time_ns", bomb)
        patch.setattr(time, "monotonic_ns", bomb)
        result = _bracket(view, MONO, MONO, utc=UTC + W)
    assert result.before.host_utc_ns == UTC + W
    assert result.before.estimate.offset_ns == 7
    assert result.before.host_utc_ns + result.before.estimate.offset_ns == UTC + W + 7
    assert (
        result.before.host_utc_ns + result.before.estimate.offset_ns
        != view.samples[0].anchor_utc_ns + 7
    )


def test_existing_float_threshold_overflow_is_not_replaced_by_a_fake_negative_observation() -> None:
    view = _view(_sample(), offset_alarm_ms=10**400)
    with pytest.raises(OverflowError):
        view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    with pytest.raises(OverflowError):
        _bracket(view, MONO, MONO)


def test_selected_sample_at_max_age_cannot_certify_one_nanosecond_later() -> None:
    view = _view(_sample(utc=UTC - NS_PER_S), max_sample_age_s=1)
    first = MONO + NS_PER_S
    result = _bracket(view, first, first + 1)
    assert result.before.selected_sample is not None
    assert result.before.estimate.reasons == (OffsetReason.RESYNC_OVERDUE,)
    assert result.after.selected_sample is None
    assert result.after.estimate.reasons == (OffsetReason.SAMPLES_STALE,)
    assert not result.selection_stable
    assert not result.usable_membership_stable
    assert not result.state_reasons_stable
    assert result.selected_sample_index is None
    assert result.uncertainty_bounds_ns is None


@pytest.mark.parametrize(
    ("offset", "reasons"), [(289_999, ()), (290_000, (OffsetReason.OFFSET_NEAR_ALARM,))]
)
def test_nondefault_float_degraded_edge_is_not_reinterpreted_as_exact_rational(
    offset: int, reasons: tuple[OffsetReason, ...]
) -> None:
    fraction = 0.29
    assert int(NS_PER_MS * fraction) == 290_000
    # Fraction(float) retains that binary64 value exactly; it is not Decimal .29.
    assert math.floor(Fraction(fraction) * NS_PER_MS) == 289_999
    view = _view(_sample(offset=offset), offset_alarm_ms=1, degraded_fraction=fraction)
    point = view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    result = _bracket(view)
    assert point.estimate.reasons == reasons
    assert result.before.estimate == point.estimate
    assert result.after.estimate.reasons == reasons
    assert result.state_reasons_stable


def test_nondivisible_drift_floor_changes_at_exact_ceiling_age() -> None:
    assert math.ceil(Fraction(Q, 37)) == 27_028
    view = _view(_sample(uncertainty=11), drift_bound_ppm=37)
    for age, uncertainty in ((27_027, 11), (27_028, 12), (27_029, 12)):
        point = view.project(host_utc_ns=UTC, monotonic_ns=MONO + age)
        assert point.estimate.uncertainty_ns == uncertainty
    result = _bracket(view, MONO + 27_027, MONO + 27_029)
    assert result.selection_stable
    assert result.uncertainty_bounds_ns == (11, 12)
    assert result.state_reasons_stable
