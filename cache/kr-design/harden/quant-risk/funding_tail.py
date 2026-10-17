"""Kraken hourly funding tails on floor coins (quant-xarb LIVE files) and the per-trade risk effect."""
import json, sys
base = 'C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb/hist/kr_fund_%s.json'
E = 198.73; r = 0.005; N = 0.25 * E; d = 0.015
for c in ('STRK', 'NEAR', 'ZEC', 'TAO', 'HYPE', 'BTC'):
    rows = json.load(open(base % c)); rows = rows.get('rates', rows) if isinstance(rows, dict) else rows
    rel = [x['relativeFundingRate'] for x in rows]
    m3 = max(sum(rel[i:i+3]) for i in range(len(rel) - 3))
    m24 = max(sum(rel[i:i+24]) for i in range(len(rel) - 24))
    m72 = max(sum(rel[i:i+72]) for i in range(len(rel) - 72))
    loss24 = N * (d + 0.001 + m24)
    print(f"{c:5s} rows {len(rel)} max1h {max(rel)*1e4:6.2f} bps  max3h {m3*1e4:6.1f}  max24h {m24*1e4:6.1f}  max72h {m72*1e4:6.1f} bps;"
          f" N={N:.2f} stop 1.5% + 10 bps fees + worst 24h funding = {loss24:.2f} USD vs budget {r*E:.2f}")
