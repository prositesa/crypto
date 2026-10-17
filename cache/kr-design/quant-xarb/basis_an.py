"""USD vs USDT: decompose Kraken(USD) - Binance(USDT) 1m gap into USDT/USD (Kraken index) and the perp-premium difference."""
import json, math, statistics as st, datetime as dt
def series(path, tf=lambda x: (x['time'] // 60000, float(x['close']))):
    return dict(tf(x) for x in json.load(open(path)))
fx = series('hist/kr_spot1m_USDT_7d.json')
fxp = series('hist/kr_trade1m_USDT_7d.json')
fv = [v for v in fx.values()]
print('USDT/USD Kraken index 7d: min %.5f max %.5f mean %.5f; in bps vs 1: min %.1f max %.1f' % (min(fv), max(fv), st.mean(fv), 1e4*math.log(min(fv)), 1e4*math.log(max(fv))))
# daily mean
days = {}
for t, v in fx.items(): days.setdefault(t // 1440, []).append(v)
print('daily mean USDT/USD (bps vs 1):', ', '.join(f"{dt.datetime.utcfromtimestamp(d*86400):%m-%d} {1e4*math.log(st.mean(v)):+.1f}" for d, v in sorted(days.items())))
# perp premium of PF_USDTUSD over its index
pp = [1e4 * math.log(fxp[t] / fx[t]) for t in fx if t in fxp]
print('PF_USDTUSD perp minus index (bps): mean %.1f sd %.1f' % (st.mean(pp), st.pstdev(pp)))
# 1-minute and 60-minute changes of USDT/USD (bps)
ts = sorted(fx)
ch1 = [1e4 * math.log(fx[t] / fx[t - 1]) for t in ts if t - 1 in fx]
ch60 = [1e4 * math.log(fx[t] / fx[t - 60]) for t in ts if t - 60 in fx]
q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]
print('USDT/USD change 1m: sd %.2f bps p99|.| %.2f; 60m: sd %.2f p99|.| %.2f; max|60m| %.1f' % (st.pstdev(ch1), q([abs(x) for x in ch1], .99), st.pstdev(ch60), q([abs(x) for x in ch60], .99), max(abs(x) for x in ch60)))
for c in ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']:
    K = dict((x['time'] // 60000, float(x['close'])) for x in json.load(open(f'hist/kr_trade1m_{c}_7d.json')) if float(x['volume']) > 0)
    B = dict((x[0] // 60000, float(x[4])) for x in json.load(open(f'hist/bn_1m_{c}_7d.json')))
    raw = []; adj = []
    for t in K:
        if t in B and t in fx:
            r = 1e4 * math.log(K[t] / B[t]); raw.append(r); adj.append(r - 1e4 * math.log(fx[t]))
    # daily means of adj (premium difference in USD terms)
    dd = {}
    for t in K:
        if t in B and t in fx: dd.setdefault(t // 1440, []).append(1e4 * math.log(K[t] / B[t]) - 1e4 * math.log(fx[t]))
    print(f"{c:5s} raw K/B mean {st.mean(raw):+.1f} | USD-adjusted (Kraken minus Binance x USDTUSD) mean {st.mean(adj):+.1f} sd {st.pstdev(adj):.1f}; daily means " + ' '.join(f"{st.mean(v):+.1f}" for d, v in sorted(dd.items())))
