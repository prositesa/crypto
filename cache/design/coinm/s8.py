import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=300):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','constituents_pair','/dapi/v1/constituents',{'symbol':'BTCUSD'}),
 ('f','CM_klines','/fapi/v1/klines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':2}),
 ('f','CM_klines_dlv','/fapi/v1/klines',{'symbol':'BTCUSD_261225','interval':'1m','limit':2}),
 ('f','CM_contKlines','/fapi/v1/continuousKlines',{'pair':'BTCUSD','contractType':'PERPETUAL','interval':'1m','limit':2}),
 ('f','CM_indexKlines','/fapi/v1/indexPriceKlines',{'pair':'BTCUSD','interval':'1m','limit':2}),
 ('f','CM_markKlines','/fapi/v1/markPriceKlines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':2}),
 ('f','CM_premKlines','/fapi/v1/premiumIndexKlines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':2}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
