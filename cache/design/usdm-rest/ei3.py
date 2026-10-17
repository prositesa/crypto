import json, collections, datetime
d = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = {s['symbol']: s for s in d['symbols']}
def show(sym):
    s = S[sym]
    t = {k: v for k, v in s.items() if k != 'filters'}
    print(sym, json.dumps(t, separators=(',',':')))
    for f in s['filters']: print("    ", json.dumps(f, separators=(',',':')))
print("quote U/BTC/USD1:", [(s['symbol'], s['contractType'], s['quoteAsset'], s['status']) for s in S.values() if s['quoteAsset'] in ('U','BTC','USD1')])
print("FX:", [s['symbol'] for s in S.values() if s['underlyingType']=='FX'])
print("PREMARKET:", [s['symbol'] for s in S.values() if s['underlyingType']=='PREMARKET'])
print("COMMODITY:", [s['symbol'] for s in S.values() if s['underlyingType']=='COMMODITY'])
print("KR/CN/HK:", [(s['symbol'],s['underlyingType']) for s in S.values() if s['underlyingType'] in ('KR_EQUITY','CN_EQUITY','HK_EQUITY')][:40])
print("INDEX:", [s['symbol'] for s in S.values() if s['underlyingType']=='INDEX'])
for sym in ['BTCUSDT','BTCUSDT_261225','XAUUSDT','TSLAUSDT']:
    show(sym)
