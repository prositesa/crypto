import json, bisect
from decimal import Decimal
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c3.jsonl", encoding="utf-8")]
snaps = {r["sym"]: r for r in recs if r["kind"]=="snapshot"}
msgs = [r for r in recs if r["kind"]=="msg"]
for sym in ("BTCUSDT","NETUSDT","PUNDIXUSDT"):
    ev = [m for m in msgs if m["st"] in (f"{sym.lower()}@depth@100ms", f"{sym.lower()}@depth@500ms")]
    bt = [m for m in msgs if m["st"]==f"{sym.lower()}@bookTicker"]
    bt_u = [m["u"] for m in bt]
    snapj = json.load(open(D+f"snap_c3_{sym}.json", encoding="utf-8")); L = snapj["lastUpdateId"]
    bids = {Decimal(p): Decimal(q) for p,q in snapj["bids"]}; asks = {Decimal(p): Decimal(q) for p,q in snapj["asks"]}
    i0 = next(i for i,m in enumerate(ev) if m["u"] >= L)
    ok = bad = nobt = 0; badex = []; priceonly_ok = 0
    for m in ev[i0:]:
        for side, book in ((m["b"], bids), (m["a"], asks)):
            for p,q in side:
                p=Decimal(p); q=Decimal(q)
                if q==0: book.pop(p, None)
                else: book[p]=q
        bb = max(bids); ba = min(asks)
        j = bisect.bisect_right(bt_u, m["u"]) - 1
        if j < 0: nobt += 1; continue
        b = bt[j]
        price_ok = Decimal(b["b"])==bb and Decimal(b["a"])==ba
        full_ok = price_ok and Decimal(b["B"])==bids[bb] and Decimal(b["A"])==asks[ba]
        priceonly_ok += price_ok
        if full_ok: ok += 1
        else:
            bad += 1
            if len(badex)<3: badex.append((m["u"], b["u"], b["b"], str(bb), b["B"], str(bids[bb]), b["a"], str(ba), b["A"], str(asks[ba])))
    n = ok+bad
    print(f"{sym}: events checked {n} (no bookTicker yet: {nobt}); top price+qty equal: {ok} ({100*ok/n:.1f}%); price-only equal: {priceonly_ok} ({100*priceonly_ok/n:.1f}%)")
    for e in badex: print("   mismatch (event_u, bt_u, bt_bid, loc_bid, bt_bidQ, loc_bidQ, bt_ask, loc_ask, bt_askQ, loc_askQ):", e)
