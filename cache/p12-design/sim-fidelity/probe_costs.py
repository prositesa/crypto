"""Scratch probe (simulation-fidelity designer, Phase 12-13 design, 2026-10-15). Public GETs only, no key.

Budget: at most about 22 requests and about 110 weight in total, paced 2.5 s apart (the IP is shared
with another research job; the run's cap is 30 requests and 300 weight per minute).

Measures, as one snapshot:
* exchangeInfo: symbol statuses, contract types, liquidationFee, marketTakeBound, triggerProtect;
* all-symbol bookTicker plus 24h tickers: quoted spread in bps and in ticks per liquidity tercile;
* fundingInfo: how many symbols have a non-default funding interval;
* fundingRate history at 2020-03-12: exact fundingTime values and whether old rows carry markPrice;
* markPriceKlines at 2020-03-12: does 1m mark history exist that far back;
* aggTrades: the live fields (nq) and the 48 h window refusal;
* depth limit 50 for 3 symbols per liquidity tercile: cost of 1k, 10k and 50k USDT marketable buys;
* klines for a symbol that exchangeInfo marks as not TRADING (survivorship check).
Writes probe_costs.out.json next to this file.
"""

import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

FAPI = "https://fapi.binance.com"
OUT = Path(__file__).resolve().parent / "probe_costs.out.json"
log: list[dict] = []
result: dict = {"probe_time_utc_ms": int(time.time() * 1000)}


def get(path: str, params: dict | None = None):
    url = FAPI + path + ("?" + urllib.parse.urlencode(params) if params else "")
    time.sleep(2.5)
    req = urllib.request.Request(url, headers={"User-Agent": "p12-sim-fidelity-probe/1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https host
            body = json.loads(r.read())
            w = r.headers.get("X-MBX-USED-WEIGHT-1M")
            log.append({"path": path, "params": params, "status": r.status, "used_weight_1m": w})
            return body
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")[:300]
        log.append({"path": path, "params": params, "status": e.code, "body": text})
        if e.code in (418, 429):
            raise SystemExit("rate limited, stopping")
        return {"_error": e.code, "_body": text}


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def walk(levels, notional):
    left, qty, cost = notional, 0.0, 0.0
    for p, qq in levels:
        p, qq = float(p), float(qq)
        take = min(left, p * qq)
        qty += take / p
        cost += take
        left -= take
        if left <= 1e-9:
            return cost / qty, True
    return (cost / qty if qty else float("nan")), False


def main() -> None:
    info = get("/fapi/v1/exchangeInfo")
    syms = info["symbols"]
    by_status: dict[str, int] = {}
    by_ct: dict[str, int] = {}
    liq_fee: dict[str, int] = {}
    take_bound: dict[str, int] = {}
    trig: dict[str, int] = {}
    tick = {}
    not_trading_perp = []
    for s in syms:
        by_status[s["status"]] = by_status.get(s["status"], 0) + 1
        key = f'{s.get("contractType")}/{s.get("underlyingType")}'
        by_ct[key] = by_ct.get(key, 0) + 1
        liq_fee[s.get("liquidationFee")] = liq_fee.get(s.get("liquidationFee"), 0) + 1
        take_bound[s.get("marketTakeBound")] = take_bound.get(s.get("marketTakeBound"), 0) + 1
        trig[s.get("triggerProtect")] = trig.get(s.get("triggerProtect"), 0) + 1
        for f in s["filters"]:
            if f["filterType"] == "PRICE_FILTER":
                tick[s["symbol"]] = float(f["tickSize"])
        if s["status"] != "TRADING" and s.get("contractType") == "PERPETUAL":
            not_trading_perp.append((s["symbol"], s["status"], s.get("deliveryDate"), s.get("onboardDate")))
    result["exchange_info"] = {
        "symbols": len(syms),
        "by_status": by_status,
        "by_contract_and_underlying": by_ct,
        "liquidation_fee_counts": liq_fee,
        "market_take_bound_counts": take_bound,
        "trigger_protect_counts": trig,
        "not_trading_perpetuals_sample": not_trading_perp[:15],
        "not_trading_perpetuals_count": len(not_trading_perp),
    }
    trading = {s["symbol"] for s in syms if s["status"] == "TRADING" and s.get("contractType") == "PERPETUAL"}

    book = get("/fapi/v1/ticker/bookTicker")
    t24 = get("/fapi/v1/ticker/24hr")
    qv = {t["symbol"]: float(t["quoteVolume"]) for t in t24}
    rows = []
    for b in book:
        s = b["symbol"]
        if s not in trading or s not in qv or qv[s] <= 0:
            continue
        bid, ask = float(b["bidPrice"]), float(b["askPrice"])
        if bid <= 0 or ask <= 0 or ask < bid:
            continue
        mid = (bid + ask) / 2
        rows.append({
            "s": s, "qv": qv[s], "spread_bps": (ask - bid) / mid * 1e4,
            "spread_ticks": round((ask - bid) / tick[s]) if tick.get(s) else None,
            "tick_bps": tick[s] / mid * 1e4 if tick.get(s) else None,
            "top_bid_usd": bid * float(b["bidQty"]), "top_ask_usd": ask * float(b["askQty"]),
        })
    rows.sort(key=lambda r: r["qv"])
    n = len(rows)
    terc = {"low": rows[: n // 3], "mid": rows[n // 3: 2 * n // 3], "high": rows[2 * n // 3:]}
    spread = {"n_perpetuals_with_volume": n}
    for name, rs in terc.items():
        sp = [r["spread_bps"] for r in rs]
        tk = [r["tick_bps"] for r in rs if r["tick_bps"]]
        one_tick = sum(1 for r in rs if r["spread_ticks"] == 1)
        top = [min(r["top_bid_usd"], r["top_ask_usd"]) for r in rs]
        spread[name] = {
            "n": len(rs), "quote_vol_24h_range": [round(rs[0]["qv"]), round(rs[-1]["qv"])],
            "spread_bps_p10_p50_p90_max": [round(q(sp, x), 2) for x in (0.1, 0.5, 0.9, 1.0)],
            "tick_bps_p50": round(q(tk, 0.5), 3) if tk else None,
            "share_at_one_tick": round(one_tick / len(rs), 3),
            "top_of_book_usd_p10_p50_p90": [round(q(top, x)) for x in (0.1, 0.5, 0.9)],
        }
    spread["all_spread_bps_p50"] = round(statistics.median(r["spread_bps"] for r in rows), 2)
    spread["below_5m_quote_volume"] = sum(1 for r in rows if r["qv"] < 5_000_000)
    result["spread_snapshot"] = spread

    fi = get("/fapi/v1/fundingInfo")
    ivals: dict[str, int] = {}
    for r in fi if isinstance(fi, list) else []:
        k = str(r.get("fundingIntervalHours"))
        ivals[k] = ivals.get(k, 0) + 1
    result["funding_info"] = {"rows": len(fi) if isinstance(fi, list) else fi, "interval_hours_counts": ivals}

    t0 = 1583971200000  # 2020-03-12 00:00 UTC
    fr = get("/fapi/v1/fundingRate", {"symbol": "BTCUSDT", "startTime": t0 - 86_400_000, "endTime": t0 + 2 * 86_400_000, "limit": 20})
    result["funding_history_2020_03_12"] = fr
    fr_now = get("/fapi/v1/fundingRate", {"symbol": "BTCUSDT", "limit": 4})
    result["funding_history_latest"] = fr_now

    mk = get("/fapi/v1/markPriceKlines", {"symbol": "BTCUSDT", "interval": "1m", "startTime": t0 + 12 * 3_600_000, "limit": 3})
    result["mark_klines_2020_03_12_1200"] = mk
    kl = get("/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1m", "startTime": t0 + 12 * 3_600_000, "limit": 3})
    result["trade_klines_2020_03_12_1200"] = kl

    ag = get("/fapi/v1/aggTrades", {"symbol": "BTCUSDT", "limit": 3})
    result["aggtrades_latest_fields"] = ag
    old = int(time.time() * 1000) - 3 * 86_400_000
    ag_old = get("/fapi/v1/aggTrades", {"symbol": "BTCUSDT", "startTime": old, "endTime": old + 60_000, "limit": 3})
    result["aggtrades_3_days_ago"] = ag_old

    picks = {}
    for name, rs in terc.items():
        idx = [len(rs) // 4, len(rs) // 2, 3 * len(rs) // 4]
        picks[name] = [rs[i]["s"] for i in idx]
    walks = {}
    for name, ss in picks.items():
        for s in ss:
            d = get("/fapi/v1/depth", {"symbol": s, "limit": 50})
            if "_error" in d:
                walks[s] = d
                continue
            bid, ask = float(d["bids"][0][0]), float(d["asks"][0][0])
            mid = (bid + ask) / 2
            row = {"tercile": name, "quote_vol_24h": round(qv[s]), "spread_bps": round((ask - bid) / mid * 1e4, 2)}
            for notional in (1_000, 10_000, 50_000):
                avg, full = walk(d["asks"], notional)
                row[f"buy_{notional // 1000}k_bps_vs_mid"] = round((avg - mid) / mid * 1e4, 2) if avg == avg else None
                row[f"buy_{notional // 1000}k_within_50_levels"] = full
            row["ask_usd_within_10bps"] = round(sum(float(p) * float(x) for p, x in d["asks"] if float(p) <= mid * 1.001))
            row["ask_usd_within_50bps"] = round(sum(float(p) * float(x) for p, x in d["asks"] if float(p) <= mid * 1.005))
            walks[s] = row
    result["depth_walks"] = walks

    gone = [s for s, st, _, _ in not_trading_perp if st in ("SETTLING", "CLOSE", "PENDING_TRADING")]
    if gone:
        s = gone[0]
        result["klines_of_not_trading_symbol"] = {"symbol": s, "answer": get("/fapi/v1/klines", {"symbol": s, "interval": "1d", "limit": 3})}
    result["klines_of_old_delisted_LUNAUSDT"] = get("/fapi/v1/klines", {"symbol": "LUNAUSDT", "interval": "1d", "startTime": 1651363200000, "limit": 3})
    result["request_log"] = log
    OUT.write_text(json.dumps(result, indent=1))
    print("requests", len(log), "last used weight", log[-1].get("used_weight_1m"))


if __name__ == "__main__":
    main()
