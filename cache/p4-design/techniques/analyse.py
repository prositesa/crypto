"""Scratch (Phase 4 design, techniques investigator): statistics from the public klines in raw/.

Stdlib only. Output is printed; nothing is written outside this folder.
"""

import json
import math
import statistics as st
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"
SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT",
        "LINKUSDT", "XAUUSDT", "TSLAUSDT", "BTCUSD_PERP"]


def load(sym: str, iv: str) -> list[list]:
    rows = json.loads((RAW / f"kl_{sym}_{iv}.json").read_text(encoding="utf-8"))
    return rows[:-1]  # drop the forming bar (last row of an unbounded answer)


def closes(rows):
    return [float(r[4]) for r in rows]


def rets(cl):
    return [cl[i] / cl[i - 1] - 1.0 for i in range(1, len(cl))]


def ewma_sigma(r, lam):
    v = st.pvariance(r[:20])  # seed
    for x in r[20:]:
        v = lam * v + (1 - lam) * x * x
    return math.sqrt(v)


def atr_pct(rows, n=14):
    trs = []
    for i in range(1, len(rows)):
        h, l, pc = float(rows[i][2]), float(rows[i][3]), float(rows[i - 1][4])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a / float(rows[-1][4])


def corr(a, b):
    n = min(len(a), len(b))
    a, b = a[-n:], b[-n:]
    return st.correlation(a, b)


def kurt(r):
    m = st.fmean(r)
    s2 = st.pvariance(r)
    return sum((x - m) ** 4 for x in r) / len(r) / s2 ** 2


def hist_cvar(losses_returns, alpha):
    xs = sorted(losses_returns)  # most negative first
    k = max(1, math.floor(len(xs) * (1 - alpha)))
    tail = xs[:k]
    return -st.fmean(tail), -xs[k - 1]


def main():
    d1 = {s: load(s, "1d") for s in SYMS}
    h1 = {s: load(s, "1h") for s in SYMS}
    print("== per symbol ==")
    print("sym  nd  from(1d)  sd_d  ann  ewma94_d  ewmaH_d  atr14_1d  atr14_1h  max|r1d|  worst_r1d  kurt_d  p(|r|>3sd)  maxz_1h  p(|z1h|>4)")
    for s in SYMS:
        cd, ch = closes(d1[s]), closes(h1[s])
        rd, rh = rets(cd), rets(ch)
        sd = st.stdev(rd)
        e94 = ewma_sigma(rd, 0.94)
        lam_h = 0.5 ** (1 / 24)
        eh = ewma_sigma(rh, lam_h) * math.sqrt(24)
        # 1h z-scores against a lagged EWMA sigma (no look-ahead)
        v = st.pvariance(rh[:24]); zs = []
        for x in rh[24:]:
            zs.append(x / math.sqrt(v) if v > 0 else 0.0)
            v = lam_h * v + (1 - lam_h) * x * x
        maxz = max(abs(z) for z in zs)
        pz4 = sum(1 for z in zs if abs(z) > 4) / len(zs)
        p3 = sum(1 for x in rd if abs(x) > 3 * sd) / len(rd)
        import datetime as dt
        start = dt.datetime.utcfromtimestamp(d1[s][0][0] / 1000).date()
        print(f"{s:12s} {len(rd):3d} {start} {sd:.4f} {sd*math.sqrt(365):.2f} {e94:.4f} {eh:.4f} "
              f"{atr_pct(d1[s]):.4f} {atr_pct(h1[s]):.4f} {max(abs(x) for x in rd):.4f} {min(rd):.4f} "
              f"{kurt(rd):.1f} {p3:.4f} {maxz:.1f} {pz4:.4f}")

    print("\n== TSLA / XAU weekend behaviour (1h bars with zero volume, open gaps) ==")
    for s in ("TSLAUSDT", "XAUUSDT", "BTCUSDT"):
        rows = h1[s]
        zero = sum(1 for r in rows if float(r[5]) == 0.0)
        gaps = [abs(float(rows[i][1]) / float(rows[i - 1][4]) - 1) for i in range(1, len(rows))]
        print(s, "bars", len(rows), "zero-volume", zero, "max open gap", f"{max(gaps):.4f}",
              "gaps>0.5%", sum(1 for g in gaps if g > 0.005))
        dz = sum(1 for r in d1[s] if float(r[5]) == 0.0)
        dg = [abs(float(d1[s][i][1]) / float(d1[s][i - 1][4]) - 1) for i in range(1, len(d1[s]))]
        print("   1d zero-volume", dz, "max 1d open gap", f"{max(dg):.4f}")

    crypto = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT", "LINKUSDT"]
    allx = crypto + ["XAUUSDT", "TSLAUSDT", "BTCUSD_PERP"]
    for label, src in (("1h (last ~20.7 days)", h1), ("1d (499 days, overlap)", d1)):
        print(f"\n== correlation of simple returns, {label} ==")
        R = {s: rets(closes(src[s])) for s in allx}
        n = min(len(v) for v in R.values())
        R = {s: v[-n:] for s, v in R.items()}
        print("n =", n)
        print("      " + " ".join(f"{s[:5]:>6s}" for s in allx))
        for a in allx:
            print(f"{a[:5]:6s}" + " ".join(f"{corr(R[a], R[b]):6.2f}" for b in allx))
        print("beta to BTCUSDT:", ", ".join(
            f"{s}={st.covariance(R[s], R['BTCUSDT']) / st.variance(R['BTCUSDT']):.2f}" for s in allx))

    print("\n== four LONGs (BTC, ETH, SOL, AVAX), equal risk 1 unit of daily sigma each ==")
    four = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT"]
    R = {s: rets(closes(d1[s])) for s in four}
    n = min(len(v) for v in R.values()); R = {s: v[-n:] for s, v in R.items()}
    sig = {s: st.stdev(R[s]) for s in four}
    w = {s: 1.0 / sig[s] for s in four}  # notional so that each has sigma 1
    port = [sum(w[s] * R[s][t] for s in four) for t in range(n)]
    sp = st.stdev(port)
    print(f"sum of sigmas = 4.00, portfolio sigma = {sp:.2f}, diversification ratio = {4/sp:.2f}, N_eff = {(4/sp)**2:.2f}")
    for a in (0.95, 0.975, 0.99):
        cv, var = hist_cvar(port, a)
        print(f"hist alpha={a}: VaR={var:.2f} sigma-units, CVaR={cv:.2f} (sum of four single CVaRs = "
              f"{sum(hist_cvar([w[s]*x for x in R[s]], a)[0] for s in four):.2f})")
    print(f"parametric normal CVaR97.5 = {sp*2.3378:.2f}; ratio hist/normal at 97.5 = {hist_cvar(port,0.975)[0]/(sp*2.3378):.2f}")
    # same on 1h data
    R = {s: rets(closes(h1[s])) for s in four}
    n = min(len(v) for v in R.values()); R = {s: v[-n:] for s, v in R.items()}
    sig = {s: st.stdev(R[s]) for s in four}
    w = {s: 1.0 / sig[s] for s in four}
    port = [sum(w[s] * R[s][t] for s in four) for t in range(n)]
    sp = st.stdev(port)
    print(f"1h: portfolio sigma = {sp:.2f} of 4.00, N_eff = {(4/sp)**2:.2f}")

    print("\n== single-symbol historical CVaR (1d, simple returns), long side ==")
    for s in allx:
        r = rets(closes(d1[s]))
        cv, var = hist_cvar(r, 0.975)
        sd = st.stdev(r)
        print(f"{s:12s} VaR97.5={var:.4f} CVaR97.5={cv:.4f} normalCVaR={sd*2.3378:.4f} ratio={cv/(sd*2.3378):.2f}"
              f"  short-side CVaR97.5={hist_cvar([-x for x in r],0.975)[0]:.4f}")

    print("\n== 1-day adverse move frequencies (long side, low vs previous close) ==")
    for s in allx:
        rows = d1[s]
        adv = [1 - float(rows[i][3]) / float(rows[i - 1][4]) for i in range(1, len(rows))]
        advs = [float(rows[i][2]) / float(rows[i - 1][4]) - 1 for i in range(1, len(rows))]
        out = []
        for thr in (0.05, 0.08, 0.10, 0.15, 0.20, 0.30):
            out.append(f">{int(thr*100)}%:{sum(1 for a in adv if a > thr)}/{sum(1 for a in advs if a > thr)}")
        print(f"{s:12s} max long-adverse {max(adv):.3f} max short-adverse {max(advs):.3f} | " + " ".join(out))


if __name__ == "__main__":
    main()
