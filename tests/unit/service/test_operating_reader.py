"""NativeOperatingReader: the hub's truthful global verdict, never a favourable operating fact.

Real native collaborators only: the actual MarketHub, its own ManualClock and the actual
repository behind RepositoryClock (tests.unit.ctl.market_source_support). A verdict enters
through the hub store's own publisher, as the quality publisher does.
"""

import ast
import asyncio
from pathlib import Path

import pytest

from tests.unit.ctl.market_source_support import NativeWorld, native_world
from tests.unit.domain.quality_support import make_global
from trader.risk.inputs import OperatingReader, RepositoryClock
from trader.sys.service import operating_reader
from trader.sys.service.operating_reader import NativeOperatingReader
from trader_domain.clock import ManualClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.market_quality import GlobalState
from trader_domain.risk_inputs import GlobalQuality

_MS = 1_000_000


def _world(*, refreshed: bool = True) -> NativeWorld:
    world = native_world()
    if refreshed:
        assert asyncio.run(world.bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED
    return world


def _reader(world: NativeWorld) -> NativeOperatingReader:
    return NativeOperatingReader(world.hub, world.clock, world.bundle.repository)


def _owned_now(world: NativeWorld) -> int:
    now = RepositoryClock(world.bundle.repository).now_utc_ns()
    assert now is not None
    return now


def test_reader_serves_the_operating_port() -> None:
    assert isinstance(_reader(_world()), OperatingReader)


def test_operating_facts_are_never_reported() -> None:
    # No AI, database, audit or malformed-response owner exists: unknown, never True/False.
    world = _world()
    world.hub._store.publish_verdicts({}, make_global(now=world.clock.monotonic_ns()))
    assert _reader(world).operating() is None


def test_the_hub_its_clock_and_a_native_repository_are_required() -> None:
    world, foreign = _world(), _world()
    with pytest.raises(TypeError, match="MarketHub"):
        NativeOperatingReader(object(), world.clock, world.bundle.repository)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="monotonic clock"):
        NativeOperatingReader(world.hub, foreign.clock, world.bundle.repository)
    with pytest.raises(TypeError, match="monotonic clock"):
        NativeOperatingReader(world.hub, ManualClock(0), world.bundle.repository)
    with pytest.raises(TypeError):
        NativeOperatingReader(world.hub, world.clock, object())  # type: ignore[arg-type]


def test_a_published_verdict_is_projected_at_its_observed_moment() -> None:
    world = _world()
    verdict = make_global(now=world.clock.monotonic_ns())
    world.hub._store.publish_verdicts({}, verdict)
    world.clock.advance_ns(250 * _MS)
    quality = _reader(world).global_quality()
    assert type(quality) is GlobalQuality
    assert quality.state is verdict.state is GlobalState.OK
    assert quality == GlobalQuality.of(verdict, as_of_utc_ns=_owned_now(world) - 250 * _MS)


def test_an_unpublished_verdict_is_unknown() -> None:
    world = _world()
    quality = _reader(world).global_quality()
    assert type(quality) is GlobalQuality
    assert quality.state is GlobalState.UNKNOWN
    assert quality.as_of_utc_ns == _owned_now(world)


def test_a_stale_verdict_is_the_hubs_unknown() -> None:
    world = _world()
    world.hub._store.publish_verdicts({}, make_global(now=world.clock.monotonic_ns()))
    limit = world.hub.view._verdict_max_age_ns
    world.clock.advance_ns(limit + 1)
    quality = _reader(world).global_quality()
    assert quality is not None
    assert quality.state is GlobalState.UNKNOWN


def test_an_unknown_owned_clock_gives_none() -> None:
    world = _world(refreshed=False)
    world.hub._store.publish_verdicts({}, make_global(now=world.clock.monotonic_ns()))
    assert RepositoryClock(world.bundle.repository).now_utc_ns() is None
    assert _reader(world).global_quality() is None


def test_a_verdict_from_the_future_gives_none() -> None:
    world = _world()
    ahead = world.clock.monotonic_ns() + 5 * _MS
    world.hub._store.publish_verdicts({}, make_global(now=ahead))
    assert _reader(world).global_quality() is None


def test_the_module_reaches_no_store_brain_vault_or_socket() -> None:
    tree = ast.parse(Path(operating_reader.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    # P5 S1 added the Store health reads; AI-HEALTH-PRODUCER-20261121 the injected AI-health port.
    # Still no brain, vault or socket module.
    assert imported == {
        "types",
        "trader.marketdata.session",
        "trader.risk.durable_repository",
        "trader.risk.inputs",
        "trader.risk.memory_store",
        "trader.store.repos.risk_publication",
        "trader.store.runtime",
        "trader_domain.ai_health",
        "trader_domain.clock",
        "trader_domain.risk_inputs",
    }
