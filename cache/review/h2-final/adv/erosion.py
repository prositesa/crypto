import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay import all_sources, to_delta, to_snapshot
from trader_domain import order_book as ob
for src in all_sources():
    if src["name"] not in ("w7:BTCUSDT", "c2.log:BTCUSDT", "w7:XAUUSDT", "c3.log:BTCUSD_PERP", "w7:BTCUSDT_261225"):
        continue
    rej = []
    deltas = [to_delta(d, rej) for _, d in src["events"]]
    recv = [t for t, _ in src["events"]]
    label, body, limit, t = src["snaps"][0]
    snap = to_snapshot(body, limit)
    real = ob.LocalOrderBook(src["symbol"], 100000, 10)
    k = sum(1 for x in recv if t is not None and x < t)
    for d in deltas[:k]: real.buffer(d)
    real.load_snapshot(snap)
    t0 = recv[k]
    rows = []
    for i in range(k, len(deltas)):
        d = deltas[i]
        (real.buffer if real.state.value in ("BUFFERING","EMPTY","STALE_SNAPSHOT") else real.apply)(d)
        if real.state.value == "SYNCED" and (i - k) % 80 == 0:
            v = real.view(None)
            rows.append(((recv[i]-t0)/1e9, float(real.top().bid), len(v.bids), len(v.asks), v.known_depth_bps_bid, v.known_depth_bps_ask))
    print(src["name"], "levels at start: bids", len(snap.bids), "asks", len(snap.asks))
    for r in rows[:: max(1, len(rows)//6)]:
        print("   t=%5.1fs bid=%10.2f bidlevels=%4d asklevels=%4d known_bps bid=%s ask=%s" % (r[0], r[1], r[2], r[3], None if r[4] is None else round(r[4],2), None if r[5] is None else round(r[5],2)))
