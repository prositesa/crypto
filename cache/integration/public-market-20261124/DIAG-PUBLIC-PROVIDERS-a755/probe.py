import asyncio,contextlib,gzip,json,runpy,time
from pathlib import Path
api=runpy.run_path('/work/scripts/public_market_recorder.py',run_name='public_provider_probe')
async def run():
    http=api['PublicHTTP']()
    symbols=await api['bybit_symbols'](http)
    args_bytes=len(json.dumps(['publicTrade.'+s for s in symbols]))
    report={'bybit_symbols':len(symbols),'bybit_subscription_args_characters':args_bytes,'bybit_source_limit':api['WS_ARGS_LIMIT'],'samples':[]}
    print('PROVIDER-CATALOGUE '+json.dumps(report),flush=True)
    for venue,metric,symbol,period in [('bybit','long_short','BTCUSDT','5min'),('okx','long_short','BTC','5m'),('okx','taker','BTC','5m')]:
        rows=await api['Ratio'](venue,symbol,metric,period).page(http)
        report['samples'].append({'venue':venue,'metric':metric,'rows':len(rows),'earliest':min((r['ts'] for r in rows),default=None),'latest':max((r['ts'] for r in rows),default=None)})
    catalogue=await api['ratio_catalogue'](http,history=True,venue='okx')
    report['okx_ratio_series_all_periods']=len(catalogue)
    print('PROVIDER-SAMPLES '+json.dumps(report),flush=True)
    assert symbols and args_bytes<=api['WS_ARGS_LIMIT'],'actual all-Bybit catalogue exceeds supported subscription frame'
    started=time.monotonic()
    storage=Path('/scratch/bybit-observation')
    task=asyncio.create_task(api['stream'](storage,symbols,'bybit'))
    done,pending=await asyncio.wait({task},timeout=35)
    if done:
        await task
        raise RuntimeError('Bybit stream unexpectedly terminated')
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    files=list((storage/'ratios/bybit/taker_observed').rglob('*.jsonl.gz'))
    rows=[json.loads(line) for path in files for line in gzip.decompress(path.read_bytes()).splitlines()]
    assert rows and all(row['observed_trades']>0 and row['coverage']=='observed_live_stream' for row in rows),'no actual Bybit observed taker aggregate persisted'
    report.update({'bybit_seconds':round(time.monotonic()-started,3),'bybit_observed_trades':sum(row['observed_trades'] for row in rows),'bybit_aggregate_rows':len(rows),'bybit_symbols_observed':len({row['symbol'] for row in rows}),'coverage':'observed_live_stream; sample only, not all-symbol completeness','compressed_bytes':sum(p.stat().st_size for p in files),'gzip_readback':'ALL_PASS'})
    print('PROVIDER-MEASUREMENT '+json.dumps(report),flush=True)
asyncio.run(run())
