# Scratch: numeric checks of GR-1 (si-design PLAN 4.5) for the quant/risk hardening lens.
# Pure arithmetic, no I/O beyond stdout.
from fractions import Fraction as F
from math import floor

f_v = F(6, 10000)   # taker-fee ceiling
a = F(2, 1000)      # stop-slippage allowance
m = F(5, 1000)      # maintenance allowance
B = 3

def u_lin(P, S):
    return abs(P - S) + f_v * (P + S) + a * S

def lev_bound(d):
    return min(50, floor(1 / ((B + 1) * d + m)))

def dist_lin_long(L, mmr):   # isolated, cum 0, closed form P4 worked_examples.py line 34
    return (F(1) / L - mmr) / (1 - mmr)

def dist_lin_short(L, mmr):
    return (F(1) / L - mmr) / (1 + mmr)

def dist_inv_long(L, mmr):   # LP = EP (1+mmr)/(1+1/L)
    return (F(1) / L - mmr) / (1 + F(1) / L)

def dist_inv_short(L, mmr):  # LP = EP (1-mmr)/(1-1/L)
    return (F(1) / L - mmr) / (1 - F(1) / L)

def pct(x):
    return f"{float(x)*100:.3f}%"

print("== 1. Inverse liquidation vs (B+1)d, mmr 0.4% (P4 worked example C1)")
for d in [F(5, 1000), F(1, 100), F(15, 1000), F(2, 100)]:
    L = lev_bound(d)
    for name, fn in [("inv long", dist_inv_long), ("inv short", dist_inv_short), ("lin long", dist_lin_long), ("lin short", dist_lin_short)]:
        dist = fn(L, F(4, 1000))
        need = (B + 1) * d
        print(f"  d={pct(d)} L={L} {name}: liq dist {pct(dist)} need {pct(need)} {'OK' if dist >= need else 'BREACH'}")

print("== 2. Fixed m=0.5% vs Kraken tier-1 maintenance (fixtures instruments_selected.json)")
for sym, mmr, maxlev in [("PF_XBTUSD", F(5, 1000), 100), ("PF_WIFUSD", F(1, 100), 50), ("PF_PEPEUSD", F(1, 100), 50), ("PF_QNTUSD", F(5, 100), 10)]:
    for d in [F(5, 1000), F(1, 100), F(2, 100)]:
        L = min(lev_bound(d), maxlev)
        dist = dist_lin_long(L, mmr)
        beyond = (dist - d) / d
        print(f"  {sym} mmr {pct(mmr)} d={pct(d)} L={L}: liq {pct(dist)} from entry, beyond stop {float(beyond):.2f} x d (need >= 3) {'OK' if beyond >= 3 else 'BREACH'}")

print("== 3. Headroom recycling (tighter acknowledged stop, partial quantity)")
E = F(200)
d = F(3, 1000)
P = F(100); S = P * (1 - d)
W = F(20)  # 10% step
q = W / u_lin(P, S)
N = q * P
L = lev_bound(d)
print(f"  d=0.3%: L={L} q={float(q):.3f} notional {float(N):.1f} margin {float(N/L):.2f} W {float(q*u_lin(P,S)):.2f}")
T = P * (1 - F(5, 10000))   # tiny-quantity reduce-only stop 5 bps below mark
A_tight = q * u_lin(P, T)
print(f"  plan's A_v for this position after a tiny stop at -5 bps: {float(A_tight):.2f} (true remains {float(W):.2f})")
npos = int(E / (N / L))
print(f"  positions that fit by isolated margin: {npos}; true planned loss {float(npos*W):.1f} = {pct(npos*W/E)} of E vs daily 20% / drawdown 25%")

print("== 4. Funding not in W or A_v (Binance fundingInfo LIVE: 438 symbols cap 2% per 4 h)")
for d in [F(3, 1000), F(1, 100)]:
    P = F(100); S = P * (1 - d)
    q = F(20) / u_lin(P, S)
    N = q * P
    for fr in [F(5, 1000), F(1, 100), F(2, 100)]:
        print(f"  10% step, d={pct(d)}: notional {float(N):.0f} USD; one funding at {pct(fr)} = {float(N*fr):.1f} USD = {pct(N*fr/E)} of E")

print("== 5. Unrealised profit counted as at-risk")
# wallet 200, long with uPnL +20 (mark +2R, R=10), stop at break-even
wallet = F(200); upnl = F(20)
E_v = min(wallet, wallet + upnl)
plan_A = upnl  # loss from mark to BE stop (fees ignored)
true_A = E_v - (wallet + 0)
print(f"  E_v {E_v}; plan A_v {plan_A}; true loss vs E_v at the BE stop {true_A}; D_v at 20% = {F(2,10)*E_v} -> free headroom plan {F(2,10)*E_v-plan_A} vs true {F(2,10)*E_v-true_A}")

print("== 6. COIN-M long: collateral delta missing from W")
Pc = F(80000); C = F(25, 10000)  # 0.0025 BTC = 200 USD
for mult in [1, F(76, 10)]:
    nCS = C * Pc * mult
    d = F(1, 100); Sc = Pc * (1 - d)
    W_plan = nCS * (abs(Pc - Sc) / min(Pc, Sc))   # plan formula without fee/a terms (USD)
    coin_after = C + nCS * (1 / Pc - 1 / Sc)
    usd_loss = C * Pc - coin_after * Sc
    print(f"  notional {float(nCS):.0f} USD on 200 USD coin collateral, d=1%: plan W {float(W_plan):.2f} USD, true USD loss at stop {float(usd_loss):.2f}")

print("== 7. Withdrawal/deposit during drawdown with USD 'net of flows' HWM vs NAV units (MV 4.4)")
HWM = F(200); Ev = F(152)
dep = F(200)
usd_H = (Ev + dep) - F(75, 100) * (HWM + dep)
nav = Ev / HWM; units_new = dep / nav
E2 = Ev + dep
H_nav = E2 - F(75, 100) * (HWM / Ev) * E2  # E - 0.75*HWM_nav*units
print(f"  24% DD then +200 deposit: USD-flow headroom {float(usd_H):.1f}; NAV headroom {float(H_nav):.1f}")
Ev = F(160); wd = F(80)
dd_usd = 1 - (Ev - wd) / (HWM - wd)
print(f"  20% DD then -80 withdrawal: USD-flow drawdown {pct(dd_usd)} (NAV keeps 20%)")

print("== 8. Equity drift vs 2% fence margin (G6 categorical)")
E = F(200)
d = F(1, 100); P = F(100); S = P * (1 - d)
N1 = F(20) / u_lin(P, S) * P
for move in [F(1, 1000), F(3, 1000), F(5, 1000)]:
    print(f"  one open 10% position notional {float(N1):.0f}: adverse {pct(move)} -> E_v falls {pct(N1*move/E)} (fence margin 2%)")

print("== 9. Start step, 200 USD: max notional by stop distance and venue minimums (MV K6)")
r = F(5, 1000)
for d in [F(3, 1000), F(5, 1000), F(1, 100), F(2, 100)]:
    P = F(100); S = P * (1 - d)
    Nmax = r * 200 / u_lin(P, S) * P
    print(f"  d={pct(d)}: max notional {float(Nmax):.1f} USD (Binance/Bybit BTC min ~81, ETH ~24, OKX/Kraken BTC ~8)")
