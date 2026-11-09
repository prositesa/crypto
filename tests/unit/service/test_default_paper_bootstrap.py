"""Default PAPER consumer boundaries; DATA selection is not financial approval.

The retained-readiness case uses an actual unstarted public Source/Hub/HTTP and
actual Store. It does not claim a completed default startup or promote test ports.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.marketdata.support import listing_of, run_async
from tests.unit.service.test_native_paper_financial_source import (
    actual_core,
    actual_unstarted_public_source,
    core_census,
)
from trader.adapters.base.transport.httpx2_transport import _original_paper_funding_transport_state
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.market_real_wiring import AsyncioWaiter, BinanceMarketWiring
from trader.marketdata.session import MarketHub
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    _paper_keys,
    _paper_service_operations,
)
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import CodeType

    from trader.admin.ctl.market_source import BinanceMarketSource


@contextmanager
def _readiness_entries() -> Iterator[tuple[asyncio.Event, list[CodeType]]]:
    entered = asyncio.Event()
    calls: list[CodeType] = []
    code = MarketHub.wait_until_ready.__code__
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(previous) if value is None)

    def started(actual: CodeType, _offset: int) -> None:
        assert actual is code
        calls.append(actual)
        entered.set()

    monitor.use_tool_id(tool, "default-paper-original-readiness")
    monitor.register_callback(tool, monitor.events.PY_START, started)
    monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield entered, calls
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous


def _retain_actual_unstarted_graph(
    owner: ProductionExecutionBootstrap, source: BinanceMarketSource
) -> None:
    bundle, hub = source._bundle, source._hub
    assert type(bundle) is BinanceClockBundle
    assert type(hub) is MarketHub
    operations = _paper_service_operations()
    parts = operations.construct_parts(
        settings=bundle._settings,
        transport=bundle._transport,
        clock=owner._clock,
        budgets=bundle._budgets,
    )
    owner._public = BinanceMarketWiring.production(owner._settings)
    owner._hub = hub
    owner._paper_public_bundle = bundle
    owner._paper_public_source = source
    owner._paper_public_parts = parts
    owner._paper_budgets = bundle._budgets
    owner._paper_waiter = AsyncioWaiter(owner._clock)


def test_key_selection_keeps_every_supported_listed_contract_not_reference_or_watch_limit() -> None:
    records = tuple(
        make_record(
            symbol=f"COIN{number}USDT", pair=f"COIN{number}USDT", base_asset=f"COIN{number}"
        )
        for number in range(80)
    )
    excluded = (
        make_record(symbol="HALTEDUSDT", pair="HALTEDUSDT", status_raw="BREAK"),
        make_record(symbol="QUOTEUSDC", pair="QUOTEUSDC", quote_asset="USDC", margin_asset="USDC"),
        make_record(symbol="FUTUREUSDT", pair="FUTUREUSDT", contract_type_raw="CURRENT_QUARTER"),
    )
    listing = listing_of(*records, *excluded)
    assert _paper_keys(listing) == tuple(
        InstrumentKey(ContractVenue.USD_M, record.symbol) for record in records
    )
    assert len(_paper_keys(listing)) == 80
    assert all("BTC" not in key.symbol for key in _paper_keys(listing))


@pytest.mark.parametrize("damage", ["absent_supported", "foreign_venue"])
def test_unsupported_universe_refuses_without_selecting_a_reference_fallback(damage: str) -> None:
    if damage == "foreign_venue":
        listing = Listing(venue=ContractVenue.COIN_M, records=(), fetched_utc_ns=1)
        expected = "PAPER_CURRENT_USDM_LISTING_REQUIRED"
    else:
        listing = listing_of(make_record(status_raw="BREAK"))
        expected = "PAPER_SUPPORTED_FUNDED_UNIVERSE_REQUIRED"
    with pytest.raises(RuntimeInputsUnavailableError, match="^" + expected + "$"):
        _paper_keys(listing)


def test_actual_default_owner_missing_public_graph_creates_no_paper_or_live_inputs(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            try:
                with pytest.raises(
                    RuntimeInputsUnavailableError, match=r"^PAPER_PUBLIC_STARTUP_OWNER_REQUIRED$"
                ):
                    await owner.start_paper()
                assert owner.inputs is None
                assert owner._paper_startup is None
                assert owner._paper_service is None
                assert vars(store)["_paper"] is None
            finally:
                await owner.reap()
            assert owner.workers_retired

        run_async(scenario())
        assert core_census(writer) == before


def test_cancelled_public_observer_keeps_same_original_readiness_until_physical_retirement(
    tmp_path: Path,
) -> None:
    """Actual owner/Hub wait, not a fake readiness result or a financial grant."""
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, writer):
        before = core_census(writer)
        owner = ProductionExecutionBootstrap(settings, store)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                _retain_actual_unstarted_graph(owner, source)
                bundle = source._bundle
                with _readiness_entries() as (entered, calls):
                    observer = None
                    closing = None
                    try:
                        observer = asyncio.create_task(owner.start_paper())
                        await entered.wait()
                        retained = owner._paper_startup
                        assert retained is not None
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await observer
                        assert owner._paper_startup is retained
                        assert not retained.done()
                        assert owner._paper_service is None
                        assert owner.inputs is None
                        assert vars(store)["_paper"] is None
                        closing = asyncio.create_task(owner.reap())
                        await asyncio.sleep(0)  # One scheduler turn, not a poll/deadline extension.
                        assert not closing.done()
                        before_retired = owner.workers_retired
                        assert before_retired is False
                        assert _original_paper_funding_transport_state(bundle._transport) == (
                            clock,
                            False,
                        )
                        await closing
                        assert owner.workers_retired
                        assert owner._paper_startup is retained
                        assert retained.done()
                        assert retained.result() is None
                        assert _original_paper_funding_transport_state(bundle._transport) == (
                            clock,
                            False,
                        )  # Borrowed graph stays with its owner.
                        assert len(calls) == 1
                    finally:
                        if observer is not None and not observer.done():
                            observer.cancel()
                            with pytest.raises(asyncio.CancelledError):
                                await observer
                        if closing is None:
                            closing = asyncio.create_task(owner.reap())
                        await closing

        run_async(scenario())
        assert core_census(writer) == before
