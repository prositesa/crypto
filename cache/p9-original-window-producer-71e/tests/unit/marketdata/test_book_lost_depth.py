"""A depth event that never reaches its book (hardening finding H2-1).

A diff depth frame that the decoder refuses is counted and dropped. Before the fix its book was
never told: a SYNCED book stayed SYNCED on the id before the lost event, the store view agreed and
the verdict said FRESH until the next depth event of that stream arrived (46 s on a healthy quiet
stream, LIVE 2026-10-10), and a book whose every frame was refused (a wire change, a third field in
every level) stayed SEEDED on its first snapshot for as long as the frames kept coming. Two guards
close it: the ingest path names the stream of the refused frame (DEPTH_LOST), and a real-time
``bookTicker`` row whose update id the book does not reach while the connection keeps delivering
withdraws it after ``data.verify_grace_ms`` (TICKER_AHEAD). The ids and prices are SYNTHETIC; the
2 s grace has the margin of the captures (a depth batch follows its ticker by at most 501 ms).
"""

from decimal import Decimal
from typing import Final

from tests.unit.marketdata.bookkit import (
    BTC,
    ETH,
    PUBLIC,
    S,
    SyncWorld,
    depth_stream_of,
    ok,
    single_world,
    snapshot,
)
from trader.marketdata.book_sync import QUIET_SEED_NS, SyncReason
from trader_domain.market_quality import DataState, evaluate_book
from trader_domain.order_book import BookState

CANARY: Final = "!bookTicker"
BETTER_BID: Final = (Decimal("100.5"), Decimal(3))
"""The best bid the exchange shows after the lost event (the book still has 100 x 1)."""


def state_of(world: SyncWorld, symbol: str = BTC) -> BookState:
    facts = world.sync.facts(symbol, world.now)
    assert facts is not None
    return facts.state


def verdict_of(world: SyncWorld, symbol: str = BTC) -> DataState:
    facts = world.sync.facts(symbol, world.now)
    assert facts is not None
    return evaluate_book(facts, world.settings.book_policy(), world.now).state


def synced_at_110() -> SyncWorld:
    """BTCUSDT SYNCED: snapshot 100 joined by the event 90..105, then the event 106..110."""
    world = single_world()
    world.build(BTC)
    world.feed(BTC, 106, 110, 105)
    assert state_of(world) is BookState.SYNCED
    return world


def canary_beats(world: SyncWorld, seconds: float, step_s: float = 0.5) -> None:
    """The connection keeps delivering (rows of the all-symbol stream), the time goes on."""
    for _ in range(round(seconds / step_s)):
        world.advance(step_s)
        world.tick(ETH, 1, stream=CANARY)
        world.poll()


def test_a_refused_depth_frame_withdraws_the_synced_book_at_once() -> None:
    """Reproduction R1: a ticker u=120 shows the new best bid; the depth frame u=121 is refused."""
    world = synced_at_110()
    world.tick(BTC, 120, bid=BETTER_BID)
    world.sync.on_malformed(depth_stream_of(BTC), world.receipt(), world.source())
    assert state_of(world) is BookState.DESYNC
    assert verdict_of(world) is not DataState.FRESH
    assert world.sync.counters.desyncs == {SyncReason.DEPTH_LOST.value: 1}
    assert world.sync.counters.depth_frames_lost == 1


def test_a_refused_frame_of_another_stream_or_connection_changes_no_book() -> None:
    world = synced_at_110()
    world.sync.on_malformed("btcusdt@bookTicker", world.receipt(), world.source())
    world.sync.on_malformed(depth_stream_of(ETH), world.receipt(), world.source())  # no book
    world.sync.on_malformed(depth_stream_of(BTC), world.receipt(), world.source(generation=2))
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.desyncs == {}
    assert world.sync.counters.depth_frames_lost == 0


def test_a_ticker_the_book_never_reaches_withdraws_it_after_the_grace() -> None:
    """Reproduction R1 when nothing names the lost frame: the ticker guard."""
    world = synced_at_110()
    world.tick(BTC, 120, bid=BETTER_BID)
    canary_beats(world, 2.0)  # the grace is 2 s: not yet more
    assert state_of(world) is BookState.SYNCED
    canary_beats(world, 0.5)
    assert state_of(world) is BookState.DESYNC
    assert verdict_of(world) is not DataState.FRESH
    assert world.sync.counters.desyncs == {SyncReason.TICKER_AHEAD.value: 1}


def test_a_ticker_the_book_reaches_in_time_changes_nothing() -> None:
    world = synced_at_110()
    world.tick(BTC, 120, bid=BETTER_BID)
    canary_beats(world, 0.5)
    world.feed(BTC, 111, 121, 110, bids=[BETTER_BID])  # the batch that holds update 120
    canary_beats(world, 60)
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.desyncs == {}


def test_the_oldest_ticker_ahead_is_the_one_that_counts() -> None:
    """A ticker the book reached clears only itself: a later one still ahead is still timed."""
    world = synced_at_110()
    world.tick(BTC, 115)
    world.advance(0.5)
    world.tick(BTC, 130)
    world.feed(BTC, 111, 116, 110)  # reaches 115, not 130
    canary_beats(world, 1.5)
    assert state_of(world) is BookState.SYNCED  # 130 is 1.5 s old
    canary_beats(world, 1.0)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {SyncReason.TICKER_AHEAD.value: 1}


def test_the_grace_is_counted_in_frames_the_connection_delivered_not_in_clock_time() -> None:
    """A connection that delivers nothing is the watchdog's business (it is cut in seconds); a loop
    that stalled must not turn a ticker that is still being followed into a withdrawn book."""
    world = synced_at_110()
    world.tick(BTC, 120)
    world.advance(30)
    world.poll()
    assert state_of(world) is BookState.SYNCED
    world.tick(ETH, 1, stream=CANARY)  # the connection delivers again, 30 s after the ticker
    world.poll()
    assert state_of(world) is BookState.DESYNC


def test_a_throttled_row_is_never_ahead_of_a_book() -> None:
    world = synced_at_110()
    world.tick(BTC, 500, stream=CANARY)  # the all-symbol stream proves nothing about order
    canary_beats(world, 10)
    assert state_of(world) is BookState.SYNCED


def test_a_seeded_book_whose_every_frame_is_refused_does_not_stay_seeded() -> None:
    """Reproduction R1b: every depth frame of the stream is refused (a wire change). Before the fix
    the book stayed SEEDED on its first snapshot and FRESH for the whole 180 s. Now each refused
    frame withdraws it: a book is FRESH only in the step in which a snapshot has just loaded (a
    snapshot is the truth of its moment), and once the resync allowance is spent it stays out."""
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(QUIET_SEED_NS / S)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert state_of(world) is BookState.SEEDED
    fresh_steps, loads, late_fresh = 0, 1, 0
    for step in range(1800):  # 180 s, a refused frame every 100 ms
        world.advance(0.1)
        world.sync.on_malformed(depth_stream_of(BTC), world.receipt(), world.source())
        assert state_of(world) is not BookState.SEEDED
        for item in world.poll():
            world.sync.snapshot_arrived(item, ok(snapshot(100)))
            loads += 1
        if verdict_of(world) is DataState.FRESH:
            fresh_steps += 1
            late_fresh += step >= 1200
    assert fresh_steps <= loads
    assert late_fresh == 0  # the allowance of rebuilds is spent: the book stays withdrawn
    assert world.sync.counters.desyncs[SyncReason.DEPTH_LOST.value] == loads
