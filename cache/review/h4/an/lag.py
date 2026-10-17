import collections
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h4/an")
from load import D, files, load


def pct(v, p):
    v = sorted(v)
    n = len(v)
    k = -(-p * n // 100)
    return v[max(0, k - 1)]


rows = {}
for p in files():
    per = collections.defaultdict(list)
    for ts, stream, data in load(p):
        if not isinstance(data, dict):
            continue
        e = data.get("e")
        if e == "ARRAY":
            items = data["rows"]
            if items and isinstance(items[0], dict):
                ev = items[0].get("E")
                en = items[0].get("e")
                if ev:
                    per[f"ARR:{en}"].append(ts / 1e6 - ev)
            continue
        E = data.get("E")
        if E is None or e is None:
            continue
        key = e
        if stream and "@" in stream and key in ("bookTicker", "depthUpdate", "markPriceUpdate", "kline"):
            key = f"{e}|{stream.split('@',1)[1]}"
        if stream == "!bookTicker":
            key = "bookTicker|ALL"
        per[key].append(ts / 1e6 - E)
    name = p.replace(D + "/", "")
    for k, v in per.items():
        if len(v) >= 20:
            rows[(name, k)] = v

print(f"{'file':44s} {'stream':32s} {'n':>7s} {'min':>7s} {'p50':>7s} {'p95':>7s} {'p99':>7s} {'max':>7s}")
for (name, k), v in sorted(rows.items()):
    print(
        f"{name[-44:]:44s} {k[:32]:32s} {len(v):7d} {min(v):7.0f} {pct(v,50):7.0f} {pct(v,95):7.0f} {pct(v,99):7.0f} {max(v):7.0f}"
    )
