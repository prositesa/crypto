"""Clock probes on one kept connection (BX-DC-10): the warm-up, the samples, and what a drop costs.

A request on a fresh connection has the DNS, TCP and TLS set-up inside its round trip, before the
exchange reads its clock. From the user's PC that was about 45 ms of 338 ms (a 291 ms round trip on
a warm connection, 2026-10-10, public), and every sample carried it as extra uncertainty and a bias
toward "exchange ahead". The adapter now opens an ``HttpSession``, sends one throw-away warm-up
request to open the connection, and takes the samples on it.

The facts typed here are independent of the code: the exchange reads its clock somewhere inside
the round trip the estimator timed, so the TRUE offset lies within ``offset +/- uncertainty`` of
every sample, however lopsided the delays and however many connections it took; a warm-up reading
is never a sample; a rate limit on the warm-up ends the round with its real cause.

The transport is scripted (``ScriptedSessionTransport``): exact uplink, downlink and set-up times
on a ``ManualClock``, so every number below is exact.
"""

import asyncio

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import SCRIPTED_ORIGIN, SCRIPTED_SPOT_ORIGIN
from tests.unit.binance_read.scripted import ScriptedTransport, fault, response
from tests.unit.binance_read.scripted_session import ScriptedSessionTransport
from trader.adapters.base.transport import FaultPhase, FaultReason, HttpRequest, HttpResponse
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.risk.memory_store import OwnedClockController
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ManualClock,
)
from trader_domain.outcomes import ExchangeReadError

TIME = "/fapi/v1/time"
SAMPLES = 3
SLOW_UPLINK_MS = 145
SLOW_DOWNLINK_MS = 146
"""The shortest round trip from the user's PC to ``fapi`` was 291 ms (2026-10-10, public)."""
SETUP_MS = 47
"""What a fresh connection added to the shortest round trip: 338 ms against 291 ms."""
BOGUS_MS = 7_000_000
"""Added to the exchange time the warm-up answers with: any sample built from it would be wild."""


def build(
    transport: ScriptedTransport, clock: ManualClock, sample_count: int = SAMPLES
) -> tuple[BinanceAdapter, OwnedClockController]:
    """An unsigned adapter over ``transport`` that shares its estimator with the test."""
    policy = ClockOffsetPolicy(sample_count=sample_count)
    settings = BinanceReadSettings(
        futures_origin=SCRIPTED_ORIGIN,
        spot_origin=SCRIPTED_SPOT_ORIGIN,
        clock_policy=policy,
        sync_clock_on_connect=False,
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=clock,
        budgets=default_budgets(settings, clock),
        states=(),
        ledgers=(),
    )
    return bundle.new_adapter(credentials=None), bundle.repository.clock_source()


def warm_transport(
    *,
    uplink_ms: int = 10,
    downlink_ms: int = 10,
    setup_ms: int = 0,
    skew_ms: int = 0,
) -> tuple[ScriptedSessionTransport, ManualClock]:
    """A session-capable scripted transport; its exchange clock is ``skew_ms`` ahead of the host."""
    clock = ManualClock(
        start_utc_ns=fixtures.SYNTHETIC_TIME_MS * NS_PER_MS, start_monotonic_ns=10 * NS_PER_S
    )
    transport = ScriptedSessionTransport(
        clock,
        uplink_ns=uplink_ms * NS_PER_MS,
        downlink_ns=downlink_ms * NS_PER_MS,
        server_offset_ns=skew_ms * NS_PER_MS,
        setup_ns=setup_ms * NS_PER_MS,
    )
    transport.respond_time()
    return transport, clock


def run_round(
    transport: ScriptedTransport, clock: ManualClock, sample_count: int = SAMPLES
) -> tuple[OwnedClockController, BinanceAdapter]:
    """One clock round; returns the estimator that holds the samples, and the adapter."""
    adapter, estimator = build(transport, clock, sample_count)
    asyncio.run(adapter.server_time_offset())
    return estimator, adapter


# --- the warm-up ---------------------------------------------------------------------------------


def test_the_warm_up_is_a_request_but_never_a_sample() -> None:
    transport, clock = warm_transport(skew_ms=250)
    calls: list[int] = []

    def answer(_request: HttpRequest) -> HttpResponse:
        calls.append(1)
        exchange_ms = (clock.now_utc_ns() + transport.server_offset_ns) // NS_PER_MS
        # The first answer, the warm-up's, is absurd: a sample built from it would show it.
        return response(fixtures.time_body(exchange_ms + (BOGUS_MS if len(calls) == 1 else 0)))

    transport.on(TIME, answer)
    estimator, adapter = run_round(transport, clock)
    assert len(transport.requests) == 1 + SAMPLES  # the warm-up cost a request ...
    assert len(estimator.capture().snapshot.samples) == SAMPLES  # ... and added no sample
    estimate = adapter.clock_estimate()
    assert estimate.samples_held == SAMPLES
    assert estimate.offset_ns is not None
    assert abs(estimate.offset_ns - 250 * NS_PER_MS) <= 1 * NS_PER_MS
    for sample in (
        estimator.capture().snapshot.samples
    ):  # no sample was built from the absurd warm-up reading
        assert abs(sample.offset_ns - 250 * NS_PER_MS) <= sample.uncertainty_ns


def test_the_warm_up_comes_first_and_costs_one_weight() -> None:
    transport, clock = warm_transport()
    _, adapter = run_round(transport, clock)
    assert transport.cold_flags[0] is True  # the warm-up is the request that opens the connection
    budget = next(iter(adapter.budget_snapshots().values()))
    assert budget.own_in_window == 1 + SAMPLES


def test_the_samples_share_the_connection_the_warm_up_opened() -> None:
    transport, clock = warm_transport(
        uplink_ms=SLOW_UPLINK_MS, downlink_ms=SLOW_DOWNLINK_MS, setup_ms=SETUP_MS
    )
    estimator, adapter = run_round(transport, clock)
    assert transport.connections == 1
    assert transport.cold_flags == [True, False, False, False]
    estimate = adapter.clock_estimate()
    # 291 ms: the request alone. The 47 ms of set-up went into the warm-up, which is no sample.
    assert estimate.rtt_ns == (SLOW_UPLINK_MS + SLOW_DOWNLINK_MS) * NS_PER_MS
    assert {sample.rtt_ns for sample in estimator.capture().snapshot.samples} == {estimate.rtt_ns}


def test_one_session_is_opened_per_round_for_the_futures_host_and_closed_after_it() -> None:
    transport, clock = warm_transport()
    adapter, _ = build(transport, clock)
    asyncio.run(adapter.server_time_offset())
    asyncio.run(adapter.server_time_offset())
    assert transport.opened_origins == [SCRIPTED_ORIGIN, SCRIPTED_ORIGIN]
    assert [session.closed for session in transport.sessions] == [True, True]
    assert transport.connections == 2  # a second round opens a second connection: nothing is kept
    assert SCRIPTED_SPOT_ORIGIN not in transport.opened_origins


def test_a_round_that_fails_still_closes_its_session() -> None:
    transport, clock = warm_transport()
    transport.on(TIME, response(b"", status=503))
    adapter, _ = build(transport, clock)
    with pytest.raises(ExchangeReadError):
        asyncio.run(adapter.server_time_offset())
    assert [session.closed for session in transport.sessions] == [True]


# --- what the kept connection buys ---------------------------------------------------------------


def test_the_warm_bound_is_tighter_and_less_biased_than_one_connection_per_probe() -> None:
    # The same link twice. Cold: every request pays the 47 ms set-up before the exchange reads
    # its clock (the old probe). Warm: only the warm-up does.
    skew_ms = 156
    cold_clock = ManualClock(
        start_utc_ns=fixtures.SYNTHETIC_TIME_MS * NS_PER_MS, start_monotonic_ns=10 * NS_PER_S
    )
    cold = ScriptedTransport(
        cold_clock,
        uplink_ns=(SLOW_UPLINK_MS + SETUP_MS) * NS_PER_MS,
        downlink_ns=SLOW_DOWNLINK_MS * NS_PER_MS,
        server_offset_ns=skew_ms * NS_PER_MS,
    )
    cold.respond_time()
    _, cold_adapter = run_round(cold, cold_clock)
    warm, warm_clock = warm_transport(
        uplink_ms=SLOW_UPLINK_MS, downlink_ms=SLOW_DOWNLINK_MS, setup_ms=SETUP_MS, skew_ms=skew_ms
    )
    _, warm_adapter = run_round(warm, warm_clock)

    cold_estimate, warm_estimate = cold_adapter.clock_estimate(), warm_adapter.clock_estimate()
    assert cold_estimate.rtt_ns == 338 * NS_PER_MS
    assert warm_estimate.rtt_ns == 291 * NS_PER_MS
    assert cold_estimate.uncertainty_ns is not None
    assert warm_estimate.uncertainty_ns is not None
    # (338 + 1) / 2 against (291 + 1) / 2: the 23 ms half of the set-up is gone.
    assert cold_estimate.uncertainty_ns - warm_estimate.uncertainty_ns >= 23 * NS_PER_MS
    assert cold_estimate.offset_ns is not None
    assert warm_estimate.offset_ns is not None
    cold_error = abs(cold_estimate.offset_ns - skew_ms * NS_PER_MS)
    warm_error = abs(warm_estimate.offset_ns - skew_ms * NS_PER_MS)
    assert cold_error >= 23 * NS_PER_MS  # biased toward "exchange ahead" by half the set-up
    assert warm_error <= 1 * NS_PER_MS  # 145 up, 146 down: half a millisecond of asymmetry


def test_the_estimate_on_a_warm_link_still_blocks_a_clock_that_is_really_off() -> None:
    transport, clock = warm_transport(
        uplink_ms=SLOW_UPLINK_MS, downlink_ms=SLOW_DOWNLINK_MS, setup_ms=SETUP_MS, skew_ms=-600
    )
    _, adapter = run_round(transport, clock)
    estimate = adapter.clock_estimate()
    assert estimate.state.value == "NO_TRADE"
    assert [reason.value for reason in estimate.reasons] == ["OFFSET_ALARM"]


# --- a connection that drops, a warm-up that fails ---------------------------------------------


def test_a_connection_that_drops_in_the_round_costs_one_sample_and_the_next_is_cold() -> None:
    transport, clock = warm_transport(setup_ms=40)
    # Session requests: 0 warm-up, 1 sample, 2 DROPS, 3 sample on a new connection, 4 sample.
    transport.session_faults = {2: fault(FaultPhase.READ, FaultReason.PEER_CLOSED)}
    estimator, adapter = run_round(transport, clock, sample_count=4)
    assert transport.cold_flags == [True, False, False, True, False]
    assert transport.connections == 2
    assert [sample.rtt_ns for sample in estimator.capture().snapshot.samples] == [
        20 * NS_PER_MS,  # warm
        60 * NS_PER_MS,  # cold: 40 ms of set-up inside the round trip, a wider interval
        20 * NS_PER_MS,  # warm again on the new connection
    ]
    estimate = adapter.clock_estimate()
    assert estimate.samples_usable == 3
    assert estimate.rtt_ns == 20 * NS_PER_MS  # the estimator takes the best
    assert estimate.usable_for_signing


def test_a_cold_sample_after_a_drop_is_wider_but_its_interval_still_holds_the_true_offset() -> None:
    skew_ns = 1_234 * NS_PER_MS
    transport, clock = warm_transport(setup_ms=300, skew_ms=1_234)
    transport.session_faults = {1: fault(FaultPhase.READ, FaultReason.PEER_CLOSED)}
    estimator, _ = run_round(transport, clock, sample_count=3)
    assert len(estimator.capture().snapshot.samples) == 2
    cold = max(estimator.capture().snapshot.samples, key=lambda sample: sample.rtt_ns)
    warm = min(estimator.capture().snapshot.samples, key=lambda sample: sample.rtt_ns)
    assert cold.uncertainty_ns > warm.uncertainty_ns
    for sample in estimator.capture().snapshot.samples:
        assert abs(sample.offset_ns - skew_ns) <= sample.uncertainty_ns


def test_a_failed_warm_up_does_not_end_the_round_and_the_first_sample_is_cold() -> None:
    transport, clock = warm_transport(setup_ms=40)
    transport.session_faults = {0: fault(FaultPhase.CONNECT, FaultReason.NETWORK_UNREACHABLE)}
    estimator, adapter = run_round(transport, clock)
    assert transport.cold_flags == [True, True, False, False]
    assert [sample.rtt_ns for sample in estimator.capture().snapshot.samples] == [
        60 * NS_PER_MS,
        20 * NS_PER_MS,
        20 * NS_PER_MS,
    ]
    assert adapter.clock_estimate().usable_for_signing


def test_a_rate_limited_warm_up_ends_the_round_with_its_real_cause() -> None:
    transport, clock = warm_transport()
    transport.on(TIME, response(fixtures.error_body(-1003), status=429))
    adapter, estimator = build(transport, clock, sample_count=8)
    with pytest.raises(ExchangeReadError) as raised:
        asyncio.run(adapter.server_time_offset())
    assert raised.value.outcome.rule == "http:429"  # not a local refusal of a later probe
    assert len(transport.requests) == 1
    assert estimator.capture().snapshot.samples == ()
    assert [session.closed for session in transport.sessions] == [True]


def test_a_banned_warm_up_sends_nothing_more() -> None:
    transport, clock = warm_transport()
    transport.on(TIME, response(fixtures.error_body(-1003), status=418))
    adapter, _ = build(transport, clock, sample_count=8)
    with pytest.raises(ExchangeReadError) as raised:
        asyncio.run(adapter.server_time_offset())
    assert raised.value.outcome.stop_all_requests
    assert len(transport.requests) == 1


# --- a transport without sessions ----------------------------------------------------------------


def test_a_transport_without_sessions_probes_as_before_with_no_warm_up() -> None:
    clock = ManualClock(
        start_utc_ns=fixtures.SYNTHETIC_TIME_MS * NS_PER_MS, start_monotonic_ns=10 * NS_PER_S
    )
    transport = ScriptedTransport(
        clock, uplink_ns=10 * NS_PER_MS, downlink_ns=10 * NS_PER_MS, server_offset_ns=0
    )
    transport.respond_time()
    estimator, adapter = run_round(transport, clock)
    assert len(transport.requests) == SAMPLES
    assert len(estimator.capture().snapshot.samples) == SAMPLES
    assert adapter.clock_estimate().usable_for_signing


# --- the interval of a sample always holds the true offset ---------------------------------------


@given(
    delays=st.lists(st.tuples(st.integers(0, 300), st.integers(0, 300)), min_size=1, max_size=12),
    setup_ms=st.integers(0, 120),
    skew_ms=st.integers(-3_000, 3_000),
    drops=st.sets(st.integers(0, 12), max_size=5),
    sample_count=st.integers(1, 10),
)
def test_every_sample_interval_holds_the_true_offset_whatever_the_delays_and_drops(
    delays: list[tuple[int, int]],
    setup_ms: int,
    skew_ms: int,
    drops: set[int],
    sample_count: int,
) -> None:
    """Lopsided delays (up and down chosen independently per request), a connection set-up on every
    cold request and connections that die at arbitrary requests: the true offset (the scripted skew,
    exactly) is inside ``offset +/- uncertainty`` of EVERY held sample and of the final estimate.
    """
    transport, clock = warm_transport(setup_ms=setup_ms, skew_ms=skew_ms)
    transport.latency_script = [(up * NS_PER_MS, down * NS_PER_MS) for up, down in delays]
    transport.session_faults = {
        number: fault(FaultPhase.READ, FaultReason.PEER_CLOSED) for number in drops
    }
    adapter, estimator = build(transport, clock, sample_count)
    try:
        estimate = asyncio.run(adapter.server_time_offset())
    except ExchangeReadError:
        return  # a round where every probe died is an error, never an empty estimate
    skew_ns = skew_ms * NS_PER_MS
    for sample in estimator.capture().snapshot.samples:
        assert abs(sample.offset_ns - skew_ns) <= sample.uncertainty_ns
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    assert abs(estimate.offset_ns - skew_ns) <= estimate.uncertainty_ns


@given(
    up_ms=st.integers(0, 300),
    down_ms=st.integers(0, 300),
    setup_ms=st.integers(0, 120),
    skew_ms=st.integers(-3_000, 3_000),
)
def test_no_connection_set_up_is_inside_the_round_trip_of_any_sample(
    up_ms: int, down_ms: int, setup_ms: int, skew_ms: int
) -> None:
    transport, clock = warm_transport(
        uplink_ms=up_ms, downlink_ms=down_ms, setup_ms=setup_ms, skew_ms=skew_ms
    )
    estimator, _ = run_round(transport, clock)
    assert {sample.rtt_ns for sample in estimator.capture().snapshot.samples} == {
        (up_ms + down_ms) * NS_PER_MS
    }
