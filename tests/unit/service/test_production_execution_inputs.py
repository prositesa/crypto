"""Consumed default factory refusals; these are ordinary DATA/native Store controls."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import FakeWiring, make_ports, settings_at
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.clock import Clock, SystemClock
from trader_domain.health_wire import CoreHealth
from trader_domain.market_models import StreamHost


def test_default_factory_calls_actual_owner_and_keeps_missing_inputs_unavailable(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)

    async def scenario() -> None:
        execution = owner.factory.create(settings, store)
        assert execution.borrowed_store is store
        try:
            with pytest.raises(
                RuntimeInputsUnavailableError, match="EXISTING_NATIVE_FINANCIAL_INPUTS_REQUIRED"
            ):
                await execution.start()
            assert not bool(execution.disposal_ready)
        finally:
            # A missing prerequisite is not authority, but all actual pools still retire.
            await execution.reap()
            await owner.reap()
        assert execution.disposal_ready
        assert owner.workers_retired
        assert owner.disposal_ready
        assert owner.inputs is None

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_revoked_default_owner_cannot_create_late_execution_inputs(tmp_path: Path) -> None:
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    owner.revoke()
    try:
        with pytest.raises(RuntimeInputsUnavailableError, match="EXECUTION_INPUT_OWNER_CHANGED"):
            owner.open_inputs(settings, store)
        assert owner.inputs is None
        assert owner.non_flat() is None
        assert owner.last_protect_verified_ns() is None
    finally:
        asyncio.run(owner.reap())
        store.close()


def test_service_pending_observation_retains_same_startup_on_cancel_until_release(  # noqa: PLR0915 -- One complete cancellation/retirement schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Public DATA market seam; real service task/Store/retirement, no account authority."""
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    events: list[str] = []
    public = FakeWiring(events)
    calls = 0

    async def scenario() -> None:
        entered = asyncio.Event()
        release = asyncio.Event()
        observed = asyncio.Event()

        @asynccontextmanager
        async def runtime(
            current_clock: Clock, *, coinm_host: StreamHost | None = None
        ) -> AsyncIterator[MarketRuntime]:
            nonlocal calls
            assert current_clock is clock
            assert coinm_host is None
            calls += 1
            entered.set()
            await release.wait()
            async with public.runtime(current_clock) as value:
                yield value

        monkeypatch.setattr(owner, "runtime", runtime)
        original_write = app.Heartbeat.write

        def write(heartbeat: app.Heartbeat, health: CoreHealth) -> None:
            original_write(heartbeat, health)
            assert health.service_state == "STARTING"
            observed.set()

        monkeypatch.setattr(app.Heartbeat, "write", write)
        ports = replace(
            make_ports(events, clock=clock),
            store=store,
            wiring=owner,
            bootstrap=owner,
            execution=None,
        )
        service = asyncio.create_task(app.run_service(settings, ports))
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            await asyncio.wait_for(observed.wait(), timeout=5)
            assert calls == 1
            assert not owner.closed_now()
            service.cancel()
            await asyncio.sleep(0)
            assert not service.done()
            assert "vault.close" not in events
            assert "socket.start" not in events
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await service
        assert calls == 1
        assert owner.closed_now()
        assert owner.workers_retired
        assert "socket.start" not in events
        assert events.count("vault.close") == 1

    try:
        asyncio.run(scenario())
    finally:
        store.close()
