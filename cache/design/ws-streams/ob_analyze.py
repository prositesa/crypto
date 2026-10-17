import gzip, json, os, sys, statistics
from decimal import Decimal
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in gzip.open(f"{HERE}/w7_orderbook.jsonl.gz", "rt", encoding="utf-8")]
meta = json.load(open(f"{HERE}/w7_orderbook.meta.json"))
t0 = meta["t0_wall_ns"]
SYMS = {"BTCUSDT": "btcusdt@depth@100ms", "ATOMUSDT": "atomusdt@depth@100ms", "XAUUSDT": "xauusdt@depth@100ms", "BTCUSDT_261225": "btcusdt_261225@depth@100ms"}
ev = {s: [] for s in SYMS}
for r in rows:
    m = json.loads(r["m"])
    if "stream" not in m:
        continue
    for s, st in SYMS.items():
        if m["stream"] == st:
            d = m["data"]
            ev[s].append({"r": r["r"], "n": r["n"], "E": d["E"], "T": d["T"], "U": d["U"], "u": d["u"], "pu": d["pu"], "b": d["b"], "a": d["a"], "s": d["s"]})

print("=== chain continuity (pu == previous u) per symbol")
for s, L in ev.items():
    bad = [(i, L[i - 1]["u"], L[i]["pu"]) for i in range(1, len(L)) if L[i]["pu"] != L[i - 1]["u"]]
    spans = [e["u"] - e["U"] + 1 for e in L[1:]]
    gaps = [L[i]["U"] - L[i - 1]["u"] - 1 for i in range(1, len(L))]
    neg = sum(1 for g in gaps if g < 0)
    print(f"{s}: events={len(L)} chain_breaks={len(bad)} first_event(U,u,pu)=({L[0]['U']},{L[0]['u']},{L[0]['pu']}) span_ids median={statistics.median(spans)} max={max(spans)}; gap U-prev.u-1: min={min(gaps)} median={statistics.median(gaps)} max={max(gaps)} zero-gap share={sum(1 for g in gaps if g==0)/len(gaps):.2f} neg={neg}")
    # U <= u check and E,T
    print(f"    U<=u all: {all(e['U']<=e['u'] for e in L)}; E-T ms: min={min(e['E']-e['T'] for e in L)} median={statistics.median(e['E']-e['T'] for e in L)} max={max(e['E']-e['T'] for e in L)}; empty b&a events: {sum(1 for e in L if not e['b'] and not e['a'])}; gap between events (ms) median={statistics.median((L[i]['r']-L[i-1]['r'])/1e6 for i in range(1,len(L))):.0f}")
    if bad[:3]:
        print("    breaks:", bad[:5])


def load_snap(sym, tag):
    f = f"{HERE}/ob_snap_{sym}_{tag}.json"
    rec = json.load(open(f))
    body = json.loads(rec["body"])
    return rec, body


def to_book(levels):
    return {Decimal(p): Decimal(q) for p, q in levels}


print("\n=== snapshot alignment")
for s in SYMS:
    for tag in ("a", "b"):
        rec, body = load_snap(s, tag)
        Lid = body["lastUpdateId"]
        L = ev[s]
        # events received before snapshot response complete / before request start
        buf_before_req = [e for e in L if e["r"] < rec["t0"]]
        buf_before_resp = [e for e in L if e["r"] < rec["t1"]]
        # futures rule: first event with U <= L <= u (after dropping u < L)
        kept = [e for e in L if e["u"] >= Lid]
        fut = next((e for e in kept if e["U"] <= Lid), None)
        spot = next((e for e in L if e["U"] <= Lid + 1 <= e["u"]), None)
        first_ge = kept[0] if kept else None
        # position of snapshot id relative to events
        dropped = [e for e in L if e["u"] < Lid]
        straddle = [e for e in L if e["U"] <= Lid <= e["u"]]
        in_gap = not straddle
        info = f"{s}/{tag}: L={Lid} snapE={body.get('E')} snapT={body.get('T')} req_rtt_ms={(rec['t1']-rec['t0'])/1e6:.0f}; events total={len(L)} before_req={len(buf_before_req)} before_resp={len(buf_before_resp)} dropped(u<L)={len(dropped)} straddling(U<=L<=u)={len(straddle)}"
        print(info)
        if fut:
            i = L.index(fut)
            print(f"    futures-rule first event idx={i} U={fut['U']} u={fut['u']} pu={fut['pu']} (L-U={Lid-fut['U']}, u-L={fut['u']-Lid}); received_at_rel={(fut['r']-t0)/1e9:.2f}s resp_at_rel={(rec['t1']-t0)/1e9:.2f}s arrived_before_resp={fut['r']<rec['t1']}")
        else:
            print(f"    futures-rule: NO straddling event; first event with u>=L: {None if not first_ge else (first_ge['U'], first_ge['u'], first_ge['pu'])}; L in gap between prev.u={dropped[-1]['u'] if dropped else None} and next.U={first_ge['U'] if first_ge else None}")
        if spot:
            print(f"    spot-rule (U<=L+1<=u) event idx={L.index(spot)} U={spot['U']} u={spot['u']} same_as_futures={spot is fut}")
        else:
            print("    spot-rule: NO event")

print("\n=== replay local book from snapshot a, compare with snapshot b (top levels)")
for s in SYMS:
    ra, ba = load_snap(s, "a")
    rb, bb = load_snap(s, "b")
    La = ba["lastUpdateId"]
    Lb = bb["lastUpdateId"]
    L = ev[s]
    bids = to_book(ba["bids"])
    asks = to_book(ba["asks"])
    kept = [e for e in L if e["u"] >= La]
    started = False
    prev_u = None
    applied = 0
    resync_needed = False
    for e in kept:
        if not started:
            if e["U"] <= La:
                started = True
            else:
                # snapshot in a gap or older: use first event with u>=La (relaxed)
                started = True
                print(f"  {s}: relaxed start (U={e['U']} > L={La}); gap={e['U']-La}")
        else:
            if e["pu"] != prev_u:
                print(f"  {s}: GAP at event U={e['U']} pu={e['pu']} prev_u={prev_u}")
                resync_needed = True
                break
        for p, q in e["b"]:
            p, q = Decimal(p), Decimal(q)
            if q == 0:
                bids.pop(p, None)
            else:
                bids[p] = q
        for p, q in e["a"]:
            p, q = Decimal(p), Decimal(q)
            if q == 0:
                asks.pop(p, None)
            else:
                asks[p] = q
        prev_u = e["u"]
        applied += 1
        if e["u"] >= Lb:
            break
    # compare to snapshot b
    sb = to_book(bb["bids"])
    sa = to_book(bb["asks"])
    last_e_u = prev_u
    # compare top 100 levels each side (snapshot depth is 1000 levels per side)
    top_b = sorted(bids, reverse=True)[:100]
    top_a = sorted(asks)[:100]
    mism_b = [p for p in top_b if sb.get(p) != bids[p]]
    mism_a = [p for p in top_a if sa.get(p) != asks[p]]
    miss_b = [p for p in sorted(sb, reverse=True)[:100] if p not in bids]
    miss_a = [p for p in sorted(sa)[:100] if p not in asks]
    print(f"{s}: applied {applied} events from L_a={La} to local u={last_e_u} (snapshot b L_b={Lb}, diff u-Lb={None if last_e_u is None else last_e_u-Lb}); top100 mismatches bids={len(mism_b)} asks={len(mism_a)}; levels in snap b missing locally bids={len(miss_b)} asks={len(miss_a)}; best local bid/ask={max(bids)}/{min(asks)} snap b best={max(sb)}/{min(sa)}; crossed={max(bids)>=min(asks)}")
    if mism_b[:3] or mism_a[:3]:
        print("    sample mismatch:", [(str(p), str(bids[p]), str(sb.get(p))) for p in mism_b[:3]], [(str(p), str(asks[p]), str(sa.get(p))) for p in mism_a[:3]])
