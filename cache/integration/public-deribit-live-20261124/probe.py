import asyncio,base64,gzip,json,urllib.parse,urllib.request
import websockets
async def main():
    records=[]
    def get(currency,method):
        url='https://www.deribit.com/api/v2/public/'+method+'?'+urllib.parse.urlencode({'currency':currency,'kind':'option'})
        with urllib.request.urlopen(url,timeout=20) as response:
            body=response.read(8*1024*1024)
            return {'kind':'http','currency':currency,'method':method,'status':response.status,'bytes':len(body),'body':json.loads(body)}
    for currency in ('BTC','ETH'):
        for method in ('get_book_summary_by_currency','get_instruments'):
            records.append(await asyncio.to_thread(get,currency,method))
            await asyncio.sleep(1)
    async with websockets.connect('wss://www.deribit.com/ws/api/v2',open_timeout=15,close_timeout=5,max_size=4*1024*1024) as ws:
        await ws.send(json.dumps({'jsonrpc':'2.0','id':1,'method':'public/subscribe','params':{'channels':['trades.option.BTC.100ms','trades.option.ETH.100ms']}}))
        await ws.send(json.dumps({'jsonrpc':'2.0','id':2,'method':'public/set_heartbeat','params':{'interval':10}}))
        deadline=asyncio.get_running_loop().time()+35
        while asyncio.get_running_loop().time()<deadline:
            try: raw=await asyncio.wait_for(ws.recv(),max(.01,deadline-asyncio.get_running_loop().time()))
            except TimeoutError: break
            row=json.loads(raw)
            records.append({'kind':'ws','bytes':len(raw),'body':row})
            if row.get('method')=='heartbeat' and row.get('params',{}).get('type')=='test_request':
                await ws.send(json.dumps({'jsonrpc':'2.0','id':3,'method':'public/test','params':{}}))
    raw=json.dumps(records,separators=(',',':')).encode()
    print('PUBLIC_DERIBIT_PROBE_GZIP_BASE64 '+base64.b64encode(gzip.compress(raw,mtime=0)).decode(),flush=True)
    print('PUBLIC_DERIBIT_PROBE_SUMMARY '+json.dumps({'records':len(records),'raw_bytes':len(raw),'gzip_bytes':len(gzip.compress(raw,mtime=0)),'http':[{k:v for k,v in r.items() if k!='body'}|{'rows':len(r['body'].get('result',[]))} for r in records if r['kind']=='http'],'ws':len([r for r in records if r['kind']=='ws'])}),flush=True)
asyncio.run(main())