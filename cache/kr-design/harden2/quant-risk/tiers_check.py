"""Round-2 quant: compare marginLevels with retailMarginLevels, platform schedules, first-tier MM among admitted crypto PF_."""
import json, collections
d = json.load(open('C:/Users/NSDAA/CRYPTO/.cache/kr-design/harden/exchange-facts/instruments.json'))
ins = d['instruments'] if isinstance(d, dict) else d
CATS = {'DeFi','Layer 1','Layer 2','Meme','Community','Gaming','AI','Web3','Privacy','Utility','DePIN','DEX','Infrastructure'}
adm = [i for i in ins if i.get('symbol','').startswith('PF_') and i.get('category') in CATS and i.get('tradeable', True)]
print('admitted crypto PF_', len(adm))
diff = [i['symbol'] for i in adm if i.get('marginLevels') != i.get('retailMarginLevels')]
print('marginLevels != retailMarginLevels:', len(diff), diff[:10])
sched = collections.Counter(k for i in adm for k in (i.get('marginSchedules') or {}))
print('platform schedules present:', dict(sched))
mm1 = sorted(((i['retailMarginLevels'][0]['maintenanceMargin'], i['retailMarginLevels'][0]['initialMargin'], i['symbol']) for i in adm), reverse=True)
print('largest first-tier MM:', mm1[:6])
ratio = collections.Counter(round(i['retailMarginLevels'][0]['initialMargin']/i['retailMarginLevels'][0]['maintenanceMargin'],3) for i in adm)
print('IM/MM ratio first tier:', dict(ratio))
fr = collections.Counter(i.get('maxRelativeFundingRate') for i in adm)
print('maxRelativeFundingRate among admitted:', dict(fr))
for s in ('PF_XBTUSD','PF_ETHUSD','PF_SOLUSD','PF_XRPUSD','PF_DOGEUSD','PF_LINKUSD','PF_HYPEUSD','PF_ZECUSD','PF_ADAUSD','PF_NEARUSD','PF_TAOUSD','PF_STRKUSD','PF_BNBUSD'):
    i = next(x for x in ins if x['symbol'] == s)
    t = i['retailMarginLevels'][0]
    print(s, 'IM', t['initialMargin'], 'MM', t['maintenanceMargin'], 'tier2 at', i['retailMarginLevels'][1]['numNonContractUnits'] if len(i['retailMarginLevels'])>1 else None, 'maxFR', i.get('maxRelativeFundingRate'), 'minFR', i.get('minRelativeFundingRate'))
