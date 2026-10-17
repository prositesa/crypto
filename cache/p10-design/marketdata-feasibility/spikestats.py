"""Base rates of sudden 1-minute moves across the entry-eligible USD-M universe (24 h quote volume >= 5M)
and what followed them, from 1000 one-minute bars per symbol (about 16.7 h). Gross, before costs."""

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
fx = {s["symbol"]: s for s in json.load(open(HERE / "rest/fapi_exchangeInfo.json"))["symbols"]}
files = sorted((HERE / "rest/k1000").glob("*.json"))
TH = (0.01, 0.02, 0.03, 0.05, 0.10)
counts = {th: 0 for th in TH}
fam_counts = defaultdict(Counter)
per_hour = Counter()
follow = defaultdict(list)  # threshold -> list of (r1, r5, r15) after the spike bar close, signed in spike direction
bars_total = 0
syms_with = {th: set() for th in TH}
for p in files:
    sym = p.stem
    ks = json.loads(p.read_text())
    fam = "TRADFI" if fx[sym]["contractType"] == "TRADIFI_PERPETUAL" else fx[sym]["contractType"]
    c = [float(k[4]) for k in ks]
    h = [float(k[2]) for k in ks]
    lo = [float(k[3]) for k in ks]
    bars_total += len(ks) - 1
    for i in range(1, len(ks)):
        up = h[i] / c[i - 1] - 1
        dn = lo[i] / c[i - 1] - 1
        mv = up if up >= -dn else dn
        s = 1 if mv > 0 else -1
        for th in TH:
            if abs(mv) >= th:
                counts[th] += 1
                fam_counts[th][fam] += 1
                syms_with[th].add(sym)
                if th == 0.02:
                    per_hour[ks[i][0] // 3600000] += 1
                # entry at the spike bar's close (we are late by up to a minute in this bar-level view)
                if i + 15 < len(ks):
                    e = c[i]
                    follow[th].append(tuple(s * (c[i + j] / e - 1) for j in (1, 5, 15)))
hours = (max(per_hour) - min(per_hour) + 1) if per_hour else 1
print(f"symbols {len(files)}, bar-minutes {bars_total}, hours covered about {bars_total / len(files) / 60:.1f}")
for th in TH:
    f = follow[th]
    if f:
        r1 = [x[0] for x in f]; r5 = [x[1] for x in f]; r15 = [x[2] for x in f]
        cont = sum(1 for x in r5 if x > 0.0035) / len(f)
        rev = sum(1 for x in r5 if x < -0.0035) / len(f)
        print(f">= {th*100:.0f}% intrabar move vs previous close: {counts[th]} bars in {len(syms_with[th])} symbols "
              f"({counts[th] / (bars_total / len(files) / 60):.1f} per hour universe-wide); by family {dict(fam_counts[th])}; "
              f"after the bar close (spike direction, gross): median +1m {statistics.median(r1)*1e4:.0f} bps, +5m {statistics.median(r5)*1e4:.0f} bps, "
              f"+15m {statistics.median(r15)*1e4:.0f} bps; +5m beyond +35 bps {cont:.0%}, beyond -35 bps {rev:.0%}")
ft = {r["symbol"]: float(r["quoteVolume"]) for r in json.load(open(HERE / "rest/fapi_24hr.json"))}
tier = defaultdict(lambda: [0, 0, 0])  # events, wick-reverted, symbols
for p in files:
    ks = json.loads(p.read_text())
    t = "vol>=100M" if ft.get(p.stem, 0) >= 1e8 else "vol 5-100M"
    tier[t][2] += 1
    c = [float(k[4]) for k in ks]; h = [float(k[2]) for k in ks]; lo = [float(k[3]) for k in ks]
    for i in range(1, len(ks)):
        up = h[i] / c[i - 1] - 1; dn = lo[i] / c[i - 1] - 1
        mv = up if up >= -dn else dn
        if abs(mv) >= 0.02:
            tier[t][0] += 1
            if abs(c[i] / c[i - 1] - 1) < 0.5 * abs(mv):
                tier[t][1] += 1
for t, (n, w, s) in sorted(tier.items()):
    print(f"{t}: {s} symbols, {n} bars with a >=2% excursion, {w} ({(w / n if n else 0):.0%}) gave back more than half of it inside the same minute")
busiest = per_hour.most_common(3)
print("2% events per clock hour: max", busiest, "median", statistics.median(per_hour.values()) if per_hour else 0)
