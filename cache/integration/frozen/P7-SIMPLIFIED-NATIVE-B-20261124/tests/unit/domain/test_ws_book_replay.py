"""Replay of the captured Bybit and OKX order book frames through the venue syncs (task MV6).

The cases in tests/unit/domain/data/ws_book are real public captures of 2026-10-15 (LA-MV1, see its
README). Every frame is turned into the sync's frame type the way the venue stream codecs will,
applied in arrival order, and the view is compared after EVERY frame with ``OracleBook``, a naive
dictionary book rebuilt from the raw JSON. The documented events the captures do not hold (a Bybit
restart, an OKX heartbeat and sequence reset) and the faults (a lost, repeated or late frame) are
derived from the captured frames, so they run on real prices, real ids and real level counts.
"""

import dataclasses
import functools
from typing import Any, Final

import pytest

from tests.unit.domain.ws_book_support import (
    CAPTURE_FILES,
    DATA_DIR,
    README,
    Capture,
    OracleBook,
    bybit_frame,
    load_capture,
    okx_frame,
    view_sides,
    wire_levels,
)
from trader_domain.order_book import BookState, BookView
from trader_domain.ws_book import (
    BookSyncState,
    BybitBookFrame,
    BybitBookSync,
    OkxBookChannel,
    OkxBookFrame,
    OkxBookSync,
    Resync,
    ResyncReason,
)

BYBIT_50: Final = "bybit_orderbook50_btcusdt.json"
BYBIT_1: Final = "bybit_orderbook1_btcusdt.json"
OKX_BOOKS: Final = "okx_books_btc.json"
OKX_BOOKS5: Final = "okx_books5_btc.json"
OKX_BBO: Final = "okx_bbo_tbt_btc.json"
SYMBOL: Final = "BTCUSDT"
INST_ID: Final = "BTC-USDT-SWAP"
MAX_FIXTURE_BYTES: Final = 120_000
BPS_PER_UNIT: Final = 10_000


@functools.cache
def capture(name: str) -> Capture:
    return load_capture(name)


@functools.cache
def bybit_frames(name: str) -> tuple[BybitBookFrame, ...]:
    return tuple(bybit_frame(message) for message in capture(name).frames)


@functools.cache
def okx_frames(name: str) -> tuple[OkxBookFrame, ...]:
    return tuple(okx_frame(message) for message in capture(name).frames)


def as_view(result: BookView | Resync) -> BookView:
    assert isinstance(result, BookView), result
    return result


def as_resync(result: BookView | Resync) -> Resync:
    assert isinstance(result, Resync), result
    return result


def bybit_oracle_step(oracle: OracleBook, message: dict[str, Any]) -> None:
    data = message["data"]
    bids, asks = wire_levels(data["b"]), wire_levels(data["a"])
    if message["type"] == "snapshot":
        oracle.replace(bids, asks)
    else:
        oracle.change(bids, asks)


def okx_oracle_step(oracle: OracleBook, message: dict[str, Any]) -> None:
    (data,) = message["data"]
    bids, asks = wire_levels(data["bids"]), wire_levels(data["asks"])
    if message.get("action") == "update":
        oracle.change(bids, asks)
    else:
        oracle.replace(bids, asks)


def assert_known_depth(view: BookView) -> None:
    """Both sides are full windows: basis points from the touch out to the frontier, positive."""
    for listed, depth_bps in (
        (view.bids, view.known_depth_bps_bid),
        (view.asks, view.known_depth_bps_ask),
    ):
        touch, frontier = float(listed[0][0]), float(listed[-1][0])
        assert depth_bps == pytest.approx(abs(frontier - touch) / touch * BPS_PER_UNIT)
        assert depth_bps is not None
        assert depth_bps > 0


def bybit_replayed(name: str, depth: int, count: int) -> BybitBookSync:
    sync = BybitBookSync(SYMBOL, depth)
    for frame in bybit_frames(name)[:count]:
        as_view(sync.apply(frame))
    return sync


def okx_replayed(count: int) -> OkxBookSync:
    sync = OkxBookSync(INST_ID, OkxBookChannel.BOOKS)
    for frame in okx_frames(OKX_BOOKS)[:count]:
        as_view(sync.apply(frame))
    return sync


# --- the data ------------------------------------------------------------------------------------


def test_the_capture_files_are_the_documented_ones_and_stay_small() -> None:
    assert sorted(path.name for path in DATA_DIR.glob("*.json")) == sorted(CAPTURE_FILES)
    readme = README.read_text(encoding="utf-8")
    for name in CAPTURE_FILES:
        assert f"`{name}`" in readme, name
        assert (DATA_DIR / name).stat().st_size < MAX_FIXTURE_BYTES, name
        header = capture(name).header
        assert header["keyless"] is True
        assert header["captured_utc"].startswith("2026-10-15T23:0")


def test_the_whole_window_statistics_back_the_rules() -> None:
    """U-11 evidence and the OKX chain over EVERY frame of the 58 s window, not only the kept."""
    bybit = capture(BYBIT_50).header["stats"]
    assert (bybit["snapshots"], bybit["deltas"], bybit["u_step_counts"]) == (1, 2102, {"1": 2102})
    assert bybit["snapshot_levels"] == [50, 50]
    okx = capture(OKX_BOOKS).header["stats"]
    assert okx["actions"] == {"snapshot": 1, "update": 521}
    assert (okx["prevSeqId_mismatches"], okx["empty_updates"]) == (0, 0)
    assert okx["checksum_values"] == {"0": 522}
    assert okx["snapshot_prevSeqId"] == -1
    assert capture(BYBIT_1).header["stats"]["u_step_counts"] == {"1": 1370}


# --- clean replays -------------------------------------------------------------------------------


def test_bybit_orderbook50_replays_into_the_oracle_book_after_every_frame() -> None:
    messages = capture(BYBIT_50).frames
    frames = bybit_frames(BYBIT_50)
    assert [frame.update_id for frame in frames[1:]] == list(
        range(frames[0].update_id + 1, frames[0].update_id + len(frames))
    )
    sync = BybitBookSync(SYMBOL, 50)
    oracle = OracleBook()
    for message, frame in zip(messages, frames, strict=True):
        bybit_oracle_step(oracle, message)
        view = as_view(sync.apply(frame))
        assert view_sides(view) == oracle.sides()
        assert view.last_update_id == message["data"]["u"]
        assert view.state is BookState.SYNCED
        assert sync.last_confirmed_ms == message["ts"]
        assert (len(view.bids), len(view.asks)) == (50, 50)
        assert (view.bid_frontier, view.ask_frontier) == (view.bids[-1][0], view.asks[-1][0])
        assert (view.complete_bid, view.complete_ask) == (False, False)
        assert_known_depth(view)
    counters = sync.counters
    assert (counters.snapshots, counters.deltas) == (1, len(frames) - 1)
    assert sum(counters.resyncs.values()) == 0


def test_bybit_orderbook1_pushes_only_snapshots_and_each_one_replaces_the_book() -> None:
    messages = capture(BYBIT_1).frames
    sync = BybitBookSync(SYMBOL, 1)
    for message, frame in zip(messages, bybit_frames(BYBIT_1), strict=True):
        view = as_view(sync.apply(frame))
        assert view_sides(view) == (list(frame.bids), list(frame.asks))
        assert view.last_update_id == message["data"]["u"]
        assert (view.bid_frontier, view.ask_frontier) == (frame.bids[0][0], frame.asks[0][0])
    assert sync.counters.snapshots == len(messages)


def test_okx_books_replays_into_the_oracle_book_after_every_frame() -> None:
    messages = capture(OKX_BOOKS).frames
    sync = OkxBookSync(INST_ID, OkxBookChannel.BOOKS)
    oracle = OracleBook()
    for message, frame in zip(messages, okx_frames(OKX_BOOKS), strict=True):
        (data,) = message["data"]
        assert data["checksum"] == 0
        okx_oracle_step(oracle, message)
        view = as_view(sync.apply(frame))
        assert view_sides(view) == oracle.sides()
        assert view.last_update_id == data["seqId"]
        assert sync.last_confirmed_ms == int(data["ts"])
        assert (len(view.bids), len(view.asks)) == (400, 400)
        assert (view.complete_bid, view.complete_ask) == (False, False)
        assert_known_depth(view)
    assert (sync.counters.snapshots, sync.counters.deltas) == (1, len(messages) - 1)


@pytest.mark.parametrize(
    ("name", "channel", "depth"),
    [(OKX_BOOKS5, OkxBookChannel.BOOKS5, 5), (OKX_BBO, OkxBookChannel.BBO_TBT, 1)],
)
def test_okx_snapshot_channels_replace_the_book_on_every_push(
    name: str, channel: OkxBookChannel, depth: int
) -> None:
    messages = capture(name).frames
    sync = OkxBookSync(INST_ID, channel)
    for message, frame in zip(messages, okx_frames(name), strict=True):
        assert "action" not in message
        assert "prevSeqId" not in message["data"][0]
        view = as_view(sync.apply(frame))
        assert view_sides(view) == (list(frame.bids), list(frame.asks))
        assert (len(view.bids), len(view.asks)) == (depth, depth)
    assert sync.counters.snapshots == len(messages)


# --- faults and documented events on captured frames ---------------------------------------------


@pytest.mark.parametrize("lost", [1, 2, 17, 39])
def test_a_lost_bybit_delta_is_a_gap_and_the_next_snapshot_recovers(lost: int) -> None:
    """M6-1 on real frames: the delta after the lost one skips a u."""
    frames = bybit_frames(BYBIT_50)
    sync = bybit_replayed(BYBIT_50, 50, lost)
    answer = as_resync(sync.apply(frames[lost + 1]))
    assert (answer.reason, answer.resubscribe) == (ResyncReason.SEQUENCE_GAP, True)
    for frame in frames[lost + 2 :]:
        assert as_resync(sync.apply(frame)).reason is ResyncReason.AWAITING_SNAPSHOT
    assert sync.state is BookSyncState.GAP
    recovered = as_view(sync.apply(frames[0]))
    assert recovered.last_update_id == frames[0].update_id
    assert as_view(sync.apply(frames[1])).last_update_id == frames[1].update_id


def test_a_repeated_or_late_bybit_delta_is_not_increasing() -> None:
    frames = bybit_frames(BYBIT_50)
    sync = bybit_replayed(BYBIT_50, 50, 10)
    assert as_resync(sync.apply(frames[9])).reason is ResyncReason.NOT_INCREASING
    sync = bybit_replayed(BYBIT_50, 50, 10)
    assert as_view(sync.apply(frames[10])).last_update_id == frames[10].update_id
    assert as_resync(sync.apply(frames[5])).reason is ResyncReason.NOT_INCREASING


def test_a_bybit_restart_mid_stream_replaces_the_captured_book() -> None:
    """M6-2 on real frames: the snapshot re-sent with u = 1, then the deltas renumbered from 2."""
    frames = bybit_frames(BYBIT_50)
    sync = bybit_replayed(BYBIT_50, 50, len(frames))
    restart = dataclasses.replace(frames[0], update_id=1)
    view = as_view(sync.apply(restart))
    assert view_sides(view) == (list(frames[0].bids), list(frames[0].asks))
    for number, frame in enumerate(frames[1:6], start=2):
        assert as_view(sync.apply(dataclasses.replace(frame, update_id=number))).last_update_id == (
            number
        )
    late = dataclasses.replace(frames[6], update_id=1)
    answer = as_resync(sync.apply(late))
    assert (answer.reason, answer.state) == (ResyncReason.VENUE_RESET, BookSyncState.RESET_PENDING)


@pytest.mark.parametrize("lost", [1, 5, 11])
def test_a_lost_okx_update_breaks_the_prev_seq_id_chain(lost: int) -> None:
    """M6-3 on real frames: the update after the lost one names the lost seqId as its prevSeqId.
    The updates still in flight wait for the snapshot: one resubscription, not one per update."""
    frames = okx_frames(OKX_BOOKS)
    sync = okx_replayed(lost)
    confirmed = sync.last_confirmed_ms
    answer = as_resync(sync.apply(frames[lost + 1]))
    assert (answer.reason, answer.resubscribe) == (ResyncReason.SEQUENCE_GAP, True)
    assert answer.detail == (
        f"prevSeqId {frames[lost + 1].prev_seq_id} but last seqId {frames[lost - 1].seq_id}"
    )
    for frame in frames[lost + 2 :]:
        waiting = as_resync(sync.apply(frame))
        assert (waiting.reason, waiting.resubscribe) == (ResyncReason.AWAITING_SNAPSHOT, False)
    assert sync.state is BookSyncState.GAP
    assert sync.last_confirmed_ms == confirmed
    resyncs = sync.counters.resyncs
    assert (resyncs[ResyncReason.SEQUENCE_GAP], resyncs[ResyncReason.AWAITING_SNAPSHOT]) == (
        1,
        len(frames) - lost - 2,
    )
    assert as_view(sync.apply(frames[0])).last_update_id == frames[0].seq_id


def test_a_repeated_okx_update_breaks_the_chain() -> None:
    frames = okx_frames(OKX_BOOKS)
    sync = okx_replayed(6)
    assert as_resync(sync.apply(frames[5])).reason is ResyncReason.SEQUENCE_GAP


def test_an_okx_heartbeat_after_the_captured_updates_keeps_the_book_and_proves_liveness() -> None:
    frames = okx_frames(OKX_BOOKS)
    sync = okx_replayed(len(frames))
    before = sync.view()
    last = frames[-1]
    heartbeat = dataclasses.replace(
        last, prev_seq_id=last.seq_id, bids=(), asks=(), ts_ms=last.ts_ms + 60_000
    )
    assert as_view(sync.apply(heartbeat)) is before
    assert sync.last_confirmed_ms == last.ts_ms + 60_000
    assert sync.counters.heartbeats == 1


def test_an_okx_sequence_reset_after_the_captured_updates_waits_for_a_new_snapshot() -> None:
    frames = okx_frames(OKX_BOOKS)
    sync = okx_replayed(len(frames))
    last = frames[-1]
    reset = dataclasses.replace(frames[1], prev_seq_id=last.seq_id, seq_id=3)
    answer = as_resync(sync.apply(reset))
    assert (answer.reason, answer.state, answer.resubscribe) == (
        ResyncReason.VENUE_RESET,
        BookSyncState.RESET_PENDING,
        True,
    )
    snapshot = dataclasses.replace(frames[0], seq_id=3)
    assert as_view(sync.apply(snapshot)).last_update_id == 3
