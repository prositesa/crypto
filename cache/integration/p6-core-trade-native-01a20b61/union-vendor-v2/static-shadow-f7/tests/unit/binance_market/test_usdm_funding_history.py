"""Original public read pipeline with explicitly fake transport, not native source proof."""

import asyncio
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.binance_market.test_funding_history_observation import reply, rig, run
from trader.adapters.base.transport import HttpResponse
from trader.adapters.binance.budget import BudgetRefusal, RefusalReason
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.funding_budget import (
    FUNDING_REQUEST_WINDOW_NS,
    FUNDING_REQUESTS_PER_WINDOW,
    reserve_funding_request,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault

BODY = (
    b'[ {"symbol":"BTCUSDT", "fundingTime":0, "fundingRate":"-0.0002500", '
    b'"markPrice":"123.4500", "rateType":"Regular"} ]'
)


def test_unsigned_usdm_body_binding_exact_window_original_budget_and_no_utc() -> None:
    instance = rig(reply(BODY))
    value = run(
        instance.client.fetch_usdm_funding_history_observed(
            symbol="BTCUSDT", limit=2, start_ms=0, end_ms=1
        )
    )
    (request,) = instance.transport.requests
    assert request.path == "/fapi/v1/fundingRate"
    assert request.query == (
        ("symbol", "BTCUSDT"),
        ("limit", "2"),
        ("startTime", "0"),
        ("endTime", "1"),
    )
    assert request.headers == ()
    assert request.max_response_bytes == 4 * 1024 * 1024
    assert value.body_sha256 == sha256(BODY).hexdigest()
    assert (value.body_available_mono_ns, value.page_accepted_mono_ns) == (10, 100)
    assert value.page.rows[0].funding_rate.as_tuple() == Decimal("-0.0002500").as_tuple()
    assert instance.budgets[HostKind.FUTURES].snapshot().own_in_window == 1
    # The original composition deliberately shares this exact IP weight pool.
    assert instance.budgets[HostKind.COIN_M] is instance.budgets[HostKind.FUTURES]
    assert instance.budgets[HostKind.COIN_M].snapshot().own_in_window == 1
    assert instance.budgets[HostKind.SPOT].snapshot().own_in_window == 0


def test_shared_request_quota_refuses_before_io_and_opens_exactly_at_relief() -> None:
    instance = rig(reply(BODY))
    budget = instance.budgets[HostKind.FUTURES]
    for _ in range(FUNDING_REQUESTS_PER_WINDOW):
        reserve_funding_request(budget, instance.clock)
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_usdm_funding_history(symbol="BTCUSDT", limit=1))
    assert caught.value.fault is MarketRestFault.BUDGET_REFUSED
    assert caught.value.retry_after_ns == FUNDING_REQUEST_WINDOW_NS
    assert instance.transport.requests == []
    assert budget.snapshot().own_in_window == 0
    instance.clock.advance_ns(FUNDING_REQUEST_WINDOW_NS)
    assert run(instance.client.fetch_usdm_funding_history(symbol="BTCUSDT", limit=1)).rows
    assert len(instance.transport.requests) == 1


def test_quota_is_per_actual_shared_budget_not_one_client_or_global_wallet() -> None:
    first, foreign = rig(), rig()
    budget = first.budgets[HostKind.FUTURES]
    for _ in range(FUNDING_REQUESTS_PER_WINDOW):
        reserve_funding_request(budget, first.clock)
    with pytest.raises(BudgetRefusal) as caught:
        reserve_funding_request(budget, first.clock)
    assert caught.value.reason is RefusalReason.WEIGHT_CAP
    reserve_funding_request(foreign.budgets[HostKind.FUTURES], foreign.clock)
    with pytest.raises(ValueError, match="original shared budget and Clock"):
        reserve_funding_request(budget, foreign.clock)


def test_bad_local_query_does_not_consume_either_budget() -> None:
    instance = rig()
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_usdm_funding_history(symbol="BTCUSDT", limit=True))
    assert caught.value.fault is MarketRestFault.REJECTED
    budget = instance.budgets[HostKind.FUTURES]
    for _ in range(FUNDING_REQUESTS_PER_WINDOW):
        reserve_funding_request(budget, instance.clock)
    assert budget.snapshot().own_in_window == 0
    assert not instance.transport.requests


@pytest.mark.parametrize(
    ("status", "fault"), [(418, MarketRestFault.BANNED), (429, MarketRestFault.THROTTLED)]
)
def test_original_status_header_effects_precede_missing_body_metadata(
    status: int, fault: MarketRestFault
) -> None:
    instance = rig(
        reply(
            b"unreadable",
            mono=None,
            status=status,
            headers=(("Retry-After", "2"), ("X-MBX-USED-WEIGHT-1M", "41")),
        )
    )
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_usdm_funding_history_observed(symbol="BTCUSDT", limit=1))
    assert caught.value.fault is fault
    budget = instance.budgets[HostKind.FUTURES].snapshot()
    assert budget.observed_used == 41
    assert budget.own_in_window == 1
    assert len(instance.transport.requests) == 1


@pytest.mark.parametrize(
    "payload",
    [
        b'[{"symbol":"ETHUSDT","fundingTime":0,"fundingRate":"0"}]',
        b'[{"symbol":"BTCUSDT","fundingTime":0,"fundingRate":0.1}]',
    ],
)
def test_whole_page_refuses_wrong_instrument_or_float_without_partial_result(
    payload: bytes,
) -> None:
    instance = rig(reply(payload))
    with pytest.raises(MarketRestError) as caught:
        run(instance.client.fetch_usdm_funding_history_observed(symbol="BTCUSDT", limit=1))
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert len(instance.transport.requests) == 1


def test_cancelled_original_request_keeps_shared_admission_and_does_not_retry() -> None:
    instance = rig()

    async def scenario() -> None:
        entered, never = asyncio.Event(), asyncio.Event()

        async def handler(*_args: object) -> HttpResponse:
            entered.set()
            await never.wait()
            raise AssertionError("unreachable")

        instance.transport.handler = handler
        task = asyncio.create_task(
            instance.client.fetch_usdm_funding_history_observed(symbol="BTCUSDT", limit=1)
        )
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(scenario())
    budget = instance.budgets[HostKind.FUTURES]
    for _ in range(FUNDING_REQUESTS_PER_WINDOW - 1):
        reserve_funding_request(budget, instance.clock)
    with pytest.raises(BudgetRefusal):
        reserve_funding_request(budget, instance.clock)
    assert len(instance.transport.requests) == 1


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    refusalreason_weight_cap: str = RefusalReason.WEIGHT_CAP
    assert refusalreason_weight_cap == "weight_cap"
    assert FUNDING_REQUESTS_PER_WINDOW == 500
    assert FUNDING_REQUEST_WINDOW_NS == 300000000000
