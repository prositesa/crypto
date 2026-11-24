"""Compiled clock arithmetic and native reads, without publication authority.

Health components use an independent Fraction crossing oracle and literal raw
reason predicates. Public projections are additional behavioral oracles; no
private compiler helper supplies an expected result.
"""

import math
import time
from fractions import Fraction
from typing import Any

import pytest

from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockBracketRead,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetReason,
    OffsetSample,
    SystemClock,
)
from trader_domain.clock_plan import (
    ClockDependency,
    ClockMismatch,
    CompiledClockPlan,
    check_clock_plan,
    compile_clock_plan,
)

UTC = 1_800_000_000 * NS_PER_S
MONO = 3 * NS_PER_S
Q = 1_000_000
W = 20 * NS_PER_MS
SELECTED = ClockDependency.SELECTED_BRANCH
WITH_SET = ClockDependency.SELECTED_BRANCH_AND_USABLE_SET


def _sample(
    *, offset: int = 0, uncertainty: int = 0, rtt: int = 10, utc: int = UTC, mono: int = MONO
) -> OffsetSample:
    """Explicit mathematical sample; not an authenticated probe."""
    return OffsetSample(offset, rtt, uncertainty, utc, mono, UTC // NS_PER_MS)


def _view(*samples: OffsetSample, **policy: Any) -> ClockOffsetSnapshot:
    values = {"max_sample_age_s": 2, "resync_interval_s": 1, "drift_bound_ppm": 0}
    values.update(policy)
    return ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(**values), samples=samples, invalidated=False
    )


def _read(age: int = 0, *, width: int = 0, skew: int = 0) -> ClockBracketRead:
    return ClockBracketRead(
        monotonic_before_ns=MONO + age,
        host_utc_ns=UTC + age + skew,
        monotonic_after_ns=MONO + age + width,
    )


def _plan(
    view: ClockOffsetSnapshot, *, age: int = 0, dependency: ClockDependency = SELECTED
) -> CompiledClockPlan:
    return compile_clock_plan(view, reference=_read(age), dependency=dependency)


def _raw_reasons(
    policy: ClockOffsetPolicy, sample: OffsetSample, age: int
) -> tuple[OffsetReason, ...]:
    """Literal original reason predicates, with Fraction drift and lazy float use."""
    uncertainty = sample.uncertainty_ns + math.floor(Fraction(age * policy.drift_bound_ppm, Q))
    alarm = policy.offset_alarm_ms * NS_PER_MS
    cap = policy.max_uncertainty_ms * NS_PER_MS
    absolute = abs(sample.offset_ns)
    reasons: list[OffsetReason] = []
    if absolute >= alarm:
        reasons.append(OffsetReason.OFFSET_ALARM)
    elif absolute + uncertainty >= alarm:
        reasons.append(OffsetReason.OFFSET_UNRESOLVED)
    elif absolute >= int(alarm * policy.degraded_fraction):
        reasons.append(OffsetReason.OFFSET_NEAR_ALARM)
    if uncertainty >= cap:
        reasons.append(OffsetReason.UNCERTAINTY_TOO_LARGE)
    elif uncertainty >= int(cap * policy.degraded_fraction):
        reasons.append(OffsetReason.UNCERTAINTY_ELEVATED)
    if age >= policy.resync_interval_s * NS_PER_S:
        reasons.append(OffsetReason.RESYNC_OVERDUE)
    return tuple(reasons)


def _health_component(
    policy: ClockOffsetPolicy, sample: OffsetSample, reference_age: int
) -> tuple[int, int]:
    """Find the maximal constant raw-reason cell using rational event crossings."""
    horizon = policy.max_sample_age_s * NS_PER_S + 1
    events = {0, horizon, policy.resync_interval_s * NS_PER_S}
    thresholds = [policy.max_uncertainty_ms * NS_PER_MS]
    alarm = policy.offset_alarm_ms * NS_PER_MS
    if abs(sample.offset_ns) < alarm:
        thresholds.append(alarm - abs(sample.offset_ns))
    reference_u = sample.uncertainty_ns + math.floor(
        Fraction(reference_age * policy.drift_bound_ppm, Q)
    )
    if reference_u < policy.max_uncertainty_ms * NS_PER_MS:
        thresholds.append(int(policy.max_uncertainty_ms * NS_PER_MS * policy.degraded_fraction))
    for threshold in thresholds:
        if threshold <= sample.uncertainty_ns:
            events.add(0)
        elif policy.drift_bound_ppm:
            crossing = math.ceil(
                Fraction(Q * (threshold - sample.uncertainty_ns), policy.drift_bound_ppm)
            )
            if 0 < crossing < horizon:
                events.add(crossing)
    ordered = sorted(value for value in events if 0 <= value <= horizon)
    slot = next(i for i in range(len(ordered) - 1) if ordered[i] <= reference_age < ordered[i + 1])
    reasons = _raw_reasons(policy, sample, reference_age)
    first, last = slot, slot + 1
    while first > 0 and _raw_reasons(policy, sample, ordered[first - 1]) == reasons:
        first -= 1
    while last < len(ordered) - 1 and _raw_reasons(policy, sample, ordered[last]) == reasons:
        last += 1
    return ordered[first], ordered[last]


@pytest.mark.parametrize("ppm", [0, 37, Q - 1, Q, Q + 1, 2 * Q])
@pytest.mark.parametrize("reference_age", [0, NS_PER_MS, 10 * NS_PER_MS, NS_PER_S])
def test_exact_health_component_matches_rational_crossings_and_raw_public_predicates(
    ppm: int, reference_age: int
) -> None:
    sample = _sample(offset=2 * NS_PER_MS, uncertainty=NS_PER_MS)
    view = _view(
        sample,
        drift_bound_ppm=ppm,
        offset_alarm_ms=15,
        max_uncertainty_ms=10,
        degraded_fraction=0.5,
    )
    plan = _plan(view, age=reference_age)
    expected = _health_component(view.policy, sample, reference_age)
    assert plan.health_age_interval_ns == expected
    assert plan.reference_reasons == _raw_reasons(view.policy, sample, reference_age)
    probes = {reference_age, expected[0] - 1, expected[0], expected[1] - 1, expected[1]}
    for age in sorted(value for value in probes if 0 <= value <= 2 * NS_PER_S):
        point = view.project(host_utc_ns=UTC + age, monotonic_ns=MONO + age)
        assert point.estimate.reasons == _raw_reasons(view.policy, sample, age)
        result = check_clock_plan(plan, reading=_read(age))
        if expected[0] <= age < expected[1]:
            assert isinstance(result, tuple)
            assert result[:3] == (
                UTC + age + sample.offset_ns,
                point.estimate.uncertainty_ns,
                point.estimate.uncertainty_ns,
            )
        else:
            assert result is ClockMismatch.HEALTH_COMPONENT_CHANGED


def test_same_no_trade_state_different_ordered_reason_component_does_not_match() -> None:
    sample = _sample(offset=7_500_000, uncertainty=0)
    view = _view(
        sample, drift_bound_ppm=Q, offset_alarm_ms=10, max_uncertainty_ms=1, degraded_fraction=0.5
    )
    before = _plan(view, age=2_499_999)
    after = view.project(host_utc_ns=UTC + 2_500_000, monotonic_ns=MONO + 2_500_000)
    assert before.reference_state is after.estimate.state is ClockOffsetState.NO_TRADE
    assert before.reference_reasons != after.estimate.reasons
    assert (
        check_clock_plan(before, reading=_read(2_500_000)) is ClockMismatch.HEALTH_COMPONENT_CHANGED
    )


def test_stable_no_trade_can_match_mathematically_without_entry_permission() -> None:
    view = _view(_sample(offset=500 * NS_PER_MS))
    plan = _plan(view)
    assert plan.reference_state is ClockOffsetState.NO_TRADE
    assert OffsetReason.OFFSET_ALARM in plan.reference_reasons
    assert view.project(host_utc_ns=UTC, monotonic_ns=MONO).estimate.usable_for_signing
    assert check_clock_plan(plan, reading=_read(1)) == (
        UTC + 1 + 500 * NS_PER_MS,
        0,
        0,
        (UTC + 1 + 500 * NS_PER_MS) // NS_PER_MS,
        0,
        True,
    )


def test_actual_float_threshold_semantics_are_not_reinterpreted_as_fraction() -> None:
    assert int(1_000_000 * 0.29) == 290_000
    assert math.floor(Fraction(0.29) * 1_000_000) == 289_999
    for offset, expected in [(289_999, ()), (290_000, (OffsetReason.OFFSET_NEAR_ALARM,))]:
        view = _view(_sample(offset=offset), offset_alarm_ms=1, degraded_fraction=0.29)
        plan = _plan(view)
        assert plan.reference_reasons == expected
        assert isinstance(check_clock_plan(plan, reading=_read(1)), tuple)


@pytest.mark.parametrize(("age", "drift"), [(27_027, 0), (27_028, 1), (27_029, 1)])
def test_nondividing_drift_floor_has_exact_first_nanosecond(age: int, drift: int) -> None:
    view = _view(_sample(uncertainty=999_999), drift_bound_ppm=37)
    result = check_clock_plan(_plan(view), reading=_read(age))
    assert isinstance(result, tuple)
    assert result[1:3] == (999_999 + drift, 999_999 + drift)


def test_upper_ceiling_and_current_host_utc_are_retained_not_anchored_or_lower_bound() -> None:
    view = _view(_sample(offset=7, uncertainty=999_999), drift_bound_ppm=Q)
    plan = _plan(view)
    reading = _read(0, width=2, skew=W)
    result = check_clock_plan(plan, reading=reading)
    assert result == (UTC + W + 7, 999_999, 1_000_001, (UTC + W + 7) // NS_PER_MS, 2, True)


def _interior(*, rtt: int) -> ClockOffsetSnapshot:
    wide = _sample(rtt=10, uncertainty=NS_PER_MS, utc=UTC - 10 * NS_PER_MS)
    narrow = _sample(
        rtt=rtt,
        uncertainty=NS_PER_MS,
        utc=UTC - NS_PER_S - 15 * NS_PER_MS,
        mono=MONO - NS_PER_S + 15 * NS_PER_MS,
    )
    return _view(wide, narrow, max_sample_age_s=1)


def _fixed_read(first_ms: int, last_ms: int) -> ClockBracketRead:
    return ClockBracketRead(
        monotonic_before_ns=MONO + first_ms * NS_PER_MS,
        host_utc_ns=UTC,
        monotonic_after_ns=MONO + last_ms * NS_PER_MS,
    )


def test_better_sample_only_inside_final_bracket_defeats_matching_endpoints() -> None:
    view = _interior(rtt=5)
    plan = compile_clock_plan(view, reference=_fixed_read(5, 5), dependency=SELECTED)
    bracket = view.project_bracket(
        host_utc_ns=UTC,
        monotonic_before_ns=MONO + 5 * NS_PER_MS,
        monotonic_after_ns=MONO + 25 * NS_PER_MS,
    )
    assert bracket.before.selected_sample == bracket.after.selected_sample == view.samples[0]
    assert (
        view.project(host_utc_ns=UTC, monotonic_ns=MONO + 12 * NS_PER_MS).selected_sample
        == view.samples[1]
    )
    assert (
        check_clock_plan(plan, reading=_fixed_read(5, 25)) is ClockMismatch.SELECTED_SAMPLE_CHANGED
    )


@pytest.mark.parametrize("dependency", [SELECTED, WITH_SET])
def test_worse_interior_membership_and_changed_stable_reference_set_are_distinct(
    dependency: ClockDependency,
) -> None:
    view = _interior(rtt=20)
    plan = compile_clock_plan(view, reference=_fixed_read(5, 5), dependency=dependency)
    assert plan.reference_usable_mask == 1
    moving = check_clock_plan(plan, reading=_fixed_read(5, 25))
    different_but_stable = check_clock_plan(plan, reading=_fixed_read(12, 14))
    if dependency is WITH_SET:
        assert moving is different_but_stable is ClockMismatch.USABLE_SET_CHANGED
    else:
        assert isinstance(moving, tuple)
        assert moving[-1] is False
        assert isinstance(different_but_stable, tuple)
        assert different_but_stable[-1] is True


def test_unstable_reference_mask_refuses_set_mode_but_not_selected_mode() -> None:
    view = _interior(rtt=20)
    reference = _fixed_read(5, 25)
    with pytest.raises(ValueError, match=r"."):
        compile_clock_plan(view, reference=reference, dependency=WITH_SET)
    plan = compile_clock_plan(view, reference=reference, dependency=SELECTED)
    assert isinstance(check_clock_plan(plan, reading=reference), tuple)


@pytest.mark.parametrize("offsets", [(7, 8), (8, 7), (7, 7)])
def test_original_tuple_tie_slot_is_preserved(offsets: tuple[int, int]) -> None:
    view = _view(*(_sample(offset=value) for value in offsets))
    plan = _plan(view, dependency=WITH_SET)
    assert plan.selected_sample_index == 0
    assert plan.reference_usable_mask == 3
    result = check_clock_plan(plan, reading=_read(1))
    assert isinstance(result, tuple)
    assert result[0] == UTC + 1 + offsets[0]


def test_all_sixty_four_original_slots_and_newer_anchor_rank_are_kept() -> None:
    samples = tuple(_sample(offset=index, rtt=64 - index) for index in range(64))
    plan = _plan(_view(*samples, sample_count=64), dependency=WITH_SET)
    assert plan.selected_sample_index == 63
    assert plan.reference_usable_mask == (1 << 64) - 1
    assert isinstance(check_clock_plan(plan, reading=_read(1)), tuple)
    older, newer = _sample(offset=1, utc=UTC - 1, mono=MONO - 1), _sample(offset=2)
    ranked = _plan(_view(older, newer))
    assert ranked.selected_sample_index == 1


@pytest.mark.parametrize("ppm", [0, Q - 1, Q, Q + 1, 2 * Q])
@pytest.mark.parametrize("sign", [-1, 1])
def test_signed_skew_and_age_boundaries_match_raw_inequality(ppm: int, sign: int) -> None:
    view = _view(_sample(), drift_bound_ppm=ppm)
    plan = _plan(view)
    age = 7
    allowance = W + math.floor(Fraction(age * ppm, Q))
    for extra in (-1, 0, 1):
        reading = _read(age, skew=sign * (allowance + extra))
        expected = abs((reading.host_utc_ns - UTC) - age) <= W + math.floor(Fraction(age * ppm, Q))
        result = check_clock_plan(plan, reading=reading)
        assert isinstance(result, tuple) is expected
        if not expected:
            assert result is ClockMismatch.SELECTED_SAMPLE_CHANGED


@pytest.mark.parametrize("ppm", [0, Q, 2 * Q])
def test_exact_maximum_age_and_negative_age_do_not_hide_behind_health(ppm: int) -> None:
    view = _view(
        _sample(),
        drift_bound_ppm=ppm,
        offset_alarm_ms=10_000,
        max_uncertainty_ms=10_000,
        degraded_fraction=0.5,
    )
    assert isinstance(check_clock_plan(_plan(view), reading=_read()), tuple)
    plan = _plan(view, age=NS_PER_S)
    maximum = 2 * NS_PER_S
    assert isinstance(check_clock_plan(plan, reading=_read(maximum)), tuple)
    assert (
        check_clock_plan(plan, reading=_read(maximum + 1)) is ClockMismatch.SELECTED_SAMPLE_CHANGED
    )
    assert check_clock_plan(plan, reading=_read(-1)) is ClockMismatch.SELECTED_SAMPLE_CHANGED


def test_no_new_final_vs_reference_chronology_or_barclock_domain_is_invented() -> None:
    plan = _plan(_view(_sample(offset=-2 * UTC)), age=20)
    earlier = check_clock_plan(plan, reading=_read(10))
    assert isinstance(earlier, tuple)
    assert earlier[0] == -UTC + 10
    assert earlier[3] < 0  # Arithmetic projection is not an accepted BarClock.


@pytest.mark.parametrize("kind", ["alarm", "unresolved"])
def test_unconsumed_huge_float_branches_do_not_create_new_overflow(kind: str) -> None:
    huge = 10**400
    offset = huge * NS_PER_MS if kind == "alarm" else 0
    view = _view(
        _sample(offset=offset, uncertainty=huge * NS_PER_MS),
        offset_alarm_ms=huge,
        max_uncertainty_ms=huge,
    )
    reference = view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert reference.estimate.state is ClockOffsetState.NO_TRADE
    plan = _plan(view)
    result = check_clock_plan(plan, reading=_read(1))
    assert isinstance(result, tuple)
    assert result[0] == UTC + 1 + offset


@pytest.mark.parametrize("kind", ["near", "elevated"])
def test_actually_consumed_huge_float_overflow_is_not_hidden(kind: str) -> None:
    huge = 10**400
    values = {"offset_alarm_ms": huge} if kind == "near" else {"max_uncertainty_ms": huge}
    offset = 0 if kind == "near" else 500 * NS_PER_MS
    view = _view(_sample(offset=offset), **values)
    with pytest.raises(OverflowError):
        view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    with pytest.raises(OverflowError):
        _plan(view)


@pytest.mark.parametrize("missing", ["reference", "dependency"])
def test_each_compile_dependency_is_required(missing: str) -> None:
    kwargs: dict[str, Any] = {"reference": _read(), "dependency": SELECTED}
    del kwargs[missing]
    with pytest.raises(TypeError):
        compile_clock_plan(_view(_sample()), **kwargs)


def test_unknown_dependency_and_wrong_final_plan_class_are_not_interpreted() -> None:
    with pytest.raises(TypeError):
        compile_clock_plan(_view(_sample()), reference=_read(), dependency="SELECTED_BRANCH")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check_clock_plan(object(), reading=_read())  # type: ignore[arg-type]


@pytest.mark.parametrize("fault", ["missing", "extra", "bool", "fraction"])
def test_original_policy_graph_is_not_default_repaired_or_coerced(fault: str) -> None:
    view = _view(_sample())
    policy = view.policy
    if fault == "missing":
        del policy.__dict__["degraded_fraction"]
        policy.__pydantic_fields_set__.discard("degraded_fraction")
    elif fault == "extra":
        policy.__dict__["ignored_field"] = 1
    else:
        policy.__dict__["drift_bound_ppm"] = True if fault == "bool" else Fraction(1)
    with pytest.raises((ValueError, TypeError), match=r"."):
        _plan(view)


@pytest.mark.parametrize("which", ["compile", "check"])
@pytest.mark.parametrize("fault", ["missing", "bool", "float", "wrong-class"])
def test_raw_read_shape_failures_are_not_repaired(which: str, fault: str) -> None:
    reading: Any = _read()
    if fault == "missing":
        object.__delattr__(reading, "host_utc_ns")
    elif fault == "wrong-class":
        reading = (MONO, UTC, MONO)
    else:
        object.__setattr__(reading, "host_utc_ns", True if fault == "bool" else float(UTC))
    error = ValueError if fault == "missing" else TypeError
    view = _view(_sample())
    if which == "compile":
        with pytest.raises(error):
            compile_clock_plan(view, reference=reading, dependency=SELECTED)
    else:
        plan = _plan(view)
        with pytest.raises(error):
            check_clock_plan(plan, reading=reading)


def test_reversed_raw_bracket_preparation_and_final_mismatch_are_distinct() -> None:
    reading = _read(1, width=-1)
    view = _view(_sample())
    with pytest.raises(ValueError, match=r"."):
        compile_clock_plan(view, reference=reading, dependency=SELECTED)
    assert check_clock_plan(_plan(view), reading=reading) is ClockMismatch.READ_ORDER_CHANGED


def test_unavailable_reference_or_unstable_health_never_manufactures_a_plan() -> None:
    for view in (
        _view(),
        ClockOffsetSnapshot(policy=ClockOffsetPolicy(), samples=(), invalidated=True),
    ):
        with pytest.raises(ValueError, match=r"."):
            _plan(view)
    view = _view(_sample(), drift_bound_ppm=Q, max_uncertainty_ms=1)
    with pytest.raises(ValueError, match=r"."):
        compile_clock_plan(view, reference=_read(999_999, width=1), dependency=SELECTED)


def test_compile_rejects_subclass_before_dynamic_projector_dispatch() -> None:
    class BorrowedSnapshot(ClockOffsetSnapshot):
        def project_bracket(self, **_kwargs: Any) -> Any:
            pytest.fail("untrusted subclass projector was invoked")

    view = BorrowedSnapshot(policy=ClockOffsetPolicy(), samples=(_sample(),), invalidated=False)
    with pytest.raises(TypeError):
        compile_clock_plan(view, reference=_read(), dependency=SELECTED)


def test_detached_public_graphs_and_poisoned_metadata_cannot_change_flat_checker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = _sample(offset=7)
    policy = ClockOffsetPolicy(drift_bound_ppm=0)
    view = ClockOffsetSnapshot(policy=policy, samples=(sample,), invalidated=False)
    reading = _read()
    first = compile_clock_plan(view, reference=reading, dependency=WITH_SET)
    second = compile_clock_plan(view, reference=reading, dependency=WITH_SET)
    expected = check_clock_plan(first, reading=_read(1))
    object.__setattr__(sample, "offset_ns", 999)
    policy.__dict__["drift_bound_ppm"] = 999
    object.__setattr__(view.samples[0], "offset_ns", 9999)
    view.policy.__dict__["drift_bound_ppm"] = 9999
    object.__setattr__(reading, "host_utc_ns", UTC + 999)
    assert (
        first.source_snapshot.samples[0].offset_ns
        == second.source_snapshot.samples[0].offset_ns
        == 7
    )
    assert (
        first.source_snapshot.policy.drift_bound_ppm
        == second.source_snapshot.policy.drift_bound_ppm
        == 0
    )
    assert first.reference.host_utc_ns == second.reference.host_utc_ns == UTC
    object.__setattr__(first.source_snapshot.samples[0], "offset_ns", 123)
    first.source_snapshot.policy.__dict__["drift_bound_ppm"] = 123
    assert second.source_snapshot.samples[0].offset_ns == 7
    assert second.source_snapshot.policy.drift_bound_ppm == 0

    def bomb(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("flat final checker called a projector/model/clock")

    final = _read(1)
    with monkeypatch.context() as patch:
        patch.setattr(ClockOffsetSnapshot, "project", bomb)
        patch.setattr(ClockOffsetSnapshot, "project_bracket", bomb)
        patch.setattr(ClockOffsetPolicy, "model_validate", bomb)
        patch.setattr(time, "time_ns", bomb)
        patch.setattr(time, "monotonic_ns", bomb)
        for name in (
            "source_snapshot",
            "reference",
            "dependency",
            "selected_sample_index",
            "reference_state",
            "reference_reasons",
            "reference_usable_mask",
            "health_age_interval_ns",
        ):
            object.__setattr__(first, name, object())
        assert check_clock_plan(first, reading=final) == expected
        assert check_clock_plan(second, reading=final) == expected
    # A reflectively modified public plan is still untrusted for a future owner.


def test_compilation_has_no_hidden_native_clock_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    view, reference = _view(_sample()), _read()

    def bomb() -> Any:
        pytest.fail("pure compilation read an unrequested native clock")

    with monkeypatch.context() as patch:
        patch.setattr(time, "time_ns", bomb)
        patch.setattr(time, "monotonic_ns", bomb)
        plan = compile_clock_plan(view, reference=reference, dependency=SELECTED)
    assert plan.reference == reference


@pytest.mark.parametrize("failure", [None, 0, 1, 2])
def test_native_read_order_and_exception_identity_no_partial_success(
    failure: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    error = RuntimeError("native clock failure")

    def native(name: str, value: int) -> int:
        slot = len(events)
        events.append(name)
        if slot == failure:
            raise error
        return value

    mono_values = iter((MONO, MONO + 2))

    def monotonic() -> int:
        return native("mono", next(mono_values))

    def utc() -> int:
        return native("utc", UTC)

    def overridden(*_args: Any) -> Any:
        pytest.fail("native bracket dispatched through overridable now method")

    with monkeypatch.context() as patch:
        patch.setattr("trader_domain.clock.time.monotonic_ns", monotonic)
        patch.setattr("trader_domain.clock.time.time_ns", utc)
        patch.setattr(SystemClock, "now_utc_ns", overridden)
        patch.setattr(SystemClock, "monotonic_ns", overridden)
        if failure is None:
            result = SystemClock().read_bracket()
            assert result == ClockBracketRead(
                monotonic_before_ns=MONO, host_utc_ns=UTC, monotonic_after_ns=MONO + 2
            )
        else:
            with pytest.raises(RuntimeError) as caught:
                SystemClock().read_bracket()
            assert caught.value is error
    assert events == ["mono", "utc", "mono"][: 3 if failure is None else failure + 1]


@pytest.mark.parametrize("fault", [0, 1, 2, "reverse"])
def test_invalid_native_values_or_reversed_order_refuse_before_success(
    fault: int | str, monkeypatch: pytest.MonkeyPatch
) -> None:
    values: list[Any] = [MONO, UTC, MONO + 2]
    if fault == "reverse":
        values[2] = MONO - 1
    else:
        assert isinstance(fault, int)
        values[fault] = True
    mono = iter((values[0], values[2]))
    with monkeypatch.context() as patch:
        patch.setattr("trader_domain.clock.time.monotonic_ns", lambda: next(mono))
        patch.setattr("trader_domain.clock.time.time_ns", lambda: values[1])
        with pytest.raises(ValueError if fault == "reverse" else TypeError):
            SystemClock().read_bracket()
