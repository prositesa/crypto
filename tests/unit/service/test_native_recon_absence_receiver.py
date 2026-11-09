"""Actual Source/FULL receiver on declared public read transport DATA.

The original startup, SYSTEM actor, Guard, parser, pass and Writer execute. The
external startup gate deliberately stays held: this is not installed peer,
healthy default factory, exchange permission or whole-phase acceptance.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.recon_real_clock import SystemClockReadDataTransport, UnopenedRealClockStreams
from tests.unit.adapters.binance.test_recon_reads import LISTING, _position_facts_body, sent
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import BOUNDS, TIMING, NativePlans, Uncertainty
from tests.unit.execution.test_reservations_handoff import HandoffRig, handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.service.test_runtime_inputs import _deny_start_ports
from tests.unit.service.test_system_startup_recovery import _system_settings
from tests.unit.sys.venues.mv21_support import make_world, stage_spec
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.base.sbox_verbs import SboxGateReader, read_request_body
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.admin.ctl.market_source import build_binance_market_source
from trader.config.keys import EXEC_SETTLE_WINDOW_MS
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard, GuardJob, GuardJobKind
from trader.execution.protection import ProtectionDesk, ProtectionKeys
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.marketdata.session import MarketHub
from trader.recon.repairs import RepairExecutor
from trader.store.audit_db import AuditLog
from trader.sys.power.boot import read_boot_id
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.guard_group import GuardGroup
from trader.sys.service.oms_runtime import ExecutionFactory, ExecutionInputs
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.recon_runtime import NativeReconHeldError, NativeReconRuntime
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import VenueFinished, stage_registry
from trader.sys.venues.start import VenueStart
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.risk.test_engine_evaluate import World
    from trader.adapters.base.sbox_verbs import GateReadRequest
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.oms_runtime import OmsRuntime
    from trader.sys.venues.registry import VenueParts, VenueRegistry
    from trader_domain.guard_wire import GateOutcome


class _UnusedRepairLookup:
    """A trap for unused repair policy; never an empty native census provider."""

    def binding(self, *_args: object) -> NoReturn:
        raise AssertionError("no repair lookup may donate a native closure")

    def fills(self, *_args: object) -> NoReturn:
        raise AssertionError("no repair lookup may donate native fills")

    def entry_intent(self, *_args: object) -> NoReturn:
        raise AssertionError("no repair lookup may donate an intent")


class _DenyScopedVenueRestore:
    """Complete the real LIVE constructor census; never donate a restore result."""

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> NoReturn:
        del reconciled, corrected_now_ns
        raise AssertionError("deny-only startup must not reach the scoped venue restore")


@dataclass
class _Receiver:
    settings: Settings
    inputs: RuntimeInputs
    risk: HandoffRig
    registry: VenueRegistry
    profile: NativeImageChannelProfile
    opener: NativeReadOpener
    factory: ExecutionFactory
    lanes: list[NativeReconRuntime]
    guards: list[Guard]
    engines: list[ExecEngine]
    mode: list[str]
    requests: list[str]


@dataclass(frozen=True)
class _ReceiverStoreData:
    """Test DATA only; the contained actual Store still proves every owner itself."""

    runtime: ExecutionStoreRuntime
    world: World


@contextmanager
def _receiver(  # noqa: C901, PLR0915 -- The actual native graph shares one synchronous fixture lifetime.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    preopened: tuple[ExecutionStoreRuntime, World] | None = None,
) -> Iterator[_Receiver]:
    """Enter the original asyncio.run fixture synchronously, before the loop."""
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    if preopened is None:
        directory.mkdir(mode=0o700)
    opened = (
        handoff_rig(directory) if preopened is None else nullcontext(_ReceiverStoreData(*preopened))
    )
    with opened as current:
        clock = current.runtime.clock
        transport: ScriptedTransport | SystemClockReadDataTransport
        if type(clock) is ManualClock:
            data = make_world(clock=clock, book=RiskBook.LIVE)
        else:
            assert type(clock) is SystemClock
            assert preopened is not None
            # Only staged venue DATA uses this independent virtual world. It
            # never advances the real Store clock or clears external startup.
            data = make_world(book=RiskBook.LIVE)
        registry = stage_registry(
            [stage_spec(data, VenueId.BINANCE, frozenset({RiskBook.LIVE}))], clock=clock
        )
        model = native_world(bind=False)
        transport = (
            ScriptedTransport(clock)
            if isinstance(clock, ManualClock)
            else SystemClockReadDataTransport(clock)
        )
        transport.respond_time()
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        market = build_binance_market_source(bundle)
        hub = MarketHub(
            replace(
                model.parts,
                clock=clock,
                transport=(
                    LoggingTransport(clock, [])
                    if isinstance(clock, ManualClock)
                    else UnopenedRealClockStreams(clock)
                ),
                rest=bundle.metered_rest,
                clock_service=bundle.service,
                source_writer=market.writer,
                waiter=VirtualWaiter(clock)
                if isinstance(clock, ManualClock)
                else AsyncioWaiter(clock),
            ),
            model.config,
        )
        market.bind(hub)
        profile = NativeImageChannelProfile(settings, clock)
        opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
        gate = SboxGateReader(opener, clock)
        scope = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        reader = BinanceReconReads(scope, reader=gate, clock=clock, listing=LISTING)
        mode, requests = ["flat"], []

        async def exchange(request: GateReadRequest, body: bytes, deadline_ns: int) -> GateOutcome:
            assert body == read_request_body(request)
            assert clock.monotonic_ns() < deadline_ns
            requests.append(request.read_id)
            result: object = []
            if request.read_id == "BN-UM-R-POSITION-RISK":
                if mode[0] == "flat":
                    row = _position_facts_body()
                    row.update(positionAmt="0", entryPrice="0", unRealizedProfit="0", notional="0")
                    result = [row]
                elif mode[0] == "malformed-position":
                    result = [_position_facts_body() | {"positionAmt": "invalid"}]
                else:
                    assert mode[0] == "missing"
            elif request.read_id == "BN-UM-R-BALANCE":
                result = [
                    {
                        "accountAlias": "declared-public-data",
                        "asset": "USDT",
                        "balance": "1000",
                        "crossWalletBalance": "1000",
                        "crossUnPnl": "0",
                        "availableBalance": "1000",
                        "maxWithdrawAmount": "1000",
                        "marginAvailable": True,
                        "updateTime": clock.now_utc_ns() // 1_000_000,
                    }
                ]
            elif request.read_id == "BN-UM-R-SYMBOL-CONFIG":
                result = [
                    {
                        "symbol": "BTCUSDT",
                        "marginType": "CROSSED",
                        "isAutoAddMargin": "false",
                        "leverage": 1,
                        "maxNotionalValue": "INF",
                    }
                ]
            elif request.read_id == "BN-UM-R-POSITION-SIDE-DUAL":
                result = {"dualSidePosition": False}
            elif request.read_id == "BN-UM-R-MULTI-ASSETS-MARGIN":
                result = {"multiAssetsMargin": False}
            elif request.read_id == "BN-UM-R-API-TRADING-STATUS":
                result = {"indicators": {}, "updateTime": clock.now_utc_ns() // 1_000_000}
            return sent(request.request_id, result)

        # The original public method/parser/receipt remain intact. This seam
        # bypasses external peer transport only, and supplies no Source receipt.
        monkeypatch.setattr(gate, "_exchange", exchange)
        lanes: list[NativeReconRuntime] = []
        guards: list[Guard] = []
        engines: list[ExecEngine] = []
        records: list[NativeOrderRecords] = []
        boot = read_boot_id()

        def finish(parts: VenueParts) -> VenueFinished:
            assert parts.venue is VenueId.BINANCE
            assert len(engines) == len(records) == 1
            actor = engines[0]
            keys = ProtectionKeys.from_settings(
                settings, settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS), handoff_ms=1000
            )
            desk = ProtectionDesk(clock=clock, writer=actor, reads=reader, keys=keys)
            guard = Guard(clock=clock, desk=desk, writer=actor, keys=keys)
            guards.append(guard)
            repairs = RepairExecutor(
                clock=clock,
                writer=actor,
                desk=desk,
                bindings=_UnusedRepairLookup(),
                handoff_ms=keys.handoff_ms,
                guard=guard,
            )
            lane = NativeReconRuntime(
                settings,
                current.runtime,
                inputs.financial,
                records[0]._machine,
                book=scope.book,
                venue_id=scope.venue_id,
                reads={scope.segment: reader},
                boot_id=boot,
                desk=desk,
                repairs=repairs,
                account=parts.accounts,
                projection=inputs.native_binance_projection(scope.book, {scope.segment: reader}),
                history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
            )
            lanes.append(lane)
            return VenueFinished(
                lanes={scope.book: lane.lane}, guard=GuardGroup(clock, ((scope, guard),))
            )

        inputs = RuntimeInputs(
            settings,
            current.runtime,
            bundle,
            market,
            hub,
            registry=registry,
            staged_finishers={VenueId.BINANCE: finish},
            startup_ports=replace(
                _deny_start_ports(clock, frozenset({VenueId.BINANCE})),
                venue_restores={(RiskBook.LIVE, VenueId.BINANCE): _DenyScopedVenueRestore()},
            ),
        )
        risk = HandoffRig(current.runtime, inputs.financial, inputs.risk, current.world)

        def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
            assert config is settings
            assert store is current.runtime
            face = compose_trade_face(
                scope,
                clock,
                gate=SignedVenueClient(clock, profile_source=None, live_lock=None),
                registry=RegistryInput(
                    RegistryData(
                        RegistryBinding(row_for(scope.segment, WriteOperation.ORDER_NEW), PIN)
                    ),
                    PIN,
                ),
                contexts=StoreDispatchContexts(store.journal, boot_id=boot, bounds=BOUNDS),
                governor=RateGovernor(
                    {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
                ),
            )
            actual_records = NativeOrderRecords(config, store, inputs.financial, face, boot_id=boot)
            records.append(actual_records)

            def build(native: OmsRuntime) -> ExecEngine:
                actor = ExecEngine(
                    clock=clock,
                    journal=native._journal,
                    writes=face,
                    rows=WRITE_TABLE,
                    admission=inputs._admission,
                    plans=NativePlans(risk),
                    uncertainty=Uncertainty(),
                    orders=actual_records,
                    oms=native._oms,
                    outcomes=native._publication,
                    occupancy=Vacant(),
                    intake=inputs.intake,
                    timing=TIMING,
                    boot_id=boot,
                    system=native._journal,
                )
                engines.append(actor)
                return actor

            return ExecutionInputs(inputs.financial, build)

        try:
            yield _Receiver(
                settings,
                inputs,
                risk,
                registry,
                profile,
                opener,
                ExecutionFactory(open_inputs),
                lanes,
                guards,
                engines,
                mode,
                requests,
            )
        finally:
            registry.close()


@pytest.mark.parametrize("blocker", ["none", "queued-guard", "malformed-position"])
def test_actual_source_absence_publication_requires_closed_original_obligations(  # noqa: PLR0915 -- Keep the real pair of FULLs and every no-write oracle in one owner lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blocker: str
) -> None:
    """Two genuine native passes; no direct insertion of a prior PositionRow."""
    with _receiver(tmp_path, monkeypatch) as world:
        inputs, store = world.inputs, world.risk.runtime
        writer_owner = store.core_writer  # Capture this bounded property outside Writer callbacks.
        clock = store.clock
        assert type(clock) is ManualClock

        def physical(writer: WriterConnection) -> tuple[object, ...]:
            assert writer is writer_owner._writer
            assert writer_owner.audit_connection_is_owned(writer)
            assert not writer.transaction_active
            audit = AuditLog(writer, clock)
            audit.verify()
            return (
                tuple(writer.query('SELECT signed_qty,ts_utc_ns,audit_seq FROM "position"')),
                tuple(
                    writer.query(
                        "SELECT seq,action,payload_json FROM audit_log "
                        "WHERE action IN (?,?) ORDER BY seq",
                        (
                            "reconciliation.native.position_absence",
                            "reconciliation.native.full_pass",
                        ),
                    )
                ),
            )

        async def read_physical() -> tuple[object, ...]:
            return await asyncio.to_thread(
                writer_owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )

        async def scenario() -> None:  # noqa: PLR0915 -- All originals retire in this same native lifetime.
            owner = world.factory.create(world.settings, store)
            try:
                await owner.start()
                world.factory.bind(owner)
                await inputs.financial.repository.clock_source().probe_once()
                await inputs.start_execution(owner)
                assert len(world.lanes) == len(world.guards) == len(world.engines) == 1
                actual = world.lanes[0]
                source, recon = actual.local, actual.recon
                assert source._guard_binding is not None
                assert source._guard_binding_error is None
                assert world.registry.bundle(VenueId.BINANCE).lanes[RiskBook.LIVE] is actual.lane
                assert owner._users == {}
                assert owner._system_unobserved == {}
                assert type(inputs._startup) is VenueStart
                assert not inputs._startup.report.aggregate_open
                baseline = inputs.financial.repository.read(RiskBook.LIVE)
                assert baseline is not None
                first = await recon.full("ABSENCE_ORIGINAL_EXPLICIT_FLAT", boot=True, execute=False)
                assert first is not None
                before = await read_physical()
                before_rows, before_audit = before
                assert isinstance(before_rows, tuple)
                assert len(before_rows) == 1
                assert before_rows[0][0] == "0"
                assert isinstance(before_audit, tuple)
                assert len(before_audit) == 1
                assert source._physical_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                clock.advance_ns(1_000_000)
                world.mode[0] = "missing" if blocker != "malformed-position" else blocker
                if blocker == "queued-guard":
                    world.guards[0].enqueue(
                        GuardJob(
                            kind=GuardJobKind.OUTAGE_POLICY,
                            trade_id="declared-unresolved-guard-work",
                            due_mono_ns=clock.monotonic_ns() + 1,
                        )
                    )
                if blocker == "none":
                    second = await recon.full("ABSENCE_ORIGINAL_MISSING", boot=True, execute=False)
                    assert second is not None
                    after_rows, after_audit = await read_physical()
                    assert isinstance(after_rows, tuple)
                    assert len(after_rows) == 1
                    assert after_rows[0][0] == "0"
                    assert after_rows[0][1] == second.read.as_of_utc_ns > before_rows[0][1]
                    assert isinstance(after_audit, tuple)
                    assert len(after_audit) == 3
                    proof_seq, action, payload = after_audit[-2]
                    marker_seq, marker_action, marker_payload = after_audit[-1]
                    assert action == "reconciliation.native.position_absence"
                    assert marker_action == "reconciliation.native.full_pass"
                    assert type(payload) is str
                    assert type(marker_payload) is str
                    proof = loads_strict(payload.encode("ascii"))
                    marker = loads_strict(marker_payload.encode("ascii"))
                    assert isinstance(proof, dict)
                    assert isinstance(marker, dict)
                    references = marker["position_absence_effects"]
                    assert isinstance(references, list)
                    assert len(references) == 1
                    reference = references[0]
                    assert isinstance(reference, dict)
                    assert reference["proof_audit_sequence"] == proof_seq
                    assert reference["effect_audit_sequence"] == proof_seq + 1 < marker_seq
                    assert after_rows[0][2] == reference["effect_audit_sequence"]
                    assert marker["native_pass_sha256"] == proof["native_pass_sha256"]
                    assert source._physical_pass is None
                    assert source._captured_pass is None
                    assert source._local_observation is None
                    assert not source._owned_jobs.uncollected
                else:
                    expected = (
                        "RECON_ABSENCE_UNRESOLVED_WORK"
                        if blocker == "queued-guard"
                        else "NATIVE_PROJECTION_FACTS_UNAVAILABLE"
                    )
                    with pytest.raises(
                        (NativeReconHeldError, RuntimeInputsUnavailableError)
                    ) as caught:
                        await recon.full("ABSENCE_ORIGINAL_REFUSAL", boot=True, execute=False)
                    assert str(caught.value) == expected
                    assert await read_physical() == before
                state = inputs.financial.repository.read(RiskBook.LIVE)
                assert state is not None
                assert state.ledger == baseline.ledger
                assert not any(engine._submitted for engine in world.engines)
                assert not any(desk.covers() for desk in actual.desks)
                assert "BN-UM-R-POSITION-RISK" in world.requests
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())
