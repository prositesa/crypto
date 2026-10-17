"""In-memory stand-ins for every host venues.py talks to (api.bybit.com, www.okx.com, static.okx.com,
futures.kraken.com), a fake clock, and a base test case that points venues.py at a temporary ROOT. No
network anywhere."""

import base64
import calendar
import datetime as dt
import gzip
import hashlib
import io
import json
import logging
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import venues  # noqa: E402

venues.log.addHandler(logging.NullHandler())

MIN, HOUR, DAY = venues.MIN, venues.HOUR, venues.DAY


def ms(y, mo, d, h=0, mi=0, s=0):
    return calendar.timegm((y, mo, d, h, mi, s)) * 1000


def secs(y, mo, d, h=0, mi=0):
    return calendar.timegm((y, mo, d, h, mi, 0))


NOW = secs(2026, 10, 16, 17, 0)  # Friday 2026-10-16 17:00 UTC
GB = 10**9


def statvfs_of(total, free, frsize=4096, bfree=None):
    """A fake os.statvfs result: total and free in bytes (free = what an unprivileged writer may use,
    f_bavail; f_bfree also counts the root-reserved blocks)."""
    bfree = free if bfree is None else bfree
    return types.SimpleNamespace(f_frsize=frsize, f_bsize=frsize, f_blocks=total // frsize, f_bavail=free // frsize, f_bfree=bfree // frsize)


class FakeDisk:
    """A fake os.statvfs: 1000 GB with `free` GB available (tests change free); records the paths asked."""

    def __init__(self, free_gb=800, total_gb=1000):
        self.free_gb = free_gb
        self.total_gb = total_gb
        self.paths = []

    def __call__(self, path):
        self.paths.append(path)
        return statvfs_of(self.total_gb * GB, int(self.free_gb * GB))


class FakeClock:
    """Time moves only when someone sleeps (pacing, backoff, bans) or a test sets it."""

    def __init__(self, now):
        self.t = float(now)
        self.lock = threading.Lock()
        self.slept = []

    def now(self):
        return self.t

    def mono(self):
        return self.t

    def sleep(self, seconds):
        if seconds > 0:
            with self.lock:
                self.t += seconds
                self.slept.append(seconds)

    def set(self, when):
        self.t = float(when)


def json_body(obj, gz=False):
    body = json.dumps(obj).encode()
    if gz:
        return 200, {"content-encoding": "gzip", "content-type": "application/json"}, gzip.compress(body)
    return 200, {"content-type": "application/json"}, body


# ---------------------------------------------------------------- Bybit


def close_at(ts):
    return f"{100 + (ts // MIN) % 97 / 10:.1f}"


def kline_row(ts):
    o, c = close_at(ts - MIN), close_at(ts)
    hi, lo = max(float(o), float(c)) + 0.5, min(float(o), float(c)) - 0.5
    vol = "0" if (ts // MIN) % 7 == 0 else "1.5"
    return [str(ts), o, f"{hi:.1f}", f"{lo:.1f}", c, vol, "150"]


class FakeBybit:
    """api.bybit.com v5: instruments-info (paged by cursor), kline, funding/history, open-interest."""

    def __init__(self, clock, root_getter):
        self.clock = clock
        self.root = root_getter
        self.symbols = {}
        self.page_size = 2
        self.kline_calls = []  # (params, manifest existed)

    def add(self, symbol, first, status="Trading", delivery=0, launch=None, symbol_type="", contract="LinearPerpetual", quote="USDT", funding_h=8):
        self.symbols[symbol] = {
            "first": first, "status": status, "delivery": delivery, "launch": first if launch is None else launch,
            "symbolType": symbol_type, "contractType": contract, "quoteCoin": quote, "funding_h": funding_h,
        }

    def last_excl(self, s):
        if s["delivery"]:
            return s["delivery"]
        return int(self.clock.now() * 1000) // MIN * MIN + MIN  # the still-open minute is served too

    def ok(self, result, headers):
        gz = "gzip" in headers.get("Accept-Encoding", "")
        return json_body({"retCode": 0, "retMsg": "OK", "result": result, "time": int(self.clock.now() * 1000)}, gz)

    def handle(self, path, p, headers):
        if path == "/v5/market/instruments-info":
            want = {"": ("Trading", "PendingOpen"), "Closed": ("Closed",), "PreLaunch": ("PreLaunch",)}[p.get("status", "")]
            rows = [
                {
                    "symbol": sym, "contractType": s["contractType"], "status": s["status"], "quoteCoin": s["quoteCoin"],
                    "launchTime": str(s["launch"]), "deliveryTime": str(s["delivery"]), "symbolType": s["symbolType"],
                }
                for sym, s in sorted(self.symbols.items()) if s["status"] in want
            ]
            at = int(p.get("cursor") or 0)
            page = rows[at:at + self.page_size]
            nxt = str(at + self.page_size) if at + self.page_size < len(rows) else ""
            return self.ok({"category": "linear", "list": page, "nextPageCursor": nxt}, headers)
        s = self.symbols.get(p.get("symbol"))
        if s is None:
            return json_body({"retCode": 10001, "retMsg": "params error: Symbol Is Invalid", "result": {}})
        limit = int(p.get("limit", 200))
        last = self.last_excl(s)
        if path == "/v5/market/kline":
            root = self.root()
            self.kline_calls.append((dict(p), (root / "manifests" / "bybit-klines_1m.jsonl").exists()))
            start = max(int(p["start"]), s["first"])
            stop = min(int(p["end"]) + 1, last) if "end" in p else last
            stamps = list(range(venues.ceil_to(start, MIN), stop, MIN))
            stamps = stamps[:limit] if "end" not in p else stamps[-limit:]
            return self.ok({"category": "linear", "symbol": p["symbol"], "list": [kline_row(t) for t in reversed(stamps)]}, headers)
        if path == "/v5/market/funding/history":
            step = s["funding_h"] * HOUR
            stop = min(int(p["endTime"]) + 1, last)
            stamps = list(range(venues.ceil_to(s["first"], step), stop, step))[-limit:]
            rows = [{"symbol": p["symbol"], "fundingRate": f"0.0001{t // step % 10}", "fundingRateTimestamp": str(t)} for t in reversed(stamps)]
            return self.ok({"category": "linear", "list": rows}, headers)
        if path == "/v5/market/open-interest":
            start = max(int(p["startTime"]), s["first"])
            stop = min(int(p["endTime"]) + 1, last)
            stamps = list(range(venues.ceil_to(start, HOUR), stop, HOUR))[-limit:]
            rows = [{"openInterest": f"{2000 + t // HOUR % 50}.5", "singleOpenInterest": f"{1000 + t // HOUR % 50}.25", "timestamp": str(t)} for t in reversed(stamps)]
            return self.ok({"category": "linear", "symbol": p["symbol"], "list": rows, "nextPageCursor": ""}, headers)
        return 404, {}, b"not found"


# ---------------------------------------------------------------- OKX


def utc8(day):
    return venues.utc8_ms(dt.date.fromisoformat(day))


def make_zip(member, text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(member, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, text)
    return buf.getvalue()


CANDLE_HEADER = "instrument_name,open,high,low,close,vol,vol_ccy,vol_quote,open_time,confirm"
FUNDING_HEADER = "instrument_name,funding_rate,funding_time"
STATIC = "https://static.okx.com"


class FakeOkx:
    """www.okx.com (market-data-history listing, instruments, rubik open interest) and static.okx.com."""

    def __init__(self, clock, root_getter):
        self.clock = clock
        self.root = root_getter
        self.files = {}  # path -> bytes (what the CDN's headers describe)
        self.served = {}  # path -> bytes served instead (a corrupt transfer)
        self.no_checksum = set()  # paths served without Content-MD5 and ETag
        self.candle_days = {}  # day -> path
        self.funding_days = {}
        self.monthly_funding = {}  # (inst, month) -> path
        self.extra_listing = []  # raw groupDetails added to every daily candle listing
        self.instruments = []
        self.gone = set()  # rubik answers 51001
        self.listing_calls = []
        self.static_calls = []  # (method, path, manifest existed)
        self.rubik_calls = []

    # content
    def add_candle_day(self, day, insts):
        rows = "".join(f"{i},1.0,1.1,0.9,1.05,10,1,10.5,{utc8(day) + k * MIN},1\n" for i in insts for k in range(3))
        path = f"/cdn/okex/traderecords/candlesticks/daily/{day.replace('-', '')}/allswap-candlesticks-{day}.zip"
        self.files[path] = make_zip(f"allswap-candlesticks-{day}.csv", CANDLE_HEADER + "\n" + rows)
        self.candle_days[day] = path

    def add_funding_day(self, day, insts):
        rows = "".join(f"{i},0.0001,{utc8(day) + 8 * HOUR}\n" for i in insts)
        path = f"/cdn/okex/traderecords/swaprates/daily/{day.replace('-', '')}/allswap-fundingrates-{day}.zip"
        self.files[path] = make_zip(f"allswap-fundingrates-{day}.csv", FUNDING_HEADER + "\n" + rows)
        self.funding_days[day] = path

    def add_monthly_funding(self, inst, month):
        rows = f"{inst},0.0002,{utc8(month + '-01') + 8 * HOUR}\n"
        path = f"/cdn/okex/traderecords/swaprates/monthly/{month.replace('-', '')}/{inst}-fundingrates-{month}.zip"
        self.files[path] = make_zip(f"{inst}-fundingrates-{month}.csv", FUNDING_HEADER + "\n" + rows)
        self.monthly_funding[(inst, month)] = path

    def add_instrument(self, inst, listed, ct="linear", settle="USDT", state="live", category="1"):
        self.instruments.append({"instId": inst, "ctType": ct, "settleCcy": settle, "state": state, "listTime": str(listed), "instCategory": category})

    # hosts
    def entry(self, path):
        name = path.rsplit("/", 1)[-1]
        return {"dateTs": "0", "filename": name, "sizeMB": f"{len(self.files[path]) / 1048576:.2f}", "url": f"{STATIC}{path}?v=1001"}

    def api(self, path, p):
        if path == "/api/v5/public/market-data-history":
            self.listing_calls.append(dict(p))
            begin, end = int(p["begin"]), int(p["end"])
            if begin % DAY != 16 * HOUR or end % DAY != 16 * HOUR or end < begin:
                return json_body({"code": "51000", "msg": "Parameter begin error", "data": []})
            if p["dateAggrType"] == "daily":
                if (end - begin) // DAY > 9 or p["instFamilyList"] != "ANY":
                    return json_body({"code": "51000", "msg": "Parameter error", "data": []})
                days = [venues.ymd(t + 8 * HOUR) for t in range(end, begin - 1, -DAY)]  # newest first
                table = self.candle_days if p["module"] == "2" else self.funding_days
                group = [self.entry(table[d]) for d in days if d in table]
                if p["module"] == "2":
                    group += self.extra_listing
                details = [{"groupDetails": group, "instFamily": "", "instType": "SWAP"}] if group else []
            else:
                months = {venues.ym(begin + 8 * HOUR), venues.ym(end + 8 * HOUR)}
                details = []
                for fam in p["instFamilyList"].split(","):
                    group = [self.entry(self.monthly_funding[(fam + "-SWAP", m)]) for m in sorted(months) if (fam + "-SWAP", m) in self.monthly_funding]
                    if group:
                        details.append({"groupDetails": group, "instFamily": fam, "instType": "SWAP"})
            return json_body({"code": "0", "msg": "", "data": [{"dateAggrType": p["dateAggrType"], "details": details, "ts": "1"}]})
        if path == "/api/v5/public/instruments":
            return json_body({"code": "0", "msg": "", "data": self.instruments})
        if path == "/api/v5/rubik/stat/contracts/open-interest-history":
            self.rubik_calls.append(dict(p))
            inst = p["instId"]
            if inst in self.gone or inst not in {i["instId"] for i in self.instruments}:
                return json_body({"code": "51001", "msg": "Instrument ID doesn't exist.", "data": []})
            step = {"1D": DAY, "1H": HOUR}[p["period"]]
            now = int(self.clock.now() * 1000)
            oldest = venues.OKX_OI_1D_FROM - 8 * HOUR if step == DAY else now // HOUR * HOUR - 1439 * HOUR
            begin, end, limit = int(p.get("begin", 0)), int(p["end"]), int(p.get("limit", 100))
            first = max(begin + 1, oldest)
            if step == DAY:
                first = venues.ceil_to(first + 8 * HOUR, DAY) - 8 * HOUR
            else:
                first = venues.ceil_to(first, HOUR)
            stamps = [t for t in range(first, min(end, now), step)][-limit:]
            rows = [[str(t), f"{5000 + t // step % 9}", f"{50 + t // step % 9}.5", f"{4000000 + t // step % 9}"] for t in reversed(stamps)]
            return json_body({"code": "0", "msg": "", "data": rows})
        return 404, {}, b"not found"

    def static(self, method, path):
        root = self.root()
        self.static_calls.append((method, path, any((root / "manifests").glob("okx-*.jsonl")) if root.exists() else False))
        data = self.files.get(path)
        if data is None:
            return 404, {"content-type": "application/xml"}, b"<Error><Code>NoSuchKey</Code></Error>"
        md5 = hashlib.md5(data)
        headers = {"content-type": "application/zip", "last-modified": "Wed, 14 Oct 2026 23:04:46 GMT"}
        body = self.served.get(path, data)
        headers["content-length"] = str(len(body))
        if path not in self.no_checksum:
            headers["content-md5"] = base64.b64encode(md5.digest()).decode()
            headers["etag"] = f'"{md5.hexdigest().upper()}"'
        return 200, headers, b"" if method == "HEAD" else body


# ---------------------------------------------------------------- Kraken


def iso(ms_value):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms_value // 1000))


def kr_close(ts, step):
    return 100 + (ts // step) % 89 / 10


def kr_funding(h):
    """(absolute, relative) funding of hour number h, as JSON numbers (exact text through json.dumps)."""
    return 0.25 + (h % 13) * 0.0625, (h % 13 + 1) * 1.5e-06


def kr_liq(ts_s, interval):
    k = ts_s // interval
    return "0" if k % 5 else f"0.{k % 9}{k % 7}"


def kr_oi(ts_s, interval):
    k = ts_s // interval
    return [f"{2000 + k % 50}.1398", f"{2001 + k % 50}.6362", f"{1999 + k % 50}.7847", f"{2000 + (k + 1) % 50}.1398"]


class FakeKraken:
    """futures.kraken.com in the shapes of the 2026-10-16 captures (.cache/kr-design/kraken-api/fixtures and
    the expired-instrument check of the same day):
    - /derivatives/api/v3/instruments (live, or only expired ones with ?expired=true), /tickers and
      /historical-funding-rates?symbol= (every row in one answer, ascending, ISO times, JSON numbers):
      {"result": "success", ..., "serverTime"}; an invalid symbol is 400 {"status": "BAD_REQUEST",
      "result": "error", "errors": [{"code": 11, "message": "Argument invalid: symbol"}]};
    - /api/charts/v1/{trade,mark,spot}/{symbol}/{1m,1h,1d}?from&to (epoch seconds, `to` inclusive):
      {"candles": [{"time" (ms), "open", "high", "low", "close", "volume"} (decimal strings)], "more_candles"},
      at most 2000 candles from `from` on; flat zero-volume candles go on after the last trade (also after a
      delisting); mark and spot volume "0"; another resolution is 400 text "Invalid resolution";
    - /api/charts/v1/analytics/{symbol}/{open-interest,liquidation-volume}?since&interval[&to] (seconds):
      {"result": {"timestamp" (SECONDS), "data", "more"}, "errors": []}, the buckets of the window
      [since, since + 2000 x interval) that hold data; more says buckets with data follow (up to `to`)."""

    def __init__(self, clock, root_getter):
        self.clock = clock
        self.root = root_getter
        self.symbols = {}
        self.others = []  # raw instrument rows served as they are (FF_, PI_, odd symbols)
        self.funding_from = ms(2025, 10, 15, 8)
        self.calls = []  # (path, params, kraken manifests existed)

    def add(self, symbol, opening, category="Layer 1", expired=False, traded_until=None, funding=True, volume=1000.0,
            liq_from=None, zero_funding=False):
        """traded_until: the end of trading (exclusive ms; default: still trading); funding rows run to the
        hour of it. liq_from: liquidation data starts there (default: the listing)."""
        self.symbols[symbol] = {
            "opening": opening, "category": category, "expired": expired, "traded_until": traded_until, "funding": funding,
            "volume": volume, "liq_from": opening if liq_from is None else liq_from, "zero_funding": zero_funding,
        }

    def now(self):
        return int(self.clock.now() * 1000)

    def ok(self, obj, headers, raw=None):
        body = (raw if raw is not None else json.dumps(obj)).encode()
        if "gzip" in headers.get("Accept-Encoding", ""):
            return 200, {"content-type": "application/json", "content-encoding": "gzip"}, gzip.compress(body, 1)
        return 200, {"content-type": "application/json"}, body

    def server_time(self):
        return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(self.clock.now()))

    def instrument(self, symbol, s):
        return {
            "symbol": symbol, "type": "flexible_futures", "tradeable": True, "openingDate": iso(s["opening"]), "category": s["category"],
            "base": symbol[3:-3], "quote": "USD", "pair": f"{symbol[3:-3]}:USD", "contractSize": 1, "tickSize": 0.0001,
            "fundingRateCoefficient": 8, "maxRelativeFundingRate": 0.0025, "contractValueTradePrecision": 0, "postOnly": False,
            "suspended": s["expired"], "tradfi": s["category"] in ("Forex",), "isExpired": s["expired"], "countriesBanned": [],
            "platformsPermitted": ["payward_digital_solutions"], "marginLevels": [{"contracts": 0, "initialMargin": 0.02, "maintenanceMargin": 0.01}],
        }

    def handle(self, path, p, headers):
        root = self.root()
        self.calls.append((path, dict(p), any((root / "manifests").glob("kraken-*.jsonl")) if root.exists() else False))
        if path == "/derivatives/api/v3/instruments":
            expired = p.get("expired") == "true"
            rows = [self.instrument(sym, s) for sym, s in sorted(self.symbols.items()) if s["expired"] == expired]
            rows += [r for r in self.others if r.get("isExpired", False) == expired]
            return self.ok({"result": "success", "instruments": rows, "serverTime": self.server_time()}, headers)
        if path == "/derivatives/api/v3/tickers":
            rows = [
                {"symbol": sym, "tag": "perpetual", "pair": f"{sym[3:-3]}:USD", "markPrice": 1.5, "volumeQuote": s["volume"], "vol24h": 10, "suspended": False}
                for sym, s in sorted(self.symbols.items()) if not s["expired"]
            ]
            rows.append({"symbol": "FF_XBTUSD_261030", "tag": "month", "volumeQuote": 1e12, "vol24h": 1})
            return self.ok({"result": "success", "serverTime": self.server_time(), "tickers": rows}, headers)
        if path == "/derivatives/api/v3/historical-funding-rates":
            return self.funding(p.get("symbol"), headers)
        parts = path.split("/")
        if path.startswith("/api/charts/v1/analytics/") and len(parts) == 7:
            return self.analytics(parts[5], parts[6], p, headers)
        if path.startswith("/api/charts/v1/") and len(parts) == 7:
            return self.candles(parts[4], parts[5], parts[6], p, headers)
        return 404, {"content-type": "application/json"}, json.dumps(
            {"status": "NOT_FOUND", "result": "error", "errors": [{"code": 0, "message": "404 NOT_FOUND"}], "serverTime": self.server_time()}
        ).encode()

    def funding(self, symbol, headers):
        s = self.symbols.get(symbol)
        if s is None:
            body = {"status": "BAD_REQUEST", "result": "error", "errors": [{"code": 11, "message": "Argument invalid: symbol"}], "serverTime": self.server_time()}
            return 400, {"content-type": "application/json"}, json.dumps(body).encode()
        rows = []
        if s["funding"]:
            first = max(venues.ceil_to(s["opening"], HOUR), self.funding_from)
            stop = venues.ceil_to(s["traded_until"], HOUR) if s["traded_until"] is not None else self.now() // HOUR * HOUR + HOUR
            for t in range(first, stop, HOUR):
                if s["zero_funding"]:
                    rows.append({"timestamp": iso(t), "fundingRate": "@0E-18@", "relativeFundingRate": "@0E-18@"})
                else:
                    absolute, relative = kr_funding(t // HOUR)
                    rows.append({"timestamp": iso(t), "fundingRate": absolute, "relativeFundingRate": relative})
        raw = json.dumps({"result": "success", "serverTime": self.server_time(), "rates": rows}).replace('"@0E-18@"', "0E-18")
        return self.ok(None, headers, raw)

    def candle(self, symbol, s, tick, t, step):
        end = s["traded_until"]
        traded = end is None or (t < end and end != s["opening"])  # traded_until == opening: never traded
        if tick == "trade" and not traded:  # flat after the last trade, at the last traded close
            c = f"{kr_close((end - 1) // step * step, step):.1f}"
            return {"time": t, "open": c, "high": c, "low": c, "close": c, "volume": "0"}
        o, c = kr_close(t - step, step), kr_close(t, step)
        hi, lo = max(o, c) + 0.5, min(o, c) - 0.5
        if tick == "trade":
            # every 7th minute has no trade; a day or an hour that overlaps the trading time has some
            vol = "0" if step == MIN and (t // MIN) % 7 == 0 else "1.5"
            return {"time": t, "open": f"{o:.1f}", "high": f"{hi:.1f}", "low": f"{lo:.1f}", "close": f"{c:.1f}", "volume": vol}
        fmt = "{:.10f}" if tick == "mark" else "{:.2f}"
        return {"time": t, "open": fmt.format(o), "high": fmt.format(hi), "low": fmt.format(lo), "close": fmt.format(c), "volume": "0"}

    def candles(self, tick, symbol, resolution, p, headers):
        step = {"1m": MIN, "1h": HOUR, "1d": DAY}.get(resolution)
        if step is None or tick not in ("trade", "mark", "spot"):
            return 400, {"content-type": "text/plain"}, b"Invalid resolution"
        s = self.symbols.get(symbol)
        if s is None:
            return self.ok({"candles": [], "more_candles": False}, headers)
        lo = max(venues.ceil_to(int(p["from"]) * 1000, step), s["opening"] // step * step)
        hi = min(int(p["to"]) * 1000, self.now() // step * step)  # the still-open candle is served too
        stamps = range(lo, hi + 1, step) if lo <= hi else range(0)
        rows = [self.candle(symbol, s, tick, t, step) for t in stamps[:2000]]
        return self.ok({"candles": rows, "more_candles": len(stamps) > 2000}, headers)

    def analytics(self, symbol, kind, p, headers):
        s = self.symbols.get(symbol)
        if s is None or kind not in ("open-interest", "liquidation-volume"):
            return 404, {"content-type": "text/plain"}, b"Not Found"
        interval = int(p["interval"])
        now_s = self.now() // 1000
        to = min(int(p["to"]), now_s) if "to" in p else now_s
        start = venues.ceil_to(int(p["since"]), interval)
        if kind == "open-interest":
            data_from = max(s["opening"], ms(2023, 3, 7, 11)) // 1000
        else:
            data_from = s["liq_from"] // 1000
        first = max(start, venues.ceil_to(data_from, interval))
        window_end = start + 2000 * interval
        stamps = list(range(first, min(window_end - 1, to) + 1, interval)) if first <= min(window_end - 1, to) else []
        more = max(first, window_end) <= to
        if kind == "open-interest":
            data = [kr_oi(t, interval) for t in stamps]
        else:
            data = [kr_liq(t, interval) for t in stamps]
        return self.ok({"result": {"timestamp": stamps, "data": data, "more": more}, "errors": []}, headers)


# ---------------------------------------------------------------- the network


class FakeNet:
    def __init__(self, clock, root_getter):
        self.lock = threading.Lock()
        self.calls = []  # (method, url)
        self.forced = []  # [match(url) -> bool, response, times left]
        self.bybit = FakeBybit(clock, root_getter)
        self.okx = FakeOkx(clock, root_getter)
        self.kraken = FakeKraken(clock, root_getter)

    def force(self, match, response, times=1):
        """The next `times` requests whose URL contains match (a string) get response: a (status,
        headers, body) tuple or an exception to raise."""
        self.forced.append([match, response, times])

    def take_forced(self, url):
        with self.lock:
            for item in self.forced:
                if item[2] > 0 and item[0] in url:
                    item[2] -= 1
                    return item[1]
        return None

    def count(self, part):
        return sum(part in url for _, url in self.calls)

    def transport(self, method, url, headers, timeout, sink=None):
        parts = urllib.parse.urlsplit(url)
        params = dict(urllib.parse.parse_qsl(parts.query))
        with self.lock:
            self.calls.append((method, url))
        forced = self.take_forced(url)
        if isinstance(forced, Exception):
            raise forced
        if forced is not None:
            status, got, body = forced
        elif parts.netloc == "api.bybit.com":
            status, got, body = self.bybit.handle(parts.path, params, headers)
        elif parts.netloc == "www.okx.com":
            status, got, body = self.okx.api(parts.path, params)
        elif parts.netloc == "static.okx.com":
            status, got, body = self.okx.static(method, parts.path)
        elif parts.netloc == "futures.kraken.com":
            status, got, body = self.kraken.handle(parts.path, params, headers)
        else:
            raise venues.NetError(f"no such host in the fake network: {parts.netloc}")
        if sink is not None and status == 200 and method == "GET":
            for i in range(0, len(body), 1000):
                sink(body[i:i + 1000])
            return status, got, b""
        return status, got, body


class VenuesCase(unittest.TestCase):
    """venues.py with ROOT in a temporary folder, the fake clock and the fake network.

    VENUES_IN_PLAY: the venue names venues.VENUES holds during the test. The Bybit, OKX and core cases
    were written when VENUES was ("bybit", "okx") and one of them asserts that every name in it is
    complete after `fetch bybit okx`; they keep that two-venue world. The Kraken cases (tests/test_kraken.py)
    set None: the real VENUES ("bybit", "okx", "kraken")."""

    VENUES_IN_PLAY = ("bybit", "okx")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "archive"
        self.root.mkdir()
        self.clock = FakeClock(NOW)
        self.net = FakeNet(self.clock, lambda: self.root)
        self.disk = FakeDisk()  # plenty of room unless a test says otherwise (the real tmpfs is far below 10 % + 20 GB)
        patches = [
            ("ROOT", self.root), ("CLOCK", self.clock), ("transport", self.net.transport), ("BYBIT_WORKERS", 2),
            ("RESERVE", venues.ReserveGuard(statvfs=self.disk)),
        ]
        if self.VENUES_IN_PLAY is not None:
            patches.append(("VENUES", self.VENUES_IN_PLAY))
        for name, value in patches:
            patcher = mock.patch.object(venues, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        venues._PARENTS_OK.clear()
        self.addCleanup(venues._PARENTS_OK.clear)

    def manifest(self, venue, dataset):
        return [json.loads(line) for line in (self.root / "manifests" / f"{venue}-{dataset}.jsonl").read_text().splitlines()]

    def ledger(self, venue, dataset):
        path = self.root / "manifests" / f"{venue}-{dataset}.done.jsonl"
        rows = {}
        for line in path.read_text().splitlines():
            rec = json.loads(line)
            rows[rec["key"]] = rec
        return rows

    def lines(self, key):
        with gzip.open(self.root / key, "rt") as f:
            return f.read().splitlines()
