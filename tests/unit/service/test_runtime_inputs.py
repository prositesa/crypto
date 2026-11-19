"""Existing native restoration with real clocks and production-length public DATA.

The seed is a declared fixture, never account/slot/Guard or exchange authority.
"""

import asyncio
import dis
import inspect
import sys
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from copy import copy
from dataclasses import replace
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from types import FunctionType
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.fake_exchange import json_reply
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution import test_plan as plan_data
from tests.unit.execution import test_venue_models as venue_data
from tests.unit.execution.test_reservations_handoff import clock_config, handoff_rig, live_world
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.recon import test_compare as recon_data
from tests.unit.service.test_app import settings_at
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.intake import OccupiedInstruments
from trader.marketdata.session import (
    _NATIVE_PAPER_HUB_READ_COMPLETION,
    MarketHub,
    _require_native_paper_hub_reads,
)
from trader.risk.engine import RiskEngine
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    NativeQuoteInputs,
    NativeQuoteUnavailableError,
    _native_market_quotes,
)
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
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, Position, PositionSide
from trader_domain.exec_plan import PlanFacts
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.paper_financial import encode_financial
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


if TYPE_CHECKING:
    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from tests.unit.service.test_native_paper_order_records import (
        _ControlledManualChain,
        _NativeHubReads,
    )


@pytest.fixture
def native_quote_initial_inputs(tmp_path: Path) -> Iterator["InitialInputs"]:
    """Use the original synchronous real Core fixture after module collection."""
    original = import_module("tests.unit.service.test_native_paper_initial_state")
    yield from inspect.unwrap(original.initial_inputs)(tmp_path)


@asynccontextmanager
async def _native_quote_case(
    initial: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple["_ControlledManualChain", "_NativeHubReads", NativeQuoteInputs]]:
    """Build the actual PAPER-owned cache DATA; this does not wire Durable RuntimeInputs."""
    producer = import_module("tests.unit.marketdata.test_hub_quote_statistics_24h")
    async with producer._actual_statistics(initial, monkeypatch) as (original, reads):
        case = original.active.case
        quotes = _native_market_quotes(
            reads.statistics_source, reads.hub, case.owner, case.clock._clock
        )
        try:
            yield original, reads, quotes
        finally:
            await quotes.quiesce()


def _native_quote_financial_record(case: "InitialCase") -> bytes:
    """Detached actual native finance only; market/quality Root metadata may move.

    The cut is serialized by its original canonical financial codec: it legitimately
    holds immutable mapping proxies, which a generic ``model_dump`` cannot serialize.
    """
    cut = case.paper._financial_cut
    assert cut is not None
    return encode_financial(cut)


def _native_quote_collector(
    original: "_ControlledManualChain", quotes: NativeQuoteInputs
) -> RiskCollector:
    original_collector = original.risk._source
    assert isinstance(original_collector, RiskCollector)
    ports = dict(original_collector._venues)
    ports[VenueId.BINANCE] = replace(ports[VenueId.BINANCE], quotes=quotes)
    return RiskCollector(
        original.active.case.owner,
        venues=ports,
        operating=original_collector._operating,
        clock=original_collector._clock,
        terms=original_collector._terms,
        offline_limits=original_collector._offline,
        guards=original_collector._guards,
        stage_a=original_collector._stage_a,
        book_stage_a=original_collector._book_stage_a,
        outcomes=original_collector._outcomes,
        authorization=original_collector._authorization,
        operating_guard=original_collector._operating_guard,
    )


def test_original_hub_snapshot_reaches_native_cache_and_original_collector_without_publication(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    """Explicit original Source/Hub refresh -> cache -> old collector; no default wiring claim."""

    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        state = import_module("tests.unit.service.test_native_paper_initial_state")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            reads,
            quotes,
        ):
            case, key = original.active.case, original.intent.instrument_key
            before = await state.physical_census(case)
            financial = _native_quote_financial_record(case)
            collector = _native_quote_collector(original, quotes)
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(key)
                facts = await collector._instrument(key)
            market = facts[3]
            assert market is not None
            reading = quotes._cache[key.symbol]
            reads.statistics_source._validate_quote_statistics_24h_read(reading)
            statistics = reading.observation.statistics
            assert market.liquidity.volume is not None
            assert market.liquidity.volume.quote_volume_24h == statistics.quote_volume
            assert market.liquidity.volume.as_of_utc_ns == statistics.close_ms * NS_PER_MS
            assert market.last_price == statistics.last_price
            assert market.last_price_as_of_utc_ns == statistics.close_ms * NS_PER_MS
            # Raw quote units, never USDT/USD parity or an invented last-trade timestamp.
            assert facts[0] is not None
            published = reads.hub.view.symbol(key.symbol)
            assert published is not None
            assert facts[0].quote_asset == published.record.quote_asset
            assert not case.owner._works
            assert await case.paper.owner.run(lambda writer: not writer.transaction_active)
            assert _native_quote_financial_record(case) == financial
            assert await state.physical_census(case) == before

    asyncio.run(scenario())


def test_native_cache_refuses_copied_same_hub_and_original_source_callback_donor_before_call(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    """Malformed cached DATA and donated callback cannot replace original Hub issuance."""

    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        source_module = import_module("trader.admin.ctl.market_source")
        ports = import_module("trader_domain.market_ports")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            reads,
            quotes,
        ):
            key = original.intent.instrument_key
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(key)
            genuine = quotes._cache[key.symbol]
            assert quotes.quote(key) is not None
            quotes._cache[key.symbol] = copy(genuine)
            try:
                with pytest.raises(ports.MarketRestError):
                    quotes.quote(key)
            finally:
                quotes._cache[key.symbol] = genuine
            calls: list[object] = []

            def donor(*args: object) -> None:
                calls.extend(args)
                raise AssertionError("donated Source validator must not run")

            with monkeypatch.context() as change:
                change.setattr(
                    source_module.BinanceMarketSource, "_validate_quote_statistics_24h_read", donor
                )
                with pytest.raises(ValueError, match=r"^PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED$"):
                    quotes.quote(key)
                assert calls == []
            reads.statistics_source._validate_quote_statistics_24h_read(genuine)
            assert quotes.quote(key) is not None

    asyncio.run(scenario())


def test_native_cache_cross_hub_construction_refuses_and_unsupported_key_does_not_refresh(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        hubs = import_module("tests.unit.marketdata.hubrig")
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        financial_source = import_module("trader.sys.service.paper_financial_source")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            reads,
            quotes,
        ):
            foreign = hubs.make_hub()
            with pytest.raises(
                financial_source.NativePaperFinancialUnavailableError,
                match=r"^PAPER_QUOTE_ORIGINAL_OWNER_REQUIRED$",
            ):
                _native_market_quotes(
                    reads.statistics_source,
                    foreign.hub,
                    original.active.case.owner,
                    original.active.case.clock._clock,
                )
            before = dict(quotes._cache)
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"))
            assert quotes._cache == before
            assert quotes.quote(InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")) is None

    asyncio.run(scenario())


@contextmanager
def _native_statistics_reply(
    initial: "InitialInputs",
    *,
    close_ms: int | None = None,
    entered: threading.Event | None = None,
    release: threading.Event | None = None,
    missing: bool = False,
) -> Iterator[None]:
    """Change only the declared external peer, preserving the actual HTTP/Hub producer."""
    rig = initial[0]
    path = "/fapi/v1/ticker/24hr"
    previous = rig.futures.routes.get(path)

    def reply(message: "Recorded") -> "Reply":
        assert message.method == "GET"
        assert message.query == {"symbol": "BTCUSDT"}
        if entered is not None:
            entered.set()
        if release is not None:
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        at = rig.futures.server_time_ms() if close_ms is None else close_ms
        payload = {
            "symbol": "BTCUSDT",
            "quoteVolume": "1192032000",
            "lastPrice": "82750",
            "openTime": at - 86400000,
            "closeTime": at,
        }
        if missing:
            del payload["quoteVolume"]
        return json_reply(payload)

    rig.futures.route(path, reply)
    try:
        yield
    finally:
        if previous is None:
            rig.futures.routes.pop(path, None)
        else:
            rig.futures.routes[path] = previous


def test_native_cache_keeps_actual_stale_and_future_exchange_asof_without_restamp(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stale DATA keeps its actual time for original risk ages; future DATA is unavailable."""

    async def scenario() -> None:
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            key = original.intent.instrument_key
            old = native_quote_initial_inputs[0].futures.server_time_ms() - 86_400_000
            with _native_statistics_reply(native_quote_initial_inputs, close_ms=old):
                await quotes.refresh(key)
            quote = quotes.quote(key)
            assert quote is not None
            assert quote.volume is not None
            assert quote.volume.as_of_utc_ns == old * NS_PER_MS
            assert quote.last_price_as_of_utc_ns == old * NS_PER_MS
            future = native_quote_initial_inputs[0].futures.server_time_ms() + 86_400_000
            with _native_statistics_reply(native_quote_initial_inputs, close_ms=future):
                await quotes.refresh(key)
            assert quotes.quote(key) is None
            await quotes.quiesce()

    asyncio.run(scenario())


def test_cancelled_native_refresh_evicts_previous_cache_and_retires_actual_borrow(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            key = original.intent.instrument_key
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(key)
            assert quotes.quote(key) is not None
            entered, release = threading.Event(), threading.Event()
            with _native_statistics_reply(
                native_quote_initial_inputs, entered=entered, release=release
            ):
                task = asyncio.create_task(quotes.refresh(key))
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    task.cancel("actual native quote cancellation")
                    with pytest.raises(asyncio.CancelledError) as caught:
                        await task
                    assert caught.value.args == ("actual native quote cancellation",)
                finally:
                    release.set()
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            assert quotes._cache == {}
            assert quotes.quote(key) is None
            await quotes.quiesce()

    asyncio.run(scenario())


def test_missing_actual_statistics_evicts_prior_read_without_favorable_fallback(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        ports = import_module("trader_domain.market_ports")
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            key = original.intent.instrument_key
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(key)
            assert quotes.quote(key) is not None
            with (
                _native_statistics_reply(native_quote_initial_inputs, missing=True),
                pytest.raises(ports.MarketRestError),
            ):
                await quotes.refresh(key)
            assert quotes._cache == {}
            assert quotes.quote(key) is None
            await quotes.quiesce()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("slot", "refusal"),
    [
        ("view", "PAPER_HUB_ORIGINAL_READS_REQUIRED"),
        ("symbol", "PAPER_READ_DEFINING_ORIGIN_REQUIRED"),
        ("verdict", "PAPER_READ_DEFINING_ORIGIN_REQUIRED"),
    ],
)
def test_native_cache_authenticates_view_origin_before_getter_or_method_donor(
    native_quote_initial_inputs: "InitialInputs",
    monkeypatch: pytest.MonkeyPatch,
    slot: str,
    refusal: str,
) -> None:
    """Genuine cached reading reaches original Hub metadata before view dispatch.

    This is a DATA consumer control. It grants no approval, binding or READY.
    The earlier defining Hub/View counterpart is a required source dependency.
    """

    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            reads,
            quotes,
        ):
            key = original.intent.instrument_key
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(key)
            genuine = quotes._cache[key.symbol]
            assert quotes.quote(key) is not None
            actual_view = reads.hub.view
            before = original.active.case.owner._capture_root()
            calls: list[object] = []

            def donor(*args: object) -> None:
                calls.extend(args)
                raise AssertionError("donated view callback must not run")

            owner = type(reads.hub) if slot == "view" else type(actual_view)
            changed = property(donor) if slot == "view" else donor
            with monkeypatch.context() as change:
                change.setattr(owner, slot, changed)
                if slot == "view":
                    # The original Hub 24h statistics guard pins vars(MarketHub) and refuses
                    # earlier on this same quote path (measured DIAG-M24-35d3-A:
                    # owner=MarketHub changed=['view']). Keep that composed refusal exact and
                    # prove the Hub-read guard's own refusal apart on the actual Hub.
                    ports = import_module("trader_domain.market_ports")
                    with pytest.raises(
                        ports.MarketRestError, match=r"^24h statistics defining DATA changed$"
                    ):
                        quotes.quote(key)
                    assert calls == []
                    with pytest.raises(RuntimeError, match=f"^{refusal}$"):
                        _require_native_paper_hub_reads(
                            _NATIVE_PAPER_HUB_READ_COMPLETION, reads.hub
                        )
                else:
                    with pytest.raises(RuntimeError, match=f"^{refusal}$"):
                        quotes.quote(key)
                assert calls == []
                assert quotes._cache[key.symbol] is genuine
                assert original.active.case.owner._capture_root() is before
            reads.statistics_source._validate_quote_statistics_24h_read(genuine)
            assert quotes.quote(key) is not None
            assert original.active.case.owner._capture_root() is before

    asyncio.run(scenario())


def test_native_quote_scope_retirement_drains_observer_cancellation(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            key = original.intent.instrument_key
            entered, release = threading.Event(), threading.Event()
            with _native_statistics_reply(
                native_quote_initial_inputs, entered=entered, release=release
            ):
                borrower = asyncio.create_task(quotes.refresh(key))
                cleanup: asyncio.Task[None] | None = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    with pytest.raises(AttributeError):
                        object.__setattr__(quotes, "_pending", {})
                    cleanup = asyncio.create_task(quotes.quiesce())
                    await asyncio.sleep(0)
                    assert not cleanup.done()
                    object.__setattr__(quotes, "_closed", False)
                    cleanup.cancel("first actual scope observer cancellation")
                    await asyncio.sleep(0)
                    cleanup.cancel("second actual scope observer cancellation")
                    await asyncio.sleep(0)
                    assert not cleanup.done()
                    assert not borrower.done()
                    release.set()
                    with pytest.raises(
                        NativeQuoteUnavailableError, match=r"^NATIVE_QUOTES_REFRESH_SUPERSEDED$"
                    ):
                        await borrower
                    with pytest.raises(asyncio.CancelledError) as caught:
                        await cleanup
                    assert caught.value.args == ("first actual scope observer cancellation",)
                finally:
                    release.set()
                    await asyncio.gather(borrower, return_exceptions=True)
                    if cleanup is not None:
                        await asyncio.gather(cleanup, return_exceptions=True)
            # The original caller Task is STILL active, yet the actual scope is
            # retired: joining this whole Task here would create a close cycle.
            caller = asyncio.current_task()
            assert caller is not None
            assert not caller.done()
            await quotes.quiesce()

    asyncio.run(scenario())


def test_native_quote_quiesce_joins_original_scope_before_rethrowing_current_refusal(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            entered, release = threading.Event(), threading.Event()
            calls: list[str] = []

            def donated_quote(_owner: object, _key: object) -> None:
                calls.append("donor")

            with _native_statistics_reply(
                native_quote_initial_inputs, entered=entered, release=release
            ):
                borrower = asyncio.create_task(quotes.refresh(original.intent.instrument_key))
                cleanup: asyncio.Task[None] | None = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    with monkeypatch.context() as changed:
                        changed.setattr(type(quotes), "quote", donated_quote)
                        cleanup = asyncio.create_task(quotes.quiesce())
                        await asyncio.sleep(0)
                        assert not cleanup.done()
                        assert not borrower.done()
                        release.set()
                        with pytest.raises(
                            InvalidCommit,
                            match=r"^PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED$",
                        ):
                            await borrower
                        with pytest.raises(
                            NativeQuoteUnavailableError,
                            match=r"^NATIVE_QUOTES_ORIGINAL_OWNER_REQUIRED$",
                        ):
                            await cleanup
                        assert calls == []
                finally:
                    release.set()
                    await asyncio.gather(borrower, return_exceptions=True)
                    if cleanup is not None:
                        await asyncio.gather(cleanup, return_exceptions=True)
            await quotes.quiesce()

    asyncio.run(scenario())


@contextmanager
def _native_quote_guard_entry(
    original: FunctionType, inject: "Callable[[], None]"
) -> Iterator[list[int]]:
    """Test-only LINE observer: never a runtime Source/caller authority witness."""
    code = original.__code__
    targets: list[int] = []
    for instruction in dis.get_instructions(code):
        position = instruction.positions
        if (
            instruction.opname == "LOAD_DEREF"
            and instruction.argval == "segment_supplier"
            and position is not None
            and position.lineno is not None
        ):
            targets.append(position.lineno)
    assert len(targets) == 1
    target = targets[0]
    tool = next((value for value in range(6) if sys.monitoring.get_tool(value) is None), None)
    assert tool is not None
    sys.monitoring.use_tool_id(tool, "native quote original guard control")
    previous_global = sys.monitoring.get_events(tool)
    previous_local = sys.monitoring.get_local_events(tool, code)
    hits: list[int] = []

    def observe(actual: object, line: int) -> None:
        if actual is code and line == target and not hits:
            hits.append(line)
            inject()

    previous_callback = sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, observe)
    try:
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.LINE)
        yield hits
    finally:
        sys.monitoring.set_local_events(tool, code, previous_local)
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, previous_callback)
        sys.monitoring.set_events(tool, previous_global)
        sys.monitoring.free_tool_id(tool)


def test_native_quote_guard_refuses_coherent_late_domain_pair_before_getter_and_restores(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        domain = import_module("trader_domain.venues")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            wrapper_candidate: object = vars(type(quotes))["refresh"]
            assert type(wrapper_candidate) is FunctionType
            wrapper = wrapper_candidate
            wrapper_cells = wrapper.__closure__
            assert wrapper_cells is not None
            refresh_candidate: object = dict(
                zip(wrapper.__code__.co_freevars, wrapper_cells, strict=True)
            )["refresh"].cell_contents
            assert type(refresh_candidate) is FunctionType
            refresh = refresh_candidate
            refresh_cells = refresh.__closure__
            assert refresh_cells is not None
            supplier_candidate: object = dict(
                zip(refresh.__code__.co_freevars, refresh_cells, strict=True)
            )["segment_supplier"].cell_contents
            assert type(supplier_candidate) is FunctionType
            supplier = supplier_candidate
            calls: list[str] = []

            def donated_guard(value: object) -> object:
                calls.append("guard")
                return value

            def donated_getter() -> tuple[object, object]:
                calls.append("getter")
                return donated_guard, domain.margin_model_of

            with monkeypatch.context() as changed:

                def inject() -> None:
                    changed.setattr(domain, "_native_segment_operations", donated_getter)
                    changed.setattr(domain, "require_binance_segment", donated_guard)
                    changed.setattr(
                        domain,
                        "_NATIVE_SEGMENT_SUPPLIER",
                        (
                            donated_getter,
                            donated_getter.__code__,
                            donated_getter.__globals__,
                            donated_getter.__closure__,
                            tuple(cell.cell_contents for cell in donated_getter.__closure__ or ()),
                            donated_getter.__defaults__,
                            donated_getter.__kwdefaults__,
                        ),
                    )

                with (
                    _native_quote_guard_entry(refresh, inject) as hits,
                    pytest.raises(
                        ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"
                    ) as caught,
                ):
                    await quotes.refresh(original.intent.instrument_key)
                assert len(hits) == 1
                codes = []
                traceback = caught.value.__traceback__
                while traceback is not None:
                    codes.append(traceback.tb_frame.f_code)
                    traceback = traceback.tb_next
                # Isolate THIS early guard, not a later old profile rejection:
                # the next actual frame after refresh is its retained supplier.
                assert codes[codes.index(refresh.__code__) + 1] is supplier.__code__
                assert calls == []
            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                await quotes.refresh(original.intent.instrument_key)
            assert quotes.quote(original.intent.instrument_key) is not None

    asyncio.run(scenario())


def test_genuine_native_quote_dispatch_refuses_gateway_alias_donor_and_restores(
    native_quote_initial_inputs: "InitialInputs", monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        actor = import_module("tests.unit.service.test_native_paper_order_records")
        state = import_module("tests.unit.service.test_native_paper_initial_state")
        native = import_module("trader.risk.native_paper")
        service_source = import_module("trader.sys.service.paper_service")
        metadata_getter = service_source._source_operation("_native_quote_operation")
        original_selector = metadata_getter("_native_market_quote_operation")
        async with _native_quote_case(native_quote_initial_inputs, monkeypatch) as (
            original,
            _reads,
            quotes,
        ):
            case, key = original.active.case, original.intent.instrument_key
            collector = _native_quote_collector(original, quotes)
            before = await state.physical_census(case)
            financial = _native_quote_financial_record(case)
            calls: list[object] = []

            def donor(*args: object) -> None:
                calls.append(args)
                raise AssertionError("native gateway alias entered before original custody")

            with actor._declared_quote_statistics_peer(native_quote_initial_inputs):
                refresh = original_selector(case.owner, quotes, "refresh")
                await refresh(quotes, key)
                assert (await collector._instrument(key))[3] is not None
                with monkeypatch.context() as changed:
                    changed.setattr(native, "_native_quote_consumer_operation", donor)
                    # The selector is the genuine held original, exposing its
                    # own first callback boundary rather than refusing at a
                    # newly looked-up selector's outer gate.
                    with pytest.raises(
                        InvalidCommit,
                        match=r"^PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED$",
                    ):
                        original_selector(case.owner, quotes, "refresh")
                    assert calls == []
                refresh = original_selector(case.owner, quotes, "refresh")
                await refresh(quotes, key)
                assert (await collector._instrument(key))[3] is not None
            assert _native_quote_financial_record(case) == financial
            assert await state.physical_census(case) == before
            assert not case.owner._works

    asyncio.run(scenario())
