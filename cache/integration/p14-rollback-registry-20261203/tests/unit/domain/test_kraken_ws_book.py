"""KR5: per-product continuity, exact absolute levels and full-depth view safety."""

from dataclasses import replace
from decimal import Decimal, localcontext
from typing import Any

import pytest

from trader_domain.order_book import MAX_LEVELS_PER_SIDE, BookView
from trader_domain.ws_book import (
    BookSyncState,
    KrakenBookFrame,
    KrakenBookSync,
    KrakenFrameKind,
    Resync,
    ResyncReason,
)

D = Decimal
BIDS = ((D("100"), D("2")), (D("99"), D("3")))
ASKS = ((D("101"), D("4")), (D("102"), D("5")))


def snapshot(product: str = "PF_XBTUSD", seq: int = 10, **changes: Any) -> KrakenBookFrame:
    return replace(
        KrakenBookFrame(product, KrakenFrameKind.SNAPSHOT, seq, 1000, BIDS, ASKS), **changes
    )


def delta(
    seq: int,
    *,
    product: str = "PF_XBTUSD",
    buy: bool = True,
    price: str = "100",
    qty: str = "6",
    ts: int = 1001,
) -> KrakenBookFrame:
    levels = ((D(price), D(qty)),)
    return KrakenBookFrame(
        product, KrakenFrameKind.DELTA, seq, ts, levels if buy else (), () if buy else levels
    )


def test_interleaved_products_keep_independent_sequence_and_absolute_quantities() -> None:
    bitcoin, ether = KrakenBookSync("PF_XBTUSD"), KrakenBookSync("PF_ETHUSD")
    assert isinstance(bitcoin.apply(snapshot()), BookView)
    assert isinstance(ether.apply(snapshot("PF_ETHUSD", 800)), BookView)
    for sync, frame in (
        (bitcoin, delta(11)),
        (ether, delta(801, product="PF_ETHUSD")),
        (bitcoin, delta(12, qty="8")),
        (ether, delta(802, product="PF_ETHUSD", qty="9")),
    ):
        assert isinstance(sync.apply(frame), BookView)
    left, right = bitcoin.view(), ether.view()
    assert left is not None
    assert right is not None
    assert left.bids[0] == (D("100"), D("8"))
    assert right.bids[0] == (D("100"), D("9"))
    assert left.last_update_id == 12
    assert right.last_update_id == 802
    assert bitcoin.counters.deltas == ether.counters.deltas == 2


def test_buy_sell_zero_delete_and_snapshot_replace_never_accumulate_old_levels() -> None:
    sync = KrakenBookSync("PF_XBTUSD")
    sync.apply(snapshot())
    assert isinstance(sync.apply(delta(11, qty="0")), BookView)
    view = sync.apply(delta(12, buy=False, price="101", qty="0", ts=1002))
    assert isinstance(view, BookView)
    assert view.bids == ((D("99"), D("3")),)
    assert view.asks == ((D("102"), D("5")),)
    assert sync.last_confirmed_ms == 1002
    installed = sync.apply(
        snapshot(seq=1, bids=((D("90"), D("7")),), asks=((D("110"), D("8")),), ts_ms=2000)
    )
    assert isinstance(installed, BookView)
    assert installed.bids == ((D("90"), D("7")),)
    assert installed.asks == ((D("110"), D("8")),)
    assert installed.last_update_id == 1
    assert sync.last_confirmed_ms == 2000


@pytest.mark.parametrize(
    ("seq", "reason"),
    [
        (12, ResyncReason.SEQUENCE_GAP),
        (10, ResyncReason.NOT_INCREASING),
        (9, ResyncReason.NOT_INCREASING),
    ],
)
def test_gap_duplicate_and_old_frame_withdraw_until_snapshot(
    seq: int, reason: ResyncReason
) -> None:
    sync = KrakenBookSync("PF_XBTUSD")
    sync.apply(snapshot())
    result = sync.apply(delta(seq))
    assert isinstance(result, Resync)
    assert result.reason is reason
    assert result.resubscribe
    assert sync.state is BookSyncState.GAP
    assert sync.view() is None
    assert sync.last_update_id is None
    assert sync.last_confirmed_ms == 1000
    waiting = sync.apply(delta(20))
    assert isinstance(waiting, Resync)
    assert waiting.reason is ResyncReason.AWAITING_SNAPSHOT
    assert not waiting.resubscribe
    assert isinstance(sync.apply(snapshot(seq=50)), BookView)
    assert isinstance(sync.apply(delta(51)), BookView)
    assert sync.counters.resyncs[reason] == 1


def test_reset_retains_last_proven_time_and_wrong_product_cannot_rewrite_current_book() -> None:
    sync = KrakenBookSync("PF_XBTUSD")
    first = sync.apply(delta(11))
    assert isinstance(first, Resync)
    assert not first.resubscribe
    sync.apply(snapshot())
    sync.reset()
    assert sync.state is BookSyncState.RESET_PENDING
    assert sync.view() is None
    assert sync.last_confirmed_ms == 1000
    assert sync.counters.resets == 1
    sync.apply(snapshot())
    result = sync.apply(delta(11, product="PF_ETHUSD"))
    assert isinstance(result, Resync)
    assert result.reason is ResyncReason.WRONG_STREAM
    assert sync.view() is None
    assert sync.last_confirmed_ms == 1000


@pytest.mark.parametrize(
    ("bids", "asks", "reason"),
    [
        ((), ASKS, ResyncReason.EMPTY_SIDE),
        (BIDS, (), ResyncReason.EMPTY_SIDE),
        (BIDS, ((D("100"), D("1")),), ResyncReason.CROSSED),
        (BIDS, ((D("99"), D("1")),), ResyncReason.CROSSED),
    ],
)
def test_bad_snapshot_reports_empty_locked_or_crossed_immediately(
    bids: Any,
    asks: Any,
    reason: ResyncReason,
) -> None:
    sync = KrakenBookSync("PF_XBTUSD")
    result = sync.apply(snapshot(bids=bids, asks=asks))
    assert isinstance(result, Resync)
    assert result.reason is reason
    assert not result.resubscribe
    assert sync.view() is None
    assert sync.last_confirmed_ms is None


def test_bad_delta_cross_empty_and_unknown_delete_never_leave_a_view() -> None:
    for frame, reason, initial in (
        (delta(11, price="101"), ResyncReason.CROSSED, snapshot()),
        (delta(11, qty="0"), ResyncReason.EMPTY_SIDE, snapshot(bids=BIDS[:1])),
        (delta(11, price="98", qty="0"), ResyncReason.UNKNOWN_LEVEL, snapshot()),
    ):
        sync = KrakenBookSync("PF_XBTUSD")
        sync.apply(initial)
        result = sync.apply(frame)
        assert isinstance(result, Resync)
        assert result.reason is reason
        assert result.resubscribe
        assert sync.view() is None
        assert sync.last_confirmed_ms == 1000


@pytest.mark.parametrize(
    "change",
    [
        {"seq": True},
        {"seq": -1},
        {"seq": 2**63},
        {"ts_ms": True},
        {"ts_ms": -1},
        {"product_id": ""},
        {"product_id": "PF_ XBT"},
        {"kind": "book_snapshot"},
        {"bids": [(D("100"), D("1"))]},
        {"bids": ((100.0, D("1")),)},
        {"bids": ((D("NaN"), D("1")),)},
        {"asks": ((D("Infinity"), D("1")),)},
        {"bids": ((D("0"), D("1")),)},
        {"bids": ((D("100"), D("0")),)},
        {"bids": ((D("100"), D("-1")),)},
        {"bids": (BIDS[0], BIDS[0])},
        {"bids": tuple(reversed(BIDS))},
        {"asks": tuple(reversed(ASKS))},
    ],
)
def test_malformed_frame_is_refused_at_construction(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"seq|ts_ms|product_id|kind|bids|asks"):
        snapshot(**change)


def test_delta_has_one_level_and_constructor_bypass_is_rechecked_before_use() -> None:
    for bids, asks in (((), ()), (BIDS, ()), (BIDS[:1], ASKS[:1])):
        with pytest.raises(ValueError, match="exactly one"):
            KrakenBookFrame("PF_XBTUSD", KrakenFrameKind.DELTA, 11, 1001, bids, asks)
    bad = delta(11)
    object.__setattr__(bad, "seq", True)
    sync = KrakenBookSync("PF_XBTUSD")
    sync.apply(snapshot())
    result = sync.apply(bad)
    assert isinstance(result, Resync)
    assert result.reason is ResyncReason.INVALID_FRAME
    assert sync.view() is None
    result = sync.apply(None)  # type: ignore[arg-type]
    assert isinstance(result, Resync)
    assert result.reason is ResyncReason.INVALID_FRAME


def test_full_depth_at_resource_bound_is_complete_but_a_cut_view_has_frontiers() -> None:
    count = MAX_LEVELS_PER_SIDE
    bids = tuple((D(price), D(1)) for price in range(count, 0, -1))
    asks = tuple((D(price), D(1)) for price in range(count + 2, 2 * count + 2))
    sync = KrakenBookSync("PF_XBTUSD")
    view = sync.apply(snapshot(bids=bids, asks=asks))
    assert isinstance(view, BookView)
    assert view.complete_bid
    assert view.complete_ask
    assert view.bid_frontier is None
    assert view.ask_frontier is None
    cut = sync.view(2)
    assert cut is not None
    assert len(cut.bids) == len(cut.asks) == 2
    assert not cut.complete_bid
    assert not cut.complete_ask
    assert cut.bid_frontier == bids[1][0]
    assert cut.ask_frontier == asks[1][0]
    too_many = sync.apply(delta(11, price=str(count + 1)))
    assert isinstance(too_many, Resync)
    assert too_many.reason is ResyncReason.OVER_DEPTH
    assert sync.view() is None
    with pytest.raises(ValueError, match="bids holds more than"):
        snapshot(bids=(*bids, (D("0.5"), D("1"))))


def test_decimal_precision_and_input_immutability_survive_tiny_ambient_context() -> None:
    bid, ask = D("0.123456789012345678901"), D("0.123456789012345678902")
    quantity = D("123456.789012345678901")
    frame = snapshot(bids=((bid, quantity),), asks=((ask, quantity),))
    sync = KrakenBookSync("PF_XBTUSD")
    with localcontext() as ctx:
        ctx.prec = 2
        view = sync.apply(frame)
        assert isinstance(view, BookView)
        assert view.bids == ((bid, quantity),)
        assert view.asks == ((ask, quantity),)
    assert frame.bids == ((bid, quantity),)
    assert sync.counters.snapshots == 1
    assert sync.counters.deltas == 0
