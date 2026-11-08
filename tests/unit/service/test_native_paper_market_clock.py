"""Actual retained PAPER owner over declared financial DATA; no fresh-GR1 claim."""

import asyncio
import copy
from pathlib import Path
from typing import Any

import pytest

from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_clock import parts
from tests.unit.service.test_paper_runtime import _started
from trader.admin.ctl.clock_service import _BinanceClockService, _OwnedExchangeTime
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values
from trader.risk.memory_store import OwnedClockController
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_runtime import NativePaperRuntime


def test_original_paper_market_borrows_same_clock_root_and_http_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            repository = await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            before = repository._digest
            try:
                assert not repository.clock_source().capture().snapshot.samples
                wiring = BinanceMarketWiring(production_market_config(), native._settings)
                async with wiring.paper_runtime(bundle) as market:
                    source = market.hub._store._source_operations._sink
                    assert type(source) is BinanceMarketSource
                    assert source._bundle is bundle
                    assert source._controller is repository.market_source()
                    assert market.clock is paper.owner.clock
                    assert market.hub._rest is bundle.metered_rest
                    assert market.hub._clock_service is bundle.service
                    assert native_paper_market_bundle_values(bundle)["_repository"] is repository
                    assert repository._capture_root().market is not None
                    assert repository._digest == before
                    assert not repository.clock_source().capture().snapshot.samples
                    assert transport.requests == 0
                assert not transport.closed
                bundle.require_current_metadata()
                assert repository._digest == before
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["copy", "unconstructed"])
def test_only_original_completed_clock_instance_can_bind_market_metadata(
    tmp_path: Path, kind: str
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            try:
                shell = (
                    copy.copy(bundle) if kind == "copy" else object.__new__(NativePaperClockBundle)
                )
                with pytest.raises(RuntimeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                    native_paper_market_bundle_values(shell)
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_closed_original_clock_cannot_reinitialize_its_market_lifetime(tmp_path: Path) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            try:
                bundle.close()
                with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                    native_paper_market_bundle_values(bundle)
                with pytest.raises(TypeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                    NativePaperClockBundle.__init__(bundle, parts=native, runtime=owner)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


@pytest.mark.parametrize("target", ["bundle", "service", "reader", "controller", "runtime"])
def test_actual_clock_owner_refuses_property_before_the_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            def donated(_value: object) -> object:
                touched.append(target)
                return None

            targets: dict[str, tuple[type[Any], str, str]] = {
                "bundle": (
                    NativePaperClockBundle,
                    "require_current_metadata",
                    "ORIGINAL_CLASS_CHANGED",
                ),
                "service": (_BinanceClockService, "_read_time", "ORIGINAL_SERVICE_METHOD_REQUIRED"),
                "reader": (_OwnedExchangeTime, "estimate", "ORIGINAL_OWNER_METHOD_REQUIRED"),
                "controller": (OwnedClockController, "capture", "ORIGINAL_OWNER_METHOD_REQUIRED"),
                "runtime": (
                    NativePaperRuntime,
                    "require_started_repository",
                    "ORIGINAL_RUNTIME_METHOD_REQUIRED",
                ),
            }
            kind, name, error = targets[target]
            try:
                with monkeypatch.context() as local:
                    local.setattr(kind, name, property(donated))
                    with pytest.raises(RuntimeError, match=error):
                        native_paper_market_bundle_values(bundle)
                assert touched == []
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())


def test_donated_clock_service_is_refused_before_its_original_property(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with parts(tmp_path) as (paper, native, _transport):

        async def scenario() -> None:
            owner = NativePaperRuntime(settings_at(tmp_path), paper, native.clock_config)
            await _started(owner)
            bundle = NativePaperClockBundle(parts=native, runtime=owner)
            touched: list[str] = []

            class Donated:
                @property
                def _original(self) -> object:
                    touched.append("service")
                    return None

            try:
                with monkeypatch.context() as local:
                    local.setattr(bundle, "_service", Donated())
                    with pytest.raises(RuntimeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):
                        native_paper_market_bundle_values(bundle)
                assert touched == []
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()

        asyncio.run(scenario())
