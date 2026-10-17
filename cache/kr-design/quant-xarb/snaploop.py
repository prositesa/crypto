"""Repeated keyless snapshots of top-of-book and funding on Kraken, Binance, Bybit and OKX.
Usage: python -I snaploop.py <minutes> <period_s>
Writes snaps.jsonl (one row per snapshot: per venue local t_send/t_recv, server ts, and per coin bid/ask/funding).
"""
import sys, os, time, json, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net, coinmap
kr, bn, by, ok, okv = coinmap.build()
common = sorted(set(kr) & set(bn) & set(by) & set(ok))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snaps.jsonl')
def f(x):
    try: return float(x)
    except: return None
def job(name, url, w, res):
    t_send = time.time()
    try:
        d, t0, el, h = net.get(url, weight=w)
        res[name] = (t_send, time.time(), d)
    except Exception as e:
        res[name] = (t_send, time.time(), {'error': str(e)[:300]})
def snap(i):
    jobs = [('kr', 'https://futures.kraken.com/derivatives/api/v3/tickers', 1),
            ('bnb', 'https://fapi.binance.com/fapi/v1/ticker/bookTicker', 5),
            ('by', 'https://api.bybit.com/v5/market/tickers?category=linear', 1),
            ('okt', 'https://www.okx.com/api/v5/market/tickers?instType=SWAP', 1)]
    if i % 3 == 0:
        jobs += [('bnp', 'https://fapi.binance.com/fapi/v1/premiumIndex', 10),
                 ('okf', 'https://www.okx.com/api/v5/public/funding-rate?instId=ANY', 1),
                 ('fx', 'https://api.kraken.com/0/public/Ticker?pair=USDTUSD,USDCUSD', 1)]
    res = {}
    th = [threading.Thread(target=job, args=(n, u, w, res)) for n, u, w in jobs]
    for t in th: t.start()
    for t in th: t.join()
    row = {'i': i, 'meta': {k: [v[0], v[1], ('error' in v[2]) if isinstance(v[2], dict) else False] for k, v in res.items()}, 'c': {}}
    # parse
    K = {}
    if 'tickers' in res['kr'][2]:
        row['kr_server'] = res['kr'][2].get('serverTime')
        for x in res['kr'][2]['tickers']: K[x['symbol']] = x
    B = {x['symbol']: x for x in res['bnb'][2]} if isinstance(res['bnb'][2], list) else {}
    Y = {}
    if isinstance(res['by'][2], dict) and 'result' in res['by'][2]:
        row['by_time'] = res['by'][2].get('time')
        Y = {x['symbol']: x for x in res['by'][2]['result']['list']}
    O = {x['instId']: x for x in res['okt'][2].get('data', [])} if isinstance(res['okt'][2], dict) else {}
    BP = {x['symbol']: x for x in res['bnp'][2]} if 'bnp' in res and isinstance(res['bnp'][2], list) else {}
    OF = {x['instId']: x for x in res['okf'][2].get('data', [])} if 'okf' in res and isinstance(res['okf'][2], dict) else {}
    if 'fx' in res and isinstance(res['fx'][2], dict) and 'result' in res['fx'][2]:
        r = res['fx'][2]['result']
        row['fx'] = {k: [f(v['b'][0]), f(v['a'][0])] for k, v in r.items()}
    for s in ('PF_USDTUSD', 'PF_USDCUSD'):
        if s in K: row.setdefault('krstable', {})[s] = [K[s].get('bid'), K[s].get('ask'), K[s].get('markPrice'), K[s].get('indexPrice'), K[s].get('relativeFundingRate')]
    for c in common:
        e = {}
        k = K.get(kr[c])
        if k: e['k'] = [k.get('bid'), k.get('ask'), k.get('markPrice'), k.get('indexPrice'), k.get('relativeFundingRate'), k.get('relativeFundingRatePrediction')]
        b = B.get(bn[c])
        if b: e['b'] = [f(b['bidPrice']), f(b['askPrice']), b.get('time')]
        if c == 'BTC' or c == 'ETH':
            pass
        bp = BP.get(bn[c])
        if bp: e['bf'] = [f(bp['markPrice']), f(bp['indexPrice']), f(bp['lastFundingRate']), bp.get('nextFundingTime')]
        y = Y.get(by[c])
        if y: e['y'] = [f(y.get('bid1Price')), f(y.get('ask1Price')), f(y.get('markPrice')), f(y.get('indexPrice')), f(y.get('fundingRate')), y.get('nextFundingTime')]
        o = O.get(ok[c])
        if o: e['o'] = [f(o.get('bidPx')), f(o.get('askPx')), o.get('ts')]
        of = OF.get(ok[c])
        if of: e['of'] = [f(of.get('fundingRate')), of.get('fundingTime'), of.get('nextFundingTime')]
        row['c'][c] = e
    with open(OUT, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(row) + '\n')
if __name__ == '__main__':
    minutes = float(sys.argv[1]); period = float(sys.argv[2])
    end = time.time() + minutes * 60
    i = 0
    while time.time() < end:
        t0 = time.time()
        try:
            snap(i)
        except Exception as e:
            print('snap error', i, e, flush=True)
        i += 1
        dt = period - (time.time() - t0)
        if dt > 0: time.sleep(dt)
    print('done', i, flush=True)
