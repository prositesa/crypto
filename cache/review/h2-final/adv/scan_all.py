"""Scan EVERY captured depthUpdate under .cache/design: constructor acceptance and chain properties."""
import gzip, json, glob, os, sys, collections
from decimal import Decimal
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trader_domain import order_book as ob
D = Decimal
ROOT = "C:/Users/NSDAA/CRYPTO/.cache/design"

def opener(p):
    return gzip.open(p, "rt", encoding="utf-8") if p.endswith(".gz") else open(p, encoding="utf-8", errors="replace")

per_stream = collections.defaultdict(list)   # (file, stream) -> list of data dicts (full or summary)
for p in glob.glob(ROOT + "/**/*", recursive=True):
    if os.path.isdir(p) or p.endswith((".py", ".pyc", ".md", ".txt", ".yaml")) or p.endswith("PHASE3-PLAN.md"):
        continue
    rel = os.path.relpath(p, ROOT).replace("\\", "/")
    try:
        with opener(p) as f:
            for line in f:
                if "depthUpdate" not in line:
                    continue
                if line.startswith("#"):
                    continue
                data = None; stream = "raw"
                s = line.strip()
                if s.startswith("{"):
                    r = json.loads(s)
                    if "m" in r and isinstance(r["m"], str):
                        m = json.loads(r["m"]); stream = m.get("stream", "raw"); data = m.get("data", m)
                    elif "text" in r:
                        m = json.loads(r["text"]); stream = m.get("stream", "raw"); data = m.get("data", m)
                    elif r.get("kind") == "msg":
                        stream = r.get("st", "raw"); data = r
                    elif "e" in r and r.get("e") == "depthUpdate":
                        data = r
                    elif "stream" in r:
                        stream = r["stream"]; data = r["data"]
                elif "\t" in s:
                    ts, _, frame = s.partition("\t")
                    m = json.loads(frame); stream = m.get("stream", "raw"); data = m.get("data", m)
                if data is None or data.get("e") != "depthUpdate":
                    continue
                per_stream[(rel, stream, data["s"])].append(data)
    except (json.JSONDecodeError, KeyError, UnicodeDecodeError):
        continue

tot = collections.Counter()
rows = []
for (rel, stream, sym), evs in sorted(per_stream.items()):
    partial = "depth5" in stream or "depth10" in stream or "depth20" in stream
    n = len(evs)
    bad_order = sum(1 for e in evs if e["U"] > e["u"])
    bad_pu = sum(1 for e in evs if e["pu"] >= e["U"])
    chain = sum(1 for i in range(1, n) if evs[i]["pu"] != evs[i - 1]["u"])
    eq1 = sum(1 for i in range(1, n) if evs[i]["U"] == evs[i - 1]["u"] + 1)
    rej = 0; why = collections.Counter()
    if "b" in evs[0] and "a" in evs[0] and not partial:
        for e in evs:
            try:
                ob.DepthDelta(e["s"], e["U"], e["u"], e["pu"], e["E"], e["T"],
                              tuple((D(p), D(q)) for p, q in e["b"]), tuple((D(p), D(q)) for p, q in e["a"]))
            except ValueError as exc:
                rej += 1; why[str(exc)] += 1
        full = True
    else:
        full = False
    rows.append((rel, stream, sym, n, partial, full, bad_order, bad_pu, chain, eq1, rej, dict(why)))
    if not partial:
        tot["events"] += n; tot["chain_breaks"] += chain; tot["bad_order"] += bad_order; tot["bad_pu"] += bad_pu; tot["rejected"] += rej; tot["U==prev_u+1"] += eq1
        tot["full_events_checked"] += n if full else 0
for r in rows:
    print("%-58s %-32s %-16s n=%5d %s %s U>u=%d pu>=U=%d chain_breaks=%d U==pu+1=%d rejected=%d %s" % (
        r[0][:58], r[1][:32], r[2][:16], r[3], "PARTIAL" if r[4] else "diff   ", "full" if r[5] else "summary", r[6], r[7], r[8], r[9], r[10], r[11]))
print(dict(tot))
