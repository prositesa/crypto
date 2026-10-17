import json, collections, bisect, statistics
from decimal import Decimal
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c3.jsonl", encoding="utf-8")]
snaps = {r["sym"]: r for r in recs if r["kind"]=="snapshot"}
msgs = [r for r in recs if r["kind"]=="msg"]
print({s:(v["lastUpdateId"], v["rest"]["rtt_ms"], v["rest"]["used_weight_1m"]) for s,v in snaps.items()})
for sym in ("BTCUSDT","ETHUSDT","NETUSDT","PUNDIXUSDT"):
    ev = [m for m in msgs if m["st"]==f"{sym.lower()}@depth@100ms" or m["st"]==f"{sym.lower()}@depth@500ms"]
    bt = [m for m in msgs if m["st"]==f"{sym.lower()}@bookTicker"]
    snapj = json.load(open(D+f"snap_c3_{sym}.json", encoding="utf-8")) if sym in snaps else None
    if snapj is None:
        print(sym, "no snapshot (ETH) - skip book test; events", len(ev)); continue
    L = snapj["lastUpdateId"]
    bids = {Decimal(p): Decimal(q) for p,q in snapj["bids"]}
    asks = {Decimal(p): Decimal(q) for p,q in snapj["asks"]}
    # drop u < L ; first must satisfy U<=L<=u
    i0 = next((i for i,m in enumerate(ev) if m["u"] >= L), None)
    first = ev[i0]
    ok_first = first["U"] <= L <= first["u"]
    print(f"{sym}: snapshot L={L} events={len(ev)} dropped(u<L)={i0} first applied U={first['U']} u={first['u']} first-cond-ok={ok_first} (events dropped before first: {i0})")
    if not ok_first:
        print("   first event does NOT straddle L; first.U > L by", first['U']-L if first['U']>L else None)
    book_states = []   # (u, best_bid, best_ask)
    prev_u = None; breaks = 0; crossed = 0; neg = 0; zero_removed_unknown = 0
    for m in ev[i0:]:
        if prev_u is not None and m["pu"] != prev_u: breaks += 1
        prev_u = m["u"]
        for p,q in m["b"]:
            p=Decimal(p); q=Decimal(q)
            if q < 0: neg += 1
            if q == 0:
                if p not in bids: zero_removed_unknown += 1
                bids.pop(p, None)
            else: bids[p]=q
        for p,q in m["a"]:
            p=Decimal(p); q=Decimal(q)
            if q < 0: neg += 1
            if q == 0:
                if p not in asks: zero_removed_unknown += 1
                asks.pop(p, None)
            else: asks[p]=q
        bb = max(bids); ba = min(asks)
        if bb >= ba: crossed += 1
        book_states.append((m["u"], m["U"], bb, ba, len(bids), len(asks)))
    print(f"   applied {len(book_states)} events: pu breaks={breaks}, crossed states={crossed}, negative qty={neg}, removals of unknown level={zero_removed_unknown}, final levels bid/ask={book_states[-1][4]}/{book_states[-1][5]}")
    # bookTicker equality
    us = [s[0] for s in book_states]
    match_a = tot = 0; mism = []
    for b in bt:
        X = b["u"]
        if X < us[0]: continue
        j = bisect.bisect_right(us, X) - 1   # last event with u <= X
        if j < 0: continue
        st = book_states[j]
        tot += 1
        if Decimal(b["b"]) == st[2] and Decimal(b["a"]) == st[3]: match_a += 1
        else: mism.append((X, st[0], b["b"], str(st[2]), b["a"], str(st[3])))
    # policy b: state after the first event with u >= X
    match_b = 0
    for b in bt:
        X = b["u"]
        if X < us[0]: continue
        j = bisect.bisect_left(us, X)
        if j >= len(us): continue
        st = book_states[j]
        if Decimal(b["b"]) == st[2] and Decimal(b["a"]) == st[3]: match_b += 1
    print(f"   bookTicker msgs {len(bt)}; compared {tot}; match with state(last event u<=X) {match_a} ({100*match_a/max(tot,1):.1f}%), with state(first event u>=X) {match_b} ({100*match_b/max(tot,1):.1f}%)")
    print("   sample mismatches (X, event_u, bt_bid, local_bid, bt_ask, local_ask):", mism[:3])
    # top-of-book is stale how long? time since last depth event vs time since last bookTicker
