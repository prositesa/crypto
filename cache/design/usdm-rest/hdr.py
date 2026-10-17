import json, collections, statistics
rows = [json.loads(l) for l in open('log.jsonl', encoding='utf-8')]
print("x_cache", collections.Counter(r['x_cache'] for r in rows))
print("cache_control", collections.Counter(r['cache_control'] for r in rows))
print("age", collections.Counter(r['age'] for r in rows))
print("etag", collections.Counter(r['etag'] for r in rows))
print("encoding", collections.Counter(r['content_encoding'] for r in rows))
print("status", collections.Counter(r['status'] for r in rows))
print("no used-weight header:", [r['label'] for r in rows if r['uw1m'] is None and r['status'] == 200])
print("uw keys seen:", sorted({k for r in rows for k in r['uw']}))
el = sorted(r['elapsed_ms'] for r in rows if r['status'] == 200)
print("elapsed ms n=%d median=%s p10=%s p90=%s min=%s max=%s" % (len(el), statistics.median(el), el[len(el)//10], el[int(len(el)*.9)], el[0], el[-1]))
big = sorted(((r['wire_bytes'], r['body_bytes'], r['label']) for r in rows), reverse=True)[:12]
print("largest:", big)
fi = json.load(open('out/36_fundingInfo.json', encoding='utf-8'))
print("fundingInfo updateTime null:", sum(1 for x in fi if x.get('updateTime') is None), "of", len(fi), "; keys present variety:", collections.Counter(tuple(sorted(x.keys())) for x in fi).most_common(3))
# max weight in any one minute from own calls: approximate by final reading in each minute for my chain starts
by_min = collections.defaultdict(list)
for r in rows:
    if r['uw1m'] is not None: by_min[r['date'][-12:-7]].append(r['uw1m'])
print("max used-weight-1m header per minute:", {k: max(v) for k, v in by_min.items()})
