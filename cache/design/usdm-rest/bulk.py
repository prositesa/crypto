import json, collections, datetime
ei = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = {s['symbol']: s for s in ei['symbols']}
trading = {k for k, s in S.items() if s['status'] == 'TRADING'}
def fam(sym):
    s = S.get(sym)
    return (s['contractType'], s['status']) if s else ('UNKNOWN', '-')
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M:%S')
def load(n): return json.load(open(n, encoding='utf-8'))
for name in ['out/30_premIdx_all.json', 'out/31_bookTicker_all.json', 'out/32_price_v2_all.json', 'out/33_ticker24_all.json']:
    j = load(name)
    syms = [r['symbol'] for r in j]
    print("==", name, "rows", len(j), "unique", len(set(syms)), "keys", list(j[0].keys()))
    print("   family counts", collections.Counter(fam(s) for s in syms))
    print("   TRADING not present:", sorted(trading - set(syms))[:10], len(trading - set(syms)))
    print("   not in exchangeInfo:", [s for s in syms if s not in S][:10])
    print("   first row", json.dumps(j[0]))
    print("   types", {k: type(v).__name__ for k, v in j[0].items()})
    for r in j:
        if r['symbol'] in ('BTCUSDT_261225', 'XAUUSDT'): print("   ", json.dumps(r))
