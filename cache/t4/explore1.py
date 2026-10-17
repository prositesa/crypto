import gzip, json
D = "C:/Users/NSDAA/CRYPTO/.cache/design/"
rows = [json.loads(l) for l in gzip.open(D + "ws-streams/w7_orderbook.jsonl.gz", "rt", encoding="utf-8")]
print(rows[0].keys())
names = {}
for r in rows:
    m = json.loads(r["m"])
    if "stream" in m:
        names.setdefault(m["stream"], []).append(r)
for k, v in names.items():
    sz = sum(len(json.dumps(json.loads(r["m"])["data"], separators=(",", ":"))) for r in v)
    print(k, len(v), sz)
