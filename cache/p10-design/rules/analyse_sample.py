"""First-look priors for the Phase 10-11 rule plans, from the stratified sample (no network).

Inputs: sample/<SYMBOL>-5m.json (30 days of 5m klines), sample/<SYMBOL>-funding.json, sample/chosen.json,
and sample/book_cost.json when present (per-symbol round-trip cost for a 10k USDT order).
Everything is causal: thresholds use only bars before the event bar; entries are at the CLOSE of the event bar
(the conservative "late" proxy for a fast path that would fire intrabar); exits at a later close.
Output: printed tables; nothing here is a backtest of a tradable rule (no stop, no fill model, no latency).
"""

import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE / "sample"
LOOK = 288  # one day of 5m bars
DECLUSTER = 12  # one hour
HOLDS = (1, 3, 6, 12)  # 5, 15, 30, 60 minutes


def load():
    chosen = json.loads((S / "chosen.json").read_text())
    cost = {}
    p = S / "book_cost.json"
    if p.exists():
        cost = json.loads(p.read_text())
    data = {}
    for tier, sym, vol in chosen:
        k = S / f"{sym}-5m.json"
        f = S / f"{sym}-funding.json"
        if not k.exists() or not f.exists():
            continue
        rows = json.loads(k.read_text())
        bars = [(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]), float(r[10])) for r in rows]
        data[sym] = {"tier": tier, "vol24": vol, "bars": bars, "funding": json.loads(f.read_text()), "rt_cost": cost.get(sym)}
    return data


def tstat(xs):
    if len(xs) < 3:
        return 0.0
    sd = statistics.stdev(xs)
    return statistics.fmean(xs) / (sd / math.sqrt(len(xs))) if sd else 0.0


def bursts(d, k, m):
    bars = d["bars"]
    c = [b[4] for b in bars]
    qv = [b[5] for b in bars]
    r = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    out, last = [], -10**9
    for t in range(LOOK + 1, len(bars) - max(HOLDS)):
        win = r[t - LOOK:t]
        sd = statistics.pstdev(win)
        if sd <= 0:
            continue
        med_qv = statistics.median(qv[t - LOOK:t])
        if med_qv <= 0:
            continue
        if abs(r[t]) >= k * sd and qv[t] >= m * med_qv and t - last > DECLUSTER:
            last = t
            s = 1 if r[t] > 0 else -1
            fwd = {h: s * math.log(c[t + h] / c[t]) * 1e4 for h in HOLDS}
            out.append((t, s, abs(r[t]) / sd, fwd))
    return out


def atr_pct(bars, group):
    """Wilder-free simple ATR14 in percent of close on bars aggregated by `group` 5m bars."""
    agg = []
    for i in range(0, len(bars) - group + 1, group):
        chunk = bars[i:i + group]
        agg.append((max(b[2] for b in chunk), min(b[3] for b in chunk), chunk[-1][4]))
    trs = []
    for i in range(1, len(agg)):
        h, l, cl = agg[i]
        pc = agg[i - 1][2]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)) / cl * 1e4)
    atrs = [statistics.fmean(trs[i - 14:i]) for i in range(14, len(trs))]
    return statistics.median(atrs) if atrs else float("nan")


def funding_study(d):
    bars = d["bars"]
    idx = {b[0]: i for i, b in enumerate(bars)}
    out = []
    for f in d["funding"]:
        T = (int(f["fundingTime"]) // 300_000) * 300_000
        rate = float(f["fundingRate"]) * 1e4
        i0 = idx.get(T)
        if i0 is None or i0 < 6 or i0 + 6 > len(bars):
            continue
        pre = math.log(bars[i0 - 1][4] / bars[i0 - 6][1]) * 1e4  # last 30 min before T
        post = math.log(bars[i0 + 5][4] / bars[i0][1]) * 1e4  # first 30 min after T
        out.append((rate, pre, post))
    return out


def main():
    data = load()
    tiers = sorted({d["tier"] for d in data.values()})
    print("symbols loaded:", len(data), {t: [s for s, d in data.items() if d["tier"] == t] for t in tiers})
    print("\n== Volatility vs cost: median ATR14 in bps by timeframe, and RT cost as a share of 1.5 ATR (1R proxy) ==")
    for t in tiers:
        rows = []
        for s, d in data.items():
            if d["tier"] != t:
                continue
            a15, a1h, a4h = atr_pct(d["bars"], 3), atr_pct(d["bars"], 12), atr_pct(d["bars"], 48)
            rc = d["rt_cost"]
            rows.append((s, a15, a1h, a4h, rc))
        for s, a15, a1h, a4h, rc in rows:
            share = "" if rc is None else f" cost {rc:.1f} bps -> cost/R 15m {rc / (1.5 * a15):.2f} 1h {rc / (1.5 * a1h):.2f} 4h {rc / (1.5 * a4h):.2f}"
            print(f"  {t} {s:14s} ATR14 15m {a15:6.1f} 1h {a1h:6.1f} 4h {a4h:6.1f}{share}")
    print("\n== Burst events (|r_5m| >= k sigma_1d and quote volume >= m x median_1d; 1 h declustering) ==")
    print("   continuation measured from the CLOSE of the burst bar; fade = minus continuation; bps gross")
    for k, m in ((4, 3), (6, 3), (6, 5), (8, 5)):
        for t in tiers:
            ev = []
            days = 0.0
            for s, d in data.items():
                if d["tier"] != t:
                    continue
                e = bursts(d, k, m)
                ev += e
                days += (len(d["bars"]) - LOOK) / 288
            if not ev:
                print(f"  k={k} m={m} tier {t}: no events")
                continue
            parts = []
            for h in HOLDS:
                xs = [e[3][h] for e in ev]
                parts.append(f"{h * 5}m {statistics.fmean(xs):+6.1f} (t {tstat(xs):+.1f}, up {sum(x > 0 for x in xs) / len(xs):.2f})")
            up = [e for e in ev if e[1] > 0]
            dn = [e for e in ev if e[1] < 0]
            print(f"  k={k} m={m} tier {t}: n={len(ev)} ({len(ev) / days:.2f}/symbol-day; up {len(up)} dn {len(dn)}) | " + " | ".join(parts))
            for name, sub in (("  up-bursts", up), ("  down-bursts", dn)):
                if len(sub) >= 5:
                    print(f"      {name}: " + " | ".join(f"{h * 5}m {statistics.fmean([e[3][h] for e in sub]):+6.1f}" for h in HOLDS))
    print("\n== Funding-time behaviour (sign convention: positive = price moved AGAINST the paying side) ==")
    print("   pre = last 30 min before the funding time; post = first 30 min after it; bps")
    buckets = ((0, 1.0), (1.0, 5.0), (5.0, 1e9))
    for t in tiers + ["ALL"]:
        rows = []
        for s, d in data.items():
            if t != "ALL" and d["tier"] != t:
                continue
            rows += funding_study(d)
        for lo, hi in buckets:
            sel = [(r, p, q) for r, p, q in rows if lo <= abs(r) < hi and r != 0]
            if len(sel) < 5:
                print(f"  tier {t} |f| in [{lo},{hi}) bps: n={len(sel)}")
                continue
            pre = [-math.copysign(1, r) * p for r, p, q in sel]
            post = [math.copysign(1, r) * q for r, p, q in sel]
            print(f"  tier {t} |f| in [{lo},{hi}) bps: n={len(sel)} pre-against-payer {statistics.fmean(pre):+6.1f} (t {tstat(pre):+.1f}) | post-rebound {statistics.fmean(post):+6.1f} (t {tstat(post):+.1f}) | mean |f| {statistics.fmean(abs(r) for r, _, _ in sel):.1f}")


if __name__ == "__main__":
    main()
