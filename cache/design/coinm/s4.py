import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=420):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','depth5','/dapi/v1/depth',{'symbol':'BTCUSD_PERP','limit':5}),
 ('d','bookTicker_sym','/dapi/v1/ticker/bookTicker',{'symbol':'BTCUSD_PERP'}),
 ('d','bookTicker_all','/dapi/v1/ticker/bookTicker',{}),
 ('d','price_sym','/dapi/v1/ticker/price',{'symbol':'BTCUSD_PERP'}),
 ('d','premiumIndex_all','/dapi/v1/premiumIndex',{}),
 ('d','premiumIndex_pair','/dapi/v1/premiumIndex',{'pair':'BTCUSD'}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.4)
