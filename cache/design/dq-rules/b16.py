import json, collections
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c8.jsonl", encoding="utf-8")]
snaps = {r["sym"]: r for r in recs if r["kind"]=="snapshot"}
msgs = [r for r in recs if r["kind"]=="msg"]
t0 = recs[0]["wall_ns"]
for sym, s in snaps.items():
    ev = [m for m in msgs if m["s"] == sym]
    L = s["lastUpdateId"]
    covering = [m for m in ev if m["U"] <= L <= m["u"]]
    after = [m for m in ev if m["u"] >= L]
    first_after = after[0] if after else None
    print(f"{sym}: L={L} snapshot answered {(s['rest']['t1_wall_ns']-t0)/1e9:.1f}s after connect; events total {len(ev)}; covering(U<=L<=u): {len(covering)}; first event with u>=L: ",
          None if first_after is None else {"U": first_after["U"], "u": first_after["u"], "pu": first_after["pu"], "pu==L": first_after["pu"]==L, "U<=L<=u": first_after["U"]<=L<=first_after["u"], "t_s": round((first_after['rw']-t0)/1e9,1)})
    pre = [m for m in ev if m["u"] < L]
    print("    events with u<L:", len(pre), "last pre-snapshot event u:", pre[-1]["u"] if pre else None, "(L - u =", (L-pre[-1]["u"]) if pre else None, ")")
