"""Integration-architect probe 1: keyless public Kraken Futures GETs (instruments, fees, funding
history, charts reach, public executions, trade history). Uses the shared pacer of quant-xarb so the
run-wide caps hold across processes. Writes raw JSON under live/."""
import json
import sys
import time

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb")
import net  # noqa: E402

OUT = "C:/Users/NSDAA/CRYPTO/.cache/kr-design/integration/live/"
K = "https://futures.kraken.com"
now = int(time.time())
jobs = [
    ("instruments", K + "/derivatives/api/v3/instruments"),
    ("feeschedules", K + "/derivatives/api/v3/feeschedules"),
    ("funding_PF_XBTUSD", K + "/derivatives/api/v3/historicalfundingrates?symbol=PF_XBTUSD"),
    ("charts_trade_PF_XBTUSD_1m_2023", K + f"/api/charts/v1/trade/PF_XBTUSD/1m?from={1672531200}&to={1672531200 + 3600 * 6}"),
    ("charts_trade_PF_XBTUSD_1m_recent", K + f"/api/charts/v1/trade/PF_XBTUSD/1m?from={now - 3600 * 48}&to={now}"),
    ("executions_PF_XBTUSD", K + f"/api/history/v3/market/PF_XBTUSD/executions?since={(now - 600) * 1000}&count=1000&sort=asc"),
    ("trade_history_PF_XBTUSD", K + "/derivatives/api/v3/history?symbol=PF_XBTUSD"),
]
log = {}
for name, url in jobs:
    try:
        body, t0, ms, hdrs = net.get(url)
        with open(OUT + name + ".json", "w", encoding="utf-8") as f:
            json.dump(body, f)
        log[name] = {"t0": t0, "ms": round(ms, 1), "ok": True,
                     "hdr": {k: v for k, v in hdrs.items() if k.lower() in (
                         "server", "cf-ray", "via", "x-cache", "next-continuation-token", "content-type", "date")}}
    except Exception as exc:  # noqa: BLE001
        log[name] = {"ok": False, "err": str(exc)[:400]}
    print(name, log[name])
with open(OUT + "fetch1_log.json", "w", encoding="utf-8") as f:
    json.dump(log, f, indent=1)
