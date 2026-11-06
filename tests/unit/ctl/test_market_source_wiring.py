"""Native one-world source binding; controlled ports never become authority."""

from dataclasses import fields, replace
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.marketdata.candlekit import make_history_settings
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.marketdata.support import RecordingMarketSourceWriter
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.market_source import build_binance_market_source
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.session import HubParts, MarketHub
from trader.marketdata.state import MarketStateStore, MarketViewImpl
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader_domain.clock import ManualClock
from trader_domain.market_source import MarketSeriesSource, MarketSourcePublishStatus
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


def test_actual_fixed_world_binds_once_without_request_or_stream_start() -> None:
    world = native_world(bind=False)
    assert world.source.reader.capture() is None
    assert world.http.requests == []
    assert world.streams.connect_times == []
    world.source.bind(world.hub)
    frame = world.capture()
    assert frame.source is VenueId.BINANCE
    assert frame.series_source is MarketSeriesSource.ABSENT
    assert frame.listings == ()
    assert frame.instruments == ()
    assert frame.books == ()
    assert frame.series == ()
    assert frame.schedule is None
    assert frame.quality is None
    assert world.hub._rest is world.bundle.metered_rest
    assert world.hub._clock_service is world.bundle.service
    assert world.hub._clock is world.clock
    assert world.bundle.repository.market_source().capture() == frame
    assert world.http.requests == []
    assert world.streams.connect_times == []
    with pytest.raises((TypeError, ValueError, RuntimeError)):
        world.source.bind(world.hub)


def test_factory_and_initial_bind_do_not_measure_or_restamp_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world(bind=False)

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("source construction/binding must not observe a new time")

    monkeypatch.setattr(world.clock, "monotonic_ns", forbidden)
    monkeypatch.setattr(world.clock, "now_utc_ns", forbidden)
    monkeypatch.setattr(world.bundle.service, "estimate", forbidden)
    unused = build_binance_market_source(world.bundle)
    assert unused.reader.capture() is None
    world.source.bind(world.hub)
    assert world.capture().quality is None
    assert world.http.requests == []
    assert world.streams.connect_times == []


def test_hub_and_store_require_an_explicit_writer_without_a_production_default() -> None:
    world = native_world()
    values = {item.name: getattr(world.parts, item.name) for item in fields(HubParts)}
    del values["source_writer"]
    with pytest.raises(TypeError):
        HubParts(**values)
    with pytest.raises(TypeError):
        MarketStateStore(world.clock, world.config.policy, LagMonitor(world.config.policy))  # type: ignore[call-arg]
    assert world.capture().quality is None


@pytest.mark.parametrize("donor", [None, object(), "BINANCE"])
def test_a_caller_cannot_donate_a_backend_or_public_frame(donor: Any) -> None:
    with pytest.raises((TypeError, ValueError, AttributeError)):
        build_binance_market_source(donor)


@pytest.mark.parametrize("changed", ["clock", "service", "rest", "writer", "foreign-hub"])
def test_bind_refuses_equal_or_foreign_native_graph_before_positive_publication(
    changed: str,
) -> None:
    world, foreign = native_world(bind=False), native_world()
    if changed == "foreign-hub":
        hub = foreign.hub
    else:
        substitutions: dict[str, Any] = {
            "clock": ManualClock(
                world.clock.now_utc_ns(), start_monotonic_ns=world.clock.monotonic_ns()
            ),
            "service": foreign.bundle.service,
            "rest": foreign.bundle.metered_rest,
            "writer": foreign.source.writer,
        }
        hub = world.hub
        # Start from the genuinely valid constructed graph, then corrupt the
        # exact original which bind must inspect; do not let an earlier Hub
        # constructor check accidentally satisfy this boundary control.
        target = hub._store if changed == "writer" else hub
        name = {
            "clock": "_clock",
            "service": "_clock_service",
            "rest": "_rest",
            "writer": "_source_writer",
        }[changed]
        setattr(target, name, substitutions[changed])
    with pytest.raises((TypeError, ValueError, RuntimeError)):
        world.source.bind(hub)
    assert world.source.reader.capture() is None
    assert world.http.requests == []


def test_native_history_constructor_can_install_its_handler_before_bind() -> None:
    world = native_world(history=make_history_settings(), bind=False)
    assert world.hub._candle_store is not None
    assert world.hub._candle_keeper is not None
    assert world.source.reader.capture() is None
    world.source.bind(world.hub)
    assert world.capture().series_source is MarketSeriesSource.NATIVE
    assert world.capture().series == ()
    assert world.http.requests == []


def test_legal_external_candle_port_is_diagnostic_not_owned_history() -> None:
    class Diagnostic:
        def series_facts(self, symbol: str) -> None:
            del symbol

    world = native_world(candles=Diagnostic())
    assert world.hub._candle_store is None
    assert world.hub._candle_keeper is None
    assert world.capture().series_source is MarketSeriesSource.DIAGNOSTIC_ONLY
    assert world.capture().series == ()


def test_diagnostic_writer_is_explicit_fresh_and_never_native_authority() -> None:
    first, second = RecordingMarketSourceWriter(), RecordingMarketSourceWriter()
    assert first.publish_connections() is MarketSourcePublishStatus.STALE
    assert first.begin_quality_pass().publish() is MarketSourcePublishStatus.STALE
    assert second.events == []
    assert first.events == [("connections",), ("quality.begin",), ("quality.publish",)]
    assert {name for name in dir(MarketViewImpl) if not name.startswith("_")} == {
        "book",
        "global_verdict",
        "symbol",
        "symbols",
        "verdict",
    }


def test_native_market_binds_to_same_restored_durable_root_without_donating_frames(
    tmp_path: "Path",
) -> None:

    with handoff_rig(tmp_path) as current:
        model = native_world(bind=False)
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock)
        transport.respond_time()
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        source = build_binance_market_source(bundle)
        before = bundle.repository.financial_snapshot()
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
        frame = source.reader.capture()
        assert frame is not None
        assert bundle.repository.market_source() is source.reader
        assert source.reader is not model.source.reader
        assert source.reader.capture() is not model.source.reader.capture()
        assert bundle.repository.financial_snapshot() == before
        assert frame.quality is None
        assert frame.listings == ()
        assert frame.instruments == ()
        assert frame.books == ()
        assert transport.requests == []
