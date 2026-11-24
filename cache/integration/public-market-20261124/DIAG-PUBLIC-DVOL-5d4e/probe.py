import json,runpy,time,urllib.parse
api=runpy.run_path('/work/scripts/public_market_history.py',run_name='dvol_behavior_probe')
http=api['PublicHTTP']()
records=[]
def capture(currency,resolution,start,end,phase):
    params={'currency':currency,'resolution':resolution,'start_timestamp':start,'end_timestamp':end}
    response=json.loads(http.small(api['DVOL_URL']+'?'+urllib.parse.urlencode(params)))
    error=None
    try: api['validate_dvol'](response,start,end)
    except api['RefusedError'] as exc: error=str(exc)
    result={'request':params,'phase':phase,'response':response,'validation_error':error}
    records.append(result)
    return result
before={}
periods={'1':1000,'60':60000,'1D':86400000}
target=api['utc_ms']()
for currency in ('BTC','ETH'):
    for resolution,interval in periods.items():
        before[(currency,resolution)]=capture(currency,resolution,max(0,target-max(120000,2*interval)),target,'before')
time.sleep(8)
new_target=api['utc_ms']()
summary=[]
for (currency,resolution),first in before.items():
    later=capture(currency,resolution,first['request']['start_timestamp'],new_target,'later_overlap')
    narrow=capture(currency,resolution,target+1,new_target,'actual_old_checkpoint_catchup')
    earlier={row[0]:row for row in first['response'].get('result',{}).get('data',[])}
    newer={row[0]:row for row in later['response'].get('result',{}).get('data',[])}
    caught={row[0]:row for row in narrow['response'].get('result',{}).get('data',[])}
    revised=[{'timestamp':stamp,'before':earlier[stamp],'after':row} for stamp,row in newer.items() if stamp in earlier and earlier[stamp]!=row]
    missed=[{'timestamp':stamp,'row':row,'seen_before':stamp in earlier} for stamp,row in newer.items() if stamp<=target and stamp not in caught and (stamp not in earlier or earlier[stamp]!=row)]
    summary.append({'currency':currency,'resolution':resolution,'old_target':target,'new_target':new_target,
        'first_rows':len(earlier),'later_rows':len(newer),'narrow_rows':len(caught),
        'revised':revised,'missed_new_or_revised':missed,'narrow_validation_error':narrow['validation_error']})
print('PUBLIC-DVOL-RAW '+json.dumps(records,separators=(',',':')),flush=True)
print('PUBLIC-DVOL-SUMMARY '+json.dumps(summary,separators=(',',':')),flush=True)
if any(record['response'].get('error') for record in records):
    raise RuntimeError('actual provider returned JSON-RPC error; see preserved raw records')
