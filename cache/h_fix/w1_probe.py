import gzip, json, collections
D = "C:/Users/NSDAA/CRYPTO/.cache/design/ws-streams/w1_public_ctl.jsonl.gz"
rt = collections.Counter(); thr = collections.Counter(); first=None; last=None; other=collections.Counter()
streams=collections.Counter()
for line in gzip.open(D, "rt", encoding="utf-8"):
    o = json.loads(line); m = o["m"]
    r = o["r"]//1_000_000
    first = r if first is None else first; last = r
    if not m.startswith('{"stream"'):
        other[m[:60]] += 1; continue
    doc = json.loads(m); d = doc["data"]; streams[doc["stream"] if doc["stream"]=="!bookTicker" else doc["stream"].split("@",1)[1]] += 1
    if isinstance(d, dict) and d.get("e") == "bookTicker":
        (thr if doc["stream"] == "!bookTicker" else rt)[d["s"]] += 1
print("span s", (last-first)/1000)
print("realtime", dict(rt))
print("streams", dict(streams))
print("throttled rows of realtime symbols", {s: thr[s] for s in rt})
print("throttled symbols", len(thr), "rows", sum(thr.values()))
print("other", list(other.items())[:10])
info = json.loads(gzip.open("C:/Users/NSDAA/CRYPTO/tests/integration/marketdata/data/exchange_info_fapi.json.gz","rt",encoding="utf-8").read())
listed = {s["symbol"]: s.get("status") for s in info["symbols"]}
print("in trimmed listing:", {s: listed.get(s) for s in rt})
dinfo = json.loads(gzip.open("C:/Users/NSDAA/CRYPTO/tests/integration/marketdata/data/exchange_info_dapi.json.gz","rt",encoding="utf-8").read())
dl = {s["symbol"]: s.get("contractStatus") for s in dinfo["symbols"]}
print("in dapi listing:", {s: dl.get(s) for s in rt})
print("SETTLING in fapi listing:", [s for s,v in listed.items() if v != "TRADING"])
