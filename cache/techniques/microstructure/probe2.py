"""Count aggTrades per 24 h from aggregate-trade ids (4 public GETs, weight 80)."""
import json
import time
import urllib.request

F = "https://fapi.binance.com"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.headers.get("X-MBX-USED-WEIGHT-1M"), json.loads(r.read().decode())


now = int(time.time() * 1000)
day = 86400000
out = {}
for sym in ("BTCUSDT", "SOLUSDT"):
    w1, last = get(F + f"/fapi/v1/aggTrades?symbol={sym}&limit=1")
    w2, old = get(F + f"/fapi/v1/aggTrades?symbol={sym}&limit=1&startTime={now - day}&endTime={now - day + 60000}")
    out[sym] = {
        "agg_trades_last_24h": last[0]["a"] - old[0]["a"],
        "per_second_avg": round((last[0]["a"] - old[0]["a"]) / 86400, 1),
        "weight_header": w2,
    }
print(json.dumps(out, indent=1))
