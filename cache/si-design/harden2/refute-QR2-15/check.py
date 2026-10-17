# Refuter scratch for QR2-15: inverse long in a coin-collateral pool, USD measurement.
from fractions import Fraction as F
f = F(6, 10000); a = F(2, 1000)
def W_plan(n, CS, P, S):
    return n * CS * (abs(P - S) / min(P, S) + 2 * f + a)
def usd_fall(C, n, CS, P, S, value_at=None):
    # entry at P (index = P), stop triggers at S, fills at S*(1-a); fees f on both legs in coin
    Sx = S * (1 - a)
    coin_after = C - f * n * CS / P + n * CS * (1 / P - 1 / Sx) - f * n * CS / Sx
    I = S if value_at is None else value_at
    return C * P - coin_after * I, coin_after
def trade_only(C, n, CS, P, S, I):
    # USD fall with the trade minus USD fall without it (incremental, the trade's own loss)
    with_t, _ = usd_fall(C, n, CS, P, S, I)
    return with_t - (C * P - C * I)
C = F(25, 10000); P = F(80000); CS = 100
for d in [F(1, 100), F(3, 100), F(5, 100)]:
    S = P * (1 - d)
    # largest n with W <= 20 (10% of 200)
    n = 0
    while W_plan(n + 1, CS, P, S) <= 20: n += 1
    W = W_plan(n, CS, P, S)
    tot, _ = usd_fall(C, n, CS, P, S)
    inc = trade_only(C, n, CS, P, S, S)
    print(f"d={float(d)*100:.0f}% n={n} notional {n*CS} W {float(W):.2f} trueFall {float(tot):.2f} ({float(tot/200)*100:.1f}%) tradeOnly {float(inc):.2f} collateral {float(C*(P-S)):.2f}")
# G9 headroom: two full-size longs at 10% step, H = 40 exactly (daily 20% with E_day 200), d = 3%
d = F(3, 100); S = P * (1 - d)
n = 0
while W_plan(n + 1, CS, P, S) <= 20: n += 1
W = W_plan(n, CS, P, S)
print("G9: A_v + W =", float(2 * W), "<= D_v 40 admitted")
C2 = C
Sx = S * (1 - a)
coin = C2 - 2 * (f * n * CS / P) + 2 * n * CS * (1 / P - 1 / Sx) - 2 * f * n * CS / Sx
fall = C2 * P - coin * S
print("true fall when both stops fill:", float(fall), "=", float(fall / 200) * 100, "% vs daily 20%")

print("== G9 after fill: plan vs the finding's W fix vs a pool-level collateral term")
P = F(80000); S = P * F(99, 100); CS = 100; C = F(25, 10000); Sx = S * (1 - a)
def x_inv(n):  # trade-only USD loss at S of n long contracts (fees both legs, slippage a), valued at the index S
    coin = -f * n * CS / P + n * CS * (1 / P - 1 / Sx) - f * n * CS / Sx
    return -coin * S
coll = C * (P - S)
# plan: first COIN-M long n=15 fills, A_v = trade-only X ~ 19.80; D_v = 40 (20% daily of 200)
A = x_inv(15)
print(f"plan: open COIN-M long 15 ct, A_v {float(A):.2f}; USD-M BTCUSDT long W 20 at -1% stop admitted? {A + 20 <= 40}")
print(f"  true fall if BTC hits -1%: {float(A + 20 + coll):.2f} vs D_v 40")
# finding's fix: W' = W + C (P - S)(1 + a) -> n with W' <= 20
n = 0
while W_plan(n + 1, CS, P, S) + coll * (1 + a) <= 20: n += 1
A2 = x_inv(n)
room = 40 - A2
print(f"fix: n={n}, after fill A_v {float(A2):.2f} (collateral term gone); USD-M entries admitted up to {float(room):.2f}")
print(f"  true fall if BTC hits -1%: {float(A2 + room + coll):.2f} vs D_v 40")
# pool-level K_p = C (I - S_low)(1 + a) kept in A_v while the pool holds a long
K = coll * (1 + a)
print(f"pool term: A_v {float(A + K):.2f}; second 15-ct long W {float(W_plan(15, CS, P, S)):.2f} -> admitted? {A + K + W_plan(15, CS, P, S) <= 40}")
print(f"  plan admits it: {A + W_plan(15, CS, P, S) <= 40}; true fall both stopped {float(2 * x_inv(15) + coll):.2f}")
