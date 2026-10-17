"""Non-overlapping cross-venue funding carry, ex-ante rule, full costs (4 takers + both spreads), 13 Kraken-floor coins.
Rule (SL-C8 with Kraken): every 8h boundary, if no position in the coin: f_hat = trailing-24h mean hourly diff (a minus b);
enter short the higher-funding venue / long the lower when 0.5*|f_hat|*H >= k*C; hold H hours; one position per coin."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, itertools, statistics as st, math, collections
import funding_an as F
rows = [json.loads(l) for l in open('snaps.jsonl')]
SPREAD = collections.defaultdict(dict)
for c in ['BTC','ETH','SOL','XRP','DOGE','LINK','ADA','BNB','HYPE','NEAR','STRK','TAO','ZEC','BAT','INJ','TIA','CRV','SUI','AVAX']:
    for v, key in (('kr', 'k'), ('bn', 'b'), ('by', 'y'), ('ok', 'o')):
        xs = [1e4 * (r['c'][c][key][1] - r['c'][c][key][0]) / ((r['c'][c][key][1] + r['c'][c][key][0]) / 2) for r in rows if c in r['c'] and key in r['c'][c] and r['c'][c][key][0]]
        SPREAD[c][v] = st.median(xs) if xs else 5.0
COINS = ['BTC','ETH','SOL','XRP','DOGE','LINK','ADA','BNB','HYPE','NEAR','STRK','TAO','ZEC', 'BAT','INJ','TIA','CRV','SUI','AVAX']
FLOOR = {'BTC','ETH','SOL','XRP','DOGE','LINK','ADA','BNB','HYPE','NEAR','STRK','TAO','ZEC'}
summary = []
for k in (2, 3):
  for H in (72, 168, 336):
    tot = []; per = {}
    for c in COINS:
        try: ev = F.load(c)
        except Exception: continue
        hours = sorted(set.intersection(*[set(ev[v]) for v in F.V]))
        busy_until = -1; trades = []
        for i, h in enumerate(hours):
            if h % 8 or i < 24 or i + H >= len(hours) or h < busy_until: continue
            if hours[i + H] - h != H: continue
            best = None
            for a, b in itertools.combinations(F.V, 2):
                C = 2 * (F.TAKER[a] + F.TAKER[b]) + SPREAD[c][a] + SPREAD[c][b]
                tr = st.mean(ev[a][x] - ev[b][x] for x in hours[i - 24:i])
                e = 0.5 * abs(tr) * H * 1e4
                if e >= k * C and (best is None or e - C > best[0]):
                    best = (e - C, a, b, tr, C)
            if best:
                _, a, b, tr, C = best
                s = 1 if tr > 0 else -1
                real = s * sum(ev[a][x] - ev[b][x] for x in hours[i:i + H]) * 1e4
                trades.append((real - C, a, b, h)); busy_until = h + H
        if trades: per[c] = (len(trades), round(st.mean(t[0] for t in trades), 1), round(sum(t[0] for t in trades), 1), collections.Counter(f"{t[1]}-{t[2]}" for t in trades).most_common(2))
        tot += [t[0] for t in trades]
    print(f"k={k} H={H}h: trades {len(tot)}, mean net {st.mean(tot):+.1f} bps, win {sum(t>0 for t in tot)/max(1,len(tot)):.2f}" if tot else f"k={k} H={H}: none")
    for c, v in per.items(): print('    ', c, 'FLOOR' if c in FLOOR else 'below-floor', v)
print('Kraken median quoted spread bps:', {c: round(SPREAD[c]['kr'], 1) for c in COINS})
