"""H1: per-symbol gaps on !bookTicker and !markPrice arrays vs plan/code claims."""

from __future__ import annotations

import collections
import json
import statistics
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")
from loader import all_timed  # noqa: E402

D = "C:/Users/NSDAA/CRYPTO/.cache/design"
info = json.load(open(f"{D}/usdm-rest/out/02_exchangeInfo.json", encoding="utf-8"))
status = {s["symbol"]: s["status"] for s in info["symbols"]}
utype = {s["symbol"]: s["contractType"] for s in info["symbols"]}

# --- !bookTicker per-symbol intervals ---------------------------------------------------------
rows = collections.defaultdict(lambda: collections.defaultdict(list))  # src -> symbol -> [(r_ns, E, u)]
marks = collections.defaultdict(lambda: collections.defaultdict(list))
for fr in all_timed():
    if fr.r_ns == 0:
        continue
    t = fr.text
    if t.startswith('{"stream":"!bookTicker"'):
        d = json.loads(t)["data"]
        rows[fr.src][d["s"]].append((fr.r_ns, d["E"], d["u"]))
    elif t.startswith('{"stream":"!markPrice@arr'):
        for d in json.loads(t)["data"]:
            marks[fr.src][d["s"]].append((fr.r_ns, d["E"]))

for src, bysym in rows.items():
    allgaps = []
    per_symbol_counts = []
    for sym, lst in bysym.items():
        per_symbol_counts.append(len(lst))
        for a, b in zip(lst, lst[1:]):
            allgaps.append((b[0] - a[0]) / 1e9)
    allgaps.sort()
    print(f"!bookTicker {src}: symbols with rows {len(bysym)}; intervals n={len(allgaps)}; min={allgaps[0]:.3f}s p1={allgaps[int(len(allgaps)*0.01)]:.3f}s median={allgaps[len(allgaps)//2]:.3f}s; E-interval min:", end=" ")
    eg = sorted((b[1] - a[1]) / 1000 for sym, lst in bysym.items() for a, b in zip(lst, lst[1:]))
    print(f"{eg[0]:.3f}s p1={eg[int(len(eg)*0.01)]:.3f}s")
    # share of TRADING symbols silent in window
    trading = [s for s, st in status.items() if st == "TRADING"]
    silent = [s for s in trading if s not in bysym]
    print(f"   TRADING symbols with no row at all: {len(silent)} of {len(trading)}; by type:", dict(collections.Counter(utype[s] for s in silent)))

for src, bysym in marks.items():
    gaps = []
    egaps = []
    per = {}
    for sym, lst in bysym.items():
        if status.get(sym) != "TRADING":
            continue
        g = [(b[0] - a[0]) / 1e6 for a, b in zip(lst, lst[1:])]
        e = [(b[1] - a[1]) for a, b in zip(lst, lst[1:])]
        if g:
            per[sym] = max(g)
            gaps += g
            egaps += e
    gaps.sort()
    egaps.sort()
    print(f"!markPrice {src}: TRADING symbols {len(per)}; arrival gap median={gaps[len(gaps)//2]:.0f}ms p99.9={gaps[int(len(gaps)*0.999)]:.0f}ms max={gaps[-1]:.0f}ms; E gap median={egaps[len(egaps)//2]} min={egaps[0]} max={egaps[-1]}; worst symbols:", sorted(per.items(), key=lambda kv: -kv[1])[:3])
