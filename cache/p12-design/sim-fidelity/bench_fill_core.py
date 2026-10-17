"""Scratch micro-benchmark (2026-10-15, laptop): cost of fill-model primitives in Decimal versus float.
Pure CPU, no I/O, no network. Not the product code: a stand-in to size the replay budget."""
import random, time, platform, sys
from decimal import Decimal, getcontext
getcontext().prec = 28
rng = random.Random(1)
N = 200_000
bars_f = [(100 + rng.random(), 101 + rng.random(), 99 + rng.random(), 100 + rng.random()) for _ in range(N)]
bars_d = [tuple(Decimal(str(round(x, 4))) for x in b) for b in bars_f]
stop_f, tp_f, liq_f = 99.2, 101.5, 90.0
stop_d, tp_d, liq_d = Decimal("99.2"), Decimal("101.5"), Decimal("90.0")

def bar_step(bars, stop, tp, liq):
    hits = 0
    for o, h, l, c in bars:
        # adverse ordering: liquidation, then stop, then take-profit, on mark low/high
        if l <= liq: hits += 3
        elif l <= stop: hits += 1
        elif h >= tp: hits += 2
    return hits

def walk(levels, qty):
    left = qty; cost = levels[0][0] * 0
    for p, q in levels:
        take = q if q < left else left
        cost += p * take; left -= take
        if not left: break
    return cost / (qty - left)

lv_f = [(100 + i * 0.01, 0.5 + rng.random()) for i in range(20)]
lv_d = [(Decimal(str(round(p, 2))), Decimal(str(round(q, 3)))) for p, q in lv_f]
out = {"python": sys.version.split()[0], "machine": platform.machine(), "processor": platform.processor()}
for name, bars, args in (("float", bars_f, (stop_f, tp_f, liq_f)), ("decimal", bars_d, (stop_d, tp_d, liq_d))):
    t = time.perf_counter(); bar_step(bars, *args); dt = time.perf_counter() - t
    out[f"bar_step_{name}_ns"] = round(dt / N * 1e9)
M = 50_000
for name, lv, qty in (("float", lv_f, 6.3), ("decimal", lv_d, Decimal("6.3"))):
    t = time.perf_counter()
    for _ in range(M): walk(lv, qty)
    out[f"walk20_{name}_us"] = round((time.perf_counter() - t) / M * 1e6, 2)
print(out)
