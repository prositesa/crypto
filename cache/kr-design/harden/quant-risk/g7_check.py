"""G7 (guard, m=0.005) against the Kraken isolated line with the LIVE first-tier MMR."""
import math
F = 0.0005  # Kraken taker, the plan's f_taker
coins = {'BTC/ETH/SOL': (0.005, 100), 'XRP,ADA,LINK,NEAR,DOGE,ZEC,BNB,TAO,HYPE': (0.01, 50), 'STRK': (0.025, 20)}
for name, (mmr, vmax) in coins.items():
    m = mmr + F
    for d in (0.003, 0.005, 0.01, 0.015, 0.02):
        g7 = min(50, math.floor(1 / (4 * d + 0.005)), vmax)
        tl = math.floor(1 / (4 * d * (1 - m) + m))  # long, exact Kraken line
        ts = math.floor(1 / (4 * d * (1 + m) + m))  # short
        dl = (1 / g7 - m) / (1 - m)
        ratio = (dl - d) / d
        print(f"{name:42s} d={d:.3f} G7 L={g7:2d} rule long<={tl:2d} short<={ts:2d}  liq at G7 L: {dl*100:.2f}% from entry, {ratio:.2f}x beyond stop {'VIOLATES' if ratio < 3 else 'ok'}")
