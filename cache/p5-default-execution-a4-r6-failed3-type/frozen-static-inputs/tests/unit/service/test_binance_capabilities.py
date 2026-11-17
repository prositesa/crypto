"""Real restored owners with public scripted listing/registry DATA, not IMAGE proof."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import FunctionType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.ctl.market_source_support import listing_body, native_world
from tests.unit.ctl.test_risk_instrument_source import _body as risk_listing_body
from tests.unit.execution.test_reservations_handoff import HandoffRig, HandoffSource, handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_sbox_channel import _registry_document_data
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import build_binance_market_source
from trader.admin.ctl.virtual_account import policy_terms_from_settings
from trader.execution.intake import IntakeResult, IntentIntake, OccupiedInstruments
from trader.marketdata.session import MarketHub
from trader.risk.engine import RiskEngine
from trader.risk.inputs import GuardSources, OwnedInstruments
from trader.sys.service import binance_capabilities as capability_module
from trader.sys.service import sbox_channel
from trader.sys.service.binance_capabilities import NativeBinanceCapabilities
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.runtime_inputs import NativeMarketPlans
from trader_domain import venues
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue, quantity_unit_of
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    CapabilityStatus,
    ConditionalStore,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, VenueId


@asynccontextmanager
async def _native_parts(
    tmp_path: Path,
    current: HandoffRig,
    *,
    segment: ContractVenue = ContractVenue.USD_M,
    prepare_risk: bool = False,
) -> AsyncIterator[tuple[NativeBinanceCapabilities, ManualClock]]:
    model = native_world(bind=False)
    clock = current.runtime.clock
    assert type(clock) is ManualClock
    transport = ScriptedTransport(clock)
    transport.respond_time()
    transport.on("/fapi/v1/exchangeInfo", response(listing_body("fapi")))
    transport.on("/dapi/v1/exchangeInfo", response(listing_body("dapi")))
    # The existing-only restore is synchronous startup work. Retain the actual
    # native job before awaiting and physically join it before borrowing its result
    # on this service loop; the real restore guard and Store callback stay intact.
    restoration = RetainedJob[DurableBinanceClockBundle](clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        restoration.start(
            partial(
                restore_durable_binance_clock_bundle,
                settings=model.bundle._settings,
                transport=transport,
                clock=clock,
                budgets=default_budgets(model.bundle._settings, clock),
                store=current.runtime,
            ),
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
        )
        bundle = await restoration.quiesce()
    finally:
        await restoration.reap()
    assert restoration.physical_reaped
    assert type(bundle) is DurableBinanceClockBundle
    assert bundle.financial._store.owner is current.runtime.core_writer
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
    settings = settings_at(tmp_path / "settings")
    registry = sbox_channel.NativeImageRegistry(settings, clock, venue=VenueId.BINANCE)

    async def prepare() -> NativeBinanceCapabilities:
        assert (await bundle.service.refresh_round()).installed == 3
        assert await hub._universe.read_once(segment)
        if prepare_risk:
            # Only the real origin bridge needs the separate original full risk
            # listing. Universe rows cannot donate an InstrumentRiskSpec.
            path = (
                "/fapi/v1/exchangeInfo"
                if segment is ContractVenue.USD_M
                else "/dapi/v1/exchangeInfo"
            )
            transport.on(path, response(risk_listing_body(segment)))
            listing = await bundle.market.fetch_instrument_risk(segment)
            assert listing.specs
            assert source.reader.capture_risk_listing(segment) is not None
            owned = OwnedInstruments(bundle.repository.market_source())
            assert owned.instrument(listing.specs[0].key) == listing.specs[0]
        binding = await registry.load(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
        assert binding is not None
        return NativeBinanceCapabilities(
            settings,
            bundle,
            source,
            hub,
            scope=VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
            registry=binding,
        )

    try:
        yield await prepare(), clock
    finally:
        await registry.close()
        assert registry.release_ready


def _publish_data(monkeypatch: pytest.MonkeyPatch) -> None:
    # Replaces only the fixed file read seam, not native custody/slot authority.
    data = canonical_bytes(_registry_document_data()) + b"\n"
    monkeypatch.setattr(sbox_channel, "_fixed_registry_read", lambda: data)


def test_same_native_graph_preserves_unproven_capabilities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:

        async def scenario() -> None:
            _publish_data(monkeypatch)
            async with _native_parts(tmp_path, current) as (source, clock):
                before = source._bundle.repository.financial_snapshot()
                actual = await source.snapshot(
                    InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                    deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                )
                assert actual is not None
                assert actual.algo_query_by_id
                assert actual.conditional_store is ConditionalStore.SEPARATE_ALGO
                assert actual.qty_unit is quantity_unit_of(ContractVenue.USD_M)
                assert not actual.algo_params_verified
                assert actual.close_position_stop is CapabilityStatus.UNVERIFIED
                assert not actual.gtd
                assert actual.post_only_tif is None
                assert not actual.algo_push
                assert not actual.amend
                assert not actual.attached_stop
                assert actual.ack_semantics is None
                assert actual.preplaced_stop == "UNPROVEN"
                assert actual.dead_man is False
                assert source._bundle._raw_client._signer is None
                assert source._bundle.repository.financial_snapshot() == before

        asyncio.run(scenario())


@pytest.mark.parametrize("changed", ["expired", "stale-listing", "future-listing", "foreign-key"])
def test_native_capabilities_refuse_expired_stale_or_foreign_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    with handoff_rig(tmp_path) as current:

        async def scenario() -> None:
            _publish_data(monkeypatch)
            async with _native_parts(tmp_path, current) as (source, clock):
                deadline = clock.monotonic_ns() + 5_000_000_000
                key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
                if changed == "expired":
                    deadline = clock.monotonic_ns()
                elif changed == "stale-listing":
                    clock.advance_ns(source._hub._tracker.listing_max_age_ns + 1)
                    deadline = clock.monotonic_ns() + 5_000_000_000
                elif changed == "future-listing":
                    source._hub._tracker._fetched_mono[ContractVenue.USD_M] = (
                        clock.monotonic_ns() + 1
                    )
                else:
                    key = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
                assert await source.snapshot(key, deadline_ns=deadline) is None

        asyncio.run(scenario())


def test_native_capabilities_refuse_closed_registry_and_foreign_hub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:

        async def scenario() -> None:
            _publish_data(monkeypatch)
            async with _native_parts(tmp_path, current) as (source, clock):
                hub = source._hub
                source._hub = native_world().hub
                with pytest.raises(RuntimeError, match="GRAPH_CHANGED"):
                    await source.snapshot(
                        InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                        deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                    )
                source._hub = hub
                registry = source._registry.source
                assert type(registry) is sbox_channel.NativeImageRegistry
                await registry.close()
                with pytest.raises(RuntimeError, match="GRAPH_CHANGED"):
                    await source.snapshot(
                        InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                        deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                    )

        asyncio.run(scenario())


def test_coin_segment_does_not_borrow_usd_algo_declaration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path, current, segment=ContractVenue.COIN_M) as (
                source,
                clock,
            ):
                actual = await source.snapshot(
                    InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
                    deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                )
                assert actual is not None
                assert not actual.algo_query_by_id
                assert actual.conditional_store is None
                assert not actual.algo_params_verified
                assert actual.qty_unit is quantity_unit_of(ContractVenue.COIN_M)
                assert not actual.gtd
                assert actual.post_only_tif is None
                assert actual.close_position_stop is CapabilityStatus.UNVERIFIED

        asyncio.run(scenario())


async def _evaluated_native_intake(
    source: NativeBinanceCapabilities,
    current: HandoffRig,
) -> tuple[IntentIntake, IntakeResult]:
    # Original risk source DATA crosses the real native RiskEngine/Store commit;
    # it is not a SafeBox/slot/Guard authentication or a LIVE release receipt.
    risk = RiskEngine(
        source._bundle.repository,
        HandoffSource(current.world, source._bundle.repository),
        release_sha256=RELEASE,
    )
    intake = IntentIntake(risk)
    result = await intake.evaluate(current.world.intents[0], OccupiedInstruments({}))
    return intake, result


def test_plan_spent_metadata_await_cannot_start_market_capture_after_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path, current) as (source, clock):
                registry = source._registry.source
                assert type(registry) is sbox_channel.NativeImageRegistry
                settings = registry._settings
                intake, answer = await _evaluated_native_intake(source, current)
                assert answer.answer is not None
                approved = answer.answer.approval
                assert approved is not None
                plans = NativeMarketPlans(
                    settings,
                    source._bundle,
                    source._source,
                    source._hub,
                    scope=source._scope,
                    intake=intake,
                    capabilities=source,
                    guards=GuardSources(),
                    terms=policy_terms_from_settings(settings),
                )
                calls: list[int] = []

                async def spent_metadata(
                    _key: InstrumentKey, *, deadline_ns: int
                ) -> VenueCapabilities:
                    # Explicit callback DATA tests elapsed-await ordering only.
                    calls.append(deadline_ns)
                    clock.advance_ns(11)
                    return VenueCapabilities(scope=source._scope)

                monkeypatch.setattr(source, "snapshot", spent_metadata)
                deadline = clock.monotonic_ns() + 10
                assert (
                    await plans.inputs(
                        approved,
                        DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, 0),
                        deadline_ns=deadline,
                    )
                    is None
                )
                assert calls == [deadline]
                assert not plans._planned
                assert not plans._origins

        asyncio.run(scenario())


@pytest.mark.parametrize(
    "replacement", ["approval-copy", "result-after-await", "risk-owner", "risk-method"]
)
def test_plan_original_held_result_cannot_be_borrowed_by_equal_or_replaced_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    with handoff_rig(tmp_path) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path, current) as (source, clock):
                registry = source._registry.source
                assert type(registry) is sbox_channel.NativeImageRegistry
                settings = registry._settings
                intake, held = await _evaluated_native_intake(source, current)
                assert held.answer is not None
                approved = held.answer.approval
                assert approved is not None
                plans = NativeMarketPlans(
                    settings,
                    source._bundle,
                    source._source,
                    source._hub,
                    scope=source._scope,
                    intake=intake,
                    capabilities=source,
                    guards=GuardSources(),
                    terms=policy_terms_from_settings(settings),
                )
                assert plans._held_result(approved) is held
                assert held.answer.verdict.verdict_hash == approved.verdict_hash
                assert held.answer.verdict.dry_run is False
                original = intake._records[approved.intent_id]
                calls: list[int] = []

                async def metadata(_key: InstrumentKey, *, deadline_ns: int) -> VenueCapabilities:
                    calls.append(deadline_ns)
                    if replacement == "result-after-await":
                        original.result = replace(held)
                    return VenueCapabilities(scope=source._scope)

                def no_market_capture(_key: InstrumentKey) -> None:
                    pytest.fail("foreign or superseded planning result reached market capture")

                monkeypatch.setattr(source, "snapshot", metadata)
                monkeypatch.setattr(plans._instruments, "instrument", no_market_capture)
                chosen = approved
                if replacement == "approval-copy":
                    chosen = approved.model_copy()
                    assert chosen is not approved
                    assert chosen == approved
                elif replacement == "risk-owner":
                    intake._risk_gate = RiskEngine(
                        source._bundle.repository,
                        HandoffSource(current.world, source._bundle.repository),
                        release_sha256=RELEASE,
                    )
                elif replacement == "risk-method":
                    monkeypatch.setattr(plans._risk, "evaluate", plans._risk.recheck)
                deadline = clock.monotonic_ns() + 5_000_000_000
                before = source._bundle.repository.financial_snapshot()
                assert (
                    await plans.inputs(
                        chosen,
                        DispatchKey(chosen.intent_id, DispatchPurpose.PRIMARY, 0, 0),
                        deadline_ns=deadline,
                    )
                    is None
                )
                assert calls == ([deadline] if replacement == "result-after-await" else [])
                assert not plans._planned
                assert not plans._origins
                assert source._bundle.repository.financial_snapshot() == before

        asyncio.run(scenario())


def _segment_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("the segment code donor executed")


@pytest.mark.parametrize("fault", ["getter_alias", "getter_code", "guard_alias", "guard_code"])
def test_native_capabilities_refuse_changed_supplier_without_registry_or_financial_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Original restored graph; donor controls never install a synthetic Source."""
    with handoff_rig(tmp_path) as current:

        async def scenario() -> None:
            _publish_data(monkeypatch)
            async with _native_parts(tmp_path, current) as (source, clock):
                before = source._bundle.repository.financial_snapshot()
                hits: list[bool] = []

                def donated(*_args: object, **_kwargs: object) -> object:
                    hits.append(True)
                    raise AssertionError("the native capability supplier donor executed")

                owner = capability_module if fault.startswith("getter") else venues
                name = (
                    "_native_segment_operations"
                    if fault.startswith("getter")
                    else "require_binance_segment"
                )
                original = getattr(owner, name)
                assert isinstance(original, FunctionType)
                with monkeypatch.context() as mutation:
                    if fault.endswith("alias"):
                        mutation.setattr(owner, name, donated)
                    else:
                        mutation.setattr(
                            original,
                            "__code__",
                            _segment_code_donor.__code__.replace(
                                co_freevars=original.__code__.co_freevars
                            ),
                        )
                    with pytest.raises(
                        ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"
                    ):
                        await source.snapshot(
                            InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                            deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                        )
                    assert hits == []
                    assert source._bundle.repository.financial_snapshot() == before
                healthy = await source.snapshot(
                    InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                    deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                )
                assert healthy is not None
                assert healthy.preplaced_stop == "UNPROVEN"
                assert healthy.close_position_stop is CapabilityStatus.UNVERIFIED
                assert source._bundle.repository.financial_snapshot() == before

        asyncio.run(scenario())
