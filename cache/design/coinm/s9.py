import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json, time
def show(j, n=300):
    t = json.dumps(j, separators=(',',':'))
    print('   ->', t[:n] + ('...' if len(t)>n else ''), '| len', (len(j) if isinstance(j,(list,dict)) else '-'))
calls = [
 ('f','CM_depth','/fapi/v1/depth',{'symbol':'BTCUSD_PERP','limit':5}),
 ('f','CM_bookTicker','/fapi/v1/ticker/bookTicker',{'symbol':'BTCUSD_PERP'}),
 ('f','CM_premiumIndex','/fapi/v1/premiumIndex',{'symbol':'BTCUSD_PERP'}),
 ('f','CM_openInterest','/fapi/v1/openInterest',{'symbol':'BTCUSD_PERP'}),
 ('f','CM_price','/fapi/v1/ticker/price',{'symbol':'BTCUSD_PERP'}),
 ('f','CM_trades','/fapi/v1/trades',{'symbol':'BTCUSD_PERP','limit':1}),
 ('f','CM_exchangeInfo_uses','/fapi/v1/ticker/24hr',{'symbol':'BTCUSD_PERP'}),
]
for host,label,path,params in calls:
    st,h,j = rest.get(host,label,path,params)
    show(j)
    time.sleep(0.5)
