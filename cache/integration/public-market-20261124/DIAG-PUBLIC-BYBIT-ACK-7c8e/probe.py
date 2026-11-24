import asyncio,json,runpy,websockets
api=runpy.run_path('/work/scripts/public_market_recorder.py',run_name='public_bybit_ack_probe')
async def run():
    symbols=await api['bybit_symbols'](api['PublicHTTP']())
    message=json.dumps({'op':'subscribe','args':['publicTrade.'+s for s in symbols]})
    async with websockets.connect('wss://stream.bybit.com/v5/public/linear',open_timeout=20,close_timeout=5,max_size=2**22) as ws:
        await ws.send(message)
        print('BYBIT-METADATA '+json.dumps({'symbols':len(symbols),'frame_bytes':len(message.encode())}),flush=True)
        for i in range(3):
            try:
                packet=json.loads(await asyncio.wait_for(ws.recv(),timeout=15))
            except TimeoutError:
                print('BYBIT-METADATA '+json.dumps({'receive_timeout_seconds':15}),flush=True)
                break
            if 'op' in packet or 'ret_msg' in packet or 'success' in packet:
                result={k:v for k,v in packet.items() if k in ['op','success','ret_msg','retCode','ret_code','code','msg']}
            else:
                result={'keys':sorted(packet),'topic':packet.get('topic'),'rows':len(packet.get('data',[]))}
            print('BYBIT-METADATA '+json.dumps(result),flush=True)
asyncio.run(run())
