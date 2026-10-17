import json, glob, os, datetime, collections
def ts(ms): return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).strftime('%m-%d %H:%M')
rows = [json.loads(l) for l in open('log.jsonl', encoding='utf-8')]
for r in rows:
    if r['path'] == '/fapi/v1/klines' and r['status'] == 200:
        j = json.load(open(f"out/{r['n']:02d}_{r['label']}.json"))
        gaps = collections.Counter(b[0]-a[0] for a, b in zip(j, j[1:]))
        print(f"{r['label']:28s} query={r['query']:42s} rows={len(j):5d} gaps={dict(gaps)} first={ts(j[0][0])} last={ts(j[-1][0])} lastClose>now={j[-1][6]}")
