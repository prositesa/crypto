import json
from decimal import Decimal
from pathlib import Path

from trader_domain.order_book import (
    BookSide,
    BookState,
    DepthDelta,
    DepthSnapshot,
    LocalOrderBook,
    depth_within,
    walk_book,
)

DATA = Path("C:/Users/NSDAA/CRYPTO/tests/unit/domain/data")


def levels(raw):
    return tuple((Decimal(p), Decimal(q)) for p, q in raw)


def delta(d):
    return DepthDelta(
        symbol=d["s"],
        first_id=d["U"],
        last_id=d["u"],
        prev_id=d["pu"],
        event_ms=d["E"],
        tx_ms=d["T"],
        bids=levels(d["b"]),
        asks=levels(d["a"]),
    )


def snapshot(fx):
    s = fx["snapshot"]
    return DepthSnapshot(
        last_update_id=s["lastUpdateId"],
        event_ms=s["E"],
        tx_ms=s["T"],
        bids=levels(s["bids"]),
        asks=levels(s["asks"]),
        requested_limit=fx["requested_limit"],
    )


for path in sorted(DATA.glob("ob_*.json")):
    fx = json.load(open(path, encoding="utf-8"))
    deltas = [delta(d) for d in fx["events"]]
    book = LocalOrderBook(fx["symbol"], 1000, 10)
    k = fx["snapshot_after_events"]
    for d in deltas[:k]:
        book.buffer(d)
    out = book.load_snapshot(snapshot(fx))
    res = []
    for d in deltas[k:]:
        res.append(book.apply(d).value)
    print(path.name, "k=", k, "events=", len(deltas), "->", out.value, book.state.value, set(res))
    c = book.counters
    print("   ", {k_: v for k_, v in vars(c).items() if v} if hasattr(c, "__dict__") else c)
    view = book.view(None)
    if view:
        print("   known depth bid/ask bps", view.known_depth_bps_bid, view.known_depth_bps_ask, view.complete_bid, view.complete_ask)
    if "next_snapshot" in fx and book.state is BookState.SYNCED:
        nxt = fx["next_snapshot"]
        top = book.view(100)
        want_b = levels(nxt["bids"])[:100]
        want_a = levels(nxt["asks"])[:100]
        print("   equal top100:", top.bids == want_b, top.asks == want_a, book.last_update_id == nxt["lastUpdateId"])
