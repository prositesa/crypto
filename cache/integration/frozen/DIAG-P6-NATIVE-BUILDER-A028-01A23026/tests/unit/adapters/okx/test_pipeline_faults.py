"""MV8 fault semantics, unsent refunds, unknown success and cross-client pool sharing."""

import asyncio

import pytest

from tests.unit.adapters.okx.support import response, rig
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.okx import endpoints as ep
from trader.adapters.okx.budget import BudgetRefusal
from trader.adapters.okx.client import OkxReadClient
from trader.adapters.okx.market_client import OkxMarketClient
from trader.adapters.okx.settings import OkxReadSettings
from trader_domain.clock import NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault


@pytest.mark.parametrize(
    ("phase", "reason", "kind", "fault"),
    [
        (
            FaultPhase.CONNECT,
            FaultReason.CONNECTION_RESET,
            FaultClass.RESET,
            MarketRestFault.UNREACHABLE,
        ),
        (
            FaultPhase.WRITE,
            FaultReason.CONNECTION_RESET,
            FaultClass.RESET,
            MarketRestFault.UNREACHABLE,
        ),
        (
            FaultPhase.READ,
            FaultReason.DEADLINE_EXPIRED,
            FaultClass.TIMEOUT,
            MarketRestFault.TIMEOUT,
        ),
        (
            FaultPhase.READ,
            FaultReason.RESPONSE_TOO_LARGE,
            FaultClass.PROTOCOL,
            MarketRestFault.UNREADABLE,
        ),
    ],
)
def test_only_proven_unsent_faults_refund_endpoint_reservation(
    phase: FaultPhase, reason: FaultReason, kind: FaultClass, fault: MarketRestFault
) -> None:
    test = rig()
    test.transport.answer = TransportFault(phase, kind, reason, "SYNTHETIC")
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(test.client.fetch_system_status())
    assert failure.value.fault is fault
    if phase is FaultPhase.CONNECT:
        test.budget.admit(ep.SYSTEM_STATUS)
    else:
        with pytest.raises(BudgetRefusal, match="pool_full"):
            test.budget.admit(ep.SYSTEM_STATUS)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (RequestRefusedError("synthetic"), MarketRestFault.REJECTED),
        (TransportClosedError("synthetic"), MarketRestFault.UNREACHABLE),
    ],
)
def test_local_transport_refusal_or_close_refunds_without_network_ambiguity(
    error: Exception, expected: MarketRestFault
) -> None:
    test = rig()
    test.transport.answer = error
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(test.client.fetch_system_status())
    assert failure.value.fault is expected
    test.budget.admit(ep.SYSTEM_STATUS)


@pytest.mark.parametrize("code", [0, False, "00", "unknown", "99999", None])
def test_unknown_or_malformed_wire_success_code_never_returns_data(code: object) -> None:
    test = rig()
    test.transport.answer = response({"code": code, "data": [{"ts": "1792100000000"}]})
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(test.client.fetch_server_time())
    assert failure.value.fault is MarketRestFault.UNREADABLE


def test_one_rate_answer_holds_another_origin_and_endpoint_on_the_shared_budget() -> None:
    test = rig()
    second_read = OkxReadClient(
        test.transport,
        settings=OkxReadSettings(rest_origin="https://second.example.invalid"),
        budget=test.budget,
    )
    second = OkxMarketClient(second_read, clock=test.clock)
    test.transport.answer = response({"code": "50011", "data": []})
    with pytest.raises(MarketRestError):
        asyncio.run(test.client.fetch_server_time())
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(second.fetch_tickers())
    assert failure.value.fault is MarketRestFault.THROTTLED
    assert failure.value.retry_after_ns == 2 * NS_PER_S
    assert len(test.transport.requests) == 1


def test_pool_full_fault_exposes_nonzero_retry_time() -> None:
    test = rig()
    test.budget.admit(ep.SYSTEM_STATUS)
    with pytest.raises(MarketRestError) as failure:
        asyncio.run(test.client.fetch_system_status())
    assert failure.value.fault is MarketRestFault.BUDGET_REFUSED
    assert failure.value.retry_after_ns == 5 * NS_PER_S
    assert test.transport.requests == []
