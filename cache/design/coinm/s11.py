import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=420):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('d','expired_depth','/dapi/v1/depth',{'symbol':'BTCUSD_260925','limit':5}),
 ('d','expired_klines','/dapi/v1/klines',{'symbol':'BTCUSD_260925','interval':'1d','limit':2}),
 ('d','price_all','/dapi/v1/ticker/price',{}),
 ('d','oiHist','/futures/data/openInterestHist',{'pair':'BTCUSD','contractType':'PERPETUAL','period':'5m','limit':2}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
    if label=='price_all':
        exi = json.load(open('dapi_exchangeInfo.json')); known={s['symbol'] for s in exi['symbols']}
        print('   rows', len(j), 'extra (not in exchangeInfo):', [(r['symbol'], r['price'], r['time']) for r in j if r['symbol'] not in known])
