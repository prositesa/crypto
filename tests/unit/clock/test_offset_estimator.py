"""Clock offset estimator (BX-DC-10, BX-TIME-01 to 04, BX-CFG-03).

Everything runs on a ``ManualClock`` and a scripted ``FakeTimeSource``: no host clock, no sleeping,
no network. The exchange clock of the fake is exact, so ``true_offset_ns`` is the answer key and
the tests can check the one claim that matters: the true offset always lies inside the interval
``offset +/- uncertainty`` that the estimator reports.
"""

import asyncio
from dataclasses import FrozenInstanceError

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from pydantic import ValidationError

from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    MAX_CONSECUTIVE_FAILURES,
    NS_PER_MS,
    NS_PER_S,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetState,
    ClockOffsetUnavailableError,
    FakeAsyncTimeSource,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
    OffsetReason,
    OffsetSample,
    SampleRejectedError,
    TimeSourceError,
)

# 2026-10-09T00:00:00Z. Tests never read the host clock.
START_NS = 1_791_504_000 * NS_PER_S
START_MONO_NS = 7 * NS_PER_S
ALARM_NS = 500 * NS_PER_MS  # BX-CFG-03 time.offset_alarm_ms, amended from 300 on 2026-10-10
PROPOSED_ALARM_MS = 300  # the original BX-CFG-03 proposal: still a valid value a user may set
RESOLUTION_NS = NS_PER_MS
SYMMETRIC_10MS = FakeProbe(uplink_ns=10 * NS_PER_MS, downlink_ns=10 * NS_PER_MS)


def make(
    true_offset_ns: int,
    probes: tuple[FakeProbe, ...] = (
        FakeProbe(uplink_ns=10 * NS_PER_MS, downlink_ns=10 * NS_PER_MS),
    ),
    policy: ClockOffsetPolicy | None = None,
) -> tuple[ManualClock, FakeTimeSource, ClockOffsetEstimator]:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    source = FakeTimeSource(clock, true_offset_ns=true_offset_ns, probes=probes)
    return clock, source, ClockOffsetEstimator(clock, policy)


def sample_now(clock: ManualClock, offset_ns: int, rtt_ns: int = 10 * NS_PER_MS) -> OffsetSample:
    """A sample anchored at the clock's present instant (as if the probe had just finished)."""
    return OffsetSample(
        offset_ns=offset_ns,
        rtt_ns=rtt_ns,
        uncertainty_ns=(rtt_ns + RESOLUTION_NS + 1) // 2,
        anchor_utc_ns=clock.now_utc_ns(),
        anchor_mono_ns=clock.monotonic_ns(),
        server_time_ms=(clock.now_utc_ns() + offset_ns) // NS_PER_MS,
    )


def sample_exact(clock: ManualClock, offset_ns: int, uncertainty_ns: int) -> OffsetSample:
    """A sample anchored now whose uncertainty is chosen, to test a boundary to the nanosecond."""
    return OffsetSample(
        offset_ns=offset_ns,
        rtt_ns=2 * uncertainty_ns,
        uncertainty_ns=uncertainty_ns,
        anchor_utc_ns=clock.now_utc_ns(),
        anchor_mono_ns=clock.monotonic_ns(),
        server_time_ms=(clock.now_utc_ns() + offset_ns) // NS_PER_MS,
    )


def handshake_probe(handshake_ns: int, request_up_ns: int, request_down_ns: int) -> FakeProbe:
    """A probe on a fresh connection (finding F1): the set-up time (DNS, TCP, TLS) passes inside
    the measured round trip BEFORE the request leaves, so the exchange reads its clock late and
    the midpoint of the round trip lies before the exchange's reading."""
    return FakeProbe(uplink_ns=handshake_ns + request_up_ns, downlink_ns=request_down_ns)


# --- accuracy: the true offset is inside the reported interval ---------------------------------


def test_symmetric_latency_recovers_the_offset_within_the_millisecond_resolution() -> None:
    _clock, source, estimator = make(2_500_123_456)
    report = estimator.measure_round(source)
    estimate = report.estimate
    assert (report.attempted, report.accepted, report.failed, report.rejected) == (8, 8, 0, 0)
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - source.true_offset_ns) <= RESOLUTION_NS // 2


@given(
    uplink_ns=st.integers(min_value=0, max_value=2 * NS_PER_S),
    downlink_ns=st.integers(min_value=0, max_value=2 * NS_PER_S),
    true_offset_ns=st.integers(min_value=-600 * NS_PER_S, max_value=600 * NS_PER_S),
)
def test_true_offset_always_lies_inside_the_reported_uncertainty(
    uplink_ns: int, downlink_ns: int, true_offset_ns: int
) -> None:
    probe = FakeProbe(uplink_ns=uplink_ns, downlink_ns=downlink_ns)
    _clock, source, estimator = make(true_offset_ns, probes=(probe,))
    sample = estimator.measure_once(source)
    assert abs(sample.offset_ns - source.true_offset_ns) <= sample.uncertainty_ns
    estimate = estimator.estimate()
    assert estimate.uncertainty_ns is not None
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - source.true_offset_ns) <= estimate.uncertainty_ns


def test_a_fully_asymmetric_path_is_bounded_by_half_the_round_trip() -> None:
    # All 200 ms of latency on the way up: the exchange read its clock 200 ms after the request
    # left, but the estimator assumes the middle. The error is the whole 100 ms it can be.
    _clock, source, estimator = make(
        0, probes=(FakeProbe(uplink_ns=200 * NS_PER_MS, downlink_ns=0),)
    )
    sample = estimator.measure_once(source)
    error = abs(sample.offset_ns - source.true_offset_ns)
    assert 99 * NS_PER_MS <= error <= sample.uncertainty_ns
    assert sample.uncertainty_ns == (200 * NS_PER_MS + RESOLUTION_NS + 1) // 2


# --- minimum round trip of N -------------------------------------------------------------------


def test_the_sample_with_the_smallest_round_trip_is_used() -> None:
    probes = (
        FakeProbe(uplink_ns=60 * NS_PER_MS, downlink_ns=40 * NS_PER_MS),
        FakeProbe(uplink_ns=15 * NS_PER_MS, downlink_ns=15 * NS_PER_MS),
        FakeProbe(uplink_ns=40 * NS_PER_MS, downlink_ns=40 * NS_PER_MS),
    )
    policy = ClockOffsetPolicy(sample_count=3)
    _clock, source, estimator = make(1_000_000_000, probes=probes, policy=policy)
    estimator.measure_round(source)
    assert estimator.estimate().rtt_ns == 30 * NS_PER_MS
    assert estimator.estimate().samples_usable == 3


def test_on_equal_round_trips_the_newest_sample_wins() -> None:
    probes = (
        FakeProbe(uplink_ns=10 * NS_PER_MS, downlink_ns=10 * NS_PER_MS),
        FakeProbe(
            uplink_ns=10 * NS_PER_MS, downlink_ns=10 * NS_PER_MS, server_jump_ns=50 * NS_PER_MS
        ),
    )
    _clock, source, estimator = make(0, probes=probes, policy=ClockOffsetPolicy(sample_count=2))
    estimator.measure_round(source)
    older, newer = estimator.samples
    assert older.rtt_ns == newer.rtt_ns
    assert newer.offset_ns - older.offset_ns >= 49 * NS_PER_MS
    assert estimator.estimate().offset_ns == newer.offset_ns


def test_only_the_last_n_samples_are_kept() -> None:
    policy = ClockOffsetPolicy(sample_count=4)
    _clock, source, estimator = make(0, policy=policy)
    for _ in range(10):
        estimator.measure_once(source)
    assert len(estimator.samples) == 4
    assert estimator.estimate().samples_held == 4


# --- states ------------------------------------------------------------------------------------


def test_with_no_sample_the_state_is_no_trade() -> None:
    estimate = ClockOffsetEstimator(ManualClock(START_NS)).estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.NO_SAMPLE,)
    assert estimate.offset_ns is None
    assert not estimate.usable_for_signing


def test_a_small_offset_with_a_fresh_sample_is_ok() -> None:
    _clock, source, estimator = make(5 * NS_PER_MS)
    estimator.measure_round(source)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.OK
    assert estimate.reasons == ()
    assert estimate.usable_for_signing


@pytest.mark.parametrize(
    ("offset_ns", "state", "reason"),
    [
        (ALARM_NS, ClockOffsetState.NO_TRADE, OffsetReason.OFFSET_ALARM),
        (-ALARM_NS, ClockOffsetState.NO_TRADE, OffsetReason.OFFSET_ALARM),
        (ALARM_NS - 1, ClockOffsetState.DEGRADED, OffsetReason.OFFSET_NEAR_ALARM),
        (-(ALARM_NS - 1), ClockOffsetState.DEGRADED, OffsetReason.OFFSET_NEAR_ALARM),
        (ALARM_NS // 2, ClockOffsetState.DEGRADED, OffsetReason.OFFSET_NEAR_ALARM),
        (ALARM_NS // 2 - 1, ClockOffsetState.OK, None),
        (0, ClockOffsetState.OK, None),
    ],
)
def test_offset_thresholds_at_the_exact_boundary(
    offset_ns: int, state: ClockOffsetState, reason: OffsetReason | None
) -> None:
    # A sample that is exact (uncertainty 0): the estimate alone decides, as the thresholds say.
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_exact(clock, offset_ns, uncertainty_ns=0))
    estimate = estimator.estimate()
    assert estimate.state is state
    assert estimate.reasons == (() if reason is None else (reason,))


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize(
    ("offset_ns", "uncertainty_ns", "state", "reasons"),
    [
        # |offset| + uncertainty reaches the alarm: the true offset may be at or above it.
        (
            100 * NS_PER_MS,
            ALARM_NS - 100 * NS_PER_MS,
            ClockOffsetState.NO_TRADE,
            (OffsetReason.OFFSET_UNRESOLVED,),
        ),
        (ALARM_NS - 1, 1, ClockOffsetState.NO_TRADE, (OffsetReason.OFFSET_UNRESOLVED,)),
        # the uncertainty alone reaches the alarm (which is also half of the uncertainty cap)
        (
            0,
            ALARM_NS,
            ClockOffsetState.NO_TRADE,
            (OffsetReason.OFFSET_UNRESOLVED, OffsetReason.UNCERTAINTY_ELEVATED),
        ),
        # one nanosecond short of it: the alarm is excluded
        (100 * NS_PER_MS, ALARM_NS - 100 * NS_PER_MS - 1, ClockOffsetState.OK, ()),
        (ALARM_NS - 2, 1, ClockOffsetState.DEGRADED, (OffsetReason.OFFSET_NEAR_ALARM,)),
        (0, ALARM_NS - 1, ClockOffsetState.OK, ()),
        # the estimate alone is already at the alarm: it keeps its own reason
        (ALARM_NS, 5 * NS_PER_MS, ClockOffsetState.NO_TRADE, (OffsetReason.OFFSET_ALARM,)),
    ],
)
def test_the_alarm_is_judged_on_offset_plus_uncertainty(
    sign: int,
    offset_ns: int,
    uncertainty_ns: int,
    state: ClockOffsetState,
    reasons: tuple[OffsetReason, ...],
) -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_exact(clock, sign * offset_ns, uncertainty_ns))
    estimate = estimator.estimate()
    assert estimate.state is state
    assert estimate.reasons == reasons
    assert estimate.max_abs_offset_ns == offset_ns + uncertainty_ns


def test_an_unresolved_alarm_blocks_entries_but_not_a_corrected_timestamp() -> None:
    # Reads and signed requests continue: the correction subtracts the uncertainty (BX-TIME-01).
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    uncertainty_ns = ALARM_NS - 50 * NS_PER_MS  # 450 ms: with 100 ms of offset it reaches 500 ms
    estimator.record(sample_exact(clock, 100 * NS_PER_MS, uncertainty_ns))
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.usable_for_signing
    expected_ns = clock.now_utc_ns() + 100 * NS_PER_MS - uncertainty_ns
    assert estimator.signing_timestamp_ms() == expected_ns // NS_PER_MS


def test_uncertainty_growing_with_age_can_turn_a_resolved_offset_unresolved() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    just_resolved_ns = ALARM_NS - 10 * NS_PER_MS  # 490 ms of offset + 9 ms: 499 ms, under 500
    estimator.record(sample_exact(clock, just_resolved_ns, 9 * NS_PER_MS))
    assert estimator.estimate().state is ClockOffsetState.DEGRADED
    clock.advance_ns(20 * NS_PER_S)  # +2 ms of drift allowance (100 ppm)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_UNRESOLVED,)


def test_the_unresolved_alarm_clears_with_a_better_round() -> None:
    # A coarse probe blocks; a later, tight probe of the same clock resolves it.
    probes = (handshake_probe(300 * NS_PER_MS, 75 * NS_PER_MS, 75 * NS_PER_MS),)
    true_offset_ns = -(ALARM_NS - 60 * NS_PER_MS)  # 60 ms under the alarm
    clock, source, estimator = make(true_offset_ns, probes=probes)
    estimator.measure_round(source)
    assert estimator.estimate().reasons == (OffsetReason.OFFSET_UNRESOLVED,)
    tight = FakeTimeSource(
        clock,
        true_offset_ns=true_offset_ns,
        probes=(FakeProbe(uplink_ns=2 * NS_PER_MS, downlink_ns=2 * NS_PER_MS),),
    )
    estimator.measure_round(tight)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.DEGRADED
    assert estimate.reasons == (OffsetReason.OFFSET_NEAR_ALARM,)


# --- finding F1: a connection set-up inside every probe must not hide the alarm ---------------

HANDSHAKE_NS = 300 * NS_PER_MS
REQUEST_NS = 150 * NS_PER_MS  # the request itself: 75 ms each way


def policy_for(alarm_ms: int) -> ClockOffsetPolicy | None:
    """The default policy when the alarm is the default one, so those rows test the default."""
    return None if alarm_ms * NS_PER_MS == ALARM_NS else ClockOffsetPolicy(offset_alarm_ms=alarm_ms)


# (alarm in ms, true offset in ms), every offset at or beyond the alarm. The first six rows are the
# review scenario under the 300 ms proposal (a user may still set it); the others are the same
# shape scaled to the 500 ms default: the alarm, 50 ms and 120 ms beyond it, on both sides.
HANDSHAKE_CASES = [(PROPOSED_ALARM_MS, ms) for ms in (-420, -350, -300, 300, 350, 420)] + [
    (500, ms) for ms in (-620, -550, -500, 500, 550, 620)
]


@pytest.mark.parametrize(("alarm_ms", "true_ms"), HANDSHAKE_CASES)
def test_a_300_ms_handshake_cannot_hide_an_offset_at_or_beyond_the_alarm(
    alarm_ms: int, true_ms: int
) -> None:
    # The scenario of the review: before the fix, an offset at the 300 ms alarm gave OK and one 120
    # ms beyond it gave DEGRADED (a pass); the 500 ms rows would have read DEGRADED the same way.
    probe = handshake_probe(HANDSHAKE_NS, REQUEST_NS // 2, REQUEST_NS // 2)
    _clock, source, estimator = make(
        true_ms * NS_PER_MS, probes=(probe,), policy=policy_for(alarm_ms)
    )
    report = estimator.measure_round(source)
    estimate = report.estimate
    assert (report.attempted, report.accepted) == (8, 8)
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    assert abs(estimate.offset_ns - source.true_offset_ns) <= estimate.uncertainty_ns
    assert estimate.usable_for_signing


def test_the_handshake_biases_the_offset_toward_exchange_ahead_and_the_bound_still_holds() -> None:
    probe = handshake_probe(HANDSHAKE_NS, REQUEST_NS // 2, REQUEST_NS // 2)
    _clock, source, estimator = make(-300 * NS_PER_MS, probes=(probe,))
    estimator.measure_round(source)
    estimate = estimator.estimate()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    # half of the set-up time, less the half millisecond of the answer's resolution
    assert estimate.offset_ns - source.true_offset_ns >= HANDSHAKE_NS // 2 - NS_PER_MS
    assert estimate.uncertainty_ns == (HANDSHAKE_NS + REQUEST_NS + RESOLUTION_NS + 1) // 2


@given(
    handshake_ns=st.integers(min_value=0, max_value=1 * NS_PER_S),
    request_up_ns=st.integers(min_value=0, max_value=500 * NS_PER_MS),
    request_down_ns=st.integers(min_value=0, max_value=500 * NS_PER_MS),
    true_offset_ns=st.integers(min_value=-1 * NS_PER_S, max_value=1 * NS_PER_S),
    later_ns=st.integers(min_value=0, max_value=800 * NS_PER_S),
)
@example(  # the review scenario scaled to the alarm: 300 ms handshake, 150 ms request, 120 ms past
    handshake_ns=300 * NS_PER_MS,
    request_up_ns=75 * NS_PER_MS,
    request_down_ns=75 * NS_PER_MS,
    true_offset_ns=-(ALARM_NS + 120 * NS_PER_MS),
    later_ns=0,
)
@example(  # and exactly at the alarm
    handshake_ns=300 * NS_PER_MS,
    request_up_ns=75 * NS_PER_MS,
    request_down_ns=75 * NS_PER_MS,
    true_offset_ns=-ALARM_NS,
    later_ns=0,
)
def test_the_state_is_no_trade_whenever_the_true_offset_is_at_or_beyond_the_alarm(
    handshake_ns: int,
    request_up_ns: int,
    request_down_ns: int,
    true_offset_ns: int,
    later_ns: int,
) -> None:
    """DP-HC05 / BX-CFG-03 as a property: no latency shape and no sample age hides the alarm."""
    probe = handshake_probe(handshake_ns, request_up_ns, request_down_ns)
    clock, source, estimator = make(true_offset_ns, probes=(probe,))
    estimator.measure_round(source)
    clock.advance_ns(later_ns)
    if abs(source.true_offset_ns) >= ALARM_NS:
        assert estimator.estimate().state is ClockOffsetState.NO_TRADE


@given(
    handshake_ns=st.integers(min_value=0, max_value=1 * NS_PER_S),
    request_up_ns=st.integers(min_value=0, max_value=500 * NS_PER_MS),
    request_down_ns=st.integers(min_value=0, max_value=500 * NS_PER_MS),
    true_offset_ns=st.integers(min_value=-2 * NS_PER_S, max_value=2 * NS_PER_S),
)
def test_an_offset_alarm_without_a_cause_needs_a_coarse_measurement(
    handshake_ns: int, request_up_ns: int, request_down_ns: int, true_offset_ns: int
) -> None:
    """The block is not arbitrary: an alarm below the true alarm level only ever comes from an
    uncertainty big enough to reach it (|true| + 2 * uncertainty >= alarm)."""
    probe = handshake_probe(handshake_ns, request_up_ns, request_down_ns)
    _clock, source, estimator = make(true_offset_ns, probes=(probe,))
    estimator.measure_round(source)
    estimate = estimator.estimate()
    if OffsetReason.OFFSET_UNRESOLVED in estimate.reasons:
        assert estimate.uncertainty_ns is not None
        assert abs(source.true_offset_ns) + 2 * estimate.uncertainty_ns >= ALARM_NS


def test_an_offset_alarm_blocks_entries_but_not_a_corrected_timestamp() -> None:
    # The Windows Time service on this PC is stopped (BX-TIME-04): minutes of skew are plausible.
    _clock, source, estimator = make(-7 * 60 * NS_PER_S)
    estimator.measure_round(source)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    assert estimate.usable_for_signing
    assert estimator.signing_timestamp_ms() * NS_PER_MS <= source.server_now_ns


def test_uncertainty_at_the_cap_is_no_trade_and_cannot_sign() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_now(clock, 0, rtt_ns=1999 * NS_PER_MS))  # uncertainty 1000 ms
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert OffsetReason.UNCERTAINTY_TOO_LARGE in estimate.reasons
    assert not estimate.usable_for_signing
    with pytest.raises(ClockOffsetUnavailableError):
        estimator.signing_timestamp_ms()
    with pytest.raises(ClockOffsetUnavailableError):
        estimator.corrected_utc_ns()


def test_uncertainty_just_below_the_cap_is_degraded_and_can_sign() -> None:
    # With the alarm out of reach (5 s) only the uncertainty cap is in play.
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy(offset_alarm_ms=5000))
    estimator.record(sample_now(clock, 0, rtt_ns=1998 * NS_PER_MS))  # uncertainty 999.5 ms
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.DEGRADED
    assert estimate.reasons == (OffsetReason.UNCERTAINTY_ELEVATED,)
    assert estimate.usable_for_signing


def test_an_uncertainty_beyond_the_default_alarm_blocks_entries_but_can_still_sign() -> None:
    # 999.5 ms of uncertainty cannot exclude a 500 ms alarm: entries stay blocked (finding F1),
    # while the corrected timestamp, which subtracts the uncertainty, is still produced.
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_now(clock, 0, rtt_ns=1998 * NS_PER_MS))
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (
        OffsetReason.OFFSET_UNRESOLVED,
        OffsetReason.UNCERTAINTY_ELEVATED,
    )
    assert estimate.usable_for_signing


def test_uncertainty_grows_with_the_age_of_the_sample() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    sample = sample_now(clock, 0)
    estimator.record(sample)
    clock.advance_ns(100 * NS_PER_S)
    estimate = estimator.estimate()
    assert estimate.sample_age_ns == 100 * NS_PER_S
    assert estimate.uncertainty_ns == sample.uncertainty_ns + 100 * NS_PER_S * 100 // 1_000_000


def test_a_sample_older_than_the_resync_interval_is_degraded() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_now(clock, 0))
    clock.advance_ns(300 * NS_PER_S - 1)
    assert estimator.estimate().state is ClockOffsetState.OK
    clock.advance_ns(1)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.DEGRADED
    assert estimate.reasons == (OffsetReason.RESYNC_OVERDUE,)


def test_a_sample_older_than_the_maximum_age_is_dropped_and_the_state_is_no_trade() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(sample_now(clock, 0))
    clock.advance_ns(900 * NS_PER_S)
    assert estimator.estimate().state is ClockOffsetState.DEGRADED  # exactly at the maximum age
    clock.advance_ns(1)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.SAMPLES_STALE,)
    assert estimate.offset_ns is None
    assert estimate.samples_held == 1
    assert estimate.samples_usable == 0


def test_a_fresh_round_after_staleness_restores_ok() -> None:
    clock, source, estimator = make(0)
    estimator.measure_round(source)
    clock.advance_ns(1000 * NS_PER_S)
    assert estimator.estimate().state is ClockOffsetState.NO_TRADE
    estimator.measure_round(source)
    assert estimator.estimate().state is ClockOffsetState.OK


# --- clock steps, sleep and invalidation -------------------------------------------------------


def test_a_wall_clock_step_after_the_sample_invalidates_it() -> None:
    clock, source, estimator = make(0)
    estimator.measure_once(source)
    clock.advance_ns(10 * NS_PER_S)
    allowance = WALL_CLOCK_ALLOWANCE_NS + 10 * NS_PER_S * DEFAULT_DRIFT_BOUND_PPM // 1_000_000
    clock.step_utc_ns(allowance)
    assert estimator.estimate().state is not ClockOffsetState.NO_TRADE  # inside the allowance
    clock.step_utc_ns(1)
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.CLOCK_STEPPED,)
    assert not estimate.usable_for_signing


def test_a_backward_step_is_caught_too() -> None:
    clock, source, estimator = make(0)
    estimator.measure_round(source)
    clock.step_utc_ns(-5 * NS_PER_S)
    assert estimator.estimate().reasons == (OffsetReason.CLOCK_STEPPED,)


def test_a_sleep_the_monotonic_clock_did_not_count_looks_like_a_step() -> None:
    # Resume after an hour asleep: the wall clock moved, the monotonic reading did not.
    clock, source, estimator = make(0)
    estimator.measure_round(source)
    source.host_sleeps(3600 * NS_PER_S)
    assert source.true_offset_ns == 0
    stale = estimator.estimate()
    assert stale.state is ClockOffsetState.NO_TRADE
    assert stale.reasons == (OffsetReason.CLOCK_STEPPED,)
    estimator.measure_round(source)
    assert estimator.estimate().state is ClockOffsetState.OK
    assert clock.now_utc_ns() > START_NS


def test_a_real_wall_clock_step_discards_old_samples_and_a_new_round_sees_the_new_offset() -> None:
    clock, source, estimator = make(0)
    estimator.measure_round(source)
    clock.step_utc_ns(3600 * NS_PER_S)  # the host clock is now an hour ahead of the exchange
    assert estimator.estimate().reasons == (OffsetReason.CLOCK_STEPPED,)
    estimator.measure_round(source)
    estimate = estimator.estimate()
    assert estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - source.true_offset_ns) <= (estimate.uncertainty_ns or 0)


def test_a_step_during_a_probe_rejects_the_sample() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)

    class SteppingSource:
        def server_time_ms(self) -> int:
            clock.advance_ns(10 * NS_PER_MS)
            clock.step_utc_ns(5 * NS_PER_S)
            return (clock.now_utc_ns() + 5 * NS_PER_S) // NS_PER_MS

    with pytest.raises(SampleRejectedError) as raised:
        estimator.measure_once(SteppingSource())
    assert raised.value.reason is OffsetReason.CLOCK_STEPPED
    assert estimator.samples == ()


def test_invalidate_forgets_everything_until_the_next_good_probe() -> None:
    _clock, source, estimator = make(0)
    estimator.measure_round(source)
    estimator.invalidate()
    estimate = estimator.estimate()
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.INVALIDATED,)
    assert estimator.samples == ()
    estimator.measure_once(source)
    assert estimator.estimate().state is ClockOffsetState.OK


def test_a_monotonic_clock_that_went_backwards_makes_the_sample_unusable() -> None:
    later = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS + 100 * NS_PER_S)
    estimator = ClockOffsetEstimator(later)
    estimator.record(sample_now(later, 0))
    # A different clock object with an earlier monotonic origin (a restarted clock source).
    earlier = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator._clock = earlier
    assert estimator.estimate().reasons == (OffsetReason.CLOCK_STEPPED,)


# --- failures and bad answers ------------------------------------------------------------------


def test_a_round_stops_after_consecutive_failures() -> None:
    probes = (FakeProbe(uplink_ns=NS_PER_MS, fail=True),)
    _clock, source, estimator = make(0, probes=probes)
    report = estimator.measure_round(source)
    assert (report.attempted, report.accepted, report.failed) == (
        MAX_CONSECUTIVE_FAILURES,
        0,
        MAX_CONSECUTIVE_FAILURES,
    )
    assert report.estimate.state is ClockOffsetState.NO_TRADE
    assert report.estimate.reasons == (OffsetReason.NO_SAMPLE,)


def test_a_source_that_asks_to_stop_ends_the_round_at_once() -> None:
    probes = (FakeProbe(fail=True, abort_round=True),)
    _clock, source, estimator = make(0, probes=probes)
    report = estimator.measure_round(source)
    assert (report.attempted, report.failed) == (1, 1)
    assert source.calls == 1


def test_an_isolated_failure_does_not_stop_the_round() -> None:
    ok = FakeProbe(uplink_ns=NS_PER_MS, downlink_ns=NS_PER_MS)
    probes = (ok, FakeProbe(fail=True), ok)
    _clock, source, estimator = make(0, probes=probes)
    report = estimator.measure_round(source)
    assert (report.attempted, report.accepted, report.failed) == (8, 7, 1)
    assert report.estimate.state is ClockOffsetState.OK


@pytest.mark.parametrize("answer", [0, -5, True])
def test_an_unusable_exchange_answer_is_rejected_and_not_held(answer: int) -> None:
    probes = (FakeProbe(reported_ms=answer),)
    _clock, source, estimator = make(0, probes=probes)
    with pytest.raises(SampleRejectedError) as raised:
        estimator.measure_once(source)
    assert raised.value.reason is OffsetReason.SERVER_TIME_INVALID
    assert estimator.samples == ()
    report = estimator.measure_round(source)
    assert (report.accepted, report.rejected) == (0, 8)


def test_a_source_error_propagates_from_measure_once() -> None:
    _clock, source, estimator = make(0, probes=(FakeProbe(fail=True),))
    with pytest.raises(TimeSourceError):
        estimator.measure_once(source)


def test_the_monotonic_clock_going_backwards_inside_a_probe_is_rejected() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock)

    class RewindingSource:
        def server_time_ms(self) -> int:
            clock._monotonic_ns -= 1  # only a broken clock does this
            return clock.now_utc_ns() // NS_PER_MS

    with pytest.raises(SampleRejectedError) as raised:
        estimator.measure_once(RewindingSource())
    assert raised.value.reason is OffsetReason.RTT_NEGATIVE


# --- the asynchronous path ---------------------------------------------------------------------


def test_the_async_round_gives_the_same_answer_as_the_sync_round() -> None:
    _clock_a, source_a, sync_estimator = make(123_456_789)
    _clock_b, source_b, async_estimator = make(123_456_789)
    sync_report = sync_estimator.measure_round(source_a)
    async_report = asyncio.run(async_estimator.measure_round_async(FakeAsyncTimeSource(source_b)))
    assert async_report == sync_report
    assert async_estimator.samples == sync_estimator.samples


def test_the_async_round_counts_failures_like_the_sync_round() -> None:
    probes = (FakeProbe(fail=True),)
    _clock, source, estimator = make(0, probes=probes)
    report = asyncio.run(estimator.measure_round_async(FakeAsyncTimeSource(source)))
    assert (report.attempted, report.failed) == (MAX_CONSECUTIVE_FAILURES, MAX_CONSECUTIVE_FAILURES)


# --- corrected time and signing ----------------------------------------------------------------


def test_without_a_sample_nothing_is_signed_with_an_unknown_clock() -> None:
    estimator = ClockOffsetEstimator(ManualClock(START_NS))
    with pytest.raises(ClockOffsetUnavailableError, match="NO_SAMPLE"):
        estimator.signing_timestamp_ms()
    with pytest.raises(ClockOffsetUnavailableError, match="NO_SAMPLE"):
        estimator.corrected_utc_ns()


@given(
    uplink_ns=st.integers(min_value=0, max_value=1 * NS_PER_S),
    downlink_ns=st.integers(min_value=0, max_value=1 * NS_PER_S),
    true_offset_ns=st.integers(min_value=-600 * NS_PER_S, max_value=600 * NS_PER_S),
    later_ns=st.integers(min_value=0, max_value=800 * NS_PER_S),
)
def test_a_signing_timestamp_is_never_ahead_of_the_exchange(
    uplink_ns: int, downlink_ns: int, true_offset_ns: int, later_ns: int
) -> None:
    probe = FakeProbe(uplink_ns=uplink_ns, downlink_ns=downlink_ns)
    clock, source, estimator = make(true_offset_ns, probes=(probe,))
    estimator.measure_once(source)
    clock.advance_ns(later_ns)
    if not estimator.estimate().usable_for_signing:
        with pytest.raises(ClockOffsetUnavailableError):
            estimator.signing_timestamp_ms()
        return
    corrected = estimator.corrected_utc_ns()
    uncertainty = estimator.estimate().uncertainty_ns
    assert uncertainty is not None
    assert abs(corrected - source.server_now_ns) <= uncertainty
    assert estimator.signing_timestamp_ms() * NS_PER_MS <= source.server_now_ns


# --- policy and sample validation --------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"sample_count": 0},
        {"sample_count": 65},
        {"offset_alarm_ms": 0},
        {"resync_interval_s": -1},
        {"max_uncertainty_ms": 0},
        {"degraded_fraction": 0.0},
        {"degraded_fraction": 1.0},
        {"degraded_fraction": float("nan")},
        {"drift_bound_ppm": -1},
        {"resync_interval_s": 600, "max_sample_age_s": 599},
        {"sample_count": 8.0},
        {"offset_alarm_ms": True},
        {"unknown_key": 1},
    ],
)
def test_the_policy_refuses_nonsense(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ClockOffsetPolicy(**bad)  # type: ignore[arg-type]


def test_the_policy_defaults_are_the_documented_keys() -> None:
    policy = ClockOffsetPolicy()
    # BX-CFG-03; the alarm was proposed as 300 and amended to 500 on 2026-10-10
    assert (policy.offset_alarm_ms, policy.resync_interval_s) == (500, 300)
    assert policy.max_sample_age_s >= policy.resync_interval_s


def test_the_policy_is_frozen() -> None:
    with pytest.raises(ValidationError):
        ClockOffsetPolicy().offset_alarm_ms = 1  # type: ignore[misc]


def test_a_custom_policy_moves_the_boundaries() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    estimator = ClockOffsetEstimator(clock, ClockOffsetPolicy(offset_alarm_ms=1000))
    estimator.record(sample_exact(clock, 999 * NS_PER_MS, uncertainty_ns=NS_PER_MS - 1))
    assert estimator.estimate().state is ClockOffsetState.DEGRADED  # 999 ms + 0.999999 ms
    estimator.record(sample_exact(clock, 1000 * NS_PER_MS, uncertainty_ns=0))
    assert estimator.estimate().state is ClockOffsetState.NO_TRADE


@pytest.mark.parametrize(
    "fields",
    [
        {"offset_ns": 1.5},
        {"rtt_ns": -1},
        {"uncertainty_ns": -1},
        {"anchor_mono_ns": -1},
        {"server_time_ms": 0},
        {"server_time_ms": True},
    ],
)
def test_an_offset_sample_that_no_probe_could_produce_is_refused(fields: dict[str, object]) -> None:
    good = {
        "offset_ns": 0,
        "rtt_ns": 1,
        "uncertainty_ns": 1,
        "anchor_utc_ns": 1,
        "anchor_mono_ns": 0,
        "server_time_ms": 1,
    }
    with pytest.raises(ValueError, match=r"int|never negative|positive"):
        OffsetSample(**{**good, **fields})  # type: ignore[arg-type]


def test_estimates_and_samples_are_immutable() -> None:
    clock, source, estimator = make(0)
    estimator.measure_once(source)
    with pytest.raises(FrozenInstanceError):
        estimator.samples[0].offset_ns = 1  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        estimator.estimate().state = ClockOffsetState.OK  # type: ignore[misc]
    assert clock.now_utc_ns() > START_NS


# --- the fake itself ---------------------------------------------------------------------------


def test_the_fake_exchange_clock_is_independent_of_the_host_wall_clock() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)
    source = FakeTimeSource(clock, true_offset_ns=1_000)
    assert source.true_offset_ns == 1_000
    clock.step_utc_ns(500)
    assert source.true_offset_ns == 500
    clock.advance_ns(NS_PER_S)
    assert source.true_offset_ns == 500


def test_the_fake_refuses_an_empty_script_and_repeats_the_last_probe() -> None:
    clock = ManualClock(START_NS)
    with pytest.raises(ValueError, match="at least one probe"):
        FakeTimeSource(clock, true_offset_ns=0, probes=())
    source = FakeTimeSource(
        clock,
        true_offset_ns=0,
        probes=(FakeProbe(uplink_ns=NS_PER_MS), FakeProbe(uplink_ns=NS_PER_S)),
    )
    for _ in range(3):
        source.server_time_ms()
    assert source.calls == 3
    assert clock.monotonic_ns() == NS_PER_MS + 2 * NS_PER_S


def test_manual_clock_step_moves_only_the_wall_clock() -> None:
    clock = ManualClock(START_NS, start_monotonic_ns=5)
    clock.step_utc_ns(-NS_PER_S)
    assert (clock.now_utc_ns(), clock.monotonic_ns()) == (START_NS - NS_PER_S, 5)
    clock.step_utc_ns(2 * NS_PER_S)
    assert (clock.now_utc_ns(), clock.monotonic_ns()) == (START_NS + NS_PER_S, 5)
