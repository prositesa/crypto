"""Existing native restoration with real clocks and production-length public DATA.

The seed is a declared fixture, never account/slot/Guard or exchange authority.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution import test_plan as plan_data
from tests.unit.execution import test_venue_models as venue_data
from tests.unit.execution.test_reservations_handoff import clock_config, handoff_rig, live_world
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.recon import test_compare as recon_data
from tests.unit.risk.test_risk_aggregate import BYBIT_HOLDS_BTC
from tests.unit.service.test_app import settings_at
from tests.unit.sys.venues.mv21_support import make_world, staged_registry
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.intake import OccupiedInstruments
from trader.marketdata.session import MarketHub
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import (
    NativeBinanceProjection,
    RuntimeInputs,
    RuntimeInputsUnavailableError,
    _native_projection_segment,
    _origin_json,
)
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, Position, PositionSide
from trader_domain.exec_plan import PlanFacts
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.recon_model import ReadSet
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import ConfigKind, VenueBalance, VenuePosition, VenueResult
from trader_domain.venues import InstrumentKey, VenueId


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
