import json, collections, datetime
d = json.load(open('out/02_exchangeInfo.json', encoding='utf-8'))
S = d['symbols']
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')
print("futuresType", d.get('futuresType'))
print("--- delivery contracts")
for s in S:
    if s['contractType'] in ('CURRENT_QUARTER','NEXT_QUARTER'):
        print(s['symbol'], s['pair'], s['contractType'], s['status'], 'onboard', ts(s['onboardDate']), 'delivery', ts(s['deliveryDate']), s['quoteAsset'], s['marginAsset'], s['underlyingType'])
print("--- non-trading symbols that are not PERPETUAL SETTLING: ")
for s in S:
    if s['status']=='PENDING_TRADING': print(json.dumps({k:v for k,v in s.items() if k!='filters'})[:800]); print([f['filterType'] for f in s['filters']])
print("--- SETTLING sample (3) + deliveryDate stats")
st=[s for s in S if s['status']=='SETTLING']
for s in st[:3]: print(s['symbol'], s['contractType'], 'onboard', ts(s['onboardDate']), 'delivery', ts(s['deliveryDate']))
print("settling delivery dates:", collections.Counter(ts(s['deliveryDate'])[:10] for s in st).most_common(8))
print("--- deliveryDate on TRADING perps:", collections.Counter(ts(s['deliveryDate'])[:10] for s in S if s['status']=='TRADING' and s['contractType']=='PERPETUAL').most_common(3))
print("--- TradFi")
tf=[s for s in S if s['contractType']=='TRADIFI_PERPETUAL']
print(len(tf), collections.Counter((s['underlyingType'], tuple(s['underlyingSubType'])) for s in tf).most_common(30))
print("quote/margin", collections.Counter((s['quoteAsset'], s['marginAsset']) for s in tf))
print("tradifi deliveryDate", collections.Counter(ts(s['deliveryDate'])[:10] for s in tf).most_common(3))
print("tradifi sample", [s['symbol'] for s in tf[:40]])
print("--- all-universe quote/margin by type")
print(collections.Counter((s['contractType'], s['quoteAsset'], s['marginAsset']) for s in S if s['status']=='TRADING'))
print("--- underlyingType over trading perps", collections.Counter((s['underlyingType']) for s in S if s['status']=='TRADING' and s['contractType']=='PERPETUAL'))
print("--- permissionSets", collections.Counter(json.dumps(s['permissionSets']) for s in S).most_common(5))
print("--- timeInForce", collections.Counter(tuple(s['timeInForce']) for s in S).most_common(5))
print("--- orderTypes", collections.Counter(tuple(s['orderTypes']) for s in S).most_common(6))
print("--- maxMoveOrderLimit", collections.Counter(s['maxMoveOrderLimit'] for s in S).most_common(5))
print("--- filterTypes (all)", collections.Counter(f['filterType'] for s in S for f in s['filters']))
print("--- filterType sets: perp vs tradifi")
def fset(s): return tuple(f['filterType'] for f in s['filters'])
print(collections.Counter(fset(s) for s in S if s['contractType']=='PERPETUAL' and s['status']=='TRADING').most_common(3))
print(collections.Counter(fset(s) for s in tf).most_common(3))
print("--- marketTakeBound/triggerProtect/liq/maint/req  perp vs tradifi")
for name,grp in (('perp',[s for s in S if s['contractType']=='PERPETUAL' and s['status']=='TRADING']),('tradifi',tf),('deliv',[s for s in S if s['contractType'].endswith('QUARTER')])):
    print(name, 'mtb', collections.Counter(s['marketTakeBound'] for s in grp).most_common(4), 'trig', collections.Counter(s['triggerProtect'] for s in grp).most_common(4), 'liqFee', collections.Counter(s['liquidationFee'] for s in grp).most_common(4), 'maint', collections.Counter(s['maintMarginPercent'] for s in grp).most_common(3), 'req', collections.Counter(s['requiredMarginPercent'] for s in grp).most_common(3))
