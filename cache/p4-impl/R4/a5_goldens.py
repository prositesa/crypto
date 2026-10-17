"""Golden numbers for the P4 AMENDMENT 5 rows, from the multi-venue plan 4.4 text (Fraction only)."""

from fractions import Fraction as F
from math import ceil, floor


def toward(price, tick, side):
    steps = price / tick
    return (ceil(steps) if side > 0 else floor(steps)) * tick


def bybit(side, q, ep, lev, extra, f, mmr, mmded):
    im = ep * q / lev
    if side > 0:
        return (ep * q - im - extra / (1 - f) - mmded) / (q - q * mmr)
    return (ep * q + im + extra / (1 + f) + mmded) / (q + q * mmr)


def okx(side, n, ctval, avg, lev, extra, f, mmr):
    margin = ctval * n * avg / lev + extra
    if side > 0:
        return (margin - ctval * n * avg) / (ctval * n * (mmr + f - 1))
    return (margin + ctval * n * avg) / (ctval * n * (mmr + f + 1))


T = F(1, 10)
cases = {
    "BY1 long 0.01 @100k 10x": bybit(1, F("0.01"), F(100000), 10, F(0), F("0.00055"), F("0.0033"), F(0)),
    "BY2 short 0.01 @100k 10x": bybit(-1, F("0.01"), F(100000), 10, F(0), F("0.00055"), F("0.0033"), F(0)),
    "BY3 long extra 5": bybit(1, F("0.01"), F(100000), 10, F(5), F("0.00055"), F("0.0033"), F(0)),
    "BY4 short extra 5": bybit(-1, F("0.01"), F(100000), 10, F(5), F("0.00055"), F("0.0033"), F(0)),
    "BY5 long 22 @100k 2x tier2": bybit(1, F(22), F(100000), 2, F(0), F("0.00055"), F("0.005"), F(510)),
    "BY5 on tier3": bybit(1, F(22), F(100000), 2, F(0), F("0.00055"), F("0.0056"), F(1710)),
    "OK1 long 10c @100k 10x": okx(1, F(10), F("0.01"), F(100000), 10, F(0), F("0.0005"), F("0.004")),
    "OK2 short 10c @100k 10x": okx(-1, F(10), F("0.01"), F(100000), 10, F(0), F("0.0005"), F("0.004")),
    "OK3 long 1500c @100k 20x tier2": okx(1, F(1500), F("0.01"), F(100000), 20, F(0), F("0.0005"), F("0.005")),
    "OK4 short 12c ETH @4000 5x extra 1": okx(-1, F(12), F("0.1"), F(4000), 5, F(1), F("0.0005"), F("0.004")),
}
for name, root in cases.items():
    side = -1 if "short" in name else 1
    tick = F(1, 100) if "ETH" in name else T
    print(f"{name}: root={float(root):.6f} exact={root} tick={float(toward(root, tick, side))}")
    if "BY5" in name:
        print("   notional at root", float(22 * root))
print("OKX notional 7c", F(7) * F("0.01") * F("81220.95"), "ETH 3.55c", F("3.55") * F("0.1") * F("2366.98"))
# funding times (LIVE OKX CHIP-USDT-SWAP funding_any.json, 2026-10-16)
ts, ft, nft = 1792099340358, 1792108800000, 1792123200000
interval = nft - ft
print("okx interval h", interval / 3600000, "count 24h", (ts + 86400000 - ft) // interval + 1, "at 8h", (ts + 86400000 - ft) // 28800000 + 1)
