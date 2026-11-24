import asyncio,base64,contextlib,gzip,json,runpy,time
from pathlib import Path
api=runpy.run_path('/work/scripts/public_market_recorder.py',run_name='public_recorder_probe')
symbols=json.loads(base64.b64decode('WyJCVENVU0RUIiwgIkVUSFVTRFQiLCAiU09MVVNEVCIsICJaRUNVU0RUIiwgIlhSUFVTRFQiLCAiSFlQRVVTRFQiLCAiTkVBUlVTRFQiLCAiQk5CVVNEVCIsICJET0dFVVNEVCIsICJCTEVTU1VTRFQiLCAiRVZBQVVTRFQiLCAiMTAwMFBFUEVVU0RUIiwgIlBJRVZFUlNFVVNEVCIsICJQUk9NVVNEVCIsICJTVUlVU0RUIiwgIkVMU0FVU0RUIiwgIkVOQVVTRFQiLCAiQlVMTEFVU0RUIiwgIkFSSUFVU0RUIiwgIlVOSVVTRFQiLCAiQURBVVNEVCIsICJBQ0VVU0RUIiwgIkxJTktVU0RUIiwgIldMRFVTRFQiLCAiUFVNUFVTRFQiLCAiQUFWRVVTRFQiLCAiSU5KVVNEVCIsICJQQVhHVVNEVCIsICJBVkFYVVNEVCIsICJNTVRVU0RUIiwgIkxUQ1VTRFQiLCAiVEFPVVNEVCIsICJUUlVNUFVTRFQiLCAiVlZWVVNEVCIsICJBUkJVU0RUIiwgIkFLRVVTRFQiLCAiRklMVVNEVCIsICJRTlRVU0RUIiwgIkxJVFVTRFQiLCAiQkNIVVNEVCIsICJTS1lVU0RUIiwgIlhQTFVTRFQiLCAiQ1lTVVNEVCIsICJMSVNUQVVTRFQiLCAiSURPTFVTRFQiLCAiT05ET1VTRFQiLCAiWExNVVNEVCIsICJKVVBVU0RUIiwgIlhNUlVTRFQiLCAiVFJYVVNEVCJd'))
root=Path('/scratch/public-market-capture')
async def run():
    started=time.monotonic()
    task=asyncio.create_task(api['stream'](root,symbols,'binance'))
    done,pending=await asyncio.wait({task},timeout=60)
    if done:
        await task
        raise RuntimeError('stream unexpectedly terminated')
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    elapsed=time.monotonic()-started
    files=list((root/'trades/binance').rglob('*.jsonl.gz'))
    rows=[json.loads(line) for path in files for line in gzip.decompress(path.read_bytes()).splitlines()]
    if not rows:
        raise RuntimeError('no actual aggregate trade received')
    assert all(row['data']['data']['e']=='aggTrade' and row['data']['data']['s'] in symbols for row in rows)
    result={'grade':'PUBLIC_LIVE_DIAGNOSTIC_NOT_QUALIFYING','elapsed_seconds':round(elapsed,3),
        'messages':len(rows),'symbols_seen':len({row['data']['data']['s'] for row in rows}),
        'compressed_files':len(files),'compressed_bytes':sum(path.stat().st_size for path in files),
        'files_per_day_extrapolated':round(len(files)*86400/elapsed),
        'gzip_readback':'ALL_PASS','stream_checkpoint':json.loads((root/'progress/streams/binance.json').read_bytes())}
    print('PUBLIC-LIVE-MEASUREMENT '+json.dumps(result,sort_keys=True))
asyncio.run(run())
