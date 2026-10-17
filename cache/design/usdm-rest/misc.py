import json, collections, datetime
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M:%S')
L = lambda n: json.load(open(n, encoding='utf-8'))
a = L('out/40_aggTrades_btc_l1000.json')
print("aggTrades", len(a), a[0], {k: type(v).__name__ for k, v in a[0].items()}, "span", ts(a[0]['T']), ts(a[-1]['T']))
t = L('out/41_trades_btc_l1000.json')
print("trades", len(t), t[0], {k: type(v).__name__ for k, v in t[0].items()}, "span", ts(t[0]['time']), ts(t[-1]['time']))
print("constituents", json.dumps(L('out/42_constituents_xau.json')))
ts_ = L('out/43_tradingSchedule.json')
print("schedule keys", list(ts_.keys()), "updateTime", ts(ts_['updateTime']))
for m, v in ts_['marketSchedules'].items():
    ss = v['sessions']
    print("  ", m, len(ss), collections.Counter(s['type'] for s in ss), "sample", [(ts(s['startTime']), ts(s['endTime']), s['type']) for s in ss[:2]])
now_ms = 1791619700000
for m, v in ts_['marketSchedules'].items():
    cur = [s for s in v['sessions'] if s['startTime'] <= now_ms < s['endTime']]
    print("   NOW(08:08Z) in", m, [(ts(s['startTime']), ts(s['endTime']), s['type']) for s in cur])
ii = L('out/44_indexInfo_all.json')
print("indexInfo rows", len(ii), "sample", json.dumps(ii[0])[:400], "symbols", [r['symbol'] for r in ii][:12])
print("indexInfo covers TradFi?", [r['symbol'] for r in ii if r['symbol'] in ('XAUUSDT','TSLAUSDT')])
print("assetIndex", json.dumps(L('out/45_assetIndex_adausd.json')))
