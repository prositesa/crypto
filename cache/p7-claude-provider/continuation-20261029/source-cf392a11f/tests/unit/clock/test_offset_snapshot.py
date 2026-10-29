"""Original clock evidence, detached without reading a clock or changing its rule."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    ManualClock,
    OffsetEstimate,
    OffsetReason,
    OffsetSample,
    utc_datetime_from_ns,
)

UTC = 1_791_504_000 * NS_PER_S
MONO = 7 * NS_PER_S


def sample(*, offset: int = 5 * NS_PER_MS, rtt: int = 2 * NS_PER_MS, age: int = 0) -> OffsetSample:
    return OffsetSample(offset, rtt, NS_PER_MS, UTC - age, MONO - age, UTC // NS_PER_MS)


def snapshot(*samples: OffsetSample, **policy: int) -> ClockOffsetSnapshot:
    return ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(**policy), samples=samples, invalidated=False
    )


def project(view: ClockOffsetSnapshot, age: int = 0) -> OffsetEstimate:
    return view.project(host_utc_ns=UTC + age, monotonic_ns=MONO + age).estimate


def test_export_and_projection_do_not_read_clock_or_alias_originals() -> None:
    class NoRead:
        def now_utc_ns(self) -> int:
            raise AssertionError("snapshot must not read UTC")

        def monotonic_ns(self) -> int:
            raise AssertionError("snapshot must not read monotonic time")

        def now_utc(self) -> datetime:
            raise AssertionError("snapshot must not read datetime")

    policy = ClockOffsetPolicy()
    original = sample()
    estimator = ClockOffsetEstimator(NoRead(), policy)
    estimator.record(original)
    view = estimator.snapshot()
    observed = view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert view.policy == policy
    assert view.policy is not policy
    assert view.samples == (original,)
    assert view.samples[0] is not original
    assert observed.selected_sample is not None
    assert observed.selected_sample == original
    assert observed.selected_sample is not view.samples[0]
    assert (observed.host_utc_ns, observed.monotonic_ns) == (UTC, MONO)
    assert observed.estimate.state is ClockOffsetState.OK
    # Simulate mutation bypasses of frozen objects. Existing outward references
    # must not mutate the exported originals, selected evidence or estimator.
    object.__setattr__(original, "offset_ns", 900 * NS_PER_MS)
    policy.__dict__["offset_alarm_ms"] = 1
    estimator.invalidate()
    assert project(view).state is ClockOffsetState.OK
    assert observed.selected_sample.offset_ns == 5 * NS_PER_MS
    assert estimator.snapshot().invalidated


def test_selected_output_cannot_mutate_snapshot_or_a_later_projection() -> None:
    view = snapshot(sample())
    observed = view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert observed.selected_sample is not None
    object.__setattr__(observed.selected_sample, "offset_ns", 999 * NS_PER_MS)
    assert project(view).offset_ns == 5 * NS_PER_MS
    with pytest.raises(FrozenInstanceError):
        observed.host_utc_ns = 0  # type: ignore[misc]


def test_selection_identifies_original_anchor_and_counts_only_usable_samples() -> None:
    older = sample(offset=10, age=2 * NS_PER_MS)
    newer = sample(offset=11, age=NS_PER_MS)
    slower = sample(offset=12, rtt=4 * NS_PER_MS)
    future = replace(sample(offset=13, rtt=0), anchor_mono_ns=MONO + 1)
    observed = snapshot(older, newer, slower, future).project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert observed.selected_sample == newer
    assert observed.estimate.offset_ns == 11
    assert observed.estimate.samples_held == 4
    assert observed.estimate.samples_usable == 3
    assert observed.estimate.sample_age_ns == NS_PER_MS


@pytest.mark.parametrize(
    ("invalidated", "reason"), [(False, OffsetReason.NO_SAMPLE), (True, OffsetReason.INVALIDATED)]
)
def test_empty_original_state_keeps_its_reason(invalidated: bool, reason: OffsetReason) -> None:
    view = ClockOffsetSnapshot(policy=ClockOffsetPolicy(), samples=(), invalidated=invalidated)
    observed = view.project(host_utc_ns=UTC, monotonic_ns=MONO)
    assert observed.selected_sample is None
    assert observed.estimate.reasons == (reason,)
    assert observed.estimate.samples_usable == observed.estimate.samples_held == 0


@pytest.mark.parametrize(("delta", "usable"), [(0, True), (1, False)])
def test_sample_age_equality_and_one_ns_after(delta: int, usable: bool) -> None:
    view = snapshot(sample(), max_sample_age_s=300, resync_interval_s=300)
    observed = view.project(
        host_utc_ns=UTC + 300 * NS_PER_S + delta,
        monotonic_ns=MONO + 300 * NS_PER_S + delta,
    )
    assert (observed.selected_sample is not None) is usable
    assert observed.estimate.reasons == (
        (OffsetReason.RESYNC_OVERDUE,) if usable else (OffsetReason.SAMPLES_STALE,)
    )


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize(("delta", "usable"), [(0, True), (1, False)])
def test_wall_skew_equality_and_one_ns_after(sign: int, delta: int, usable: bool) -> None:
    observed = snapshot(sample()).project(
        host_utc_ns=UTC + sign * (WALL_CLOCK_ALLOWANCE_NS + delta), monotonic_ns=MONO
    )
    assert (observed.selected_sample is not None) is usable
    if not usable:
        assert observed.estimate.reasons == (OffsetReason.CLOCK_STEPPED,)


def test_mixed_unusable_causes_keep_original_order_and_negative_mono_is_a_step() -> None:
    stale = sample(age=MONO)
    stepped = replace(sample(), anchor_utc_ns=UTC + NS_PER_S)
    view = snapshot(stale, stepped, max_sample_age_s=1, resync_interval_s=1)
    assert project(view).reasons == (OffsetReason.SAMPLES_STALE, OffsetReason.CLOCK_STEPPED)
    assert snapshot(sample()).project(host_utc_ns=UTC, monotonic_ns=-1).estimate.reasons == (
        OffsetReason.CLOCK_STEPPED,
    )


@pytest.mark.parametrize(
    ("offset", "uncertainty", "reason"),
    [
        (500 * NS_PER_MS, NS_PER_MS, OffsetReason.OFFSET_ALARM),
        (499 * NS_PER_MS, NS_PER_MS, OffsetReason.OFFSET_UNRESOLVED),
        (0, 1000 * NS_PER_MS, OffsetReason.UNCERTAINTY_TOO_LARGE),
    ],
)
def test_alarm_and_uncertainty_equalities_preserve_entry_vs_signing_distinction(
    offset: int, uncertainty: int, reason: OffsetReason
) -> None:
    estimate = project(snapshot(replace(sample(offset=offset), uncertainty_ns=uncertainty)))
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert reason in estimate.reasons
    assert estimate.usable_for_signing is (reason is not OffsetReason.UNCERTAINTY_TOO_LARGE)


def test_projection_keeps_current_wall_utc_instead_of_anchored_mono_substitution() -> None:
    original = sample(offset=10 * NS_PER_MS)
    wall_skew = WALL_CLOCK_ALLOWANCE_NS
    observed = snapshot(original).project(host_utc_ns=UTC + wall_skew, monotonic_ns=MONO)
    assert observed.estimate.state is ClockOffsetState.OK
    assert observed.estimate.offset_ns is not None
    corrected = observed.host_utc_ns + observed.estimate.offset_ns
    anchored = original.anchor_utc_ns + original.offset_ns
    assert corrected == anchored + wall_skew


def test_estimator_keeps_read_order_after_read_selection_and_extra_utc_for_signing() -> None:
    class Scripted:
        def __init__(self) -> None:
            self.calls: list[str] = []
            self.utc_reads = 0
            self.estimator = ClockOffsetEstimator(self)
            self.estimator.record(sample(offset=10))

        def monotonic_ns(self) -> int:
            self.calls.append("mono")
            return MONO

        def now_utc_ns(self) -> int:
            self.calls.append("utc")
            self.utc_reads += 1
            if self.utc_reads == 1:
                # The old estimator selects held samples AFTER both clock calls.
                self.estimator.record(sample(offset=20, rtt=0))
            return UTC + self.utc_reads

        def now_utc(self) -> datetime:
            return utc_datetime_from_ns(self.now_utc_ns())

    clock = Scripted()
    assert clock.estimator.corrected_utc_ns() == UTC + 2 + 20
    assert clock.calls == ["mono", "utc", "utc"]
    clock = Scripted()
    assert clock.estimator.signing_timestamp_ms() == (UTC + 2 + 20 - NS_PER_MS) // NS_PER_MS
    assert clock.calls == ["mono", "utc", "utc"]


@given(age=st.integers(0, 1000 * NS_PER_S), skew=st.integers(-30 * NS_PER_MS, 30 * NS_PER_MS))
def test_projection_agrees_with_existing_estimator_at_the_same_explicit_pair(
    age: int, skew: int
) -> None:
    clock = ManualClock(UTC, MONO)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample())
    view = estimator.snapshot()
    clock.advance_ns(age)
    clock.step_utc_ns(skew)
    observed = view.project(host_utc_ns=clock.now_utc_ns(), monotonic_ns=clock.monotonic_ns())
    assert observed.estimate == estimator.estimate()
    if observed.selected_sample is not None:
        assert observed.selected_sample == sample()
        assert observed.estimate.uncertainty_ns == NS_PER_MS + age * 100 // 1_000_000


def test_snapshot_revalidates_bypassed_policy_sample_and_explicit_shape() -> None:
    policy = ClockOffsetPolicy().model_copy(update={"sample_count": True})
    with pytest.raises(ValueError, match="int"):
        ClockOffsetSnapshot(policy=policy, samples=(), invalidated=False)
    policy = ClockOffsetPolicy().model_copy(update={"unknown": 1})
    with pytest.raises(ValueError, match="unknown"):
        ClockOffsetSnapshot(policy=policy, samples=(), invalidated=False)
    original = sample()
    object.__setattr__(original, "rtt_ns", -1)
    with pytest.raises(ValueError, match="never negative"):
        snapshot(original)
    with pytest.raises(ValueError, match="bound"):
        snapshot(sample(), sample(), sample_count=1)
    with pytest.raises(ValueError, match="tuple"):
        ClockOffsetSnapshot(policy=ClockOffsetPolicy(), samples=[], invalidated=False)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="invalidated"):
        ClockOffsetSnapshot(policy=ClockOffsetPolicy(), samples=(sample(),), invalidated=True)
    with pytest.raises(ValueError, match="integer"):
        snapshot().project(host_utc_ns=True, monotonic_ns=MONO)
