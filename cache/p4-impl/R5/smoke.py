import sys, time
sys.path.insert(0, ".")
sys.path.insert(0, "src")
from tests.unit.risk.stats_support import *
from trader_domain.risk_stats import *
m = stats_method()
t=time.time()
ests = {}
for s in SYMBOLS:
    ser = series_of(s)
    e = vol_estimate(ser, clock=CLOCK, method=m)
    ests[s]=e
    o = oracle_vol(ser.bars_1h, ser.bars_1d, lam_h=m.ewma_lambda, lam_d=float(m.lambda_d), floor=float(e.sigma_floor), reference_days=m.vol_reference_days)
    print(s, e.quality, e.sigma_now, e.sigma_ref, e.sigma_1h, e.sigma_1d, e.readings, e.floored, "| oracle", o)
print("t", time.time()-t)
series = [series_of(s) for s in SYMBOLS if s != "BTCUSD_PERP"]
mat = correlation_matrix(series, clock=CLOCK, method=m)
for k,v in mat.values.items(): print(k, v)
print(clusters(mat, threshold=m.cluster_rho))
sig = {ests[s].coin: ests[s].sigma_now for s in SYMBOLS if s!="BTCUSD_PERP"}
sc = fhs_scenarios(series, sig, clock=CLOCK, method=m)
print(sc.coins, len(sc.days), sc.short_history, sc.scenario_set_hash)
ex = {"BTC": Decimal(10000), "ETH": Decimal(5000), "TSLA": Decimal(2000)}
print(cvar_used(sc, mat, ex, method=m))
t=time.time()
print(max_add_under_cvar(CvarModel(sc, mat, m), ex, CvarCandidate(coin="SOL", side=PositionDirection.LONG, unit_notional=Decimal("150"), step=Decimal("0.01"), upper=Decimal(1000)), budget=Decimal(400)))
print("t", time.time()-t)
for s in SYMBOLS:
    print(s, stress_move(series_of(s), PositionDirection.LONG, clock=CLOCK, method=m), stress_move(series_of(s), PositionDirection.SHORT, clock=CLOCK, method=m))
