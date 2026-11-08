"""Bound missing-header diagnostic with surrounding known weight-1 public time reads."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import hashlib
import json

q=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/funding-native-facts-v1')
out=q/'PUBLIC_WEIGHT_COUNTER_V2.json'
assert not out.exists()
result={'utc':datetime.now(timezone.utc).isoformat(),'reason':'First successful funding read returned NO used-weight header; original bd05 measurement remains unqualified. Exactly one bounded three-read diagnostic, no loop.','kind':'PUBLIC_ENGINEERING_DIAGNOSTIC_NOT_NATIVE_OR_FINANCIAL_AUTHORITY','rows':[]}
for name,url in [('before_time','https://fapi.binance.com/fapi/v1/time'),('funding','https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1'),('after_time','https://fapi.binance.com/fapi/v1/time')]:
    row={'operation':name,'url':url}
    try:
        with urlopen(Request(url,headers={'Accept':'application/json'}),timeout=10) as response:
            raw=response.read(65537)
            row.update(status=response.status,final_url=response.url,headers={n:response.headers.get_all(n) for n in ['Date','X-MBX-USED-WEIGHT-1M','Age','X-Cache']},body_sha256=hashlib.sha256(raw).hexdigest(),size=len(raw))
            if response.status!=200 or len(raw)>65536 or response.url!=url:
                raise ValueError('status, origin or cap mismatch')
            row['body']=json.loads(raw)
            row['accepted']=True
    except (HTTPError,URLError,TimeoutError,OSError,ValueError) as error:
        row.update(accepted=False,error_type=type(error).__name__,http_status=getattr(error,'code',None))
        result['rows'].append(row)
        break
    result['rows'].append(row)
result['qualification']='UNQUALIFIED'
try:
    assert len(result['rows'])==3 and all(row['accepted'] for row in result['rows'])
    dates=[]
    for row in result['rows']:
        headers=row['headers']; date=headers['Date']
        assert type(date) is list and len(date)==1
        dates.append(parsedate_to_datetime(date[0]))
        assert headers['Age'] is None or headers['Age']==['0']
        assert not any('HIT' in value.upper() for value in headers['X-Cache'] or [])
    assert dates==sorted(dates) and len({d.strftime('%Y%m%d%H%M') for d in dates})==1
    marks=[]
    for row in [result['rows'][0],result['rows'][2]]:
        mark=row['headers']['X-MBX-USED-WEIGHT-1M']
        assert type(mark) is list and len(mark)==1 and mark[0].isascii() and mark[0].isdecimal()
        marks.append(int(mark[0]))
    delta=marks[1]-marks[0]
    assert 1<=delta<=2
    result.update(qualification='BOUNDED_PUBLIC_COUNTER_OBSERVATION_ONLY',total_counter_delta=delta,funding_increment_upper_bound=delta-1,reasoning='Subtract documented weight1 of final time call; unrelated same-IP charges can only increase this observed bound. One sample is not a permanent API-weight guarantee.')
except (AssertionError,IndexError,KeyError,TypeError,ValueError):
    pass
result['required_remaining']='Documented shared500/5min admission plus existing global budget/ban/throttle; real original observed transport and clock; actual paired current estimate and last settled funding data; source provenance/native/GR1 qualification. No guessed rates/zero substitution or new monetary policy.'
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'qualification':result['qualification'],'counter_delta':result.get('total_counter_delta'),'funding_increment_upper_bound':result.get('funding_increment_upper_bound')}))
