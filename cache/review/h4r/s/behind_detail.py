import collections, sys
sys.path.insert(0, ".")
from load import D, load
want = {("dq-rules/ws_c2.jsonl", "ETHUSDT_270326"), ("ws-streams/w1_public_ctl.jsonl.gz", "BTCUSDT_261225"), ("dq-rules/ws_c2.jsonl", "PUNDIXUSDT")}
for fn, sym in sorted(want):
    rows = []
    t0 = None
    for ts, stream, data in load(D + "/" + fn):
        if isinstance(data, dict) and data.get("e") == "bookTicker" and data.get("s") == sym:
            kind = "TH" if stream == "!bookTicker" else "RT"
            rows.append((ts / 1e6, kind, data["u"], data["T"], data["b"], data["a"]))
    rows.sort()
    t0 = rows[0][0]
    print("==", fn, sym)
    last_rt = None
    for ms, kind, u, T, b, a in rows:
        if kind == "TH":
            print(f"  {(ms-t0)/1000:7.2f}s TH u={u} T-lag={ms-T:6.0f} bid={b} ask={a}   (latest RT u={last_rt})")
        else:
            last_rt = u
    th = [r[0] for r in rows if r[1] == "TH"]
    print("  TH spacing s:", [round((b - a) / 1000, 1) for a, b in zip(th, th[1:])])
    rt = [r[0] for r in rows if r[1] == "RT"]
    print("  RT n", len(rt), "first", round((rt[0]-t0)/1000,2), "last", round((rt[-1]-t0)/1000,2))
