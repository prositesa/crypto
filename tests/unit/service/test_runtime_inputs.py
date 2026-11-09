"""Existing native restoration with real clocks and production-length public DATA.

The seed is a declared fixture, never account/slot/Guard or exchange authority.
"""

from __future__ import annotations

import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from decimal import Decimal
from threading import Event, Timer
from types import MethodType
from typing import TYPE_CHECKING, NoReturn

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution import test_plan as plan_data
from tests.unit.execution import test_venue_models as venue_data
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import BOUNDS, TIMING, NativePlans, Uncertainty
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    clock_config,
    handoff_rig,
    live_world,
)
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.recon import test_compare as recon_data
from tests.unit.risk.test_risk_aggregate import BYBIT_HOLDS_BTC
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_system_startup_recovery import _system_settings
from tests.unit.sys.venues.mv21_support import make_world, staged_registry
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.engine import ExecEngine
from trader.execution.intake import OccupiedInstruments
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.marketdata.session import MarketHub
from trader.recon.recovery import BootClockGate, SafeBoxState, SafeBoxStatus
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.oms_runtime import ExecutionFactory, ExecutionInputs
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import (
    NativeBinanceProjection,
    NativeMarketPlans,
    RuntimeInputs,
    RuntimeInputsUnavailableError,
    _native_projection_segment,
    _NativeDispatchReads,
    _origin_json,
)
from trader.sys.service.sbox_channel import (
    NativeImageChannelProfile,
    NativeImageRegistry,
    NativeReadOpener,
)
from trader.sys.venues.start import VenueStart, VenueStartPorts
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import Clock, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, Position, PositionSide
from trader_domain.exec_plan import PlanFacts
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    ConfigKind,
    VenueBalance,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import CodeType

    from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.sys.service.oms_runtime import AsyncOmsRuntime, OmsRuntime
    from trader.sys.venues.registry import VenueFinished, VenueParts, VenueRegistry
    from trader_domain.guard_wire import GateOutcome
    from trader_domain.recon_model import ReadSet


class _RealClockTimeData:
    """Public unsigned server-time DATA; no socket, secret or native peer proof."""

    def __init__(self, clock: SystemClock) -> None:
        self._clock = clock

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        from trader.adapters.base.transport import HttpResponse  # noqa: PLC0415

        del deadlines
        assert request.path == "/fapi/v1/time"
        assert request.query == ()
        assert not any(name.lower() == "x-mbx-apikey" for name, _ in request.headers)
        return HttpResponse(
            status=200,
            reason="OK",
            http_version="HTTP/1.1",
            headers=(("content-type", "application/json"),),
            body=canonical_bytes({"serverTime": self._clock.now_utc_ns() // 1_000_000}),
            elapsed_ms=0,
            body_available_mono_ns=self._clock.monotonic_ns(),
        )

    async def aclose(self) -> None:
        pass


def test_real_clock_existing_native_restore_preserves_twenty_thousand_audit_rows(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    world = live_world()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    transport = ScriptedTransport(ManualClock(world.inputs.now_utc_ns))
    read = BinanceReadSettings(
        futures_origin="https://clock.example.invalid", sync_clock_on_connect=False
    )
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        original = DurableRiskPublication(
            owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        before = original.repository.financial_snapshot()

        def seed(writer: WriterConnection) -> int:
            audit = AuditLog(writer, clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "PUBLIC_STARTUP_FIXTURE", {"index": index}, AuditContext("test", "startup")
                    )
            return audit.verify().sequence

        count = owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert count >= 20_000
        restored = restore_durable_binance_clock_bundle(
            settings=read,
            transport=transport,
            clock=clock,
            budgets=default_budgets(read, clock),
            store=store,
        )
        assert restored.financial._store.owner is owner
        assert restored.repository.financial_snapshot() == before
        assert restored.repository.clock_source().capture().snapshot.samples == ()
        assert transport.requests == []
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify().sequence,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == count
        )
    finally:
        store.close()


def test_real_clock_predispatch_owner_check_keeps_loop_live_while_full_writer_is_held(  # noqa: PLR0915 -- Retain original real-owner construction, causal hold and unconditional resource retirement in one witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Causal original-source control; its measured result is not yet qualified."""
    from tests.unit.adapters.binance.test_recon_reads import LISTING  # noqa: PLC0415
    from tests.unit.execution.test_reservations_handoff import HandoffSource  # noqa: PLC0415
    from tests.unit.risk.test_collector import _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_evaluate import RELEASE  # noqa: PLC0415
    from tests.unit.service.test_binance_capabilities import _publish_data  # noqa: PLC0415
    from trader.execution.intake import IntentIntake  # noqa: PLC0415
    from trader.risk.inputs import GuardSources  # noqa: PLC0415
    from trader.sys.service.binance_capabilities import NativeBinanceCapabilities  # noqa: PLC0415

    _publish_data(monkeypatch)  # Declared fixed-file DATA, not native Root/peer custody.
    clock, world = SystemClock(), live_world()
    model = native_world(bind=False)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        DurableRiskPublication(
            owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=replace(clock_config(world), clock=clock),
        )

        def seed(writer: WriterConnection) -> int:
            with writer.transaction():
                audit = AuditLog(writer, clock)
                for index in range(20_000):
                    audit.append_pending(
                        "PUBLIC_HOT_OWNER_FIXTURE", {"index": index}, AuditContext("test", "owner")
                    )
            return AuditLog(writer, clock).verify().sequence

        audit_rows = owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert audit_rows >= 20_000
        transport = _RealClockTimeData(clock)
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=store,
        )
        source = build_binance_market_source(bundle)
        # The market connection/waiter are inert fixture DATA here. This control
        # invokes the actual private-owner metadata path, no market/private I/O.
        hub = MarketHub(
            replace(
                model.parts,
                clock=clock,
                rest=bundle.metered_rest,
                clock_service=bundle.service,
                source_writer=source.writer,
            ),
            model.config,
        )
        source.bind(hub)

        async def scenario() -> None:  # noqa: PLR0915 -- One actual owner/held transaction/loop witness; no substituted guard or retirement.
            assert (await bundle.service.refresh_round()).installed == 3
            assert bundle.exchange_time.estimate().usable_for_signing
            financial = bundle.financial
            assert type(financial) is DurableRiskPublication
            settings = settings_at(tmp_path / "configuration")
            registry = NativeImageRegistry(settings, clock, venue=VenueId.BINANCE)
            profile = NativeImageChannelProfile(settings, clock)
            opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
            projection: NativeBinanceProjection | None = None
            try:
                limit = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                binding = await registry.load(deadline_ns=limit)
                assert binding is not None
                scope = venue_data.scope()
                reader = BinanceReconReads(
                    scope, reader=SboxGateReader(opener, clock), clock=clock, listing=LISTING
                )
                # The original projection constructor may probe its Writer;
                # finish that real startup operation off-loop BEFORE the hold.
                projection = await asyncio.to_thread(
                    NativeBinanceProjection,
                    settings,
                    store,
                    financial,
                    book=RiskBook.LIVE,
                    reads={ContractVenue.USD_M: reader},
                )
                capabilities = NativeBinanceCapabilities(
                    settings, bundle, source, hub, scope=scope, registry=binding
                )
                risk = RiskEngine(
                    bundle.repository,
                    HandoffSource(world, bundle.repository),
                    release_sha256=RELEASE,
                )
                plans = NativeMarketPlans(
                    settings,
                    bundle,
                    source,
                    hub,
                    scope=scope,
                    intake=IntentIntake(risk),
                    capabilities=capabilities,
                    guards=GuardSources(),
                    terms=_terms(world.policy_of(world.intents[0])),
                    projection=projection,
                )
                assert plans._private_dispatch_reader() is reader  # Valid whole original graph.
                entered, release, watchdog_fired = Event(), Event(), Event()
                heartbeat = asyncio.Event()

                def hold(writer: WriterConnection) -> None:
                    with bundle.repository._publication, writer.transaction():
                        entered.set()
                        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            raise TimeoutError("held native Writer fixture was not released")

                def emergency_release() -> None:
                    watchdog_fired.set()
                    release.set()

                async def tick() -> None:
                    await asyncio.sleep(0.001)
                    heartbeat.set()

                with ThreadPoolExecutor(max_workers=1) as caller:
                    actual = caller.submit(owner.call, hold)
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    # This two-second watchdog is the blocking path's subject,
                    # never a functional journal wait or renewed product budget.
                    watchdog = Timer(2.0, emergency_release)
                    watchdog.daemon = True
                    pulse = asyncio.create_task(tick())
                    watchdog.start()
                    try:
                        assert plans._private_dispatch_reader() is reader
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await heartbeat.wait()
                        assert not watchdog_fired.is_set(), "Core owner check waited on held Writer"
                        assert not release.is_set()
                        assert not actual.done()
                    finally:
                        release.set()
                        watchdog.cancel()
                        watchdog.join()
                        await pulse
                        await asyncio.to_thread(actual.result)
            finally:
                if projection is not None:
                    projection.close()
                await opener.close()
                await profile.close()
                await registry.close()
            assert opener.release_ready
            assert profile.release_ready
            assert registry.release_ready

        asyncio.run(scenario())
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify().sequence,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == audit_rows
        )
    finally:
        store.close()


def test_actual_intake_refuses_unstarted_registry_before_any_financial_mutation(
    tmp_path: Path,
) -> None:
    native_path = tmp_path / "native"
    native_path.mkdir(mode=0o700)
    with handoff_rig(native_path) as current:
        model = native_world(bind=False)
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock)
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        source = build_binance_market_source(bundle)
        parts = replace(
            model.parts,
            clock=clock,
            transport=LoggingTransport(clock, []),
            rest=bundle.metered_rest,
            clock_service=bundle.service,
            source_writer=source.writer,
            waiter=VirtualWaiter(clock),
        )
        hub = MarketHub(parts, model.config)
        source.bind(hub)
        inputs = RuntimeInputs(
            settings_at(tmp_path / "configuration"), current.runtime, bundle, source, hub
        )
        assert type(inputs.risk) is RiskEngine
        assert inputs.intake._risk_gate is inputs.risk
        assert type(inputs._admission) is NativeEntryAdmission
        assert inputs._admission._engine is inputs.risk
        assert inputs.intake._entry_fence is inputs._admission.entry_fence
        assert inputs.non_flat() is None
        assert inputs.last_protect_verified_ns() is None
        before = bundle.repository.financial_snapshot()
        intent = current.world.intents[0]
        with pytest.raises(
            RuntimeInputsUnavailableError, match="NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE"
        ):
            asyncio.run(inputs.intake.evaluate(intent, OccupiedInstruments({})))
        assert inputs.intake.latest(intent) is None
        assert bundle.repository.financial_snapshot() == before

        assert transport.requests == []
        inputs.revoke()
        with pytest.raises(
            RuntimeInputsUnavailableError, match="NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE"
        ):
            inputs.require_entry(intent)
        assert bundle.repository.financial_snapshot() == before

        async def retire() -> None:
            assert not bool(inputs.reconciliation_retired)
            await inputs.quiesce()
            assert bool(inputs.reconciliation_retired)
            await inputs.quiesce()
            assert bool(inputs.reconciliation_retired)

        asyncio.run(retire())
        assert bundle.repository.financial_snapshot() == before


def test_plan_origin_codec_preserves_original_reference_and_sealed_approval_data() -> None:
    # This is serialization DATA, not a native callback/Engine/TX1 receipt.
    approved = plan_data.approval()
    original = replace(plan_data.facts(approved), reference_price=Decimal("41234.125"))
    raw = _origin_json(PlanFacts, original).encode("ascii")
    restored = TypeAdapter(PlanFacts).validate_json(raw, strict=True)
    assert restored == original
    assert restored.reference_price == Decimal("41234.125")
    assert restored.reference_price != original.mark_price
    assert raw == canonical_bytes(loads_strict(raw))
    clone = ApprovedOrderIntent.model_validate_json(approved.model_dump_json())
    assert clone is not approved
    clone.verify()
    assert _origin_json(ApprovedOrderIntent, clone) == _origin_json(ApprovedOrderIntent, approved)


def _projection_segment_data() -> tuple[ReadSet, tuple[Position, ...]]:
    """Public DATA for pure join/math only, not native read/pass/custody receipts."""
    isolated = recon_data.held(unrealized_pnl=Decimal(10))
    crossed = recon_data.held(
        key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT"),
        margin_type=MarginType.CROSSED,
        unrealized_pnl=Decimal(5),
    )
    public = (isolated, crossed)
    parsed: list[Position] = []
    for row in public:
        assert row.entry_price is not None
        assert row.mark_price is not None
        assert row.liquidation_price is not None
        assert row.unrealized_pnl is not None
        parsed.append(
            Position(
                symbol=row.key.symbol,
                position_side=PositionSide.BOTH,
                position_amount=row.signed_quantity,
                entry_price=row.entry_price,
                mark_price=row.mark_price,
                unrealized_pnl=row.unrealized_pnl,
                liquidation_price=row.liquidation_price,
                notional=row.signed_quantity * row.mark_price,
                margin_asset=None,
                leverage=row.leverage,
                margin_type=row.margin_type,
                isolated_wallet=Decimal(25) if row.margin_type is MarginType.ISOLATED else None,
                update_time_ms=1,
            )
        )
    balance = VenueBalance(
        scope=isolated.scope,
        asset="USDT",
        wallet_balance=Decimal(100),
        available_balance=Decimal(40),
        unrealized_pnl=Decimal(5),
        update_time_ms=1,
    )
    packet = recon_data.packet(
        positions=recon_data.capture(public),
        balances=recon_data.capture((balance,)),
    )
    return recon_data.read(segments=(packet,)), tuple(parsed)


def test_projection_data_joins_full_isolated_and_cross_pnl_without_inventing_protection() -> None:
    read, parsed = _projection_segment_data()
    actual = _native_projection_segment(read, read.segments[0], parsed)
    assert actual is not None
    pools, positions, entries = actual
    assert len(pools) == 1
    assert pools[0].wallet_balance == 100
    assert pools[0].margin_balance == 115
    assert pools[0].available_balance == 40
    assert positions[0].position.isolated_wallet == 25
    assert positions[1].position.isolated_wallet is None
    assert all(row.position.stop_price is None for row in positions)
    assert all(row.position.trade_ref is None for row in positions)
    assert entries == ()


def test_projection_data_uses_original_same_read_config_helper_for_v3_absent_fields() -> None:
    read, parsed = _projection_segment_data()
    packet = read.segments[0]
    assert packet.positions is not None
    rows = packet.positions.result.snapshot
    assert rows is not None
    unknown = VenuePosition.model_validate(
        {
            **rows[0].model_dump(),
            "key": rows[0].key,
            "margin_type": MarginType.UNKNOWN,
            "leverage": None,
        },
        strict=True,
    )
    config = venue_data.config(
        ConfigKind.SYMBOL_CONFIG,
        key=unknown.key,
        margin_type=MarginType.ISOLATED,
        leverage=2,
    )
    packet = replace(
        packet,
        positions=recon_data.capture((unknown, rows[1])),
        configs=recon_data.capture((config,)),
    )
    read = replace(read, segments=(packet,))
    original = parsed[0].model_copy(update={"margin_type": None, "leverage": None})
    actual = _native_projection_segment(read, packet, (original, parsed[1]))
    assert actual is not None
    assert actual[1][0].position.margin_type is MarginType.ISOLATED
    assert actual[1][0].position.leverage == 2
    assert actual[1][0].position.isolated_wallet == 25
    assert unknown.margin_type is MarginType.UNKNOWN
    assert unknown.leverage is None


@pytest.mark.parametrize(
    "missing", ["cross-pnl", "available", "isolated-wallet", "partial", "foreign"]
)
def test_projection_data_missing_or_foreign_supplements_never_become_zero(missing: str) -> None:
    read, parsed = _projection_segment_data()
    packet = read.segments[0]
    assert packet.balances is not None
    balances = packet.balances.result.snapshot
    assert balances is not None
    if missing in {"cross-pnl", "available"}:
        name = "unrealized_pnl" if missing == "cross-pnl" else "available_balance"
        balance = balances[0].model_copy(update={name: None})
        packet = replace(packet, balances=recon_data.capture((balance,)))
    elif missing == "isolated-wallet":
        parsed = (parsed[0].model_copy(update={"isolated_wallet": None}), parsed[1])
    elif missing == "partial":
        assert packet.positions is not None
        packet = replace(packet, positions=replace(packet.positions, complete=False))
    else:
        parsed = (parsed[0].model_copy(update={"symbol": "FOREIGNUSDT"}), parsed[1])
    read = replace(read, segments=(packet,))
    assert _native_projection_segment(read, packet, parsed) is None


def test_projection_actual_owner_graph_rejects_equal_profile_replacement_and_unowned_data(
    tmp_path: Path,
) -> None:
    # Constructors prove no network/Root/slot facts. This is a real object graph
    # refusal control; no protected file or actual gate read is fabricated.
    with handoff_rig(tmp_path) as current:
        settings = settings_at(tmp_path / "settings")
        clock = current.runtime.clock
        first = NativeImageChannelProfile(settings, clock)
        replacement = NativeImageChannelProfile(settings, clock)
        opener = NativeReadOpener(clock, profile_source=first, purpose="gate.read")
        gate = SboxGateReader(opener, clock)
        scope = venue_data.scope()
        reader = BinanceReconReads(scope, reader=gate, clock=clock, listing={})
        projection = NativeBinanceProjection(
            settings,
            current.runtime,
            current.durable,
            book=scope.book,
            reads={scope.segment: reader},
        )
        before = current.durable.repository.financial_snapshot()

        async def scenario() -> None:
            try:
                projection._check_reader(reader)
                assert projection.facts(recon_data.read()) is None
                with pytest.raises(RuntimeInputsUnavailableError, match="PASS_REQUIRED"):
                    projection.capture_positions(
                        reader,
                        VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, "public:data"), ()),
                    )
                assert not projection._issued
                opener._source = replacement
                with pytest.raises(RuntimeInputsUnavailableError, match="READ_OWNER_CHANGED"):
                    projection._check_reader(reader)
                opener._source = first
                projection.close()
                with pytest.raises(RuntimeInputsUnavailableError, match="READ_OWNER_CHANGED"):
                    projection._check_reader(reader)
            finally:
                await opener.close()
                await first.close()
                await replacement.close()
            assert opener.release_ready
            assert first.release_ready
            assert replacement.release_ready

        asyncio.run(scenario())
        assert current.durable.repository.financial_snapshot() == before


def test_native_projection_bridge_refuses_unbound_pass_and_foreign_result(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        settings = settings_at(tmp_path / "settings")
        clock = current.runtime.clock
        profile = NativeImageChannelProfile(settings, clock)
        opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
        reader = BinanceReconReads(
            venue_data.scope(), reader=SboxGateReader(opener, clock), clock=clock, listing={}
        )
        projection = NativeBinanceProjection(
            settings,
            current.runtime,
            current.durable,
            book=reader.scope.book,
            reads={reader.scope.segment: reader},
        )
        before = current.durable.repository.financial_snapshot()

        async def scenario() -> None:
            try:
                with pytest.raises(RuntimeInputsUnavailableError, match="ATTEMPT_REFUSED"):
                    projection.prepare_native(recon_data.read(), object())  # type: ignore[arg-type]
                assert projection.retained_facts(recon_data.read(), object()) is None
                assert not projection._native_results
                assert not projection._native_attempts
                projection.close()
                assert projection.retained_facts(recon_data.read(), object()) is None
            finally:
                await opener.close()
                await profile.close()
            assert opener.release_ready
            assert profile.release_ready

        asyncio.run(scenario())
        assert current.durable.repository.financial_snapshot() == before


@contextmanager
def _actual_inputs_with_failed_registry_data(
    tmp_path: Path, *, seeded: bool
) -> Iterator[RuntimeInputs]:
    """Real native root/input owners; registry transport/seed records are public DATA."""

    native_path = tmp_path / "native-staged"
    native_path.mkdir(mode=0o700)
    with handoff_rig(native_path) as current:
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        data = make_world(clock=clock, seed={VenueId.BYBIT: BYBIT_HOLDS_BTC} if seeded else {})
        registry = staged_registry(data, frozenset({RiskBook.LIVE, RiskBook.PAPER}))
        registry.finalize({})  # Genuine failed connected venues; never borrowed fake lanes.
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
            settings_at(tmp_path / "configuration"),
            current.runtime,
            bundle,
            source,
            hub,
            registry=registry,
        )
        try:
            yield inputs
        finally:
            inputs.revoke()
            asyncio.run(inputs.quiesce())
            registry.close()


def test_failed_connected_seed_exposure_is_not_lost_by_ready_bundle_iteration(
    tmp_path: Path,
) -> None:
    with _actual_inputs_with_failed_registry_data(tmp_path, seeded=True) as inputs:
        registry = inputs.registry
        assert registry is not None
        assert registry.bundles() == ()
        assert (
            registry.account_port(VenueId.BYBIT).account(RiskBook.LIVE, VenueId.BYBIT) is not None
        )
        assert inputs.non_flat() is True
        assert inputs.last_protect_verified_ns() is None
        assert inputs._native_sources == []


def test_failed_unseeded_book_refuses_aggregate_increase_without_mutating_native_root(
    tmp_path: Path,
) -> None:
    with _actual_inputs_with_failed_registry_data(tmp_path, seeded=False) as inputs:
        registry = inputs.registry
        assert registry is not None
        finalization = registry.finalization
        assert finalization is not None
        assert any(RiskBook.LIVE in failure.unseeded for failure in finalization.failed.values())
        before = inputs.financial.repository.financial_snapshot()
        intent = live_world().intents[0]
        with pytest.raises(
            RuntimeInputsUnavailableError, match="NATIVE_UNSEEDED_BOOK_EXPOSURE_UNKNOWN"
        ):
            inputs.require_entry(intent)
        assert inputs.intake.latest(intent) is None
        assert inputs.non_flat() is None
        assert inputs.financial.repository.financial_snapshot() == before


@asynccontextmanager
async def _predispatch_projection_data(
    monkeypatch: pytest.MonkeyPatch,
    settings: object,
    store: ExecutionStoreRuntime,
    financial: DurableRiskPublication,
    key: InstrumentKey,
    *,
    mode: str = "valid",
    expire_at: int | None = None,
) -> AsyncIterator[tuple[NativeBinanceProjection, list[tuple[str, dict[str, str], int]]]]:
    """Declared gate.read DATA transport, not Root/peer/slot or exchange proof.

    The original read method/parser/receipt and native owner graph execute. The
    exchange transport alone supplies public bodies. No native peer guard is
    changed or claimed to have run; actual installed custody stays unqualified.
    """
    from tests.unit.adapters.binance.test_recon_reads import (  # noqa: PLC0415
        LISTING,
        _position_facts_body,
        sent,
    )
    from trader.adapters.base.sbox_verbs import GateReadRequest, read_request_body  # noqa: PLC0415
    from trader.adapters.binance.recon_reads import TRADE_PAGE  # noqa: PLC0415
    from trader.config.settings import Settings  # noqa: PLC0415

    assert type(settings) is Settings
    clock = store.clock
    assert type(clock) is ManualClock
    profile = NativeImageChannelProfile(settings, clock)
    opener = NativeReadOpener(clock, profile_source=profile, purpose="gate.read")
    gate = SboxGateReader(opener, clock)
    scope = venue_data.scope(key.segment)
    reader = BinanceReconReads(scope, reader=gate, clock=clock, listing=LISTING)
    projection = NativeBinanceProjection(
        settings, store, financial, book=scope.book, reads={scope.segment: reader}
    )
    requests: list[tuple[str, dict[str, str], int]] = []

    async def exchange(request: GateReadRequest, body: bytes, deadline_ns: int) -> GateOutcome:
        assert body == read_request_body(request)
        requests.append((request.read_id, dict(request.params), deadline_ns))
        if request.read_id == "BN-UM-R-POSITION-RISK":
            row = _position_facts_body(key.symbol)
            # Explicit original-parser zero DATA, never a missing-row fallback.
            row.update(positionAmt="0", entryPrice="0", unRealizedProfit="0", notional="0")
            rows: object = [row]
            if mode == "missing":
                rows = []
            elif mode == "duplicate":
                rows = [row, dict(row)]
            elif mode == "malformed":
                rows = [row | {"positionAmt": "not-a-number"}]
            elif mode == "foreign":
                rows = [row | {"symbol": "ETHUSDT"}]
            if mode == "expired-position":
                clock.advance_ns(deadline_ns - clock.monotonic_ns())
            elif expire_at is not None:
                clock.advance_ns(expire_at - clock.monotonic_ns())
            return sent(request.request_id, rows)
        assert request.read_id == "BN-UM-R-USER-TRADES"
        rows = [{"orderId": 77}] * TRADE_PAGE if mode == "fills-partial" else []
        if mode == "expired-fills":
            clock.advance_ns(deadline_ns - clock.monotonic_ns())
        return sent(request.request_id, rows)

    monkeypatch.setattr(gate, "_exchange", exchange)
    try:
        yield projection, requests
    finally:
        projection.close()
        await opener.close()
        await profile.close()
    assert opener.release_ready
    assert profile.release_ready


@asynccontextmanager
async def _predispatch_plans_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, mode: str = "valid"
) -> AsyncIterator[tuple[NativeMarketPlans, list[tuple[str, dict[str, str], int]]]]:
    """Actual native constructors; only read transport/business inputs are DATA."""
    from tests.unit.execution.test_reservations_handoff import HandoffSource  # noqa: PLC0415
    from tests.unit.risk.test_collector import _terms  # noqa: PLC0415
    from tests.unit.risk.test_engine_evaluate import RELEASE  # noqa: PLC0415
    from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.execution.intake import IntentIntake  # noqa: PLC0415
    from trader.risk.inputs import GuardSources  # noqa: PLC0415

    _publish_data(monkeypatch)
    native_path = tmp_path / "native"
    native_path.mkdir(mode=0o700)
    with native_machine_risk(
        native_path, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as current:
        async with _native_parts(tmp_path / "market", current) as (capabilities, _clock):
            bundle = capabilities._bundle
            assert type(bundle.financial) is DurableRiskPublication
            registry = capabilities._registry.source
            assert type(registry) is NativeImageRegistry
            settings = registry._settings
            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
            risk = RiskEngine(
                bundle.repository,
                HandoffSource(current.world, bundle.repository),
                release_sha256=RELEASE,
            )
            async with _predispatch_projection_data(
                monkeypatch, settings, current.runtime, bundle.financial, key, mode=mode
            ) as (projection, requests):
                plans = NativeMarketPlans(
                    settings,
                    bundle,
                    capabilities._source,
                    capabilities._hub,
                    scope=capabilities._scope,
                    intake=IntentIntake(risk),
                    capabilities=capabilities,
                    guards=GuardSources(),
                    terms=_terms(current.world.policy_of(current.world.intents[0])),
                    projection=projection,
                )
                yield plans, requests


def test_predispatch_original_reader_windows_results_and_registry_are_exact_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hashlib import sha256  # noqa: PLC0415

    from trader_domain.venue_models import VenueFill  # noqa: PLC0415

    async def scenario() -> None:
        async with _predispatch_plans_data(tmp_path, monkeypatch) as (plans, requests):
            task = asyncio.current_task()
            assert task is not None
            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
            deadline = plans._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            reader = plans._private_dispatch_reader()
            other = await reader.positions(key, deadline_ns=deadline)
            captured = await plans._capture_dispatch_reads(key, task, deadline)
            assert captured is not None
            plans._check_dispatch_reads(captured)
            assert captured.owner is plans
            assert captured.task is task
            assert captured.reader is reader
            assert plans._dispatch_reads[task].context is captured
            assert captured.positions.snapshot is not None
            assert captured.position is captured.positions.snapshot[0]
            assert captured.positions.outcome.data_trustworthy
            assert captured.fills.outcome.data_trustworthy
            assert captured.fills.snapshot == ()
            assert requests[-1][1]["startTime"] == str(captured.cursor)
            assert requests[-1][1]["endTime"] == str(captured.until)
            assert all(call[2] == deadline for call in requests)
            assert (
                captured.positions_sha
                == sha256(
                    TypeAdapter(VenueResult[tuple[VenuePosition, ...]]).dump_json(
                        captured.positions, warnings="error"
                    )
                ).hexdigest()
            )
            assert (
                captured.fills_sha
                == sha256(
                    TypeAdapter(VenueResult[tuple[VenueFill, ...]]).dump_json(
                        captured.fills, warnings="error"
                    )
                ).hexdigest()
            )
            # The new operation consumes only its own exact result. Another
            # still-current original receipt remains available to its owner.
            assert reader.position_facts(other) is not None
            assert plans._projection is not None
            assert not plans._projection._native_attempts
            assert not plans._projection._issued
            clone = replace(captured)
            with pytest.raises(RuntimeInputsUnavailableError, match="REGISTERED_READ_CONTEXT"):
                plans._check_dispatch_reads(clone)
            old = captured.positions
            object.__setattr__(captured, "positions", VenueResult(old.outcome, old.snapshot))
            with pytest.raises(RuntimeInputsUnavailableError, match="REGISTERED_READ_CONTEXT"):
                plans._check_dispatch_reads(captured)
            object.__setattr__(captured, "positions", old)
            cursor = captured.cursor
            object.__setattr__(captured, "cursor", cursor + 1)
            with pytest.raises(RuntimeInputsUnavailableError, match="REGISTERED_READ_CONTEXT"):
                plans._check_dispatch_reads(captured)
            object.__setattr__(captured, "cursor", cursor)
            plans._check_dispatch_reads(captured)

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["missing", "duplicate", "malformed", "foreign", "fills-partial"])
def test_predispatch_missing_duplicate_foreign_or_partial_reads_never_issue_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    async def scenario() -> None:
        async with _predispatch_plans_data(tmp_path, monkeypatch, mode=mode) as (plans, calls):
            task = asyncio.current_task()
            assert task is not None
            deadline = plans._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            actual = await plans._capture_dispatch_reads(
                InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), task, deadline
            )
            assert actual is None
            assert task not in plans._dispatch_reads
            assert len(calls) == (2 if mode == "fills-partial" else 1)

    asyncio.run(scenario())


def test_predispatch_context_is_not_donated_to_foreign_or_completed_task(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _predispatch_plans_data(tmp_path, monkeypatch) as (plans, _calls):

            async def owner() -> _NativeDispatchReads:
                task = asyncio.current_task()
                assert task is not None
                deadline = plans._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                value = await plans._capture_dispatch_reads(
                    InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), task, deadline
                )
                assert value is not None
                plans._check_dispatch_reads(value)
                return value

            task = asyncio.create_task(owner())
            value = await task
            assert task.done()
            assert task not in plans._dispatch_reads
            with pytest.raises(RuntimeInputsUnavailableError, match="REGISTERED_READ_CONTEXT"):
                plans._check_dispatch_reads(value)

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["expired-position", "expired-fills"])
def test_predispatch_original_deadline_after_each_private_await_never_issues_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    async def scenario() -> None:
        async with _predispatch_plans_data(tmp_path, monkeypatch, mode=mode) as (plans, calls):
            task = asyncio.current_task()
            assert task is not None
            # Deterministic ManualClock deadline is this test's subject, not a
            # functional Writer wait or a claim about real kernel I/O timing.
            deadline = plans._clock.monotonic_ns() + 1_000
            actual = await plans._capture_dispatch_reads(
                InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), task, deadline
            )
            assert actual is None
            assert task not in plans._dispatch_reads
            assert len(calls) == (1 if mode == "expired-position" else 2)
            assert all(call[2] == deadline for call in calls)

    asyncio.run(scenario())


class _DenyAggregate:
    async def restore(
        self, *, reconciled: bool, unknown: frozenset[VenueId], corrected_now_ns: int
    ) -> NoReturn:
        del reconciled, unknown, corrected_now_ns
        raise AssertionError("deny-only startup must not reach an aggregate restore")


def _deny_start_ports(clock: Clock, venues: frozenset[VenueId]) -> VenueStartPorts:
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
        ports = _deny_start_ports(clock, frozenset(registry.venues))
        if phase == "finalized_failed":
            registry.finalize({})
            startup, finishers, staged_ports = VenueStart(registry, ports), None, None
        else:
            assert phase == "staged"
            startup = None
            finishers = dict.fromkeys(registry.venues, _deny_finisher)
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
def test_actual_all_actor_system_scan_precedes_deny_only_venue_start(  # noqa: C901, PLR0915 -- One actual actor graph and complete local-monitor lifetime.
    tmp_path: Path, phase: str
) -> None:
    with _system_consumer_world(tmp_path, phase) as (settings, inputs, risk, registry):
        engines: list[ExecEngine] = []
        retained: list[NativeOrderRecords] = []
        boot = read_boot_id()

        def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
            assert config is settings
            assert store is inputs.store
            governor = RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, store.clock, WeightBudget
            )
            faces = tuple(
                compose_trade_face(
                    VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
                    store.clock,
                    gate=SignedVenueClient(store.clock, profile_source=None, live_lock=None),
                    registry=RegistryInput(
                        RegistryData(
                            RegistryBinding(row_for(segment, WriteOperation.ORDER_NEW), PIN)
                        ),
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

        async def scenario() -> None:  # noqa: PLR0915 -- Actual startup, monitoring and physical retirement stay in one lifetime.
            factory = ExecutionFactory(open_inputs)
            owner = factory.create(settings, inputs.store)
            try:
                await owner.start()
                factory.bind(owner)
                assert len(engines) == 2
                assert len(retained) == 1
                assert owner._registration_closed
                assert set(owner._engine_actors) == set(engines)
                native = owner._native
                assert native is not None
                assert await asyncio.to_thread(native._journal.load_keys) == ()
                for engine in engines:
                    assert engine._journal is native._journal
                    assert engine._system is native._journal
                assert all(
                    e._admission is inputs._admission and e._intake is inputs.intake
                    for e in engines
                )
                events: list[tuple[str, object, object]] = []
                returns: list[ExecEngine] = []
                overflow: list[bool] = []
                monitor = sys.monitoring
                originals = (
                    ExecEngine._resume_system,
                    NativeLocalStateSource.start,
                    VenueStart.run,
                )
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
                    assert type(value) is tuple
                    assert value == ()
                    if type(actor) is ExecEngine:
                        returns.append(actor)
                    note("resume-return", actor, task)

                monitor.use_tool_id(tool, "e17-actual-system-before-start")
                try:
                    assert monitor.get_events(tool) == 0
                    assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
                    assert (
                        monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
                    )
                    monitor.set_local_events(
                        tool, codes[0], monitor.events.PY_START | monitor.events.PY_RETURN
                    )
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
                    assert originals == (
                        ExecEngine._resume_system,
                        NativeLocalStateSource.start,
                        VenueStart.run,
                    )
                assert not overflow
                assert returns == engines  # Every original actor, once, in captured order.
                assert [kind for kind, _actor, _task in events] == [
                    "resume-start",
                    "resume-return",
                    "resume-start",
                    "resume-return",
                    "venue-start",
                ]
                assert all(task is inputs._starting for _kind, _actor, task in events)
                assert not any(e._submitted for e in engines)
                assert owner._users == {}
                assert owner._system_unobserved == {}
                assert registry.bundles() == ()
                startup = inputs._startup
                assert type(startup) is VenueStart
                assert not startup.report.aggregate_open
                assert not startup.report.live_venues
                assert all(
                    startup.entry_refusal(RiskBook.LIVE, venue) is not None
                    for venue in registry.venues
                )
                assert await asyncio.to_thread(native._journal.load_keys) == ()
            finally:
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())


def _causal_system_factory(
    settings: Settings,
    inputs: RuntimeInputs,
    risk: HandoffRig,
    engines: list[ExecEngine],
    retained: list[NativeOrderRecords],
) -> ExecutionFactory:
    """Same original native constructors as the already-qualified ordering cases."""
    boot = read_boot_id()

    def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        assert config is settings
        assert store is inputs.store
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

    return ExecutionFactory(open_inputs)


@asynccontextmanager
async def _causal_system_owner(
    settings: Settings, inputs: RuntimeInputs, risk: HandoffRig, engines: list[ExecEngine]
) -> AsyncIterator[AsyncOmsRuntime]:
    retained: list[NativeOrderRecords] = []
    factory = _causal_system_factory(settings, inputs, risk, engines, retained)
    owner = factory.create(settings, inputs.store)
    try:
        await owner.start()
        factory.bind(owner)
        assert len(engines) == 2
        assert len(retained) == 1
        assert owner._registration_closed
        assert tuple(owner._engine_actors) == tuple(engines)
        assert owner._orders is retained[0]
        native = owner._native
        assert native is not None
        assert await asyncio.to_thread(native._journal.load_keys) == ()
        yield owner
    finally:
        inputs.revoke()
        try:
            await inputs.quiesce()
        finally:
            await owner.reap()
            assert owner.physical_reaped
            assert owner.disposal_ready


@contextmanager
def _causal_start_effects() -> Iterator[list[str]]:
    """Only actual original Source/VenueStart entry events, no replacement methods."""
    originals = NativeLocalStateSource.start, VenueStart.run
    codes = tuple(function.__code__ for function in originals)
    events: list[str] = []
    monitor = sys.monitoring
    untouched = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if untouched[index] is None)

    def started(code: CodeType, _offset: int) -> None:
        assert len(events) < 32
        assert code in codes
        events.append("source" if code is codes[0] else "venue")

    monitor.use_tool_id(tool, "e17-causal-start-barrier")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield events
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        assert monitor.get_events(tool) == 0
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == untouched
        assert originals == (NativeLocalStateSource.start, VenueStart.run)


@asynccontextmanager
async def _causal_held_writer(
    owner: AsyncOmsRuntime, inputs: RuntimeInputs
) -> AsyncIterator[Event]:
    native = owner._native
    assert native is not None
    entered, release = Event(), Event()

    def hold(_writer: WriterConnection) -> None:
        entered.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    with ThreadPoolExecutor(max_workers=1) as holder:
        actual = holder.submit(
            native._writer.call, hold, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            yield release
        finally:
            inputs.revoke()  # Restrict before a failed assertion can release late work.
            release.set()
            await asyncio.to_thread(actual.result, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


async def _causal_wait_actual_system_read(owner: AsyncOmsRuntime) -> None:
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        while (  # noqa: ASYNC110 -- Original retained worker observation, bounded real tick without replacing its callback.
            owner._system_call is None or owner._system_call.thread_id is None
        ):
            await asyncio.sleep(0.001)
    assert owner._system_call is not None
    assert owner._system_call.operation.name == "KEYS"
    assert owner._system_call.result is None
    assert owner._reads.pending
    assert owner._reads._native is not None
    assert not owner._reads._native.done()


def test_actual_system_startup_cancelled_observer_revoke_retains_physical_read(
    tmp_path: Path,
) -> None:
    with _system_consumer_world(tmp_path, "finalized_failed") as (
        settings,
        inputs,
        risk,
        _registry,
    ):
        engines: list[ExecEngine] = []

        async def scenario() -> None:
            async with _causal_system_owner(settings, inputs, risk, engines) as owner:
                with _causal_start_effects() as events:
                    async with _causal_held_writer(owner, inputs) as release:
                        observer = asyncio.create_task(inputs.start_execution(owner))
                        await _causal_wait_actual_system_read(owner)
                        actual = inputs._starting
                        call, job = owner._system_call, owner._reads._native
                        assert actual is not None
                        assert call is not None
                        assert job is not None
                        assert call.task is actual
                        assert owner._users[actual][2] is engines[0]
                        observer.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await observer
                        assert inputs._starting is actual
                        assert not actual.done()
                        assert not actual.cancelled()
                        assert owner._reads._native is job
                        assert owner._reads.uncollected
                        assert owner._system_call is call
                        assert events == []
                        inputs.revoke()
                        retirement = asyncio.create_task(inputs.quiesce())
                        await asyncio.sleep(0.001)
                        assert not retirement.done()
                        assert inputs._starting is actual
                        assert not actual.done()
                        assert not owner.physical_reaped
                        assert not inputs.store._closed
                        assert events == []
                        release.set()
                        await retirement
                        assert actual.done()
                        assert not actual.cancelled()
                        error = actual.exception()
                        assert type(error) is RuntimeInputsUnavailableError
                        assert str(error) == "NATIVE_SYSTEM_STARTUP_OWNER_CHANGED"
                        assert events == []
                    assert owner._users == {}
                    assert not owner._reads.uncollected
                assert not any(engine._submitted for engine in engines)  # type: ignore[unreachable]  # Async context cleanup changes the observed owner.
            assert owner.physical_reaped
            assert owner.disposal_ready

        asyncio.run(scenario())


@pytest.mark.parametrize("swap", ["instance_resume", "class_resume", "startup_owner"])
def test_actual_system_startup_rechecks_original_method_and_startup_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, swap: str
) -> None:
    with _system_consumer_world(tmp_path, "finalized_failed") as (settings, inputs, risk, registry):
        engines: list[ExecEngine] = []
        donated_calls: list[ExecEngine] = []

        async def donated(engine: ExecEngine) -> NoReturn:
            donated_calls.append(engine)
            raise AssertionError("foreign recovery method must never execute")

        async def scenario() -> None:
            async with _causal_system_owner(settings, inputs, risk, engines) as owner:
                original_startup = inputs._startup
                assert type(original_startup) is VenueStart
                replacement: VenueStart | None = None
                with _causal_start_effects() as events:
                    async with _causal_held_writer(owner, inputs) as release:
                        observer = asyncio.create_task(inputs.start_execution(owner))
                        await _causal_wait_actual_system_read(owner)
                        actual = inputs._starting
                        assert actual is not None
                        assert owner._system_call is not None
                        assert owner._system_call.task is actual
                        with monkeypatch.context() as changed:
                            if swap == "instance_resume":
                                changed.setattr(
                                    engines[1], "resume_system", MethodType(donated, engines[1])
                                )
                                reason = "NATIVE_ORIGINAL_SYSTEM_RECOVERY_REQUIRED"
                            elif swap == "class_resume":
                                changed.setattr(ExecEngine, "_resume_system", donated)
                                reason = "NATIVE_ORIGINAL_SYSTEM_RECOVERY_REQUIRED"
                            else:
                                assert isinstance(risk.runtime.clock, ManualClock)
                                replacement = VenueStart(
                                    registry,
                                    _deny_start_ports(
                                        risk.runtime.clock, frozenset(registry.venues)
                                    ),
                                )
                                changed.setattr(inputs, "_startup", replacement)
                                reason = "NATIVE_SYSTEM_STARTUP_OWNER_CHANGED"
                            release.set()
                            with pytest.raises(RuntimeInputsUnavailableError, match=reason):
                                await observer
                            assert inputs._starting is actual
                            assert actual.done()
                            assert not actual.cancelled()
                            assert events == []
                            assert donated_calls == []
                            assert owner._users == {}
                            assert not owner._reads.uncollected
                    if replacement is not None:
                        await replacement.close()
                    assert events == []
                assert not any(engine._submitted for engine in engines)
            assert owner.physical_reaped
            assert owner.disposal_ready

        asyncio.run(scenario())


def test_actual_system_startup_missing_secondary_actor_uses_original_records_census(
    tmp_path: Path,
) -> None:
    with _system_consumer_world(tmp_path, "finalized_failed") as (
        settings,
        inputs,
        risk,
        _registry,
    ):
        engines: list[ExecEngine] = []

        async def scenario() -> None:
            async with _causal_system_owner(settings, inputs, risk, engines) as owner:
                captured = owner._engine_actors.pop(engines[1])
                job = owner._reads._native
                try:
                    with _causal_start_effects() as events:
                        with pytest.raises(
                            ValueError, match="ORDER_RECORDS_REGISTERED_NATIVE_ACTOR_CHANGED"
                        ):
                            await inputs.start_execution(owner)
                        assert events == []
                    assert owner._reads._native is job
                    assert not owner._reads.uncollected
                    assert owner._system_call is None
                    assert owner._users == {}
                    assert not any(engine._submitted for engine in engines)
                finally:
                    owner._engine_actors[engines[1]] = captured
            assert owner.physical_reaped
            assert owner.disposal_ready

        asyncio.run(scenario())
