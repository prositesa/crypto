"""Real native originals and operation completion, including failed composites."""

import json
from collections.abc import Callable
from typing import Any

import pytest

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import (
    BTC,
    COIN,
    USD,
    NativeWorld,
    listing_body,
    native_connections,
    native_world,
)
from tests.unit.marketdata.candlekit import make_history_settings, minute_bar
from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import top_data
from tests.unit.marketdata.support import mark_event, receipt_at, run_async, tick, top_event
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.book_sync import SnapshotOutcome
from trader.marketdata.ingest import IngestSource, LinkCounters
from trader.marketdata.state import SourceClass
from trader.marketdata.subscriptions import PlanSet
from trader.risk.market_source import _market_blocked
from trader_domain.candles import Timeframe
from trader_domain.contract_family import SessionGroup
from trader_domain.market_models import SessionState, SessionType
from trader_domain.market_ports import BookTopEvent, DepthEvent, KlineEvent, SessionEvent
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import (
    MarketControlKind,
    MarketSeriesSource,
    MarketSourcePublishStatus,
    OriginalTimeBasis,
    OwnedConnection,
    _SourceFamily,
)
from trader_domain.order_book import BookState


def _top(world: NativeWorld, update_id: int = 100) -> None:
    world.hub._store.apply_book_top(
        top_event(update_id=update_id, event_ms=world.clock.now_utc_ns() // 1_000_000),
        receipt_at(world.clock),
        source_class=SourceClass.REALTIME,
        connection="fstream/public",
    )


def test_actual_http_listing_composite_retains_every_original_and_unmapped_host_time() -> None:
    world = native_world()
    before = world.clock.monotonic_ns()
    world.load()
    frame = world.capture()
    assert {row.listing.venue for row in frame.listings} == {USD, COIN}
    for row in frame.listings:
        assert row.read_time_basis is OriginalTimeBasis.HOST_UTC_UNMAPPED
        assert row.accepted_mono_ns >= before
        assert row.listing == world.hub._tracker.listing(row.listing.venue)
        assert row.listing.records
        for record in row.listing.records:
            assert world.hub._store.record(record.symbol) == record
    assert frame.quality is None
    assert world.http.paths() == ["/fapi/v1/exchangeInfo", "/dapi/v1/exchangeInfo"]


def test_watch_admission_changes_only_actual_watched_point_without_renewing_listing() -> None:
    world = native_world()
    world.load()
    world.hub._publisher.run_pass()
    before = world.capture()
    assert world.hub.watch((BTC,)).added == (BTC,)
    watched = world.capture()
    assert watched.watched == world.hub.watched == (BTC,)
    assert watched.listings == before.listings
    assert watched.quality is None
    assert world.hub.unwatch((BTC,)) == (BTC,)
    assert world.capture().watched == ()
    assert world.capture().listings == before.listings


def test_late_replan_failure_does_not_rename_watch_as_a_fresh_listing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    original = world.capture().listings

    def fail() -> None:
        raise RuntimeError("replan-after-watch")

    monkeypatch.setattr(world.hub, "_replan", fail)
    with pytest.raises(RuntimeError, match="replan-after-watch"):
        world.hub.watch((BTC,))
    assert world.capture().watched == (BTC,)
    assert world.capture().listings == original
    assert world.capture().quality is None


def test_complete_schedule_and_actual_stream_session_keep_distinct_receipts() -> None:
    world = native_world()
    world.load()
    run_async(world.hub._schedule.read_once())
    frame = world.capture()
    assert frame.schedule is not None
    assert frame.schedule.schedule.sessions
    assert frame.schedule.read_time_basis is OriginalTimeBasis.HOST_UTC_UNMAPPED
    assert frame.schedule.schedule.fetched_utc_ns > 0
    now = world.clock.now_utc_ns() // 1_000_000
    state = SessionState(
        group=SessionGroup.EQUITY,
        session_type=SessionType.NO_TRADING,
        start_ms=now - 1,
        end_ms=now + 60_000,
        event_ms=now,
    )
    receipt = receipt_at(world.clock)
    world.hub._store.apply_session(SessionEvent(stream="!tradingSession", state=state), receipt)
    current = world.capture().schedule
    assert current is not None
    assert frame.schedule.schedule == current.schedule
    # The original schedule is not rewritten into this stream's event time.
    assert all(item.event_ms is None for item in frame.schedule.schedule.sessions)


def test_actual_top_and_mark_keep_complete_native_snapshot_and_original_receipt() -> None:
    world = native_world()
    world.load()
    _top(world)
    receipt = receipt_at(world.clock)
    world.hub._store.apply_mark(
        mark_event(tick(event_ms=world.clock.now_utc_ns() // 1_000_000)),
        receipt,
        connection="fstream/market",
    )
    row = next(item for item in world.capture().instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot == world.hub._store.snapshot(BTC)
    assert row.snapshot.top is not None
    assert row.snapshot.mark is not None
    assert row.top_connection == "fstream/public"
    assert row.mark_connection == "fstream/market"
    assert row.activity_evaluated_mono_ns == world.clock.monotonic_ns()


def test_changed_schedule_closes_then_a_real_unchanged_read_repairs_its_own_scope() -> None:
    world = native_world(include_session_groups=True)
    world.load()
    actual_groups = {row.snapshot.record.session_group for row in world.capture().instruments}
    assert actual_groups >= set(SessionGroup) - {SessionGroup.NONE}
    assert run_async(world.hub._schedule.read_once())
    first = world.capture().schedule
    assert first is not None
    assert len(first.selected_sessions) == len(SessionGroup) - 1
    owned = world.bundle.repository._capture_root().market
    assert owned is not None
    # Real child SESSION publications changed the parent's original Root.
    # Historical originals are visible; no retry/rebase makes it authoritative.
    assert _market_blocked(owned, _SourceFamily.SCHEDULE, ("SCHEDULE",))
    assert run_async(world.hub._schedule.read_once())
    second = world.capture().schedule
    assert second is not None
    assert second.schedule.sessions == first.schedule.sessions
    assert second.schedule.fetched_utc_ns > first.schedule.fetched_utc_ns
    assert second.accepted_mono_ns > first.accepted_mono_ns
    assert second.selected_sessions == first.selected_sessions
    owned = world.bundle.repository._capture_root().market
    assert owned is not None
    assert not _market_blocked(owned, _SourceFamily.SCHEDULE, ("SCHEDULE",))


def test_empty_affected_connection_still_closes_native_quality() -> None:
    world = native_world()
    world.load()
    world.hub._publisher.run_pass()
    assert world.capture().quality is not None
    assert world.hub._store.mark_connection_down("never-connected") == ()
    assert world.capture().quality is None


def test_actual_captured_depth_joins_a_measured_request_and_retains_full_book_originals() -> None:
    world = native_world()
    world.load()
    world.hub.watch((BTC,))
    sync = world.hub._sync
    target = next(item for item in sync.targets if item.symbol == BTC)
    world.http.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    snapshot = run_async(world.bundle.metered_rest.fetch_depth(USD, BTC, 100))
    sync.link_live(target.link, 1)
    now = world.clock.now_utc_ns() // 1_000_000
    # Captured REST levels plus a synthetic, explicitly contiguous joining
    # event exercise the actual synchroniser, not a donated LocalOrderBook.
    data = {
        "e": "depthUpdate",
        "E": now,
        "T": now,
        "s": BTC,
        "U": snapshot.last_update_id,
        "u": snapshot.last_update_id + 1,
        "pu": snapshot.last_update_id - 1,
        "b": [],
        "a": [],
    }
    decoded = BinanceStreamDecoder().decode(
        json.dumps({"stream": "btcusdt@depth@100ms", "data": data})
    )
    assert isinstance(decoded, DepthEvent)
    source = IngestSource(target.link, 1, "btcusdt@depth@100ms", frozenset(), LinkCounters())
    sync.on_depth(decoded, receipt_at(world.clock), source)
    request = next(item for item in sync.poll(world.clock.monotonic_ns()) if item.symbol == BTC)
    sync.snapshot_arrived(request, SnapshotOutcome(snapshot=snapshot, fault=None, elapsed_ns=0))
    row = next(item for item in world.capture().books if item.key.symbol == BTC)
    assert row.view is not None
    assert row.view == world.hub._store.book_view(BTC, None)
    if row.receipt_mono_ns is None:
        assert row.facts is None
    else:
        assert row.facts == sync.facts(BTC, row.receipt_mono_ns)
    assert row.source_generation == 1
    assert row.connection == target.link
    assert row.view.last_update_id == snapshot.last_update_id + 1
    assert row.view.bids[0] == snapshot.bids[0]
    assert row.view.asks[0] == snapshot.asks[0]


def test_closed_native_stream_series_excludes_forming_bar_and_preserves_all_coverage() -> None:
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    store = world.hub._candle_store
    assert store is not None
    opened = (world.clock.now_utc_ns() // 1_000_000 // 60_000 - 2) * 60_000
    for offset, closed in ((0, True), (60_000, False)):
        bar = minute_bar(opened + offset)
        event = KlineEvent(
            stream="btcusdt@kline_1m",
            symbol=BTC,
            interval="1m",
            bar=bar,
            closed=closed,
            event_ms=bar.close_time_ms + 1,
        )
        world.hub._store.apply_kline(event, receipt_at(world.clock))
    row = next(
        item
        for item in world.capture().series
        if item.key.symbol == BTC and item.timeframe is Timeframe.M1
    )
    coverage = store.coverage(BTC, Timeframe.M1)
    assert coverage is not None
    assert row.closed == store.closed(BTC, Timeframe.M1)
    assert row.count == len(row.closed) == 1
    assert all(candle.closed for candle in row.closed)
    assert row.first_open_ms == row.last_open_ms == opened
    assert row.gaps == coverage.gaps
    assert row.incomplete == coverage.incomplete
    assert store.forming(BTC, Timeframe.M1) is not None


def test_actual_reconciler_current_read_publishes_real_proof_without_inventing_a_book() -> None:
    world = native_world()
    world.load()
    batch = run_async(world.bundle.metered_rest.fetch_book_tickers(USD))
    top = next(item for item in batch.tops if item.symbol == BTC)
    world.hub._store.apply_book_top(
        BookTopEvent(stream="!bookTicker", top=top),
        receipt_at(world.clock),
        source_class=SourceClass.THROTTLED,
        connection=None,
    )
    assert not world.hub._sync.has_target(BTC)
    assert run_async(world.hub._reconciler.reconcile_once(USD))
    row = next(item for item in world.capture().books if item.key.symbol == BTC)
    assert row.view is None
    assert row.facts is None
    assert row.proofs == world.hub._reconciler.proofs(BTC)
    assert row.proofs
    assert row.proofs[-1].rest_update_id == top.update_id
    assert row.proofs[-1].top_matches is True
    assert row.proofs[-1].verified_at_mono_ns == world.hub._reconciler.last_success_mono_ns(USD)
    market = world.bundle.repository._capture_root().market
    assert market is not None
    assert not _market_blocked(market, _SourceFamily.PROOF, (USD.value, BTC))


def test_noncurrent_rest_row_is_queued_but_cannot_repair_its_native_proof_fence() -> None:
    world = native_world()
    world.load()
    batch = run_async(world.bundle.metered_rest.fetch_book_tickers(USD))
    top = next(item for item in batch.tops if item.symbol == BTC)
    world.hub._store.apply_book_top(
        BookTopEvent(stream="!bookTicker", top=top),
        receipt_at(world.clock),
        source_class=SourceClass.THROTTLED,
        connection=None,
    )
    assert run_async(world.hub._reconciler.reconcile_once(USD))
    old = next(item for item in world.capture().books if item.key.symbol == BTC).proofs
    assert old
    # This explicitly modeled REST successor is real parsed input, not a fake
    # proof/completion. It is ahead of the unchanged local top and must queue.
    newer = json.loads(raw_body("book_tickers_fapi.json"))
    next(item for item in newer if item["symbol"] == BTC)["lastUpdateId"] = top.update_id + 1
    world.http.on("/fapi/v1/ticker/bookTicker", response(newer))
    assert run_async(world.hub._reconciler.reconcile_once(USD))
    assert world.hub._reconciler.pending > 0
    market = world.bundle.repository._capture_root().market
    assert market is not None
    assert _market_blocked(market, _SourceFamily.PROOF, (USD.value, BTC))
    assert next(item for item in world.capture().books if item.key.symbol == BTC).proofs == old
    assert world.source.writer.publish_book(BTC) is MarketSourcePublishStatus.STALE
    world.hub._publisher.run_pass()
    market = world.bundle.repository._capture_root().market
    assert market is not None
    assert _market_blocked(market, _SourceFamily.PROOF, (USD.value, BTC))


def test_actual_current_and_standby_cannot_launder_old_live_facts(  # noqa: PLR0915
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()

    async def scenario() -> None:  # noqa: PLR0915 - actual active/standby sequence
        async with native_connections(world) as driver:
            supervisor = world.hub._supervisor
            runner = supervisor._runners[FSTREAM_PUBLIC]
            active = runner._current
            assert active is not None
            assert active.listed.is_set()
            assert active.session is not None
            record = world.hub._store.record(BTC)
            assert record is not None
            assert "bookTicker" in active.source.canary
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            packet = json.dumps(
                {
                    "stream": active.source.canary,
                    "data": top_data(record, 999, world.clock.now_utc_ns() // 1_000_000),
                }
            )
            peer.push_text(packet)
            await driver.settle()
            peer.push_text(packet)
            await driver.settle()
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert not _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            current = next(item for item in world.capture().connections if item.name == runner.name)
            assert current.generation == active.generation
            assert current.facts == supervisor.link_facts()[runner.name]
            assert current.facts.phase is LinkPhase.LIVE
            assert current.facts.ever_live is True
            assert current.facts.acked_mono_ns is not None
            finance = world.finance()
            sink = world.hub._store._source_operations._sink
            assert sink is not None
            begin = sink._source_begin

            def failed_mirror(invocation: Any, control: MarketControlKind | None) -> object:
                expected = begin(invocation, control)
                if invocation.callsite == "MarketStateStore.mark_connection_down":
                    raise RuntimeError("actual-link-close-before-mirror")
                return expected

            with monkeypatch.context() as local:
                local.setattr(sink, "_source_begin", failed_mirror)
                with pytest.raises(RuntimeError, match="actual-link-close-before-mirror"):
                    world.hub._store.mark_connection_down(runner.name)
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            # The native factory creates the replacement and the actual reader
            # consumes its genuine ACK/LIST replies. No Connection is donated.
            rotation = runner._begin_rotation(active)
            await driver.seconds(2)
            standby = rotation.replacement
            assert standby is runner._standby
            assert standby is not active
            assert standby.listed.is_set()
            assert runner._current is active
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            assert world.source.writer.publish_connections() is MarketSourcePublishStatus.STALE
            # Only an actual frame of the CURRENT connection can repair it.
            record = world.hub._store.record(BTC)
            assert record is not None
            assert "bookTicker" in active.source.canary
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            peer.push_text(
                json.dumps(
                    {
                        "stream": active.source.canary,
                        "data": top_data(record, 999, world.clock.now_utc_ns() // 1_000_000),
                    }
                )
            )
            await driver.settle()
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert not _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            restored = next(
                item for item in world.capture().connections if item.name == runner.name
            )
            assert restored.generation == active.generation
            assert restored.facts.last_frame_mono_ns is not None
            assert world.finance() == finance

    run_async(scenario())


def test_actual_removed_runner_cannot_complete_after_its_real_getter_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()

    async def scenario() -> None:
        async with native_connections(world) as driver:
            supervisor = world.hub._supervisor
            runner = supervisor._runners[FSTREAM_PUBLIC]
            active = runner._current
            assert active is not None
            assert active.session is not None
            record = world.hub._store.record(BTC)
            assert record is not None
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            packet = json.dumps(
                {
                    "stream": active.source.canary,
                    "data": top_data(record, 999, world.clock.now_utc_ns() // 1_000_000),
                }
            )
            # The first real row may write an instrument child. Its duplicate
            # then gives the current connection a genuine no-child terminal.
            peer.push_text(packet)
            await driver.settle()
            peer.push_text(packet)
            await driver.settle()
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert not _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            finance = world.finance()
            rows = world.source._connections
            complete = world.source._source_complete
            removed = False
            observed: list[tuple[MarketSourcePublishStatus, bool]] = []

            def read_then_remove() -> tuple[OwnedConnection, ...]:
                nonlocal removed
                original = rows()
                assert any(row.name == runner.name for row in original)
                plan = supervisor.plan_set
                supervisor.set_plans(
                    PlanSet(
                        {key: value for key, value in plan.plans.items() if key != runner.key},
                        plan.issues,
                        plan.throttled_streams,
                    )
                )
                # Cancellation has been requested but cannot execute inside
                # this synchronous getter. Registry identity must be checked.
                assert runner.key not in supervisor._runners
                assert runner._current is active
                removed = True
                return original

            def observe_complete(invocation: Any) -> MarketSourcePublishStatus:
                result = complete(invocation)
                if removed and invocation.callsite == "_LinkRunner._read_frame":
                    observed.append((result, runner._current is active))
                return result

            with monkeypatch.context() as local:
                local.setattr(world.source, "_connections", read_then_remove)
                local.setattr(world.source, "_source_complete", observe_complete)
                peer.push_text(packet)
                await driver.settle()
            assert observed == [(MarketSourcePublishStatus.STALE, True)]
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            assert world.source.writer.publish_connections() is MarketSourcePublishStatus.STALE
            assert world.finance() == finance

    run_async(scenario())


def test_actual_standby_book_cannot_repair_failed_current_book(  # noqa: PLR0915
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    world.http.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))

    async def scenario() -> None:  # noqa: PLR0915 - actual active/standby sequence
        async with native_connections(world) as driver:
            runner = world.hub._supervisor._runners[FSTREAM_PUBLIC]
            active = runner._current
            assert active is not None
            assert active.session is not None
            snapshot = await world.bundle.metered_rest.fetch_depth(USD, BTC, 100)
            stream = next(name for name in active.desired if name.startswith("btcusdt@depth"))
            data = {
                "e": "depthUpdate",
                "E": world.clock.now_utc_ns() // 1_000_000,
                "T": world.clock.now_utc_ns() // 1_000_000,
                "s": BTC,
                "U": snapshot.last_update_id,
                "u": snapshot.last_update_id + 1,
                "pu": snapshot.last_update_id - 1,
                "b": [],
                "a": [],
            }
            peer = next(
                session.inner._peer for session in world.streams.logged if session is active.session
            )
            peer.push_text(json.dumps({"stream": stream, "data": data}))
            await driver.settle()
            sync = world.hub._sync
            request = next(
                item
                for item in sync.poll(world.clock.monotonic_ns())
                if item.symbol == BTC and item.generation == active.generation
            )
            sync.snapshot_arrived(
                request, SnapshotOutcome(snapshot=snapshot, fault=None, elapsed_ns=0)
            )
            original = world.hub._store.book_view(BTC, None)
            assert original is not None
            assert original.state in {BookState.SEEDED, BookState.SYNCED}
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert not _market_blocked(market, _SourceFamily.BOOK, (BTC,))
            finance = world.finance()
            sink = world.hub._store._source_operations._sink
            assert sink is not None
            begin = sink._source_begin

            def failed_mirror(invocation: Any, control: MarketControlKind | None) -> object:
                expected = begin(invocation, control)
                if invocation.callsite == "MarketStateStore.detach_book":
                    raise RuntimeError("actual-detach-before-local-mirror")
                return expected

            with monkeypatch.context() as local:
                local.setattr(sink, "_source_begin", failed_mirror)
                with pytest.raises(RuntimeError, match="actual-detach-before-local-mirror"):
                    world.hub._store.detach_book(BTC)
            # Old favorable local values remain. This is the actual laundering
            # hazard, rather than merely trying a standby against an empty book.
            assert world.hub._store.book_view(BTC, None) == original
            rotation = runner._begin_rotation(active)
            await driver.seconds(2)
            standby = rotation.replacement
            assert standby is runner._standby
            assert standby.listed.is_set()
            assert runner._current is active
            peer = next(
                session.inner._peer
                for session in world.streams.logged
                if session is standby.session
            )
            peer.push_text(json.dumps({"stream": stream, "data": data}))
            await driver.settle()
            record = world.hub._store.record(BTC)
            assert record is not None
            assert "bookTicker" in standby.source.canary
            # The actual rotation waits for a matching canary before prepare
            # marks this buffered standby generation live. Let that genuine
            # path run before asking the real synchroniser for its request.
            peer.push_text(
                json.dumps(
                    {
                        "stream": standby.source.canary,
                        "data": top_data(
                            record,
                            snapshot.last_update_id + 1,
                            world.clock.now_utc_ns() // 1_000_000,
                            b=str(snapshot.bids[0][0]),
                            B=str(snapshot.bids[0][1]),
                            a=str(snapshot.asks[0][0]),
                            A=str(snapshot.asks[0][1]),
                        ),
                    }
                )
            )
            await driver.settle()
            request = next(
                item
                for item in sync.poll(world.clock.monotonic_ns())
                if item.symbol == BTC and item.generation == standby.generation
            )
            sync.snapshot_arrived(
                request, SnapshotOutcome(snapshot=snapshot, fault=None, elapsed_ns=0)
            )
            assert world.hub._store.book_view(BTC, None) == original
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert _market_blocked(market, _SourceFamily.BOOK, (BTC,))
            assert world.source.writer.publish_book(BTC) is MarketSourcePublishStatus.STALE
            assert world.finance() == finance
            # The checks above are synchronous after snapshot_arrived, before
            # the actual prepare poll can commit the ready generation. The
            # native handover's BOOK child must then stale its CONNECTION.
            await driver.seconds(1)
            assert runner._current is standby
            market = world.bundle.repository._capture_root().market
            assert market is not None
            assert _market_blocked(market, _SourceFamily.BOOK, (BTC,))
            assert _market_blocked(market, _SourceFamily.CONNECTION, (runner.name,))
            assert world.finance() == finance

    run_async(scenario())


def test_quality_contains_actual_complete_rows_even_when_verdicts_are_not_green() -> None:
    world = native_world()
    world.load()
    result = world.hub._publisher.run_pass()
    native = world.capture()
    actual = world.hub._store.capture_quality_pass()
    assert native.quality is not None
    assert native.quality == actual
    assert {row.snapshot.record.symbol for row in native.quality.rows} == set(
        world.hub.view.symbols(None)
    )
    assert native.quality.time.judgment_utc_ns is None
    assert native.quality.time.evaluation_mono_ns == result.as_of_mono_ns
    assert any(not row.final.gate_open for row in native.quality.rows)
    assert any(row.final.excluded for row in native.quality.rows)
    for symbol, verdict in result.verdicts.items():
        assert world.hub._store.stored_verdict(symbol) is verdict
    assert world.hub._store.stored_global_verdict() is result.global_verdict


def test_native_stale_and_local_association_are_independent_during_genuine_financial_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    original = world.hub._publisher._estimate
    winner: list[object] = []

    def estimate() -> Any:
        if not winner:
            winner.append(world.financial_commit())
        return original()

    monkeypatch.setattr(world.hub._publisher, "_estimate", estimate)
    result = world.hub._publisher.run_pass()
    assert winner
    assert world.capture().quality is None
    local = world.hub._store.capture_quality_pass()
    assert local is not None
    assert local.global_verdict == result.global_verdict
    for symbol, verdict in result.verdicts.items():
        assert world.hub._store.stored_verdict(symbol) is verdict


def test_native_quality_is_closed_before_the_first_clock_callback_and_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    world.hub._publisher.run_pass()
    old_local = world.hub._store.capture_quality_pass()
    assert world.capture().quality is not None
    invoked: list[str] = []

    def fail() -> int:
        invoked.append("M")
        assert world.capture().quality is None
        raise RuntimeError("first-clock-after-close")

    monkeypatch.setattr(world.clock, "monotonic_ns", fail)
    with pytest.raises(RuntimeError, match="first-clock-after-close"):
        world.hub._publisher.run_pass()
    assert invoked == ["M"]
    assert world.capture().quality is None
    assert world.hub._store.capture_quality_pass() == old_local


def test_history_capture_is_detached_and_does_not_read_or_rejudge_current_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    world.hub._publisher.run_pass()
    before = world.capture()

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("inspection must not create a new observation")

    monkeypatch.setattr(world.clock, "monotonic_ns", forbidden)
    monkeypatch.setattr(world.clock, "now_utc_ns", forbidden)
    monkeypatch.setattr(world.hub._publisher, "run_pass", forbidden)
    monkeypatch.setattr(world.bundle.service, "estimate", forbidden)
    first, second = world.capture(), world.capture()
    assert first == second == before
    assert first is not second
    assert first.quality is not second.quality


def test_native_candle_binding_requires_exact_original_source_and_retained_handler() -> None:
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    store = world.hub._candle_store
    assert store is not None
    handler = world.hub._store._kline_handler
    assert handler is not None
    assert world.capture().series_source is MarketSeriesSource.NATIVE
    world.hub.set_kline_handler(None)
    assert world.capture().series_source is MarketSeriesSource.DIAGNOSTIC_ONLY
    world.hub.set_kline_handler(handler)
    assert world.capture().series_source is MarketSeriesSource.NATIVE
    donor = native_world(history=make_history_settings()).hub._candle_store
    assert donor is not None
    assert type(donor) is type(store)
    world.hub.set_candle_source(donor)
    assert world.capture().series_source is MarketSeriesSource.DIAGNOSTIC_ONLY
    world.hub.set_candle_source(store)
    assert world.capture().series_source is MarketSeriesSource.NATIVE


def _selection(world: NativeWorld, family: str) -> MarketSourcePublishStatus:
    writer = world.source.writer
    calls: dict[str, Callable[[], MarketSourcePublishStatus]] = {
        "LISTING": lambda: writer.publish_listing(USD),
        "SCHEDULE": writer.publish_schedule,
        "SESSION": writer.publish_schedule,
        "CONNECTION": writer.publish_connections,
        "INSTRUMENT": lambda: writer.publish_instrument(BTC),
        "BOOK": lambda: writer.publish_book(BTC),
        "PROOF": lambda: writer.publish_book(BTC),
        "SERIES": lambda: writer.publish_series(BTC, Timeframe.M1),
        "CANDLE_BINDING": writer.publish_candle_binding,
        "QUALITY": lambda: writer.begin_quality_pass().publish(),
    }
    return calls[family]()


def _assert_selection_refused(world: NativeWorld, family: str) -> None:
    # Every caller here already completed a genuine quality pass. The retained
    # old quality handle may be inspected but cannot become a fresh completion.
    assert _selection(world, family) is MarketSourcePublishStatus.STALE


def _operation(world: NativeWorld, family: str) -> Callable[[], object]:
    now = world.clock.now_utc_ns() // 1_000_000
    state = SessionState(
        group=SessionGroup.EQUITY,
        session_type=SessionType.NO_TRADING,
        start_ms=now - 1,
        end_ms=now + 1,
        event_ms=now,
    )
    candle_store = world.hub._candle_store
    assert candle_store is not None
    return {
        "LISTING": lambda: run_async(world.hub._universe.read_once(USD)),
        "SCHEDULE": lambda: run_async(world.hub._schedule.read_once()),
        "SESSION": lambda: world.hub._store.apply_session(
            SessionEvent(stream="!tradingSession", state=state), receipt_at(world.clock)
        ),
        "CONNECTION": lambda: world.hub._store.mark_connection_down("fstream/public"),
        "INSTRUMENT": lambda: world.hub._store.invalidate_all("actual-producer-failure"),
        "BOOK": lambda: world.hub._store.detach_book(BTC),
        "PROOF": lambda: world.hub._reconciler.forget((BTC,)),
        "SERIES": lambda: candle_store.request_recheck((BTC,)),
        "CANDLE_BINDING": lambda: world.hub.set_candle_source(None),
        "QUALITY": world.hub._publisher.run_pass,
    }[family]


@pytest.mark.parametrize(
    "family",
    [
        "LISTING",
        "SCHEDULE",
        "SESSION",
        "CONNECTION",
        "INSTRUMENT",
        "BOOK",
        "PROOF",
        "SERIES",
        "CANDLE_BINDING",
        "QUALITY",
    ],
)
def test_every_actual_family_refuses_old_selector_during_close_and_after_failed_mirror(
    monkeypatch: pytest.MonkeyPatch,
    family: str,
) -> None:
    world = native_world(history=make_history_settings())
    world.load()
    world.hub.watch((BTC,))
    world.hub._publisher.run_pass()
    if family == "LISTING":
        changed = json.loads(listing_body("fapi"))
        next(row for row in changed["symbols"] if row["symbol"] == BTC)["status"] = "BREAK"
        world.http.on("/fapi/v1/exchangeInfo", response(changed))
    finance = world.finance()
    clock = world.bundle.repository._capture_root().clock
    # Observe the genuine fixed sink, delegating its real latest-root close.
    # This hook creates no invocation, output, completion or repair token.
    sink = world.hub._store._source_operations._sink
    assert sink is not None
    original = sink._source_begin
    seen: list[str] = []

    def fail(invocation: Any, control: MarketControlKind | None) -> object:
        expected = original(invocation, control)
        if invocation.family.value == family and control is not None and not seen:
            seen.append(family)
            _assert_selection_refused(world, family)
            assert world.capture().quality is None
            raise RuntimeError("actual-close-before-fallible-mirror")
        return expected

    monkeypatch.setattr(sink, "_source_begin", fail)
    with pytest.raises(RuntimeError, match="actual-close-before-fallible-mirror"):
        _operation(world, family)()
    assert seen == [family]
    _assert_selection_refused(world, family)
    assert world.capture().quality is None
    assert world.finance() == finance
    assert world.bundle.repository._capture_root().clock is clock


def test_nested_same_key_terminal_is_not_a_fallback_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = native_world()
    world.load()
    sink = world.hub._store._source_operations._sink
    assert sink is not None
    original = sink._source_complete
    nested: list[str] = []

    def complete(invocation: Any) -> MarketSourcePublishStatus:
        if invocation.callsite == "MarketStateStore.apply_book_top" and not nested:
            nested.append("actual-nested-top")
            _top(world, 101)
        return original(invocation)

    monkeypatch.setattr(sink, "_source_complete", complete)
    _top(world, 100)
    assert nested == ["actual-nested-top"]
    assert world.source.writer.publish_instrument(BTC) is MarketSourcePublishStatus.STALE
    row = next(item for item in world.capture().instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot.top is None
    monkeypatch.setattr(sink, "_source_complete", original)
    _top(world, 102)
    row = next(item for item in world.capture().instruments if item.snapshot.record.symbol == BTC)
    assert row.snapshot.top is not None
    assert row.snapshot.top.update_id == 102
