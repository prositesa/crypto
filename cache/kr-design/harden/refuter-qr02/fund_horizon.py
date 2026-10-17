"""QR-02 refuter: how far does realised adverse funding over the next 24 h exceed the P4 estimate
(current adverse rate x n_fund) on Kraken (1 h rate x 3) and on Binance (interval rate x 3)?"""
import json, statistics as st
H = 'C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb/hist/'
def kr(c):
    d = json.load(open(H + 'kr_fund_%s.json' % c)); d = d.get('rates', d) if isinstance(d, dict) else d
    return [x['relativeFundingRate'] for x in d]
def bn(c):
    d = json.load(open(H + 'bn_fund_%s.json' % c))
    return [float(x['fundingRate']) for x in d]
def q(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(p * len(xs)))]
def run(rates, per_day, est_n, label):
    out = []
    for side in (1, -1):
        for i in range(len(rates) - per_day):
            cur = max(0.0, side * rates[i])
            est = cur * est_n
            real = sum(side * r for r in rates[i:i + per_day])
            out.append((real - est) * 1e4)
    return f"{label}: excess(real24h - est) bps p50 {q(out,.5):6.1f} p99 {q(out,.99):6.1f} p99.9 {q(out,.999):6.1f} max {max(out):6.1f}; share > 25 bps {sum(x>25 for x in out)/len(out):.4f}"
for c in ('BTC', 'ETH', 'SOL', 'NEAR', 'STRK', 'TAO', 'HYPE', 'ZEC', 'ADA', 'LINK'):
    k = kr(c)
    print(c)
    print('  ' + run(k, 24, 3, 'KR est 3 x r_1h '))
    print('  ' + run(k, 24, 24, 'KR est 24 x r_1h'))
    try:
        b = bn(c)
        # interval from data: 8 h -> 3 payments per day; 4 h -> 6
        iv = 4 if c in ('STRK', 'TAO', 'HYPE') else 8
        print('  ' + run(b, 24 // iv, 3, f'BN est 3 x r_{iv}h '))
    except FileNotFoundError:
        pass
# typical level: median |r_1h| x 21 h difference (24 h - 3 h) in bps
for c in ('BTC', 'ETH', 'SOL', 'NEAR', 'STRK'):
    k = kr(c)
    print(c, 'median |r_1h| bps', round(st.median(abs(x) for x in k) * 1e4, 3), 'p99', round(q([abs(x) for x in k], .99) * 1e4, 2), 'max', round(max(abs(x) for x in k) * 1e4, 2))

# The worst 24 h windows: the rate at entry, and what PM-6 per payment (0.25 R) vs cumulative would do.
E = 198.73; R = 0.005 * E; N = 0.25 * E
for c in ('NEAR', 'STRK', 'ZEC'):
    d = json.load(open(H + 'kr_fund_%s.json' % c)); d = d.get('rates', d)
    rel = [x['relativeFundingRate'] for x in d]
    i = max(range(len(rel) - 24), key=lambda j: sum(rel[j:j + 24]))
    w = rel[i:i + 24]
    per_hour_R = [r * N / R for r in w]
    cum = 0; close_at = None
    for h, x in enumerate(per_hour_R):
        if cum + x >= 0.25 and close_at is None:
            close_at = h; paid_at_close = cum
        cum += x
    print(c, d[i]['timestamp'], 'entry r_1h bps', round(w[0] * 1e4, 3), '24h sum bps', round(sum(w) * 1e4, 1),
          'max hourly share of R', round(max(per_hour_R), 3), 'per-payment PM-6 closes:', any(x >= 0.25 for x in per_hour_R),
          '| cumulative rule closes at hour', close_at, 'having paid', round(paid_at_close, 3) if close_at is not None else None, 'R; full 24h', round(cum, 3), 'R')
