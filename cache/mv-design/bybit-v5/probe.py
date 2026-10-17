"""Keyless public GET probe of Bybit V5 (at most 7 requests). Stdlib only."""
import http.client, json, ssl, time, sys, os
OUT = os.path.dirname(os.path.abspath(__file__))
HOST = "api.bybit.com"
ctx = ssl.create_default_context()
conn = http.client.HTTPSConnection(HOST, 443, timeout=20, context=ctx)
log = {"host": HOST, "calls": []}
def get(path, save=None):
    t0 = time.time_ns(); p0 = time.perf_counter_ns()
    conn.request("GET", path, headers={"Accept": "application/json", "Connection": "keep-alive"})
    r = conn.getresponse(); body = r.read()
    p1 = time.perf_counter_ns(); t1 = time.time_ns()
    hdr = {k: v for k, v in r.getheaders()}
    rec = {"path": path, "status": r.status, "rtt_ms": (p1 - p0) / 1e6, "local_send_ns": t0, "local_recv_ns": t1, "bytes": len(body), "headers": hdr}
    data = json.loads(body)
    rec["retCode"] = data.get("retCode"); rec["retMsg"] = data.get("retMsg"); rec["server_time_ms"] = data.get("time")
    if save:
        with open(os.path.join(OUT, save), "w", encoding="utf-8") as f: json.dump(data, f)
    log["calls"].append(rec)
    return data, rec
# 1-3: server time x3 on one kept-alive connection (first includes TCP+TLS)
for i in range(3):
    d, rec = get("/v5/market/time", save=None)
    tn = int(d["result"]["timeNano"]); mid = (rec["local_send_ns"] + rec["local_recv_ns"]) // 2
    rec["server_timeNano"] = tn; rec["offset_ms_server_minus_local_mid"] = (tn - mid) / 1e6
# 4: all linear instruments (one page of up to 1000)
d, rec = get("/v5/market/instruments-info?category=linear&limit=1000", save="instruments_linear.json")
rec["count"] = len(d["result"]["list"]); rec["nextPageCursor"] = d["result"].get("nextPageCursor")
# 5: all linear tickers in one call
d, rec = get("/v5/market/tickers?category=linear", save="tickers_linear.json")
rec["count"] = len(d["result"]["list"])
# 6: BTCUSDT risk-limit tiers
d, rec = get("/v5/market/risk-limit?category=linear&symbol=BTCUSDT", save="risk_limit_btcusdt.json")
conn.close()
with open(os.path.join(OUT, "probe_log.json"), "w", encoding="utf-8") as f: json.dump(log, f, indent=1)
for c in log["calls"]:
    print(c["path"], c["status"], c["retCode"], round(c["rtt_ms"], 1), "ms", c.get("count", ""), c.get("nextPageCursor", ""), c.get("offset_ms_server_minus_local_mid", ""))
print("HEADERS of first call:", json.dumps(log["calls"][0]["headers"], indent=0))
print("HEADERS of tickers call:", json.dumps(log["calls"][4]["headers"], indent=0))
