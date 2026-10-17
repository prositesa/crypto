import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=300):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','UM_klines','/dapi/v1/klines',{'symbol':'BTCUSDT','interval':'1m','limit':2}),
 ('d','UM_markKlines','/dapi/v1/markPriceKlines',{'symbol':'BTCUSDT','interval':'1m','limit':2}),
 ('d','UM_contKlines','/dapi/v1/continuousKlines',{'pair':'BTCUSDT','contractType':'PERPETUAL','interval':'1m','limit':2}),
 ('d','UM_indexKlines','/dapi/v1/indexPriceKlines',{'pair':'BTCUSDT','interval':'1m','limit':2}),
 ('d','UM_premKlines','/dapi/v1/premiumIndexKlines',{'symbol':'BTCUSDT','interval':'1m','limit':2}),
 ('d','UM_depth','/dapi/v1/depth',{'symbol':'BTCUSDT','limit':5}),
 ('d','UM_premiumIndex','/dapi/v1/premiumIndex',{'symbol':'BTCUSDT'}),
 ('d','UM_bookTicker','/dapi/v1/ticker/bookTicker',{'symbol':'BTCUSDT'}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
