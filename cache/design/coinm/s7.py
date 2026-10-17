import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=520):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','trades','/dapi/v1/trades',{'symbol':'BTCUSD_PERP','limit':3}),
 ('d','aggTrades','/dapi/v1/aggTrades',{'symbol':'BTCUSD_PERP','limit':3}),
 ('d','fundingRate_perp','/dapi/v1/fundingRate',{'symbol':'BTCUSD_PERP','limit':3}),
 ('d','fundingRate_dlv','/dapi/v1/fundingRate',{'symbol':'BTCUSD_261225','limit':3}),
 ('d','fundingInfo','/dapi/v1/fundingInfo',{}),
 ('d','constituents','/dapi/v1/constituents',{'symbol':'BTCUSD_PERP'}),
 ('d','ticker24_sym','/dapi/v1/ticker/24hr',{'symbol':'BTCUSD_PERP'}),
 ('d','premiumIndex_sym','/dapi/v1/premiumIndex',{'symbol':'BTCUSD_PERP'}),
 ('d','bookTicker_pair','/dapi/v1/ticker/bookTicker',{'pair':'BTCUSD'}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
