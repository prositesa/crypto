import json, email.utils, datetime
rows = [json.loads(l) for l in open('log.jsonl', encoding='utf-8')]
by = {r['label']: r for r in rows}
def dms(r):
    d = email.utils.parsedate_to_datetime(r['date']); return int(d.timestamp() * 1000)
def newest(label, fn):
    r = by[label]; j = json.load(open(f"out/{r['n']:02d}_{label}.json", encoding='utf-8'))
    t = fn(j); d = dms(r)
    # Date header has 1 s resolution: true response time in [d, d+999]
    print(f"{label:28s} newest={datetime.datetime.fromtimestamp(t/1000, datetime.timezone.utc).strftime('%H:%M:%S.%f')[:-3]}  Date={r['date'][-12:-4]}  age_ms in [{d - t}, {d + 999 - t}]")
newest('premIdx_all', lambda j: max(x['time'] for x in j))
newest('premIdx_all_r2', lambda j: max(x['time'] for x in j))
newest('premIdx_btc', lambda j: j['time'])
newest('bookTicker_all', lambda j: max(x['time'] for x in j))
newest('price_v2_all', lambda j: max(x['time'] for x in j))
newest('ticker24_all', lambda j: max(x['closeTime'] for x in j))
newest('ticker24_btc', lambda j: j['closeTime'])
newest('oi_xau', lambda j: j['time'])
newest('depth_btc_l50', lambda j: j['E'])
newest('depth_btc_l1000', lambda j: j['E'])
newest('depth_btc_l500_m2', lambda j: j['E'])
newest('aggTrades_btc_l1000', lambda j: max(x['T'] for x in j))
newest('trades_btc_l1000', lambda j: max(x['time'] for x in j))
newest('oiHist_btc_5m_l500', lambda j: j[-1]['timestamp'])
newest('lsGlobal_btc_5m_l500', lambda j: j[-1]['timestamp'])
newest('taker_btc_5m_l500', lambda j: j[-1]['timestamp'])
newest('basis_btc_cq_5m', lambda j: j[-1]['timestamp'])
newest('tradingSchedule', lambda j: j['updateTime'])
newest('indexInfo_all', lambda j: j[0]['time'])
newest('assetIndex_adausd', lambda j: j['time'])
newest('klines_btc_1m_l500_slow', lambda j: j[-1][6])  # closeTime of forming candle (future)
newest('fundingInfo', lambda j: max(x['updateTime'] for x in j))
# depth: E vs T
for lab in ('depth_btc_l50','depth_btc_l1000','depth_btc_l500_m2'):
    r = by[lab]; j = json.load(open(f"out/{r['n']:02d}_{lab}.json")); print(lab, 'E-T ms', j['E']-j['T'], 'lastUpdateId', j['lastUpdateId'], 'levels', len(j['bids']), len(j['asks']))
# elapsed stats
import statistics
el = [r['elapsed_ms'] for r in rows if r['status'] == 200]
print("elapsed ms 200s: median", statistics.median(el), "min", min(el), "max", max(el), "p90", sorted(el)[int(len(el)*.9)])
