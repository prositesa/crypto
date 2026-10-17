"""Planner LIVE checks for the Phase 12-13 plan: 5 public GETs, no key (about 25 weight)."""
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

OUT = {}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "p12-planner"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            hdr = {k.lower(): v for k, v in r.headers.items()}
            code = r.status
    except urllib.error.HTTPError as e:
        body = e.read()
        hdr = {k.lower(): v for k, v in e.headers.items()}
        code = e.code
    ms = (time.perf_counter() - t0) * 1000
    return code, json.loads(body.decode("utf-8")), hdr.get("x-mbx-used-weight-1m"), ms


code, t, w, ms = get("https://fapi.binance.com/fapi/v1/time")
OUT["time"] = {"code": code, "serverTime": t.get("serverTime"), "used_weight": w, "ms": round(ms)}
now = t["serverTime"]

code, info, w, ms = get("https://fapi.binance.com/fapi/v1/exchangeInfo")
c = Counter((s["status"], s["contractType"]) for s in info["symbols"])
settling = [s for s in info["symbols"] if s["status"] == "SETTLING"]
dd = sorted(s["deliveryDate"] for s in settling)
OUT["fapi_exchangeInfo"] = {
    "code": code, "rows": len(info["symbols"]), "by_status_type": {f"{a}/{b}": n for (a, b), n in sorted(c.items())},
    "settling_delivery_min": dd[0] if dd else None, "settling_delivery_max": dd[-1] if dd else None,
    "has_SRMUSDT": any(s["symbol"] == "SRMUSDT" for s in info["symbols"]),
    "has_LUNAUSDT": any(s["symbol"] == "LUNAUSDT" for s in info["symbols"]),
    "liquidationFee": dict(Counter(s.get("liquidationFee") for s in info["symbols"] if s["status"] == "TRADING").most_common(5)),
    "used_weight": w,
}

code, fi, w, ms = get("https://fapi.binance.com/fapi/v1/fundingInfo")
OUT["fundingInfo"] = {"code": code, "rows": len(fi), "interval_hours": dict(Counter(r.get("fundingIntervalHours") for r in fi)), "used_weight": w}
# fundingInfo lists only symbols with adjusted caps/intervals; the rest default to 8 h.
trading_perp = sum(1 for s in info["symbols"] if s["status"] == "TRADING" and s["contractType"] in ("PERPETUAL", "TRADIFI_PERPETUAL"))
OUT["fundingInfo"]["trading_perpetuals_incl_tradifi"] = trading_perp

start = now - 3 * 86400 * 1000
code, ag, w, ms = get(f"https://fapi.binance.com/fapi/v1/aggTrades?symbol=BTCUSDT&startTime={start}&endTime={start + 60000}&limit=1")
OUT["aggTrades_3d_back"] = {"code": code, "body": ag, "used_weight": w}

code, dinfo, w, ms = get("https://dapi.binance.com/dapi/v1/exchangeInfo")
dc = Counter((s.get("contractStatus"), s["contractType"]) for s in dinfo["symbols"])
OUT["dapi_exchangeInfo"] = {"code": code, "rows": len(dinfo["symbols"]), "by_status_type": {f"{a}/{b}": n for (a, b), n in sorted(dc.items())}, "used_weight": w}

json.dump(OUT, sys.stdout, indent=1)
