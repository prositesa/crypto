import json, sys, time
sys.path.insert(0, ".cache/design/dq-rules")
import rest
def hms(ms): return time.strftime("%m-%d %H:%M", time.gmtime(ms/1000))
for sym in ("NETUSDT","USDBRLUSDT"):
    st, h, b, rec = rest.get("fapi.binance.com", "/fapi/v1/klines", {"symbol": sym, "interval": "1m", "limit": 15}, save=f"klines_{sym}.json")
    k = json.loads(b)
    print(rec["n"], sym, st, "rows", len(k), "w", rec["used_weight_1m"])
    print(" row example:", k[0])
    opens = [r[0] for r in k]
    print(" opens contiguous:", all(b-a == 60000 for a,b in zip(opens, opens[1:])), " zero-volume:", sum(1 for r in k if float(r[5])==0), "trades==0:", sum(1 for r in k if r[8]==0))
    print(" last 4:", [(hms(r[0]), r[1], r[4], r[5], r[8]) for r in k[-4:]], "last bar still forming? close time", hms(k[-1][6]))
