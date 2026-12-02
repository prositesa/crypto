"""Original RAW ingest provenance/continuity; ordinary keeper and coalesced views stay original."""

import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.marketdata.hubkit import book_ticker_text, kline_text, mark_single_text
from tests.unit.marketdata.support import EVENT_MS, NOW, make_world
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.events import (
    EventBroker,
    EventSubscription,
    MarketEventKind,
    NativeDataKind,
    NativeGapReason,
)
from trader.marketdata.feeds import FeedEmptyError, FeedPolicy
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters
from trader.marketdata.native_events import NativeEventPublisher
from trader.marketdata.state import Receipt
from trader_domain.clock import ClockOffsetEstimator, ClockOffsetSnapshot
from trader_domain.market_models import BookTop, MarkPriceTick, StreamHost
from trader_domain.market_ports import KlineEvent
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTrade


def frame(text: str, sequence: int = 1) -> StreamFrame:
    return StreamFrame(
        text, NOW + sequence, (EVENT_MS + 100) * 1_000_000, sequence, len(text.encode("utf-8"))
    )


def native_world(
    snapshot: Callable[[], ClockOffsetSnapshot | None] = lambda: None,
) -> tuple[FrameIngest, IngestSource, Any, NativeEventPublisher, EventSubscription]:
    world = make_world()
    broker = EventBroker()
    sub = broker.subscribe(
        (MarketEventKind.RAW_TICK, MarketEventKind.RAW_BAR),
        ("BTCUSDT",),
        32,
        FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
    )
    publisher = NativeEventPublisher(broker, snapshot)
    ingest = FrameIngest(BinanceStreamDecoder(), world.store)
    ingest.set_native_sink(publisher)
    source = IngestSource(
        "fstream/public", 1, "!bookTicker", frozenset(), LinkCounters(), host=StreamHost.FSTREAM
    )
    return ingest, source, world, publisher, sub


def trade_text(aggregate_id: int) -> str:
    return json.dumps(
        {
            "stream": "btcusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "BTCUSDT",
                "E": EVENT_MS,
                "T": EVENT_MS - 7,
                "a": aggregate_id,
                "p": "82784.35",
                "q": "2.500",
                "f": 10,
                "l": 13,
                "m": True,
            },
        }
    )


def test_native_top_keeps_original_e_t_receipt_source_and_frame_without_coalescing() -> None:
    ingest, source, world, _, sub = native_world()
    text = json.loads(book_ticker_text("BTCUSDT", 7, EVENT_MS))
    text["data"]["T"] = EVENT_MS - 3
    received = frame(json.dumps(text))
    ingest.handle(received, source)
    event = sub.get_nowait()
    assert event.kind is MarketEventKind.RAW_TICK
    assert event.native is not None
    row = event.native
    assert row.key.kind is NativeDataKind.BOOK_TOP
    assert row.origin.frame is received
    assert row.origin.receipt == Receipt(received.received_mono_ns, received.received_utc_ns)
    assert (row.origin.connection, row.origin.generation, row.origin.host) == (
        "fstream/public",
        1,
        StreamHost.FSTREAM,
    )
    assert row.origin.clock is None  # Missing owned snapshot remains UNKNOWN.
    assert isinstance(row.value, BookTop)
    assert row.value.event_ms == EVENT_MS
    assert row.value.tx_ms == EVENT_MS - 3
    assert row.value.bid == Decimal("82784.30")
    assert world.store.snapshot("BTCUSDT").top is row.value
    # Duplicate raw frames are still two observations, even though the original store dedupes.
    ingest.handle(frame(json.dumps(text), 2), source)
    assert sub.get_nowait().native is not None
    assert world.store.counters.duplicate_tops == 1
    assert not sub.incomplete_keys()


def test_native_mark_keeps_funding_t_as_funding_time_not_transaction_time() -> None:
    ingest, source, _, _, sub = native_world()
    ingest.handle(
        frame(mark_single_text("BTCUSDT", EVENT_MS, stream="btcusdt@markPrice@1s")), source
    )
    row = sub.get_nowait().native
    assert row is not None
    assert row.key.kind is NativeDataKind.MARK
    assert isinstance(row.value, MarkPriceTick)
    assert row.value.event_ms == EVENT_MS
    assert row.value.next_funding_ms == EVENT_MS + 28_800_000
    assert row.value.mark == Decimal("82786.24767391")


@pytest.mark.parametrize("closed", [False, True])
def test_native_bar_keeps_forming_flag_and_original_keeper_receipt(closed: bool) -> None:
    ingest, source, world, _, sub = native_world()
    kept: list[tuple[KlineEvent, Receipt]] = []
    world.store.set_kline_handler(lambda event, receipt: kept.append((event, receipt)))
    received = frame(kline_text("BTCUSDT", EVENT_MS, closed=closed))
    ingest.handle(received, source)
    event = sub.get_nowait()
    assert event.kind is MarketEventKind.RAW_BAR
    assert event.native is not None
    assert isinstance(event.native.value, KlineEvent)
    assert event.native.value.closed is closed
    assert kept == [(event.native.value, Receipt.from_frame(received))]


def test_native_snapshot_is_captured_before_keeper_and_publication_after_keeper() -> None:
    # Estimator export is the real immutable snapshot operation, not an estimate restamped as one.
    world = make_world()
    estimator = ClockOffsetEstimator(world.clock)
    ingest, source, actual, _, sub = native_world(estimator.snapshot)
    before = estimator.snapshot()

    def keeper(_event: KlineEvent, _receipt: Receipt) -> None:
        assert sub.pending == 0
        estimator.invalidate()

    actual.store.set_kline_handler(keeper)
    ingest.handle(frame(kline_text("BTCUSDT", EVENT_MS, closed=True)), source)
    row = sub.get_nowait().native
    assert row is not None
    assert row.origin.clock == before
    assert not before.invalidated
    assert estimator.snapshot().invalidated


def test_native_keeper_failure_does_not_publish_a_successful_raw_bar() -> None:
    ingest, source, world, _, sub = native_world()

    def fail(_event: KlineEvent, _receipt: Receipt) -> None:
        raise RuntimeError("keeper refused")

    world.store.set_kline_handler(fail)
    with pytest.raises(RuntimeError, match="keeper refused"):
        ingest.handle(frame(kline_text("BTCUSDT", EVENT_MS, closed=True)), source)
    assert sub.pending == 0


def test_native_nonserving_rotation_frames_keep_old_ingest_but_publish_no_raw() -> None:
    ingest, source, world, _, sub = native_world()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 7, EVENT_MS)), source, display_serving=False)
    assert world.store.snapshot("BTCUSDT").top is not None
    assert sub.pending == 0


def test_native_sequence_hole_emits_gap_before_current_data_and_stays_incomplete() -> None:
    ingest, source, _, _, sub = native_world()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS)), source)
    sub.get_nowait()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 3, EVENT_MS), 3), source)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.FRAME_SEQUENCE
    assert (gap.previous_sequence, gap.next_sequence) == (1, 3)
    assert sub.get_nowait().native is not None
    assert sub.incomplete_keys() == {gap.key}
    assert sub.clear_incomplete(gap.key)
    assert not sub.incomplete_keys()


def test_native_aggregate_jump_records_endpoints_but_never_a_lost_print_count() -> None:
    ingest, source, _, _, sub = native_world()
    ingest.handle(frame(trade_text(40)), source)
    first = sub.get_nowait().native
    assert first is not None
    assert isinstance(first.value, AggregateTrade)
    assert first.value.trade_ms == EVENT_MS - 7
    ingest.handle(frame(trade_text(44), 2), source)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.AGGREGATE_ID
    assert (gap.previous_aggregate_id, gap.next_aggregate_id) == (40, 44)
    assert sub.get_nowait().native is not None
    # Duplicate/old aggregate ids and long silence are not a second inferred loss.
    ingest.handle(frame(trade_text(44), 3), source)
    assert sub.get_nowait().native is not None
    with pytest.raises(FeedEmptyError):
        sub.get_nowait()


def test_native_decoder_drop_invalidates_observed_series_before_next_data() -> None:
    ingest, source, _, _, sub = native_world()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS)), source)
    sub.get_nowait()
    broken = json.dumps(
        {"stream": "btcusdt@bookTicker", "data": {"e": "bookTicker", "s": "BTCUSDT"}}
    )
    ingest.handle(frame(broken, 2), source)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.DECODE_DROP
    assert gap.origin is not None
    assert gap.origin.frame.text == broken
    ingest.handle(frame(book_ticker_text("BTCUSDT", 3, EVENT_MS), 3), source)
    assert sub.get_nowait().native is not None
    assert sub.incomplete_keys() == {gap.key}


def test_native_source_loss_replacement_and_late_old_retirement_keep_actual_coordinates() -> None:
    ingest, source, _, publisher, sub = native_world()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS)), source)
    sub.get_nowait()
    publisher.lost(source.name, 99, NOW + 50)
    assert sub.pending == 0
    publisher.lost(source.name, 1, NOW + 70)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.SOURCE_LOST
    assert gap.at_mono_ns == NOW + 70
    assert gap.origin is None
    publisher.adopted(source.name, 2, NOW + 80)
    assert sub.get_nowait().gap is not None
    replacement = IngestSource(
        source.name, 2, "!bookTicker", frozenset(), source.counters, host=source.host
    )
    ingest.handle(frame(book_ticker_text("BTCUSDT", 2, EVENT_MS)), replacement)
    assert sub.get_nowait().gap is not None
    assert sub.get_nowait().native is not None
    publisher.lost(source.name, 1, NOW + 90)
    assert sub.pending == 0


def test_native_snapshot_error_counts_failure_without_healthy_data_and_old_ingest_still_runs() -> (
    None
):
    def unavailable() -> ClockOffsetSnapshot:
        raise RuntimeError("snapshot unavailable")

    ingest, source, world, _, sub = native_world(unavailable)
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS)), source)
    assert source.counters.sink_errors == 1
    assert world.store.snapshot("BTCUSDT").top is not None
    assert sub.pending == 0


def test_native_original_resubscription_marks_only_that_actual_observed_symbol() -> None:
    ingest, source, _, publisher, sub = native_world()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS)), source)
    sub.get_nowait()
    publisher.resubscribed("ETHUSDT", NOW + 11)
    assert sub.pending == 0
    publisher.resubscribed("BTCUSDT", NOW + 20)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.RESUBSCRIBED
    assert (gap.connection, gap.generation, gap.at_mono_ns) == ("fstream/public", 1, NOW + 20)
    assert gap.origin is None


def test_native_decoder_fault_before_first_data_waits_for_a_real_series() -> None:
    ingest, source, _, _, sub = native_world()
    broken = frame("not JSON")
    ingest.handle(broken, source)
    assert sub.pending == 0  # No invented symbol from the broken frame.
    ingest.handle(frame(book_ticker_text("BTCUSDT", 2, EVENT_MS), 2), source)
    gap = sub.get_nowait().gap
    assert gap is not None
    assert gap.reason is NativeGapReason.DECODE_DROP
    assert gap.origin is not None
    assert gap.origin.frame is broken
    assert sub.get_nowait().native is not None
    assert sub.incomplete_keys() == {gap.key}


def test_native_first_snapshot_failure_remains_a_gap_on_recovery_and_second_real_series() -> None:
    snapshot = ClockOffsetEstimator(make_world().clock).snapshot()
    reads = 0

    def fail_once() -> ClockOffsetSnapshot:
        nonlocal reads
        reads += 1
        if reads == 1:
            raise RuntimeError("first snapshot read failed")
        return snapshot

    ingest, source, world, _, sub = native_world(fail_once)
    failed = frame(book_ticker_text("BTCUSDT", 1, EVENT_MS))
    ingest.handle(failed, source)
    assert source.counters.sink_errors == 1
    assert sub.pending == 0
    assert world.store.snapshot("BTCUSDT").top.update_id == 1
    recovered = frame(book_ticker_text("BTCUSDT", 2, EVENT_MS), 2)
    ingest.handle(recovered, source)
    first_gap = sub.get_nowait().gap
    assert first_gap is not None
    assert first_gap.reason is NativeGapReason.SINK_FAILURE
    assert first_gap.key.kind is NativeDataKind.BOOK_TOP
    assert first_gap.at_mono_ns == failed.received_mono_ns
    assert first_gap.origin is not None
    assert first_gap.origin.frame is failed
    assert first_gap.origin.receipt == Receipt.from_frame(failed)
    assert first_gap.origin.clock is None
    assert (first_gap.connection, first_gap.generation) == (source.name, source.generation)
    first_data = sub.get_nowait().native
    assert first_data is not None
    assert first_data.origin.frame is recovered
    assert first_data.origin.clock is snapshot
    assert sub.incomplete_keys() == {first_gap.key}
    # Discovering one series cannot consume a source-wide fault that also affected an as-yet
    # unidentified BAR series. Both GAPs retain the same actual failed source coordinate.
    bar = frame(kline_text("BTCUSDT", EVENT_MS, closed=True), 3)
    ingest.handle(bar, source)
    second_gap = sub.get_nowait().gap
    assert second_gap is not None
    assert second_gap.reason is NativeGapReason.SINK_FAILURE
    assert second_gap.key.kind is NativeDataKind.BAR
    assert second_gap.origin is first_gap.origin
    assert second_gap.at_mono_ns == failed.received_mono_ns
    assert sub.get_nowait().native is not None
    assert sub.incomplete_keys() == {first_gap.key, second_gap.key}
    # Continued RAW delivery does not create another loss or silently clear either fault.
    ingest.handle(frame(book_ticker_text("BTCUSDT", 4, EVENT_MS), 4), source)
    assert sub.get_nowait().native is not None
    assert sub.pending == 0
    assert sub.incomplete_keys() == {first_gap.key, second_gap.key}
    assert source.counters.sink_errors == 1
