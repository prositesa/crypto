import gzip, json, collections, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.integration.marketdata.recording import load_recording, fapi_info_body, dapi_info_body
D = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
fapi = {s["symbol"]: s["status"] for s in fapi_info_body()["symbols"]}
dapi = {s["symbol"]: s["contractStatus"] for s in dapi_info_body()["symbols"]}
listed = {s for s, v in {**fapi, **dapi}.items() if v == "TRADING"}
thr = []; rt = collections.Counter(); first=None
for line in gzip.open(D, "rt", encoding="utf-8"):
    o = json.loads(line); m = o["m"]; r = o["r"]//1_000_000
    first = r if first is None else first
    if not m.startswith('{"stream"'): continue
    doc = json.loads(m); d = doc["data"]
    if not (isinstance(d, dict) and d.get("e") == "bookTicker"): continue
    if doc["stream"] == "!bookTicker":
        if d["s"] in listed: thr.append((r-first, d["s"]))
    elif d["s"] in listed: rt[d["s"]] += 1
print("listed trading", len(listed), "throttled rows of listed", len(thr), "symbols", len({s for _, s in thr}))
ts = [t for t, _ in thr]
gaps = sorted((b-a, a) for a, b in zip(ts, ts[1:]))[-5:]
print("first row ms", ts[0], "last", ts[-1], "largest gaps", gaps)
print("realtime listed", dict(rt))
rec = load_recording("weekend")
print("weekend origin", rec.origin_utc_ms, "w1 first", first, "delta s", (rec.origin_utc_ms-first)/1000)
print("weekend links", collections.Counter(f.link for f in rec.frames))
print("dstream streams", collections.Counter(f.stream for f in rec.frames if f.link.startswith("dstream")))
