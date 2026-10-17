import json
from datetime import datetime, timezone
j = json.load(open('dapi_exchangeInfo.json'))
syms = j['symbols']
def d(ms): return datetime.fromtimestamp(ms/1000, timezone.utc).strftime('%Y-%m-%d %H:%M')
print(f"{'symbol':16s} {'pair':8s} {'type':16s} {'size':>4s} {'margin':6s} {'base':5s} {'pp':>2s} {'qp':>2s} {'bap':>3s} {'tick':>10s} {'step':>6s} {'minQty':>6s} {'delivery':16s} {'onboard':16s}")
for s in syms:
    f = {x['filterType']: x for x in s['filters']}
    pf = f['PRICE_FILTER']; lf = f['LOT_SIZE']
    print(f"{s['symbol']:16s} {s['pair']:8s} {s['contractType']:16s} {s['contractSize']:4d} {s['marginAsset']:6s} {s['baseAsset']:5s} {s['pricePrecision']:2d} {s['quantityPrecision']:2d} {s['baseAssetPrecision']:3d} {pf['tickSize']:>10s} {lf['stepSize']:>6s} {lf['minQty']:>6s} {d(s['deliveryDate']):16s} {d(s['onboardDate']):16s}")
btc = [s for s in syms if s['symbol']=='BTCUSD_PERP'][0]
print(json.dumps(btc, indent=1))
dl = [s for s in syms if s['contractType']=='CURRENT_QUARTER' and s['pair']=='BTCUSD'][0]
print(json.dumps({k:v for k,v in dl.items() if k not in ('filters',)}, indent=1))
from collections import Counter
print(Counter(x['filterType'] for s in syms for x in s['filters']))
print(Counter(tuple(s['orderTypes']) for s in syms))
print(Counter(tuple(s['timeInForce']) for s in syms))
print(Counter(tuple(s['permissionSets']) for s in syms))
print(Counter(s['maxMoveOrderLimit'] for s in syms))
print('liquidationFee', Counter(s['liquidationFee'] for s in syms), 'marketTakeBound', Counter(s['marketTakeBound'] for s in syms))
print('underlyingSubType', Counter(tuple(s['underlyingSubType']) for s in syms))
print('triggerProtect', Counter(s['triggerProtect'] for s in syms))
