"""Transport faults and HTTP error classes over real loopback sockets (the stdlib transport).

The scripted tests of ``test_outcome_classes.py`` fix the class of each case; these show that the
real transport produces the faults the classification expects, end to end: a refused connection
is a CONNECT fault (RETRYABLE_FAILURE, EX-41), a connection that dies after the request was
written, a body cut short and silence until the deadline are INDETERMINATE, and an oversized
answer is refused by the response cap (AR-D-06). The fake never sends anything but what the case
scripts.
"""

import socket

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.fake_exchange import Fault, Reply, error_reply, json_reply
from tests.unit.binance_read.rig import API_KEY, LoopbackRig, run_loopback
from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.settings import (
    DEFAULT_EXCHANGE_INFO_MAX_BYTES,
    DEFAULT_MAX_RESPONSE_BYTES,
)
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

BALANCE = "/fapi/v3/balance"
ACCOUNT_CONFIG = "/fapi/v1/accountConfig"
TIME = "/fapi/v1/time"
SAFETY_FACTOR = 8


def free_port() -> int:
    """A loopback port that nothing listens on right now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


@pytest.mark.parametrize("fault", [Fault.RESET, Fault.CLOSE, Fault.TRUNCATE])
def test_a_connection_that_dies_after_the_request_is_indeterminate(fault: Fault) -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.fail(TIME, Reply(fault=fault))
        adapter = rig.adapter(signed=False)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.server_time_ms()
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert outcome.rule.startswith("transport:after_write")
        assert len(rig.futures.requests_for(TIME)) == 1  # sent once, never repeated
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        assert snapshot.own_in_window == 1  # the request may have been counted: the charge stays

    run_loopback(scenario)


def test_silence_until_the_deadline_is_indeterminate() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.fail(TIME, Reply(fault=Fault.SILENCE))
        adapter = rig.adapter(signed=False, read_ms=400, total_ms=3_000)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.server_time_ms()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert raised.value.outcome.rule.endswith("deadline_expired")

    run_loopback(scenario)


def test_a_refused_connection_is_a_connect_fault_and_costs_no_weight() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        # A closed loopback port takes about two seconds to be refused on Windows.
        adapter = rig.adapter(
            signed=False,
            futures_origin=f"http://127.0.0.1:{free_port()}",
            connect_ms=8_000,
            total_ms=10_000,
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.server_time_ms()
        outcome = raised.value.outcome
        assert outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE
        assert outcome.rule == "transport:connect:connection_refused"
        assert adapter.budget_snapshots()[HostKind.FUTURES].own_in_window == 0

    run_loopback(scenario)


def test_an_answer_over_the_size_cap_is_refused_not_parsed() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond("/fapi/v1/exchangeInfo", fixtures.captured_exchange_info())
        adapter = rig.adapter(signed=False, max_response_bytes=512, exchange_info_max_bytes=512)
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.exchange_info()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert raised.value.outcome.rule.endswith("response_too_large")

    run_loopback(scenario)


def test_the_time_answer_has_its_own_tiny_cap() -> None:
    """``/fapi/v1/time`` is 28 bytes (probe 7): a large answer is not that endpoint."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond(TIME, {"serverTime": 1, "padding": "x" * 8_000})
        with pytest.raises(ExchangeReadError) as raised:
            await rig.adapter(signed=False).server_time_ms()
        assert raised.value.outcome.rule.endswith("response_too_large")

    run_loopback(scenario)


def test_the_real_exchange_info_size_class_fits_the_default_cap() -> None:
    """The real answer was 1,147,714 bytes (probe 3); the default cap must be far above it."""
    real_size = 1_147_714
    assert real_size * SAFETY_FACTOR <= DEFAULT_EXCHANGE_INFO_MAX_BYTES
    assert real_size * SAFETY_FACTOR > DEFAULT_MAX_RESPONSE_BYTES  # ordinary reads: tighter


def test_a_redirect_is_not_followed() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.fail(
            TIME,
            Reply(status=302, body=b"", headers=(("Location", f"{rig.spot.origin}/fapi/v1/time"),)),
        )
        with pytest.raises(ExchangeReadError) as raised:
            await rig.adapter(signed=False).server_time_ms()
        assert raised.value.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert rig.spot.requests == []

    run_loopback(scenario)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (error_reply(400, -1121, "Invalid symbol."), OutcomeClass.REJECTED),
        (error_reply(429, -1003, "Too many requests."), OutcomeClass.RATE_LIMITED),
        (Reply(status=503, body=b"Service Unavailable."), OutcomeClass.RETRYABLE_FAILURE),
        (
            Reply(status=503, body=b"Unknown error, please check your request."),
            OutcomeClass.INDETERMINATE,
        ),
        (error_reply(400, -2013, "Order does not exist."), OutcomeClass.STATE_CONFLICT),
        (json_reply({"nothing": "useful"}, status=500), OutcomeClass.INDETERMINATE),
    ],
)
def test_http_error_answers_over_a_real_socket_have_the_documented_class(
    reply: Reply, expected: OutcomeClass
) -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.fail(TIME, reply)
        with pytest.raises(ExchangeReadError) as raised:
            await rig.adapter(signed=False).server_time_ms()
        assert raised.value.outcome.outcome_class is expected

    run_loopback(scenario)


def test_the_fake_clock_skew_is_refused_by_the_exchange_when_the_offset_is_ignored() -> None:
    """The check behind BX-DC-10: a PC clock 3 s behind would get ``-1021`` uncorrected."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.server_offset_ms = 3_000  # the exchange is 3 s ahead of this PC
        adapter = rig.adapter()
        estimate = await adapter.server_time_offset()
        assert estimate.usable_for_signing
        assert estimate.offset_ns is not None
        assert 2_000_000_000 < estimate.offset_ns < 4_000_000_000
        # With the measured offset the signed read is accepted ...
        assert (await adapter.account_config()).fee_tier == 0
        # ... and the timestamp sent was corrected, never ahead of the exchange (BX-TIME-01).
        request = rig.futures.requests_for(ACCOUNT_CONFIG)[0]
        assert int(request.query["timestamp"]) <= rig.futures.server_time_ms()
        assert int(request.query["timestamp"]) >= rig.futures.server_time_ms() - 2_000

    run_loopback(scenario)


def test_a_wrong_clock_offset_is_refused_by_the_exchange_and_resets_the_samples() -> None:
    async def scenario(rig: LoopbackRig) -> None:
        adapter = rig.adapter()
        await adapter.server_time_offset()
        rig.futures.server_offset_ms = 60_000  # the exchange clock jumps a minute ahead
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        assert raised.value.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert raised.value.outcome.exchange_code == -1021
        assert not adapter.clock_estimate().usable_for_signing
        await adapter.server_time_offset()
        assert (await adapter.account_config()).fee_tier == 0

    run_loopback(scenario)


def test_exchange_info_has_its_own_larger_cap_than_an_ordinary_read() -> None:
    """The listing is large (probe 3: 1.1 MB) and passes where an ordinary answer would not."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.respond("/fapi/v1/exchangeInfo", fixtures.captured_exchange_info())
        rig.futures.respond("/fapi/v1/accountConfig", fixtures.account_config_body(), signed=True)
        adapter = rig.adapter(max_response_bytes=512, exchange_info_max_bytes=64 * 1024)
        info = await adapter.exchange_info()
        assert len(info.symbols) == 5
        await adapter.server_time_offset()
        rig.futures.respond(
            "/fapi/v1/accountConfig",
            {**fixtures.account_config_body(), "padding": "x" * 2_000},
            signed=True,
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        assert raised.value.outcome.rule.endswith("response_too_large")

    run_loopback(scenario)


# --- hostile answers over real sockets, both transports (SAFE-02) --------------------------------

TRANSPORT_KINDS = [TransportKind.STDLIB, TransportKind.HTTPX2]
HOSTILE_BODY = b'{"code": -1003, "msg": "x", "n": 1e9999999999999999999999}'
HOSTILE_HEADER = "X-MBX-USED-WEIGHT-" + "9" * 5_000 + "M"


def adapter_over(rig: LoopbackRig, kind: TransportKind) -> BinanceAdapter:
    """A keyless adapter on the futures fake, over the transport ``kind``."""
    settings = rig.settings()
    transport = create_transport(
        kind,
        settings.transport_settings(allow_plaintext_loopback=True),
        rig.clock,
        PatternScrubber(secrets=(API_KEY,)),
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=transport,
        clock=rig.clock,
        budgets=default_budgets(settings, rig.clock),
        states=(),
        ledgers=(),
    )
    adapter = bundle.new_adapter(credentials=None)
    rig.adapters.append(adapter)
    return adapter


@pytest.mark.parametrize("kind", TRANSPORT_KINDS, ids=lambda kind: kind.value)
def test_a_418_with_a_hostile_body_and_header_still_bans_and_is_sent_once(
    kind: TransportKind,
) -> None:
    """The reviewed case: the read raised ``decimal.InvalidOperation`` and the ban was lost."""

    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.fail(
            TIME,
            Reply(
                status=418,
                body=HOSTILE_BODY,
                headers=(("Retry-After", "600"), (HOSTILE_HEADER, "5")),
            ),
        )
        adapter = adapter_over(rig, kind)
        with pytest.raises(ExchangeReadError) as first:
            await adapter.server_time_ms()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.stop_all_requests
        for _ in range(2):
            with pytest.raises(ExchangeReadError) as blocked:
                await adapter.server_time_ms()
            assert blocked.value.outcome.rule == "local:ban_active"
        assert len(rig.futures.requests_for(TIME)) == 1  # the ban stopped the other two
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None

    run_loopback(scenario)


@pytest.mark.parametrize("kind", TRANSPORT_KINDS, ids=lambda kind: kind.value)
def test_a_hostile_rate_limit_header_on_an_accepted_answer_is_still_data(
    kind: TransportKind,
) -> None:
    async def scenario(rig: LoopbackRig) -> None:
        rig.futures.route(
            TIME,
            lambda _: json_reply(
                fixtures.time_body(rig.futures.server_time_ms()), headers=((HOSTILE_HEADER, "5"),)
            ),
        )
        assert await adapter_over(rig, kind).server_time_ms() > 0

    run_loopback(scenario)
