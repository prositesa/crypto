"""The clock round of the Binance adapter over a REAL kept connection, on both transports.

``tests/unit/binance_read/test_warm_clock_probes.py`` proves the arithmetic on a scripted transport.
This file proves the wiring on real sockets: the adapter opens a session of the transport, the
warm-up and the samples travel on ONE connection (loopback server, ``Connection: keep-alive``), a
connection that ends or dies in the round is replaced for the next probe without crashing the round,
and the interval of EVERY sample still holds the true offset, which here is known exactly (the fake
exchange reads the same host clock and adds a fixed skew).
"""

import asyncio
import json

from tests.contract.transport.conftest import Harness
from tests.contract.transport.fake_server import (
    Behaviour,
    LoopbackServer,
    by_connection,
    keep_alive,
    read_then_close,
)
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    OffsetEstimate,
    OffsetSample,
    SystemClock,
)

SKEW_MS = 2_000
"""The fake exchange clock runs this far ahead of the host clock."""
SAMPLES = 5


def exchange_time(_request: object) -> bytes:
    """``GET /fapi/v1/time``: the host clock plus the skew (SYNTHETIC; the shape is BX-TIME-03)."""
    return json.dumps({"serverTime": SystemClock().now_utc_ns() // NS_PER_MS + SKEW_MS}).encode()


def time_server(harness: Harness, behaviour: Behaviour) -> LoopbackServer:
    """A loopback fake exchange that answers every request with the time."""
    return harness.server(behaviour)


def round_on(
    harness: Harness, server: LoopbackServer
) -> tuple[OffsetEstimate, tuple[OffsetSample, ...]]:
    """One clock round of a real adapter over the transport of the implementation under test."""
    clock = SystemClock()
    policy = ClockOffsetPolicy(sample_count=SAMPLES)
    settings = BinanceReadSettings(
        futures_origin=server.origin,
        connect_ms=2_000,
        write_ms=2_000,
        read_ms=1_000,
        total_ms=6_000,
        clock_policy=policy,
        sync_clock_on_connect=False,
    )

    async def go() -> tuple[OffsetEstimate, tuple[OffsetSample, ...]]:
        transport = harness.transport(settings.transport_settings(allow_plaintext_loopback=True))
        bundle = BinanceClockBundle(
            settings=settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(settings, clock),
            states=(),
            ledgers=(),
        )
        adapter = bundle.new_adapter(credentials=None)
        try:
            estimate = await adapter.server_time_offset()
            return estimate, bundle.repository.clock_source().capture().snapshot.samples
        finally:
            await adapter.close()

    return asyncio.run(go())


def assert_every_interval_holds_the_true_offset(
    estimate: OffsetEstimate, samples: tuple[OffsetSample, ...]
) -> None:
    """The scripted truth is +2000 ms exactly: each sample and the estimate must contain it."""
    truth_ns = SKEW_MS * NS_PER_MS
    assert samples
    for sample in samples:
        assert abs(sample.offset_ns - truth_ns) <= sample.uncertainty_ns
    assert estimate.offset_ns is not None
    assert estimate.uncertainty_ns is not None
    assert abs(estimate.offset_ns - truth_ns) <= estimate.uncertainty_ns


def test_the_warm_up_and_every_sample_travel_on_one_connection(harness: Harness) -> None:
    server = time_server(harness, keep_alive(exchange_time))
    estimate, samples = round_on(harness, server)
    assert server.connections == 1
    assert len(server.requests) == 1 + SAMPLES  # the warm-up, then the samples
    assert {request.connection for request in server.requests} == {1}
    assert {request.target for request in server.requests} == {"/fapi/v1/time"}
    assert {request.method for request in server.requests} == {"GET"}
    assert {request.header("connection") for request in server.requests} == {"keep-alive"}
    assert len(samples) == SAMPLES  # the warm-up is not one of them
    assert estimate.samples_usable == SAMPLES
    assert_every_interval_holds_the_true_offset(estimate, samples)


def test_a_server_that_ends_the_connection_in_the_round_costs_nothing_but_a_new_connection(
    harness: Harness,
) -> None:
    # The third answer says "Connection: close": warm-up, sample 1 and sample 2 share connection 1.
    server = time_server(harness, keep_alive(exchange_time, serve=3))
    estimate, samples = round_on(harness, server)
    assert server.connections == 2
    assert [request.connection for request in server.requests] == [1, 1, 1, 2, 2, 2]
    assert len(samples) == SAMPLES
    assert_every_interval_holds_the_true_offset(estimate, samples)


def test_a_connection_that_dies_in_the_round_loses_one_sample_and_the_round_goes_on(
    harness: Harness,
) -> None:
    # Connection 1 answers the warm-up and sample 1, then reads sample 2 and closes without a word.
    server = time_server(
        harness,
        by_connection(
            keep_alive(exchange_time, serve=2, then=read_then_close()), keep_alive(exchange_time)
        ),
    )
    estimate, samples = round_on(harness, server)
    assert server.connections == 2
    assert len(server.requests) == 1 + SAMPLES  # warm-up + 5 attempts, one of them unanswered
    assert len(samples) == SAMPLES - 1  # the unanswered one is no sample
    assert estimate.usable_for_signing
    assert_every_interval_holds_the_true_offset(estimate, samples)
