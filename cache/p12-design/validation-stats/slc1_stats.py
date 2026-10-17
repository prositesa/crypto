"""Validation-statistics demonstration on SL-C1 (hour pre-close momentum), from CACHED klines only.

Reads .cache/research/klines/<SYM>-120d.json (written by hour_close_momentum.py), makes NO network request.
Computes what the Phase 12 validation layer would report for the 80-trial grid (40 configs x 2 sides):
n vs n_eff (cluster = UTC hour across symbols), DEFF, the deflated Sharpe with N = trials, PBO by CSCV
(S = 12 day blocks), a rolling walk-forward, and the trades needed for a given net edge.
Stdlib only; research scratch; writes only next to itself.
"""

import itertools
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KL = HERE.parents[1] / "research" / "klines"
SPREAD = {"BTCUSDT": 0.01, "ETHUSDT": 0.04, "SOLUSDT": 0.95, "ZECUSDT": 0.08, "XRPUSDT": 0.75, "NEARUSDT": 1.88,
          "WALUSDT": 1.96, "DOGEUSDT": 1.23, "ZEREBROUSDT": 0.22}
ENTRY = (50, 54, 56, 58)
KS = (0.0, 0.5, 1.0, 1.5, 2.0)
LB = 168
TAKER = 5.0
EULER = 0.5772156649015329
CM = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0  # cost multiple: 0 = gross, 1 = taker+spread, 2 = stress


def ncdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def ninv(p):
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if ncdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


LOG = HERE.parents[1] / "research" / "run-top30-120d.log"
if LOG.exists():
    import re
    for line in LOG.read_text().splitlines():
        mm = re.match(r"\s+(\w+): \d+ minutes, \d+ full hours, spread ([0-9.]+) bps", line)
        if mm:
            SPREAD[mm.group(1)] = float(mm.group(2))


def load(sym):
    rows = json.loads((KL / f"{sym}-120d.json").read_text())
    by = {}
    for ot, o, c, v in rows:
        by.setdefault(ot // 3_600_000, {})[(ot // 60_000) % 60] = (o, c, v)
    hs = []
    for h in sorted(by):
        m = by[h]
        if len(m) == 60:
            hs.append((h, [m[i][0] for i in range(60)], [m[i][1] for i in range(60)], [m[i][2] for i in range(60)]))
    return hs


def trades(hs, e, k, vol):
    """(utc hour id, gross momentum bps) with the research script's causal sigma (previous 168 hours)."""
    htd = [math.log(c[e - 1] / o[0]) for _, o, c, _ in hs]
    v5 = [sum(v[e - 5:e]) for _, _, _, v in hs]
    out = []
    for i in range(LB, len(hs)):
        w = htd[i - LB:i]
        mu = sum(w) / LB
        sd = math.sqrt(max(sum(x * x for x in w) / LB - mu * mu, 0.0))
        r = htd[i]
        if r == 0 or abs(r) <= k * sd:
            continue
        if vol and v5[i] <= 2 * sum(v5[i - LB:i]) / LB:
            continue
        h, _, c, _ = hs[i]
        out.append((h, math.copysign(1, r) * math.log(c[59] / c[e - 1]) * 1e4))
    return out


def moments(x):
    n = len(x)
    m = sum(x) / n
    d = [v - m for v in x]
    s2 = sum(v * v for v in d) / n
    s = math.sqrt(s2) if s2 > 0 else 0.0
    sk = (sum(v ** 3 for v in d) / n) / s ** 3 if s else 0.0
    ku = (sum(v ** 4 for v in d) / n) / s ** 4 if s else 3.0
    return n, m, s, sk, ku


def psr(sr, sr0, t, sk, ku):
    den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    return ncdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(den))


def sr0(var_sr, n_trials):
    return math.sqrt(var_sr) * ((1 - EULER) * ninv(1 - 1 / n_trials) + EULER * ninv(1 - 1 / (n_trials * math.e)))


def main():
    syms = [p.name.split("-")[0] for p in sorted(KL.glob("*-120d.json")) if p.name.split("-")[0] in SPREAD]
    data = {s: load(s) for s in syms}
    print("symbols:", syms, "cost multiple", CM)
    out = {"symbols": syms}
    # DSR worked example of Bailey and Lopez de Prado 2014 (the LE12 golden)
    ex0 = sr0(0.5 / 250, 100)
    exd = psr(2.5 / math.sqrt(250), ex0, 1250, -3, 10)
    print(f"paper example: SR0 {ex0:.4f} DSR {exd:.4f}")
    configs = [(vol, e, k) for vol in (False, True) for e in ENTRY for k in KS]
    trial_series = {}
    rows = []
    for vol, e, k in configs:
        tl = []
        for s_ in syms:
            cost = (2 * TAKER + SPREAD[s_]) * CM
            for h, g in trades(data[s_], e, k, vol):
                tl.append((h, g, cost))
        if len(tl) < 30:
            continue
        for side in (1, -1):
            per_hour = {}
            rr = []
            for h, g, cost in tl:
                x = side * g - cost
                per_hour.setdefault(h, []).append(x)
                rr.append(x)
            ep = {h: statistics.fmean(v) for h, v in per_hour.items()}
            n, m, sd, sk, ku = moments(rr)
            hours = sorted(ep)
            en, em, esd, esk, eku = moments([ep[h] for h in hours])
            # design effect: variance of the mean, cluster-robust vs iid
            clusters = [per_hour[h] for h in hours]
            num = sum((sum(v) - len(v) * m) ** 2 for v in clusters)
            var_cr = num / (n * n)
            var_iid = sd * sd / n
            deff = max(1.0, var_cr / var_iid) if var_iid else 1.0
            rows.append({"vol": vol, "E": e, "k": k, "side": side, "n": n, "mean_net_bps": round(m, 2), "sd_bps": round(sd, 1),
                         "t_naive": round(m / (sd / math.sqrt(n)), 2), "episodes": en, "deff": round(deff, 2),
                         "n_eff": round(n / deff, 1), "t_cluster": round(m / math.sqrt(var_cr), 2) if var_cr else 0.0,
                         "ep_sr": em / esd if esd else 0.0, "ep_skew": esk, "ep_kurt": eku})
            trial_series[(vol, e, k, side)] = ep
    # gross (before cost) symmetric view for the reversal side: gross_rev = -gross_mom
    print(f"configs with n>=30: {len(rows)} (momentum side)")
    for r in rows[:40]:
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    out["rows"] = rows
    # n_eff summary
    deffs = [r["deff"] for r in rows]
    print("DEFF min/median/max:", min(deffs), statistics.median(deffs), max(deffs))
    # sd of per-trade net bps
    sds = [r["sd_bps"] for r in rows]
    print("per-trade sd bps min/median/max:", min(sds), statistics.median(sds), max(sds))
    # DSR of the best momentum config by episode SR, against N trials
    best = max(rows, key=lambda r: r["ep_sr"])
    srs = [r["ep_sr"] for r in rows]
    var_sr_emp = statistics.pvariance(srs)
    var_sr_samp = 1 / best["episodes"]
    for ntr in (40, 80, 160, 1000, 10000):
        for label, v in (("emp", var_sr_emp), ("samp", var_sr_samp)):
            z0 = sr0(v, ntr)
            d = psr(best["ep_sr"], z0, best["episodes"], best["ep_skew"], best["ep_kurt"])
            print(f"best {best['E']},{best['k']},{best['vol']} SR_ep {best['ep_sr']:.4f} N={ntr} var={label} SR0={z0:.4f} DSR={d:.4f}")
    out["best"] = best
    # PBO by CSCV on daily net sums, S=12
    days = sorted({h // 24 for ep in trial_series.values() for h in ep})
    keys = sorted(trial_series)
    mat = []
    for d in days:
        mat.append([0.0] * len(keys))
    di = {d: i for i, d in enumerate(days)}
    for j, key in enumerate(keys):
        for h, v in trial_series[key].items():
            mat[di[h // 24]][j] += v
    S = 12
    blocks = [list(range(len(days)))[i * len(days) // S:(i + 1) * len(days) // S] for i in range(S)]

    def perf(idx, j):
        x = [mat[i][j] for i in idx]
        sd = statistics.pstdev(x)
        return statistics.fmean(x) / sd if sd else 0.0

    lam = []
    for comb in itertools.combinations(range(S), S // 2):
        is_idx = [i for b in comb for i in blocks[b]]
        oos_idx = [i for b in range(S) if b not in comb for i in blocks[b]]
        is_p = [perf(is_idx, j) for j in range(len(keys))]
        star = max(range(len(keys)), key=lambda j: (is_p[j], -j))
        oos_p = [perf(oos_idx, j) for j in range(len(keys))]
        rank = 1 + sum(1 for j in range(len(keys)) if oos_p[j] < oos_p[star])
        w = rank / (len(keys) + 1)
        lam.append(math.log(w / (1 - w)))
    pbo = sum(1 for x in lam if x <= 0) / len(lam)
    print(f"CSCV S={S}: combinations {len(lam)}, trials {len(keys)}, days {len(days)}, PBO {pbo:.3f}")
    out["pbo"] = pbo
    # rolling walk-forward on the momentum configs: train 45 d, test 15 d, step 15 d, purge 1 h
    d0 = days[0]
    folds = []
    t = d0 + 45
    while t + 15 <= days[-1] + 1:
        tr = [d for d in days if t - 45 <= d < t]
        te = [d for d in days if t <= d < t + 15]
        def mean_on(key, dd):
            vals = [v for h, v in trial_series[key].items() if h // 24 in dd]
            return (statistics.fmean(vals), len(vals)) if vals else (float("nan"), 0)
        cand = [(mean_on(k, set(tr)), k) for k in keys]
        cand = [c for c in cand if c[0][1] >= 30]
        (is_m, is_n), kbest = max(cand, key=lambda c: c[0][0])
        oos_m, oos_n = mean_on(kbest, set(te))
        folds.append({"train_start_day": tr[0] - d0, "test_start_day": te[0] - d0, "chosen": kbest, "is_mean": round(is_m, 2), "is_n": is_n,
                      "oos_mean": round(oos_m, 2), "oos_n": oos_n})
        t += 15
    for f in folds:
        print("WF fold", f)
    pos = sum(1 for f in folds if f["oos_mean"] > 0)
    is_all = statistics.fmean(f["is_mean"] for f in folds)
    oos_all = statistics.fmean(f["oos_mean"] for f in folds)
    print(f"WF: positive windows {pos}/{len(folds)}; mean IS {is_all:.2f} bps, mean OOS {oos_all:.2f} bps; degradation ratio {oos_all / is_all if is_all > 0 else float('nan'):.2f}")
    out["wf"] = folds
    # trades needed: n = ((z_.95 + z_.80) sd / mu)^2 for net edges in bps
    sd_med = statistics.median(sds)
    for mu in (1, 3, 5, 10):
        n = ((1.6449 + 0.8416) * sd_med / mu) ** 2
        print(f"net edge {mu} bps at per-trade sd {sd_med:.1f} bps: independent trades needed (fixed n, 5%/80%) {n:.0f}")
    (HERE / f"slc1_stats-cm{CM:g}.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    sys.exit(main())
