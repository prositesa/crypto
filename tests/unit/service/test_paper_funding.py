"""Original public construction/custody; no settled/predicted native positive yet.

The production wiring creates actual SystemClock, HTTPX2, native controller and
Source objects. It sends nothing until started. These controls establish the
closed owner/issuance boundaries, not a healthy financial or funding result.
"""

import copy
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest

from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.client import ReadClient
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.sys.service.paper_funding import (
    NativePaperFunding,
    NativePaperFundingCut,
    PaperFundingUnavailableError,
)
from trader_domain.clock import NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


@asynccontextmanager
async def actual_public_owner(
    key: InstrumentKey = BTC,
) -> AsyncIterator[tuple[BinanceMarketSource, NativePaperFunding]]:
    clock = SystemClock()
    wiring = BinanceMarketWiring.production()
    async with wiring.runtime(clock) as runtime:
        source = runtime.hub._store._source_operations._sink
        assert type(source) is BinanceMarketSource
        owner = NativePaperFunding(source, (key,))
        try:
            yield source, owner
        finally:
            owner.close()


@pytest.mark.asyncio
async def test_original_public_owner_binds_once_across_close_and_reinitialization() -> None:
    async with actual_public_owner() as (source, owner):
        owner.require_source(source, (BTC,))
        transport = source._bundle._transport
        assert type(transport) is Httpx2Transport
        assert transport._in_flight == 0
        with pytest.raises(
            PaperFundingUnavailableError, match="PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE"
        ):
            owner.capture(max_age_ns=NS_PER_S)
        owner.close()
        async with actual_public_owner(ETH) as (foreign, other):
            other.require_source(foreign, (ETH,))
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_CONSTRUCTION_REQUIRED"
            ):
                NativePaperFunding.__init__(owner, foreign, (ETH,))
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED"
            ):
                owner.require_source(source, (BTC,))
            other.require_source(foreign, (ETH,))


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["copy", "unconstructed"])
async def test_equal_shell_cannot_borrow_actual_owner_registry(kind: str) -> None:
    async with actual_public_owner() as (source, owner):
        shell = copy.copy(owner) if kind == "copy" else object.__new__(NativePaperFunding)
        with pytest.raises(
            PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED"
        ):
            shell.require_source(source, (BTC,))
        owner.require_source(source, (BTC,))


@pytest.mark.asyncio
async def test_original_instance_still_requires_the_consumers_exact_source_and_key_census() -> None:
    async with actual_public_owner() as (source, owner), actual_public_owner() as (foreign, _other):
        for offered_source, keys in ((foreign, (BTC,)), (source, (ETH,))):
            with pytest.raises(
                PaperFundingUnavailableError, match="PAPER_FUNDING_EXPECTED_SOURCE_REQUIRED"
            ):
                owner.require_source(offered_source, keys)
        owner.require_source(source, (BTC,))


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["read", "transport", "source"])
async def test_defining_original_method_replacement_refuses_before_an_unavailable_clock(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async with actual_public_owner() as (_source, owner):
        kind, name = {
            "read": (ReadClient, "get_observed"),
            "transport": (Httpx2Transport, "_collect"),
            "source": (BinanceMarketSource, "_hub_required"),
        }[target]
        with monkeypatch.context() as patch:
            patch.setattr(kind, name, lambda *_args, **_kwargs: None)
            error = (
                "PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED"
                if target == "source"
                else "PAPER_FUNDING_ORIGINAL_METHOD_CHANGED"
            )
            with pytest.raises(PaperFundingUnavailableError, match=error):
                owner.capture(max_age_ns=NS_PER_S)


@pytest.mark.asyncio
async def test_public_data_cut_has_no_original_issuance_even_with_an_actual_owner() -> None:
    async with actual_public_owner() as (_source, owner):
        offered = NativePaperFundingCut(0, 0, ())
        with pytest.raises(
            PaperFundingUnavailableError, match="PAPER_FUNDING_ORIGINAL_CUT_REQUIRED"
        ):
            owner.validate(offered, max_age_ns=NS_PER_S)


@pytest.mark.asyncio
@pytest.mark.parametrize("age", [True, 0, -1, 1.0])
async def test_unknown_or_non_native_freshness_is_never_a_default(age: Any) -> None:
    async with actual_public_owner() as (_source, owner):
        with pytest.raises(
            PaperFundingUnavailableError, match="PAPER_FUNDING_APPROVED_AGE_REQUIRED"
        ):
            owner.capture(max_age_ns=age)
