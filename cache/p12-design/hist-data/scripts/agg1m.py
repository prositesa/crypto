"""Aggregate the 1m kline listings: totals, symbol-months, lifetimes, survivorship split."""
import json, collections, statistics as st, sys
rows = {}
for fn in ("out/sizes_1m.jsonl", "out/sizes_1m_b.jsonl"):
    for line in open(fn, encoding="utf-8"):
        d = json.loads(line); rows[d["prefix"]] = d
print("prefixes listed", len(rows))
fx = json.load(open("live/fapi_exinfo.json", encoding="utf-8")); dx = json.load(open("live/dapi_exinfo.json", encoding="utf-8"))
status = {("um", s["symbol"]): (s["status"], s["contractType"], s.get("underlyingType")) for s in fx["symbols"]}
status.update({("cm", s["symbol"]): (s.get("contractStatus"), s["contractType"], None) for s in dx["symbols"]})
out = {}
agg = collections.defaultdict(lambda: [0, 0, 0])  # files, bytes, symbols
per_month_sizes = collections.defaultdict(list)
life = []
for p, d in rows.items():
    fam = "um" if "/um/" in p else "cm"
    sym = p.split("/")[-3]
    stt = status.get((fam, sym), ("ABSENT", None, None))
    cls = "TRADING" if stt[0] == "TRADING" else ("SETTLING" if stt[0] == "SETTLING" else ("ABSENT" if stt[0] == "ABSENT" else stt[0]))
    if cls == "TRADING" and stt[1] == "TRADIFI_PERPETUAL": cls = "TRADING_TRADFI"
    dated = "_" in sym
    key = (fam, cls, "dated" if dated else "undated")
    a = agg[key]; a[0] += d["n"]; a[1] += d["bytes"]; a[2] += 1
    months = sorted(f[0].rsplit("-", 2)[-2] + "-" + f[0].rsplit("-", 2)[-1][:2] for f in d["files"])
    for f in d["files"]:
        per_month_sizes[fam].append(f[1])
    if months:
        life.append((fam, sym, cls, months[0], months[-1], d["n"], d["bytes"]))
for k, v in sorted(agg.items()):
    print(k, "symbols", v[2], "files(months)", v[0], "GB %.3f" % (v[1] / 1e9))
tot = collections.defaultdict(lambda: [0, 0])
for k, v in agg.items():
    tot[k[0]][0] += v[0]; tot[k[0]][1] += v[1]
for fam, v in tot.items():
    print(fam, "TOTAL symbol-months", v[0], "GB %.3f" % (v[1] / 1e9), "mean per month KB %.0f" % (v[1] / v[0] / 1e3), "median KB %.0f" % (st.median(per_month_sizes[fam]) / 1e3))
# months per symbol distribution
for fam in ("um", "cm"):
    ns = sorted(l[5] for l in life if l[0] == fam)
    print(fam, "months per symbol: min", ns[0], "p25", ns[len(ns)//4], "median", ns[len(ns)//2], "p75", ns[3*len(ns)//4], "max", ns[-1])
# delisted (not TRADING) undated um: last month distribution
gone = [l for l in life if l[0] == "um" and not l[2].startswith("TRADING") and "_" not in l[1]]
print("um undated not-trading with files:", len(gone), "last-month years", sorted(collections.Counter(l[4][:4] for l in gone).items()))
print("um undated not-trading symbol-months", sum(l[5] for l in gone), "GB %.3f" % (sum(l[6] for l in gone) / 1e9))
# by start year of current trading um undated
tr = [l for l in life if l[0] == "um" and l[2].startswith("TRADING") and "_" not in l[1]]
print("um trading undated with monthly files", len(tr), "first-month years", sorted(collections.Counter(l[3][:4] for l in tr).items()))
# SETTLED renames
sett = [l for l in life if "SETTLED" in l[1]]
print("SETTLED-named folders", len(sett), [(l[1], l[3], l[4]) for l in sett[:8]])
json.dump(life, open("out/life_1m.json", "w", encoding="utf-8"))
