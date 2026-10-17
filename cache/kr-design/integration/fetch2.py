"""Integration-architect probe 2: Kraken history reach (funding, executions, mark price, 1m charts at
listing), the order book depth and instrument status, then ONE synchronized ticker snapshot of the
four venues (keyless public GETs through the shared quant-xarb pacer)."""
import json
import sys
import time

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/kr-design/quant-xarb")
import net  # noqa: E402

OUT = "C:/Users/NSDAA/CRYPTO/.cache/kr-design/integration/live/"
K = "https://futures.kraken.com"
jobs = [
    ("funding_PF_XBTUSD", K + "/derivatives/api/v3/historical-funding-rates?symbol=PF_XBTUSD", 1),
    ("exec_reach_PF_XBTUSD", K + "/api/history/v3/market/PF_XBTUSD/executions?since=1647907200000&count=5&sort=asc", 1),
    ("price_reach_PF_XBTUSD", K + "/api/history/v3/market/PF_XBTUSD/price?since=1647907200000&count=5&sort=asc", 1),
    ("charts_listing_PF_XBTUSD", K + "/api/charts/v1/trade/PF_XBTUSD/1m?from=1647907200&to=1647993600", 1),
    ("orderbook_PF_XBTUSD", K + "/derivatives/api/v3/orderbook?symbol=PF_XBTUSD", 1),
    ("instruments_status", K + "/derivatives/api/v3/instruments/status", 1),
    # synchronized snapshot of the four venues
    ("snap_kraken_tickers", K + "/derivatives/api/v3/tickers", 1),
    ("snap_binance_bookticker", "https://fapi.binance.com/fapi/v1/ticker/bookTicker", 5),
    ("snap_binance_premium", "https://fapi.binance.com/fapi/v1/premiumIndex", 10),
    ("snap_bybit_tickers", "https://api.bybit.com/v5/market/tickers?category=linear", 1),
    ("snap_okx_tickers", "https://www.okx.com/api/v5/market/tickers?instType=SWAP", 1),
    ("snap_okx_funding", "https://www.okx.com/api/v5/public/funding-rate?instId=ANY", 1),
]
log = {}
for name, url, w in jobs:
    try:
        body, t0, ms, hdrs = net.get(url, weight=w)
        with open(OUT + name + ".json", "w", encoding="utf-8") as f:
            json.dump(body, f)
        log[name] = {"t0": t0, "ms": round(ms, 1), "ok": True}
    except Exception as exc:  # noqa: BLE001
        log[name] = {"ok": False, "err": str(exc)[:300]}
    print(name, log[name])
with open(OUT + "fetch2_log.json", "w", encoding="utf-8") as f:
    json.dump(log, f, indent=1)
