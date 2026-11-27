"""Clock offset measured from ``GET /fapi/v1/time`` with the minimum-RTT method (BX-DC-10).

Facts used, typed here independently of the code: a signed request needs ``timestamp`` and is
refused with ``-1021`` if it is 1000 ms or more ahead of the exchange or older than ``recvWindow``
(BX-TIME-01, BX-TIME-02); the Windows Time service was stopped on the user's PC (BX-TIME-04), so a
skewed host clock is the normal case, not the exception; an offset of 500 ms or more blocks new
intents (BX-CFG-03, amended from the proposed 300 ms on 2026-10-10).

The exchange clock and the host clock are two readings of one ``ManualClock`` plus a chosen skew,
and the transport takes exactly the scripted uplink and downlink time, so every number is exact.
"""

import asyncio

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import ScriptedRig, scripted_rig, small_policy
from tests.unit.binance_read.scripted import fault, query_of, response
from trader.adapters.base.transport import (
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    TransportFault,
)
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ClockOffsetState,
    OffsetEstimate,
    OffsetReason,
)
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

ACCOUNT_CONFIG = "/fapi/v1/accountConfig"
TIME = "/fapi/v1/time"
ALARM_MS = 500
PROPOSED_ALARM_MS = 300  # the original BX-CFG-03 proposal: still a valid value a user may set


def _policy(alarm_ms: int) -> ClockOffsetPolicy:
    """The rig's small policy with another alarm."""
    return ClockOffsetPolicy(sample_count=small_policy().sample_count, offset_alarm_ms=alarm_ms)


def exchange_ms_at(rig: ScriptedRig, host_utc_ns: int) -> int:
    """The exchange clock (host plus the scripted skew) in milliseconds."""
    return (host_utc_ns + rig.transport.server_offset_ns) // NS_PER_MS


def test_a_symmetric_round_trip_measures_the_skew_within_the_resolution() -> None:
    rig = scripted_rig(uplink_ms=10, downlink_ms=10, server_offset_ms=3_000)
    estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
    assert estimate.rtt_ns == 20 * NS_PER_MS
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - 3_000 * NS_PER_MS) <= 1 * NS_PER_MS
    assert estimate.samples_usable == 3
    assert estimate.uncertainty_ns is not None
    assert estimate.uncertainty_ns <= 11 * NS_PER_MS
    assert len(rig.transport.requests) == 3


def test_the_probe_with_the_smallest_round_trip_is_used() -> None:
    rig = scripted_rig(server_offset_ms=2_000)
    rig.transport.latency_script = [
        (100 * NS_PER_MS, 400 * NS_PER_MS),  # rtt 500, lopsided: its offset is off by 150 ms
        (10 * NS_PER_MS, 10 * NS_PER_MS),  # rtt 20: the best
        (300 * NS_PER_MS, 50 * NS_PER_MS),  # rtt 350, lopsided the other way
    ]
    estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
    assert estimate.rtt_ns == 20 * NS_PER_MS
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - 2_000 * NS_PER_MS) <= 1 * NS_PER_MS
    assert estimate.samples_usable == 3


def test_the_true_offset_always_lies_within_the_reported_uncertainty() -> None:
    for uplink, downlink in [(5, 90), (90, 5), (40, 40), (1, 1), (200, 3)]:
        rig = scripted_rig(uplink_ms=uplink, downlink_ms=downlink, server_offset_ms=-4_321)
        estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
        assert estimate.offset_ns is not None
        assert estimate.uncertainty_ns is not None
        assert abs(estimate.offset_ns - (-4_321) * NS_PER_MS) <= estimate.uncertainty_ns


@pytest.mark.parametrize("skew_ms", [3_000, -6_000, 1_500, -250])
def test_a_signed_timestamp_is_corrected_and_never_ahead_of_the_exchange(skew_ms: int) -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=skew_ms)
        adapter = rig.adapter()
        await adapter.server_time_offset()
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        rig.clock.advance_ns(40 * 1_000_000_000)
        await adapter.account_config()
        request = rig.transport.requests[-1]
        timestamp = int(query_of(request)["timestamp"])
        sent_at = rig.transport.sent_at_utc_ns[-1]
        exchange_now = exchange_ms_at(rig, sent_at)
        assert timestamp <= exchange_now  # BX-TIME-01: never ahead of the exchange
        assert timestamp > exchange_now - 5_000  # and well inside the recvWindow

    asyncio.run(scenario())


def test_an_uncorrected_host_clock_would_have_been_refused() -> None:
    """Why the correction exists: with the PC 6 s behind, raw host time is outside the window."""
    rig = scripted_rig(server_offset_ms=6_000)
    host_ms = rig.clock.now_utc_ns() // NS_PER_MS
    assert exchange_ms_at(rig, rig.clock.now_utc_ns()) - host_ms > 5_000


def test_an_offset_at_the_alarm_blocks_new_intents_but_signing_still_works() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=ALARM_MS)
        adapter = rig.adapter()
        estimate = await adapter.server_time_offset()
        assert estimate.state is ClockOffsetState.NO_TRADE
        assert OffsetReason.OFFSET_ALARM in estimate.reasons
        assert estimate.usable_for_signing  # the correction absorbs the offset
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


def test_an_offset_below_the_alarm_is_not_an_alarm() -> None:
    rig = scripted_rig(server_offset_ms=ALARM_MS - 100)
    estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
    assert OffsetReason.OFFSET_ALARM not in estimate.reasons
    assert estimate.state is not ClockOffsetState.NO_TRADE  # a tight probe resolves 400 ms


# (alarm in ms or None for the default policy, skew in ms), every skew at or beyond the alarm: the
# review scenario under the 300 ms proposal and the same shape scaled to the 500 ms default.
SETUP_CASES = [(PROPOSED_ALARM_MS, ms) for ms in (-420, -350, -300, 300, 350, 420)] + [
    (None, ms) for ms in (-620, -550, -500, 500, 550, 620)
]


@pytest.mark.parametrize(("alarm_ms", "skew_ms"), SETUP_CASES)
def test_a_connection_set_up_inside_every_probe_cannot_hide_an_alarm(
    alarm_ms: int | None, skew_ms: int
) -> None:
    """Review finding F1 through the real adapter: every probe opens a fresh connection, so the
    round trip holds the set-up time (here 300 ms) before the exchange reads its clock, plus 75 ms
    each way for the request. Before the fix, an offset at the 300 ms alarm read OK and one 120 ms
    beyond it read DEGRADED; the 500 ms rows would have read DEGRADED the same way."""

    async def scenario() -> None:
        rig = scripted_rig(uplink_ms=300 + 75, downlink_ms=75, server_offset_ms=skew_ms)
        policy = small_policy() if alarm_ms is None else _policy(alarm_ms)
        adapter = rig.adapter(clock_policy=policy)
        estimate = await adapter.server_time_offset()
        assert estimate.state is ClockOffsetState.NO_TRADE
        assert estimate.offset_ns is not None
        assert estimate.uncertainty_ns is not None
        assert abs(estimate.offset_ns - skew_ms * NS_PER_MS) <= estimate.uncertainty_ns
        assert estimate.usable_for_signing  # reads continue: the correction absorbs the skew
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


def test_an_unresolved_alarm_is_named_by_its_own_reason() -> None:
    rig = scripted_rig(uplink_ms=375, downlink_ms=75, server_offset_ms=-(ALARM_MS - 60))
    estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
    assert estimate.reasons == (OffsetReason.OFFSET_UNRESOLVED,)
    assert estimate.max_abs_offset_ns is not None
    assert estimate.max_abs_offset_ns >= ALARM_MS * NS_PER_MS


SLOW_LINK_UPLINK_MS = 145
SLOW_LINK_DOWNLINK_MS = 146
"""The shortest round trip from the user's PC to ``fapi`` was 291 ms (2026-10-10, public)."""
USER_PC_SKEW_MS = 156
"""The exchange clock ahead of the user's PC: the bound over 24 probes was +11 to +302 ms."""


def _slow_link_estimate(skew_ms: int, alarm_ms: int | None = None) -> OffsetEstimate:
    rig = scripted_rig(
        uplink_ms=SLOW_LINK_UPLINK_MS, downlink_ms=SLOW_LINK_DOWNLINK_MS, server_offset_ms=skew_ms
    )
    policy = small_policy() if alarm_ms is None else _policy(alarm_ms)
    return asyncio.run(rig.adapter(signed=False, clock_policy=policy).server_time_offset())


def test_the_slow_link_and_offset_of_the_users_pc_are_ok_under_the_default_alarm() -> None:
    estimate = _slow_link_estimate(USER_PC_SKEW_MS)
    assert estimate.rtt_ns == (SLOW_LINK_UPLINK_MS + SLOW_LINK_DOWNLINK_MS) * NS_PER_MS
    assert estimate.state is ClockOffsetState.OK
    assert estimate.reasons == ()
    assert estimate.max_abs_offset_ns is not None
    assert estimate.max_abs_offset_ns < ALARM_MS * NS_PER_MS


def test_the_same_link_and_offset_could_not_be_told_from_an_alarm_at_the_proposed_300_ms() -> None:
    estimate = _slow_link_estimate(USER_PC_SKEW_MS, PROPOSED_ALARM_MS)
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_UNRESOLVED,)


@pytest.mark.parametrize("skew_ms", [-600, 600])
def test_a_clock_that_is_really_off_still_blocks_entries_on_the_slow_link(skew_ms: int) -> None:
    estimate = _slow_link_estimate(skew_ms)
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.reasons == (OffsetReason.OFFSET_ALARM,)
    assert estimate.usable_for_signing  # the correction absorbs the skew


def test_the_estimate_goes_stale_and_signing_stops_until_the_next_round() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter()
        await adapter.server_time_offset()
        rig.clock.advance_ns(adapter.clock_estimate().sample_age_ns or 0)
        rig.clock.advance_ns(901 * 1_000_000_000)  # past max_sample_age_s (900)
        assert not adapter.clock_estimate().usable_for_signing
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        sent = len(rig.transport.requests)
        with pytest.raises(ExchangeReadError) as refused:
            await adapter.account_config()
        assert refused.value.outcome.rule == "local:signing_refused"
        assert len(rig.transport.requests) == sent
        await adapter.server_time_offset()
        await adapter.account_config()

    asyncio.run(scenario())


def test_a_wall_clock_step_during_a_probe_rejects_the_sample() -> None:
    rig = scripted_rig()

    def stepping(_request: HttpRequest) -> HttpResponse:
        rig.clock.step_utc_ns(5 * 1_000_000_000)  # an operator fixes the Windows clock mid-probe
        return response(fixtures.time_body(exchange_ms_at(rig, rig.clock.now_utc_ns())))

    rig.transport.on(TIME, stepping)
    estimate = asyncio.run(rig.adapter(signed=False).server_time_offset())
    assert not estimate.usable_for_signing
    assert estimate.samples_usable == 0
    assert estimate.state is ClockOffsetState.NO_TRADE


def test_a_wall_clock_step_after_the_round_drops_the_samples() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter()
        await adapter.server_time_offset()
        assert adapter.clock_estimate().usable_for_signing
        rig.clock.step_utc_ns(
            -7 * 1_000_000_000
        )  # the wall clock jumps, the monotonic one does not
        estimate = adapter.clock_estimate()
        assert not estimate.usable_for_signing
        assert OffsetReason.CLOCK_STEPPED in estimate.reasons

    asyncio.run(scenario())


def test_connect_measures_when_asked_and_not_otherwise() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=500)
        quiet = rig.adapter(sync_clock_on_connect=False)
        await quiet.connect()
        assert rig.transport.requests == []
        syncing = rig.adapter(sync_clock_on_connect=True)
        await syncing.connect()
        assert len(rig.transport.requests) == 3
        await syncing.connect()
        assert len(rig.transport.requests) == 3

    asyncio.run(scenario())


def test_connect_fails_when_the_exchange_clock_cannot_be_read_and_can_be_retried() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(TIME, fault(FaultPhase.CONNECT, FaultReason.NETWORK_UNREACHABLE))
        adapter = rig.adapter(sync_clock_on_connect=True)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.connect()
        assert raised.value.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE
        assert len(rig.transport.requests) == 3  # MAX_CONSECUTIVE_FAILURES, then the round stops
        rig.transport.respond_time()
        await adapter.connect()  # not connected before, so it measures again
        assert adapter.clock_estimate().usable_for_signing

    asyncio.run(scenario())


def test_connect_fails_when_every_sample_is_rejected() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(
            TIME, response(fixtures.time_body(0))
        )  # parse failure: not a positive time
        adapter = rig.adapter(sync_clock_on_connect=True)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.connect()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert raised.value.outcome.rule.startswith("parse:")

    asyncio.run(scenario())


def test_a_round_that_fails_everywhere_raises_the_last_error_and_not_an_empty_estimate() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(TIME, response(b"", status=503))
        with pytest.raises(ExchangeReadError):
            await rig.adapter(signed=False).server_time_offset()

    asyncio.run(scenario())


def test_a_round_with_some_failures_still_returns_the_estimate() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        calls: list[int] = []

        def flaky(_request: HttpRequest) -> HttpResponse | TransportFault:
            calls.append(1)
            if len(calls) <= 2:
                return fault(FaultPhase.READ, FaultReason.DEADLINE_EXPIRED)
            return response(fixtures.time_body(exchange_ms_at(rig, rig.clock.now_utc_ns())))

        rig.transport.on(TIME, flaky)
        estimate = await rig.adapter(signed=False).server_time_offset()
        assert estimate.usable_for_signing
        assert estimate.samples_usable == 1

    asyncio.run(scenario())


def test_a_429_in_the_middle_of_a_round_stops_the_round() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        calls: list[int] = []

        def limited(_request: HttpRequest) -> HttpResponse:
            calls.append(1)
            if len(calls) == 2:
                return response(fixtures.error_body(-1003), status=429)
            return response(fixtures.time_body(exchange_ms_at(rig, rig.clock.now_utc_ns())))

        rig.transport.on(TIME, limited)
        estimate = await rig.adapter(signed=False).server_time_offset()
        assert len(calls) == 2  # the round did not go on hammering a limiter (BX-RL-03)
        assert estimate.samples_usable == 1

    asyncio.run(scenario())


def test_the_time_probe_is_unsigned_and_costs_one_weight_each() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = rig.adapter()
        await adapter.server_time_offset()
        for request in rig.transport.requests:
            assert request.path == TIME
            assert request.query == ()
            assert request.headers == ()
        assert adapter.budget_snapshots()[next(iter(adapter.budget_snapshots()))].own_in_window == 3

    asyncio.run(scenario())


def test_server_time_ms_returns_the_raw_reading_not_a_corrected_one() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=7_000)
        adapter = rig.adapter(signed=False)
        await adapter.server_time_offset()
        raw = await adapter.server_time_ms()
        assert raw == exchange_ms_at(rig, rig.transport.sent_at_utc_ns[-1] + 10 * NS_PER_MS)

    asyncio.run(scenario())


def test_models_are_stamped_with_the_corrected_time_once_an_offset_is_known() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=4_000)
        adapter = rig.adapter()
        rig.transport.on("/fapi/v3/account", response(fixtures.account_body()))
        await adapter.server_time_offset()
        rig.transport.on("/fapi/v3/account", response(fixtures.account_body()))
        snapshot = await adapter.account_snapshot()
        host_ns = rig.clock.now_utc_ns()
        assert abs(snapshot.as_of_utc_ns - (host_ns + 4_000 * NS_PER_MS)) <= 50 * NS_PER_MS

    asyncio.run(scenario())


def test_before_any_offset_a_public_read_is_stamped_with_host_time() -> None:
    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=4_000)
        rig.transport.on("/fapi/v1/exchangeInfo", response(fixtures.exchange_info_body()))
        adapter = rig.adapter(signed=False)
        info = await adapter.exchange_info()
        assert info.as_of_utc_ns == rig.clock.now_utc_ns()  # no offset known: plain host UTC
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.info_lag_ms is None

    asyncio.run(scenario())


def test_the_age_of_the_listing_is_reported_once_the_offset_is_known() -> None:
    """Probe 8 saw an ``exchangeInfo.serverTime`` about nine hours behind the exchange clock."""

    async def scenario() -> None:
        rig = scripted_rig(server_offset_ms=0)
        host_ms = rig.clock.now_utc_ns() // NS_PER_MS
        nine_hours_ms = 9 * 3_600_000
        rig.transport.on(
            "/fapi/v1/exchangeInfo",
            response(fixtures.exchange_info_body(serverTime=host_ms - nine_hours_ms)),
        )
        adapter = rig.adapter(signed=False)
        await adapter.server_time_offset()
        await adapter.exchange_info()
        report = adapter.exchange_info_report()
        assert report is not None
        assert report.info_lag_ms is not None
        assert abs(report.info_lag_ms - nine_hours_ms) < 1_000

    asyncio.run(scenario())


def test_connect_fails_when_every_sample_is_refused_by_the_estimator_itself() -> None:
    """No transport error here: the answers arrive, but a stepping wall clock spoils each sample."""

    async def scenario() -> None:
        rig = scripted_rig()

        def stepping(_request: HttpRequest) -> HttpResponse:
            rig.clock.step_utc_ns(5 * 1_000_000_000)
            return response(fixtures.time_body(exchange_ms_at(rig, rig.clock.now_utc_ns())))

        rig.transport.on(TIME, stepping)
        adapter = rig.adapter(sync_clock_on_connect=True)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.connect()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.rule == "local:no_usable_clock_offset"
        assert len(rig.transport.requests) == 3  # the answers were fine; the samples were not

    asyncio.run(scenario())


def test_a_429_on_the_first_probe_ends_the_round_and_names_the_limiter_not_a_local_refusal() -> (
    None
):
    """If the round went on, the later probes would be refused locally and hide the real cause."""

    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(TIME, response(fixtures.error_body(-1003), status=429))
        adapter = rig.adapter(signed=False, clock_policy=ClockOffsetPolicy(sample_count=8))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.server_time_offset()
        assert raised.value.outcome.rule == "http:429"
        assert len(rig.transport.requests) == 1

    asyncio.run(scenario())


def test_a_ban_on_the_first_probe_ends_the_round_too() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        rig.transport.on(TIME, response(fixtures.error_body(-1003), status=418))
        adapter = rig.adapter(signed=False, clock_policy=ClockOffsetPolicy(sample_count=8))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.server_time_offset()
        assert raised.value.outcome.rule == "http:418"
        assert raised.value.outcome.stop_all_requests

    asyncio.run(scenario())
