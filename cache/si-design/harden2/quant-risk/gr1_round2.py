# Scratch, round-2 quant/risk lens: numeric checks of GR-1 (si-design PLAN 4.5) as revised.
# Pure arithmetic in Fraction; reads nothing; prints the worked numbers cited in the findings.
from fractions import Fraction as F
from math import floor

f_v = F(6, 10000)   # guard taker-fee ceiling
a = F(2, 1000)      # stop-slippage allowance
m_min = F(5, 1000)
B = 3


def pct(x, n=3):
    return f"{float(x) * 100:.{n}f}%"


def u_lin(P, S):
    return abs(P - S) + f_v * (P + S) + a * S


def L_bound(d, m_eff):
    k = (B + 1) * d
    if k >= 1:
        return 0
    return min(50, floor((1 - k) / (k + m_eff)))


def L_old(d, m):
    return min(50, floor(1 / ((B + 1) * d + m)))


# venue liquidation distance from entry (fraction), isolated, no deduction
def dist_lin_long(L, m):   # LP = EP(1-1/L)/(1-m)   (Binance/Bybit with m=MMR; OKX/Kraken with m=MMR+fee)
    return (F(1) / L - m) / (1 - m)


def dist_lin_short(L, m):  # LP = EP(1+1/L)/(1+m)
    return (F(1) / L - m) / (1 + m)


def dist_inv_long(L, m):
    return (F(1) / L - m) / (1 + F(1) / L)


def dist_inv_short(L, m):
    return (F(1) / L - m) / (1 - F(1) / L)


print("== A. SG3 example under the REVISED G7 (E 200, step 10%, d 1%)")
E = F(200); W = F(20); P = F(1); d = F(1, 100); S = P * (1 - d)
N = W / u_lin(P, S) * P
for name, L in [("old bound 1/(4d+m)", L_old(d, m_min)), ("revised bound (1-4d)/(4d+m)", L_bound(d, m_min))]:
    print(f"  {name}: L {L}, notional {float(N):.1f}, margin {float(N / L):.2f} = {pct(N / L / E, 1)} of E; two positions {pct(2 * N / L / E, 1)}")

print("== A2. margin / W = 1/(L u) over d (top step), and two-position gap loss per venue (capped at E)")
worst = (0, None)
for k in [1, 2, 3, 5, 10, 20, 30, 45, 50, 60]:
    d = F(k, 1000)
    S = P * (1 - d)
    L = L_bound(d, m_min)
    u = u_lin(P, S)
    ratio = 1 / (L * u)
    N = W / u
    two = min(E, 2 * N / L)
    print(f"  d {pct(d, 1):>6}: L {L:>2}  margin/W {float(ratio):.2f}  margin {float(N / L):6.1f}  two-position gap loss {pct(two / E, 1)}")
    if two > worst[0]:
        worst = (two, d)
print(f"  plan text: 'about 2.5 to 3.8 x W for d from 0.2% to 3%' and '69%'; worst two-position loss found {pct(worst[0] / E, 1)} at d {pct(worst[1], 1)}")

print("== B. SI1 goldens re-computed")
L = L_bound(F(1, 100), m_min)
mmr = F(4, 1000)
print(f"  d 1%: L {L}; inverse long {pct(dist_inv_long(L, mmr))}, linear long {pct(dist_lin_long(L, mmr))}, linear short {pct(dist_lin_short(L, mmr))}  (golden: 4.164%, 4.381%, 4.344%)")
print(f"  d 0.5%, MMR 0.5%: L {L_bound(F(5, 1000), F(5, 1000))} (golden 39)")
n, CS, Pi, Si = 2, 100, F(80000), F(79200)
print(f"  inverse W: {float(n * CS * (abs(Pi - Si) / min(Pi, Si) + 2 * f_v + a)):.4f} USD (golden 2.6602)")
d = F(3, 1000); S = 1 - d
Nf = 20 / u_lin(F(1), S)
print(f"  funding golden: N {float(Nf):.1f}, F_next at 2% {float(Nf * F(2, 100)):.1f} (golden 64.6)")
# G12 golden
mark, ask, bid, tick = F(60000), F(60001), F(59999), F(1, 10)
cap, tol, sp = F(15, 10000), max(F(5, 10000), 2 * tick / mark), F(15, 10000)
buy1 = max(mark, ask) * (1 + cap + tol)
buy2 = mark * (1 + cap + tol + sp)
buy = min(buy1, buy2)
buy_floor = floor(buy / tick) * tick
sell1 = min(mark, bid) * (1 - cap - tol)
sell2 = mark * (1 - cap - tol - sp)
sell = max(sell1, sell2)
import math
sell_ceil = math.ceil(sell / tick) * tick
print(f"  G12 rule as written: buy bound {float(buy_floor):.1f} (golden says 60,091.0 passes and 60,091.1 is refused); sell bound {float(sell_ceil):.1f} (golden says 59,909.0 passes, 59,908.9 refused)")
nb = floor(max(mark, ask) * (1 + cap) / tick) * tick
ns = math.ceil(min(mark, bid) * (1 - cap) / tick) * tick
print(f"  same rule WITHOUT tol: buy {float(nb):.1f}, sell {float(ns):.1f} (sell 59,909.0 would then be REFUSED: bound > 59,909.0)")

print("== C. Kraken: liquidation includes the taker fee (kr-design 4.4 kraken_isolated_line m = mmr + f_taker) but G7 uses c_v = 0")
for sym, mmr in [("PF_XBTUSD", F(5, 1000)), ("PF_WIFUSD", F(1, 100)), ("PF_QNTUSD", F(5, 100))]:
    for fk in [F(5, 10000), F(6, 10000)]:
        cnt = {"long": 0, "short": 0}; tot = 0; ex = None
        for k in range(5, 600):          # d from 0.05% to 6% in 0.01% steps
            d = F(k, 10000)
            L = L_bound(d, max(m_min, mmr))  # guard: c_v = 0 on Kraken
            if L < 1:
                continue
            tot += 1
            need = (B + 1) * d
            if dist_lin_long(L, mmr + fk) < need:
                cnt["long"] += 1
            if dist_lin_short(L, mmr + fk) < need:
                cnt["short"] += 1
                if ex is None:
                    ex = (d, L, dist_lin_short(L, mmr + fk), need)
        print(f"  {sym} mmr {pct(mmr, 2)} fee {pct(fk, 2)}: d grid {tot}; B4 fires right after fill on long {cnt['long']}, short {cnt['short']}" + (f"; first short d {pct(ex[0], 2)} L {ex[1]} venue liq {pct(ex[2])} < 4d {pct(ex[3])}" if ex else ""))
d = F(487, 100000); L = L_bound(d, m_min)
print(f"  worked: PF_XBTUSD short d 0.487%: guard L {L}; guard view distance {pct(dist_lin_short(L, m_min))}; Kraken line (m 0.0055) {pct(dist_lin_short(L, F(55, 10000)))}; 4d {pct(4 * d)}")

print("== D. funding sign for shorts: phi_s = max(0, side * max(pred, last))")
pred, last = F(-3, 1000), F(-10, 1000)
side = -1
phi_plan = max(F(0), side * max(pred, last))
phi_true = max(F(0), side * pred, side * last)
N = F(1518)
print(f"  short, predicted -0.3%, last settled -1.0%: plan phi {pct(phi_plan, 2)} (F_next {float(N * phi_plan):.2f}); worst adverse {pct(phi_true, 2)} (F_next {float(N * phi_true):.2f}) on notional 1,518")

print("== E. ladder reset converts a VENUE stop into a drawdown flatten")
HWM = F(200)
for dd_now in [F(16, 100), F(20, 100), F(24, 100)]:
    Ev = HWM * (1 - dd_now)
    H_top = Ev - (1 - F(25, 100)) * HWM
    H_start = Ev - (1 - F(15, 100)) * HWM
    print(f"  drawdown {pct(dd_now, 0)}: H_v at the 25% step {float(H_top):6.1f} (no latch); after step.reset to 15%: {float(H_start):6.1f} -> drawdown latch, B2 FLATTEN, 24 h rest")
Eday = F(200); Ev = F(176)
for st_old, st_new in [(F(20, 100), F(10, 100))]:
    D_old = st_old * Eday - (Eday - Ev); D_new = st_new * Eday - (Eday - Ev)
    print(f"  day loss 12%: D_v at the 20% step {float(D_old):.1f}; after reset to 10%: {float(D_new):.1f} -> daily latch until 00:00 UTC")
A_price = F(2) * F(20 - 1)   # two open positions, -X ~ W - entry fee
print(f"  B3 after the reset: A_v,price about {float(A_price):.0f} > min(D_v, H_v) at the start steps (20 or 30) -> B3 closes paying positions at the next funding print (Kraken: within the hour)")

print("== F. B3 fires on an ordinary funding-rate rise at full headroom (top step, no fault)")
E = F(200); Eday = E
d = F(1, 100); S = 1 - d
u = u_lin(F(1), S)
r0 = F(1, 10000)  # 0.01% at entry
# position 1
N1 = (F(20) - 0) / (u + r0)
fee1 = f_v * N1
Ev = E - fee1
A1 = N1 * (u - f_v) + N1 * r0     # -X + F_next
D = F(20, 100) * Eday - (Eday - Ev)
W2max = min(F(10, 100) * Ev, D - A1)  # W2 + F2 <= ...
N2 = W2max / (u + r0)
fee2 = f_v * N2
Ev2 = Ev - fee2
D2 = F(20, 100) * Eday - (Eday - Ev2)
A2 = A1 + N2 * (u - f_v) + N2 * r0
slack = D2 - A2
print(f"  after two entries at rate 0.01%: notional {float(N1):.0f} + {float(N2):.0f}; slack min(D,H) - A_v = {float(slack):.2f} USD")
for r1 in [F(2, 10000), F(5, 10000), F(10, 10000)]:
    need = (N1 + N2) * (r1 - r0)
    fee_close = f_v * N1 + a * N1
    print(f"  rate rises to {pct(r1, 2)}: extra funding {float(need):.2f} > slack -> B3 closes the larger payer; cost of the close (taker + allowance) about {float(fee_close):.2f} USD; S1 rollback of the active release")

print("== G. reference capital R with USD flows (MV 4.4: R changes by F)")
R = F(200); Ev = F(1000); wd = F(900)
R2 = R - wd; E2 = Ev - wd
T = E2 - F(6, 10) * R2
print(f"  venue grows 200 -> 1,000, he withdraws 900: R_v {float(R2):.0f}, E_v {float(E2):.0f}, T_v {float(T):.0f} > E_v: the 40% stop can never fire")
others_E = 3 * F(200); others_R = 3 * F(200)
Tsum = E2 + others_E - F(6, 10) * (R2 + others_R)
print(f"  with three other venues at 200/200: sum E {float(E2 + others_E):.0f}, T {float(Tsum):.0f} > sum E: total-loss ceiling gone on every venue")
R3 = R * (1 - wd / Ev)
print(f"  pro-rata (NAV-unit) withdrawal instead: R_v {float(R3):.0f}, T_v {float(E2 - F(6, 10) * R3):.0f}")

print("== H. Kraken E_v = portfolioValue (balance value + unrealised PnL, DOC get-wallets) vs kr-design E_kr = min(collateralValue, marginEquity)")
bal = F(19973, 100); haircut = F(5, 1000)
coll = bal * (1 - haircut)
for upnl in [F(40), F(200)]:
    pv = bal + upnl
    Ekr = min(coll, coll + upnl)
    print(f"  uPnL +{float(upnl):.0f}: portfolioValue {float(pv):.1f}, E_kr {float(Ekr):.1f}; G6 at 10% allows W {float(pv / 10):.1f} = {pct(pv / 10 / Ekr, 1)} of E_kr (ceiling 10%)")
HWMv = bal + 40
print(f"  HWM on portfolioValue {float(HWMv):.1f}; the winner falls back to its break-even stop: drawdown {pct(1 - bal / HWMv, 1)} > 15% start step -> drawdown latch and B2 flatten")

print("== I. COIN-M under Q24 = USD: W omits the collateral's own move")
Pc, Sc = F(80000), F(79200)
C = F(25, 10000)   # 0.0025 BTC = 200 USD
nCS = F(1500)      # 15 BTCUSD contracts of 100 USD
W_plan = nCS * (abs(Pc - Sc) / min(Pc, Sc) + 2 * f_v + a)
coin_loss = nCS * (1 / Sc - 1 / Pc) + (2 * f_v + a) * nCS / Sc
usd_after = (C - coin_loss) * Sc
print(f"  long 15 x 100 USD at 80,000, stop 79,200: plan W {float(W_plan):.2f} USD (<= 20 passes G6); true USD fall of E_v at the stop {float(C * Pc - usd_after):.2f} = {pct((C * Pc - usd_after) / (C * Pc), 2)} of E_v")
for dd in [F(3, 100), F(5, 100)]:
    Sd = Pc * (1 - dd)
    n2 = 20 / (abs(Pc - Sd) / Sd + 2 * f_v + a)
    cl = n2 * (1 / Sd - 1 / Pc) + (2 * f_v + a) * n2 / Sd
    print(f"  d {pct(dd, 0)}: notional {float(n2):.0f}, true USD loss {float(C * Pc - (C - cl) * Sd):.2f} vs W 20 ({pct((C * Pc - (C - cl) * Sd) / 200, 1)} of E_v)")

print("== J. leverage decrease on an open isolated Bybit/OKX position adds margin (RISK_REDUCING today)")
E = F(200); d = F(3, 1000); S = 1 - d
L = L_bound(d, m_min); N = 20 / u_lin(F(1), S)
print(f"  top step, d 0.3%: L {L}, notional {float(N):.0f}, margin {float(N / L):.1f}; two per venue -> G9g counts {float(2 * N / L):.0f} per venue")
print(f"  core then lowers leverage to 1.5x on both (RISK_REDUCING, G7 exempt): margin grows to the whole free balance, about {float(E - 2):.0f} per venue; four venues ~{float(4 * (E - 2)):.0f} gapped vs T = 320 under G9g")

print("== K. Binance cancel flood: cancels are IP weight 1 each, not in G13 ORDERS, PROTECT lane never refused")
ids = 1000
print(f"  {ids} own client ids SENT in the journal x 3 cancels per id per minute = {3 * ids} weight/min > 2,400 (429 then 418 for every lane on the IP)")

print("== L. 200 USD per venue, worked table (d 1%)")
venues = [
    ("Binance USD-M BTCUSDT", F(82262), F(4, 1000), F(0), F(1, 1000) * F(82262)),
    ("Bybit BTCUSDT", F(82262), F(33, 10000), F(0), F(1, 1000) * F(82262)),
    ("OKX BTC-USDT-SWAP", F(82262), F(4, 1000), F(6, 10000), F(1, 10000) * F(82262)),
    ("Kraken PF_XBTUSD (USD)", F(82262), F(5, 1000), F(0), F(1, 10000) * F(82262)),
]
for name, Pv, mmr, cv, minN in venues:
    for step, daily, dds in [(F(5, 1000), F(10, 100), F(15, 100)), (F(10, 100), F(20, 100), F(25, 100))]:
        Wv = step * 200
        d = F(1, 100); S = Pv * (1 - d)
        uu = u_lin(Pv, S) / Pv
        Nv = Wv / uu
        meff = max(m_min, mmr + cv)
        L = L_bound(d, meff)
        D = daily * 200; H = dds * 200
        npos = int(min(D, H) / Wv)
        canary = max(F(1, 4) * step * 200, minN * uu)
        canary = min(canary, Wv)
        fits = "fits" if Nv >= minN else "BELOW MIN"
        print(f"  {name:<24} step {pct(step, 1):>6}: W {float(Wv):5.2f} notional {float(Nv):7.1f} ({fits}, min {float(minN):.1f}) L {L} margin {float(Nv / L):6.2f} G9 slots {npos} canary W {float(canary):.2f}")

print("== M. H_v mixes E_v = min(wallet, margin) with an HWM from the MV ledger (NAV = E_mark / U, 6.C 'NAV-unit ledger of MV 4.4 is the guard's drawdown basis')")
wallet = F(200) - F(9, 10)        # after the entry fee of a 1,518 notional
for dd_step, upnl in [(F(25, 100), F(70)), (F(15, 100), F(36)), (F(175, 1000), F(43))]:
    E_mark = wallet + upnl
    E_v = min(wallet, wallet + upnl)
    H = E_v - (1 - dd_step) * E_mark          # HWM_NAV x units = E_mark at its new peak
    print(f"  DD step {pct(dd_step, 1)}, one open winner +{float(upnl):.0f} uPnL: HWM {float(E_mark):.1f}, E_v {float(E_v):.1f}, H_v {float(H):.1f} -> {'drawdown latch + B2 flatten of a WINNING venue' if H <= 0 else 'ok'}")
print(f"  threshold: H_v <= 0 once uPnL >= wallet x DD/(1-DD): {pct(F(15,85))} of wallet at the 15% step, {pct(F(25,75))} at 25%")

print("== N. B1 restores protection at the DECLARED stop, not at S*_pos")
W = F(20)
print(f"  winner at +2R with its stop moved to break-even (S* = entry); the stop is cancelled by the venue; B1 places it at the declared S: a reversal now loses 1R = {float(W):.0f} USD ({pct(W/200,0)} of E_v) instead of 0")
