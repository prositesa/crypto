import json
ex = json.load(open('dapi_exchangeInfo.json'))
known = {s['symbol'] for s in ex['symbols']}
bt = json.load(open('out/08_bookTicker_all.json'))
print('bookTicker rows', len(bt), 'keys', list(bt[0].keys()))
extra = [r for r in bt if r['symbol'] not in known]
print('not in exchangeInfo:', [(r['symbol'], r['bidPrice'], r['bidQty'], r['askPrice'], r['askQty'], r['time']) for r in extra])
missing = known - {r['symbol'] for r in bt}
print('in exchangeInfo but not in bookTicker:', missing)
pi_all = json.load(open('out/10_premiumIndex_all.json'))
pi_pair = json.load(open('out/11_premiumIndex_pair.json'))
print('premiumIndex all', len(pi_all), 'pair', len(pi_pair), 'pair-param symbols', sorted({r['pair'] for r in pi_pair}) == sorted({r['pair'] for r in pi_all}))
print('keys', list(pi_all[0].keys()))
print('symbols not in exchangeInfo in premiumIndex:', [r['symbol'] for r in pi_all if r['symbol'] not in known])
for r in pi_all:
    if r['symbol'] in ('BTCUSD_PERP','BTCUSD_261225','BTCUSD_270326'): print(r)
print('lastFundingRate/interest on delivery rows:', {(r['lastFundingRate'], r['interestRate'], r['nextFundingTime']) for r in pi_all if 'PERP' not in r['symbol']})
p = json.load(open('out/09_price_sym.json')); print(p)
print(json.load(open('out/07_bookTicker_sym.json')))
for l in open('log.jsonl'):
    r = json.loads(l); print(r['n'], r['host'], r['label'], r['status'], r['uw1m'], r['minute'], r['local_utc'], r['ms'])
