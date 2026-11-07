"""Consumed default factory refusals; these are ordinary DATA/native Store controls."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from threading import Event, Thread

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl.test_clock_service import _parts
from tests.unit.service.test_app import FakeWiring, make_ports, settings_at
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    restore_durable_binance_clock_bundle,
)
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


class VaultStateData:
    """Public barrier result; no real key descriptor or vault custody claim."""

    def __init__(self) -> None:
        self.entered, self.release = Event(), Event()
        self.calls = 0

    def state(self) -> str:
        self.calls += 1
        self.entered.set()
        self.release.wait()
        return "KEY_MISSING"


def test_actual_preflight_cancellation_reuses_same_completed_store_open(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    vault = VaultStateData()

    async def scenario() -> None:
        first = asyncio.create_task(owner.prepare(vault))
        second = None
        try:
            assert await asyncio.to_thread(vault.entered.wait, 5)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            second = asyncio.create_task(owner.prepare(vault))
            await asyncio.sleep(0)
            assert not second.done()
            assert vault.calls == 1
        finally:
            vault.release.set()
        assert second is not None
        result = await second
        assert await owner.prepare(vault) is result
        assert result.vault_state == "KEY_MISSING"
        assert vault.calls == 1
        assert store.core_writer.clock is clock
        await owner.reap()
        assert owner.workers_retired

    # Store.open_writer itself refuses a second open, so reuse must pass through
    # the exact first physical result, not silently call a second constructor.
    try:
        asyncio.run(scenario())
    finally:
        vault.release.set()
        store.close()


def test_retained_restore_waits_for_paired_native_writer_without_finite_probe(
    tmp_path: Path,
) -> None:
    """SystemClock/native Store wait only; missing financial genesis stays unavailable."""

    clock = SystemClock()
    store = ExecutionStoreRuntime(
        clock, journal_timeout_ms=500
    )  # Finite-probe timeout is the subject.
    store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
    owner = store.core_writer
    entered, release, finished = Event(), Event(), Event()
    errors: list[BaseException] = []
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    parts = _parts()

    def hold_writer() -> None:
        def held(_writer: object) -> None:
            entered.set()
            assert release.wait(wait_s)

        owner.call(held, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    def restore() -> None:
        try:
            restore_durable_binance_clock_bundle(
                settings=parts.settings,
                transport=parts.transport,
                clock=clock,
                budgets=default_budgets(parts.settings, clock),
                store=store,
            )
        except BaseException as error:  # noqa: BLE001 -- Observe the actual native worker outcome.
            errors.append(error)
        finally:
            finished.set()

    holder, worker = Thread(target=hold_writer), Thread(target=restore)
    try:
        holder.start()
        assert entered.wait(wait_s)
        worker.start()
        # 500 ms is the deterministic observation subject, not a functional write budget.
        assert not finished.wait(0.6)
        assert not owner.closed
        release.set()
        worker.join(wait_s)
        holder.join(wait_s)
        assert not worker.is_alive()
        assert not holder.is_alive()
        assert len(errors) == 1
        assert str(errors[0]) == "NATIVE_FINANCIAL_PUBLICATION_UNAVAILABLE"
        assert parts.transport.requests == []
        assert store.core_writer is owner
    finally:
        release.set()
        if worker.ident is not None:
            worker.join(wait_s)
        if holder.ident is not None:
            holder.join(wait_s)
        store.close()
