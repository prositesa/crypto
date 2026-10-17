"""Kept-alive request latency from THIS PC (not the router): 6 GETs on one TLS connection to a tiny
public endpoint of Kraken Futures and of Binance USD-M. Each request is logged to the shared quant-xarb
reqlog so the run-wide caps hold. Keyless, read-only."""
import http.client
import json
import ssl
import statistics as st
import sys
import time

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb")
import net  # noqa: E402

TARGETS = [
    ("kraken", "futures.kraken.com", "/derivatives/api/v3/tickers/PF_XBTUSD"),
    ("binance", "fapi.binance.com", "/fapi/v1/time"),
]
out = {}
for venue, host, path in TARGETS:
    while len(net._recent(venue, time.time())) > (net.CAPS[venue][0] - 7):
        time.sleep(5)
    conn = http.client.HTTPSConnection(host, 443, timeout=20, context=ssl.create_default_context())
    times = []
    srv = None
    for i in range(6):
        t0 = time.time()
        conn.request("GET", path, headers={"User-Agent": net.UA})
        r = conn.getresponse()
        body = r.read()
        ms = (time.time() - t0) * 1000
        times.append(ms)
        with open(net.LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": t0, "venue": venue, "url": f"https://{host}{path}", "q": "", "status": r.status,
                                "ms": round(ms, 1), "w": 1, "usedw": r.getheader("x-mbx-used-weight-1m")}) + "\n")
        if i == 0:
            srv = {k: v for k, v in r.getheaders() if k.lower() in ("cf-ray", "server", "via", "x-cache", "x-amz-cf-pop")}
        time.sleep(0.3)
    conn.close()
    out[venue] = {"ms": [round(x, 1) for x in times], "first_cold_ms": round(times[0], 1),
                  "kept_alive_median_ms": round(st.median(times[1:]), 1), "edge": srv}
    print(venue, out[venue])
with open("C:/Users/NSDAA/CRYPTO/.cache/kr-design/integration/live/rtt_pc.json", "w", encoding="utf-8") as f:
    json.dump({"measured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "where": "dev PC, home line", **out}, f, indent=1)
