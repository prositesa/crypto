"""Public, keyless Binance GETs for the Phase 5 reliability design (no key, no signature, no order).

Requests: 5 x GET /fapi/v1/time (weight 1 each), 1 x GET /fapi/v1/exchangeInfo (weight 1),
1 x GET /dapi/v1/exchangeInfo (weight 1), 3 x GET /dapi/v1/time (weight 1). Total 10 requests,
weight about 10 of the shared 2400/min pool.
"""

import json
import sys
import time
import urllib.request

UA = {"User-Agent": "p5-design-probe/1"}


def get(url: str) -> tuple[dict | list, dict[str, str], float, float, float]:
    req = urllib.request.Request(url, headers=UA)
    t0 = time.time()
    m0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = resp.read()
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
    m1 = time.monotonic()
    t1 = t0 + (m1 - m0)
    return json.loads(body.decode("utf-8")), hdrs, t0, t1, (m1 - m0)


def clock(base: str, path: str, n: int) -> list[dict[str, float]]:
    out = []
    for _ in range(n):
        body, hdrs, t0, t1, rtt = get(base + path)
        assert isinstance(body, dict)
        server = body["serverTime"] / 1000.0
        mid = (t0 + t1) / 2.0
        out.append(
            {
                "rtt_ms": round(rtt * 1000, 1),
                "offset_ms_server_minus_local_mid": round((server - mid) * 1000, 1),
                "bound_lo_ms": round((server - t1) * 1000, 1),
                "bound_hi_ms": round((server - t0) * 1000, 1),
                "used_weight_1m": float(hdrs.get("x-mbx-used-weight-1m", "nan")),
            }
        )
    return out


def main() -> int:
    res: dict[str, object] = {"local_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    res["fapi_time"] = clock("https://fapi.binance.com", "/fapi/v1/time", 5)
    body, hdrs, *_ = get("https://fapi.binance.com/fapi/v1/exchangeInfo")
    assert isinstance(body, dict)
    res["fapi_rateLimits"] = body.get("rateLimits")
    res["fapi_exchangeFilters"] = body.get("exchangeFilters")
    syms = body.get("symbols", [])
    res["fapi_symbol_count"] = len(syms)
    picks = {}
    for s in syms:
        if s.get("symbol") in ("BTCUSDT", "ETHUSDC", "XAUUSDT", "TSLAUSDT") or (
            s.get("pair") == "BTCUSDT" and s.get("contractType") in ("CURRENT_QUARTER",)
        ):
            picks[s["symbol"]] = {
                "contractType": s.get("contractType"),
                "status": s.get("status"),
                "orderTypes": s.get("orderTypes"),
                "timeInForce": s.get("timeInForce"),
                "filters": [f for f in s.get("filters", []) if f.get("filterType") in ("MAX_NUM_ORDERS", "MAX_NUM_ALGO_ORDERS", "MIN_NOTIONAL", "PERCENT_PRICE")],
                "triggerProtect": s.get("triggerProtect"),
                "marketTakeBound": s.get("marketTakeBound"),
                "liquidationFee": s.get("liquidationFee"),
                "deliveryDate": s.get("deliveryDate"),
                "underlyingType": s.get("underlyingType"),
            }
    res["fapi_picks"] = picks
    res["fapi_used_weight_after_exchangeInfo"] = hdrs.get("x-mbx-used-weight-1m")
    body2, hdrs2, *_ = get("https://dapi.binance.com/dapi/v1/exchangeInfo")
    assert isinstance(body2, dict)
    res["dapi_rateLimits"] = body2.get("rateLimits")
    dpicks = {}
    for s in body2.get("symbols", []):
        if s.get("symbol") in ("BTCUSD_PERP",) or (s.get("pair") == "BTCUSD" and s.get("contractType") == "CURRENT_QUARTER"):
            dpicks[s["symbol"]] = {
                "contractType": s.get("contractType"),
                "contractStatus": s.get("contractStatus"),
                "contractSize": s.get("contractSize"),
                "orderTypes": s.get("orderTypes"),
                "timeInForce": s.get("timeInForce"),
                "filters": [f for f in s.get("filters", []) if f.get("filterType") in ("MAX_NUM_ORDERS", "MAX_NUM_ALGO_ORDERS", "PERCENT_PRICE", "MIN_NOTIONAL")],
                "triggerProtect": s.get("triggerProtect"),
                "deliveryDate": s.get("deliveryDate"),
            }
    res["dapi_picks"] = dpicks
    res["dapi_used_weight_after_exchangeInfo"] = hdrs2.get("x-mbx-used-weight-1m")
    res["dapi_time"] = clock("https://dapi.binance.com", "/dapi/v1/time", 3)
    json.dump(res, sys.stdout, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
