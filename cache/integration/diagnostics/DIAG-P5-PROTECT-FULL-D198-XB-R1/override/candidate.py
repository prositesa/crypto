"""Actual Core/public DATA construction boundaries; healthy funding is separate.

No native publications or clock samples are installed by these fixtures. A real
unstarted original public composition must refuse unavailable instrument facts.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_paper_profiles import _core
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS, PROTECT_VERIFY_DEADLINE_MS
from trader.config.settings import Settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialUnavailableError,
    load_native_flat_financial_source,
)
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import InstrumentKey

BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@contextmanager
def actual_core(
    directory: Path,
    clock: SystemClock,
    *,
    production_defaults: bool = False,
) -> Iterator[tuple[Settings, ExecutionStoreRuntime, WriterThread]]:
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (
        ()
        if production_defaults
        else (
            row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
            row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
            row(PROTECT_VERIFY_DEADLINE_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
        )
    )
    journal_timeout_ms = FUNCTIONAL_JOURNAL_WAIT_MS
    if production_defaults:
        default_wait = key.default.value
        assert type(default_wait) is int
        journal_timeout_ms = default_wait
    with _core(directory, clock, rows, journal_timeout_ms=journal_timeout_ms) as (settings, store):
        # Capture the actual owner outside its callbacks and the caller loop.
        owner = store.startup_call(lambda actual, _writer: actual)
        yield settings, store, owner


@asynccontextmanager
async def actual_unstarted_public_source(clock: SystemClock) -> AsyncIterator[BinanceMarketSource]:
    wiring = BinanceMarketWiring.production()
    async with wiring.runtime(clock) as runtime:
        source = runtime.hub._store._source_operations._sink
        assert type(source) is BinanceMarketSource
        assert not runtime.hub.running
        assert type(source._bundle._transport) is Httpx2Transport
        assert source._bundle._transport._in_flight == 0
        yield source


def core_census(owner: WriterThread) -> object:
    return owner.call(
        lambda writer: (
            AuditLog(writer, owner.clock).verify(),
            writer.query("SELECT * FROM config ORDER BY key"),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_actual_unstarted_public_facts_cannot_become_financial_genesis(tmp_path: Path) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, owner):
        before = core_census(owner)

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                transport = source._bundle._transport
                assert type(transport) is Httpx2Transport
                with pytest.raises(
                    PaperConfigurationUnavailable,
                    match=r"^PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE$",
                ):
                    await asyncio.to_thread(
                        load_native_flat_financial_source,
                        settings,
                        store,
                        source,
                        (BTC,),
                        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_NS,
                    )
                assert transport._in_flight == 0

        run_async(scenario())
        assert core_census(owner) == before
        assert not (Path(settings.bootstrap.paths.data_dir) / "paper.db").exists()


def test_foreign_actual_system_clock_refuses_before_any_core_read_or_paper_open(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, owner):
        before = core_census(owner)

        async def scenario() -> None:
            async with actual_unstarted_public_source(SystemClock()) as source:
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_FINANCIAL_ONE_SYSTEM_CLOCK_REQUIRED$",
                ):
                    await asyncio.to_thread(
                        load_native_flat_financial_source,
                        settings,
                        store,
                        source,
                        (BTC,),
                        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_NS,
                    )

        run_async(scenario())
        assert core_census(owner) == before
        assert not (Path(settings.bootstrap.paths.data_dir) / "paper.db").exists()
