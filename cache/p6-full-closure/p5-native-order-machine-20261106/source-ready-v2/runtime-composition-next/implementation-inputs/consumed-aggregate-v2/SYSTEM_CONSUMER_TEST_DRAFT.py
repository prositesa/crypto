"""UNRUN draft for Root's SAME E17 test_runtime_inputs.py lease.

Binding/ordering only: original ManualClock native Store fixture, real Engine/OMS
actors, and deliberately failed registry/deny-only startup. This grants no native
registry/source/venue/SafeBox readiness or timing/performance acceptance. The
existing SYSTEM real-Clock/20k/held-Writer evidence remains separate.
Do not import/run this ignored artifact before Root's selector/input preflight.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import replace
from types import CodeType
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import BOUNDS, TIMING, NativePlans, Uncertainty
from tests.unit.execution.test_reservations_handoff import HandoffRig, handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.service.test_system_startup_recovery import _system_settings
from tests.unit.sys.venues.mv21_support import make_world, staged_registry
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.engine import ExecEngine
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.marketdata.session import MarketHub
from trader.recon.recovery import BootClockGate, SafeBoxState, SafeBoxStatus
from trader.sys.power.boot import read_boot_id
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.oms_runtime import ExecutionFactory, ExecutionInputs
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader.sys.venues.start import VenueStart, VenueStartPorts
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import ContractVenue, VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.oms_runtime import AsyncOmsRuntime, OmsRuntime
    from trader.sys.venues.registry import VenueFinished, VenueParts, VenueRegistry


class _DenyAggregate:
    async def restore(
        self, *, reconciled: bool, unknown: frozenset[VenueId], corrected_now_ns: int
    ) -> NoReturn:
        raise AssertionError("deny-only startup must not reach an aggregate restore")


def _deny_start_ports(clock: ManualClock, venues: frozenset[VenueId]) -> VenueStartPorts:
    async def no_scan() -> NoReturn:
        raise AssertionError("no fabricated JournalScan is permitted")

    async def no_pause() -> NoReturn:
        raise AssertionError("deny-only startup must stop before a pause")

    return VenueStartPorts(
        clock=clock,
        # Original BootClockGate must really refuse this deliberately future mark.
        clock_gate=BootClockGate(clock=clock, mark_utc_ns=clock.now_utc_ns() + 1),
        safebox=lambda: SafeBoxStatus(SafeBoxState.HALT, venues),
        store_check=lambda: False,
        journal_scan=no_scan,
        corrected_utc_ns=lambda: None,
        live_authorization_valid=lambda: False,
        notify=lambda _notice: None,
        pause=no_pause,
        venue_restores={},
        aggregate_restores={RiskBook.LIVE: _DenyAggregate()},
        durable_books=frozenset({RiskBook.LIVE}),
    )


def _deny_finisher(_parts: VenueParts) -> VenueFinished:
    raise RuntimeInputsUnavailableError("DECLARED_TEST_FINISHER_UNAVAILABLE")


@contextmanager
def _system_consumer_world(
    tmp_path: Path, phase: str
) -> Iterator[tuple[Settings, RuntimeInputs, HandoffRig, VenueRegistry]]:
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        # make_world advances its ManualClock; never pass it a SystemClock.
        data = make_world(clock=clock)
        registry = staged_registry(data, frozenset({RiskBook.LIVE}))
        ports = _deny_start_ports(clock, registry.venues)
        if phase == "finalized_failed":
            registry.finalize({})
            startup, finishers, staged_ports = VenueStart(registry, ports), None, None
        else:
            assert phase == "staged"
            startup = None
            finishers = {venue: _deny_finisher for venue in registry.venues}
            staged_ports = ports
        model = native_world(bind=False)
        transport = ScriptedTransport(clock)
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        source = build_binance_market_source(bundle)
        hub = MarketHub(
            replace(
                model.parts,
                clock=clock,
                transport=LoggingTransport(clock, []),
                rest=bundle.metered_rest,
                clock_service=bundle.service,
                source_writer=source.writer,
                waiter=VirtualWaiter(clock),
            ),
            model.config,
        )
        source.bind(hub)
        inputs = RuntimeInputs(
            settings,
            current.runtime,
            bundle,
            source,
            hub,
            registry=registry,
            startup=startup,
            staged_finishers=finishers,
            startup_ports=staged_ports,
        )
        # Container for the SAME concrete owners, not a substitute admission.
        bound = HandoffRig(current.runtime, inputs.financial, inputs.risk, current.world)
        try:
            yield settings, inputs, bound, registry
            assert transport.requests == []
        finally:
            registry.close()


@pytest.mark.parametrize("phase", ["staged", "finalized_failed"])
def test_actual_all_actor_system_scan_precedes_deny_only_venue_start(
    tmp_path: Path, phase: str
) -> None:
    with _system_consumer_world(tmp_path, phase) as (settings, inputs, risk, registry):
        engines: list[ExecEngine] = []
        retained: list[NativeOrderRecords] = []
        boot = read_boot_id()

        def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
            assert config is settings and store is inputs.store
            governor = RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, store.clock, WeightBudget
            )
            faces = tuple(
                compose_trade_face(
                    VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
                    store.clock,
                    gate=SignedVenueClient(store.clock, profile_source=None, live_lock=None),
                    registry=RegistryInput(
                        RegistryData(RegistryBinding(row_for(segment, WriteOperation.ORDER_NEW), PIN)),
                        PIN,
                    ),
                    contexts=StoreDispatchContexts(store.journal, boot_id=boot, bounds=BOUNDS),
                    governor=governor,
                )
                for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
            )
            records = NativeOrderRecords(config, store, inputs.financial, faces[0], boot_id=boot)
            retained.append(records)

            def build(native: OmsRuntime) -> tuple[ExecEngine, ...]:
                actors = tuple(
                    ExecEngine(
                        clock=store.clock,
                        journal=native._journal,
                        writes=face,
                        rows=WRITE_TABLE,
                        admission=inputs._admission,
                        plans=NativePlans(risk),
                        uncertainty=Uncertainty(),
                        orders=records,
                        oms=native._oms,
                        outcomes=native._publication,
                        occupancy=Vacant(),
                        intake=inputs.intake,
                        timing=TIMING,
                        boot_id=boot,
                        system=native._journal,
                    )
                    for face in faces
                )
                engines.extend(actors)
                return actors

            return ExecutionInputs(inputs.financial, build)

        async def scenario() -> None:
            factory = ExecutionFactory(open_inputs)
            owner = factory.create(settings, inputs.store)
            try:
                await owner.start()
                factory.bind(owner)
                assert len(engines) == 2 and len(retained) == 1
                assert owner._registration_closed and set(owner._engine_actors) == set(engines)
                native = owner._native
                assert native is not None
                assert await asyncio.to_thread(native._journal.load_keys) == ()
                assert all(e._journal is e._system is native._journal for e in engines)
                assert all(e._admission is inputs._admission and e._intake is inputs.intake for e in engines)
                events: list[tuple[str, object, object]] = []
                returns: list[ExecEngine] = []
                overflow: list[bool] = []
                monitor = sys.monitoring
                originals = (ExecEngine._resume_system, NativeLocalStateSource.start, VenueStart.run)
                codes = tuple(function.__code__ for function in originals)
                untouched = tuple(monitor.get_tool(index) for index in range(6))
                tool = next(index for index in range(6) if untouched[index] is None)

                def note(kind: str, actor: object, task: object) -> None:
                    if len(events) >= 32:
                        overflow.append(True)
                    else:
                        events.append((kind, actor, task))

                def started(code: CodeType, _offset: int) -> None:
                    task = asyncio.current_task()
                    if code is codes[0]:
                        user = owner._users.get(task) if task is not None else None
                        note("resume-start", None if user is None else user[2], task)
                    elif code is codes[1]:
                        note("source-start", None, task)
                    elif code is codes[2]:
                        note("venue-start", None, task)

                def returned(code: CodeType, _offset: int, value: object) -> None:
                    assert code is codes[0]
                    task = asyncio.current_task()
                    user = owner._users.get(task) if task is not None else None
                    actor = None if user is None else user[2]
                    # This is the actual original async return, not manufactured DATA.
                    assert type(value) is tuple and value == ()
                    if type(actor) is ExecEngine:
                        returns.append(actor)
                    note("resume-return", actor, task)

                monitor.use_tool_id(tool, "e17-actual-system-before-start")
                try:
                    assert monitor.get_events(tool) == 0
                    assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
                    assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
                    monitor.set_local_events(tool, codes[0], monitor.events.PY_START | monitor.events.PY_RETURN)
                    for code in codes[1:]:
                        monitor.set_local_events(tool, code, monitor.events.PY_START)
                    await inputs.start_execution(owner)
                finally:
                    for code in codes:
                        monitor.set_local_events(tool, code, 0)
                    monitor.register_callback(tool, monitor.events.PY_START, None)
                    monitor.register_callback(tool, monitor.events.PY_RETURN, None)
                    assert monitor.get_events(tool) == 0
                    monitor.free_tool_id(tool)
                    assert tuple(monitor.get_tool(index) for index in range(6)) == untouched
                    assert originals == (ExecEngine._resume_system, NativeLocalStateSource.start, VenueStart.run)
                assert not overflow
                assert returns == engines  # Every original actor, once, in captured order.
                assert [kind for kind, _actor, _task in events] == [
                    "resume-start", "resume-return", "resume-start", "resume-return", "venue-start"
                ]
                assert all(task is inputs._starting for _kind, _actor, task in events)
                assert not any(e._submitted for e in engines)
                assert owner._users == {} and owner._system_unobserved == {}
                assert registry.bundles() == ()
                startup = inputs._startup
                assert type(startup) is VenueStart
                assert not startup.report.aggregate_open
                assert not startup.report.live_venues
                assert all(startup.entry_refusal(RiskBook.LIVE, venue) is not None for venue in registry.venues)
                assert await asyncio.to_thread(native._journal.load_keys) == ()
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    assert owner.physical_reaped and owner.disposal_ready

        asyncio.run(scenario())
