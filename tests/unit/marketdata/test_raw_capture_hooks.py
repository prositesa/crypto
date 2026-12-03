"""Original keeper visibility and the actual RAW-to-broker capture boundary."""

import asyncio
from dataclasses import replace
from types import MappingProxyType
from typing import Never

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.bookkit import BTC, PUBLIC, single_world, snapshot
from tests.unit.marketdata.hubkit import VirtualWaiter, book_ticker_text
from tests.unit.marketdata.support import EVENT_MS, run_async
from tests.unit.marketdata.test_native_events import frame, native_world, trade_text
from trader.marketdata.book_sync import SnapshotOutcome
from trader.marketdata.events import NativeData
from trader.marketdata.paper_capture import RawPaperCapture
from trader.marketdata.snapshots import SnapshotScheduler
from trader_domain.contract_family import ContractVenue
from trader_domain.order_book import DepthDelta, DepthSnapshot
from trader_domain.venues import InstrumentKey

KEY = InstrumentKey(ContractVenue.USD_M, BTC)


def test_owned_rest_completion_and_active_visibility_are_distinct_and_not_renewed() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request,) = world.poll()
    original = world.receipt()
    world.advance(1)
    world.sync.snapshot_arrived(
        request, SnapshotOutcome(snapshot=snapshot(100), fault=None, receipt=original)
    )
    book = world.world.view.book(BTC, None)
    assert book is not None
    origin = world.sync.book_origin(KEY, book)
    assert origin is not None
    assert origin.receipt == original
    assert origin.serving_visible_at_mono_ns == world.now > original.mono_ns
    assert isinstance(origin.original, DepthSnapshot)
    assert origin.original.last_update_id == 100
    assert world.sync.book_origin(KEY, replace(book)) == origin
    world.advance(7)
    assert world.sync.note_verified(BTC, world.now)
    assert world.sync.book_origin(KEY, book) == origin


def test_buffered_final_book_without_original_join_is_unknown_until_actual_live_apply() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(
        request, SnapshotOutcome(snapshot=snapshot(100), fault=None, receipt=world.receipt())
    )
    before = world.world.view.book(BTC, None)
    assert before is not None
    assert before.last_update_id == 105
    assert world.sync.book_origin(KEY, before) is None
    world.advance(0.1)
    received = world.receipt()
    world.feed(BTC, 106, 110, 105)
    after = world.world.view.book(BTC, None)
    assert after is not None
    origin = world.sync.book_origin(KEY, after)
    assert origin is not None
    assert origin.receipt == received
    assert origin.book_version == after.version
    assert origin.last_update_id == after.last_update_id == 110
    assert isinstance(origin.original, DepthDelta)
    assert origin.original.last_id == 110
    assert origin.serving_visible_at_mono_ns == world.now
    assert (origin.connection, origin.generation) == (PUBLIC, 1)
    assert world.sync.book_origin(KEY, before) is None


def test_standby_rest_completion_only_becomes_visible_when_actual_generation_commits() -> None:
    world = single_world()
    world.build(BTC)
    world.sync.begin_generation(PUBLIC, 2)
    world.advance(5)
    (request,) = tuple(item for item in world.poll() if item.generation == 2)
    received = world.receipt()
    world.sync.snapshot_arrived(
        request, SnapshotOutcome(snapshot=snapshot(900), fault=None, receipt=received)
    )
    before = world.world.view.book(BTC, None)
    assert before is not None
    assert before.last_update_id != 900
    world.advance(2)
    assert world.sync.commit_generation(PUBLIC, 2)
    after = world.world.view.book(BTC, None)
    assert after is not None
    assert after.last_update_id == 900
    origin = world.sync.book_origin(KEY, after)
    assert origin is not None
    assert origin.receipt == received
    assert origin.serving_visible_at_mono_ns == world.now > received.mono_ns
    assert world.sync.book_origin(KEY, before) is None


def test_scheduler_records_actual_completion_clock_in_named_receipt_fields() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request,) = world.poll()
    clock = world.world.clock

    class Rest:
        async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
            assert (venue, symbol, limit) == (ContractVenue.USD_M, BTC, request.limit)
            await asyncio.sleep(0)
            clock.advance_ns(11)
            return snapshot(100)

    async def scenario() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            scheduler = SnapshotScheduler(Rest(), clock, VirtualWaiter(clock))
            outcome = await scheduler.fetch(request, lambda _: True)
            assert outcome is not None
            assert outcome.receipt is not None
            assert outcome.receipt.mono_ns == clock.monotonic_ns()
            assert outcome.receipt.utc_ns == clock.now_utc_ns()
            assert outcome.elapsed_ns == 11

    run_async(scenario())


def test_actual_capture_runs_before_queue_and_keeps_earlier_snapshot_after_new_top() -> None:
    ingest, source, world, publisher, sub = native_world()
    ingest.handle(frame(book_ticker_text(BTC, 1, EVENT_MS), 1), source)
    sub.get_nowait()
    calls: list[int] = []

    def capture(raw: NativeData) -> RawPaperCapture:
        assert sub.pending == 0
        calls.append(raw.origin.frame.sequence)
        return RawPaperCapture(
            raw=raw,
            inputs=MappingProxyType({KEY: (world.store.snapshot(BTC), None, None, None)}),
            origins=MappingProxyType({}),
            errors=(),
        )

    publisher.set_paper_capture(capture)
    ingest.handle(frame(trade_text(77), 2), source)
    ingest.handle(frame(book_ticker_text(BTC, 3, EVENT_MS), 3), source)
    event = sub.get_nowait()
    assert event.paper_capture is not None
    assert event.paper_capture_error is None
    assert event.paper_capture.raw == event.native
    captured = event.paper_capture.inputs[KEY][0]
    assert captured is not None
    assert captured.top is not None
    assert captured.top.update_id == 1
    current = world.store.snapshot(BTC)
    assert current is not None
    assert current.top is not None
    assert current.top.update_id == 3
    assert calls == [2]


def test_auxiliary_capture_failure_retains_original_raw_and_visible_error_without_gap() -> None:
    ingest, source, _, publisher, sub = native_world()
    failure = RuntimeError("read boundary unavailable")

    def capture(_raw: NativeData) -> Never:
        raise failure

    publisher.set_paper_capture(capture)
    ingest.handle(frame(trade_text(77), 1), source)
    event = sub.get_nowait()
    assert event.native is not None
    assert event.native.origin.frame.sequence == 1
    assert event.paper_capture is None
    assert event.paper_capture_error is failure
    assert not sub.incomplete_keys()
    publisher.set_paper_capture(None)
    ingest.handle(frame(trade_text(78), 2), source)
    next_event = sub.get_nowait()
    assert next_event.native is not None
    assert next_event.paper_capture is None
    assert next_event.paper_capture_error is None


def test_capture_compare_retains_foreign_binding_through_original_raw_delivery() -> None:
    ingest, source, _, publisher, sub = native_world()
    own_calls: list[int] = []
    foreign_calls: list[int] = []

    def own(raw: NativeData) -> RawPaperCapture:
        own_calls.append(raw.origin.frame.sequence)
        return RawPaperCapture(
            raw=raw, inputs=MappingProxyType({}), origins=MappingProxyType({}), errors=()
        )

    def foreign(raw: NativeData) -> RawPaperCapture:
        foreign_calls.append(raw.origin.frame.sequence)
        return RawPaperCapture(
            raw=raw, inputs=MappingProxyType({}), origins=MappingProxyType({}), errors=()
        )

    assert publisher.compare_paper_capture(None, own)
    assert not publisher.compare_paper_capture(None, foreign)
    assert not publisher.compare_paper_capture(foreign, None)
    ingest.handle(frame(trade_text(77), 1), source)
    assert sub.get_nowait().paper_capture is not None
    assert own_calls == [1]
    assert foreign_calls == []
    publisher.set_paper_capture(foreign)
    assert not publisher.compare_paper_capture(own, None)
    ingest.handle(frame(trade_text(78), 2), source)
    assert sub.get_nowait().paper_capture is not None
    assert own_calls == [1]
    assert foreign_calls == [2]
    assert publisher.compare_paper_capture(foreign, None)
    ingest.handle(frame(trade_text(79), 3), source)
    assert sub.get_nowait().paper_capture is None
    assert publisher.compare_paper_capture(None, own)
    assert publisher.compare_paper_capture(own, None)
