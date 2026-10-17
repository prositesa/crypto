import json, collections, time
D = ".cache/design/dq-rules/"
recs = [json.loads(l) for l in open(D+"ws_c1.jsonl", encoding="utf-8")]
msgs = [r for r in recs if r["kind"]=="msg"]
def hms(ms): return time.strftime("%H:%M:%S", time.gmtime(ms/1000)) + f".{ms%1000:03d}"
for st in ("usdbrlusdt@kline_1m","lgelectronicsusdt@kline_1m","netusdt@kline_1m","tslausdt@kline_1m","pundixusdt@kline_1m"):
    print("==", st)
    for m in [x for x in msgs if x["st"]==st]:
        print("  recv", hms(m["rw"]//1_000_000), "E", hms(m["E"]), "t", hms(m["t"]), "T", hms(m["T"]), "x", m["x"], "n", m["n"], "f", m["f"], "L", m["L"], "o/h/l/c", m["o"], m["h"], m["l"], m["c"], "v", m["v"])
# BTC kline: closed event lag vs bar end
print("== btc kline closes")
for m in [x for x in msgs if x["st"]=="btcusdt@kline_1m" and x["x"]]:
    print("  recv", hms(m["rw"]//1_000_000), "E", hms(m["E"]), "T(bar close)", hms(m["T"]), "n", m["n"])
# kline update cadence for btc
ts=[m["E"] for m in msgs if m["st"]=="btcusdt@kline_1m"]
d=[b-a for a,b in zip(ts,ts[1:])]
print("btc kline E deltas ms: min", min(d), "med", sorted(d)[len(d)//2], "max", max(d))
