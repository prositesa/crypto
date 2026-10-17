"""LA-MV1 build stage: raw captures -> trimmed golden fixtures + README, no network.

Usage: python -I build.py <raw_root> <fixtures_root>
"""
import collections
import datetime
import json
import re
import sys
from pathlib import Path

SEP = (",", ":")
HDR_KEEP = {
    "content-type", "content-length", "transfer-encoding", "date", "server", "timenow", "traceid", "ret_code",
    "x-cache", "x-amz-cf-pop", "x-cld-src", "cf-ray", "cf-cache-status", "x-routed-to", "b-locale", "x-brokerid",
    "retry-after", "connection", "upgrade", "sec-websocket-extensions", "ok-push-connection-id",
}


def utc_iso(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.UTC).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")


def hdr_subset(pairs):
    out = {}
    for k, v in pairs:
        kl = k.lower()
        if kl == "set-cookie":
            continue
        if kl in HDR_KEEP or "limit" in kl:
            out[k] = (out[k] + " | " + v) if k in out and out[k] != v else v
    return out


def strip_ws(t):
    out, ins, esc = [], False, False
    for ch in t:
        if ins:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                ins = False
        elif ch == '"':
            ins = True
            out.append(ch)
        elif ch not in (" ", chr(9), chr(13), chr(10)):
            out.append(ch)
    return "".join(out)


def compact(o):
    return json.dumps(o, ensure_ascii=False, separators=SEP)


class Raw:
    def __init__(self, path):
        self.rec = json.loads(path.read_text(encoding="utf-8"))
        self.floats = []
        txt = self.rec.get("body_text", "")
        try:
            self.body = json.loads(txt, parse_float=self._pf) if txt else None
        except Exception:
            self.body = None
        if self.body is None:
            self.identical = "not JSON: the body is stored as the raw text"
        elif compact(self.body) == txt:
            self.identical = "byte-identical"
        elif compact(self.body) == strip_ws(txt):
            self.identical = "identical except insignificant JSON whitespace on the wire"
        else:
            self.identical = "DIFFERS"

    def _pf(self, s):
        self.floats.append(s)
        return float(s)


class Builder:
    def __init__(self, raw_dir, out_dir, venue):
        self.raw_dir, self.out, self.venue = raw_dir, out_dir, venue
        self.out.mkdir(parents=True, exist_ok=True)
        self.index = []  # (file, source, proves, trimmed)

    def raw(self, name):
        return Raw(self.raw_dir / f"{name}.json")

    def header(self, r, trimmed, note, **extra):
        rec = r.rec
        h = {
            "source_url": rec["url"],
            "params": rec["params"],
            "captured_utc": utc_iso(rec["t0_ms"]),
            "http_status": rec["status"],
            "response_headers_subset": hdr_subset(rec["headers"]),
            "trimmed": trimmed,
            "note": note,
            "method": "GET",
            "keyless": True,
            "local_send_ms": rec["t0_ms"],
            "local_recv_ms": rec["t1_ms"],
            "rtt_ms": rec["rtt_ms"],
            "original_body_bytes": rec["body_bytes"],
        }
        if not trimmed:
            h["body_vs_wire"] = r.identical
        if r.floats:
            h["json_floats_seen"] = len(r.floats)
        if rec.get("error"):
            h["transport_error"] = rec["error"]
        h.update(extra)
        return h

    def write(self, fname, header, sections, proves, source=None):
        parts = [' "header": ' + json.dumps(header, ensure_ascii=False, indent=1).replace("\n", "\n ")]
        for key, val, mode in sections:
            if mode == "lines" and isinstance(val, list):
                inner = ",\n".join("  " + compact(v) for v in val)
                parts.append(f' "{key}": [\n{inner}\n ]' if val else f' "{key}": []')
            else:
                parts.append(f' "{key}": ' + compact(val))
        text = "{\n" + ",\n".join(parts) + "\n}\n"
        json.loads(text)  # must stay valid JSON
        (self.out / fname).write_text(text, encoding="utf-8", newline="\n")
        self.index.append((fname, source or header.get("source_url", ""), proves, header.get("trimmed")))

    # intact REST body
    def intact(self, name, fname, note, proves=None):
        r = self.raw(name)
        body = r.body if r.body is not None else r.rec["body_text"]
        h = self.header(r, False, note)
        sections = [("body", body, "compact")]
        if r.floats:
            sections.append(("body_text", r.rec["body_text"], "compact"))
        self.write(fname, h, sections, proves or note)
        return r


def pick(rows, key, reasons, pred, why, limit=1):
    n = 0
    for x in rows:
        if pred(x):
            reasons.setdefault(x[key], []).append(why)
            n += 1
            if n >= limit:
                return


# ====================================================================== WS helpers
def ws_header(rec, trimmed, note, params, **extra):
    h = {
        "source_url": rec["url"],
        "params": params,
        "captured_utc": utc_iso(rec["connect_ms"]),
        "http_status": rec["status"],
        "response_headers_subset": hdr_subset(rec["headers"]),
        "trimmed": trimmed,
        "note": note,
        "keyless": True,
        "window_s": rec["window_s"],
        "connect_local_ms": rec["connect_ms"],
        "end_local_ms": rec.get("end_ms"),
        "close": rec.get("close"),
        "frame_time_field": "t = local PC receive (or send) clock in ms; the PC clock ran about 1.0-1.1 s AHEAD of the venue clocks during this capture (see time.json)",
    }
    if rec.get("error"):
        h["transport_error"] = rec["error"]
    h.update(extra)
    return h


def ws_frames(rec):
    out = []
    for f in rec["frames"]:
        raw = f["raw"]
        try:
            m = json.loads(raw)
            ident = compact(m) == raw
        except Exception:
            m, ident = raw, True
        out.append({"t": f["t"], "dir": f["dir"], "msg": m, "identical": ident, "len": len(raw)})
    return out


def fr_out(f):
    d = {"t": f["t"], "msg": f["msg"]}
    if f["dir"] == "out":
        d = {"t": f["t"], "dir": "out", "msg": f["msg"]}
    return d


# ====================================================================== Bybit
def build_bybit(raw_dir, out):
    b = Builder(raw_dir, out, "bybit")
    ch = json.loads((raw_dir / "_choices.json").read_text(encoding="utf-8"))
    thin, other = ch["thin"], ch["funding_other"]

    r = b.raw("time")
    srv = int(r.body["time"])
    off = srv - (r.rec["t0_ms"] + r.rec["t1_ms"]) / 2
    b.write("time.json", b.header(r, False, "GET /v5/market/time: timeSecond/timeNano strings plus top-level time (int ms); the Timenow header carries the server ms too.",
                                  server_minus_local_mid_ms=round(off, 1)),
            [("body", r.body, "compact")],
            f"server clock shape (timeSecond, timeNano, time); PC clock was {round(-off)} ms AHEAD of Bybit (server minus local midpoint {round(off, 1)} ms)")
    r = b.raw("time_bytick")
    srv2 = int(r.body["time"])
    off2 = srv2 - (r.rec["t0_ms"] + r.rec["t1_ms"]) / 2
    b.write("time_bytick.json", b.header(r, False, "The alternative origin api.bytick.com answers the same /v5/market/time shape (MV7 settings.py alternative).",
                                         server_minus_local_mid_ms=round(off2, 1)),
            [("body", r.body, "compact")], "api.bytick.com (alternative origin) answers keyless, same shape")
    b.intact("system_status", "system_status.json",
             "GET /v5/system/status keyless: retCode 0, result.list EMPTY (no maintenance announced at capture time); retMsg is the empty string here, not 'OK'.")
    b.intact("instruments_linear_page1", "instruments_linear_page1_limit3.json",
             "GET instruments-info category=linear limit=3: first page, 3 full records (0GUSDT order = alphabetical), result.nextPageCursor non-empty -> cursor pagination.")
    b.intact("instruments_linear_page2", "instruments_linear_page2_cursor.json",
             "Second page fetched with the cursor of page 1 (limit=3): the next 3 symbols; nextPageCursor again non-empty. The cursor as returned already holds percent-escapes (first%3D...%26last%3D...); urllib.urlencode escaped it once more (%253D, see source_url) and Bybit accepted that. Sending it unescaped was not tried.")

    # ---- all linear (default status filter = Trading only)
    r = b.raw("instruments_linear_all")
    rows = r.body["result"]["list"]
    cols = ["symbol", "contractType", "status", "baseCoin", "quoteCoin", "settleCoin", "symbolType", "tags",
            "isPreListing", "fundingInterval", "launchTime"]
    proj = [[x.get(c) for c in cols] for x in rows]
    cnt = collections.Counter((x["contractType"], x["status"], x["quoteCoin"]) for x in rows)
    admit = [x for x in rows if x["contractType"] == "LinearPerpetual" and x["quoteCoin"] == "USDT"
             and x["status"] == "Trading" and not x["isPreListing"]]
    summary = {
        "rows": len(rows),
        "nextPageCursor": r.body["result"]["nextPageCursor"],
        "by_contractType_status_quoteCoin": {"|".join(k): v for k, v in sorted(cnt.items())},
        "admission_LinearPerpetual_USDT_Trading_not_prelisting": len(admit),
        "admitted_by_symbolType": dict(collections.Counter(x["symbolType"] for x in admit)),
        "admitted_with_ST_tag": sum(1 for x in admit if "ST" in (x.get("tags") or [])),
        "fundingInterval_minutes": {str(k): v for k, v in sorted(collections.Counter(x["fundingInterval"] for x in rows).items())},
        "symbolType": dict(collections.Counter(x["symbolType"] for x in rows)),
        "tags": {compact(k): v for k, v in collections.Counter(tuple(x["tags"]) for x in rows).items()},
        "non_ascii_symbol": [x["symbol"] for x in rows if not x["symbol"].isascii()],
        "non_ascii_displayName": {x["symbol"]: x["displayName"] for x in rows if not x["displayName"].isascii()},
        "isPreListing_true": sum(1 for x in rows if x["isPreListing"]),
        "marketRegion": dict(collections.Counter(x["marketRegion"] for x in rows)),
    }
    top = {k: v for k, v in r.body.items() if k != "result"}
    b.write("instruments_linear_all_rules.json",
            b.header(r, True, "PROJECTION of the full one-page answer (limit=1000, 906 rows, ~850 KB raw): one row per instrument, only the columns the MV7 admission and MV2 family rules read; values unedited, other keys dropped. The default status filter returns Trading only (PreLaunch and Closed need status=...).",
                     rows_total=len(rows), rows_kept=len(rows)),
            [("columns", cols, "compact"), ("rows", proj, "lines"), ("summary", summary, "compact"), ("envelope", top, "compact")],
            f"the MV7 admission count on the full capture: {len(admit)} LinearPerpetual+USDT+Trading rows of {len(rows)}; symbolType, ST tags, fundingInterval minutes (60/240/480/0)")

    reasons = {}
    S = "symbol"
    pick(rows, S, reasons, lambda x: x[S] == "BTCUSDT", "reference perpetual")
    pick(rows, S, reasons, lambda x: x[S] == "ETHUSDT", "reference perpetual")
    pick(rows, S, reasons, lambda x: x["quoteCoin"] == "USDC" and x["contractType"] == "LinearPerpetual" and x[S].startswith("BTC"), "USDC perpetual (excluded)")
    pick(rows, S, reasons, lambda x: x["contractType"] == "LinearFutures", "LinearFutures (excluded), nearest expiry first")
    pick(rows, S, reasons, lambda x: re.match(r"^1000[A-Z]", x[S]) is not None and x["quoteCoin"] == "USDT", "1000 prefix multiplier")
    pick(rows, S, reasons, lambda x: re.match(r"^10000[A-Z]", x[S]) is not None and x["quoteCoin"] == "USDT", "10000 prefix multiplier")
    pick(rows, S, reasons, lambda x: re.match(r"^1000000[A-Z]", x[S]) is not None and x["quoteCoin"] == "USDT", "1000000 prefix multiplier")
    pick(rows, S, reasons, lambda x: re.match(r"^[A-Z]+1000USDT$", x[S]) is not None, "1000 SUFFIX multiplier")
    for st in ("stock", "ETF", "commodity", "forex", "innovation"):
        pick(rows, S, reasons, lambda x, st=st: x["symbolType"] == st, f"symbolType={st}")
    pick(rows, S, reasons, lambda x: "ST" in (x.get("tags") or []), "tags=[ST]")
    pick(rows, S, reasons, lambda x: x["fundingInterval"] == 60, "fundingInterval=60", limit=2)
    pick(rows, S, reasons, lambda x: x["fundingInterval"] == 240 and x["symbolType"] == "", "fundingInterval=240")
    pick(rows, S, reasons, lambda x: not x["displayName"].isascii(), "non-ASCII displayName (CJK)", limit=5)
    for reg in sorted({x["marketRegion"] for x in rows if x["marketRegion"]}):
        pick(rows, S, reasons, lambda x, reg=reg: x["marketRegion"] == reg, f"marketRegion={reg}")
    pick(rows, S, reasons, lambda x: x["copyTrading"] == "none", "copyTrading=none")
    newest = max(rows, key=lambda x: int(x["launchTime"]))
    reasons.setdefault(newest[S], []).append("newest launchTime")
    pick(rows, S, reasons, lambda x: x[S] == thin, "thinnest crypto USDT perpetual by turnover24h (used for orderbook/risk-limit)")
    sel = [x for x in rows if x[S] in reasons]
    body = json.loads(json.dumps(r.body))
    body["result"]["list"] = sel
    b.write("instruments_linear_all_selected.json",
            b.header(r, True, "SUBSET of the same one-page answer: full unedited records for the rows named in selection_reasons; the envelope keys are the real ones.",
                     rows_total=len(rows), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact")],
            "full instrument records for every edge the parser meets: USDC perp, futures, multipliers (prefix and suffix), each symbolType, ST tag, 60-min funding, CJK displayName, each marketRegion")

    b.intact("instruments_linear_status_prelaunch", "instruments_linear_prelaunch.json",
             "status=PreLaunch: the 6 pre-market contracts (isPreListing true, preListingInfo with phases and auction fees). They are ABSENT from the default instruments answer but PRESENT in tickers (curPreListingPhase ContinuousTrading). ANTHROPICUSDT has symbolType stock.")
    b.intact("instruments_linear_status_delivering", "instruments_linear_delivering.json",
             "status=Delivering: empty list at capture time; result.category is the EMPTY string on an empty answer.")

    # ---- delisted (status=Closed), two pages
    r = b.raw("instruments_linear_status_closed")
    r2 = b.raw("instruments_linear_status_closed_p2")
    rows_c = r.body["result"]["list"]
    rows_all = rows_c + r2.body["result"]["list"]
    reasons = {}
    pick(rows_c, S, reasons, lambda x: x["status"] == "PendingOpen", "status=PendingOpen returned by the status=Closed filter", limit=5)
    pick(rows_c, S, reasons, lambda x: x["contractType"] == "LinearPerpetual" and x["quoteCoin"] == "USDT" and x["status"] == "Closed", "delisted USDT perpetual (first)")
    pick(rows_c, S, reasons, lambda x: x["contractType"] == "LinearPerpetual" and x["quoteCoin"] == "USDC" and x["status"] == "Closed", "delisted USDC perpetual")
    pick(rows_c, S, reasons, lambda x: x["contractType"] == "LinearFutures" and x["quoteCoin"] == "USDC" and x["status"] == "Closed", "expired USDC futures")
    pick(rows_c, S, reasons, lambda x: x["contractType"] == "LinearFutures" and x["quoteCoin"] == "USDT" and x["status"] == "Closed", "expired USDT futures")
    pick(rows_c, S, reasons, lambda x: x["symbolType"] == "innovation" and x["status"] == "Closed", "delisted innovation-zone perpetual")
    recent = max((x for x in rows_c if x["contractType"] == "LinearPerpetual" and x["status"] == "Closed"), key=lambda x: int(x["deliveryTime"]))
    reasons.setdefault(recent[S], []).append("most recently delisted perpetual (max deliveryTime)")
    sel = [x for x in rows_c if x[S] in reasons]
    body = json.loads(json.dumps(r.body))
    body["result"]["list"] = sel
    csum = {
        "page1_rows": len(rows_c), "page2_rows": len(r2.body["result"]["list"]), "total_rows": len(rows_all),
        "by_contractType_status_quoteCoin": {"|".join(k): v for k, v in sorted(collections.Counter((x["contractType"], x["status"], x["quoteCoin"]) for x in rows_all).items())},
        "overlap_with_trading_list": len({x[S] for x in rows_all} & {x[S] for x in rows}),
        "deliveryTime_nonzero": sum(1 for x in rows_all if x["deliveryTime"] != "0"),
        "symbolType": dict(collections.Counter(x["symbolType"] for x in rows_all)),
    }
    b.write("instruments_linear_closed_page1_selected.json",
            b.header(r, True, "status=Closed (DELISTED and expired) page 1 of 2 (limit=1000, ~937 KB raw): SUBSET of full unedited records. The filter also returns 5 rows with status PendingOpen. A delisted perpetual keeps its symbol and carries deliveryTime = the delisting time.",
                     rows_total=len(rows_c), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact"), ("summary_both_pages", csum, "compact")],
            f"delisted instruments exist and are queryable: {len(rows_all)} rows over 2 pages; statuses Closed and PendingOpen; deliveryTime set on delisted perpetuals")
    b.intact("instruments_linear_status_closed_p2", "instruments_linear_closed_page2_cursor.json",
             "status=Closed page 2 (cursor from page 1, escaped once more by urlencode as in instruments_linear_page2_cursor.json): the last 19 rows, nextPageCursor EMPTY -> end of list. Real multi-page cursor walk, intact. Fetched about 3.5 minutes after page 1 (a follow-up request).")

    # ---- tickers
    r = b.raw("tickers_linear_all")
    T = r.body["result"]["list"]
    inst_syms = {x[S] for x in rows}
    reasons = {}
    for s in ("BTCUSDT", "ETHUSDT"):
        pick(T, S, reasons, lambda x, s=s: x[S] == s, "reference perpetual")
    pick(T, S, reasons, lambda x: x[S] not in inst_syms, "pre-market row (not in the default instruments answer)", limit=2)
    pick(T, S, reasons, lambda x: x[S].endswith("PERP") and x[S].startswith("BTC"), "USDC perpetual")
    pick(T, S, reasons, lambda x: "-" in x[S] and x[S].startswith("BTCUSDT"), "USDT futures: fundingRate and fundingIntervalHour EMPTY, basis fields set")
    for v in sorted({x["fundingIntervalHour"] for x in T}):
        pick(T, S, reasons, lambda x, v=v: x["fundingIntervalHour"] == v, f"fundingIntervalHour={v!r}")
    for ph in sorted({x["curPreListingPhase"] for x in T}):
        pick(T, S, reasons, lambda x, ph=ph: x["curPreListingPhase"] == ph, f"curPreListingPhase={ph!r}")
    stocks = {x[S] for x in rows if x["symbolType"] == "stock"}
    pick(T, S, reasons, lambda x: x[S] in stocks, "stock perpetual")
    pick(T, S, reasons, lambda x: x[S] == thin, "thinnest crypto USDT perpetual")
    valid = [x for x in T if x["turnover24h"]]
    top = max(valid, key=lambda x: float(x["turnover24h"]))
    reasons.setdefault(top[S], []).append("largest turnover24h")
    sel = [x for x in T if x[S] in reasons]
    body = json.loads(json.dumps(r.body))
    body["result"]["list"] = sel
    tsum = {
        "rows": len(T),
        "keys_per_row": dict(collections.Counter(len(x) for x in T)),
        "empty_string_counts_by_field": dict(collections.Counter(k for x in T for k, v in x.items() if v == "")),
        "fundingIntervalHour": dict(collections.Counter(x["fundingIntervalHour"] for x in T)),
        "curPreListingPhase": dict(collections.Counter(x["curPreListingPhase"] for x in T)),
        "symbols_not_in_default_instruments": sorted(x[S] for x in T if x[S] not in inst_syms),
        "instruments_not_in_tickers": sorted(inst_syms - {x[S] for x in T}),
    }
    b.write("tickers_linear_all_selected.json",
            b.header(r, True, "GET tickers category=linear (all symbols in ONE call, ~678 KB raw): SUBSET of full unedited rows plus a summary over all rows. Every row has the same 32 keys; absent values are EMPTY STRINGS, never null.",
                     rows_total=len(T), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact"), ("summary", tsum, "compact")],
            f"bulk tickers shape ({len(T)} rows = 906 Trading + 6 pre-market), empty-string conventions, fundingIntervalHour as a string of hours")
    b.intact("tickers_linear_btcusdt", "tickers_linear_btcusdt.json", "GET tickers category=linear symbol=BTCUSDT: one row, same 32 keys as the bulk answer.")
    b.intact("orderbook_btcusdt_l50", "orderbook_btcusdt_l50.json", "GET orderbook limit=50: result {s, b, a, ts, u, seq, cts}; levels [price, size] strings; u is the book update id that the WS deltas continue.")
    b.intact("orderbook_thin_l50", f"orderbook_{thin.lower()}_l50.json", f"GET orderbook limit=50 for the thinnest crypto USDT perpetual ({thin}, turnover24h {ch['thin_turnover24h']}).")
    b.intact("recent_trade_btcusdt_l20", "recent_trade_btcusdt_l20.json", "GET recent-trade limit=20: rows {execId, symbol, price, size, side, time, isBlockTrade, isRPITrade, seq}; booleans are JSON booleans, seq a string; newest first.")
    b.intact("kline_btcusdt_1m_l10", "kline_btcusdt_1m_l10.json", "GET kline interval=1 limit=10: rows [start, open, high, low, close, volume, turnover] as strings, NEWEST FIRST; row 0 is the forming minute.")
    b.intact("kline_btcusdt_d_l3", "kline_btcusdt_d_l3.json", "GET kline interval=D limit=3: daily rows start at 00:00 UTC, newest first.")
    b.intact("mark_price_kline_btcusdt_1m_l5", "mark_price_kline_btcusdt_1m_l5.json", "GET mark-price-kline interval=1 limit=5: rows [start, open, high, low, close] only (no volume).")
    b.intact("index_price_kline_btcusdt_1m_l5", "index_price_kline_btcusdt_1m_l5.json", "GET index-price-kline interval=1 limit=5: same 5-column shape as mark-price-kline.")
    b.intact("funding_history_btcusdt_l10", "funding_history_btcusdt_l10.json", "GET funding/history limit=10: fundingRate and fundingRateTimestamp, newest first, 8-hour spacing for BTCUSDT.")
    b.intact("funding_history_other_l10", f"funding_history_{other.lower()}_l10.json", f"GET funding/history limit=10 for {other} (fundingInterval 60 in instruments-info): rows spaced 1 hour apart -> the interval is per symbol (mutation M7-2).")
    b.intact("open_interest_btcusdt_5min_l5", "open_interest_btcusdt_5min_l5.json", "GET open-interest intervalTime=5min limit=5: rows {openInterest, singleOpenInterest, timestamp}, newest first, 5 min apart; nextPageCursor non-empty (lastid/lasttime).")
    b.intact("risk_limit_btcusdt", "risk_limit_btcusdt.json", "GET risk-limit symbol=BTCUSDT: 35 tiers {id, symbol, riskLimitValue, maintenanceMargin, initialMargin, isLowestRisk (a NUMBER 1/0), maxLeverage, mmDeduction}; mmDeduction is the EMPTY STRING on tier 1 and a decimal string after; nextPageCursor empty.")
    b.intact("risk_limit_thin", f"risk_limit_{thin.lower()}.json", f"GET risk-limit symbol={thin}: a small-cap table of 30 tiers, same shape (tier 1 mmDeduction empty).")
    b.intact("error_tickers_unknown_symbol", "error_tickers_unknown_symbol.json", "Unknown symbol: HTTP 200 with retCode 10001 'params error: symbol invalid', result {} (an object, not a list).")
    b.intact("error_instruments_bad_category", "error_instruments_bad_category.json", "category=bogus: HTTP 200, retCode 10001 'Illegal category', result keeps its list shape (empty).")
    b.intact("error_kline_bad_interval", "kline_btcusdt_interval7_empty.json", "interval=7 (not a valid interval) is NOT an error: HTTP 200, retCode 0, EMPTY list. A parser must not read an empty list as 'no trading'.")
    r = b.raw("error_unknown_path")
    b.write("error_unknown_path_404.json", b.header(r, False, "GET /v5/market/nosuchpath: HTTP 404 from CloudFront ('X-Cache: Error from cloudfront') with an EMPTY body (Content-Length 0) - not JSON."),
            [("body", r.rec["body_text"], "compact")], "an unknown path answers HTTP 404 with an empty body")
    b.intact("announcements_delistings_l5", "announcements_delistings_l5.json", "GET /v5/announcements/index locale=en-US type=delistings limit=5 (MV13): title, description, type{title,key}, tags, url, dateTimestamp, startDateTimestamp, endDateTimestamp, publishTime; total count.")

    # ---- WS
    wsrec = json.loads((raw_dir / "ws_public_linear.json").read_text(encoding="utf-8"))
    F = ws_frames(wsrec)
    nonident = sum(1 for f in F if not f["identical"])
    sends = [f for f in F if f["dir"] == "out"]
    ctrl = [f for f in F if f["dir"] == "in" and isinstance(f["msg"], dict) and "op" in f["msg"]]
    topic_frames = collections.defaultdict(list)
    for f in F:
        if f["dir"] == "in" and isinstance(f["msg"], dict) and "topic" in f["msg"]:
            topic_frames[f["msg"]["topic"]].append(f)
    counts = {t: len(v) for t, v in sorted(topic_frames.items())}
    b.write("ws_control.json",
            ws_header(wsrec, False, "Every frame we SENT and every control frame the server sent (subscribe acks, the failed subscribe, pongs, unsubscribe ack), in order. Data frames are in the ws_*.json topic files.",
                      [s["msg"] for s in sends], frames_in_total=sum(1 for f in F if f["dir"] == "in"),
                      data_frames_by_topic=counts, frames_not_byte_identical_after_reserialise=nonident),
            [("frames", [fr_out(f) for f in sorted(sends + ctrl, key=lambda f: f["t"])], "lines")],
            "subscribe ack {success, ret_msg, conn_id, req_id, op}; bad topic -> success false 'error:handler not found,topic:...'; app ping -> ret_msg 'pong'; unsubscribe ack",
            source=wsrec["url"])

    def sub_msg(arg):
        return next((s["msg"] for s in sends if isinstance(s["msg"], dict) and arg in s["msg"].get("args", [])), None)

    # orderbook.50
    ob = topic_frames["orderbook.50.BTCUSDT"]
    us = [f["msg"]["data"]["u"] for f in ob]
    seqs = [f["msg"]["data"]["seq"] for f in ob]
    first_snap = next(i for i, f in enumerate(ob) if f["msg"]["type"] == "snapshot")
    keep = ob[first_snap:first_snap + 41]
    st = {"frames": len(ob), "snapshots": sum(1 for f in ob if f["msg"]["type"] == "snapshot"),
          "deltas": sum(1 for f in ob if f["msg"]["type"] == "delta"),
          "u_step_counts": {str(k): v for k, v in collections.Counter(b2 - a for a, b2 in zip(us, us[1:])).items()},
          "seq_non_increasing": sum(1 for a, b2 in zip(seqs, seqs[1:]) if b2 <= a),
          "first_u": us[0], "last_u": us[-1], "snapshot_levels": [len(ob[first_snap]["msg"]["data"]["b"]), len(ob[first_snap]["msg"]["data"]["a"])],
          "deltas_with_zero_size_level": sum(1 for f in ob if f["msg"]["type"] == "delta" and any(l[1] == "0" for l in f["msg"]["data"]["b"] + f["msg"]["data"]["a"]))}
    b.write("ws_orderbook50_btcusdt.json",
            ws_header(wsrec, True, f"orderbook.50.BTCUSDT: the snapshot plus the FIRST 40 CONTIGUOUS deltas (of {st['deltas']} received in the window). Over the whole window u rose by exactly 1 on every frame (u_step_counts) and seq strictly increased: evidence for U-11 (Bybit book update id increments by 1), one 58 s sample only. A size of '0' deletes the level.",
                      sub_msg("orderbook.50.BTCUSDT"), stats=st, frames_kept=len(keep)),
            [("frames", [fr_out(f) for f in keep], "lines")],
            f"MV6 Bybit replay: snapshot then deltas, u +1 per frame on {st['deltas']} deltas (U-11 evidence), seq increasing, cts present", source=wsrec["url"])
    ob1 = topic_frames["orderbook.1.BTCUSDT"]
    u1 = [f["msg"]["data"]["u"] for f in ob1]
    st1 = {"frames": len(ob1), "types": dict(collections.Counter(f["msg"]["type"] for f in ob1)),
           "u_step_counts": {str(k): v for k, v in collections.Counter(b2 - a for a, b2 in zip(u1, u1[1:])).items()}}
    b.write("ws_orderbook1_btcusdt.json",
            ws_header(wsrec, True, "orderbook.1.BTCUSDT: first 12 frames. Level-1 frames are ALL type 'snapshot' (no deltas), u still +1 per frame.",
                      sub_msg("orderbook.1.BTCUSDT"), stats=st1, frames_kept=12),
            [("frames", [fr_out(f) for f in ob1[:12]], "lines")], "level-1 book frames are snapshots only; u +1 per frame", source=wsrec["url"])
    tk = topic_frames["tickers.BTCUSDT"]
    deltas = [f for f in tk if f["msg"]["type"] == "delta"]
    ks = collections.Counter(tuple(sorted(f["msg"]["data"].keys())) for f in deltas)
    fieldc = collections.Counter(k for f in deltas for k in f["msg"]["data"].keys())
    snap_keys = set(next(f for f in tk if f["msg"]["type"] == "snapshot")["msg"]["data"].keys())
    stt = {"frames": len(tk), "snapshots": len(tk) - len(deltas), "deltas": len(deltas), "distinct_delta_keysets": len(ks),
           "most_common_keysets": [[list(k), v] for k, v in ks.most_common(5)],
           "field_presence_in_deltas": dict(fieldc), "snapshot_fields_never_in_a_delta": sorted(snap_keys - set(fieldc))}
    b.write("ws_tickers_btcusdt.json",
            ws_header(wsrec, True, "tickers.BTCUSDT: the snapshot plus the first 30 deltas. A delta carries ONLY changed fields (an omitted field means unchanged, mutation M7-3); 'cs' and 'ts' are top-level.",
                      sub_msg("tickers.BTCUSDT"), stats=stt, frames_kept=31),
            [("frames", [fr_out(f) for f in tk[:31]], "lines")], "ticker snapshot then partial deltas (field omission = unchanged)", source=wsrec["url"])
    pt = topic_frames["publicTrade.BTCUSDT"]
    stp = {"frames": len(pt), "trades": sum(len(f["msg"]["data"]) for f in pt),
           "trade_keys": sorted({k for f in pt for d in f["msg"]["data"] for k in d})}
    b.write("ws_public_trade_btcusdt.json",
            ws_header(wsrec, True, "publicTrade.BTCUSDT: first 12 frames; every frame is type 'snapshot' with a list of trades {T, s, S, v, p, L, i, BT, RPI, seq}.",
                      sub_msg("publicTrade.BTCUSDT"), stats=stp, frames_kept=12),
            [("frames", [fr_out(f) for f in pt[:12]], "lines")], "public trade frames, batched lists", source=wsrec["url"])
    lq = [f for t, v in topic_frames.items() if t.startswith("allLiquidation") for f in v]
    lq.sort(key=lambda f: f["t"])
    b.write("ws_all_liquidation.json",
            ws_header(wsrec, False, f"allLiquidation.{{BTC,ETH,SOL,XRP,DOGE}}USDT subscribed; in the 58 s window only {len(lq)} frames arrived (all ETHUSDT). Shape {{T, s, S, v, p}} in a 'snapshot' frame. All frames kept.",
                      sub_msg("allLiquidation.BTCUSDT"), stats={"frames": len(lq), "by_topic": {t: len(v) for t, v in topic_frames.items() if t.startswith("allLiquidation")}}, frames_kept=len(lq)),
            [("frames", [fr_out(f) for f in lq], "lines")], "public liquidation frame shape (allLiquidation.{symbol})", source=wsrec["url"])
    kl = topic_frames["kline.1.BTCUSDT"]
    keep_idx = set(range(3))
    for i, f in enumerate(kl):
        if any(c["confirm"] for c in f["msg"]["data"]):
            keep_idx |= {i, i + 1}
    keep = [kl[i] for i in sorted(keep_idx) if i < len(kl)]
    stk = {"frames": len(kl), "confirm_true_frames": sum(1 for f in kl if any(c["confirm"] for c in f["msg"]["data"])),
           "candles_per_frame": dict(collections.Counter(len(f["msg"]["data"]) for f in kl))}
    b.write("ws_kline_1_btcusdt.json",
            ws_header(wsrec, True, "kline.1.BTCUSDT: the first 3 frames, the frame that CLOSES a minute (confirm true; it also carries the new minute's first candle in the same list) and the frame after it. Unsubscribed at +50 s.",
                      sub_msg("kline.1.BTCUSDT"), stats=stk, frames_kept=len(keep)),
            [("frames", [fr_out(f) for f in keep], "lines")], "kline frames; confirm flips true at minute close", source=wsrec["url"])
    return b


# ====================================================================== OKX
def build_okx(raw_dir, out):
    b = Builder(raw_dir, out, "okx")
    ch = json.loads((raw_dir / "_choices.json").read_text(encoding="utf-8"))
    thin, other = ch["thin"], ch["funding_other"]
    tslug = thin.split("-")[0].lower()
    oslug = other.split("-")[0].lower()

    for name, fname, note in (("time", "time.json", "GET /api/v5/public/time on openapi.okx.com: data[0].ts string ms."),
                              ("time_www", "time_www.json", "The same on the older origin www.okx.com: still answers (MV8 uses openapi.okx.com).")):
        r = b.raw(name)
        srv = int(r.body["data"][0]["ts"])
        off = srv - (r.rec["t0_ms"] + r.rec["t1_ms"]) / 2
        b.write(fname, b.header(r, False, note, server_minus_local_mid_ms=round(off, 1)), [("body", r.body, "compact")],
                f"{note} PC clock {round(-off)} ms AHEAD of OKX")
    b.intact("system_status", "system_status.json", "GET /api/v5/system/status keyless: code '0', data EMPTY (no maintenance scheduled).")

    r = b.raw("instruments_swap_all")
    I = r.body["data"]
    cols = ["instId", "settleCcy", "ctType", "state", "ruleType", "instCategory", "ctVal", "ctMult", "ctValCcy",
            "lotSz", "minSz", "listTime", "upcChg"]
    proj = [[x.get(c) for c in cols] for x in I]
    admit = [x for x in I if x["settleCcy"] == "USDT" and x["ctType"] == "linear" and x["state"] == "live" and x["ruleType"] == "normal"]
    summary = {
        "rows": len(I),
        "by_settleCcy_ctType_state_ruleType": {"|".join(k): v for k, v in sorted(collections.Counter((x["settleCcy"], x["ctType"], x["state"], x["ruleType"]) for x in I).items())},
        "admission_USDT_linear_live_normal": len(admit),
        "admitted_by_instCategory": dict(collections.Counter(x["instCategory"] for x in admit)),
        "instCategory": dict(collections.Counter(x["instCategory"] for x in I)),
        "state": dict(collections.Counter(x["state"] for x in I)),
        "ruleType": dict(collections.Counter(x["ruleType"] for x in I)),
        "ctMult": dict(collections.Counter(x["ctMult"] for x in I)),
        "ctVal": dict(collections.Counter(x["ctVal"] for x in I)),
        "upcChg_nonempty": {x["instId"]: x["upcChg"] for x in I if x["upcChg"]},
        "openType": dict(collections.Counter(x["openType"] for x in I)),
        "instIdCode_null": [x["instId"] for x in I if x.get("instIdCode") is None],
        "non_ascii_instId": [x["instId"] for x in I if not x["instId"].isascii()],
        "delisted_state_values_seen": sorted({x["state"] for x in I} - {"live"}),
    }
    top = {k: v for k, v in r.body.items() if k != "data"}
    b.write("instruments_swap_all_rules.json",
            b.header(r, True, "PROJECTION of the full answer (instType=SWAP, no pagination, ~543 KB raw, 505 rows): one row per instrument with the columns MV8 admission, family and contract_value read; values unedited, other keys dropped. OKX lists no delisted SWAP: the only non-live state seen is 'preopen'.",
                     rows_total=len(I), rows_kept=len(I)),
            [("columns", cols, "compact"), ("rows", proj, "lines"), ("summary", summary, "compact"), ("envelope", top, "compact")],
            f"the MV8 admission count: {len(admit)} USDT+linear+live+normal rows of {len(I)}; instCategory 1/3/4, ctVal x ctMult, upcChg")

    reasons = {}
    K = "instId"
    for s in ("BTC-USDT-SWAP", "ETH-USDT-SWAP"):
        pick(I, K, reasons, lambda x, s=s: x[K] == s, "reference swap")
    pick(I, K, reasons, lambda x: x[K] == "BTC-USD-SWAP", "inverse (coin-margined) swap, excluded")
    pick(I, K, reasons, lambda x: x["ruleType"] == "pre_market", "ruleType=pre_market (mutation M8-2)", limit=2)
    pick(I, K, reasons, lambda x: x["state"] != "live", "state=preopen: most fields EMPTY strings, instIdCode null")
    for cat in sorted({x["instCategory"] for x in I if x["instCategory"] not in ("", "1")}):
        pick(I, K, reasons, lambda x, cat=cat: x["instCategory"] == cat and x["ruleType"] == "normal", f"instCategory={cat}")
    pick(I, K, reasons, lambda x: x[K] == other, "2-hour funding interval")
    for p in sorted({c["param"] for x in I for c in x["upcChg"]}):
        pick(I, K, reasons, lambda x, p=p: any(c["param"] == p for c in x["upcChg"]), f"upcChg param={p}")
    lin = [x for x in I if x["ctType"] == "linear" and x["ctVal"]]
    lo = min(lin, key=lambda x: float(x["ctVal"]))
    hi = max(lin, key=lambda x: float(x["ctVal"]))
    reasons.setdefault(lo[K], []).append("smallest ctVal")
    reasons.setdefault(hi[K], []).append("largest ctVal")
    for ot in sorted({x["openType"] for x in I if x["openType"] not in ("", "fix_price")}):
        pick(I, K, reasons, lambda x, ot=ot: x["openType"] == ot, f"openType={ot}")
    pick(I, K, reasons, lambda x: x[K] == thin, "thinnest crypto USDT swap by 24h USD volume (books/tiers)")
    newest = max((x for x in I if x["state"] == "live"), key=lambda x: int(x["listTime"]))
    reasons.setdefault(newest[K], []).append("newest live listTime")
    sel = [x for x in I if x[K] in reasons]
    body = json.loads(json.dumps(r.body))
    body["data"] = sel
    b.write("instruments_swap_all_selected.json",
            b.header(r, True, "SUBSET of the same answer: full unedited records for the rows named in selection_reasons.", rows_total=len(I), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact")],
            "full SWAP records for each edge: inverse, pre_market, preopen, stock/commodity categories, upcChg, ctVal extremes, openType")
    b.intact("instruments_swap_btc", "instruments_swap_btc.json", "GET instruments instType=SWAP instId=BTC-USDT-SWAP: one record; instIdCode is a JSON NUMBER, every other value a string (or list/bool).")

    r = b.raw("funding_rate_any")
    Fr = r.body["data"]
    inst_ids = {x[K] for x in I}

    def ivh(x):
        return (int(x["nextFundingTime"]) - int(x["fundingTime"])) // 3600000

    reasons = {}
    pick(Fr, K, reasons, lambda x: x[K] == "BTC-USDT-SWAP", "reference")
    pick(Fr, K, reasons, lambda x: x[K] == "BTC-USD-SWAP", "inverse")
    for h in sorted({ivh(x) for x in Fr}):
        pick(Fr, K, reasons, lambda x, h=h: ivh(x) == h and x[K].endswith("-USDT-SWAP"), f"interval {h} h (nextFundingTime - fundingTime)")
    pick(Fr, K, reasons, lambda x: x["instType"] == "FUTURES", "instType=FUTURES row (USD_UM_XPERP) in the instId=ANY answer", limit=2)
    sel = [x for x in Fr if x[K] in reasons]
    body = json.loads(json.dumps(r.body))
    body["data"] = sel
    fsum = {"rows": len(Fr), "instType": dict(collections.Counter(x["instType"] for x in Fr)),
            "interval_hours_by_instType": {f"{t}|{h}": v for (t, h), v in sorted(collections.Counter((x["instType"], ivh(x)) for x in Fr).items())},
            "method": dict(collections.Counter(x["method"] for x in Fr)), "formulaType": dict(collections.Counter(x["formulaType"] for x in Fr)),
            "settState": dict(collections.Counter(x["settState"] for x in Fr)),
            "nextFundingRate_nonempty": sum(1 for x in Fr if x["nextFundingRate"]),
            "rows_not_in_swap_instruments": sum(1 for x in Fr if x[K] not in inst_ids),
            "swap_instruments_without_funding_row": sorted(inst_ids - {x[K] for x in Fr})}
    b.write("funding_rate_any_selected.json",
            b.header(r, True, "GET funding-rate instId=ANY (~367 KB raw): SUBSET of full unedited rows plus a summary over all rows. The answer mixes 504 SWAP rows with 243 FUTURES rows (USD_UM_XPERP); intervals 8 h, 4 h and 2 h coexist.",
                     rows_total=len(Fr), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact"), ("summary", fsum, "compact")],
            "funding interval = nextFundingTime - fundingTime varies per instrument (mutation M8-4); ANY includes FUTURES rows")
    b.intact("funding_rate_btc", "funding_rate_btc.json", "GET funding-rate instId=BTC-USDT-SWAP: one row of 17 keys (fundingTime, nextFundingTime, prevFundingTime, settFundingRate, min/maxFundingRate, impactValue...).")
    b.intact("funding_rate_history_btc_l10", "funding_rate_history_btc_l10.json", "GET funding-rate-history limit=10: fundingRate, realizedRate, fundingTime, method, formulaType; newest first, 8 h apart.")
    b.intact("funding_rate_history_other_l10", f"funding_rate_history_{oslug}_l10.json", f"GET funding-rate-history limit=10 for {other}: rows 2 h apart (interval is per instrument).")
    b.intact("open_interest_btc", "open_interest_btc.json", "GET open-interest instType=SWAP instId=BTC-USDT-SWAP: oi (contracts), oiCcy (coin), oiUsd; long decimal strings.")
    for name, fname, what in (("open_interest_swap_all", "open_interest_swap_all_selected.json", "open-interest"),
                              ("mark_price_swap_all", "mark_price_swap_all_selected.json", "mark-price")):
        r = b.raw(name)
        D = r.body["data"]
        reasons = {}
        for s in ("BTC-USDT-SWAP", "BTC-USD-SWAP", thin, other):
            pick(D, K, reasons, lambda x, s=s: x[K] == s, "named")
        pick(D, K, reasons, lambda x: x[K].startswith("ANTHROPIC") or x[K].startswith("OPENAI"), "pre_market")
        sel = [x for x in D if x[K] in reasons]
        body = json.loads(json.dumps(r.body))
        body["data"] = sel
        b.write(fname, b.header(r, True, f"GET {what} instType=SWAP (all): SUBSET of {len(D)} rows (504 = every listed SWAP but the preopen one).",
                                rows_total=len(D), rows_kept=len(sel)),
                [("body", body, "compact"), ("selection_reasons", reasons, "compact")], f"bulk {what} shape for all swaps in one call")
    b.intact("mark_price_btc", "mark_price_btc.json", "GET mark-price instType=SWAP instId=BTC-USDT-SWAP: {instId, instType, markPx, ts}.")
    b.intact("price_limit_btc", "price_limit_btc.json", "GET price-limit instId=BTC-USDT-SWAP: buyLmt, sellLmt, enabled (a JSON boolean), ts.")
    b.intact("position_tiers_btc_isolated", "position_tiers_btc_isolated.json", "GET position-tiers instType=SWAP tdMode=isolated instFamily=BTC-USDT: 99 tiers; minSz/maxSz in CONTRACTS (BracketTable QUANTITY), mmr, imr, maxLever; instId empty, uly and instFamily set.")
    r = b.raw("position_tiers_thin_cross")
    D = r.body["data"]
    keep = D[:8] + D[-2:]
    body = json.loads(json.dumps(r.body))
    body["data"] = keep
    b.write(f"position_tiers_{tslug}_cross.json",
            b.header(r, True, f"GET position-tiers tdMode=cross instFamily={ch['thin_family']}: SUBSET - the first 8 and the last 2 of {len(D)} tiers (rows unedited).",
                     rows_total=len(D), rows_kept=len(keep)),
            [("body", body, "compact")], "cross-mode tier table of a thin swap; first and last tiers")

    r = b.raw("tickers_swap_all")
    T = r.body["data"]
    reasons = {}
    for s in ("BTC-USDT-SWAP", "ETH-USDT-SWAP", "BTC-USD-SWAP", thin, other):
        pick(T, K, reasons, lambda x, s=s: x[K] == s, "named")
    pre = {x[K] for x in I if x["ruleType"] == "pre_market"}
    pick(T, K, reasons, lambda x: x[K] in pre, "pre_market", limit=2)
    cat3 = {x[K] for x in I if x["instCategory"] == "3"}
    pick(T, K, reasons, lambda x: x[K] in cat3, "instCategory 3 (stock)")
    valid = [x for x in T if x["volCcy24h"] and x["last"]]
    hi = max(valid, key=lambda x: float(x["volCcy24h"]) * float(x["last"]))
    reasons.setdefault(hi[K], []).append("largest volCcy24h x last")
    sel = [x for x in T if x[K] in reasons]
    body = json.loads(json.dumps(r.body))
    body["data"] = sel
    tsum = {"rows": len(T), "keys_per_row": dict(collections.Counter(len(x) for x in T)),
            "empty_string_counts_by_field": dict(collections.Counter(k for x in T for k, v in x.items() if v == "")),
            "instruments_without_ticker": sorted(inst_ids - {x[K] for x in T}),
            "tickers_not_in_instruments": sorted({x[K] for x in T} - inst_ids)}
    b.write("tickers_swap_all_selected.json",
            b.header(r, True, "GET market/tickers instType=SWAP (~149 KB raw): SUBSET of full unedited rows plus a summary. vol24h is CONTRACTS, volCcy24h is COIN (24 h USD volume = volCcy24h x last).",
                     rows_total=len(T), rows_kept=len(sel)),
            [("body", body, "compact"), ("selection_reasons", reasons, "compact"), ("summary", tsum, "compact")],
            "bulk tickers shape (504 rows; the preopen swap has no ticker)")
    b.intact("ticker_btc", "ticker_btc.json", "GET market/ticker instId=BTC-USDT-SWAP (singular endpoint): one row, same 16 keys as the bulk rows.")
    b.intact("books_btc_sz50", "books_btc_sz50.json", "GET market/books sz=50: asks/bids rows [price, size(contracts), '0' (deprecated liquidated-orders field), orderCount]; ts and seqId (REST carries seqId too).")
    b.intact("books_thin_sz50", f"books_{tslug}_sz50.json", f"GET market/books sz=50 for the thin swap {thin}.")
    b.intact("candles_btc_1m_l10", "candles_btc_1m_l10.json", "GET market/candles bar=1m limit=10: rows [ts, o, h, l, c, vol(contracts), volCcy(coin), volCcyQuote, confirm], newest first; row 0 confirm '0' (forming).")
    b.intact("history_candles_btc_1h_l5", "history_candles_btc_1h_l5.json", "GET market/history-candles bar=1H limit=5: the same 9-column rows.")
    b.intact("trades_btc_l20", "trades_btc_l20.json", "GET market/trades limit=20: instId, side, sz, px, source, tradeId, ts (newest first).")
    b.intact("error_instruments_bad_insttype", "error_instruments_bad_insttype.json", "instType=BOGUS: HTTP 400 with code '51000' 'Parameter instType error' and data [].")
    b.intact("error_books_unknown_instid", "error_books_unknown_instid.json", "Unknown instId on books: HTTP 200, code '51001' 'Instrument ID does not exist.' and NO data key at all.")
    b.intact("error_candles_bad_bar", "error_candles_bad_bar.json", "bar=7m: HTTP 200 (not 400) with code '51000' 'Parameter bar error', data [].")
    b.intact("error_unknown_path", "error_unknown_path_404.json", "Unknown path: HTTP 404 with a JSON body {code:'404', data:[], msg:'Not Found'}.")
    b.intact("announcements_delistings", "announcements_delistings.json", "GET support/announcements annType=announcements-delistings (MV13, Accept-Language en-US): data[0].details[] {annType, title, url, pTime, businessPTime} (first page: 20 items), totalPage '7'. Delisted SWAPs are only visible here (the instruments list drops them).")

    # ---- WS
    for conn, fname_ctrl in (("ws_public", "ws_control_public.json"), ("ws_business", "ws_control_business.json")):
        wsrec = json.loads((raw_dir / f"{conn}.json").read_text(encoding="utf-8"))
        F = ws_frames(wsrec)
        sends = [f for f in F if f["dir"] == "out"]
        ctrl = [f for f in F if f["dir"] == "in" and (f["msg"] == "pong" or (isinstance(f["msg"], dict) and "event" in f["msg"]))]
        data = collections.defaultdict(list)
        for f in F:
            if f["dir"] == "in" and isinstance(f["msg"], dict) and "event" not in f["msg"] and "arg" in f["msg"]:
                a = f["msg"]["arg"]
                data[a.get("channel")].append(f)
        first_data = min((v[0]["t"] for v in data.values()), default=None)
        note = ("Every frame we SENT and every control frame (subscribe/unsubscribe events, the two 60018 errors - unknown channel and candle1m on /public - and text 'pong' replies), in order."
                if conn == "ws_public" else
                "Business endpoint: candle1m subscribe event and the text ping/pong. The first candle DATA frame arrived BEFORE the subscribe event (see first_data_frame_local_ms vs the event).")
        b.write(fname_ctrl, ws_header(wsrec, False, note, [s["msg"] for s in sends],
                                      frames_in_total=sum(1 for f in F if f["dir"] == "in"),
                                      data_frames_by_channel={k: len(v) for k, v in sorted(data.items())},
                                      first_data_frame_local_ms=first_data,
                                      frames_not_byte_identical_after_reserialise=sum(1 for f in F if not f["identical"])),
                [("frames", [fr_out(f) for f in sorted(sends + ctrl, key=lambda f: f["t"])], "lines")],
                "subscribe event {id, event, arg, connId}; error {event:'error', code:'60018', msg, connId, id}; text ping -> text pong" if conn == "ws_public"
                else "business connection control; data can precede the subscribe ack", source=wsrec["url"])

        def sub_of(channel):
            return next((s["msg"] for s in sends if isinstance(s["msg"], dict) and s["msg"].get("op") == "subscribe"
                         and s["msg"]["args"][0].get("channel") == channel), None)

        if conn == "ws_public":
            bk = data["books"]
            last, viol, empty = None, 0, 0
            for f in bk:
                d = f["msg"]["data"][0]
                if f["msg"]["action"] == "update":
                    viol += d["prevSeqId"] != last
                    empty += (not d["asks"] and not d["bids"])
                last = d["seqId"]
            stb = {"frames": len(bk), "actions": dict(collections.Counter(f["msg"]["action"] for f in bk)),
                   "prevSeqId_mismatches": viol, "empty_updates": empty,
                   "checksum_values": dict(collections.Counter(str(f["msg"]["data"][0]["checksum"]) for f in bk)),
                   "snapshot_prevSeqId": bk[0]["msg"]["data"][0]["prevSeqId"],
                   "snapshot_levels": [len(bk[0]["msg"]["data"][0]["bids"]), len(bk[0]["msg"]["data"][0]["asks"])],
                   "seqId_step_min_max": [min(b2["msg"]["data"][0]["seqId"] - a["msg"]["data"][0]["seqId"] for a, b2 in zip(bk, bk[1:])),
                                          max(b2["msg"]["data"][0]["seqId"] - a["msg"]["data"][0]["seqId"] for a, b2 in zip(bk, bk[1:]))]}
            keep = bk[:13]
            b.write("ws_books_btc.json",
                    ws_header(wsrec, True, f"books BTC-USDT-SWAP: the 400-level snapshot (prevSeqId -1) plus the first 12 CONTIGUOUS updates (of {len(bk) - 1}). Over the whole window every update had prevSeqId == the previous seqId, seqId jumps by more than 1, checksum was 0 on every frame (deprecated), and no empty heartbeat update occurred.",
                              sub_of("books"), stats=stb, frames_kept=len(keep)),
                    [("frames", [fr_out(f) for f in keep], "lines")],
                    "MV6 OKX replay: snapshot + updates chained by prevSeqId == last seqId; checksum always 0", source=wsrec["url"])
            for ch_name, fname, n, note2 in (
                    ("bbo-tbt", "ws_bbo_tbt_btc.json", 15, "bbo-tbt: first 15 frames; one level each side, seqId but NO prevSeqId and no action. Unsubscribed at +50 s."),
                    ("books5", "ws_books5_btc.json", 8, "books5: first 8 frames; 5 levels each side, instId inside data, seqId, no action/prevSeqId."),
                    ("tickers", "ws_tickers_btc.json", 10, "tickers: first 10 frames; full 16-field rows every push (no deltas, unlike Bybit)."),
                    ("trades", "ws_trades_btc.json", 12, "trades: first 12 frames {instId, tradeId, px, sz, side, ts, count, source, seqId}."),
                    ("mark-price", "ws_mark_price_btc.json", 6, "mark-price: first 6 frames {instId, instType, markPx, ts}."),
                    ("funding-rate", "ws_funding_rate_btc.json", 99, "funding-rate: all frames (2 in 58 s): the first right after subscribe, the second 3.5 s later with a new rate, none after; full 17-key rows like REST."),
                    ("liquidation-orders", "ws_liquidation_orders_swap.json", 99, "liquidation-orders instType=SWAP: all frames (3 in 58 s, three different coins); details[] {bkLoss, bkPx, ccy, posSide, side, sz, ts}.")):
                xs = data[ch_name]
                stx = {"frames": len(xs)}
                if xs and isinstance(xs[0]["msg"]["data"][0], dict) and "seqId" in xs[0]["msg"]["data"][0]:
                    sq = [x["msg"]["data"][0]["seqId"] for x in xs]
                    stx["seqId_non_increasing"] = sum(1 for a, b2 in zip(sq, sq[1:]) if b2 <= a)
                keep = xs[:n]
                b.write(fname, ws_header(wsrec, len(keep) < len(xs), note2, sub_of(ch_name), stats=stx, frames_kept=len(keep)),
                        [("frames", [fr_out(f) for f in keep], "lines")], note2, source=wsrec["url"])
        else:
            cd = data["candle1m"]
            keep_idx = set(range(3))
            for i, f in enumerate(cd):
                if any(row[-1] == "1" for row in f["msg"]["data"]):
                    keep_idx |= {i, i + 1}
            keep = [cd[i] for i in sorted(keep_idx) if i < len(cd)]
            stc = {"frames": len(cd), "confirm_1_frames": sum(1 for f in cd if any(r_[-1] == "1" for r_ in f["msg"]["data"]))}
            b.write("ws_candle1m_btc_business.json",
                    ws_header(wsrec, True, "candle1m on /ws/v5/business: the first 3 frames, the closing frame (confirm '1') and the frame after. Rows [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]. The same subscribe on /ws/v5/public fails with 60018 (ws_control_public.json).",
                              sub_of("candle1m"), stats=stc, frames_kept=len(keep)),
                    [("frames", [fr_out(f) for f in keep], "lines")], "candles live on the business endpoint; confirm flips to '1' at minute close", source=wsrec["url"])
    return b


COMMON_FORMAT = """\
## File format

Every file is one JSON object. `header` holds `source_url`, `params`, `captured_utc`, `http_status`,
`response_headers_subset`, `trimmed` and `note`, plus `local_send_ms`, `local_recv_ms`, `rtt_ms`,
`original_body_bytes` and, for an untrimmed body, `body_vs_wire` (checked: `byte-identical`, or
`identical except insignificant JSON whitespace on the wire`). REST files then hold `body`: the parsed answer as
compact JSON, key order kept, no value edited. WebSocket files hold `frames`, one per line, as
`{"t": local ms, "msg": frame}` (`"dir": "out"` marks a frame we sent). `params` of a WS file is the subscribe
message we sent. Cookies are never kept.

A trimmed list keeps the real envelope and a SUBSET of the rows (rows unedited). `selection_reasons` says why each
row was kept, and `summary` holds counts over ALL rows taken before the trim. The `*_rules.json` files are
PROJECTIONS: every row, but only the listed `columns`. A trimmed WS file keeps a contiguous PREFIX of the frames;
`stats` in its header is computed over every frame of the window.

All times named `t`, `local_*` and `captured_utc` are the PC clock, which ran about 1.1 s AHEAD of the venue
(see `time.json`, `server_minus_local_mid_ms`).
"""

BYBIT_INTRO = """\
# Bybit V5 public fixtures (LA-MV1)

LIVE captures for MV7 (Bybit public read adapter), MV6 (WS book sync) and MV11 (FakeBybit, read side).
Taken on 2026-10-15 between 23:06:49 and 23:12:21 UTC (2026-10-16 02:06-02:12 local) from the user's Windows
PC, NOT from the router: the task forbade SSH, so the plan's "preferably from the router" was not possible.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://api.bybit.com` (one to the alternative
origin `https://api.bytick.com`), 29 requests at least 1.1 s apart, then one public WebSocket to
`wss://stream.bybit.com/v5/public/linear` for 58 s with `websockets` 17.2 (already in `.venv`; nothing was
installed), every send at least 1.1 s apart. No account, no key, no signature, no private route.
"""

BYBIT_FACTS = """\
## Facts the files show (LIVE, this capture only)

1. Admission count: 798 rows are LinearPerpetual + USDT + Trading of the 906 that the default
   `instruments-info` answer returns (also 68 USDC perpetuals and 40 USDT LinearFutures). Of the 798,
   symbolType "" 393, innovation 128, stock 213, ETF 57, commodity 4, forex 3, and 52 carry `tags ["ST"]`:
   the plan's 798 still holds 277 non-crypto rows that MV2 maps to family UNKNOWN.
2. The default answer (no `status`) returns Trading rows only and fits one page at `limit=1000`
   (`nextPageCursor` ""). The 6 PreLaunch contracts (`status=PreLaunch`, `isPreListing` true) are missing from it
   but present in bulk tickers (912 rows, `curPreListingPhase` ContinuousTrading). ANTHROPICUSDT is a PreLaunch
   `stock`.
3. Delisted: `status=Closed` returns 1019 rows over 2 cursor pages (1000 + 19): 1014 Closed and 5 PendingOpen
   (stale contracts such as BTC-24MAR23). Every row has a non-zero `deliveryTime`; a delisted perpetual keeps its
   symbol, and its `deliveryTime` is the delisting time (STGUSDT 1791622800000 = 2026-10-10 09:00 UTC). None
   overlaps the Trading list. `status=Delivering` was empty, with `result.category` "" on that empty answer.
   Cursor: `nextPageCursor` comes back percent-escaped (`first%3D...%26last%3D...`). Our urlencode escaped it once
   more (`%253D`) and Bybit still returned the right next page, both for `limit=3` and for the Closed list.
4. `fundingInterval` (minutes) is per symbol: 480 x445, 240 x419, 60 x2 (PUFFERUSDT, RSRUSDT), 0 x40 (futures).
   The PUFFERUSDT funding history is 1 h apart and BTCUSDT 8 h apart. Tickers give `fundingIntervalHour`
   "8"/"4"/"1", and "" for futures.
5. Non-ASCII: no `symbol` is non-ASCII, but 3 `displayName`s are CJK: HAJIMIUSDT 哈基米USDT, LONGXIAUSDT 龙虾USDT,
   NIULAIUSDT 牛来USDT (2026-10-16 non-ASCII addendum: on Bybit the symbol stays ASCII, the display name does not).
6. U-11 evidence: `orderbook.50.BTCUSDT` gave 1 snapshot and 2102 deltas in 58 s. `u` rose by exactly 1 on every
   frame, `seq` strictly increased, and 1552 deltas carried a size "0" (delete). `orderbook.1` (1371 frames, ALL
   type snapshot) also stepped `u` by +1. This is one sample of one symbol, not a proof.
7. Ticker WS deltas carry only the changed fields: 45 distinct key sets in 496 deltas, the most common
   `{ask1Price, ask1Size, symbol}`. A REST tickers row always has the same 32 keys, with "" (never null) for absent
   values.
8. Errors: an unknown symbol gives HTTP 200, retCode 10001 "params error: symbol invalid" and `result {}`. A bad
   category gives 10001 "Illegal category". Kline `interval=7` gives retCode 0 with an EMPTY list (no error). An
   unknown path gives HTTP 404 with an EMPTY body from CloudFront. A bad WS topic gives `success false`,
   "error:handler not found,topic:...".
9. Headers: every answer has `Timenow` and `Traceid`, and every JSON answer except `/v5/market/time` also has
   `Ret_code`. NO `X-Bapi-Limit*` rate headers came back on these public endpoints. The path is CloudFront POP
   JED50-P4 (`x-cld-src: Loc-A`).
10. risk-limit: BTCUSDT has 35 tiers and RLUSDUSDT 30. Tier 1 `mmDeduction` is "" (empty string), and
    `isLowestRisk` is a JSON number.
11. WS: each ack came about 220 ms after its send. `{"op":"ping"}` is answered with `ret_msg "pong"`. The
    handshake went through CloudFront with permessage-deflate (no context takeover). The kline frame that closes a
    minute (`confirm` true) also carries the new minute's candle.
"""

BYBIT_GAPS = """\
## Gaps and what failed

- Nothing failed: all 29 REST requests answered (28 HTTP 200, plus the deliberate 404), and the WS stayed up for
  the whole 58 s window.
- Not from the router (no SSH allowed), so the router's egress and RTT to Bybit are unproven.
- No rate-limit (10006), 403/IP-ban, region (10009/10024), timestamp (10002) or server (10016) answers.
  Provoking them would break the pacing rule or need a key, so the FakeBybit rows for them must cite the docs.
- `allLiquidation`: only 3 frames (all ETHUSDT) in 58 s; BTC, SOL, XRP and DOGE had none.
- No book reset (a new snapshot mid-stream, or u=1) happened, so MV6's reset path has no live frame.
- The 10-minute WS idle cut was not exercised.
- `status=Delivering` had no rows.
- Bybit has no mark-price REST endpoint in the MV7 table: the mark comes from tickers `markPrice` and from
  `mark-price-kline` (both captured).
- risk-limit for all symbols (no `symbol`, cursor-paginated) was not captured, for size.
- The untrimmed raw captures (about 4.6 MB with every WS frame) stayed in the session scratch directory outside
  the repo; they are not part of these fixtures.
"""

OKX_INTRO = """\
# OKX V5 public fixtures (LA-MV1)

LIVE captures for MV8 (OKX public read adapter), MV6 (WS book sync) and MV11 (FakeOKX, read side).
Taken on 2026-10-15 between 23:08:20 and 23:10:04 UTC (2026-10-16 02:08-02:10 local) from the user's Windows
PC, NOT from the router: the task forbade SSH.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://openapi.okx.com` (one to the older
`https://www.okx.com`), 28 requests at least 1.1 s apart. Then two public WebSockets with `websockets` 17.2
(already in `.venv`), both on port 443, never 8443: `wss://ws.okx.com:443/ws/v5/public` for 58 s, and
`wss://ws.okx.com:443/ws/v5/business` for 58 s, starting 14 s later. Sends on each connection were at least
1.1 s apart. No account, no key, no signature, no login.
"""

OKX_FACTS = """\
## Facts the files show (LIVE, this capture only)

1. `instruments instType=SWAP` has no pagination: one answer of about 543 KB with 505 rows. Admission
   (settleCcy USDT, ctType linear, state live, ruleType normal) gives 485: instCategory 1 x286, 3 (stocks) x190,
   4 (commodities) x9. The other rows are 4 `pre_market` (ANTHROPIC, MOONSHOT, OPENAI, OURA), 15 inverse
   coin-margined, and 1 `preopen` (DNA-USDT-SWAP: almost every field "", `instIdCode` null, listTime in the
   future).
2. No delisted state exists in the SWAP list: only live and preopen appear, and a delisted swap simply vanishes.
   Delistings are visible only through `support/announcements` (captured: page 1 of 7, 20 items).
3. `ctMult` is "1" everywhere ("" on the preopen row). `ctVal` runs from 0.0001 (YFI) to 10000000 (PEPE), so
   contract_value = ctVal x ctMult is needed. 13 rows carry a non-empty `upcChg` (pending tickSz or maxMktSz
   changes with effTime).
4. `funding-rate instId=ANY` returns 747 rows: 504 SWAP plus 243 FUTURES (`*-USD_UM_XPERP-*`). The SWAP
   intervals (nextFundingTime - fundingTime) are 8 h x290, 4 h x212 and 2 h x2 (H100-USDT-SWAP's history is 2 h
   apart). `nextFundingRate` is always "", method is always `current_period`, and formulaType is always `withRate`.
5. Types: `instIdCode` is a JSON number, price-limit `enabled` is a JSON boolean, and REST books carry `seqId`.
   Everything else is a string.
6. Errors: a bad instType gives HTTP 400, code "51000". A bad bar gives HTTP 200 (not 400), code "51000". An
   unknown instId gives HTTP 200, code "51001" with NO `data` key. An unknown path gives HTTP 404 with JSON
   `{"code":"404","data":[],"msg":"Not Found"}`.
7. WS `books`: a 400 x 400 snapshot with `prevSeqId` -1, then 521 updates, each with `prevSeqId` equal to the
   previous `seqId`. `seqId` steps by more than 1, `checksum` was 0 on every frame (deprecated), and there was no
   empty heartbeat update in 58 s.
8. `bbo-tbt`, `books5` and `trades` carry `seqId` but no `prevSeqId`. The `tickers` WS pushes full 16-field rows
   (no deltas, unlike Bybit). `funding-rate` pushed right after subscribe, again 3.5 s later with a new rate, then
   nothing for the remaining 45 s.
9. WS errors: an unknown channel, and `candle1m` on `/public`, both give `{"event":"error","code":"60018"}`.
   `candle1m` works on `/business`, where the first candle DATA frame arrived BEFORE the subscribe event.
10. The text `ping` is answered with the text `pong`. The handshake carries `Ok-Push-Connection-Id` on
    `/business` only.
11. Both `openapi.okx.com` and `www.okx.com` answered via Cloudflare POP JED. `x-routed-to` was TKY on every
    market and public answer, but HK on `system/status` and `support/announcements`. No rate-limit headers came
    back.
"""

OKX_GAPS = """\
## Gaps and what failed

- Nothing failed: all 28 REST requests answered (the four error captures were deliberate), and both WS stayed up
  for their whole windows.
- Not from the router (no SSH allowed).
- No 50011 (rate), 50102 (timestamp), 50101/50105/50110/50111/50113/50119 or 60xxx login answers: they need a
  key or abuse. The FakeOKX rows for them must cite the docs.
- Delisted SWAP instruments cannot be read from the public instruments endpoint at all, only from announcements.
- No `books` reset (seqId < prevSeqId) and no empty 60 s heartbeat were seen; `liquidation-orders` gave only 3
  frames (STRK, PEPE, AAVE) and `funding-rate` 2.
- The 30 s idle cut, the limit of 480 subscribes an hour and the limit of 3 connects a second were not exercised.
- The `/business` connect came about 0.5 s after an app-level `ping` on the `/public` connection. These were two
  WS frames within 1 s at OKX; the REST pacing was unaffected.
- The thinnest crypto USDT swap by 24 h USD volume was USDC-USDT-SWAP, a stablecoin pair. Its cross tiers are
  trimmed to the first 8 and the last 2 of 93.
- The untrimmed raw captures (about 3.3 MB with every WS frame) stayed in the session scratch directory outside
  the repo.
"""


def write_readme(b, intro, facts, gaps):
    rows = []
    total = 0
    for fname, source, proves, trimmed in sorted(b.index):
        size = (b.out / fname).stat().st_size
        total += size
        src = source.replace("https://", "").replace("wss://", "wss ")
        rows.append(f"| `{fname}` | {size} | {'yes' if trimmed else 'no'} | `{src}` | {proves} |")
    table = ("## Files\n\n| file | bytes | trimmed | source | what it proves |\n|---|---|---|---|---|\n"
             + "\n".join(rows) + f"\n\nJSON total: {total} bytes in {len(rows)} files (budget about 300 KB per venue).\n")
    text = "\n".join([intro, table, facts, COMMON_FORMAT, gaps])
    (b.out / "README.md").write_text(text, encoding="utf-8", newline="\n")
    return total


def main():
    raw_root, out_root = Path(sys.argv[1]), Path(sys.argv[2])
    for venue, fn, texts in (("bybit", build_bybit, (BYBIT_INTRO, BYBIT_FACTS, BYBIT_GAPS)),
                             ("okx", build_okx, (OKX_INTRO, OKX_FACTS, OKX_GAPS))):
        b = fn(raw_root / venue, out_root / venue)
        total = write_readme(b, *texts)
        readme = (out_root / venue / "README.md").stat().st_size
        print(venue, "json", total, "readme", readme, "all", total + readme, "files", len(b.index))


if __name__ == "__main__":
    main()
