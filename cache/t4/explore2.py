import json
D = "C:/Users/NSDAA/CRYPTO/.cache/design/live-shapes/captures/"
def load(log):
    out = []
    for line in open(D + log, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#"):
            continue
        t, _, body = line.partition("\t")
        try:
            m = json.loads(body)
        except Exception:
            continue
        out.append((int(t), m))
    return out
c2 = load("c2.log")
print(len(c2))
for name in ["nvdausdt@depth@100ms", "naverusdt@depth@100ms", "btcusdt_261225@depth@100ms", "btcusdt@depth@100ms"]:
    ev = [(t, m["data"]) for t, m in c2 if m.get("stream") == name]
    print(name, len(ev))
meta = json.load(open("C:/Users/NSDAA/CRYPTO/.cache/design/live-shapes/out/c2-meta.json"))
print([k for k in meta])
# snapshots files
for s in ["NVDAUSDT", "NAVERUSDT", "BTCUSDT", "BTCUSDT_261225"]:
    d = json.load(open(D + f"c2-snap-{s}.json", encoding="utf-8"))
    print(s, type(d), list(d)[:8] if isinstance(d, dict) else len(d))
