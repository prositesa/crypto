"""Property tests of the venue book syncs against a model venue and a dict oracle (task MV6).

A model venue evolves a whole book at random (more levels than the stream shows) and publishes the
WINDOW of the best ``depth`` levels per side as Bybit and OKX do (LIVE 2026-10-15, see the data
README): a snapshot of the window, then for every change the difference of two windows (new and
changed levels with their quantity, levels that left the window with quantity 0). Bybit numbers the
frames ``u``, ``u + 1``, ...; OKX chains them by ``prevSeqId`` with random ``seqId`` jumps and
sends empty heartbeats. The oracle is the model's own window, a plain dict; it never runs the code
under test. The properties: a clean stream is reproduced exactly after every frame; one lost,
repeated or swapped frame is reported at the first frame where the venue's sequence shows it (or
is harmless, an OKX heartbeat); and arbitrary frames never raise and never leave a view that breaks
the book invariants.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from hypothesis import event as label
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.order_book import BookView, Level
from trader_domain.ws_book import (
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

SYMBOL: Final = "TESTUSDT"
INST_ID: Final = "TEST-USDT-SWAP"
BID_LOW: Final = 1
BID_HIGH: Final = 120
ASK_LOW: Final = 121
ASK_HIGH: Final = 240
MAX_START_LEVELS: Final = 80
MAX_OPERATIONS: Final = 4
MAX_QUANTITY: Final = 9
MAX_START_ID: Final = 10**12
MAX_OKX_STEP: Final = 7_000
"""LIVE 2026-10-15: the books seqId stepped by 16 to 6656."""
SEED_LIMIT: Final = 2**32 - 1
HALF: Final = 0.5
REMOVE_SHARE: Final = 0.3
HEARTBEAT_SHARE: Final = 0.15
NEAR_TOUCH_SHARE: Final = 0.4
NEAR_TICKS: Final = 3
MAX_ATTEMPTS: Final = 10_000

type ModelSide = dict[int, int]
type Window = tuple[tuple[Level, ...], tuple[Level, ...]]

seeds = st.integers(min_value=0, max_value=SEED_LIMIT)
frame_counts = st.integers(min_value=3, max_value=30)
bybit_depths = st.sampled_from([1, 50])


@dataclass(frozen=True)
class BybitStream:
    frames: tuple[BybitBookFrame, ...]
    windows: tuple[Window, ...]


@dataclass(frozen=True)
class OkxStream:
    frames: tuple[OkxBookFrame, ...]
    windows: tuple[Window, ...]


def start_side(rng: random.Random, low: int, high: int) -> ModelSide:
    prices = rng.sample(range(low, high + 1), rng.randint(1, MAX_START_LEVELS))
    return {price: rng.randint(1, MAX_QUANTITY) for price in prices}


def evolve(rng: random.Random, bids: ModelSide, asks: ModelSide) -> None:
    """A few random changes; a side never becomes empty and the two ranges never cross."""
    for _ in range(rng.randint(1, MAX_OPERATIONS)):
        is_bid = rng.random() < HALF
        side, low, high = (bids, BID_LOW, BID_HIGH) if is_bid else (asks, ASK_LOW, ASK_HIGH)
        touch = max(side) if is_bid else min(side)
        if len(side) > 1 and rng.random() < REMOVE_SHARE:
            near = rng.random() < NEAR_TOUCH_SHARE
            del side[touch if near else rng.choice(sorted(side))]
        elif rng.random() < NEAR_TOUCH_SHARE:
            price = min(high, max(low, touch + rng.randint(-NEAR_TICKS, NEAR_TICKS)))
            side[price] = rng.randint(1, MAX_QUANTITY)
        else:
            side[rng.randint(low, high)] = rng.randint(1, MAX_QUANTITY)


def window_of(bids: ModelSide, asks: ModelSide, depth: int) -> Window:
    best_bids = sorted(bids, reverse=True)[:depth]
    best_asks = sorted(asks)[:depth]
    return (
        tuple((Decimal(price), Decimal(bids[price])) for price in best_bids),
        tuple((Decimal(price), Decimal(asks[price])) for price in best_asks),
    )


def difference(old: tuple[Level, ...], new: tuple[Level, ...]) -> tuple[Level, ...]:
    """What a venue sends to move one window side to the next (any order is allowed)."""
    before, after = dict(old), dict(new)
    changed = [(price, quantity) for price, quantity in new if before.get(price) != quantity]
    gone = [(price, Decimal(0)) for price in before if price not in after]
    return tuple(sorted(changed + gone))


def bybit_stream(seed: int, count: int, depth: int) -> BybitStream:
    rng = random.Random(seed)  # noqa: S311 - a model venue, not a secret
    bids, asks = start_side(rng, BID_LOW, BID_HIGH), start_side(rng, ASK_LOW, ASK_HIGH)
    update_id, ts_ms = rng.randint(1, MAX_START_ID), rng.randint(0, MAX_START_ID)
    window = window_of(bids, asks, depth)
    frames = [BybitBookFrame(SYMBOL, depth, BybitFrameKind.SNAPSHOT, update_id, ts_ms, *window)]
    windows = [window]
    for _ in range(MAX_ATTEMPTS):
        if len(frames) == count:
            break
        evolve(rng, bids, asks)
        new = window_of(bids, asks, depth)
        changes = (difference(window[0], new[0]), difference(window[1], new[1]))
        if changes == ((), ()):
            continue  # Bybit pushes only changes
        update_id += 1
        ts_ms += rng.randint(1, 100)
        frames.append(
            BybitBookFrame(SYMBOL, depth, BybitFrameKind.DELTA, update_id, ts_ms, *changes)
        )
        windows.append(new)
        window = new
    assert len(frames) == count
    return BybitStream(tuple(frames), tuple(windows))


def okx_stream(seed: int, count: int) -> OkxStream:
    rng = random.Random(seed)  # noqa: S311 - a model venue, not a secret
    bids, asks = start_side(rng, BID_LOW, BID_HIGH), start_side(rng, ASK_LOW, ASK_HIGH)
    seq_id, ts_ms = rng.randint(0, MAX_START_ID), rng.randint(0, MAX_START_ID)
    window = window_of(bids, asks, 400)
    snapshot = OkxBookFrame(
        OkxBookChannel.BOOKS, INST_ID, OkxBookAction.SNAPSHOT, seq_id, -1, ts_ms, *window
    )
    frames, windows = [snapshot], [window]
    while len(frames) < count:
        ts_ms += rng.randint(1, 100)
        if rng.random() < HEARTBEAT_SHARE:
            changes: Window = ((), ())
            previous = seq_id
        else:
            evolve(rng, bids, asks)
            new = window_of(bids, asks, 400)
            changes = (difference(window[0], new[0]), difference(window[1], new[1]))
            window = new
            previous, seq_id = seq_id, seq_id + rng.randint(1, MAX_OKX_STEP)
        frames.append(
            OkxBookFrame(
                OkxBookChannel.BOOKS,
                INST_ID,
                OkxBookAction.UPDATE,
                seq_id,
                previous,
                ts_ms,
                *changes,
            )
        )
        windows.append(window)
    return OkxStream(tuple(frames), tuple(windows))


def is_heartbeat(frame: OkxBookFrame) -> bool:
    return frame.seq_id == frame.prev_seq_id and not frame.bids and not frame.asks


def assert_window(result: BookView | Resync, window: Window, depth: int, last_id: int) -> None:
    """The view is the model window, cut at its worst price exactly when a side is full."""
    assert isinstance(result, BookView), result
    assert (result.bids, result.asks) == window
    assert result.last_update_id == last_id
    for listed, frontier in (
        (result.bids, result.bid_frontier),
        (result.asks, result.ask_frontier),
    ):
        assert frontier == (listed[-1][0] if len(listed) == depth else None)


def assert_resync(result: BookView | Resync, reason: ResyncReason) -> None:
    assert isinstance(result, Resync), result
    assert (result.reason, result.resubscribe) == (reason, True)


# --- clean streams ------------------------------------------------------------------------------


@given(seed=seeds, count=frame_counts, depth=bybit_depths)
def test_a_clean_bybit_stream_is_the_model_window_after_every_frame(
    seed: int, count: int, depth: int
) -> None:
    stream = bybit_stream(seed, count, depth)
    sync = BybitBookSync(SYMBOL, depth)
    for frame, window in zip(stream.frames, stream.windows, strict=True):
        assert_window(sync.apply(frame), window, depth, frame.update_id)
        assert sync.last_confirmed_ms == frame.ts_ms
    full = any(len(side) == depth for window in stream.windows for side in window)
    label(f"depth {depth}, a full side seen: {full}")
    assert sum(sync.counters.resyncs.values()) == 0


@given(seed=seeds, count=frame_counts)
def test_a_clean_okx_stream_is_the_model_book_after_every_frame(seed: int, count: int) -> None:
    stream = okx_stream(seed, count)
    sync = OkxBookSync(INST_ID, OkxBookChannel.BOOKS)
    for frame, window in zip(stream.frames, stream.windows, strict=True):
        assert_window(sync.apply(frame), window, 400, frame.seq_id)
        assert sync.last_confirmed_ms == frame.ts_ms
    heartbeats = sum(is_heartbeat(frame) for frame in stream.frames)
    label(f"heartbeats: {'some' if heartbeats else 'none'}")
    assert sync.counters.heartbeats >= heartbeats


# --- one fault ----------------------------------------------------------------------------------


@given(
    seed=seeds,
    count=st.integers(min_value=4, max_value=30),
    depth=bybit_depths,
    kind=st.sampled_from(["drop", "duplicate", "swap"]),
    where=st.integers(min_value=0, max_value=SEED_LIMIT),
)
def test_one_lost_repeated_or_swapped_bybit_delta_is_reported_where_it_shows(
    seed: int, count: int, depth: int, kind: str, where: int
) -> None:
    label(f"fault {kind}")
    stream = bybit_stream(seed, count, depth)
    frames, windows = stream.frames, stream.windows
    fault_at = 1 + where % (len(frames) - 2)  # a delta with another delta after it
    sync = BybitBookSync(SYMBOL, depth)
    for index in range(fault_at):
        assert_window(sync.apply(frames[index]), windows[index], depth, frames[index].update_id)
    if kind == "duplicate":
        assert isinstance(sync.apply(frames[fault_at]), BookView)
        late = frames[fault_at]
        expected = ResyncReason.NOT_INCREASING
    else:  # "drop": frame fault_at is lost; "swap": it arrives after its successor
        late = frames[fault_at + 1]
        expected = ResyncReason.SEQUENCE_GAP
    assert_resync(sync.apply(late), expected)
    for frame in frames[fault_at + 1 :]:
        waiting = sync.apply(frame)
        assert isinstance(waiting, Resync)
        assert (waiting.reason, waiting.resubscribe) == (ResyncReason.AWAITING_SNAPSHOT, False)
    final = frames[-1]
    fresh = BybitBookFrame(
        SYMBOL, depth, BybitFrameKind.SNAPSHOT, final.update_id, final.ts_ms, *windows[-1]
    )
    assert_window(sync.apply(fresh), windows[-1], depth, final.update_id)


@given(
    seed=seeds,
    count=st.integers(min_value=4, max_value=30),
    kind=st.sampled_from(["drop", "duplicate"]),
    where=st.integers(min_value=0, max_value=SEED_LIMIT),
)
def test_one_lost_or_repeated_okx_update_is_a_gap_unless_it_was_a_heartbeat(
    seed: int, count: int, kind: str, where: int
) -> None:
    stream = okx_stream(seed, count)
    frames, windows = stream.frames, stream.windows
    fault_at = 1 + where % (len(frames) - 2)
    harmless = is_heartbeat(frames[fault_at])
    label(f"fault {kind} of {'a heartbeat' if harmless else 'an update'}")
    sync = OkxBookSync(INST_ID, OkxBookChannel.BOOKS)
    for index in range(fault_at):
        assert_window(sync.apply(frames[index]), windows[index], 400, frames[index].seq_id)
    if kind == "duplicate":
        assert_window(sync.apply(frames[fault_at]), windows[fault_at], 400, frames[fault_at].seq_id)
        result = sync.apply(frames[fault_at])
        next_index = fault_at
    else:
        result = sync.apply(frames[fault_at + 1])
        next_index = fault_at + 1
    if harmless:
        assert_window(result, windows[next_index], 400, frames[next_index].seq_id)
        assert sync.state is BookSyncState.SYNCED
        return
    assert_resync(result, ResyncReason.SEQUENCE_GAP)
    assert sync.view() is None
    for frame in frames[next_index + 1 :]:
        waiting = sync.apply(frame)
        assert isinstance(waiting, Resync)
        assert (waiting.reason, waiting.resubscribe) == (ResyncReason.AWAITING_SNAPSHOT, False)
    assert sync.state is BookSyncState.GAP


# --- arbitrary frames ---------------------------------------------------------------------------

ticks = st.integers(min_value=1, max_value=12)
level_lists = st.lists(
    st.tuples(ticks, st.integers(min_value=0, max_value=3)),
    max_size=4,
    unique_by=lambda row: row[0],
)
ASK_SHIFT: Final = 10
"""Ask ticks are bid ticks plus this: the two ranges overlap on two prices, so books can cross."""
arbitrary_bybit = st.tuples(
    st.sampled_from(list(BybitFrameKind)),
    st.sampled_from([1, 1, 1, 1, 0, -1, 2]),  # the update id relative to the last one
    level_lists,
    level_lists,
)


def snapshot_side(
    rows: list[tuple[int, int]], depth: int, *, shift: int, descending: bool
) -> tuple[Level, ...]:
    """A snapshot side: best first, every quantity at least 1, at most ``depth`` levels."""
    kept = sorted((price + shift, max(quantity, 1)) for price, quantity in rows)
    if descending:
        kept.reverse()
    return tuple((Decimal(price), Decimal(quantity)) for price, quantity in kept[:depth])


def delta_side(rows: list[tuple[int, int]], *, shift: int) -> tuple[Level, ...]:
    return tuple((Decimal(price + shift), Decimal(quantity)) for price, quantity in rows)


SNAPSHOT_WINDOW_FAULTS: Final = frozenset({ResyncReason.EMPTY_SIDE, ResyncReason.CROSSED})
"""What a snapshot itself can break; the venue would send it again, so no resubscription."""


def assert_sound(
    sync: BybitBookSync, result: BookView | Resync, *, was_synced: bool, snapshot: bool
) -> None:
    """The book invariants hold for every view, and every answer matches the state."""
    if isinstance(result, BookView):
        assert sync.state is BookSyncState.SYNCED
        bids, asks = [price for price, _ in result.bids], [price for price, _ in result.asks]
        assert bids == sorted(bids, reverse=True)
        assert asks == sorted(asks)
        assert len(set(bids)) == len(bids)
        assert len(set(asks)) == len(asks)
        assert bids[0] < asks[0]
        assert all(quantity > 0 for _, quantity in result.bids + result.asks)
        assert max(len(bids), len(asks)) <= sync.depth
        assert result.last_update_id == sync.last_update_id
        return
    assert result.state is sync.state
    assert sync.last_resync is result
    in_snapshot = snapshot and result.reason in SNAPSHOT_WINDOW_FAULTS
    assert result.resubscribe is (
        result.reason is not ResyncReason.AWAITING_SNAPSHOT and not in_snapshot
    )
    if result.reason is ResyncReason.AWAITING_SNAPSHOT:
        assert not was_synced
    else:
        assert sync.state is not BookSyncState.SYNCED
    assert sync.view() is None


@given(
    depth=st.sampled_from([1, 50]),
    frames=st.lists(arbitrary_bybit, min_size=1, max_size=25),
)
def test_arbitrary_bybit_frames_never_raise_and_never_leave_a_broken_view(
    depth: int,
    frames: list[tuple[BybitFrameKind, int, list[tuple[int, int]], list[tuple[int, int]]]],
) -> None:
    sync = BybitBookSync(SYMBOL, depth)
    update_id = 5
    for kind, step, bid_rows, ask_rows in frames:
        update_id = max(0, update_id + step)
        if kind is BybitFrameKind.SNAPSHOT:
            bids = snapshot_side(bid_rows, depth, shift=0, descending=True)
            asks = snapshot_side(ask_rows, depth, shift=ASK_SHIFT, descending=False)
        else:
            bids, asks = delta_side(bid_rows, shift=0), delta_side(ask_rows, shift=ASK_SHIFT)
        was_synced = sync.state is BookSyncState.SYNCED
        result = sync.apply(BybitBookFrame(SYMBOL, depth, kind, update_id, 0, bids, asks))
        label(f"{kind.value}: {result.reason.value if isinstance(result, Resync) else 'view'}")
        assert_sound(sync, result, was_synced=was_synced, snapshot=kind is BybitFrameKind.SNAPSHOT)
