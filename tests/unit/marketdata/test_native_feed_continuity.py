"""Same broker/feed, real loss keys and GAP-before-DATA under every explicit queue policy."""

import asyncio
from dataclasses import replace

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.market_support import book_top, make_record
from trader.marketdata.events import (
    EventBroker,
    MarketEvent,
    MarketEventKind,
    NativeData,
    NativeDataKey,
    NativeDataKind,
    NativeFrameOrigin,
    NativeGap,
    NativeGapReason,
)
from trader.marketdata.feeds import FeedClosedError, FeedEmptyError, FeedPolicy, PublishOutcome
from trader.marketdata.state import Receipt
from trader_domain.market_models import StreamHost, SymbolSnapshot
from trader_domain.stream_seam import StreamFrame


def raw(symbol: str = "BTCUSDT", number: int = 1) -> MarketEvent:
    frame = StreamFrame("{}", number, 1_700_000_000_000_000_000 + number, number, 2)
    row = NativeData(
        key=NativeDataKey(NativeDataKind.BOOK_TOP, symbol),
        stream=f"{symbol.lower()}@bookTicker",
        value=book_top(symbol=symbol, update_id=number),
        origin=NativeFrameOrigin(
            frame=frame,
            receipt=Receipt.from_frame(frame),
            connection="fstream/public",
            generation=1,
            host=StreamHost.FSTREAM,
            clock=None,
        ),
    )
    return MarketEvent(
        kind=MarketEventKind.RAW_TICK, as_of_mono_ns=number, symbol=symbol, native=row
    )


def gap(event: MarketEvent, at: int = 10) -> MarketEvent:
    assert event.native is not None
    value = NativeGap(
        key=event.native.key,
        reason=NativeGapReason.SOURCE_LOST,
        at_mono_ns=at,
        connection="fstream/public",
        generation=1,
    )
    return MarketEvent(kind=MarketEventKind.GAP, as_of_mono_ns=at, symbol=event.symbol, gap=value)


@pytest.mark.parametrize("policy", list(FeedPolicy))
def test_native_full_queue_reports_actual_policy_loss_before_any_data(policy: FeedPolicy) -> None:
    broker = EventBroker()
    sub = broker.subscribe((MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, policy)
    first, second = raw(number=1), raw(number=2)
    broker.publish(first)
    broker.publish(second)
    notice = sub.get_nowait()
    assert notice.gap is not None
    assert notice.gap.reason is NativeGapReason.SUBSCRIBER_LOSS
    expected_outcome = {
        FeedPolicy.CONFLATE_BY_KEY: PublishOutcome.CONFLATED,
        FeedPolicy.DROP_OLDEST_COUNTED: PublishOutcome.DROPPED_OLDEST,
        FeedPolicy.NEVER_DROP_MARK_INCOMPLETE: PublishOutcome.REJECTED_INCOMPLETE,
    }[policy]
    assert notice.gap.outcome is expected_outcome
    expected = first if policy is FeedPolicy.NEVER_DROP_MARK_INCOMPLETE else second
    assert sub.get_nowait() is expected
    assert sub.incomplete_keys() == {notice.gap.key}
    assert sub.counters.published == 2
    assert sub.counters.delivered == 1
    assert sub.counters.lost == 1
    assert sub.pending == 0


def test_native_drop_oldest_tracks_lost_key_not_incoming_symbol_and_other_reader_is_intact() -> (
    None
):
    broker = EventBroker()
    slow = broker.subscribe(
        (MarketEventKind.RAW_TICK,), ("BTCUSDT", "ETHUSDT"), 1, FeedPolicy.DROP_OLDEST_COUNTED
    )
    fast = broker.subscribe(
        (MarketEventKind.RAW_TICK,),
        ("BTCUSDT", "ETHUSDT"),
        2,
        FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
    )
    btc, eth = raw("BTCUSDT"), raw("ETHUSDT", 2)
    broker.publish(btc)
    broker.publish(eth)
    lost = slow.get_nowait().gap
    assert lost is not None
    assert lost.key == NativeDataKey(NativeDataKind.BOOK_TOP, "BTCUSDT")
    assert slow.get_nowait() is eth
    assert fast.get_nowait() is btc
    assert fast.get_nowait() is eth
    assert not fast.incomplete_keys()


def test_native_mixed_ordinary_event_can_evict_raw_and_loss_does_not_blame_the_ordinary_event() -> (
    None
):
    broker = EventBroker()
    sub = broker.subscribe(
        (MarketEventKind.RAW_TICK, MarketEventKind.TOP),
        ("BTCUSDT", "ETHUSDT"),
        1,
        FeedPolicy.DROP_OLDEST_COUNTED,
    )
    broker.publish(raw())
    ordinary = MarketEvent(
        kind=MarketEventKind.TOP,
        as_of_mono_ns=5,
        symbol="ETHUSDT",
        snapshot=SymbolSnapshot(record=make_record(symbol="ETHUSDT", pair="ETHUSDT")),
    )
    broker.publish(ordinary)
    lost = sub.get_nowait().gap
    assert lost is not None
    assert lost.key.symbol == "BTCUSDT"
    assert sub.get_nowait() is ordinary
    assert sub.clear_incomplete(lost.key)
    # Evicting an ordinary coalesced event does not invent a RAW loss for the incoming DATA.
    broker.publish(ordinary)
    next_raw = raw(number=6)
    broker.publish(next_raw)
    assert sub.get_nowait() is next_raw
    assert not sub.incomplete_keys()


def test_native_pending_source_gap_bypasses_full_fifo_without_discarding_or_restamping_data() -> (
    None
):
    broker = EventBroker()
    sub = broker.subscribe(
        (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
    )
    event = raw()
    broker.publish(event)
    broker.publish(gap(event, 50))
    assert sub.pending == 2  # One finite control key plus one original DATA queue slot.
    notice = sub.get_nowait().gap
    assert notice is not None
    assert notice.at_mono_ns == 50
    assert notice.origin is None  # No fabricated exchange E or receipt for lifecycle loss.
    assert sub.get_nowait() is event
    assert sub.counters.lost == 0
    assert sub.incomplete_keys() == {notice.key}


def test_native_repeated_fault_metadata_is_bounded_by_actual_finite_series_keys() -> None:
    broker = EventBroker()
    sub = broker.subscribe(
        (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
    )
    event = raw()
    for at in range(1, 101):
        broker.publish(gap(event, at))
    assert sub.pending == 1
    assert len(sub.incomplete_keys()) == 1
    assert sub.get_nowait().as_of_mono_ns == 100
    assert sub.pending == 0
    assert len(sub.incomplete_keys()) == 1


def test_native_gap_kind_filter_does_not_invalidate_an_unsubscribed_bar_series() -> None:
    broker = EventBroker()
    ticks = broker.subscribe(
        (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
    )
    event = gap(raw())
    assert event.gap is not None
    bar_gap = replace(event.gap, key=NativeDataKey(NativeDataKind.BAR, "BTCUSDT"))
    broker.publish(replace(event, gap=bar_gap))
    assert ticks.pending == 0
    assert not ticks.incomplete_keys()
    broker.publish(event)
    assert ticks.get_nowait().gap is not None


@pytest.mark.parametrize(
    "kind", [MarketEventKind.RAW_TICK, MarketEventKind.RAW_BAR, MarketEventKind.GAP]
)
def test_native_subscriptions_require_explicit_finite_symbols(kind: MarketEventKind) -> None:
    with pytest.raises(ValueError, match="finite"):
        EventBroker().subscribe((kind,), None, 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE)


@pytest.mark.parametrize(
    "kind", [MarketEventKind.RAW_TICK, MarketEventKind.RAW_BAR, MarketEventKind.GAP]
)
def test_native_event_payload_requirement_is_exhaustive_for_the_three_added_kinds(
    kind: MarketEventKind,
) -> None:
    with pytest.raises(ValueError, match="payload"):
        MarketEvent(kind=kind, as_of_mono_ns=1, symbol="BTCUSDT")


def test_native_wrong_kind_or_symbol_is_rejected_by_the_original_event_boundary() -> None:
    event = raw()
    with pytest.raises(ValueError, match="kind and symbol"):
        replace(event, kind=MarketEventKind.RAW_BAR)
    with pytest.raises(ValueError, match="kind and symbol"):
        replace(event, symbol="ETHUSDT")


def test_native_close_preserves_pending_gap_then_data_and_refuses_new_controls() -> None:
    broker = EventBroker()
    sub = broker.subscribe(
        (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
    )
    event = raw()
    broker.publish(event)
    broker.publish(gap(event))
    sub.close()
    assert sub.deliver(gap(event, 20)) is PublishOutcome.CLOSED
    assert sub.get_nowait().gap is not None
    assert sub.get_nowait() is event
    assert broker.subscriptions == 0

    async def check() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with pytest.raises(FeedClosedError):
                await sub.get()

    asyncio.run(check())


def test_native_cancelled_woken_reader_passes_gap_wakeup_without_losing_data() -> None:
    async def check() -> None:
        broker = EventBroker()
        sub = broker.subscribe(
            (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 1, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
        )
        ready1, ready2 = asyncio.Event(), asyncio.Event()

        async def read(ready: asyncio.Event) -> MarketEvent:
            ready.set()
            return await sub.get()

        first = asyncio.create_task(read(ready1))
        second = asyncio.create_task(read(ready2))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await ready1.wait()
                await ready2.wait()
                event = raw()
                broker.publish(gap(event))
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first
                assert (await second).gap is not None
                # GAP waking/cancellation did not consume or require a DATA slot.
                broker.publish(event)
                assert await sub.get() is event
                with pytest.raises(FeedEmptyError):
                    sub.get_nowait()
        finally:
            sub.close()
            for task in (first, second):
                if not task.done():
                    task.cancel()
            await asyncio.gather(first, second, return_exceptions=True)

    asyncio.run(check())
