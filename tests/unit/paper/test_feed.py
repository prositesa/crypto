"""Original broker/decoder/RAW producer -> PAPER trade DATA projection only.

No immutable full L2/mark-at-RAW receipt exists in this scope, so these controls
issue no native PAPER match, quality/backfill ACK, financial Source or permission.
The fixture uses the same broker and original bounded subscription; it creates
no second hub, provider request, Store or transport. Live matching DATA uses
original normal_quantity (nq); full q remains audit DATA and no archive policy
is inferred.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.hubkit import book_ticker_text, kline_text, mark_single_text
from tests.unit.marketdata.support import World, make_world
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.paper.feed import (
    PaperTradeObservation,
    PaperTradeReader,
    PaperTradeUnavailable,
)
from trader.marketdata.events import (
    EventBroker,
    EventSubscription,
    MarketEventKind,
    NativeDataKey,
    NativeDataKind,
    NativeGapReason,
)
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters
from trader.marketdata.native_events import NativeEventPublisher
from trader.marketdata.state import Receipt
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    OffsetSample,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.market_models import StreamHost
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import StreamFrame
from trader_domain.trade_display import AggregateTrade
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
SERIES = NativeDataKey(NativeDataKind.AGGREGATE_TRADE, "BTCUSDT")


def paper_scope() -> VenueScope:
    return VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


@dataclass(frozen=True)
class NativeRig:
    world: World
    broker: EventBroker
    subscription: EventSubscription
    estimator: ClockOffsetEstimator
    publisher: NativeEventPublisher
    ingest: FrameIngest
    source: IngestSource
    reader: PaperTradeReader
    deadline_ns: int

    def trade(
        self,
        aggregate_id: int = 40,
        *,
        sequence: int = 1,
        buyer_maker: bool = True,
        symbol: str = "BTCUSDT",
        receipt_delta_ns: int = 0,
        normal_quantity: str | None = "0.125",
        full_quantity: str = "2.500",
    ) -> StreamFrame:
        event_ms = self.world.clock.now_utc_ns() // NS_PER_MS
        data = {
            "e": "aggTrade",
            "s": symbol,
            "E": event_ms,
            "T": event_ms - 7,
            "a": aggregate_id,
            "p": "82784.35",
            "q": full_quantity,
            "f": 10,
            "l": 13,
            "m": buyer_maker,
        }
        if normal_quantity is not None:
            data["nq"] = normal_quantity
        text = json.dumps({"stream": f"{symbol.lower()}@aggTrade", "data": data})
        frame = StreamFrame(
            text,
            self.world.clock.monotonic_ns() + receipt_delta_ns,
            self.world.clock.now_utc_ns() + receipt_delta_ns,
            sequence,
            len(text.encode("utf-8")),
        )
        self.ingest.handle(frame, self.source)
        return frame

    async def read(self) -> PaperTradeObservation:
        result = await self.reader.read(deadline_ns=self.deadline_ns)
        assert result is not None
        return result


@contextmanager
def native_rig(
    *,
    host: StreamHost | None = StreamHost.FSTREAM,
    clock_present: bool = True,
    max_age_ns: int = 1_000_000_000,
    maxlen: int = 32,
    policy: FeedPolicy = FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
) -> Iterator[NativeRig]:
    world = make_world()
    broker = EventBroker()
    subscription = broker.subscribe(
        (MarketEventKind.RAW_TICK, MarketEventKind.RAW_BAR), ("BTCUSDT",), maxlen, policy
    )
    estimator = ClockOffsetEstimator(
        world.clock, ClockOffsetPolicy(max_sample_age_s=1, resync_interval_s=1)
    )
    estimator.record(
        OffsetSample(
            0,
            0,
            0,
            world.clock.now_utc_ns(),
            world.clock.monotonic_ns(),
            world.clock.now_utc_ns() // NS_PER_MS,
        )
    )
    # This is the original immutable exporter, not a reader-time estimate.
    publisher = NativeEventPublisher(broker, estimator.snapshot if clock_present else lambda: None)
    ingest = FrameIngest(BinanceStreamDecoder(), world.store)
    ingest.set_native_sink(publisher)
    source = IngestSource(
        "fstream/public", 1, "btcusdt@aggTrade", frozenset(), LinkCounters(), host=host
    )
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    reader = PaperTradeReader(
        subscription,
        scope,
        (BTC,),
        world.clock,
        expected_host=StreamHost.FSTREAM,
        max_age_ns=max_age_ns,
    )
    try:
        yield NativeRig(
            world,
            broker,
            subscription,
            estimator,
            publisher,
            ingest,
            source,
            reader,
            world.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        )
    finally:
        reader.close()


@pytest.mark.parametrize(("buyer_maker", "side"), [(True, Side.SELL), (False, Side.BUY)])
def test_original_decoder_preserves_aggregate_id_trade_t_live_nq_and_aggressor(
    buyer_maker: bool,
    side: Side,
) -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(buyer_maker=buyer_maker, normal_quantity="0.125")
            original_snapshot = rig.estimator.snapshot()
            # Later estimator/reader changes cannot replace the receipt's original snapshot.
            rig.estimator.invalidate()
            rig.world.clock.advance_ns(10)
            result = await rig.read()
            assert result.unavailable == ()
            assert result.key == BTC
            assert result.data is not None
            assert result.gap is None
            assert result.blocked_series == frozenset()
            assert result.data.origin.frame is received
            assert result.data.origin.receipt == Receipt.from_frame(received)
            assert result.data.origin.clock == original_snapshot
            assert result.data.origin.connection == "fstream/public"
            assert result.data.origin.generation == 1
            assert result.data.origin.host is StreamHost.FSTREAM
            assert isinstance(result.data.value, AggregateTrade)
            assert result.data.value.event_ms == received.received_utc_ns // NS_PER_MS
            assert result.data.value.trade_ms == received.received_utc_ns // NS_PER_MS - 7
            assert result.data.value.quantity == Decimal("2.500")
            assert result.data.value.normal_quantity == Decimal("0.125")
            assert result.trade is not None
            assert result.trade.sequence == 40  # Aggregate identity, not frame sequence1.
            assert (
                result.trade.event_utc_ns == (received.received_utc_ns // 1_000_000 - 7) * 1_000_000
            )
            assert result.trade.price == Decimal("82784.35")
            assert result.trade.quantity == Decimal("0.125")  # Live normal nq, never full q.
            assert result.trade.aggressor is side
            assert result.trade.source_event_ref == "aggTrade:USD_M:BTCUSDT:40"
            assert result.clock_projection is not None
            assert result.clock_projection.host_utc_ns == received.received_utc_ns
            assert result.clock_projection.monotonic_ns == received.received_mono_ns
            assert result.clock_projection.estimate.usable_for_signing
            assert rig.source.counters.aggregate_trades == 1
            assert rig.subscription.counters.delivered == 1

    asyncio.run(check())


@pytest.mark.parametrize("host", [None, StreamHost.DSTREAM])
def test_original_unknown_or_wrong_host_preserves_data_but_never_projects_trade(
    host: StreamHost | None,
) -> None:
    async def check() -> None:
        with native_rig(host=host) as rig:
            received = rig.trade()
            result = await rig.read()
            assert result.data is not None
            assert result.data.origin.frame is received
            assert result.data.origin.host is host
            assert result.trade is None
            assert result.unavailable == (PaperTradeUnavailable.HOST,)
            assert result.clock_projection is not None

    asyncio.run(check())


@pytest.mark.parametrize("kind", ["missing", "invalidated", "expired"])
def test_missing_invalidated_and_stale_original_clock_stay_unavailable(kind: str) -> None:
    async def check() -> None:
        with native_rig(clock_present=kind != "missing") as rig:
            if kind == "invalidated":
                rig.estimator.invalidate()
            elif kind == "expired":
                rig.world.clock.advance_ns(2_000_000_000)
            rig.trade()
            result = await rig.read()
            assert result.trade is None
            assert result.unavailable == (PaperTradeUnavailable.CLOCK,)
            assert result.data is not None
            if kind == "missing":
                assert result.data.origin.clock is None
                assert result.clock_projection is None
            else:
                assert result.data.origin.clock is not None
                assert result.clock_projection is not None
                assert not result.clock_projection.estimate.usable_for_signing

    asyncio.run(check())


@pytest.mark.parametrize(("age_ns", "usable"), [(1_000_000_000, True), (1_000_000_001, False)])
def test_receipt_age_uses_original_mono_at_the_explicit_bound(age_ns: int, usable: bool) -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade()
            rig.world.clock.advance_ns(age_ns)
            result = await rig.read()
            assert result.data is not None
            assert result.data.origin.receipt == Receipt.from_frame(received)
            assert result.clock_projection is not None
            # The captured clock was usable at receipt even after time advanced.
            assert result.clock_projection.estimate.usable_for_signing
            if usable:
                assert result.trade is not None
                assert result.unavailable == ()
            else:
                assert result.trade is None
                assert result.unavailable == (PaperTradeUnavailable.RECEIPT_AGE,)

    asyncio.run(check())


def test_future_original_receipt_is_not_replaced_with_reader_time() -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(receipt_delta_ns=1)
            result = await rig.read()
            assert result.data is not None
            assert result.data.origin.receipt.mono_ns == received.received_mono_ns
            assert result.trade is None
            assert result.unavailable == (PaperTradeUnavailable.RECEIPT_AGE,)

    asyncio.run(check())


@pytest.mark.parametrize(
    ("aggregate_id", "frame_sequence", "reason"),
    [
        (44, 2, NativeGapReason.AGGREGATE_ID),
        (41, 3, NativeGapReason.FRAME_SEQUENCE),
    ],
)
def test_actual_producer_gap_precedes_data_and_remains_sticky_after_good_frames(
    aggregate_id: int,
    frame_sequence: int,
    reason: NativeGapReason,
) -> None:
    async def check() -> None:
        with native_rig() as rig:
            rig.trade()
            assert (await rig.read()).trade is not None
            received = rig.trade(aggregate_id, sequence=frame_sequence)
            gap = await rig.read()
            assert gap.gap is not None
            assert gap.gap.reason is reason
            assert gap.trade is None
            assert gap.data is None
            assert gap.blocked_series == frozenset({SERIES})
            assert gap.unavailable == (PaperTradeUnavailable.CONTINUITY,)
            blocked = await rig.read()
            assert blocked.data is not None
            assert blocked.data.origin.frame is received
            assert blocked.trade is None
            assert blocked.blocked_series == frozenset({SERIES})
            assert blocked.unavailable == (PaperTradeUnavailable.CONTINUITY,)
            rig.trade(aggregate_id + 1, sequence=frame_sequence + 1)
            later = await rig.read()
            assert later.gap is None
            assert later.trade is None
            assert later.unavailable == (PaperTradeUnavailable.CONTINUITY,)
            assert rig.subscription.incomplete_keys() == frozenset({SERIES})

    asyncio.run(check())


@pytest.mark.parametrize("policy", list(FeedPolicy))
def test_original_bounded_subscriber_loss_blocks_retained_data_under_each_policy(
    policy: FeedPolicy,
) -> None:
    async def check() -> None:
        with native_rig(maxlen=1, policy=policy) as rig:
            first, second = rig.trade(), rig.trade(41, sequence=2)
            gap = await rig.read()
            assert gap.gap is not None
            assert gap.gap.reason is NativeGapReason.SUBSCRIBER_LOSS
            assert gap.trade is None
            result = await rig.read()
            assert result.data is not None
            expected = first if policy is FeedPolicy.NEVER_DROP_MARK_INCOMPLETE else second
            assert result.data.origin.frame is expected
            assert result.trade is None
            assert result.unavailable == (PaperTradeUnavailable.CONTINUITY,)
            assert rig.subscription.counters.lost == 1
            assert rig.subscription.pending == 0
            assert rig.subscription.incomplete_keys() == frozenset({SERIES})

    asyncio.run(check())


def test_source_loss_has_no_invented_receipt_and_never_implicitly_clears() -> None:
    async def check() -> None:
        with native_rig() as rig:
            rig.trade()
            await rig.read()
            rig.publisher.lost(rig.source.name, 1, rig.world.clock.monotonic_ns())
            result = await rig.read()
            assert result.gap is not None
            assert result.gap.reason is NativeGapReason.SOURCE_LOST
            assert result.gap.origin is None
            assert result.clock_projection is None
            assert result.trade is None
            rig.trade(41, sequence=2)
            assert (await rig.read()).trade is None
            assert rig.subscription.incomplete_keys() == frozenset({SERIES})

    asyncio.run(check())


def test_other_original_raw_kind_is_not_a_trade_projection() -> None:
    async def check() -> None:
        with native_rig() as rig:
            text = book_ticker_text("BTCUSDT", 7, rig.world.clock.now_utc_ns() // NS_PER_MS)
            frame = StreamFrame(
                text,
                rig.world.clock.monotonic_ns(),
                rig.world.clock.now_utc_ns(),
                1,
                len(text.encode("utf-8")),
            )
            rig.ingest.handle(frame, rig.source)
            assert await rig.reader.read(deadline_ns=rig.deadline_ns) is None
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())


@asynccontextmanager
async def waiting_read(rig: NativeRig) -> AsyncIterator[asyncio.Task[PaperTradeObservation | None]]:
    ready = asyncio.Event()

    async def wait() -> PaperTradeObservation | None:
        ready.set()
        return await rig.reader.read(deadline_ns=rig.deadline_ns)

    task = asyncio.create_task(wait())
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await ready.wait()
            assert not task.done()
            yield task
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


def test_expired_absolute_deadline_does_not_dequeue_an_already_waiting_record() -> None:
    async def check() -> None:
        with native_rig() as rig:
            rig.trade()
            with pytest.raises(TimeoutError, match="deadline expired"):
                await rig.reader.read(deadline_ns=rig.world.clock.monotonic_ns())
            assert rig.subscription.pending == 1
            assert (await rig.read()).trade is not None

    asyncio.run(check())


def test_original_absolute_deadline_loss_is_sticky_before_later_data_and_local_to_reader() -> None:
    async def check() -> None:
        with native_rig() as rig:
            sibling = rig.broker.subscribe(
                (MarketEventKind.RAW_TICK,),
                ("BTCUSDT",),
                2,
                FeedPolicy.NEVER_DROP_MARK_INCOMPLETE,
            )
            try:
                async with waiting_read(rig) as task:
                    rig.world.clock.advance_ns(rig.deadline_ns - rig.world.clock.monotonic_ns())
                    received = rig.trade()
                    with pytest.raises(TimeoutError, match="deadline expired"):
                        await task
                assert rig.subscription.incomplete_keys() == frozenset({SERIES})
                assert rig.subscription.pending == 1
                intact = sibling.get_nowait()
                assert intact.native is not None
                assert intact.native.origin.frame is received
                assert not sibling.incomplete_keys()
                assert sibling.pending == 0
                # A new external read operation gets a new explicit caller deadline;
                # the expired operation's immutable deadline above was never renewed.
                later_deadline_ns = (
                    rig.world.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                )
                rig.estimator.record(
                    OffsetSample(
                        0,
                        0,
                        0,
                        rig.world.clock.now_utc_ns(),
                        rig.world.clock.monotonic_ns(),
                        rig.world.clock.now_utc_ns() // NS_PER_MS,
                    )
                )
                following = rig.trade(41, sequence=2)
                loss = await rig.reader.read(deadline_ns=later_deadline_ns)
                assert loss is not None
                assert loss.gap is not None
                assert loss.gap.reason is NativeGapReason.SUBSCRIBER_LOSS
                assert loss.gap.origin is not None
                assert loss.gap.origin.frame is received
                assert loss.gap.origin.receipt == Receipt.from_frame(received)
                assert loss.gap.at_mono_ns == rig.deadline_ns
                assert loss.gap.connection == "fstream/public"
                assert loss.gap.generation == 1
                assert loss.trade is None
                blocked = await rig.reader.read(deadline_ns=later_deadline_ns)
                assert blocked is not None
                assert blocked.data is not None
                assert blocked.data.origin.frame is following
                assert blocked.trade is None
                assert blocked.unavailable == (PaperTradeUnavailable.CONTINUITY,)
                assert blocked.blocked_series == frozenset({SERIES})
            finally:
                sibling.close()

    asyncio.run(check())


def test_cancelled_read_keeps_subscription_and_next_original_record_available() -> None:
    async def check() -> None:
        with native_rig() as rig:
            async with waiting_read(rig) as task:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert not rig.subscription.closed
            assert rig.broker.subscriptions == 1
            received = rig.trade()
            result = await rig.read()
            assert result.data is not None
            assert result.data.origin.frame is received
            assert result.trade is not None

    asyncio.run(check())


def test_close_wakes_pending_reader_and_retires_only_its_original_subscription() -> None:
    async def check() -> None:
        with native_rig() as rig:
            sibling = rig.broker.subscribe(
                (MarketEventKind.RAW_TICK,), ("BTCUSDT",), 2, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
            )
            try:
                async with waiting_read(rig) as task:
                    rig.reader.close()
                    with pytest.raises(FeedClosedError):
                        await task
                assert rig.subscription.closed
                assert rig.broker.subscriptions == 1
                assert not sibling.closed
                received = rig.trade()
                assert sibling.get_nowait().native is not None
                assert received.sequence == 1
                assert rig.subscription.pending == 0
                rig.reader.close()
                assert rig.broker.subscriptions == 1
            finally:
                sibling.close()

    asyncio.run(check())


@pytest.mark.parametrize("bound", [0, -1, True])
def test_reader_requires_real_positive_freshness_bound(bound: int) -> None:
    with native_rig() as rig, pytest.raises(ValueError, match="freshness"):
        PaperTradeReader(
            rig.subscription,
            paper_scope(),
            (BTC,),
            rig.world.clock,
            expected_host=StreamHost.FSTREAM,
            max_age_ns=bound,
        )


@pytest.mark.parametrize("deadline", [-1, True])
def test_reader_refuses_invalid_absolute_deadline(deadline: int) -> None:
    async def check() -> None:
        with native_rig() as rig:
            rig.trade()
            with pytest.raises(ValueError, match="absolute"):
                await rig.reader.read(deadline_ns=deadline)
            assert rig.subscription.pending == 1

    asyncio.run(check())


@pytest.mark.parametrize(
    ("book", "keys", "reason"),
    [
        (RiskBook.SIMULATION, (BTC,), "PAPER scope"),
        (RiskBook.PAPER, (), "PAPER scope"),
        (RiskBook.PAPER, (BTC, BTC), "each PAPER symbol"),
        (
            RiskBook.PAPER,
            (InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),),
            "each PAPER symbol",
        ),
        (RiskBook.PAPER, (InstrumentKey(ContractVenue.USD_M, "ETHUSDT"),), "finite subscription"),
    ],
)
def test_reader_binds_explicit_original_paper_scope_symbols_and_segment(
    book: RiskBook,
    keys: tuple[InstrumentKey, ...],
    reason: str,
) -> None:
    with native_rig() as rig:
        scope = VenueScope(book=book, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
        with pytest.raises(ValueError, match=reason):
            PaperTradeReader(
                rig.subscription,
                scope,
                keys,
                rig.world.clock,
                expected_host=StreamHost.FSTREAM,
                max_age_ns=1_000_000_000,
            )


@pytest.mark.parametrize("kind", [NativeDataKind.BOOK_TOP, NativeDataKind.MARK, NativeDataKind.BAR])
def test_other_original_series_gap_is_not_aggregate_continuity_or_implicit_backfill(
    kind: NativeDataKind,
) -> None:
    async def check() -> None:
        with native_rig() as rig:
            event_ms = rig.world.clock.now_utc_ns() // NS_PER_MS
            text = {
                NativeDataKind.BOOK_TOP: book_ticker_text("BTCUSDT", 7, event_ms),
                NativeDataKind.MARK: mark_single_text(
                    "BTCUSDT", event_ms, stream="btcusdt@markPrice@1s"
                ),
                NativeDataKind.BAR: kline_text("BTCUSDT", event_ms, closed=True),
            }[kind]
            received = StreamFrame(
                text,
                rig.world.clock.monotonic_ns(),
                rig.world.clock.now_utc_ns(),
                1,
                len(text.encode("utf-8")),
            )
            rig.ingest.handle(received, rig.source)
            assert await rig.reader.read(deadline_ns=rig.deadline_ns) is None
            rig.publisher.lost(rig.source.name, 1, rig.world.clock.monotonic_ns())
            assert await rig.reader.read(deadline_ns=rig.deadline_ns) is None
            unrelated = NativeDataKey(kind, "BTCUSDT")
            assert rig.subscription.incomplete_keys() == frozenset({unrelated})
            rig.trade(sequence=2)
            result = await rig.read()
            assert result.trade is not None
            assert result.blocked_series == frozenset()
            assert result.unavailable == ()
            # The consumer did not clear/backfill someone else's actual lost series.
            assert rig.subscription.incomplete_keys() == frozenset({unrelated})

    asyncio.run(check())


def test_other_original_symbol_is_filtered_and_never_projected_into_selected_book() -> None:
    with native_rig() as rig:
        sibling = rig.broker.subscribe(
            (MarketEventKind.RAW_TICK,), ("ETHUSDT",), 2, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE
        )
        try:
            received = rig.trade(symbol="ETHUSDT")
            event = sibling.get_nowait()
            assert event.native is not None
            assert event.native.origin.frame is received
            assert rig.subscription.pending == 0
            assert rig.reader.project(event) is None
        finally:
            sibling.close()


@pytest.mark.parametrize("normal", ["0.125", "0.123456789", "2.500"])
def test_live_normal_volume_is_exact_without_quantization_or_full_q_fallback(normal: str) -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(normal_quantity=normal)
            result = await rig.read()
            assert result.trade is not None
            assert result.trade.quantity == Decimal(normal)
            assert result.data is not None
            assert isinstance(result.data.value, AggregateTrade)
            assert result.data.value.quantity == Decimal("2.500")
            assert result.data.value.normal_quantity == Decimal(normal)
            assert result.data.origin.frame is received
            assert result.unavailable == ()

    asyncio.run(check())


def test_missing_live_nq_is_explicit_unknown_without_using_audited_full_q() -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(normal_quantity=None)
            result = await rig.read()
            assert result.data is not None
            assert isinstance(result.data.value, AggregateTrade)
            assert result.data.value.quantity == Decimal("2.500")
            assert result.data.value.normal_quantity is None
            assert result.data.origin.frame is received
            assert result.trade is None
            assert result.gap is None
            assert result.unavailable == (PaperTradeUnavailable.NORMAL_QUANTITY,)
            assert result.clock_projection is not None
            assert result.clock_projection.estimate.usable_for_signing

    asyncio.run(check())


def test_zero_nq_is_known_rpi_only_data_without_trade_or_fabricated_gap() -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(normal_quantity="0")
            result = await rig.read()
            assert result.data is not None
            assert isinstance(result.data.value, AggregateTrade)
            assert result.data.value.quantity == Decimal("2.500")
            assert result.data.value.normal_quantity == 0
            assert result.data.origin.frame is received
            assert result.trade is None
            assert result.gap is None
            assert result.unavailable == (PaperTradeUnavailable.NO_NORMAL_VOLUME,)
            assert rig.subscription.pending == 0
            assert not rig.subscription.incomplete_keys()
            rig.trade(41, sequence=2, normal_quantity="1.250")
            following = await rig.read()
            assert following.trade is not None
            assert following.trade.sequence == 41
            assert following.trade.quantity == Decimal("1.250")
            assert following.unavailable == ()
            assert not rig.subscription.incomplete_keys()

    asyncio.run(check())


def test_zero_normal_volume_never_clears_an_actual_preexisting_aggregate_gap() -> None:
    async def check() -> None:
        with native_rig() as rig:
            rig.trade(normal_quantity="0.125")
            assert (await rig.read()).trade is not None
            rig.trade(42, sequence=2, normal_quantity="0")
            gap = await rig.read()
            assert gap.gap is not None
            assert gap.gap.reason is NativeGapReason.AGGREGATE_ID
            zero = await rig.read()
            assert zero.trade is None
            assert zero.gap is None
            assert zero.unavailable == (
                PaperTradeUnavailable.CONTINUITY,
                PaperTradeUnavailable.NO_NORMAL_VOLUME,
            )
            assert zero.blocked_series == frozenset({SERIES})
            rig.trade(43, sequence=3, normal_quantity="0.125")
            following = await rig.read()
            assert following.trade is None
            assert following.unavailable == (PaperTradeUnavailable.CONTINUITY,)
            assert rig.subscription.incomplete_keys() == frozenset({SERIES})

    asyncio.run(check())


def test_decoder_admitted_nq_above_full_q_is_input_error_and_sticky_consumer_loss() -> None:
    async def check() -> None:
        with native_rig() as rig:
            received = rig.trade(normal_quantity="2.501")
            assert rig.source.counters.aggregate_trades == 1
            with pytest.raises(ValueError, match="normal quantity"):
                await rig.read()
            assert rig.subscription.incomplete_keys() == frozenset({SERIES})
            rig.trade(41, sequence=2, normal_quantity="0.125")
            gap = await rig.read()
            assert gap.gap is not None
            assert gap.gap.reason is NativeGapReason.SUBSCRIBER_LOSS
            assert gap.gap.origin is not None
            assert gap.gap.origin.frame is received
            assert gap.gap.origin.receipt == Receipt.from_frame(received)
            later = await rig.read()
            assert later.trade is None
            assert later.unavailable == (PaperTradeUnavailable.CONTINUITY,)

    asyncio.run(check())


@pytest.mark.parametrize(
    "normal", [Decimal("-0.001"), Decimal("2.501"), Decimal("NaN"), Decimal("Infinity")]
)
def test_projection_refuses_invalid_normal_volume_on_the_original_numeric_input_port(
    normal: Decimal,
) -> None:
    with native_rig() as rig:
        rig.trade(normal_quantity="0.125")
        original = rig.subscription.get_nowait()
        assert original.native is not None
        assert isinstance(original.native.value, AggregateTrade)
        invalid_raw = replace(original.native.value, normal_quantity=normal)
        invalid_data = replace(original.native, value=invalid_raw)
        invalid = replace(original, native=invalid_data)
        with pytest.raises(ValueError, match="normal quantity"):
            rig.reader.project(invalid)
