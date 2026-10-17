import gzip, json, glob, os, collections, sys
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
def iter_texts():
    for p in sorted(glob.glob(D + "/live-shapes/captures/c*.log")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#"): continue
                parts = line.rstrip("\n").split("\t", 1)
                if len(parts) == 2:
                    yield os.path.basename(p), int(parts[0]), parts[1]
    for p in sorted(glob.glob(D + "/ws-streams/w*.jsonl.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line: continue
                d = json.loads(line)
                if d.get("k") == "t":
                    yield os.path.basename(p), d["r"], d["m"]
    for p in sorted(glob.glob(D + "/architect-module-plan/ws_ws*.jsonl")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                yield os.path.basename(p), d["wall_ns"], d["text"]
inv = collections.OrderedDict()
n = 0
for src, t, text in iter_texts():
    n += 1
    try:
        o = json.loads(text)
    except Exception:
        key = (src, "NOTJSON")
        inv.setdefault(key, [0, text[:100]])[0] += 1
        continue
    if isinstance(o, dict) and "stream" in o:
        data = o["data"]
        if isinstance(data, list):
            e = data[0].get("e") if data else None
            key = (src, "ENV-ARR", o["stream"], e, len(data) if False else "")
        else:
            key = (src, "ENV", o["stream"].split("@")[0] if "@" in o["stream"] and not o["stream"].startswith("!") else o["stream"], data.get("e"), data.get("st"))
    elif isinstance(o, dict) and ("result" in o or "error" in o):
        key = (src, "CTL", "error" if "error" in o else ("list" if isinstance(o.get("result"), list) else "ack"))
    elif isinstance(o, dict):
        key = (src, "BARE", o.get("e"), o.get("st"))
    else:
        key = (src, "OTHER", type(o).__name__)
    inv.setdefault(key, [0, text[:60]])[0] += 1
print("total", n)
for k, (c, s) in inv.items():
    if k[1] in ("ENV",) :
        # summarize per symbol-prefix: too many; skip symbols
        pass
# summarise by (src, kind, e, st)
summ = collections.OrderedDict()
for k, (c, s) in inv.items():
    kk = k[:2] + k[3:] if k[1] == "ENV" else k
    summ[kk] = summ.get(kk, 0) + c
for k, c in summ.items():
    print(c, k)
