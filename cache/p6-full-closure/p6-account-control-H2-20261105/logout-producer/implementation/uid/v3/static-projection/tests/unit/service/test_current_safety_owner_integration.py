"""Actual Core/Brain/Safety resource owners with explicit offline business DATA.

Current installation/boot-domain/profile/UID-group fixture inputs are synthetic;
getuid/stat/Store/EJ/journal/socket lifetimes are real. No provider/SO_PEERCRED,
Root approval, readiness, production market/API, canary or target claim follows.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from types import MethodType
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service.test_app import make_ports
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_account_production import _factory_inputs, _released
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition, app, brain
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import BrainServer, CoreServer

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from trader.admin.ctl.market_wiring import MarketConfig
    from trader.config.settings import Settings
    from trader.sys.service.brain import BrainLog
    from trader.sys.service.server import PublicMarketHub
    from trader_domain.clock import Clock
    from trader_domain.health_wire import CoreHealth


def has_cleanup_debt(server: CoreServer) -> bool:
    return server.shutdown_debt


@pytest.mark.usefixtures("status_files")
@pytest.mark.parametrize("cancel", [False, True])
def test_actual_core_brain_and_safety_debt_quiesce_before_shared_store_disposal(  # noqa: PLR0915 -- Complete actual-owner lifetime.
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    cancel: bool,
) -> None:
    settings, clock, _ = _factory_inputs(tmp_path, monkeypatch)
    # Keep sockets short, while the real Store uses the gate's local-disk scratch.
    bootstrap = settings.bootstrap.model_dump()
    bootstrap["paths"]["data_dir"] = str(tmp_path_factory.mktemp("core-disk-DATA"))
    settings = replace(settings, bootstrap=type(settings.bootstrap).model_validate(bootstrap))
    events: list[str] = []
    ports = make_ports(events, clock=clock)
    budget = settings.values["exec.journal.db_timeout_ms"]
    assert type(budget) is int
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=budget)
    emergency = tmp_path / "emergency-DATA"
    emergency.mkdir(mode=0o700)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    SafetyRuntime.provision_fresh(settings, store, emergency).close()
    store.close()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=budget)
    monkeypatch.setattr(admin_composition, "EMERGENCY_DIRECTORY", emergency)
    market = make_hub()
    cores: list[CoreServer] = []
    brains: list[brain.BrainService] = []

    class Wiring:
        def market_settings(self) -> MarketConfig:
            raise AssertionError("Command metadata is outside this lifecycle DATA fixture")

        @asynccontextmanager
        async def runtime(self, clock: Clock, **_kwargs: object) -> AsyncIterator[MarketRuntime]:
            try:
                yield MarketRuntime(
                    hub=market.hub,
                    rest=market.owned_clock.metered,
                    clock=clock,
                    waiter=market.waiter,
                    policy=market.policy,
                    exchange_time=market.owned_clock.service.exchange_time,
                )
            finally:
                await market.hub.stop()
                events.append("market.closed")

    async def case() -> None:  # noqa: PLR0915 -- Keep shared-owner ordering assertions together.
        stop, entered, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        factory = admin_composition.AdminServerFactory(store, settings=settings)

        def core(
            hub: PublicMarketHub,
            health: Callable[[], CoreHealth],
            *,
            path: Path,
            socket_gid: int,
            allowed_uids: frozenset[int],
        ) -> CoreServer:
            result = factory(
                hub, health, path=path, socket_gid=socket_gid, allowed_uids=allowed_uids
            )
            assert type(result) is CoreServer
            cores.append(result)
            return result

        def make_brain(settings: Settings, clock: Clock, log: BrainLog) -> brain.BrainService:
            result = brain.production_brain(settings, clock, log)
            assert type(result.server) is BrainServer
            original = result._close_existing_components

            async def held() -> None:
                entered.set()
                await release.wait()
                await original()
                events.append("brain.closed")

            monkeypatch.setattr(result, "_close_existing_components", held)
            brains.append(result)
            return result

        real_write = app.Heartbeat.write

        def pulse(owner: app.Heartbeat, value: CoreHealth) -> None:
            real_write(owner, value)
            assert cores[0]._brain_admin is brains[0].admin
            assert brains[0].server._server is not None
            stop.set()

        monkeypatch.setattr(app.Heartbeat, "write", pulse)
        actual = replace(
            ports, store=store, wiring=Wiring(), server_factory=core, brain_factory=make_brain
        )
        service = asyncio.create_task(app.run_service(settings, actual, stop=stop))
        try:
            async with asyncio.timeout(settings.bootstrap.service.shutdown_timeout_s):
                await entered.wait()
            server = cores[0]
            callback = server._owned_shutdown
            assert isinstance(callback, MethodType)
            safety = callback.__self__
            assert type(safety) is SafetyRuntime
            ej = safety.emergency
            authority = safety._control._authority
            assert authority is not None
            assert authority._ended
            assert has_cleanup_debt(server)
            assert not ej._closed
            assert os.fstat(ej._file).st_size == ej.capacity
            assert store.core_writer.clock is clock
            assert "market.closed" not in events
            if cancel:
                service.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await service
                assert has_cleanup_debt(server)
                assert not ej._closed
                assert store.core_writer.clock is clock
            release.set()
            if not cancel:
                assert await service == 0
            async with asyncio.timeout(settings.bootstrap.service.shutdown_timeout_s):
                await server.close()
            assert not has_cleanup_debt(server)
            assert safety._emergency._closed
            assert brains[0].runtime.available is False
            assert not brains[0].server.path.exists()
            assert not server.path.exists()
            assert events.index("brain.closed") < events.index("market.closed")
            _released(settings, clock)
        finally:
            release.set()
            await asyncio.gather(service, return_exceptions=True)
            if cores:
                async with asyncio.timeout(settings.bootstrap.service.shutdown_timeout_s):
                    await cores[0].close()
            store.close()

    asyncio.run(case())
