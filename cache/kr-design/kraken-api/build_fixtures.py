"""Trim the LIVE Kraken captures in ./live into small fixtures in ./fixtures (2026-10-16). Offline only.

Each fixture is {"header": {...source, captured_utc, http_status, trimmed, note}, "body": <json or text>}.
Run: .venv/Scripts/python.exe -I build_fixtures.py <kraken-api dir>
"""
import json
import sys
from pathlib import Path

SEL = ["PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_PEPEUSD", "PF_PUMPUSD", "PF_QNTUSD", "PF_STRKUSD", "PF_WIFUSD",
       "PF_USDTUSD", "PF_EURUSD", "PF_XAUUSD", "PF_ANTHROPICXUSD", "PF_TSLAXUSD", "PI_XBTUSD", "FI_XBTUSD_261030",
       "FF_XBTUSD_261030"]


def main():
    root = Path(sys.argv[1])
    live = root / "live"
    out = root / "fixtures"
    out.mkdir(exist_ok=True)
    plog = {r["name"]: r for r in json.loads((live / "probe-log.json").read_text(encoding="utf-8"))}
    plog.update({r["name"]: r for r in json.loads((live / "probe2-log.json").read_text(encoding="utf-8"))})
    plog.update({r["name"]: r for r in json.loads((live / "probe3-log.json").read_text(encoding="utf-8"))})
    rows = []

    def put(name, src, body, trimmed, note):
        r = plog.get(src, {})
        hdr = {"source_url": r.get("url"), "http_status": r.get("status"),
               "captured_utc": (r.get("headers") or {}).get("Date") or "2026-10-16 (see probe logs)",
               "trimmed": trimmed, "note": note}
        data = json.dumps({"header": hdr, "body": body}, indent=1)
        (out / f"{name}.json").write_text(data, encoding="utf-8")
        rows.append((name, len(data.encode()), trimmed, hdr["source_url"], note))

    def load(n):
        return json.loads((live / f"{n}.json").read_text(encoding="utf-8"))

    ins = load("instruments")
    put("instruments_selected", "instruments",
        {**{k: v for k, v in ins.items() if k != "instruments"}, "instruments": [i for i in ins["instruments"] if i["symbol"] in SEL]},
        True, "full records for the edges: XBT naming, negative contractValueTradePrecision (PEPE -3, PUMP -2), maxOpenInterestUsd, makerProtectionMillis 20, GB ban, tradfi forex, commodity, pre-IPO with minRelativeFundingRate, xStock, inverse PI/FI, fixed-maturity FF")
    rules = [{k: i.get(k) for k in ("symbol", "type", "base", "quote", "pair", "category", "tradfi", "tickSize", "contractSize",
                                     "contractValueTradePrecision", "maxPositionSize", "maxOpenInterestUsd", "makerProtectionMillis",
                                     "fundingRateCoefficient", "maxRelativeFundingRate", "minRelativeFundingRate", "openingDate",
                                     "lastTradingTime", "postOnly", "suspended", "isExpired", "countriesBanned", "mtf")}
             | {"firstInitialMargin": i["marginLevels"][0]["initialMargin"], "hasPDSL": "payward_digital_solutions" in i["platformsPermitted"]}
             for i in ins["instruments"]]
    put("instruments_all_rules", "instruments", {"serverTime": ins["serverTime"], "rules": rules}, True,
        "compact rules of all 229 instruments (207 PF, 4 PI, 8 FI, 10 FF) for the admission count")
    tk = load("tickers")
    put("tickers_selected", "tickers", {**{k: v for k, v in tk.items() if k != "tickers"},
                                         "tickers": [t for t in tk["tickers"] if t["symbol"] in SEL]}, True,
        "perp, FF, FI, PI and tradfi tickers; fundingRate (absolute USD per contract per hour) = relativeFundingRate x indexPrice")
    ob = load("orderbook_PF_XBTUSD")
    put("orderbook_PF_XBTUSD_top25", "orderbook_PF_XBTUSD",
        {"result": ob["result"], "serverTime": ob["serverTime"],
         "orderBook": {"bids": ob["orderBook"]["bids"][:25], "asks": ob["orderBook"]["asks"][:25]},
         "_full_depth_levels": [len(ob["orderBook"]["bids"]), len(ob["orderBook"]["asks"])]}, True,
        "REST book is FULL depth (1828 bids, 1464 asks) with no sequence number; [price, size] arrays")
    h = load("history_PF_XBTUSD")
    put("history_PF_XBTUSD_l20", "history_PF_XBTUSD", {**h, "history": h["history"][:20]}, True,
        "public last-100 trades (7 days max), newest first; trade_id, sequence_id string, type fill")
    f = load("funding_hist_PF_XBTUSD")
    put("funding_hist_PF_XBTUSD_first5_last48", "funding_hist_PF_XBTUSD",
        {"result": f["result"], "serverTime": f["serverTime"], "rates_first5": f["rates"][:5], "rates_last48": f["rates"][-48:],
         "_rows": len(f["rates"])}, True,
        "one call returns ALL served history: 8772 hourly rows from 2025-10-15T08:00Z, ascending, no paging")
    s = load("instruments_status")
    put("instruments_status_selected", "instruments_status",
        {**{k: v for k, v in s.items() if k != "instrumentStatus"}, "instrumentStatus": [x for x in s["instrumentStatus"] if x["tradeable"] in SEL]},
        True, "price dislocation and extreme-volatility IM multiplier per market")
    put("charts_ticktypes", "charts_ticktypes", load("charts_ticktypes"), False, "tick types mark, spot, trade")
    for n, k in (("candles_trade_PF_XBTUSD_1m_7d", 10), ("candles_mark_PF_XBTUSD_1h_30d", 5),
                 ("candles_trade_PF_XBTUSD_1m_from2024", 5), ("candles_spot_PF_XBTUSD_1h_30d", 5)):
        c = load(n)
        put(n.replace("candles_", "candles_") + "_head", n, {"candles": c["candles"][:k], "more_candles": c["more_candles"],
                                                          "_returned": len(c["candles"])}, True,
            "at most 2000 candles per call (more_candles true); time ms; OHLC and volume are decimal STRINGS (spec says volume int64); mark/spot volume '0'")
    for n, k in (("an_oi_PF_XBTUSD_5m_1d", 6), ("an_liq_PF_XBTUSD_1h_7d", 24), ("an_funding_PF_XBTUSD_1h_2d", 4),
                 ("an_lsr_PF_XBTUSD_1h_1d", 24), ("an_oi_PF_XBTUSD_1h_from2024", 4), ("an_liq_PF_XBTUSD_1m_from2025", 10),
                 ("an_funding_PF_XBTUSD_1h_from2024", 0)):
        a = load(n)
        res = a["result"]
        data = res["data"]
        if isinstance(data, list):
            data = data[:k]
        elif isinstance(data, dict):
            data = {kk: (vv[:k] if isinstance(vv, list) else vv) for kk, vv in data.items()}
        put(n, n, {"result": {"timestamp": res["timestamp"][:k], "data": data, "more": res["more"],
                              "_buckets": len(res["timestamp"])}, "errors": a["errors"]}, True,
            "analytics: timestamp unit is SECONDS for open-interest/liquidation-volume/long-short-ratio but MILLISECONDS for funding; OI data is OHLC per bucket in contracts")
    for n, k in (("hist_exec_PF_XBTUSD_desc", 3), ("hist_exec_PF_XBTUSD_2023_asc", 2), ("hist_price_PF_XBTUSD", 5),
                 ("hist_orders_PF_XBTUSD", 5), ("hist_exec_PF_QNTUSD_first", 2)):
        e = load(n)
        put(n, n, {**{kk: vv for kk, vv in e.items() if kk != "elements"}, "elements": e["elements"][:k]}, True,
            "public history v3: Execution (maker/taker order, usdValue, markPrice), OrderPlaced/OrderUpdated/OrderCancelled, MarkPriceChanged; continuationToken; count capped 1000")
    for n in ("error_orderbook_unknown_symbol", "error_funding_hist_not_perp", "error_unknown_path"):
        put(n, n, load(n), False, "error shapes differ: flat 'error' string vs 'errors' list with code")
    put("error_candles_bad_resolution", "error_candles_bad_resolution",
        (live / "error_candles_bad_resolution.json").read_text(encoding="utf-8"), False, "charts API answers 400 with plain text, not JSON")
    put("demo_futures_redirect", "demo_tickers_PF_XBTUSD", (live / "demo_tickers_PF_XBTUSD.json").read_text(encoding="utf-8"), False,
        "demo-futures.kraken.com answers 301 to https://www.kraken.com/gb/features/futures: the demo is gone")
    w = json.loads((live / "ws-probe.json").read_text(encoding="utf-8"))
    smp = w["samples"]
    bs = smp.get("book_snapshot", {})
    smp["book_snapshot"] = {**bs, "bids": bs.get("bids", [])[:10], "asks": bs.get("asks", [])[:10]}
    tsn = smp.get("trade_snapshot", {})
    smp["trade_snapshot"] = {**tsn, "trades": tsn.get("trades", [])[:5]}
    rows_ws = {k: v for k, v in w.items() if k != "samples"}
    (out / "ws_public_session.json").write_text(json.dumps({"header": {"source_url": w["url"], "captured_utc": "2026-10-16T03:56Z",
                                                                       "trimmed": True, "note": "55 s public session: counts, seq checks, lag, book replay, first sample per feed"},
                                                            "summary": rows_ws, "samples": smp}, indent=1), encoding="utf-8")
    rows.append(("ws_public_session", (out / "ws_public_session.json").stat().st_size, True, w["url"], "public WS feeds"))
    m = json.loads((live / "ws_errors_and_book_sol.json").read_text(encoding="utf-8"))
    (out / "ws_errors_and_book_sol.json").write_text(json.dumps({"header": {"source_url": "wss://futures.kraken.com/ws/v1", "captured_utc": "2026-10-16T04:01Z",
                                                                            "trimmed": True, "note": "invalid product and invalid feed answer event 'alert' (docs say 'error'); snapshot seq N then deltas N+1, N+2 ..."},
                                                                 "messages": m}, indent=1), encoding="utf-8")
    rows.append(("ws_errors_and_book_sol", (out / "ws_errors_and_book_sol.json").stat().st_size, True, "wss://futures.kraken.com/ws/v1", "WS alerts and seq"))
    lines = ["# Kraken Derivatives public fixtures (kraken-api, 2026-10-16)", "",
             "LIVE keyless captures from the user's Windows PC (not the router), 2026-10-16 03:51-04:02 UTC: 36 public REST GETs to",
             "futures.kraken.com paced one per 6 s, one GET to demo-futures.kraken.com, two public WebSocket sessions (55 s and 12 s)",
             "to wss://futures.kraken.com/ws/v1 with websockets 17.2 from .venv. No account, no key, no signature, no private feed.",
             "Raw bodies are in ../live/; the probes are ../probe.py, ../probe2.py, ../probe3.py, ../ws_probe.py.", "",
             "| file | bytes | trimmed | source | what it proves |", "|---|---|---|---|---|"]
    for name, size, trimmed, src, note in rows:
        lines.append(f"| `{name}.json` | {size} | {'yes' if trimmed else 'no'} | `{src}` | {note} |")
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(len(rows), "fixtures")


if __name__ == "__main__":
    main()
