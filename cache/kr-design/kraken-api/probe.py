"""Keyless public GETs to Kraken Derivatives (2026-10-16), one kept-alive HTTPS connection.

No key, no signed request. Paced at one request every 6 s (10 per minute) because other
research jobs share the 20-per-minute Kraken budget. Bodies saved under <outdir>/, a log with
status, bytes, round trip and server-time offset in <outdir>/probe-log.json.

Run: .venv/Scripts/python.exe -I probe.py <outdir>
"""
import http.client
import json
import sys
import time
from pathlib import Path

HOST = "futures.kraken.com"
UA = "trader-research/0.1 (keyless docs check)"
SPACING_S = 6.0

NOW = int(time.time())
CALLS = [
    ("instruments", "/derivatives/api/v3/instruments"),
    ("tickers", "/derivatives/api/v3/tickers"),
    ("orderbook_PF_XBTUSD", "/derivatives/api/v3/orderbook?symbol=PF_XBTUSD"),
    ("history_PF_XBTUSD", "/derivatives/api/v3/history?symbol=PF_XBTUSD"),
    ("funding_hist_PF_XBTUSD", "/derivatives/api/v3/historical-funding-rates?symbol=PF_XBTUSD"),
    ("instruments_status", "/derivatives/api/v3/instruments/status"),
    ("charts_ticktypes", "/api/charts/v1/"),
    ("candles_trade_PF_XBTUSD_1m_7d", f"/api/charts/v1/trade/PF_XBTUSD/1m?from={NOW - 7 * 86400}&to={NOW}"),
    ("candles_mark_PF_XBTUSD_1h_30d", f"/api/charts/v1/mark/PF_XBTUSD/1h?from={NOW - 30 * 86400}&to={NOW}"),
    ("an_oi_PF_XBTUSD_5m_1d", f"/api/charts/v1/analytics/PF_XBTUSD/open-interest?since={NOW - 86400}&interval=300"),
    ("an_liq_PF_XBTUSD_1h_7d", f"/api/charts/v1/analytics/PF_XBTUSD/liquidation-volume?since={NOW - 7 * 86400}&interval=3600"),
    ("hist_exec_PF_XBTUSD_desc", "/api/history/v3/market/PF_XBTUSD/executions?count=1000"),
    ("hist_exec_PF_XBTUSD_2023_asc", "/api/history/v3/market/PF_XBTUSD/executions?since=1672531200000&sort=asc&count=5"),
]
RTT_PATH = "/derivatives/api/v3/tickers/PF_XBTUSD"
RTT_N = 8


def parse_iso_ms(s):
    # 2026-10-16T05:01:02.123Z -> epoch ms
    from datetime import datetime, timezone
    s = s.replace("Z", "+00:00")
    return datetime.fromisoformat(s).astimezone(timezone.utc).timestamp() * 1000


def get(conn, path):
    t0 = time.time() * 1000
    p0 = time.perf_counter()
    conn.request("GET", path, headers={"User-Agent": UA, "Accept": "application/json"})
    r = conn.getresponse()
    body = r.read()
    rtt = (time.perf_counter() - p0) * 1000
    t1 = time.time() * 1000
    return r.status, dict(r.getheaders()), body, rtt, t0, t1


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    conn = http.client.HTTPSConnection(HOST, timeout=30)
    log = []
    plan = list(CALLS) + [(f"rtt_{i}", RTT_PATH) for i in range(RTT_N)]
    for name, path in plan:
        try:
            status, hdr, body, rtt, t0, t1 = get(conn, path)
        except Exception as exc:  # noqa: BLE001
            log.append({"name": name, "path": path, "error": repr(exc)})
            conn.close()
            conn = http.client.HTTPSConnection(HOST, timeout=30)
            time.sleep(SPACING_S)
            continue
        if not name.startswith("rtt_") or name == "rtt_0":
            (out / f"{name}.json").write_bytes(body)
        rec = {"name": name, "url": f"https://{HOST}{path}", "status": status, "rtt_ms": round(rtt, 1),
               "bytes": len(body), "local_send_ms": round(t0), "local_recv_ms": round(t1),
               "headers": {k: v for k, v in hdr.items() if k.lower() in (
                   "date", "content-type", "content-length", "server", "cf-ray", "cf-cache-status", "age",
                   "x-ratelimit-remaining", "rate-limit-reset", "next-continuation-token", "via",
                   "content-encoding", "cache-control", "connection", "keep-alive")}}
        try:
            js = json.loads(body)
            st = js.get("serverTime") if isinstance(js, dict) else None
            if st:
                rec["server_time"] = st
                rec["offset_server_minus_local_ms"] = round(parse_iso_ms(st) - (t0 + t1) / 2, 1)
        except Exception:  # noqa: BLE001
            pass
        log.append(rec)
        print(name, status, round(rtt, 1), "ms", len(body), "B", rec.get("offset_server_minus_local_ms", ""), flush=True)
        time.sleep(SPACING_S)
    conn.close()
    (out / "probe-log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
