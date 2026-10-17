import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=520):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','klines_perp','/dapi/v1/klines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':3}),
 ('d','klines_pairname','/dapi/v1/klines',{'symbol':'BTCUSD','interval':'1m','limit':2}),
 ('d','contKlines','/dapi/v1/continuousKlines',{'pair':'BTCUSD','contractType':'PERPETUAL','interval':'1m','limit':2}),
 ('d','indexKlines','/dapi/v1/indexPriceKlines',{'pair':'BTCUSD','interval':'1m','limit':2}),
 ('d','markKlines','/dapi/v1/markPriceKlines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':2}),
 ('d','premKlines','/dapi/v1/premiumIndexKlines',{'symbol':'BTCUSD_PERP','interval':'1m','limit':2}),
 ('d','openInterest_perp','/dapi/v1/openInterest',{'symbol':'BTCUSD_PERP'}),
 ('d','openInterest_dlv','/dapi/v1/openInterest',{'symbol':'BTCUSD_261225'}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
