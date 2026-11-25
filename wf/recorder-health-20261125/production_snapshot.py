import datetime,hashlib,json,pathlib,time
P=pathlib.Path
root=P('/data/archive')
plan=json.loads((root/'manifests/public-history/aggTrades-plan.json').read_bytes())
now=time.time();present=0;stored=0;partials=[]
for row in plan['rows']:
 p=root/row['key']
 try:s=p.stat()
 except FileNotFoundError:pass
 else:
  if s.st_size==row['size']:present+=1;stored+=s.st_size
 p=p.with_name(p.name+'.public-history.part')
 try:s=p.stat()
 except FileNotFoundError:continue
 partials.append({'path':str(p),'bytes':s.st_size,'mtime_ns':s.st_mtime_ns})
day=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d')
legacy={}
for name in ('binance','bybit','okx','kraken-btc-eth','kraken-other'):
 p=P('/data/tape/xv')/name/(day+'.jsonl')
 try:s=p.stat();legacy[name]={'bytes':s.st_size,'age_s':round(time.time()-s.st_mtime,3)}
 except FileNotFoundError:legacy[name]={'missing':True}
progress={}
for name in ('binance','bybit'):
 p=P('/data/tape/public-market/progress/streams')/(name+'.json');progress[name]=json.loads(p.read_bytes())
source={}
for name in ('public_market_history.py','start-public-market.sh'):
 source[name]=hashlib.sha256((P('/data/recorder')/name).read_bytes()).hexdigest()
print(json.dumps({'observed_utc':datetime.datetime.now(datetime.UTC).isoformat(),'read_started_epoch':now,'loadavg':P('/proc/loadavg').read_text(encoding='utf-8').strip(),'source':source,'legacy_dayfiles':legacy,'stream_progress':progress,'history_status':json.loads((root/'manifests/public-history/status.json').read_bytes()),'plan_files':len(plan['rows']),'present_size_matched_files':present,'present_size_matched_bytes':stored,'pending_bytes_by_size':plan['selected_bytes']-stored,'partials':partials,'qualification':'readonly metadata sizes, not whole archive checksum proof; absent partials do not establish zero bandwidth'}))
