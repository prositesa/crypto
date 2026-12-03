"""Production service starts PAPER while original LIVE safety remains unavailable."""

import asyncio
import grp
import io
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_default_paper_full_path as paper_cases
from tests.unit.service.test_app import FakeVault, settings_at
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition, app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import SystemClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState


def test_actual_app_keeps_paper_when_live_safety_is_pending(  # noqa: PLR0915 -- One real service lifetime and its original shutdown.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Synthetic unrestored LIVE genesis grants no account, keys, or LIVE readiness."""
    settings = settings_at(tmp_path)
    monkeypatch.setattr(
        admin_composition, "EMERGENCY_DIRECTORY", settings.bootstrap.data_path() / "emergency"
    )
    monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getegid()))
    monkeypatch.setattr(type(settings.bootstrap), "tool_socket_path", lambda _config: None)
    output = io.StringIO()
    log = app.JsonLog(output)
    ports = app.production_ports(settings, app.KeyDescriptor(None), log)
    ports = replace(ports, vault=FakeVault([], "KEY_MISSING"), brain_factory=None)
    assert isinstance(ports.clock, SystemClock)
    assert isinstance(ports.store, ExecutionStoreRuntime)
    assert isinstance(ports.bootstrap, ProductionExecutionBootstrap)
    owner, store, clock = ports.bootstrap, ports.store, ports.clock
    world = live_world()
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=world.state.scope,
        equity=world.state.ledger.equity,
        durable=True,
        now_ns=clock.now_utc_ns(),
    )
    seed = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        seed.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        seed_writer = seed.core_writer
        seed_writer.call(
            lambda _writer: DurableRiskPublication(
                seed_writer,
                states=(state,),
                ledgers=(empty_ledger(RiskBook.LIVE),),
                clock_config=replace(clock_config(world), clock=clock),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    finally:
        seed.close()

    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            rig.clock = clock
            peer.serve_rest(rig)
            initial = (rig, streams, settings, store)
            done = asyncio.Event()
            stop = asyncio.Event()
            records: list[tuple[str, object]] = []
            original_emit = log.emit

            def observe(event: str, **fields: str | int | None) -> None:
                original_emit(event, **fields)
                records.append((event, fields.get("state")))
                if event == "execution" and fields.get("state") == "UNCOMPOSED":
                    done.set()

            monkeypatch.setattr(log, "emit", observe)
            with (
                paper_cases._one_listed_contract(rig),
                bootstrap_cases._declared_peer_inputs(owner, rig, streams, monkeypatch),
                paper_cases._startup_primary_peer(owner, initial),
            ):
                task = asyncio.create_task(app.run_service(settings, ports, stop=stop))
                waiter = asyncio.create_task(done.wait())
                try:
                    finished, _ = await asyncio.wait(
                        (task, waiter),
                        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if task in finished:
                        task.result()
                    assert waiter in finished
                    assert ("paper", "INITIALIZED") in records
                    service = owner.paper_service_for_admin()
                    assert service is not None
                    runtime = service.runtime
                    assert runtime is not None
                    assert runtime.require_started_repository() is not None
                    assert owner.inputs is not None
                    assert owner.inputs.registry is None
                finally:
                    stop.set()
                    await task
                    waiter.cancel()
                    await asyncio.gather(waiter, return_exceptions=True)

    run_async(scenario())


def test_actual_keyless_app_starts_paper_without_a_live_financial_root(  # noqa: PLR0915 -- One native startup and shutdown lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The production service starts its PAPER owner with the actual LIVE root absent."""
    settings = settings_at(tmp_path)
    monkeypatch.setattr(
        admin_composition, "EMERGENCY_DIRECTORY", settings.bootstrap.data_path() / "emergency"
    )
    monkeypatch.setattr(grp, "getgrnam", lambda _name: SimpleNamespace(gr_gid=os.getegid()))
    monkeypatch.setattr(type(settings.bootstrap), "tool_socket_path", lambda _config: None)
    log = app.JsonLog(io.StringIO())
    ports = app.production_ports(settings, app.KeyDescriptor(None), log)
    ports = replace(ports, vault=FakeVault([], "KEY_MISSING"), brain_factory=None)
    assert isinstance(ports.clock, SystemClock)
    assert isinstance(ports.store, ExecutionStoreRuntime)
    assert isinstance(ports.bootstrap, ProductionExecutionBootstrap)
    owner, store, clock = ports.bootstrap, ports.store, ports.clock

    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            rig.clock = clock
            peer.serve_rest(rig)
            initial = (rig, streams, settings, store)
            done, stop = asyncio.Event(), asyncio.Event()
            records: list[tuple[str, object]] = []
            original_emit = log.emit

            def observe(event: str, **fields: str | int | None) -> None:
                original_emit(event, **fields)
                records.append((event, fields.get("state")))
                if event == "execution" and fields.get("state") == "UNCOMPOSED":
                    done.set()

            monkeypatch.setattr(log, "emit", observe)
            with (
                paper_cases._one_listed_contract(rig),
                bootstrap_cases._declared_peer_inputs(owner, rig, streams, monkeypatch),
                paper_cases._startup_primary_peer(owner, initial),
            ):
                task = asyncio.create_task(app.run_service(settings, ports, stop=stop))
                waiter = asyncio.create_task(done.wait())
                try:
                    finished, _ = await asyncio.wait(
                        (task, waiter),
                        timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if task in finished:
                        task.result()
                    assert waiter in finished
                    assert ("paper", "INITIALIZED") in records
                    service = owner.paper_service_for_admin()
                    assert service is not None
                    runtime = service.runtime
                    assert runtime is not None
                    assert runtime.require_started_repository() is not None
                    assert service._inputs.public_source is owner._paper_public_source
                    assert service._inputs.store is store
                    assert service._inputs.clock is clock
                    assert owner.metadata_publication() is None
                    assert owner.inputs is None
                    assert ("execution", "UNCOMPOSED") in records
                finally:
                    stop.set()
                    await task
                    waiter.cancel()
                    await asyncio.gather(waiter, return_exceptions=True)

    run_async(scenario())
