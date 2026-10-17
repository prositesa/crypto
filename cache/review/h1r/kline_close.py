"""H1r: delay of the closing kline frame (x=true) after the bar's close time, per capture/host."""
import collections, json, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed
from replay import synthesize
d = collections.defaultdict(list)
missing = collections.Counter()
seen_open = collections.defaultdict(set)
closed = collections.defaultdict(set)
for fr in all_timed():
    t = fr.text
    if '"kline"' not in t or not fr.r_ns:
        continue
    if not t.startswith('{"stream"'):
        w = synthesize(t)
        if w is None:
            continue
        t = w
    doc = json.loads(t)
    data = doc["data"]
    if not isinstance(data, dict) or data.get("e") != "kline":
        continue
    k = data["k"]
    key = (fr.src, fr.host, data["s"], k["i"])
    seen_open[key].add(k["t"])
    if k["x"]:
        closed[key].add(k["t"])
        d[(fr.host, k["i"])].append(fr.r_ns / 1e6 - k["T"])
for key, vals in sorted(d.items()):
    vals.sort()
    print(key, "n", len(vals), "min ms", round(vals[0]), "median", round(vals[len(vals)//2]), "max", round(vals[-1]))
# bars that were seen open, later superseded by the next bar, but never closed in the capture
for key in seen_open:
    opens = sorted(seen_open[key])
    for a, b in zip(opens, opens[1:]):
        if a not in closed[key]:
            missing[key[:2]] += 1
print("bars superseded without an x=true frame:", dict(missing))
