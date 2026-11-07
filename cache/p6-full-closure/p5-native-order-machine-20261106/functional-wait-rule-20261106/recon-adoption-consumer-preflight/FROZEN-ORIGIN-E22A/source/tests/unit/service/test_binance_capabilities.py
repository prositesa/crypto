"""Real restored owners with public scripted listing/registry DATA, not IMAGE proof."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.ctl.market_source_support import listing_body, native_world
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_sbox_channel import _registry_document_data
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.market_source import build_binance_market_source
from trader.marketdata.session import MarketHub
from trader.sys.service import sbox_channel
from trader.sys.service.binance_capabilities import NativeBinanceCapabilities
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue, quantity_unit_of
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import CapabilityStatus, ConditionalStore, VenueScope
from trader_domain.venues import InstrumentKey, VenueId


@asynccontextmanager
async def _native_parts(
    tmp_path: Path,
    *,
    segment: ContractVenue = ContractVenue.USD_M,
) -> AsyncIterator[tuple[NativeBinanceCapabilities, ManualClock]]:
    with handoff_rig(tmp_path) as current:
        model = native_world(bind=False)
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock)
        transport.respond_time()
        transport.on("/fapi/v1/exchangeInfo", response(listing_body("fapi")))
        transport.on("/dapi/v1/exchangeInfo", response(listing_body("dapi")))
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
        settings = settings_at(tmp_path / "settings")
        registry = sbox_channel.NativeImageRegistry(settings, clock, venue=VenueId.BINANCE)

        async def prepare() -> NativeBinanceCapabilities:
            assert (await bundle.service.refresh_round()).installed == 3
            assert await hub._universe.read_once(segment)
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
    async def scenario() -> None:
        _publish_data(monkeypatch)
        async with _native_parts(tmp_path) as (source, clock):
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
    async def scenario() -> None:
        _publish_data(monkeypatch)
        async with _native_parts(tmp_path) as (source, clock):
            deadline = clock.monotonic_ns() + 5_000_000_000
            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
            if changed == "expired":
                deadline = clock.monotonic_ns()
            elif changed == "stale-listing":
                clock.advance_ns(source._hub._tracker.listing_max_age_ns + 1)
                deadline = clock.monotonic_ns() + 5_000_000_000
            elif changed == "future-listing":
                source._hub._tracker._fetched_mono[ContractVenue.USD_M] = clock.monotonic_ns() + 1
            else:
                key = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
            assert await source.snapshot(key, deadline_ns=deadline) is None

    asyncio.run(scenario())


def test_native_capabilities_refuse_closed_registry_and_foreign_hub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish_data(monkeypatch)
        async with _native_parts(tmp_path) as (source, clock):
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
    _publish_data(monkeypatch)

    async def scenario() -> None:
        async with _native_parts(tmp_path, segment=ContractVenue.COIN_M) as (source, clock):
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
