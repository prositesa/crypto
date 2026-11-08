"""Two bounded unsigned public reads; engineering evidence, never a native risk cut."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

q=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1')
q.mkdir(parents=True,exist_ok=True)
out=q/'PUBLIC_READ_MEASUREMENT.json'
assert not out.exists(), 'Keep the original observation; do not silently repeat public requests'
result={'utc':datetime.now(timezone.utc).isoformat(),'kind':'UNSIGNED_PUBLIC_READ_ENGINEERING_DIAGNOSTIC_NOT_NATIVE_TEST_OR_FINANCIAL_SOURCE','observations':[]}
for name,url in [
    ('server_time','https://fapi.binance.com/fapi/v1/time'),
    ('usdm_funding_history','https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1'),
]:
    row={'operation':name,'url':url}
    try:
        with urlopen(Request(url,headers={'Accept':'application/json'}),timeout=10) as response:
            raw=response.read(65537)
            row.update(status=response.status,final_url=response.url,body_sha256=hashlib.sha256(raw).hexdigest(),body_size=len(raw),headers={n:response.headers.get_all(n) for n in ['Date','X-MBX-USED-WEIGHT-1M','Age','X-Cache']})
            if len(raw)>65536 or response.status!=200 or response.url!=url:
                raise ValueError('unqualified response status, origin or body cap')
            body=json.loads(raw)
            row['body']=body
            row['status_kind']='PUBLIC_DATA_ONLY'
    except (HTTPError,URLError,TimeoutError,ValueError,OSError) as error:
        row.update(status_kind='UNQUALIFIED_PUBLIC_READ',error_type=type(error).__name__,http_status=getattr(error,'code',None))
        result['observations'].append(row)
        break
    result['observations'].append(row)
result['weight_upper_bound_qualification']='NOT_QUALIFIED'
if len(result['observations'])==2 and all(r['status_kind']=='PUBLIC_DATA_ONLY' for r in result['observations']):
    first,last=result['observations']
    try:
        dates=[parsedate_to_datetime(r['headers']['Date'][0]) for r in [first,last]]
        marks=[]
        for row in [first,last]:
            headers=row['headers']
            values=headers['X-MBX-USED-WEIGHT-1M']
            assert type(values) is list and len(values)==1 and values[0].isascii() and values[0].isdecimal()
            assert headers['Age'] is None or headers['Age']==['0']
            assert not any('HIT' in v.upper() for v in headers['X-Cache'] or [])
            marks.append(int(values[0]))
        same_minute=dates[0].strftime('%Y%m%d%H%M')==dates[1].strftime('%Y%m%d%H%M')
        assert same_minute and dates[0]<=dates[1] and 0<=marks[1]-marks[0]<=1
        result['weight_upper_bound_qualification']='BOUNDED_OBSERVATION_AT_MOST_1_NOT_A_PERMANENT_EXCHANGE_GUARANTEE'
        result['used_weight_delta']=marks[1]-marks[0]
    except (AssertionError,IndexError,KeyError,TypeError,ValueError):
        pass
result['remaining']='This is not an owned observed clock/prediction/currentness/native publication. Shared documented500/5min quota, exact regular-vs-special settled history, original observed transport, and actual paired native funding issuer remain required.'
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'qualification':result['weight_upper_bound_qualification'],'statuses':[r['status_kind'] for r in result['observations']]}))
