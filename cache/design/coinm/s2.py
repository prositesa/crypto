import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, json
st,h,j = rest.get('d','exchangeInfo','/dapi/v1/exchangeInfo')
json.dump(j, open('dapi_exchangeInfo.json','w'))
print(list(j.keys()))
print('rateLimits', j['rateLimits'])
print('exchangeFilters', j['exchangeFilters'], 'timezone', j['timezone'], 'serverTime', j['serverTime'])
syms = j['symbols']
print('n symbols', len(syms))
from collections import Counter
print('contractType', Counter(s['contractType'] for s in syms))
print('contractStatus', Counter(s['contractStatus'] for s in syms))
print('contractType x status', Counter((s['contractType'], s['contractStatus']) for s in syms))
print('underlyingType', Counter(s['underlyingType'] for s in syms))
print('marginAsset', Counter(s['marginAsset'] for s in syms))
print('quoteAsset', Counter(s['quoteAsset'] for s in syms))
print('contractSize', Counter(s['contractSize'] for s in syms))
print('keys of one symbol', list(syms[0].keys()))
print('pairs', len(set(s['pair'] for s in syms)))
