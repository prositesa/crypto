"""H1r: E % 1000 of mark rows by (source, host/stream kind, venue tag)."""
import collections, json, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed
c = collections.Counter()
lag = collections.defaultdict(list)
for fr in all_timed():
    t = fr.text
    if '"markPriceUpdate"' not in t or not t.startswith('{"stream"'):
        continue
    doc = json.loads(t)
    rows = doc["data"] if isinstance(doc["data"], list) else [doc["data"]]
    kind = "arr" if isinstance(doc["data"], list) else "sym"
    for r in rows:
        if r.get("s") in ("BTCUSD_PERP", "ETHUSD_PERP", "BTCUSDT"):
            c[(fr.src, fr.host, kind, r["s"], r["E"] % 1000)] += 1
            if fr.r_ns:
                lag[(fr.src, fr.host, kind, r["s"])].append(fr.r_ns / 1e6 - r["E"])
for k, v in sorted(c.items()):
    print(k, v)
for k, v in sorted(lag.items()):
    v.sort()
    print("arrival-E ms", k, "n", len(v), "min", round(v[0]), "med", round(v[len(v)//2]), "max", round(v[-1]))
