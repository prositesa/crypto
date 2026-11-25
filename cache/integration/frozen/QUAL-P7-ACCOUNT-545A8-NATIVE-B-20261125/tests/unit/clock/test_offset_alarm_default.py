"""The default clock alarm (BX-CFG-03 ``time.offset_alarm_ms``) on the slow link of the user's PC.

Facts typed in from the measurement of 2026-10-10 (public endpoint, no key, from the user's PC):
the shortest round trip to ``fapi.binance.com`` ``GET /fapi/v1/time`` is 291 ms, and the sound
bound on the offset (exchange minus PC) over 24 probes was +11 ms to +302 ms. The estimator judges
the alarm on ``|offset| + uncertainty`` and the uncertainty of such a link is about 146 ms, so the
proposed 300 ms alarm could not exclude that bound (302 ms) and the state could not be OK. The
default is 500 ms. These tests run the estimator on those numbers, on bad offsets and on the exact
boundary, so a change of the default or of the boundary rule fails here.
"""

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from trader_domain.clock import (
    DEFAULT_OFFSET_ALARM_MS,
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetState,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
    OffsetEstimate,
    OffsetReason,
    OffsetSample,
)

# 2026-10-09T00:00:00Z. Tests never read the host clock.
START_NS = 1_791_504_000 * NS_PER_S
START_MONO_NS = 7 * NS_PER_S
DEFAULT_ALARM_MS = 500  # typed here, not read back from the code, so a changed default fails
ALARM_NS = DEFAULT_ALARM_MS * NS_PER_MS
PROPOSED_ALARM_MS = 300  # the BX-CFG-03 proposal that the measurement outgrew

# The measurement of fact 1 and fact 2.
LINK_RTT_NS = 291 * NS_PER_MS
BOUND_LOW_NS = 11 * NS_PER_MS
BOUND_HIGH_NS = 302 * NS_PER_MS
LINK_HALF_WIDTH_NS = (BOUND_HIGH_NS - BOUND_LOW_NS) // 2  # 145.5 ms
LINK_CENTRE_NS = (BOUND_HIGH_NS + BOUND_LOW_NS) // 2  # 156.5 ms
UPLINK_NS = 145 * NS_PER_MS  # a scripted path with that round trip: 145 ms up, 146 ms down
DOWNLINK_NS = 146 * NS_PER_MS
TRUE_OFFSET_NS = 156 * NS_PER_MS  # with that path the estimator's own bound is +10 to +302 ms
BAD_OFFSET_NS = 600 * NS_PER_MS
LAST_PING_OFFSET_NS = 164 * NS_PER_MS  # what the user's last ping printed: +164 ms, +/-171 ms
LAST_PING_UNCERTAINTY_NS = 171 * NS_PER_MS
LAST_PING_RTT_NS = 341 * NS_PER_MS  # a fresh connection per probe adds about 45 ms to the 291 ms


def new_clock() -> ManualClock:
    return ManualClock(START_NS, start_monotonic_ns=START_MONO_NS)


def sample_for(
    clock: ManualClock, offset_ns: int, uncertainty_ns: int, rtt_ns: int = LINK_RTT_NS
) -> OffsetSample:
    """A sample anchored now whose bound on the true offset is offset +/- uncertainty exactly."""
    return OffsetSample(
        offset_ns=offset_ns,
        rtt_ns=rtt_ns,
        uncertainty_ns=uncertainty_ns,
        anchor_utc_ns=clock.now_utc_ns(),
        anchor_mono_ns=clock.monotonic_ns(),
        server_time_ms=(clock.now_utc_ns() + offset_ns) // NS_PER_MS,
    )


def estimate_of(
    offset_ns: int,
    uncertainty_ns: int,
    policy: ClockOffsetPolicy | None = None,
    rtt_ns: int = LINK_RTT_NS,
) -> OffsetEstimate:
    """The estimator's answer for one fresh sample with exactly this bound."""
    clock = new_clock()
    estimator = ClockOffsetEstimator(clock, policy)
    estimator.record(sample_for(clock, offset_ns, uncertainty_ns, rtt_ns))
    return estimator.estimate()


def round_on_the_slow_link(
    true_offset_ns: int, policy: ClockOffsetPolicy | None = None
) -> OffsetEstimate:
    """A whole default round (8 probes) of the 291 ms link through the scripted exchange clock."""
    clock = new_clock()
    probe = FakeProbe(uplink_ns=UPLINK_NS, downlink_ns=DOWNLINK_NS)
    source = FakeTimeSource(clock, true_offset_ns=true_offset_ns, probes=(probe,))
    estimator = ClockOffsetEstimator(clock, policy)
    estimator.measure_round(source)
    return estimator.estimate()


# --- the default itself -------------------------------------------------------------------------


def test_the_default_alarm_is_500_ms() -> None:
    assert DEFAULT_OFFSET_ALARM_MS == DEFAULT_ALARM_MS
    assert ClockOffsetPolicy().offset_alarm_ms == DEFAULT_ALARM_MS


@pytest.mark.parametrize("alarm_ms", [1, PROPOSED_ALARM_MS, 5000])
def test_a_user_can_still_set_any_positive_alarm(alarm_ms: int) -> None:
    assert ClockOffsetPolicy(offset_alarm_ms=alarm_ms).offset_alarm_ms == alarm_ms


# --- the real numbers of the slow link ---------------------------------------------------------


def test_the_measured_bound_of_the_slow_link_is_ok_under_the_default() -> None:
    estimate = estimate_of(LINK_CENTRE_NS, LINK_HALF_WIDTH_NS)
    assert estimate.max_abs_offset_ns == BOUND_HIGH_NS  # the bound reaches 302 ms, not the alarm
    assert estimate.state is ClockOffsetState.OK
    assert estimate.reasons == ()
    assert estimate.usable_for_signing


def test_the_same_bound_could_not_be_ok_at_the_proposed_300_ms() -> None:
    # The premise of the change, and proof that the test above can fail: 302 ms reaches 300 ms.
    estimate = estimate_of(
        LINK_CENTRE_NS, LINK_HALF_WIDTH_NS, ClockOffsetPolicy(offset_alarm_ms=PROPOSED_ALARM_MS)
    )
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_UNRESOLVED,)


def test_the_last_ping_of_the_user_is_ok_under_the_default_and_was_blocked_at_300() -> None:
    # +164 ms, +/-171 ms (a fresh connection per probe): OFFSET_UNRESOLVED at 300 ms, 335 ms worst.
    estimate = estimate_of(LAST_PING_OFFSET_NS, LAST_PING_UNCERTAINTY_NS, rtt_ns=LAST_PING_RTT_NS)
    assert estimate.state is ClockOffsetState.OK
    assert estimate.reasons == ()
    proposed = ClockOffsetPolicy(offset_alarm_ms=PROPOSED_ALARM_MS)
    blocked = estimate_of(
        LAST_PING_OFFSET_NS, LAST_PING_UNCERTAINTY_NS, proposed, rtt_ns=LAST_PING_RTT_NS
    )
    assert blocked.state is ClockOffsetState.NO_TRADE
    assert blocked.reasons == (OffsetReason.OFFSET_UNRESOLVED,)


def test_a_whole_round_on_the_slow_link_is_ok_under_the_default() -> None:
    estimate = round_on_the_slow_link(TRUE_OFFSET_NS)
    assert estimate.rtt_ns == LINK_RTT_NS
    assert estimate.samples_usable == 8
    assert estimate.state is ClockOffsetState.OK
    assert estimate.reasons == ()
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    assert abs(estimate.offset_ns - TRUE_OFFSET_NS) <= estimate.uncertainty_ns  # the bound is sound


def test_a_whole_round_on_the_slow_link_at_300_ms_is_the_blocked_state_of_the_user() -> None:
    estimate = round_on_the_slow_link(
        TRUE_OFFSET_NS, ClockOffsetPolicy(offset_alarm_ms=PROPOSED_ALARM_MS)
    )
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_UNRESOLVED,)


@pytest.mark.parametrize(
    ("true_ms", "state", "reasons"),
    [
        (0, ClockOffsetState.OK, ()),
        (249, ClockOffsetState.OK, ()),  # under half the alarm
        (250, ClockOffsetState.DEGRADED, (OffsetReason.OFFSET_NEAR_ALARM,)),  # half the alarm
        (353, ClockOffsetState.DEGRADED, (OffsetReason.OFFSET_NEAR_ALARM,)),  # bound 499 ms
        (354, ClockOffsetState.NO_TRADE, (OffsetReason.OFFSET_UNRESOLVED,)),  # bound 500 ms
        (499, ClockOffsetState.NO_TRADE, (OffsetReason.OFFSET_UNRESOLVED,)),
        (500, ClockOffsetState.NO_TRADE, (OffsetReason.OFFSET_ALARM,)),
    ],
)
@pytest.mark.parametrize("sign", [1, -1])
def test_what_the_slow_link_can_prove_with_the_default_alarm(
    sign: int, true_ms: int, state: ClockOffsetState, reasons: tuple[OffsetReason, ...]
) -> None:
    estimate = round_on_the_slow_link(sign * true_ms * NS_PER_MS)
    assert estimate.state is state
    assert estimate.reasons == reasons


# --- a really bad clock is still blocked --------------------------------------------------------


@pytest.mark.parametrize("sign", [1, -1])
def test_a_clock_600_ms_off_is_still_no_trade_on_the_slow_link(sign: int) -> None:
    estimate = round_on_the_slow_link(sign * BAD_OFFSET_NS)
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    assert estimate.usable_for_signing  # reads continue: the correction absorbs the skew


@pytest.mark.parametrize("sign", [1, -1])
def test_a_clock_600_ms_off_is_still_no_trade_with_a_tight_measurement(sign: int) -> None:
    estimate = estimate_of(sign * BAD_OFFSET_NS, 5 * NS_PER_MS, rtt_ns=10 * NS_PER_MS)
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_ALARM,)


# --- equality blocks ----------------------------------------------------------------------------


@pytest.mark.parametrize("sign", [1, -1])
def test_an_estimate_exactly_at_the_alarm_blocks_and_one_nanosecond_less_does_not(
    sign: int,
) -> None:
    at_the_alarm = estimate_of(sign * ALARM_NS, 0)
    assert at_the_alarm.state is ClockOffsetState.NO_TRADE
    assert at_the_alarm.reasons == (OffsetReason.OFFSET_ALARM,)
    just_under = estimate_of(sign * (ALARM_NS - 1), 0)
    assert just_under.state is ClockOffsetState.DEGRADED
    assert just_under.reasons == (OffsetReason.OFFSET_NEAR_ALARM,)


@pytest.mark.parametrize("sign", [1, -1])
def test_a_bound_exactly_at_the_alarm_blocks_and_one_nanosecond_less_does_not(sign: int) -> None:
    on_the_edge = ALARM_NS - LINK_HALF_WIDTH_NS  # |offset| + 145.5 ms == 500 ms exactly
    blocked = estimate_of(sign * on_the_edge, LINK_HALF_WIDTH_NS)
    assert blocked.max_abs_offset_ns == ALARM_NS
    assert blocked.state is ClockOffsetState.NO_TRADE
    assert blocked.reasons == (OffsetReason.OFFSET_UNRESOLVED,)
    allowed = estimate_of(sign * (on_the_edge - 1), LINK_HALF_WIDTH_NS)
    assert allowed.max_abs_offset_ns == ALARM_NS - 1
    assert allowed.state is ClockOffsetState.DEGRADED
    assert allowed.reasons == (OffsetReason.OFFSET_NEAR_ALARM,)


@given(offset_ns=st.integers(min_value=-NS_PER_S, max_value=NS_PER_S))
@example(offset_ns=ALARM_NS - LINK_HALF_WIDTH_NS)
@example(offset_ns=ALARM_NS - LINK_HALF_WIDTH_NS - 1)
@example(offset_ns=-(ALARM_NS - LINK_HALF_WIDTH_NS))
@example(offset_ns=-(ALARM_NS - LINK_HALF_WIDTH_NS - 1))
@example(offset_ns=ALARM_NS)
@example(offset_ns=-ALARM_NS)
def test_on_the_slow_link_entries_are_blocked_exactly_when_the_bound_reaches_the_alarm(
    offset_ns: int,
) -> None:
    estimate = estimate_of(offset_ns, LINK_HALF_WIDTH_NS)
    reaches_the_alarm = abs(offset_ns) + LINK_HALF_WIDTH_NS >= ALARM_NS
    assert (estimate.state is ClockOffsetState.NO_TRADE) is reaches_the_alarm
