"""LA-FV3 (FV PLAN 9.3): keyless public REST capture, network part.

Usage: python -I capture.py <new empty raw dir>

Only unauthenticated public GETs: no key, no signature, no login, no cookie, no WebSocket.
Every request is spaced at least MIN_GAP_S seconds after the previous one ended (all venues in one
sequence, so each venue sees well under 1 request per second). A 418, 429 or 403 answer stops every
further request to that venue. A failed request is recorded and the run continues.

Writes <raw>/<venue>/<id>.body (the decoded body bytes exactly as received) and <raw>/index.json
(per request: URL asked, final URL that answered after any redirect, UTC times, HTTP status, selected
headers, body size and sha256; the selection decisions the dependent requests used; and the sha256 of
the running scripts, taken when the Capturer starts). build.py trims these into the fixtures.

History: runs run1 and run2 of 2026-10-23 were made before final_url and scripts_sha256 existed; the
bytes of the scripts that made them are kept in as-run/ (see as-run/evidence.json).
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import pathlib
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from decimal import Decimal
from typing import Any

MIN_GAP_S = 1.2
TIMEOUT_S = 30.0
UA = "crypto-fv-fixture-capture/1 (keyless public GET)"
STOP_STATUSES = (403, 418, 429)
KEEP_HEADER_WORDS = ("limit", "weight", "used", "retry", "ratelimit", "date", "content-type", "content-encoding", "server")


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def running_scripts() -> list[pathlib.Path]:
    """This module and the script that was started (capture.py itself, or followup.py importing it)."""
    here = pathlib.Path(__file__).resolve()
    started = getattr(sys.modules.get("__main__"), "__file__", None)
    out = [here]
    if started and pathlib.Path(started).resolve() != here:
        out.append(pathlib.Path(started).resolve())
    return out


class Capturer:
    def __init__(self, raw: pathlib.Path, scripts: list[pathlib.Path] | None = None) -> None:
        self.raw = raw
        self.records: list[dict[str, Any]] = []
        self.selection: dict[str, Any] = {}
        self.blocked: dict[str, str] = {}
        self.last_end = 0.0
        self.ctx = ssl.create_default_context()
        # Hashed now, when the run starts, so index.json names the bytes that ran even if a script is edited later.
        self.scripts_sha256 = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (running_scripts() if scripts is None else scripts)}
        self.scripts_hashed_utc = utc_now()

    def get(self, venue: str, rid: str, base: str, params: dict[str, str] | None = None) -> Any:
        url = base + ("?" + urllib.parse.urlencode(params) if params else "")
        rec: dict[str, Any] = {"id": rid, "venue": venue, "method": "GET", "url": url}
        self.records.append(rec)
        if venue in self.blocked:
            rec["skipped"] = "venue stopped after " + self.blocked[venue]
            print(f"{rid} SKIPPED {url}", flush=True)
            return None
        wait = MIN_GAP_S - (time.monotonic() - self.last_end)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(
            url,
            method="GET",
            headers={"Accept": "application/json", "Accept-Encoding": "gzip", "User-Agent": UA},
        )
        rec["request_headers"] = dict(req.header_items())
        rec["requested_utc"] = utc_now()
        t0 = time.monotonic()
        status: int | None = None
        wire = b""
        headers: Any = None
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S, context=self.ctx) as resp:
                status = resp.status
                headers = resp.headers
                rec["final_url"] = resp.geturl()  # urllib follows redirects silently; build.py refuses another host
                rec["reason"] = resp.reason
                wire = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            headers = exc.headers
            rec["final_url"] = exc.geturl()
            rec["reason"] = exc.reason
            try:
                wire = exc.read()
            finally:
                exc.close()
        except Exception as exc:  # noqa: BLE001 - record and continue
            rec["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            self.last_end = time.monotonic()
            rec["received_utc"] = utc_now()
            rec["elapsed_ms"] = round((self.last_end - t0) * 1000, 1)
        if status is None:
            print(f"{rid} ERROR {rec['error']} {url}", flush=True)
            return None
        rec["http_status"] = status
        hdrs = {k: v for k, v in headers.items() if any(w in k.lower() for w in KEEP_HEADER_WORDS)}
        rec["response_headers_subset"] = hdrs
        enc = (headers.get("Content-Encoding") or "").lower()
        if enc == "gzip":
            body = gzip.decompress(wire)
        elif enc == "deflate":
            body = zlib.decompress(wire)
        else:
            body = wire
        rec["wire_bytes"] = len(wire)
        rec["content_encoding"] = enc or "identity"
        rec["full_body_bytes"] = len(body)
        rec["full_body_sha256"] = hashlib.sha256(body).hexdigest()
        out = self.raw / venue / f"{rid}.body"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(body)
        rec["raw_file"] = f"{venue}/{rid}.body"
        print(f"{rid} {status} {len(body)}B {url}", flush=True)
        if status in STOP_STATUSES:
            self.blocked[venue] = f"{rid} HTTP {status}"
        try:
            return json.loads(body)
        except ValueError as exc:
            rec["json_error"] = str(exc)
            return None

    def save(self) -> None:
        idx = {
            "task": "LA-FV3",
            "python": sys.version,
            "min_gap_s": MIN_GAP_S,
            "user_agent": UA,
            "scripts_sha256": self.scripts_sha256,
            "scripts_hashed_utc": self.scripts_hashed_utc,
            "finished_utc": utc_now(),
            "blocked_venues": self.blocked,
            "selection": self.selection,
            "requests": self.records,
        }
        (self.raw / "index.json").write_text(json.dumps(idx, indent=1, ensure_ascii=False), encoding="utf-8")


def target_expiry(now: dt.datetime) -> dt.datetime:
    """The next Friday at least 5 days ahead, 08:00 UTC (a weekly/monthly expiry listed on all four venues)."""
    day = (now + dt.timedelta(days=5)).date()
    while day.weekday() != 4:
        day += dt.timedelta(days=1)
    return dt.datetime(day.year, day.month, day.day, 8, 0, tzinfo=dt.UTC)


def pick_expiry_ms(expiries_ms: set[int], target: dt.datetime, now: dt.datetime) -> int | None:
    tms = int(target.timestamp() * 1000)
    if tms in expiries_ms:
        return tms
    later = sorted(e for e in expiries_ms if e >= int((now + dt.timedelta(days=3)).timestamp() * 1000))
    return later[0] if later else None


def nearest(values: list[Decimal], ref: Decimal) -> Decimal:
    return min(values, key=lambda v: (abs(v - ref), v))


def binance(c: Capturer, now: dt.datetime, target: dt.datetime) -> None:
    v = "binance"
    c.get(v, "B01_spot_exchangeInfo", "https://api.binance.com/api/v3/exchangeInfo")
    c.get(v, "B02_spot_depth_BTCUSDT", "https://api.binance.com/api/v3/depth", {"symbol": "BTCUSDT", "limit": "20"})
    c.get(v, "B03_spot_bookTicker_BTCUSDT", "https://api.binance.com/api/v3/ticker/bookTicker", {"symbol": "BTCUSDT"})
    # Keyless probes of the margin reference reads (FV PLAN 8.1 marks keyless access UNVERIFIED). These /sapi reads,
    # like Bybit position-tiers below, are auth-only endpoints: run 1 asked each once without any credential and they
    # refused (kept as fixtures). A later capture should drop such probes unless the plan asks for them.
    c.get(v, "B04_margin_allPairs_keyless_probe", "https://api.binance.com/sapi/v1/margin/allPairs")
    c.get(v, "B05_margin_isolated_allPairs_keyless_probe", "https://api.binance.com/sapi/v1/margin/isolated/allPairs")
    c.get(
        v,
        "B06_margin_next_hourly_interest_rate_keyless_probe",
        "https://api.binance.com/sapi/v1/margin/next-hourly-interest-rate",
        {"assets": "BTC,USDT", "isIsolated": "TRUE"},
    )
    info = c.get(v, "B07_options_exchangeInfo", "https://eapi.binance.com/eapi/v1/exchangeInfo")
    idx = c.get(v, "B08_options_index_BTCUSDT", "https://eapi.binance.com/eapi/v1/index", {"underlying": "BTCUSDT"})
    c.get(v, "B09_options_mark_all", "https://eapi.binance.com/eapi/v1/mark")
    c.get(v, "B10_options_ticker_all", "https://eapi.binance.com/eapi/v1/ticker")
    sel: dict[str, Any] = {}
    if isinstance(info, dict) and isinstance(idx, dict):
        rows = [s for s in info.get("optionSymbols", []) if s.get("underlying") == "BTCUSDT"]
        exp = pick_expiry_ms({int(s["expiryDate"]) for s in rows}, target, now)
        if exp is not None:
            chain = [s for s in rows if int(s["expiryDate"]) == exp]
            strike = nearest(sorted({Decimal(s["strikePrice"]) for s in chain}), Decimal(idx["indexPrice"]))
            atm = [s["symbol"] for s in chain if Decimal(s["strikePrice"]) == strike]
            call = next((s for s in atm if s.endswith("-C")), None)
            sel = {"expiry_ms": exp, "index": idx["indexPrice"], "atm_strike": str(strike), "atm_symbols": sorted(atm)}
            if call:
                c.get(v, "B11_options_depth_ATM_call", "https://eapi.binance.com/eapi/v1/depth", {"symbol": call, "limit": "10"})
                sel["depth_symbol"] = call
    c.selection["binance_options"] = sel
    c.get(v, "B12_usdm_exchangeInfo", "https://fapi.binance.com/fapi/v1/exchangeInfo")
    c.get(v, "B13_usdm_delivery_price_BTCUSDT", "https://fapi.binance.com/futures/data/delivery-price", {"pair": "BTCUSDT"})
    c.get(v, "B14_coinm_exchangeInfo", "https://dapi.binance.com/dapi/v1/exchangeInfo")


def bybit(c: Capturer, now: dt.datetime, target: dt.datetime) -> None:
    v = "bybit"
    b = "https://api.bybit.com"
    c.get(v, "Y01_spot_instruments", b + "/v5/market/instruments-info", {"category": "spot"})
    c.get(v, "Y02_spot_orderbook_BTCUSDT", b + "/v5/market/orderbook", {"category": "spot", "symbol": "BTCUSDT", "limit": "50"})
    c.get(v, "Y03_spot_tickers_BTCUSDT", b + "/v5/market/tickers", {"category": "spot", "symbol": "BTCUSDT"})
    c.get(v, "Y04_margin_vip_data_novip", b + "/v5/spot-margin-trade/data", {"vipLevel": "No VIP"})
    c.get(v, "Y05_margin_collateral_keyless_probe", b + "/v5/spot-margin-trade/collateral", {"currency": "BTC"})
    c.get(v, "Y06_margin_position_tiers_keyless_probe", b + "/v5/spot-margin-trade/position-tiers", {"currency": "BTC"})
    inv = c.get(v, "Y07_inverse_instruments", b + "/v5/market/instruments-info", {"category": "inverse"})
    sel: dict[str, Any] = {}
    if isinstance(inv, dict):
        fut = [r for r in inv["result"]["list"] if r.get("contractType") == "InverseFutures" and r.get("baseCoin") == "BTC"]
        fut.sort(key=lambda r: int(r["deliveryTime"]))
        if fut:
            sel["inverse_future"] = fut[0]["symbol"]
            c.get(v, "Y08_inverse_tickers_future", b + "/v5/market/tickers", {"category": "inverse", "symbol": fut[0]["symbol"]})
    c.get(v, "Y09_inverse_delivery_price", b + "/v5/market/delivery-price", {"category": "inverse", "limit": "5"})
    lin = c.get(v, "Y10_linear_instruments_BTC", b + "/v5/market/instruments-info", {"category": "linear", "baseCoin": "BTC", "limit": "1000"})
    if isinstance(lin, dict):
        fut = [r for r in lin["result"]["list"] if r.get("contractType") == "LinearFutures"]
        fut.sort(key=lambda r: int(r["deliveryTime"]))
        if fut:
            sel["linear_future"] = fut[0]["symbol"]
            c.get(v, "Y11_linear_tickers_future", b + "/v5/market/tickers", {"category": "linear", "symbol": fut[0]["symbol"]})
    c.get(v, "Y12_linear_delivery_price", b + "/v5/market/delivery-price", {"category": "linear", "limit": "5"})
    c.get(v, "Y13_option_base_coins", b + "/v5/market/option-base-coins")
    opt = c.get(v, "Y14_option_instruments_BTC", b + "/v5/market/instruments-info", {"category": "option", "baseCoin": "BTC", "limit": "1000"})
    if isinstance(opt, dict):
        rows = opt["result"]["list"]
        exp = pick_expiry_ms({int(r["deliveryTime"]) for r in rows}, target, now)
        if exp is not None:
            exp_date = dt.datetime.fromtimestamp(exp / 1000, dt.UTC).strftime("%d%b%y").upper()
            sel["option_expiry_ms"] = exp
            sel["option_expDate"] = exp_date
            tick = c.get(v, "Y15_option_tickers_expiry", b + "/v5/market/tickers", {"category": "option", "baseCoin": "BTC", "expDate": exp_date})
            chain = [r for r in rows if int(r["deliveryTime"]) == exp]
            if isinstance(tick, dict) and tick.get("result", {}).get("list") and chain:
                und = Decimal(tick["result"]["list"][0]["underlyingPrice"])
                strikes = sorted({Decimal(r["symbol"].split("-")[2]) for r in chain})
                strike = nearest(strikes, und)
                call = next((r["symbol"] for r in chain if Decimal(r["symbol"].split("-")[2]) == strike and r["optionsType"] == "Call"), None)
                sel["option_underlying"] = str(und)
                sel["option_atm_strike"] = str(strike)
                if call:
                    sel["option_book_symbol"] = call
                    c.get(v, "Y16_option_orderbook_ATM_call", b + "/v5/market/orderbook", {"category": "option", "symbol": call, "limit": "25"})
    c.get(v, "Y17_option_delivery_price_BTC", b + "/v5/market/delivery-price", {"category": "option", "baseCoin": "BTC", "limit": "5"})
    c.get(v, "Y18_option_historical_volatility_BTC", b + "/v5/market/historical-volatility", {"category": "option", "baseCoin": "BTC", "period": "7"})
    spr = c.get(v, "Y19_spread_instruments", b + "/v5/spread/instrument")
    if isinstance(spr, dict):
        rows = spr.get("result", {}).get("list", [])
        pick = next((r for r in rows if r.get("contractType") == "FundingRateArb" and r.get("baseCoin") == "BTC"), None)
        pick = pick or (rows[0] if rows else None)
        if pick:
            sel["spread_symbol"] = pick["symbol"]
            c.get(v, "Y20_spread_orderbook", b + "/v5/spread/orderbook", {"symbol": pick["symbol"], "limit": "25"})
            c.get(v, "Y21_spread_tickers", b + "/v5/spread/tickers", {"symbol": pick["symbol"]})
    c.selection["bybit"] = sel


def okx(c: Capturer, now: dt.datetime, target: dt.datetime) -> None:
    v = "okx"
    b = "https://www.okx.com"
    c.get(v, "O01_spot_instruments", b + "/api/v5/public/instruments", {"instType": "SPOT"})
    c.get(v, "O02_spot_books_BTC-USDT", b + "/api/v5/market/books", {"instId": "BTC-USDT", "sz": "20"})
    c.get(v, "O03_spot_ticker_BTC-USDT", b + "/api/v5/market/ticker", {"instId": "BTC-USDT"})
    c.get(v, "O04_margin_instruments", b + "/api/v5/public/instruments", {"instType": "MARGIN"})
    c.get(v, "O05_margin_interest_rate_loan_quota", b + "/api/v5/public/interest-rate-loan-quota")
    c.get(v, "O06_futures_instruments", b + "/api/v5/public/instruments", {"instType": "FUTURES"})
    c.get(v, "O07_futures_settlement_history_BTC-USD", b + "/api/v5/public/settlement-history", {"instFamily": "BTC-USD"})
    c.get(v, "O08_futures_delivery_history_BTC-USD", b + "/api/v5/public/delivery-exercise-history", {"instType": "FUTURES", "instFamily": "BTC-USD", "limit": "5"})
    c.get(v, "O09_inverse_swap_instruments_BTC-USD", b + "/api/v5/public/instruments", {"instType": "SWAP", "instFamily": "BTC-USD"})
    c.get(v, "O10_inverse_swap_ticker_BTC-USD-SWAP", b + "/api/v5/market/ticker", {"instId": "BTC-USD-SWAP"})
    sel: dict[str, Any] = {}
    exp_code = target.strftime("%y%m%d")
    for fam, rid_i, rid_s in (("BTC-USD", "O11", "O13"), ("BTC-USD_UM", "O12", "O14")):
        ins = c.get(v, f"{rid_i}_option_instruments_{fam}", b + "/api/v5/public/instruments", {"instType": "OPTION", "instFamily": fam})
        code = exp_code
        exp = None
        if isinstance(ins, dict):
            exps = {int(r["expTime"]) for r in ins.get("data", [])}
            exp = pick_expiry_ms(exps, target, now)
            if exp is not None:
                code = dt.datetime.fromtimestamp(exp / 1000, dt.UTC).strftime("%y%m%d")
        sel[f"option_expTime_{fam}"] = code
        summ = c.get(v, f"{rid_s}_option_opt_summary_{fam}", b + "/api/v5/public/opt-summary", {"instFamily": fam, "expTime": code})
        if fam == "BTC-USD_UM" and isinstance(summ, dict) and summ.get("data") and isinstance(ins, dict) and exp is not None:
            fwd = Decimal(summ["data"][0]["fwdPx"])
            chain = [r for r in ins["data"] if int(r["expTime"]) == exp]
            strikes = sorted({Decimal(r["stk"]) for r in chain})
            if strikes:
                strike = nearest(strikes, fwd)
                call = next((r["instId"] for r in chain if Decimal(r["stk"]) == strike and r["optType"] == "C"), None)
                sel["option_fwdPx"] = str(fwd)
                sel["option_atm_strike"] = str(strike)
                if call:
                    sel["option_book_instId"] = call
                    c.get(v, "O15_option_books_ATM_call", b + "/api/v5/market/books", {"instId": call, "sz": "10"})
                    c.get(v, "O16_option_ticker_ATM_call", b + "/api/v5/market/ticker", {"instId": call})
    ser = c.get(v, "O17_events_series", b + "/api/v5/public/event-contract/series")
    sid = "BTC-ABOVE-DAILY"
    if isinstance(ser, dict) and ser.get("data"):
        ids = [s["seriesId"] for s in ser["data"]]
        sid = sid if sid in ids else ids[0]
    sel["events_seriesId"] = sid
    evs = c.get(v, "O18_events_events", b + "/api/v5/public/event-contract/events", {"seriesId": sid, "limit": "5"})
    eid = None
    if isinstance(evs, dict):
        eid = next((e["eventId"] for e in evs.get("data", []) if e.get("state") == "live"), None)
    params = {"seriesId": sid, "limit": "20"}
    if eid:
        params["eventId"] = eid
        sel["events_eventId"] = eid
    c.get(v, "O19_events_markets", b + "/api/v5/public/event-contract/markets", params)
    c.get(v, "O20_events_instruments", b + "/api/v5/public/instruments", {"instType": "EVENTS", "seriesId": sid})
    spr = c.get(v, "O21_sprd_spreads_live", b + "/api/v5/sprd/spreads", {"state": "live"})
    sp = "BTC-USDT_BTC-USDT-SWAP"
    if isinstance(spr, dict) and spr.get("data"):
        ids = [s["sprdId"] for s in spr["data"]]
        sp = sp if sp in ids else ids[0]
    sel["sprd_id"] = sp
    c.get(v, "O22_sprd_books", b + "/api/v5/sprd/books", {"sprdId": sp, "sz": "5"})
    c.get(v, "O23_sprd_ticker", b + "/api/v5/market/sprd-ticker", {"sprdId": sp})
    c.selection["okx"] = sel


def kraken(c: Capturer, now: dt.datetime, target: dt.datetime) -> None:
    v = "kraken"
    f = "https://futures.kraken.com/derivatives/api/v3"
    s = "https://api.kraken.com/0/public"
    sel: dict[str, Any] = {}
    ins = c.get(v, "K01_futures_instruments_all", f + "/instruments")
    ff = None
    code = target.strftime("%y%m%d")
    if isinstance(ins, dict):
        rows = [r for r in ins.get("instruments", []) if str(r.get("symbol", "")).upper().startswith("FF_XBTUSD_")]
        ff = next((r["symbol"] for r in rows if r["symbol"].upper().endswith("_" + code)), None)
        if ff is None and rows:
            later = sorted(r["symbol"] for r in rows if r["symbol"][-6:] >= (now + dt.timedelta(days=3)).strftime("%y%m%d"))
            ff = later[0] if later else None
    mark = None
    if ff:
        code = ff[-6:]
        sel["ff_symbol"] = ff
        t = c.get(v, "K02_futures_ticker_FF", f + "/tickers/" + ff)
        if isinstance(t, dict) and isinstance(t.get("ticker"), dict):
            mark = t["ticker"].get("markPrice")
        c.get(v, "K03_futures_orderbook_FF", f + "/orderbook", {"symbol": ff})
    if mark is None:
        mark = c.selection.get("binance_options", {}).get("index")
        sel["atm_reference_fallback"] = "binance eapi BTCUSDT index"
    c.get(v, "K04_futures_instruments_expired", f + "/instruments", {"expired": "true"})
    opt = c.get(v, "K05_options_instruments", f + "/instruments", {"contractType": "options"})
    if isinstance(opt, dict) and mark is not None:
        chain = [r for r in opt.get("instruments", []) if str(r.get("symbol", "")).upper().startswith(f"OF_XBTUSD_{code}_") and r.get("strikePrice") is not None]
        strikes = sorted({Decimal(str(r["strikePrice"])) for r in chain})
        if strikes:
            strike = nearest(strikes, Decimal(str(mark)))
            atm = sorted(r["symbol"] for r in chain if Decimal(str(r["strikePrice"])) == strike)
            sel.update({"option_expiry_code": code, "ff_markPrice": str(mark), "option_atm_strike": str(strike), "option_atm_symbols": atm})
            for i, sym in enumerate(atm[:2]):
                c.get(v, f"K0{6 + i}_options_ticker_{sym[-1]}", f + "/tickers/" + sym)
            if atm:
                c.get(v, "K08_options_orderbook_ATM", f + "/orderbook", {"symbol": atm[0]})
    c.get(v, "K09_options_rfqs_public", f + "/rfqs")
    pairs = "XBTUSD,ETHUSD,SOLUSD,XBTUSDT,ETHUSDT,USDTUSD"
    c.get(v, "K10_spot_AssetPairs_6", s + "/AssetPairs", {"pair": pairs})
    c.get(v, "K11_spot_AssetPairs_tokenized", s + "/AssetPairs", {"aclass_base": "tokenized_asset"})
    c.get(v, "K12_spot_Depth_XBTUSD", s + "/Depth", {"pair": "XBTUSD", "count": "10"})
    c.get(v, "K13_spot_Ticker_XBTUSD", s + "/Ticker", {"pair": "XBTUSD"})
    c.get(v, "K14_margin_AssetPairs_6_info_margin", s + "/AssetPairs", {"pair": pairs, "info": "margin"})
    c.selection["kraken"] = sel


def main() -> int:
    raw = pathlib.Path(sys.argv[1])
    raw.mkdir(parents=True, exist_ok=False)
    c = Capturer(raw)
    now = dt.datetime.now(dt.UTC)
    target = target_expiry(now)
    c.selection["started_utc"] = utc_now()
    c.selection["target_expiry_utc"] = target.isoformat()
    try:
        for fn in (binance, bybit, okx, kraken):
            try:
                fn(c, now, target)
            except Exception as exc:  # noqa: BLE001 - record and continue with the next venue
                c.selection[f"{fn.__name__}_exception"] = f"{type(exc).__name__}: {exc}"
                print(f"{fn.__name__} EXCEPTION {exc!r}", flush=True)
    finally:
        c.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
