"""Actual stream terminals retain strict root identity after their instrument child."""

from typing import Any, Never

import pytest

from tests.unit.ctl.market_source_support import BTC, native_connections, native_world
from tests.unit.marketdata.hubkit import FSTREAM_MARKET, mark_array_text
from tests.unit.marketdata.support import run_async
from trader.risk.market_source import _market_blocked
from trader_domain.clock import NS_PER_MS
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import MarketSourcePublishStatus, _SourceFamily


def test_each_new_actual_mark_repairs_its_connection_without_a_duplicate_frame() -> None:
    world = native_world()
    world.load()

    async def scenario() -> None:
        async with native_connections(world) as driver:
            runner = world.hub._supervisor._runners[FSTREAM_MARKET]
            active = runner._current
            assert active is not None
            assert active.session is not None
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            financial = world.finance()
            for _ in range(3):
                await driver.advance(NS_PER_MS)
                before = world.bundle.repository._capture_root()
                peer.push_text(
                    mark_array_text(
                        world.clock.now_utc_ns() // NS_PER_MS,
                        [(BTC, 1)],
                        stream=active.source.canary,
                    )
                )
                await driver.settle()
                root = world.bundle.repository._capture_root()
                assert root is not before
                assert root.market is not None
                assert not _market_blocked(root.market, _SourceFamily.CONNECTION, (runner.name,))
                instrument = next(
                    row for row in world.capture().instruments if row.snapshot.record.symbol == BTC
                )
                assert instrument.snapshot.mark is not None
                assert instrument.snapshot.mark.event_ms == world.clock.now_utc_ns() // NS_PER_MS
                assert instrument.mark_connection == runner.name
                connection = next(
                    row for row in world.capture().connections if row.name == runner.name
                )
                assert connection.generation == active.generation
                assert connection.facts.phase is LinkPhase.LIVE
                assert connection.facts == world.hub._supervisor.link_facts()[runner.name]
                assert world.finance() == financial

    run_async(scenario())


@pytest.mark.parametrize("phase", ["ingest", "watch"])
def test_actual_ingest_or_watch_failure_still_closes_and_ends_its_connection(
    monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    world = native_world()
    world.load()

    async def scenario() -> None:
        async with native_connections(world) as driver:
            runner = world.hub._supervisor._runners[FSTREAM_MARKET]
            active = runner._current
            assert active is not None
            assert active.session is not None
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            financial = world.finance()
            calls: list[str] = []

            def fail(*_args: object, **_kwargs: object) -> Never:
                calls.append(phase)
                raise RuntimeError("actual-frame-processing-failed")

            with monkeypatch.context() as local:
                if phase == "ingest":
                    local.setattr(runner._s.ingest, "handle", fail)
                else:
                    local.setattr(active.watch, "canary_seen", fail)
                peer.push_text(
                    mark_array_text(
                        world.clock.now_utc_ns() // NS_PER_MS,
                        [(BTC, 1)],
                        stream=active.source.canary,
                    )
                )
                await driver.settle()
            assert calls == [phase]
            root = world.bundle.repository._capture_root()
            assert root.market is not None
            assert _market_blocked(root.market, _SourceFamily.CONNECTION, (runner.name,))
            assert world.source.writer.publish_connections() is MarketSourcePublishStatus.STALE
            assert runner._s.source_operations._active == 0
            assert world.finance() == financial

    run_async(scenario())


def test_unrelated_actual_financial_publication_still_refuses_the_connection_cas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()

    async def scenario() -> None:
        async with native_connections(world) as driver:
            runner = world.hub._supervisor._runners[FSTREAM_MARKET]
            active = runner._current
            assert active is not None
            assert active.session is not None
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            original = world.source._source_complete
            observed: list[MarketSourcePublishStatus] = []

            def publish_finance_then_complete(invocation: Any) -> MarketSourcePublishStatus:
                if invocation.callsite == "_LinkRunner._read_frame":
                    world.financial_commit()
                    result = original(invocation)
                    observed.append(result)
                    return result
                return original(invocation)

            with monkeypatch.context() as local:
                local.setattr(world.source, "_source_complete", publish_finance_then_complete)
                peer.push_text(
                    mark_array_text(
                        world.clock.now_utc_ns() // NS_PER_MS,
                        [(BTC, 1)],
                        stream=active.source.canary,
                    )
                )
                await driver.settle()
            assert observed == [MarketSourcePublishStatus.STALE]
            root = world.bundle.repository._capture_root()
            assert root.market is not None
            assert _market_blocked(root.market, _SourceFamily.CONNECTION, (runner.name,))
            assert runner._s.source_operations._active == 0

    run_async(scenario())
