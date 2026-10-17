"""Scratch benchmark: per-example cost of a risk-evaluate-shaped property test (no product code).

A toy evaluate: Decimal clip chain over 12 caps, bracket lookup (5 tiers), isolated liquidation
price, round down to step, canonical record + sha256. Hypothesis home is this scratch folder.
"""
import hashlib, json, sys, time
from decimal import Decimal as D, Context, ROUND_DOWN
from pathlib import Path
from hypothesis import given, settings, strategies as st, HealthCheck
from hypothesis.configuration import set_hypothesis_home_dir

set_hypothesis_home_dir(Path(__file__).parent / "hyp")
CTX = Context(prec=100, rounding=ROUND_DOWN)
TIERS = [(D(0), D(50000), D("0.004"), D(0), 125), (D(50000), D(250000), D("0.005"), D(50), 100),
         (D(250000), D(1000000), D("0.01"), D(1300), 50), (D(1000000), D(10000000), D("0.025"), D(16300), 20),
         (D(10000000), D(10**9), D("0.1"), D(135365), 5)]

def money(lo, hi, places):
    return st.decimals(min_value=D(lo), max_value=D(hi), places=places, allow_nan=False, allow_infinity=False)

state = st.fixed_dictionaries({
    "equity": money("10", "10000000", 2),
    "positions": st.lists(st.tuples(st.sampled_from(["BTC", "ETH", "SOL", "XAU", "NVDA", "BTCUSD"]), money("0", "500000", 2), st.sampled_from([1, -1])), max_size=10),
    "losses": st.integers(0, 12),
})
limits = st.fixed_dictionaries({k: money("0.001", "1", 4) for k in ("risk", "notional", "gross", "net", "open_risk", "cluster", "daily", "dd")} | {"lev": st.integers(1, 20), "maxpos": st.integers(1, 20), "buffer": money("1.1", "5", 2)})
intent = st.fixed_dictionaries({"side": st.sampled_from([1, -1]), "mark": money("0.01", "200000", 2), "stop_bps": st.integers(5, 2000), "step": st.sampled_from([D("0.001"), D("0.01"), D("1")])})

def evaluate(s, l, i):
    mark = i["mark"]; side = i["side"]
    stop = mark - side * mark * D(i["stop_bps"]) / D(10000)
    loss_unit = abs(mark - stop) + mark * D("0.0005") * 2
    q = CTX.divide(l["risk"] * s["equity"], loss_unit)
    gross = sum(abs(n) for _, n, _ in s["positions"])
    caps = [CTX.divide(l["notional"] * s["equity"], mark), CTX.divide(max(D(0), l["gross"] * s["equity"] - gross), mark),
            CTX.divide(max(D(0), l["net"] * s["equity"]), mark), CTX.divide(l["open_risk"] * s["equity"], loss_unit),
            CTX.divide(l["cluster"] * s["equity"], loss_unit)]
    q = min([q, *caps])
    q = (q / i["step"]).to_integral_value(rounding=ROUND_DOWN) * i["step"]
    notional = q * mark
    tier = next(t for t in TIERS if t[0] <= notional < t[1])
    lev = min(l["lev"], tier[4])
    wb = notional / lev
    den = q * tier[2] - side * q
    liq = None if den == 0 or q == 0 else CTX.divide(wb + tier[3] - side * q * mark, den)
    rec = {"q": str(q), "lev": lev, "liq": str(liq), "n": len(s["positions"]), "losses": s["losses"]}
    return hashlib.sha256(json.dumps(rec, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), q

def run(n):
    @settings(max_examples=n, database=None, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
    @given(state, limits, intent)
    def prop(s, l, i):
        evaluate(s, l, i)
    t = time.perf_counter(); prop(); return time.perf_counter() - t

def evaluate_only(k):
    s = {"equity": D("12345.67"), "positions": [("BTC", D("1000"), 1)] * 5, "losses": 0}
    l = {"risk": D("0.005"), "notional": D("0.5"), "gross": D("2"), "net": D("1"), "open_risk": D("0.02"), "cluster": D("0.01"), "daily": D("0.02"), "dd": D("0.1"), "lev": 5, "maxpos": 5, "buffer": D("1.5")}
    i = {"side": 1, "mark": D("82760.00"), "stop_bps": 150, "step": D("0.001")}
    t = time.perf_counter()
    for _ in range(k): evaluate(s, l, i)
    return (time.perf_counter() - t) / k

for n in (100, 500):
    print(f"{n} examples: {run(n):.3f} s")
print(f"evaluate alone: {evaluate_only(20000)*1e6:.1f} us")
