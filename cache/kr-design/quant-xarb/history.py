"""Keyless history pulls for the 8 study coins (paced by net.py). Writes hist/<venue>_<kind>_<coin>[_tag].json"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net, coinmap
kr, bn, by, ok, okv = coinmap.build()
COINS = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'LINK', 'SUI', 'AVAX']
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hist')
def put(name, obj):
    json.dump(obj, open(os.path.join(H, name), 'w'))
def have(name):
    return os.path.exists(os.path.join(H, name))
def g(url, w=1):
    for k in range(3):
        try:
            return net.get(url, weight=w)[0]
        except Exception as e:
            print('ERR', url, str(e)[:160], flush=True); time.sleep(5)
    return None
NOW = int(time.time())
def funding(coins=None):
    for c in (coins or COINS):
        n = f'kr_fund_{c}.json'
        if not have(n): put(n, g(f'https://futures.kraken.com/derivatives/api/v4/historicalfundingrates?symbol={kr[c]}'))
        n = f'bn_fund_{c}.json'
        if not have(n): put(n, g(f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={bn[c]}&limit=1000', 1))
        n = f'by_fund_{c}.json'
        if not have(n):
            rows = []; end = None
            for p in range(3):
                u = f'https://api.bybit.com/v5/market/funding/history?category=linear&symbol={by[c]}&limit=200' + (f'&endTime={end}' if end else '')
                d = g(u)
                L = (d or {}).get('result', {}).get('list', [])
                if not L: break
                rows += L; end = min(int(x['fundingRateTimestamp']) for x in L) - 1
            put(n, rows)
        n = f'ok_fund_{c}.json'
        if not have(n):
            rows = []; after = None
            for p in range(4):
                u = f'https://www.okx.com/api/v5/public/funding-rate-history?instId={ok[c]}&limit=100' + (f'&after={after}' if after else '')
                d = g(u)
                L = (d or {}).get('data', [])
                if not L: break
                rows += L; after = min(int(x['fundingTime']) for x in L)
            put(n, rows)
        print('funding done', c, flush=True)
def kr_candles(c, t0, t1, tag, tick='trade'):
    n = f'kr_{tick}1m_{c}_{tag}.json'
    if have(n): return
    out = []; f0 = t0
    while f0 < t1:
        d = g(f'https://futures.kraken.com/api/charts/v1/{tick}/{kr[c]}/1m?from={f0}&to={t1}')
        if not d or not d.get('candles'): break
        out += d['candles']
        last = d['candles'][-1]['time'] // 1000
        if not d.get('more_candles') or last + 60 <= f0: break
        f0 = last + 60
    put(n, out)
def bn_candles(c, t0, t1, tag):
    n = f'bn_1m_{c}_{tag}.json'
    if have(n): return
    out = []; s = t0 * 1000
    while s < t1 * 1000:
        d = g(f'https://fapi.binance.com/fapi/v1/klines?symbol={bn[c]}&interval=1m&startTime={s}&endTime={t1*1000}&limit=1500', 10)
        if not d: break
        out += d
        if len(d) < 1500: break
        s = d[-1][0] + 60000
    put(n, out)
def by_candles(c, t0, t1, tag):
    n = f'by_1m_{c}_{tag}.json'
    if have(n): return
    out = []; e = t1 * 1000
    while e > t0 * 1000:
        d = g(f'https://api.bybit.com/v5/market/kline?category=linear&symbol={by[c]}&interval=1&start={t0*1000}&end={e}&limit=1000')
        L = (d or {}).get('result', {}).get('list', [])
        if not L: break
        out += L
        e = min(int(x[0]) for x in L) - 60000
        if len(L) < 1000: break
    put(n, out)
def ok_candles(c, t0, t1, tag, hist=False):
    n = f'ok_1m_{c}_{tag}.json'
    if have(n): return
    out = []; after = t1 * 1000 + 60000
    ep = 'history-candles' if hist else 'candles'
    lim = 100 if hist else 300
    while after > t0 * 1000:
        d = g(f'https://www.okx.com/api/v5/market/{ep}?instId={ok[c]}&bar=1m&after={after}&limit={lim}')
        L = (d or {}).get('data', [])
        if not L: break
        out += L
        after = min(int(x[0]) for x in L)
        if len(L) < lim and not hist: break
    put(n, [x for x in out if int(x[0]) >= t0 * 1000])
if __name__ == '__main__':
    what = sys.argv[1]
    if what == 'funding': funding()
    if what == 'funding_extra': funding(sys.argv[2].split(','))
    if what == 'kb7d':
        t0, t1 = NOW - 7 * 86400, NOW
        for c in COINS:
            kr_candles(c, t0, t1, '7d'); bn_candles(c, t0, t1, '7d'); print('kb7d', c, flush=True)
    if what == 'stress':
        t0, t1 = 1760126400, 1760140800  # 2025-10-10 20:00 to 2025-10-11 00:00 UTC
        for c in COINS:
            kr_candles(c, t0, t1, 'crash'); bn_candles(c, t0, t1, 'crash'); by_candles(c, t0, t1, 'crash'); ok_candles(c, t0, t1, 'crash', hist=True)
            print('stress', c, flush=True)
    if what == 'stress2':
        t0, t1 = 1722816000, 1722844800  # 2024-08-05 00:00 to 08:00 UTC
        for c in COINS:
            kr_candles(c, t0, t1, 'aug24'); bn_candles(c, t0, t1, 'aug24'); by_candles(c, t0, t1, 'aug24'); ok_candles(c, t0, t1, 'aug24', hist=True)
            print('stress2', c, flush=True)
    if what == 'by3d':
        t0, t1 = NOW - 3 * 86400, NOW
        for c in COINS: by_candles(c, t0, t1, '3d'); print('by3d', c, flush=True)
    if what == 'ok1d':
        t0, t1 = NOW - 86400, NOW
        for c in COINS: ok_candles(c, t0, t1, '1d'); print('ok1d', c, flush=True)
    print('DONE', what, flush=True)
