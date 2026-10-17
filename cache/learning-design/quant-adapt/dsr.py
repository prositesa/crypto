"""Scratch (stdlib only): Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014, JPM 40(5), eq. 1-2).

DSR = Z( (SR - SR0) sqrt(T-1) / sqrt(1 - g3 SR + (g4-1)/4 SR^2) ),
SR0 = sqrt(V) ((1-gamma) Zinv(1 - 1/N) + gamma Zinv(1 - 1/(N e))), g4 = raw kurtosis (3 for normal).
Per-trade SR here (T = number of trades). Check: the paper's worked example gives SR0 0.1132, DSR 0.9004.
"""

import math
from statistics import NormalDist

ND = NormalDist()
EG = 0.5772156649


def sr0(v: float, n: int) -> float:
    return math.sqrt(v) * ((1 - EG) * ND.inv_cdf(1 - 1 / n) + EG * ND.inv_cdf(1 - 1 / (n * math.e)))


def dsr(sr: float, t: int, n: int, v: float, g3: float, g4: float) -> float:
    s0 = sr0(v, n)
    den = math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr * sr)
    return ND.cdf((sr - s0) * math.sqrt(t - 1) / den)


def required_sr(t: int, n: int, v: float, g3: float, g4: float, target: float = 0.95) -> float:
    lo, hi = 0.0, 2.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if dsr(mid, t, n, v, g3, g4) >= target:
            hi = mid
        else:
            lo = mid
    return hi


def main() -> None:
    # paper check (daily data, 250 per year): SR 2.5 annual, V = 1/2 annual, T 1250, N 100, skew -3, kurt 10
    s0 = sr0(0.5 / 250, 100)
    d = dsr(2.5 / math.sqrt(250), 1250, 100, 0.5 / 250, -3, 10)
    print(f"paper check: SR0 = {s0:.4f} (paper 0.1132), DSR = {d:.4f} (paper 0.9004)")
    print()
    # bracket model moments (rmodel.py b=2, cost 0.05): skew about +0.4, raw kurtosis about 1.45; sd 1.33
    g3, g4, sd = 0.4, 1.45, 1.33
    print("Required per-trade SR (and mean R at sd 1.33) for DSR >= 0.95; V[SR_n] = 1/T (trials' SR spread under no skill)")
    print("T trades | " + " | ".join(f"N={n:>4}" for n in (1, 10, 30, 100, 300, 1000)))
    for t in (100, 200, 300, 500, 1000, 2000, 5000):
        cells = []
        for n in (1, 10, 30, 100, 300, 1000):
            if n == 1:
                # no selection: PSR against 0
                lo, hi = 0.0, 2.0
                for _ in range(80):
                    mid = (lo + hi) / 2
                    if ND.cdf(mid * math.sqrt(t - 1) / math.sqrt(1 - g3 * mid + (g4 - 1) / 4 * mid * mid)) >= 0.95:
                        hi = mid
                    else:
                        lo = mid
                r = hi
            else:
                r = required_sr(t, n, 1.0 / t, g3, g4)
            cells.append(f"{r:.3f} ({r * sd:.2f}R)")
        print(f"{t:8d} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
