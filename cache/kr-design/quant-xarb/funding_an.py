"""Cross-venue funding analysis on hourly accrual grids (sign: positive = longs pay shorts)."""
import json, math, statistics as st, datetime as dt, itertools
COINS = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']
V = ['bn', 'by', 'ok', 'kr']
TAKER = {'bn': 5.0, 'by': 5.5, 'ok': 5.0, 'kr': 5.0}  # bps, entry tiers (DOC)
MAKER = {'bn': 2.0, 'by': 2.0, 'ok': 2.0, 'kr': 2.0}
HS = 3600 * 1000
def iso(ts): return int(dt.datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp() * 1000)
def load(c):
    ev = {}
    k = json.load(open(f'hist/kr_fund_{c}.json'))['rates']
    # kraken: rate for the hour starting at timestamp -> accrual hour = that hour
    ev['kr'] = {iso(x['timestamp']) // HS: x['relativeFundingRate'] for x in k}
    def spread(rows, tkey, rkey, interval_h=None):
        rows = sorted(((int(r[tkey]) // 1000 * 1000, float(r[rkey])) for r in rows))
        out = {}
        for i, (t, r) in enumerate(rows):
            h_end = (t + 30 * 1000) // HS  # payment at t covers [t-interval, t)
            iv = interval_h
            if iv is None:
                iv = 8 if i == 0 else max(1, round((t - rows[i - 1][0]) / HS))
            for h in range(h_end - iv, h_end):
                out[h] = r / iv
        return out
    ev['bn'] = spread(json.load(open(f'hist/bn_fund_{c}.json')), 'fundingTime', 'fundingRate')
    ev['by'] = spread(json.load(open(f'hist/by_fund_{c}.json')), 'fundingRateTimestamp', 'fundingRate')
    ev['ok'] = spread(json.load(open(f'hist/ok_fund_{c}.json')), 'fundingTime', 'realizedRate')
    return ev
res = {}
lines = []
for c in COINS:
    ev = load(c)
    lo = max(min(ev[v]) for v in V); hi = min(max(ev[v]) for v in V)
    hours = [h for h in range(lo, hi + 1) if all(h in ev[v] for v in V)]
    lines.append(f"{c}: overlap {len(hours)} h ({dt.datetime.utcfromtimestamp(lo*3600):%Y-%m-%d} .. {dt.datetime.utcfromtimestamp(hi*3600):%Y-%m-%d})")
    ann = {v: st.mean(ev[v][h] for h in hours) * 24 * 365 * 100 for v in V}
    lines.append('   mean funding APR %: ' + ', '.join(f"{v} {ann[v]:.2f}" for v in V))
    # pairwise differences
    for a, b in itertools.combinations(V, 2):
        d = [ (ev[a][h] - ev[b][h]) for h in hours ]
        # per-8h equivalent in bps
        m8 = st.mean(d) * 8 * 1e4; s8 = st.pstdev(d) * 8 * 1e4
        # carry backtest: decide at each 8h boundary (00/08/16) using trailing 24h mean diff; hold H; short the higher-funding venue
        C = 2 * (TAKER[a] + TAKER[b])  # 4 taker fills, bps (spreads added separately)
        for H in (24, 72, 168):
            n = 0; pnl = []; 
            for i, h in enumerate(hours):
                if h % 8 != 0 or i < 24 or i + H >= len(hours): continue
                if hours[i + H] - h != H or h - hours[i - 24] != 24: continue
                tr = st.mean(ev[a][x] - ev[b][x] for x in hours[i - 24:i])  # per hour
                exp_bps = abs(tr) * H * 1e4 * 0.5  # lambda = 0.5 haircut (MV27)
                if exp_bps >= 3 * (C + 2):  # k_c 3, +2 bps spread allowance
                    sgn = 1 if tr > 0 else -1  # short a when a pays more
                    real = sgn * sum(ev[a][x] - ev[b][x] for x in hours[i:i + H]) * 1e4
                    pnl.append(real - (C + 2))
            res[(c, a, b, H)] = pnl
        lines.append(f"   {a}-{b}: mean diff {m8:+.2f} bps/8h, sd {s8:.2f}; carry trades H24/72/168: " +
                     '; '.join(f"n={len(res[(c,a,b,H)])} net_mean={st.mean(res[(c,a,b,H)]):+.1f}bps" if res[(c,a,b,H)] else 'n=0' for H in (24, 72, 168)))
print('\n'.join(lines))
json.dump({str(k): v for k, v in res.items()}, open('funding_carry_trades.json', 'w'))
