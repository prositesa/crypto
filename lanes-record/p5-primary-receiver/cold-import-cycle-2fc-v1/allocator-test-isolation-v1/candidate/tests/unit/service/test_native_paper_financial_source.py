"""Actual Core/public DATA construction boundaries; healthy funding is separate.

No native publications or clock samples are installed by these fixtures. A real
unstarted original public composition must refuse unavailable instrument facts.
"""

import asyncio
import sys
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service.test_paper_profiles import _core
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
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
) -> Iterator[tuple[Settings, ExecutionStoreRuntime, WriterThread]]:
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (
        row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
        row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
    )
    with _core(directory, clock, rows) as (settings, store):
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


_CONSTRUCTOR_CONTROL = """import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path[:0] = [str(root / "src"), str(root)]
import pytest
from tests.unit.service import test_native_paper_financial_source as defining

assert Path(defining.__file__).resolve() == (
    root / "tests/unit/service/test_native_paper_financial_source.py"
)
with pytest.MonkeyPatch.context() as patch:
    defining._exercise_original_constructor_refusal(Path(sys.argv[2]), patch, sys.argv[3])
print("PAPER_FINANCIAL_CONSTRUCTOR_REFUSED_CALLBACK_ZERO_CORE_UNCHANGED")
"""


@pytest.mark.parametrize("method", ["__init__", "__new__"])
def test_original_factory_refuses_replaced_constructor_before_donated_callback(
    tmp_path: Path,
    method: str,
) -> None:
    # Restoring __new__ in the type namespace does not restore CPython's tp_new slot.
    # Keep the original hostile exercise in a fresh process, with actual retirement.
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _CONSTRUCTOR_CONTROL,
            str(root),
            str(tmp_path),
            method,
        ],
        cwd=root,
        env=None,
        timeout_s=FUNCTIONAL_SECONDS,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stderr == "", result.stderr
    assert result.stdout.splitlines() == [
        "PAPER_FINANCIAL_CONSTRUCTOR_REFUSED_CALLBACK_ZERO_CORE_UNCHANGED"
    ]


def _exercise_original_constructor_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    clock = SystemClock()
    with actual_core(tmp_path, clock) as (settings, store, owner):
        before = core_census(owner)
        calls: list[None] = []

        def donated(*_args: Any, **_kwargs: Any) -> None:
            calls.append(None)
            raise AssertionError("a replacement constructor executed")

        async def scenario() -> None:
            async with actual_unstarted_public_source(clock) as source:
                with monkeypatch.context() as patch:
                    patch.setattr(NativePaperFinancialSource, method, donated, raising=False)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_FINANCIAL_CONSTRUCTOR_CHANGED$",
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
        assert calls == []
        assert core_census(owner) == before
        assert not (Path(settings.bootstrap.paths.data_dir) / "paper.db").exists()
