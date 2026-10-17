import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from decimal import Decimal as D
from replay import all_sources, to_delta, to_snapshot
from trader_domain import order_book as ob

# 1. snapshot built around the constructor
snap = ob.DepthSnapshot(100, 1, 1, ((D(10), D(1)), (D(9), D(1))), ((D(11), D(1)), (D(12), D(1))), None)
for field, value in (("last_update_id", "x"), ("last_update_id", -5), ("last_update_id", 10**30)):
    s = ob.DepthSnapshot(100, 1, 1, snap.bids, snap.asks, None)
    object.__setattr__(s, field, value)
    b = ob.LocalOrderBook("X", 10, 1)
    try:
        r = b.load_snapshot(s)
        print("snapshot", field, repr(value), "->", r.value, b.state.value, b.last_update_id)
    except Exception as exc:
        print("snapshot", field, repr(value), "-> RAISED", type(exc).__name__, exc)
s = ob.DepthSnapshot(100, 1, 1, snap.bids, snap.asks, None)
object.__setattr__(s, "bids", ((D(9), D(1)), (D(10), D(1))))   # ascending bids: wrong order
b = ob.LocalOrderBook("X", 10, 1)
print("snapshot unordered bids ->", b.load_snapshot(s).value, b.state.value, "best bid", b._bids.best() if b._bids.prices else None)

# 2. limit vs min_levels
def book_with(limit, min_levels):
    bids = tuple((D(10000 - i), D(1)) for i in range(limit)); asks = tuple((D(10001 + i), D(1)) for i in range(limit))
    b = ob.LocalOrderBook("X", 10, min_levels)
    out = b.load_snapshot(ob.DepthSnapshot(1, 1, 1, bids, asks, limit))
    return b, out
for limit, ml in ((5, 10), (10, 10), (20, 10), (1000, 10)):
    b, out = book_with(limit, ml)
    res = "load " + out.value
    if out.value == "SEEDED":
        r = b.apply(ob.DepthDelta("X", 2, 2, 1, 1, 1, ((D(10000), D(0)),), ()))
        res += f"; one best-bid removal -> {r.value}, state {b.state.value}"
    print(f"limit={limit} min_levels={ml}: {res}")

# 3. requested_limit forgotten on thin real books
for src in all_sources():
    if src["name"] not in ("c2.log:NAVERUSDT", "c8:USDBRLUSDT", "w7:BTCUSDT_261225", "c2.log:NVDAUSDT"):
        continue
    rej = []
    deltas = [to_delta(d, rej) for _, d in src["events"]]
    label, body, limit, t = src["snaps"][0]
    for lim in (limit, None):
        snapshot = to_snapshot(body, lim)
        b = ob.LocalOrderBook(src["symbol"], 100000, 10)
        for d in deltas[:3]: b.buffer(d)
        b.load_snapshot(snapshot)
        for d in deltas[3:]:
            (b.buffer if b.state.value in ("BUFFERING","EMPTY","STALE_SNAPSHOT") else b.apply)(d)
        v = b.view(None)
        c = b.counters
        print(f"{src['name']:22} requested_limit={lim}: bids {len(snapshot.bids)} asks {len(snapshot.asks)} state={b.state.value} beyond_frontier={c.levels_beyond_frontier} complete_bid={v.complete_bid if v else None} complete_ask={v.complete_ask if v else None}")
