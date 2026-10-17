"""Round-2 quant: Kraken tiers among admitted crypto PF_ (LIVE harden/exchange-facts/instruments.json)."""
import json, collections, sys
p = sys.argv[1]
d = json.load(open(p)); ins = d['instruments'] if isinstance(d, dict) else d
CATS = {'DeFi','Layer 1','Layer 2','Meme','Community','Gaming','AI','Web3','Privacy','Utility','DePIN','DEX','Infrastructure'}
adm = [i for i in ins if i.get('symbol','').startswith('PF_') and i.get('type')=='flexible_futures' and i.get('category') in CATS
       and i.get('tradeable') and not i.get('suspended') and not i.get('isExpired') and not i.get('tradfi')]
print('admitted crypto PF_', len(adm))
t1 = sorted(((x['retailMarginLevels'][0]['maintenanceMargin'], x['retailMarginLevels'][0]['initialMargin'],
              (x['retailMarginLevels'][1]['numNonContractUnits'] if len(x['retailMarginLevels'])>1 else None), x['symbol']) for x in adm), reverse=True)
print('largest first-tier MM (MM, IM, tier-2 start USD, symbol):', t1[:8])
print('smallest tier-2 start among admitted:', sorted((x['retailMarginLevels'][1]['numNonContractUnits'], x['symbol']) for x in adm if len(x['retailMarginLevels'])>1)[:6])
mx = collections.Counter(max(l['maintenanceMargin'] for l in x['retailMarginLevels']) for x in adm)
print('max MM over all tiers:', dict(mx))
print('IM/MM first tier:', dict(collections.Counter(round(x['retailMarginLevels'][0]['initialMargin']/x['retailMarginLevels'][0]['maintenanceMargin'],3) for x in adm)))
sch = collections.Counter(k for x in adm for k in (x.get('marginSchedules') or {}))
print('platform schedules among admitted:', dict(sch))
print('payward_digital_solutions in platformsPermitted:', sum('payward_digital_solutions' in x.get('platformsPermitted',[]) for x in adm))
print('makerProtectionMillis>0 among admitted:', sum(1 for x in adm if (x.get('makerProtectionMillis') or 0)>0))
print('postOnly among admitted:', [x['symbol'] for x in adm if x.get('postOnly')][:10])
fl = ['PF_XBTUSD','PF_ETHUSD','PF_ZECUSD','PF_SOLUSD','PF_XRPUSD','PF_NEARUSD','PF_HYPEUSD','PF_DOGEUSD','PF_STRKUSD','PF_LINKUSD','PF_BNBUSD','PF_TAOUSD','PF_ADAUSD']
for s in fl:
    x = next((i for i in ins if i['symbol']==s), None)
    if not x: print(s,'missing'); continue
    t = x['retailMarginLevels']
    print(s, 'MM1', t[0]['maintenanceMargin'], 'IM1', t[0]['initialMargin'], 'tier2 from', t[1]['numNonContractUnits'] if len(t)>1 else None,
          'maxFR', x.get('maxRelativeFundingRate'), 'prec', x.get('contractValueTradePrecision'), 'mpm', x.get('makerProtectionMillis'), 'sched', list((x.get('marginSchedules') or {}).keys()))
