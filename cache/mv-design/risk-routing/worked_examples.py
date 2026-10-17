"""Worked examples for the multi-venue risk and routing design (Fraction arithmetic, no I/O).

Inputs are LIVE captures where named, otherwise labelled ASSUMED.
"""
from fractions import Fraction as F
from math import floor


def floor_step(q, step):
    return F(floor(q / step)) * step


# ---------------------------------------------------------------- 1. 200 USD per venue, BTC long
E_v = F(200)
risk_frac = F(5, 1000)          # P4 max_risk_per_trade_fraction (initial is 0.0025 in BOOTSTRAP)
init_frac = F(25, 10000)        # P4 initial_risk_fraction (BOOTSTRAP until 50 trades)
notional_frac = F(25, 100)      # P4 max_position_notional_fraction
P = F("81220.95")               # LIVE pi_BTCUSDT.json 2026-10-15
d_stop = F(15, 1000)            # ASSUMED stop distance 1.5 %
taker = F(5, 10000)             # P4 paper.fee.taker_rate (FAQ example; Bybit VIP0 0.055 %)
k_s = 2                         # P4 method constant (stop slippage multiple)
slip = F(5, 10000)              # ASSUMED stop slippage 5 bps
L_u = d_stop * P + k_s * slip * P + taker * P + taker * P * (1 - d_stop)
for label, f in (("full", risk_frac), ("bootstrap", init_frac)):
    q_risk = f * E_v / L_u
    q_notional = notional_frac * E_v / P
    q = min(q_risk, q_notional)
    print(f"BTC {label}: L_u={float(L_u):.2f} USD/BTC  q_risk={float(q_risk):.6f}  "
          f"q_notional_cap={float(q_notional):.6f}  q={float(q):.6f} BTC = {float(q * P):.2f} USD")
    # Binance BTCUSDT: LOT_SIZE min 0.001 step 0.001, MIN_NOTIONAL 50 (LIVE capture fapi_exchangeInfo.json)
    qb = floor_step(q, F(1, 1000))
    print(f"  Binance step 0.001 -> {float(qb)} BTC  {'SIZE_BELOW_MINIMUM' if qb < F(1, 1000) else 'ok'}")
    # OKX BTC-USDT-SWAP: ctVal 0.01 BTC, lotSz 0.01, minSz 0.01 contracts (LIVE instruments_swap.json)
    contracts = floor_step(q / F(1, 100), F(1, 100))
    qo = contracts * F(1, 100)
    print(f"  OKX {float(contracts)} contracts = {float(qo)} BTC = {float(qo * P):.2f} USD, "
          f"risk {float(qo * L_u):.3f} USD  {'SIZE_BELOW_MINIMUM' if contracts < F(1, 100) else 'ok'}")

# ---------------------------------------------------------------- 2. ETH
P_eth = F("2366.98")            # LIVE pi_ETHUSDT.json
d = F(2, 100)
L_u_eth = d * P_eth + k_s * slip * P_eth + taker * P_eth + taker * P_eth * (1 - d)
q = min(risk_frac * E_v / L_u_eth, notional_frac * E_v / P_eth)
qb = floor_step(q, F(1, 1000))
print(f"ETH full: q={float(q):.5f}  Binance {float(qb)} ETH = {float(qb * P_eth):.2f} USD "
      f"(min notional 20 -> {'ok' if qb * P_eth >= 20 else 'SIZE_BELOW_MINIMUM'})")

# ---------------------------------------------------------------- 3. routing cost (bps of N)
# ASSUMED quotes for a 50 USD ETH long held 6 h; taker rates: Binance 5.0, Bybit 5.5, OKX 5.0 bps (VIP0 lists).
venues = {
    #           fee_in fee_out half_spread impact funding_times_in_hold predicted_rate premium_bps
    "BINANCE": (F(5), F(5), F(1, 2), F(0), 1, F(1), F(0)),
    "BYBIT":   (F(55, 10), F(55, 10), F(1, 2), F(0), 1, F(1), F(1)),
    "OKX":     (F(5), F(5), F(1), F(0), 0, F(1), F(2)),
}
for v, (fi, fo, hs, imp, nf, rate, prem) in venues.items():
    funding = nf * max(F(0), rate)          # long pays a positive rate; receipts credited 0
    basis = max(F(0), prem)                 # paying side of the premium only
    C = fi + fo + 2 * hs + 2 * imp + funding + basis
    print(f"route {v}: C = {float(C):.2f} bps")

# ---------------------------------------------------------------- 4. flow-neutral NAV
U = F(600); E = F(600); hwm = F(1)
E = F(570)                       # loss 30 USD
nav = E / U; print("NAV after loss", nav, "DD", 1 - nav / hwm)
E += F(200); U += F(200) / nav   # a 4th account worth 200 is connected (deposit flow)
print("NAV after activation", E / U, "DD unchanged", 1 - (E / U) / hwm)

# ---------------------------------------------------------------- 5. carry economics (ASSUMED)
N = F(50)                        # per-leg notional cap at 200 USD per venue
diff_per_8h = F(13, 10000)       # 13 bps per 8 h differential, a large one for majors
hold_intervals = 9               # 72 h
fees = 4 * F(5, 10000) * N       # 4 taker fills
print("carry gross", float(N * diff_per_8h * hold_intervals), "USD; fees", float(fees), "USD")
