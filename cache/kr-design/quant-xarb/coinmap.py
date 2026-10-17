"""Canonical coin map across the four venues from the universe snapshots (raw/*_u.json)."""
import json, re
def L(n): return json.load(open('raw/'+n))['data']
def build():
    ki = L('kr_instruments.json')['instruments']
    kr = {}
    for i in ki:
        if i['symbol'].startswith('PF_') and i.get('tradeable') and i.get('quote') == 'USD':
            kr[i['base'].upper()] = i['symbol']
    bn = {}
    for x in L('bn_premium_u.json'):
        s = x['symbol']
        if s.endswith('USDT') and '_' not in s:
            bn[s[:-4]] = s
    byi = L('by_instr_u.json')['result']['list']
    by = {}
    for i in byi:
        if i.get('contractType') == 'LinearPerpetual' and i.get('quoteCoin') == 'USDT' and i.get('status') == 'Trading':
            by[i['baseCoin']] = i['symbol']
    ok = {}
    okv = {}
    for i in L('ok_instr_u.json')['data']:
        if i['instId'].endswith('-USDT-SWAP') and i.get('state') == 'live':
            b = i['instId'][:-10]
            ok[b] = i['instId']; okv[b] = float(i['ctVal'])
    return kr, bn, by, ok, okv
if __name__ == '__main__':
    kr, bn, by, ok, okv = build()
    print('kraken PF', len(kr), 'binance', len(bn), 'bybit', len(by), 'okx', len(ok))
    common = sorted(set(kr) & set(bn) & set(by) & set(ok))
    print('common all four', len(common))
    print(' '.join(common))
    # multiplier-named on some venues
    mult = [k for k in kr if k not in bn and ('1000'+k) in bn]
    print('kraken base with 1000x on binance:', mult)
    print('kraken-only vs binance:', sorted(set(kr)-set(bn)-set('1000'+k for k in [])) [:60])
