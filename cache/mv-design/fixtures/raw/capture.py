"""LA-MV1 keyless public capture (network stage) for Bybit V5 and OKX V5.

Usage: python -I capture.py bybit|okx <raw_dir>

REST: stdlib urllib only, GET only, no key, no signature, no account.
WS: the `websockets` package already installed in the venv (public channels only).
Pacing: at least 1.1 s between request starts (REST) and between WS sends, per venue.
Every response is written unedited to <raw_dir>/<name>.json for the build stage.
"""
import asyncio
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "trader-fixture-capture/0.1 (keyless public read; LA-MV1)"
GAP_S = 1.1
WS_WINDOW_S = 58.0


def now_ms():
    return int(time.time() * 1000)


class Pacer:
    def __init__(self):
        self.last = 0.0
        self.count = 0

    def wait(self):
        d = self.last + GAP_S - time.monotonic()
        if d > 0:
            time.sleep(d)
        self.last = time.monotonic()
        self.count += 1


PACER = Pacer()


def get(raw_dir, name, base, path, params=None, extra_headers=None):
    PACER.wait()
    params = dict(params or {})
    q = urllib.parse.urlencode(params)
    url = base + path + ("?" + q if q else "")
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    hdrs.update(extra_headers or {})
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    t0 = now_ms()
    p0 = time.perf_counter()
    status, headers, body, err = None, [], b"", None
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status = r.status
            headers = list(r.headers.items())
            body = r.read()
    except urllib.error.HTTPError as e:
        status = e.code
        headers = list(e.headers.items())
        body = e.read()
    except Exception as e:  # network failure: recorded, never retried in a loop
        err = repr(e)
    rtt = round((time.perf_counter() - p0) * 1000, 1)
    t1 = now_ms()
    rec = {"name": name, "url": url, "base": base, "path": path, "params": params,
           "request_headers": hdrs, "status": status, "headers": headers, "t0_ms": t0, "t1_ms": t1,
           "rtt_ms": rtt, "error": err, "body_bytes": len(body), "body_text": body.decode("utf-8", "replace")}
    (raw_dir / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    print(f"{name:42s} {status} {len(body):>8d} B {rtt:>7.1f} ms {err or ''}", flush=True)
    try:
        return json.loads(rec["body_text"])
    except Exception:
        return None


async def ws_session(raw_dir, name, url, sends, start_delay=0.0, window=WS_WINDOW_S):
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed

    await asyncio.sleep(start_delay)
    rec = {"name": name, "url": url, "window_s": window, "sends_plan": sends, "frames": [],
           "status": None, "headers": [], "connect_ms": None, "error": None, "close": None}
    t_open0 = now_ms()
    try:
        async with connect(url, open_timeout=20, ping_interval=None, max_size=2 ** 23,
                           max_queue=4096, user_agent_header=UA) as ws:
            rec["connect_ms"] = now_ms()
            rec["connect_rtt_ms"] = rec["connect_ms"] - t_open0
            rec["status"] = ws.response.status_code
            rec["headers"] = list(ws.response.headers.raw_items())
            t_start = time.monotonic()
            frames = rec["frames"]

            async def sender():
                last = 0.0
                for off, msg in sends:
                    off = max(off, last + GAP_S)
                    d = t_start + off - time.monotonic()
                    if d > 0:
                        await asyncio.sleep(d)
                    if time.monotonic() - t_start >= window:
                        return
                    text = msg if isinstance(msg, str) else json.dumps(msg, separators=(",", ":"))
                    await ws.send(text)
                    frames.append({"t": now_ms(), "dir": "out", "raw": text})
                    last = off

            async def receiver():
                while True:
                    rem = t_start + window - time.monotonic()
                    if rem <= 0:
                        return
                    try:
                        m = await asyncio.wait_for(ws.recv(), timeout=rem)
                    except asyncio.TimeoutError:
                        return
                    except ConnectionClosed as e:
                        rec["close"] = {"code": getattr(e.rcvd, "code", None) if e.rcvd else None,
                                        "reason": getattr(e.rcvd, "reason", None) if e.rcvd else None,
                                        "t": now_ms()}
                        return
                    if isinstance(m, bytes):
                        m = m.decode("utf-8", "replace")
                    frames.append({"t": now_ms(), "dir": "in", "raw": m})

            await asyncio.gather(sender(), receiver())
    except Exception as e:
        rec["error"] = repr(e)
    rec["end_ms"] = now_ms()
    (raw_dir / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    n_in = sum(1 for f in rec["frames"] if f["dir"] == "in")
    print(f"{name:42s} ws status={rec['status']} frames_in={n_in} err={rec['error']}", flush=True)


# ------------------------------------------------------------------ Bybit
def bybit(raw):
    B = "https://api.bybit.com"
    get(raw, "time", B, "/v5/market/time")
    get(raw, "system_status", B, "/v5/system/status")
    p1 = get(raw, "instruments_linear_page1", B, "/v5/market/instruments-info", {"category": "linear", "limit": "3"})
    cur = ((p1 or {}).get("result") or {}).get("nextPageCursor") or ""
    if cur:
        get(raw, "instruments_linear_page2", B, "/v5/market/instruments-info",
            {"category": "linear", "limit": "3", "cursor": cur})
    allp = get(raw, "instruments_linear_all", B, "/v5/market/instruments-info", {"category": "linear", "limit": "1000"})
    inst = list(((allp or {}).get("result") or {}).get("list") or [])
    cur = ((allp or {}).get("result") or {}).get("nextPageCursor") or ""
    page = 2
    while cur and page <= 3:
        nx = get(raw, f"instruments_linear_all_p{page}", B, "/v5/market/instruments-info",
                 {"category": "linear", "limit": "1000", "cursor": cur})
        inst += list(((nx or {}).get("result") or {}).get("list") or [])
        cur = ((nx or {}).get("result") or {}).get("nextPageCursor") or ""
        page += 1
    for st in ("PreLaunch", "Delivering", "Closed"):
        get(raw, f"instruments_linear_status_{st.lower()}", B, "/v5/market/instruments-info",
            {"category": "linear", "status": st, "limit": "1000"})
    tk = get(raw, "tickers_linear_all", B, "/v5/market/tickers", {"category": "linear"})
    tickers = list(((tk or {}).get("result") or {}).get("list") or [])
    get(raw, "tickers_linear_btcusdt", B, "/v5/market/tickers", {"category": "linear", "symbol": "BTCUSDT"})

    by_sym = {i["symbol"]: i for i in inst}
    thin = None
    best = None
    for t in tickers:
        i = by_sym.get(t["symbol"])
        if not i or i.get("contractType") != "LinearPerpetual" or i.get("quoteCoin") != "USDT":
            continue
        if i.get("symbolType") not in ("", "innovation") or i.get("tags"):
            continue
        try:
            v = float(t.get("turnover24h") or 0)
        except ValueError:
            continue
        if v > 0 and t.get("bid1Price") and t.get("ask1Price") and (best is None or v < best):
            best, thin = v, t["symbol"]
    thin = thin or "BTCUSDT"
    fi60 = next((i["symbol"] for i in inst if i.get("fundingInterval") == 60 and i.get("quoteCoin") == "USDT"), None)
    fi60 = fi60 or next((i["symbol"] for i in inst if i.get("fundingInterval") == 240), "ETHUSDT")
    (raw / "_choices.json").write_text(json.dumps({"thin": thin, "thin_turnover24h": best, "funding_other": fi60}),
                                       encoding="utf-8")

    get(raw, "orderbook_btcusdt_l50", B, "/v5/market/orderbook", {"category": "linear", "symbol": "BTCUSDT", "limit": "50"})
    get(raw, "orderbook_thin_l50", B, "/v5/market/orderbook", {"category": "linear", "symbol": thin, "limit": "50"})
    get(raw, "recent_trade_btcusdt_l20", B, "/v5/market/recent-trade", {"category": "linear", "symbol": "BTCUSDT", "limit": "20"})
    get(raw, "kline_btcusdt_1m_l10", B, "/v5/market/kline", {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "10"})
    get(raw, "kline_btcusdt_d_l3", B, "/v5/market/kline", {"category": "linear", "symbol": "BTCUSDT", "interval": "D", "limit": "3"})
    get(raw, "mark_price_kline_btcusdt_1m_l5", B, "/v5/market/mark-price-kline", {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "5"})
    get(raw, "index_price_kline_btcusdt_1m_l5", B, "/v5/market/index-price-kline", {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "limit": "5"})
    get(raw, "funding_history_btcusdt_l10", B, "/v5/market/funding/history", {"category": "linear", "symbol": "BTCUSDT", "limit": "10"})
    get(raw, "funding_history_other_l10", B, "/v5/market/funding/history", {"category": "linear", "symbol": fi60, "limit": "10"})
    get(raw, "open_interest_btcusdt_5min_l5", B, "/v5/market/open-interest", {"category": "linear", "symbol": "BTCUSDT", "intervalTime": "5min", "limit": "5"})
    get(raw, "risk_limit_btcusdt", B, "/v5/market/risk-limit", {"category": "linear", "symbol": "BTCUSDT"})
    get(raw, "risk_limit_thin", B, "/v5/market/risk-limit", {"category": "linear", "symbol": thin})
    get(raw, "error_tickers_unknown_symbol", B, "/v5/market/tickers", {"category": "linear", "symbol": "NOSUCHCOINUSDT"})
    get(raw, "error_instruments_bad_category", B, "/v5/market/instruments-info", {"category": "bogus"})
    get(raw, "error_kline_bad_interval", B, "/v5/market/kline", {"category": "linear", "symbol": "BTCUSDT", "interval": "7"})
    get(raw, "error_unknown_path", B, "/v5/market/nosuchpath", {"category": "linear"})
    get(raw, "announcements_delistings_l5", B, "/v5/announcements/index", {"locale": "en-US", "type": "delistings", "limit": "5"})
    get(raw, "time_bytick", "https://api.bytick.com", "/v5/market/time")
    print("REST requests:", PACER.count, flush=True)

    liq = [f"allLiquidation.{s}" for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT")]
    sends = [
        (0.5, {"op": "subscribe", "req_id": "sub-tickers", "args": ["tickers.BTCUSDT"]}),
        (1.7, {"op": "subscribe", "req_id": "sub-book", "args": ["orderbook.50.BTCUSDT", "orderbook.1.BTCUSDT"]}),
        (2.9, {"op": "subscribe", "req_id": "sub-trade", "args": ["publicTrade.BTCUSDT"]}),
        (4.1, {"op": "subscribe", "req_id": "sub-liq", "args": liq}),
        (5.3, {"op": "subscribe", "req_id": "sub-kline", "args": ["kline.1.BTCUSDT"]}),
        (6.5, {"op": "subscribe", "req_id": "sub-bad", "args": ["nosuchtopic.BTCUSDT"]}),
        (7.7, {"op": "ping", "req_id": "ping-1"}),
        (30.0, {"op": "ping", "req_id": "ping-2"}),
        (50.0, {"op": "unsubscribe", "req_id": "unsub-kline", "args": ["kline.1.BTCUSDT"]}),
    ]
    asyncio.run(ws_session(raw, "ws_public_linear", "wss://stream.bybit.com/v5/public/linear", sends))


# ------------------------------------------------------------------ OKX
def okx(raw):
    O = "https://openapi.okx.com"
    get(raw, "time", O, "/api/v5/public/time")
    get(raw, "system_status", O, "/api/v5/system/status")
    ins = get(raw, "instruments_swap_all", O, "/api/v5/public/instruments", {"instType": "SWAP"})
    inst = list((ins or {}).get("data") or [])
    get(raw, "instruments_swap_btc", O, "/api/v5/public/instruments", {"instType": "SWAP", "instId": "BTC-USDT-SWAP"})
    fr = get(raw, "funding_rate_any", O, "/api/v5/public/funding-rate", {"instId": "ANY"})
    frs = list((fr or {}).get("data") or [])
    get(raw, "funding_rate_btc", O, "/api/v5/public/funding-rate", {"instId": "BTC-USDT-SWAP"})
    get(raw, "funding_rate_history_btc_l10", O, "/api/v5/public/funding-rate-history", {"instId": "BTC-USDT-SWAP", "limit": "10"})
    other = None
    for pref in (3600000, 7200000, 14400000):
        for r in frs:
            try:
                iv = int(r["nextFundingTime"]) - int(r["fundingTime"])
            except (KeyError, ValueError):
                continue
            if iv == pref and r.get("instId", "").endswith("-USDT-SWAP"):
                other = r["instId"]
                break
        if other:
            break
    other = other or "ETH-USDT-SWAP"
    get(raw, "funding_rate_history_other_l10", O, "/api/v5/public/funding-rate-history", {"instId": other, "limit": "10"})
    get(raw, "open_interest_btc", O, "/api/v5/public/open-interest", {"instType": "SWAP", "instId": "BTC-USDT-SWAP"})
    get(raw, "open_interest_swap_all", O, "/api/v5/public/open-interest", {"instType": "SWAP"})
    get(raw, "mark_price_btc", O, "/api/v5/public/mark-price", {"instType": "SWAP", "instId": "BTC-USDT-SWAP"})
    get(raw, "mark_price_swap_all", O, "/api/v5/public/mark-price", {"instType": "SWAP"})
    get(raw, "price_limit_btc", O, "/api/v5/public/price-limit", {"instId": "BTC-USDT-SWAP"})
    get(raw, "position_tiers_btc_isolated", O, "/api/v5/public/position-tiers",
        {"instType": "SWAP", "tdMode": "isolated", "instFamily": "BTC-USDT"})
    tk = get(raw, "tickers_swap_all", O, "/api/v5/market/tickers", {"instType": "SWAP"})
    tks = list((tk or {}).get("data") or [])
    by_id = {i["instId"]: i for i in inst}
    thin, best = None, None
    for t in tks:
        i = by_id.get(t["instId"])
        if not i or i.get("settleCcy") != "USDT" or i.get("ctType") != "linear" or i.get("state") != "live":
            continue
        if i.get("ruleType") != "normal" or i.get("instCategory") != "1":
            continue
        try:
            v = float(t.get("volCcy24h") or 0) * float(t.get("last") or 0)
        except ValueError:
            continue
        if v > 0 and t.get("bidPx") and t.get("askPx") and (best is None or v < best):
            best, thin = v, t["instId"]
    thin = thin or "BTC-USDT-SWAP"
    fam = by_id.get(thin, {}).get("instFamily") or thin.rsplit("-", 1)[0]
    (raw / "_choices.json").write_text(json.dumps({"thin": thin, "thin_usd_vol24h": best, "thin_family": fam,
                                                   "funding_other": other}), encoding="utf-8")
    get(raw, "position_tiers_thin_cross", O, "/api/v5/public/position-tiers",
        {"instType": "SWAP", "tdMode": "cross", "instFamily": fam})
    get(raw, "ticker_btc", O, "/api/v5/market/ticker", {"instId": "BTC-USDT-SWAP"})
    get(raw, "books_btc_sz50", O, "/api/v5/market/books", {"instId": "BTC-USDT-SWAP", "sz": "50"})
    get(raw, "books_thin_sz50", O, "/api/v5/market/books", {"instId": thin, "sz": "50"})
    get(raw, "candles_btc_1m_l10", O, "/api/v5/market/candles", {"instId": "BTC-USDT-SWAP", "bar": "1m", "limit": "10"})
    get(raw, "history_candles_btc_1h_l5", O, "/api/v5/market/history-candles", {"instId": "BTC-USDT-SWAP", "bar": "1H", "limit": "5"})
    get(raw, "trades_btc_l20", O, "/api/v5/market/trades", {"instId": "BTC-USDT-SWAP", "limit": "20"})
    get(raw, "error_instruments_bad_insttype", O, "/api/v5/public/instruments", {"instType": "BOGUS"})
    get(raw, "error_books_unknown_instid", O, "/api/v5/market/books", {"instId": "NOSUCHCOIN-USDT-SWAP"})
    get(raw, "error_candles_bad_bar", O, "/api/v5/market/candles", {"instId": "BTC-USDT-SWAP", "bar": "7m"})
    get(raw, "error_unknown_path", O, "/api/v5/market/nosuchpath", {"instId": "BTC-USDT-SWAP"})
    get(raw, "announcements_delistings", O, "/api/v5/support/announcements", {"annType": "announcements-delistings"},
        extra_headers={"Accept-Language": "en-US"})
    get(raw, "time_www", "https://www.okx.com", "/api/v5/public/time")
    print("REST requests:", PACER.count, flush=True)

    I = "BTC-USDT-SWAP"
    pub = [
        (0.5, {"id": "sub1", "op": "subscribe", "args": [{"channel": "tickers", "instId": I}]}),
        (1.7, {"id": "sub2", "op": "subscribe", "args": [{"channel": "bbo-tbt", "instId": I}]}),
        (2.9, {"id": "sub3", "op": "subscribe", "args": [{"channel": "books5", "instId": I}]}),
        (4.1, {"id": "sub4", "op": "subscribe", "args": [{"channel": "books", "instId": I}]}),
        (5.3, {"id": "sub5", "op": "subscribe", "args": [{"channel": "trades", "instId": I}]}),
        (6.5, {"id": "sub6", "op": "subscribe", "args": [{"channel": "mark-price", "instId": I}]}),
        (7.7, {"id": "sub7", "op": "subscribe", "args": [{"channel": "funding-rate", "instId": I}]}),
        (8.9, {"id": "sub8", "op": "subscribe", "args": [{"channel": "liquidation-orders", "instType": "SWAP"}]}),
        (10.1, {"id": "bad1", "op": "subscribe", "args": [{"channel": "nosuchchannel", "instId": I}]}),
        (11.3, {"id": "bad2", "op": "subscribe", "args": [{"channel": "candle1m", "instId": I}]}),
        (12.5, "ping"),
        (40.0, "ping"),
        (50.0, {"id": "unsub1", "op": "unsubscribe", "args": [{"channel": "bbo-tbt", "instId": I}]}),
    ]
    biz = [
        (1.0, {"id": "cdl1", "op": "subscribe", "args": [{"channel": "candle1m", "instId": I}]}),
        (16.0, "ping"),
    ]

    async def both():
        await asyncio.gather(
            ws_session(raw, "ws_public", "wss://ws.okx.com:443/ws/v5/public", pub),
            ws_session(raw, "ws_business", "wss://ws.okx.com:443/ws/v5/business", biz, start_delay=14.0),
        )
    asyncio.run(both())


def main():
    venue, raw_dir = sys.argv[1], Path(sys.argv[2])
    raw_dir.mkdir(parents=True, exist_ok=True)
    {"bybit": bybit, "okx": okx}[venue](raw_dir)


if __name__ == "__main__":
    main()
