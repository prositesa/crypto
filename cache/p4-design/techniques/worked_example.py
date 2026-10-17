"""Scratch: worked sizing examples with the proposed starting numbers (Decimal for money).

Volatility inputs are the LIVE readings of analyse_out.txt (2026-10-15). Fees, slippage and the
maintenance margin rates are ASSUMPTIONS for illustration (labelled in the report as UNVERIFIED).
"""

from decimal import ROUND_CEILING, ROUND_DOWN, Decimal as D, getcontext

getcontext().prec = 40

E = D("10000")  # paper equity, USD
F_BOOT = D("0.0025")
L01 = D("0.0050")
V_POS = D("0.0075")
G_POS = D("0.03")
L_HARD = 5
K_LIQ = D("3")
Z_LIQ = D("4")
D_LIQ_FLOOR = D("0.08")
K_S = D("2")
N_FUND = 3


def liq_long_linear(pe, lev, mmr, cum_per_q=D(0)):
    return (pe * (1 - D(1) / lev) - cum_per_q) / (1 - mmr)


def liq_long_inverse(pe, lev, mmr):
    # own derivation, cum = 0: coin margin + coin PnL = coin maintenance
    return pe * (1 + mmr) / (1 + D(1) / lev)


def size(name, pe, atr_1h_frac, k_atr, sigma_d, sigma_ref_d, s_stress, fee_e, fee_x, slip_e,
         slip_stop, fund_rate, mmr, f_req=F_BOOT):
    stop_frac = k_atr * atr_1h_frac
    stop = pe * (1 - stop_frac)
    s_x = stop - K_S * slip_stop * pe
    loss_u = (pe - s_x) + fee_e * pe + fee_x * s_x + pe * max(D(0), fund_rate) * N_FUND
    m_vol = min(D(1), max(D("0.25"), sigma_ref_d / sigma_d))
    f_eff = min(f_req, L01) * m_vol
    q_risk = f_eff * E / loss_u
    n_risk = q_risk * pe
    n_vol = V_POS * E / sigma_d  # position daily-vol cap
    # liquidation requirement
    d_stop_x = (pe - s_x) / pe
    d_liq_req = max(K_LIQ * d_stop_x, Z_LIQ * sigma_d, D_LIQ_FLOOR)
    l_hi = 0
    for lev in range(L_HARD, 0, -1):
        d_liq = (pe - liq_long_linear(pe, D(lev), mmr)) / pe
        if d_liq >= d_liq_req:
            l_hi = lev
            break
    n = min(n_risk, n_vol)
    binding = "risk" if n == n_risk else "pos-vol"
    # stress share: N * min(s, 1/L) <= G_POS * E, with L <= l_hi
    n_stress_max = G_POS * E / min(s_stress, D(1) / l_hi) if l_hi else D(0)
    if n > n_stress_max:
        n, binding = n_stress_max, "stress-share"
    # lowest leverage that fits the stress share (margin fit assumed)
    lev = 1
    while lev < l_hi and n * min(s_stress, D(1) / lev) > G_POS * E:
        lev += 1
    margin = n / lev
    worst = n * min(s_stress, D(1) / lev)
    risk_frac = n / pe * loss_u / E
    p_liq = liq_long_linear(pe, D(lev), mmr)
    print(f"{name}: stop {stop_frac*100:.2f}% | m_vol {m_vol:.2f} f_eff {f_eff*100:.3f}% | N_risk {n_risk:.0f} "
          f"N_vol {n_vol:.0f} N_stress_max {n_stress_max:.0f} -> N {n:.0f} USD ({n/E*100:.1f}% E) binding={binding} | "
          f"L_hi {l_hi} L {lev} margin {margin:.0f} | liq {p_liq:.2f} ({(pe-p_liq)/pe*100:.1f}% away, req {d_liq_req*100:.1f}%) | "
          f"planned loss {risk_frac*100:.3f}% E, worst-case (stop fails) {worst/E*100:.2f}% E = {worst/(risk_frac*E):.1f}R")


def main():
    # BTCUSDT: ATR14 1h 0.71%, EWMA daily 1.74-1.81%, sample sd 2.17%; stress 16.5% (2025-10-10 low)
    size("BTCUSDT long, stop 2xATR1h", D("110000"), D("0.0071"), D("2"), D("0.0181"), D("0.0200"),
         D("0.165"), D("0.0005"), D("0.0005"), D("0.0002"), D("0.0005"), D("0.0001"), D("0.004"))
    size("BTCUSDT long, stop 0.75xATR1h", D("110000"), D("0.0071"), D("0.75"), D("0.0181"), D("0.0200"),
         D("0.165"), D("0.0005"), D("0.0005"), D("0.0002"), D("0.0005"), D("0.0001"), D("0.004"))
    # AVAXUSDT: ATR14 1h 1.61%, EWMA daily 5.08%, 30-day ref ~4.4%; stress 70.3%
    size("AVAXUSDT long, stop 2xATR1h", D("20"), D("0.0161"), D("2"), D("0.0508"), D("0.0440"),
         D("0.703"), D("0.0005"), D("0.0005"), D("0.0005"), D("0.0015"), D("0.0001"), D("0.010"))
    # XAUUSDT (TradFi): ATR14 1h 0.37%, EWMA daily 0.97%, ref ~1.2%; stress 12.9%
    size("XAUUSDT long, stop 2xATR1h", D("4000"), D("0.0037"), D("2"), D("0.0097"), D("0.0118"),
         D("0.129"), D("0.0005"), D("0.0005"), D("0.0002"), D("0.0005"), D("0.0001"), D("0.010"))
    print()
    # inverse vs linear liquidation distance at the same leverage (cum = 0)
    for lev in (2, 3, 5, 10):
        lin = (1 - liq_long_linear(D(1), D(lev), D("0.004"))) * 100
        inv = (1 - liq_long_inverse(D(1), D(lev), D("0.004"))) * 100
        inv_s = (D(1) - D("0.004")) / (1 - D(1) / lev) - 1 if lev > 1 else None
        lin_s = (1 + D(1) / lev) / (1 + D("0.004")) - 1
        print(f"lev {lev:2d}: long liq distance linear {lin:.2f}% inverse {inv:.2f}% | short linear +{lin_s*100:.2f}% inverse +{inv_s*100:.2f}%")
    print()
    # COIN-M exactness: USD loss per contract at the stop = CS * (Pe - Sx) / Pe, equal to coin loss x Sx
    cs, pe, sx, q = D("100"), D("110000"), D("108000"), D("7")
    coin_loss = q * cs * (D(1) / sx - D(1) / pe)
    print("COIN-M long 7 x 100 USD contracts, entry 110000, exit 108000:",
          "coin loss", coin_loss.quantize(D("1E-8"), rounding=ROUND_DOWN), "BTC;",
          "USD at exit", (coin_loss * sx).quantize(D("0.0001")), "= q*CS*(Pe-Sx)/Pe =",
          (q * cs * (pe - sx) / pe).quantize(D("0.0001")))


if __name__ == "__main__":
    main()
