"""The Bybit and OKX WebSocket book rules, one by one (multi-venue task MV6).

Each test states one rule of src/trader_domain/ws_book.py with frames built from the documents
(the captured frames are replayed in test_ws_book_replay.py). The plan's mutations: M6-1 "a gap
accepted" dies in the SEQUENCE_GAP tests, M6-2 "u=1 not treated as a reset" in the restart tests
and M6-3 "OKX seqId continuity unchecked" in the prevSeqId tests.
"""

import dataclasses
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.domain.ws_book_support import (
    ASKS,
    BIDS,
    TEST_INST_ID,
    TEST_SYMBOL,
    bybit_delta,
    bybit_snapshot,
    levels,
    okx_push,
    okx_snapshot,
    okx_update,
)
from trader_domain.order_book import BookState, BookView, Level
from trader_domain.ws_book import (
    BYBIT_BOOK_DEPTHS,
    OKX_CHANNEL_DEPTH,
    OKX_INCREMENTAL_CHANNELS,
    BookSyncState,
    BybitBookFrame,
    BybitBookSync,
    BybitFrameKind,
    OkxBookAction,
    OkxBookChannel,
    OkxBookFrame,
    OkxBookSync,
    Resync,
    ResyncReason,
)

if TYPE_CHECKING:
    from collections.abc import Callable

FAULT_MS: Final = 5_000
"""The venue time of a faulty frame: later than every frame before it (those carry 1_000 unless a
test says otherwise), so a sync that took it as the time of a proven frame would show it."""

OTHER_SYMBOL: Final = "OTHERUSDT"
OTHER_INST_ID: Final = "OTHER-USDT-SWAP"
CROSSED_BIDS: Final = levels(("102", "1"))
CROSSED_ASKS: Final = levels(("101.5", "1"))


def synced_bybit(update_id: int = 10, depth: int = 50) -> BybitBookSync:
    sync = BybitBookSync(TEST_SYMBOL, depth)
    assert isinstance(sync.apply(bybit_snapshot(update_id, depth=depth)), BookView)
    return sync


def synced_okx(seq_id: int = 100) -> OkxBookSync:
    sync = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS)
    assert isinstance(sync.apply(okx_snapshot(seq_id)), BookView)
    return sync


def as_view(result: BookView | Resync) -> BookView:
    assert isinstance(result, BookView), result
    return result


def as_resync(result: BookView | Resync) -> Resync:
    assert isinstance(result, Resync), result
    return result


def assert_dropped(
    sync: BybitBookSync | OkxBookSync,
    frame: object,
    reason: ResyncReason,
    state: BookSyncState = BookSyncState.GAP,
    *,
    resubscribe: bool = True,
) -> Resync:
    """Apply ``frame``, which finds an inconsistency: the book is gone, the caller must resubscribe
    (not for a snapshot that is itself not a window) and ``last_confirmed_ms`` still names the
    last frame whose continuity was proven (plan MV6), not this one."""
    confirmed = sync.last_confirmed_ms
    apply: Callable[[Any], BookView | Resync] = sync.apply
    answer = as_resync(apply(frame))
    assert (answer.reason, answer.state, answer.resubscribe) == (reason, state, resubscribe)
    assert sync.state is state
    assert sync.view() is None
    assert sync.last_update_id is None
    assert sync.last_confirmed_ms == confirmed
    assert sync.last_resync is answer
    assert sync.counters.resyncs[reason] == 1
    assert answer.detail.isascii()
    return answer


def assert_waiting(sync: BybitBookSync | OkxBookSync, result: BookView | Resync) -> Resync:
    """The frame was dropped because the sync has no book: no resubscription, nothing changed."""
    answer = as_resync(result)
    assert (answer.reason, answer.state, answer.resubscribe) == (
        ResyncReason.AWAITING_SNAPSHOT,
        sync.state,
        False,
    )
    assert sync.state is not BookSyncState.SYNCED
    assert sync.last_resync is answer
    return answer


# --- Bybit: snapshot and deltas ----------------------------------------------------------------


def test_a_new_bybit_sync_has_no_book_and_waits_for_a_snapshot() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    assert sync.state is BookSyncState.RESET_PENDING
    assert sync.view() is None
    assert sync.last_update_id is None
    assert sync.last_confirmed_ms is None
    assert sync.last_resync is None
    assert (sync.symbol, sync.depth) == (TEST_SYMBOL, 50)
    counters = sync.counters
    assert (counters.snapshots, counters.deltas, counters.heartbeats, counters.resets) == (0,) * 4
    assert dict(counters.resyncs) == dict.fromkeys(ResyncReason, 0)


def test_a_bybit_snapshot_gives_the_shared_book_view() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    view = as_view(sync.apply(bybit_snapshot(10, ts_ms=5_000)))
    assert view.symbol == TEST_SYMBOL
    assert (view.bids, view.asks) == (BIDS, ASKS)
    assert view.last_update_id == 10
    assert view.state is BookState.SYNCED
    assert sync.state is BookSyncState.SYNCED
    assert sync.last_update_id == 10
    assert sync.last_confirmed_ms == 5_000
    assert sync.view() is view
    assert sync.counters.snapshots == 1


def test_bybit_deltas_change_insert_and_delete_levels_with_absolute_quantities() -> None:
    sync = synced_bybit(10)
    bids = levels(("100", "5"), ("99", "0"), ("97", "4"))
    asks = levels(("101", "0"), ("101.5", "7"))
    view = as_view(sync.apply(bybit_delta(11, bids, asks, ts_ms=6_000)))
    assert view.bids == levels(("100", "5"), ("98", "3"), ("97", "4"))
    assert view.asks == levels(("101.5", "7"), ("102", "2"), ("103", "3"))
    assert view.last_update_id == 11
    assert sync.last_confirmed_ms == 6_000
    assert sync.counters.deltas == 1
    assert as_view(sync.apply(bybit_delta(12, asks=levels(("101.5", "1"))))).asks[0] == (
        Decimal("101.5"),
        Decimal(1),
    )


def test_a_skipped_bybit_update_id_is_a_gap_that_asks_to_resubscribe() -> None:
    """M6-1: u must be exactly the last u plus 1 (U-11 unverified: any inconsistency resyncs)."""
    sync = synced_bybit(10)
    as_view(sync.apply(bybit_delta(11, ts_ms=2_000)))
    version = sync.version
    answer = assert_dropped(sync, bybit_delta(13, ts_ms=3_000), ResyncReason.SEQUENCE_GAP)
    assert answer.detail == "u 13 after u 11"
    assert sync.version > version
    assert sync.last_confirmed_ms == 2_000


@pytest.mark.parametrize("update_id", [11, 10, 2])
def test_a_repeated_or_older_bybit_update_id_is_not_increasing(update_id: int) -> None:
    sync = synced_bybit(10)
    as_view(sync.apply(bybit_delta(11)))
    assert_dropped(sync, bybit_delta(update_id, ts_ms=FAULT_MS), ResyncReason.NOT_INCREASING)


@pytest.mark.parametrize("update_id", [11, 12, 500])
def test_a_new_bybit_snapshot_replaces_the_book(update_id: int) -> None:
    """Also the level-1 push repeated after 3 s without a change, which keeps the same u."""
    sync = synced_bybit(10)
    as_view(sync.apply(bybit_delta(11, bids=levels(("100.5", "9")))))
    fresh = levels(("50", "1"))
    view = as_view(sync.apply(bybit_snapshot(update_id, fresh, levels(("51", "1")))))
    assert (view.bids, view.asks, view.last_update_id) == (fresh, levels(("51", "1")), update_id)
    assert sync.counters.snapshots == 2


@pytest.mark.parametrize("update_id", [10, 9, 2])
def test_a_bybit_snapshot_behind_the_book_is_an_inconsistency(update_id: int) -> None:
    """Any u below the book's, the one just below included (u = 1 is the restart, below)."""
    sync = synced_bybit(10)
    as_view(sync.apply(bybit_delta(11)))
    behind = bybit_snapshot(update_id, ts_ms=FAULT_MS)
    answer = assert_dropped(sync, behind, ResyncReason.SNAPSHOT_BEHIND)
    assert answer.detail == f"snapshot u {update_id} behind u 11"


def test_a_bybit_restart_snapshot_with_u_1_replaces_the_book_and_the_chain_restarts() -> None:
    """M6-2, DOC: u=1 is snapshot data after a restart of the service: overwrite the book."""
    sync = synced_bybit(8_309_131)
    restarted = levels(("90", "1"))
    view = as_view(sync.apply(bybit_snapshot(1, restarted, ts_ms=9_000)))
    assert (view.bids, view.last_update_id) == (restarted, 1)
    assert sync.last_confirmed_ms == 9_000
    assert as_view(sync.apply(bybit_delta(2, bids=levels(("89", "2"))))).last_update_id == 2
    assert sum(sync.counters.resyncs.values()) == 0


def test_a_bybit_delta_with_u_1_is_a_venue_reset_that_waits_for_a_new_snapshot() -> None:
    """M6-2: a delta with u=1 announces the restart; its content may not be the whole book."""
    sync = synced_bybit(8_309_131)
    answer = assert_dropped(
        sync, bybit_delta(1), ResyncReason.VENUE_RESET, BookSyncState.RESET_PENDING
    )
    assert answer.detail == "delta u 1: the service restarted"
    assert as_view(sync.apply(bybit_snapshot(1))).last_update_id == 1


def test_after_a_resync_bybit_deltas_are_dropped_until_the_snapshot_arrives() -> None:
    sync = synced_bybit(10)
    assert_dropped(sync, bybit_delta(12, ts_ms=FAULT_MS), ResyncReason.SEQUENCE_GAP)
    for update_id in (13, 14, 1):
        assert_waiting(sync, sync.apply(bybit_delta(update_id, ts_ms=FAULT_MS)))
        assert sync.state is BookSyncState.GAP
        assert sync.last_confirmed_ms == 1_000
    assert sync.counters.resyncs[ResyncReason.AWAITING_SNAPSHOT] == 3
    assert sync.counters.resyncs[ResyncReason.SEQUENCE_GAP] == 1
    view = as_view(sync.apply(bybit_snapshot(5)))
    assert view.last_update_id == 5
    assert sync.state is BookSyncState.SYNCED


def test_a_bybit_delta_before_the_first_snapshot_is_dropped_and_the_state_is_kept() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    waiting = assert_waiting(sync, sync.apply(bybit_delta(7)))
    assert waiting.state is BookSyncState.RESET_PENDING
    assert waiting.detail == "delta u 7 without a book"
    assert sync.state is BookSyncState.RESET_PENDING
    assert sync.last_confirmed_ms is None


# --- the window rules (both venues) -------------------------------------------------------------


def test_a_delete_of_an_unknown_level_is_an_inconsistency() -> None:
    sync = synced_bybit(10)
    unknown = bybit_delta(11, asks=levels(("101.7", "0")), ts_ms=FAULT_MS)
    assert_dropped(sync, unknown, ResyncReason.UNKNOWN_LEVEL)
    okx = synced_okx(100)
    update = okx_update(100, 105, bids=levels(("42", "0")), ts_ms=FAULT_MS)
    assert_dropped(okx, update, ResyncReason.UNKNOWN_LEVEL)


def test_a_side_beyond_the_depth_of_the_stream_is_an_inconsistency() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 1)
    as_view(sync.apply(bybit_snapshot(10, levels(("100", "1")), levels(("101", "1")), depth=1)))
    inserted = bybit_delta(11, bids=levels(("99", "1")), depth=1, ts_ms=FAULT_MS)
    answer = assert_dropped(sync, inserted, ResyncReason.OVER_DEPTH)
    assert answer.detail == "book over_depth at id 11"


def test_an_empty_side_is_an_inconsistency_from_a_delta_or_a_snapshot() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    as_view(sync.apply(bybit_snapshot(10, levels(("100", "1")), levels(("101", "1")))))
    emptied = bybit_delta(11, asks=levels(("101", "0")), ts_ms=FAULT_MS)
    assert_dropped(sync, emptied, ResyncReason.EMPTY_SIDE)
    okx = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS)
    answer = assert_dropped(
        okx, okx_snapshot(5, bids=()), ResyncReason.EMPTY_SIDE, resubscribe=False
    )
    assert answer.detail == "snapshot empty_side at id 5"


def test_a_crossed_book_is_an_inconsistency_from_a_delta_or_a_snapshot() -> None:
    sync = synced_bybit(10)
    crossing = bybit_delta(11, bids=levels(("101", "1")), ts_ms=FAULT_MS)
    answer = assert_dropped(sync, crossing, ResyncReason.CROSSED)
    assert answer.detail == "book crossed at id 11"
    okx = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS5)
    crossed = okx_push(OkxBookChannel.BOOKS5, 7, CROSSED_BIDS, CROSSED_ASKS)
    answer = assert_dropped(okx, crossed, ResyncReason.CROSSED, resubscribe=False)
    assert answer.detail == "snapshot crossed at id 7"


def test_a_snapshot_that_is_not_a_window_drops_a_synced_book_without_a_resubscription() -> None:
    """The venue would answer a new subscription with the same book: the next snapshot decides."""
    sync = synced_bybit(10)
    empty_ask = bybit_snapshot(11, asks=(), ts_ms=FAULT_MS)
    answer = assert_dropped(sync, empty_ask, ResyncReason.EMPTY_SIDE, resubscribe=False)
    assert answer.detail == "snapshot empty_side at id 11"
    assert sync.last_confirmed_ms == 1_000
    assert as_view(sync.apply(bybit_snapshot(12, ts_ms=6_000))).last_update_id == 12
    assert sync.last_confirmed_ms == 6_000


@pytest.mark.parametrize("channel", [OkxBookChannel.BOOKS5, OkxBookChannel.BBO_TBT])
def test_a_lasting_crossed_okx_snapshot_stream_never_asks_to_resubscribe(
    channel: OkxBookChannel,
) -> None:
    """DOC L29705: the book may cross in the pre-open, and every push of these channels is a
    snapshot; one resubscription a push would spend the 480 operations an hour (DOC L1900)."""
    depth = OKX_CHANNEL_DEPTH[channel]
    sync = OkxBookSync(TEST_INST_ID, channel)
    answers = [
        as_resync(sync.apply(okx_push(channel, seq_id, CROSSED_BIDS, CROSSED_ASKS)))
        for seq_id in range(5)
    ]
    assert {(item.reason, item.state, item.resubscribe) for item in answers} == {
        (ResyncReason.CROSSED, BookSyncState.GAP, False)
    }
    assert sync.counters.resyncs[ResyncReason.CROSSED] == 5
    assert sync.last_confirmed_ms is None
    sound = okx_push(channel, 9, BIDS[:depth], ASKS[:depth], ts_ms=2_000)
    assert as_view(sync.apply(sound)).last_update_id == 9
    assert sync.last_confirmed_ms == 2_000


def test_a_lasting_empty_side_on_bybit_depth_1_never_asks_to_resubscribe() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 1)
    for update_id in (10, 11, 12):
        answer = as_resync(sync.apply(bybit_snapshot(update_id, BIDS[:1], (), depth=1)))
        assert (answer.reason, answer.state, answer.resubscribe) == (
            ResyncReason.EMPTY_SIDE,
            BookSyncState.GAP,
            False,
        )
    assert sync.counters.resyncs[ResyncReason.EMPTY_SIDE] == 3
    assert as_view(sync.apply(bybit_snapshot(13, BIDS[:1], ASKS[:1], depth=1))).bids == BIDS[:1]


def test_a_crossed_okx_books_snapshot_and_its_updates_never_ask_to_resubscribe() -> None:
    """On an incremental channel the snapshot is what a resubscription would bring: the updates
    after it wait (the caller's deadline decides) and the next snapshot restores the book."""
    sync = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS)
    answers = [sync.apply(okx_snapshot(10, CROSSED_BIDS, CROSSED_ASKS))]
    answers += [sync.apply(okx_update(seq_id, seq_id + 1)) for seq_id in range(10, 13)]
    reasons = [as_resync(item).reason for item in answers]
    assert reasons == [ResyncReason.CROSSED] + [ResyncReason.AWAITING_SNAPSHOT] * 3
    assert not any(as_resync(item).resubscribe for item in answers)
    assert sync.state is BookSyncState.GAP
    assert as_view(sync.apply(okx_snapshot(20))).last_update_id == 20


@pytest.mark.parametrize(
    "frame",
    [
        bybit_delta(11, symbol=OTHER_SYMBOL),
        bybit_delta(11, depth=200),
        bybit_snapshot(11, symbol=OTHER_SYMBOL),
        bybit_snapshot(11, depth=200),
    ],
    ids=["delta-symbol", "delta-depth", "snapshot-symbol", "snapshot-depth"],
)
def test_a_bybit_frame_of_another_stream_is_an_inconsistency(frame: BybitBookFrame) -> None:
    """A snapshot of another stream would replace the book with another instrument's prices."""
    sync = synced_bybit(10)
    answer = assert_dropped(sync, frame, ResyncReason.WRONG_STREAM)
    assert answer.detail == "frame of another symbol or depth"


@pytest.mark.parametrize(
    ("channel", "frame"),
    [
        (OkxBookChannel.BOOKS, okx_update(100, 101, inst_id=OTHER_INST_ID)),
        (OkxBookChannel.BOOKS, okx_snapshot(101, inst_id=OTHER_INST_ID)),
        (OkxBookChannel.BOOKS, okx_push(OkxBookChannel.BOOKS5, 101, BIDS, ASKS)),
        (
            OkxBookChannel.BOOKS5,
            okx_push(OkxBookChannel.BOOKS5, 101, BIDS, ASKS, inst_id=OTHER_INST_ID),
        ),
    ],
    ids=["update-inst", "snapshot-inst", "channel", "push-inst"],
)
def test_an_okx_frame_of_another_stream_is_an_inconsistency(
    channel: OkxBookChannel, frame: OkxBookFrame
) -> None:
    sync = OkxBookSync(TEST_INST_ID, channel)
    first = (
        okx_snapshot(100) if channel is OkxBookChannel.BOOKS else okx_push(channel, 100, BIDS, ASKS)
    )
    as_view(sync.apply(first))
    answer = assert_dropped(sync, frame, ResyncReason.WRONG_STREAM)
    assert answer.detail == "frame of another instId or channel"


def test_a_frame_built_around_its_constructor_is_refused_as_invalid() -> None:
    sync = synced_bybit(10)
    frame = bybit_delta(11)
    object.__setattr__(frame, "update_id", -3)
    answer = assert_dropped(sync, frame, ResyncReason.INVALID_FRAME)
    assert answer.detail.startswith("update_id must be an int")
    okx = synced_okx(100)
    push = okx_update(100, 101)
    object.__setattr__(push, "prev_seq_id", None)
    assert_dropped(okx, push, ResyncReason.INVALID_FRAME)


def test_an_object_that_is_not_a_frame_of_the_venue_is_refused_as_invalid() -> None:
    sync = synced_bybit(10)
    answer = assert_dropped(sync, okx_update(1, 2), ResyncReason.INVALID_FRAME)
    assert answer.detail == "not a BybitBookFrame"
    okx = synced_okx(100)
    answer = assert_dropped(okx, bybit_delta(11), ResyncReason.INVALID_FRAME)
    assert answer.detail == "not an OkxBookFrame"


def test_a_refused_frame_asks_to_resubscribe_and_a_sync_without_a_book_does_not() -> None:
    sync = synced_bybit(10)
    frame = bybit_delta(11)
    object.__setattr__(frame, "symbol", "X" * 500)
    answer = as_resync(sync.apply(frame))
    assert (answer.reason, answer.resubscribe) == (ResyncReason.INVALID_FRAME, True)
    assert answer.detail == "symbol is not a valid venue symbol"
    waiting = as_resync(sync.apply(bybit_delta(12)))
    assert (waiting.reason, waiting.resubscribe) == (ResyncReason.AWAITING_SNAPSHOT, False)


# --- OKX: books (incremental), heartbeat, reset -------------------------------------------------


def test_okx_updates_chain_by_prev_seq_id_and_seq_id_may_jump() -> None:
    sync = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS)
    view = as_view(sync.apply(okx_snapshot(346_454_245_660, ts_ms=1_000)))
    assert (view.bids, view.asks, view.last_update_id) == (BIDS, ASKS, 346_454_245_660)
    update = okx_update(
        346_454_245_660,
        346_454_245_898,
        bids=levels(("99", "0")),
        asks=levels(("101", "4")),
        ts_ms=1_100,
    )
    view = as_view(sync.apply(update))
    assert view.bids == levels(("100", "1"), ("98", "3"))
    assert view.asks[0] == (Decimal(101), Decimal(4))
    assert sync.last_update_id == 346_454_245_898
    assert sync.last_confirmed_ms == 1_100
    assert sync.counters.deltas == 1


@pytest.mark.parametrize(
    ("prev_seq_id", "seq_id"),
    [(99, 150), (101, 150), (0, 150), (50, 3)],
    ids=["behind", "ahead", "zero", "a-reset-off-the-chain"],
)
def test_an_okx_prev_seq_id_that_is_not_the_last_seq_id_is_a_gap(
    prev_seq_id: int, seq_id: int
) -> None:
    """M6-3: prevSeqId must equal the last seqId (DOC L29955), checked before the reset rule."""
    sync = synced_okx(100)
    update = okx_update(prev_seq_id, seq_id, ts_ms=FAULT_MS)
    answer = assert_dropped(sync, update, ResyncReason.SEQUENCE_GAP)
    assert answer.detail == f"prevSeqId {prev_seq_id} but last seqId 100"


@pytest.mark.parametrize(
    ("seq_id", "bids"),
    [(3, levels(("100", "2"))), (14, levels(("100", "2"))), (3, ())],
    ids=["below", "one-below", "without-levels"],
)
def test_an_okx_seq_id_below_its_prev_seq_id_is_a_venue_reset(
    seq_id: int, bids: tuple[Level, ...]
) -> None:
    """DOC L29960 (maintenance): prevSeqId 15, seqId 3, also one below and also without levels
    (not a heartbeat: its seqId is not its prevSeqId). The book waits for a new snapshot."""
    sync = synced_okx(15)
    answer = assert_dropped(
        sync,
        okx_update(15, seq_id, bids=bids, ts_ms=FAULT_MS),
        ResyncReason.VENUE_RESET,
        BookSyncState.RESET_PENDING,
    )
    assert answer.detail == f"seqId {seq_id} below prevSeqId 15"
    assert_waiting(sync, sync.apply(okx_update(seq_id, seq_id + 2)))
    assert as_view(sync.apply(okx_snapshot(seq_id + 2))).last_update_id == seq_id + 2


def test_after_a_resync_okx_updates_are_dropped_until_the_snapshot_arrives() -> None:
    """Updates in flight after a gap neither resubscribe again nor count as new gaps; a heartbeat
    and a reset shape wait as well."""
    sync = synced_okx(100)
    assert_dropped(sync, okx_update(99, 150, ts_ms=FAULT_MS), ResyncReason.SEQUENCE_GAP)
    for previous, seq_id in ((150, 160), (160, 160), (160, 3)):
        assert_waiting(sync, sync.apply(okx_update(previous, seq_id, ts_ms=FAULT_MS)))
        assert sync.state is BookSyncState.GAP
        assert sync.last_confirmed_ms == 1_000
    resyncs = sync.counters.resyncs
    assert resyncs[ResyncReason.AWAITING_SNAPSHOT] == 3
    assert resyncs[ResyncReason.SEQUENCE_GAP] == 1
    assert resyncs[ResyncReason.VENUE_RESET] == 0
    assert as_view(sync.apply(okx_snapshot(170))).last_update_id == 170


def test_the_okx_empty_heartbeat_proves_liveness_without_changing_the_book() -> None:
    """DOC L29959: after about 60 s without a change, asks [] and bids [] with seqId = prevSeqId."""
    sync = synced_okx(100)
    before = as_view(sync.apply(okx_update(100, 120, bids=levels(("99", "5")), ts_ms=1_000)))
    after = as_view(sync.apply(okx_update(120, 120, ts_ms=61_000)))
    assert after is before
    assert sync.version == before.version
    assert sync.last_confirmed_ms == 61_000
    assert sync.last_update_id == 120
    assert (sync.counters.heartbeats, sync.counters.deltas) == (1, 1)


def test_an_okx_heartbeat_off_the_chain_is_a_gap() -> None:
    sync = synced_okx(100)
    assert_dropped(sync, okx_update(99, 99, ts_ms=61_000), ResyncReason.SEQUENCE_GAP)
    assert sync.last_confirmed_ms == 1_000


def test_an_okx_update_without_levels_that_moves_the_sequence_keeps_the_book() -> None:
    sync = synced_okx(100)
    before = as_view(sync.apply(okx_update(100, 100)))
    after = as_view(sync.apply(okx_update(100, 104, ts_ms=2_000)))
    assert (after.bids, after.asks) == (before.bids, before.asks)
    assert after.last_update_id == 104
    assert after.version > before.version
    assert sync.counters.heartbeats == 2


def test_an_okx_update_before_a_snapshot_is_dropped() -> None:
    sync = OkxBookSync(TEST_INST_ID, OkxBookChannel.BOOKS)
    waiting = assert_waiting(sync, sync.apply(okx_update(10, 11)))
    assert waiting.state is BookSyncState.RESET_PENDING
    assert waiting.detail == "update seqId 11 without a book"


def test_a_new_okx_snapshot_replaces_the_book_whatever_its_seq_id() -> None:
    sync = synced_okx(1_000)
    view = as_view(sync.apply(okx_snapshot(3, levels(("70", "1")), levels(("71", "1")))))
    assert (view.bids, view.last_update_id) == (levels(("70", "1")), 3)
    assert as_view(sync.apply(okx_update(3, 9))).last_update_id == 9


def test_okx_checksum_is_not_carried_by_a_frame() -> None:
    """DOC L29929: the checksum is fixed to 0 and must no longer be used; the frame drops it."""
    names = {item.name for item in dataclasses.fields(OkxBookFrame)}
    assert names == {
        "channel",
        "inst_id",
        "action",
        "seq_id",
        "prev_seq_id",
        "ts_ms",
        "bids",
        "asks",
    }


# --- OKX: snapshot channels ---------------------------------------------------------------------


@pytest.mark.parametrize("channel", [OkxBookChannel.BOOKS5, OkxBookChannel.BBO_TBT])
def test_every_push_of_an_okx_snapshot_channel_replaces_the_book(channel: OkxBookChannel) -> None:
    depth = OKX_CHANNEL_DEPTH[channel]
    sync = OkxBookSync(TEST_INST_ID, channel)
    assert sync.depth == depth
    assert sync.channel is channel
    first = okx_push(channel, 50, BIDS[:depth], ASKS[:depth], ts_ms=1_000)
    assert as_view(sync.apply(first)).bids == BIDS[:depth]
    second_bids = levels(("99.5", "4"), ("99", "1"), ("98", "1"))[:depth]
    second = okx_push(channel, 20, second_bids, ASKS[:depth], ts_ms=1_100)
    view = as_view(sync.apply(second))
    assert (view.bids, view.last_update_id) == (second_bids, 20)
    assert sync.last_confirmed_ms == 1_100
    assert sync.counters.snapshots == 2


# --- views and frontiers ------------------------------------------------------------------------


def window(count: int, *, start: int, step: int) -> tuple[Level, ...]:
    return tuple((Decimal(start + step * index), Decimal(1)) for index in range(count))


def test_a_full_window_is_cut_at_its_worst_price_and_a_shorter_side_is_complete() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    bids = window(50, start=1000, step=-1)
    asks = window(20, start=1001, step=1)
    view = as_view(sync.apply(bybit_snapshot(10, bids, asks)))
    assert (view.bid_frontier, view.complete_bid) == (Decimal(951), False)
    assert view.known_depth_bps_bid == pytest.approx(490.0)
    assert (view.ask_frontier, view.complete_ask, view.known_depth_bps_ask) == (None, True, None)


def test_the_known_depth_of_a_full_ask_side_is_counted_up_from_the_touch() -> None:
    """Basis points from the best ask up to the frontier: positive, as for the bids."""
    sync = BybitBookSync(TEST_SYMBOL, 50)
    asks = window(50, start=1001, step=1)
    view = as_view(sync.apply(bybit_snapshot(10, window(20, start=1000, step=-1), asks)))
    assert (view.ask_frontier, view.complete_ask) == (Decimal(1050), False)
    assert view.known_depth_bps_ask == pytest.approx(49 * 10_000 / 1001)
    assert (view.bid_frontier, view.complete_bid, view.known_depth_bps_bid) == (None, True, None)


def test_a_cut_view_lists_the_best_levels_and_its_frontier_is_the_last_listed() -> None:
    sync = BybitBookSync(TEST_SYMBOL, 50)
    asks = window(3, start=1001, step=1)
    as_view(sync.apply(bybit_snapshot(10, window(30, start=1000, step=-1), asks)))
    view = sync.view(5)
    assert view is not None
    assert view.bids == window(5, start=1000, step=-1)
    assert (view.bid_frontier, view.complete_bid) == (Decimal(996), False)
    assert view.known_depth_bps_bid == pytest.approx(40.0)
    assert (view.asks, view.ask_frontier) == (asks, None)
    assert sync.view(5) is view
    wide = sync.view(40)
    assert wide is not None
    assert (len(wide.bids), wide.bid_frontier) == (30, None)


@pytest.mark.parametrize("levels_asked", [0, -1, True, 5_001])
def test_a_view_refuses_a_bad_level_count(levels_asked: int) -> None:
    sync = synced_bybit(10)
    with pytest.raises(ValueError, match="levels must be None"):
        sync.view(levels_asked)


def test_the_version_never_goes_back_and_reset_drops_the_book() -> None:
    sync = synced_bybit(10)
    versions = [sync.version]
    as_view(sync.apply(bybit_delta(11, bids=levels(("99.5", "1")), ts_ms=4_000)))
    versions.append(sync.version)
    sync.reset()
    versions.append(sync.version)
    assert versions == sorted(set(versions))
    assert sync.state is BookSyncState.RESET_PENDING
    assert sync.view() is None
    assert sync.last_confirmed_ms == 4_000
    assert sync.counters.resets == 1
    as_view(sync.apply(bybit_snapshot(3)))
    assert sync.version > versions[-1]


def test_counters_are_a_copy() -> None:
    """Read-only, and a later frame does not change counts already taken."""
    sync = synced_bybit(10)
    counters = sync.counters
    with pytest.raises(TypeError):
        counters.resyncs[ResyncReason.CROSSED] = 5  # type: ignore[index]
    as_resync(sync.apply(bybit_delta(12)))
    assert (counters.snapshots, counters.resyncs[ResyncReason.SEQUENCE_GAP]) == (1, 0)
    assert sync.counters.resyncs[ResyncReason.SEQUENCE_GAP] == 1
    assert sync.counters.resyncs[ResyncReason.CROSSED] == 0


# --- frames and constructors --------------------------------------------------------------------


def test_the_bybit_depths_and_the_okx_channels_are_the_documented_ones() -> None:
    assert frozenset({1, 25, 50, 100, 200, 1000}) == BYBIT_BOOK_DEPTHS
    assert dict(OKX_CHANNEL_DEPTH) == {
        OkxBookChannel.BOOKS: 400,
        OkxBookChannel.BOOKS5: 5,
        OkxBookChannel.BBO_TBT: 1,
    }
    assert frozenset({OkxBookChannel.BOOKS}) == OKX_INCREMENTAL_CHANNELS
    assert {member.value for member in OkxBookChannel} == {"books", "books5", "bbo-tbt"}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"symbol": ""}, "symbol is not a valid venue symbol"),
        ({"symbol": "BTC USDT"}, "symbol is not a valid venue symbol"),
        ({"depth": 10}, "depth is not a Bybit order book depth"),
        ({"depth": True}, "depth is not a Bybit order book depth"),
        ({"kind": "snapshot"}, "kind must be a BybitFrameKind"),
        ({"update_id": -1}, "update_id must be an int"),
        ({"update_id": 2**63}, "update_id must be an int"),
        ({"ts_ms": -5}, "ts_ms must be a non-negative int"),
        ({"bids": [(Decimal(1), Decimal(1))]}, "bids must be a tuple of levels"),
        ({"bids": ((Decimal(1),),)}, "bids: a level is not a"),
        ({"bids": ((1.5, Decimal(1)),)}, "bids: price and quantity must be finite"),
        ({"bids": ((Decimal("NaN"), Decimal(1)),)}, "bids: price and quantity must be finite"),
        ({"bids": ((Decimal(0), Decimal(1)),)}, "bids: price must be positive"),
        ({"bids": ((Decimal(1), Decimal(0)),)}, "bids: quantity must be positive"),
        ({"bids": ((Decimal("1e40"), Decimal(1)),)}, "bids: price or quantity is out of range"),
        ({"bids": ((Decimal(1), Decimal("1e40")),)}, "bids: price or quantity is out of range"),
        ({"bids": ((Decimal(1), Decimal("1e-40")),)}, "bids: price or quantity is out of range"),
        ({"bids": levels(("99", "1"), ("100", "1"))}, "bids: prices must be strictly ordered"),
        ({"asks": levels(("102", "1"), ("101", "1"))}, "asks: prices must be strictly ordered"),
        ({"asks": levels(("102", "1"), ("102", "2"))}, "asks: a price appears twice"),
        ({"depth": 1}, "bids holds more than 1 levels"),
    ],
)
def test_a_malformed_bybit_snapshot_is_refused(changes: dict[str, object], message: str) -> None:
    base = bybit_snapshot(10)
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(base, **changes)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"bids": ((Decimal(1), Decimal(-1)),)}, "bids: quantity must not be negative"),
        ({"bids": levels(("1", "1"), ("1", "0"))}, "bids: a price appears twice"),
        ({"asks": tuple(window(5_001, start=1, step=1))}, "asks holds more than 5000 levels"),
    ],
)
def test_a_malformed_bybit_delta_is_refused(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(bybit_delta(11), **changes)  # type: ignore[arg-type]


def test_a_bybit_delta_may_list_prices_in_any_order_and_quantity_zero() -> None:
    frame = bybit_delta(11, bids=levels(("98", "1"), ("100", "0"), ("99", "2")))
    assert frame.kind is BybitFrameKind.DELTA


@pytest.mark.parametrize(
    ("channel", "action", "prev_seq_id", "message"),
    [
        (OkxBookChannel.BOOKS, OkxBookAction.SNAPSHOT, 5, "a snapshot must have prev_seq_id -1"),
        (OkxBookChannel.BOOKS, OkxBookAction.SNAPSHOT, None, "a snapshot must have prev_seq_id"),
        (OkxBookChannel.BOOKS, OkxBookAction.UPDATE, -1, "an update needs a prev_seq_id"),
        (OkxBookChannel.BOOKS, OkxBookAction.UPDATE, None, "an update needs a prev_seq_id"),
        (OkxBookChannel.BOOKS, None, 5, "an incremental channel needs an action"),
        (OkxBookChannel.BOOKS, "update", 5, "an incremental channel needs an action"),
        (OkxBookChannel.BOOKS5, OkxBookAction.SNAPSHOT, None, "a snapshot channel carries no"),
        (OkxBookChannel.BBO_TBT, None, -1, "a snapshot channel carries no"),
    ],
)
def test_okx_action_and_prev_seq_id_must_fit_the_channel(
    channel: OkxBookChannel, action: object, prev_seq_id: int | None, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        OkxBookFrame(channel, TEST_INST_ID, action, 10, prev_seq_id, 1_000, BIDS[:1], ASKS[:1])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"channel": "books"}, "channel must be an OkxBookChannel"),
        ({"seq_id": -1}, "seq_id must be an int"),
        ({"seq_id": True}, "seq_id must be an int"),
        ({"inst_id": "BTC\tUSDT"}, "inst_id is not a valid venue symbol"),
        ({"ts_ms": 1.5}, "ts_ms must be a non-negative int"),
        ({"bids": window(401, start=1000, step=-1)}, "bids holds more than 400 levels"),
    ],
)
def test_a_malformed_okx_snapshot_is_refused(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(okx_snapshot(10), **changes)  # type: ignore[arg-type]


def test_an_okx_snapshot_channel_push_is_limited_to_the_channel_depth() -> None:
    with pytest.raises(ValueError, match="asks holds more than 5 levels"):
        okx_push(OkxBookChannel.BOOKS5, 1, BIDS, window(6, start=101, step=1))
    with pytest.raises(ValueError, match="bids holds more than 1 levels"):
        okx_push(OkxBookChannel.BBO_TBT, 1, BIDS, ASKS[:1])


def test_an_okx_frame_says_whether_it_is_a_snapshot() -> None:
    assert okx_snapshot(1).is_snapshot
    assert not okx_update(1, 2).is_snapshot
    assert okx_push(OkxBookChannel.BOOKS5, 1, BIDS, ASKS).is_snapshot


@pytest.mark.parametrize("depth", [0, 2, 400, True, "50"])
def test_a_bybit_sync_needs_a_bybit_depth(depth: object) -> None:
    with pytest.raises(ValueError, match="depth is not a Bybit order book depth"):
        BybitBookSync(TEST_SYMBOL, depth)  # type: ignore[arg-type]


@pytest.mark.parametrize("symbol", ["", "A B", 7])
def test_a_sync_needs_a_venue_symbol(symbol: object) -> None:
    with pytest.raises(ValueError, match="symbol is not a valid venue symbol"):
        BybitBookSync(symbol, 50)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="symbol is not a valid venue symbol"):
        OkxBookSync(symbol, OkxBookChannel.BOOKS)  # type: ignore[arg-type]


def test_an_okx_sync_needs_an_okx_channel() -> None:
    with pytest.raises(TypeError, match="channel must be an OkxBookChannel"):
        OkxBookSync(TEST_INST_ID, "books")  # type: ignore[arg-type]


def test_frames_are_immutable_values() -> None:
    frame = bybit_delta(11)
    with pytest.raises(dataclasses.FrozenInstanceError):
        frame.update_id = 12  # type: ignore[misc]
    assert frame == bybit_delta(11)
    assert hash(frame) == hash(bybit_delta(11))
    assert isinstance(frame, BybitBookFrame)
