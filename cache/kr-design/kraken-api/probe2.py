"""Second set of keyless public GETs to Kraken Derivatives (2026-10-16): history depth checks.

No key, no signed request; one request every 6 s. Run: .venv/Scripts/python.exe -I probe2.py <outdir>
"""
import http.client
import json
import sys
import time
from pathlib import Path

UA = "trader-research/0.1 (keyless docs check)"
SPACING_S = 6.0
NOW = int(time.time())
D2024 = 1704067200  # 2024-01-01T00:00:00Z
D2025 = 1735689600  # 2025-01-01T00:00:00Z
CALLS = [
    ("futures.kraken.com", "candles_trade_PF_XBTUSD_1m_from2024", f"/api/charts/v1/trade/PF_XBTUSD/1m?from={D2024}&to={D2024 + 2000 * 60}"),
    ("futures.kraken.com", "candles_spot_PF_XBTUSD_1h_30d", f"/api/charts/v1/spot/PF_XBTUSD/1h?from={NOW - 30 * 86400}&to={NOW}"),
    ("futures.kraken.com", "an_liq_PF_XBTUSD_1m_from2025", f"/api/charts/v1/analytics/PF_XBTUSD/liquidation-volume?since={D2025}&interval=60&to={D2025 + 86400}"),
    ("futures.kraken.com", "an_funding_PF_XBTUSD_1h_2d", f"/api/charts/v1/analytics/PF_XBTUSD/funding?since={NOW - 2 * 86400}&interval=3600"),
    ("futures.kraken.com", "an_oi_PF_XBTUSD_1h_from2024", f"/api/charts/v1/analytics/PF_XBTUSD/open-interest?since={D2024}&interval=3600&to={D2024 + 7 * 86400}"),
    ("futures.kraken.com", "an_lsr_PF_XBTUSD_1h_1d", f"/api/charts/v1/analytics/PF_XBTUSD/long-short-ratio?since={NOW - 86400}&interval=3600"),
    ("futures.kraken.com", "hist_price_PF_XBTUSD", "/api/history/v3/market/PF_XBTUSD/price?count=5"),
    ("futures.kraken.com", "hist_orders_PF_XBTUSD", "/api/history/v3/market/PF_XBTUSD/orders?count=5"),
    ("futures.kraken.com", "hist_exec_PF_QNTUSD_first", "/api/history/v3/market/PF_QNTUSD/executions?since=1577836800000&sort=asc&count=2"),
    ("demo-futures.kraken.com", "demo_tickers_PF_XBTUSD", "/derivatives/api/v3/tickers/PF_XBTUSD"),
]


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    conns = {}
    log = []
    for host, name, path in CALLS:
        conn = conns.get(host) or http.client.HTTPSConnection(host, timeout=30)
        conns[host] = conn
        p0 = time.perf_counter()
        try:
            conn.request("GET", path, headers={"User-Agent": UA, "Accept": "application/json"})
            r = conn.getresponse()
            body = r.read()
            status = r.status
            hdr = dict(r.getheaders())
        except Exception as exc:  # noqa: BLE001
            log.append({"name": name, "url": f"https://{host}{path}", "error": repr(exc)})
            print(name, "ERROR", repr(exc), flush=True)
            conns.pop(host, None)
            time.sleep(SPACING_S)
            continue
        rtt = (time.perf_counter() - p0) * 1000
        (out / f"{name}.json").write_bytes(body)
        log.append({"name": name, "url": f"https://{host}{path}", "status": status, "rtt_ms": round(rtt, 1),
                    "bytes": len(body), "headers": {k: v for k, v in hdr.items() if k.lower() in (
                        "date", "content-type", "server", "cf-ray", "location", "next-continuation-token")}})
        print(name, status, round(rtt, 1), "ms", len(body), "B", body[:160], flush=True)
        time.sleep(SPACING_S)
    (out / "probe2-log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
