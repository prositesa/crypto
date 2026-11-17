"""Consumed default factory refusals; these are ordinary DATA/native Store controls."""

import asyncio
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from threading import Event
from types import FrameType
from typing import Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import FakeWiring, make_ports, settings_at
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.store.connection import WriterConnection
from trader.store.errors import StoreError, StoreRefusal
from trader.store.market_schema import MarketSchemaOwner
from trader.store.migrate import SchemaFact, SchemaKind, migration
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.settings import SynchronousMode
from trader.sys.service import app
from trader.sys.service.admin_reads import SchemaReads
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


class _MetaStartupProfile:
    """Observe original native calls, optionally suspend the actual Market worker."""

    def __init__(
        self,
        owner: ProductionExecutionBootstrap,
        mode: Literal["observe", "hold", "revoke_before_market"],
    ) -> None:
        self.owner, self.mode = owner, mode
        self.entered, self.release = Event(), Event()
        self.opened: list[tuple[str, SynchronousMode, int]] = []
        self.market: MarketSchemaOwner | None = None
        self.calls = 0
        self.previous = threading.getprofile()
        self.open_code = vars(WriterConnection)["open"].__func__.__code__
        self.market_code = MarketSchemaOwner._work.__code__
        self.constructor_code = MarketSchemaOwner.__init__.__code__
        self.grade_code = ExecutionStoreRuntime.grade.__code__

    def observe(self, frame: FrameType, event: str, result: object) -> None:
        if (
            event == "return"
            and frame.f_code is self.open_code
            and type(result) is WriterConnection
        ):
            settings = result.settings
            self.opened.append((settings.path.name, settings.synchronous, threading.get_ident()))
        if event == "return" and frame.f_code is self.constructor_code:
            market = frame.f_locals["self"]
            assert type(market) is MarketSchemaOwner
            self.market = market
        if (
            event == "return"
            and frame.f_code is self.grade_code
            and frame.f_locals["self"] is self.owner._store
            and self.mode == "revoke_before_market"
        ):
            self.owner.revoke()
        if (
            event == "call"
            and frame.f_code is self.market_code
            and frame.f_locals["operation"] == "open"
        ):
            self.calls += 1
            if self.mode == "hold":
                self.entered.set()
                if not self.release.wait(5):
                    raise TimeoutError("TEST_MARKET_WORKER_NOT_RELEASED")

    def install(self) -> None:
        threading.setprofile(self.observe)

    def restore(self) -> None:
        self.release.set()
        threading.setprofile(self.previous)


def test_native_preflight_installs_genuine_market_before_schema_reader_capture(
    tmp_path: Path,
) -> None:
    settings, clock = settings_at(tmp_path), SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner, vault = ProductionExecutionBootstrap(settings, store), VaultStateData()
    vault.release.set()
    probe = _MetaStartupProfile(owner, "observe")
    probe.install()

    async def scenario() -> None:
        reader = None
        try:
            first = await owner.prepare(vault)
            assert await owner.prepare(vault) is first
            assert first.schema.database_name == "core.db"
            assert first.schema.version == migration(SchemaKind.CORE).version
            assert first.vault_state == "KEY_MISSING"
            reader = SchemaReads(store)
            pair = await reader.read()
            assert pair is not None
            assert all(type(fact) is SchemaFact for fact in pair)
            assert [fact.database_name for fact in pair] == ["core.db", "market.db"]
            assert pair[1].version == migration(SchemaKind.MARKET).version
            assert pair[1].checksum == migration(SchemaKind.MARKET).checksum
            assert probe.market is not None
            assert probe.market.clock is clock
            assert store.core_writer.clock is clock
            assert probe.calls == 1
            assert vault.calls == 1
        finally:
            if reader is not None:
                await reader.reap()
            await owner.reap()
        assert owner.workers_retired

    try:
        asyncio.run(scenario())
    finally:
        store.close()
        probe.restore()
    assert probe.market is not None
    assert probe.market.closed
    assert all(not thread.is_alive() for thread in probe.market._executor._threads)
    assert [(name, mode) for name, mode, _ in probe.opened] == [
        ("core.db", SynchronousMode.FULL),
        ("market.db", SynchronousMode.FULL),
        ("market.db", SynchronousMode.NORMAL),
    ]
    assert all(ident != threading.get_ident() for _, _, ident in probe.opened)


def test_native_preflight_revoke_after_core_prevents_market_and_vault_consumption(
    tmp_path: Path,
) -> None:
    settings, clock = settings_at(tmp_path), SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner, vault = ProductionExecutionBootstrap(settings, store), VaultStateData()
    vault.release.set()
    probe = _MetaStartupProfile(owner, "revoke_before_market")
    probe.install()

    async def scenario() -> None:
        try:
            with pytest.raises(RuntimeInputsUnavailableError, match="NATIVE_PREFLIGHT_REVOKED"):
                await owner.prepare(vault)
            assert probe.calls == 0
            assert probe.market is None
            assert vault.calls == 0
            assert not (settings.bootstrap.data_path() / "market.db").exists()
        finally:
            await owner.reap()
        assert owner.workers_retired

    try:
        asyncio.run(scenario())
    finally:
        store.close()
        probe.restore()
    assert [name for name, _, _ in probe.opened] == ["core.db"]


def test_native_preflight_cancelled_observer_retains_actual_market_worker_until_reaped(
    tmp_path: Path,
) -> None:
    settings, clock = settings_at(tmp_path), SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner, vault = ProductionExecutionBootstrap(settings, store), VaultStateData()
    vault.release.set()
    probe = _MetaStartupProfile(owner, "hold")
    probe.install()

    async def scenario() -> None:
        first = asyncio.create_task(owner.prepare(vault))
        retirement: asyncio.Task[None] | None = None
        try:
            assert await asyncio.to_thread(probe.entered.wait, 5)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            owner.revoke()
            retirement = asyncio.create_task(owner.reap())
            await asyncio.sleep(0)
            assert not retirement.done()
            assert owner._preflight_job is not None
            assert not owner._preflight_job.physical_reaped
            assert probe.calls == 1
            assert vault.calls == 0
            assert store.schema_read_context() is not None
        finally:
            probe.release.set()
            if not first.done():
                await first
            if retirement is not None:
                await retirement
            else:
                await owner.reap()
        assert owner.workers_retired
        assert probe.calls == 1
        assert owner.closed_now()
        with pytest.raises(RuntimeInputsUnavailableError, match="NATIVE_PREFLIGHT_OWNER_REVOKED"):
            await owner.prepare(vault)

    try:
        asyncio.run(scenario())
    finally:
        probe.release.set()
        store.close()
        probe.restore()
    assert probe.market is not None
    assert probe.market.closed
    assert all(not thread.is_alive() for thread in probe.market._executor._threads)


def test_native_preflight_cancelled_observer_reuses_completed_market_once(
    tmp_path: Path,
) -> None:
    settings, clock = settings_at(tmp_path), SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner, vault = ProductionExecutionBootstrap(settings, store), VaultStateData()
    probe = _MetaStartupProfile(owner, "observe")
    probe.install()

    async def scenario() -> None:
        first = asyncio.create_task(owner.prepare(vault))
        second = None
        try:
            try:
                assert await asyncio.to_thread(vault.entered.wait, 5)
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first
                second = asyncio.create_task(owner.prepare(vault))
                await asyncio.sleep(0)
                assert not second.done()
                assert probe.calls == 1
            finally:
                vault.release.set()
            assert second is not None
            result = await second
            assert await owner.prepare(vault) is result
            assert result.vault_state == "KEY_MISSING"
            assert probe.calls == 1
            assert vault.calls == 1
        finally:
            vault.release.set()
            await owner.reap()
        assert owner.workers_retired

    try:
        asyncio.run(scenario())
    finally:
        vault.release.set()
        store.close()
        probe.restore()
    assert probe.market is not None
    assert probe.market.closed
    assert [name for name, _, _ in probe.opened].count("core.db") == 1


def test_native_preflight_market_open_failure_retains_primary_and_prevents_publication(
    tmp_path: Path,
) -> None:
    settings, clock = settings_at(tmp_path), SystemClock()
    market_path = settings.bootstrap.data_path() / "market.db"
    market_path.mkdir(parents=True)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner, vault = ProductionExecutionBootstrap(settings, store), VaultStateData()
    vault.release.set()

    async def scenario() -> None:
        try:
            with pytest.raises(StoreError) as caught:
                await owner.prepare(vault)
            assert caught.value.refusal is StoreRefusal.PATH_INVALID
            assert owner._preflight_job is not None
            assert owner._preflight_job.last_error == type(caught.value).__name__
            assert owner._known_preflight() is None
            assert vault.calls == 0
            assert store.market_schema_fact() is None
            with pytest.raises(
                RuntimeInputsUnavailableError, match="NATIVE_PREFLIGHT_RESULT_MISSING"
            ):
                await owner.prepare(vault)
        finally:
            await owner.reap()
        assert owner.workers_retired
        assert owner._known_preflight() is None
        assert market_path.is_dir()

    try:
        asyncio.run(scenario())
    finally:
        store.close()
