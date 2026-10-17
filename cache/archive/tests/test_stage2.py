"""Tests of mirror.py's stage 2 (Phase 12-13 plan, Q4 and Q17) against a fake archive and a fake public
fapi in memory (no network) and a temporary ROOT: the symbol selection, the date ranges, the manifest and
its summary, the fetch, and the sync's forward extension."""

import calendar
import datetime as dt
import io
import json
import logging
import re
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mirror  # noqa: E402
from tests.test_mirror import LM1, FakeArchive, sha  # noqa: E402

mirror.log.addHandler(logging.NullHandler())

CJK = "币安人生USDT"  # a perpetual Binance lists under its Chinese name (seen 2026-10-16)
TODAY = dt.date(2026, 10, 16)  # window 2025-10 .. 2026-09
UM = "data/futures/um/"


def agg_m(symbol, month):
    return f"{UM}monthly/aggTrades/{symbol}/{symbol}-aggTrades-{month}.zip"


def agg_d(symbol, day):
    return f"{UM}daily/aggTrades/{symbol}/{symbol}-aggTrades-{day}.zip"


def metrics(symbol, day):
    return f"{UM}daily/metrics/{symbol}/{symbol}-metrics-{day}.zip"


def depth(symbol, day):
    return f"{UM}daily/bookDepth/{symbol}/{symbol}-bookDepth-{day}.zip"


def gmtime_at(*when):
    return time.gmtime(calendar.timegm((*when, 0)))


def universe():
    """exchangeInfo and ticker/24hr: S00USDT..S94USDT with volumes 1..95 million, the CJK perpetual on top
    (200 million), and rows the rule must leave out although their volumes are the largest."""
    symbols = [{"symbol": f"S{i:02d}USDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"} for i in range(95)]
    tickers = [{"symbol": f"S{i:02d}USDT", "quoteVolume": f"{i + 1}000000.5", "closeTime": 1792100000000 + i} for i in range(95)]
    symbols.append({"symbol": CJK, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"})
    tickers.append({"symbol": CJK, "quoteVolume": "200000000", "closeTime": 1792100000500})
    for symbol, status, contract, quote in (
        ("TSLAUSDT", "TRADING", "TRADIFI_PERPETUAL", "USDT"),
        ("GONEUSDT", "SETTLING", "PERPETUAL", "USDT"),
        ("BTCUSDT_261225", "TRADING", "CURRENT_QUARTER", "USDT"),
        ("ETHBTC", "TRADING", "PERPETUAL", "BTC"),
        ("badusdt", "TRADING", "PERPETUAL", "USDT"),
    ):
        symbols.append({"symbol": symbol, "status": status, "contractType": contract, "quoteAsset": quote})
        tickers.append({"symbol": symbol, "quoteVolume": "9000000000000", "closeTime": 1792100000000})
    symbols.append({"symbol": "ZEROUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"})
    tickers.append({"symbol": "ZEROUSDT", "quoteVolume": "0", "closeTime": 1792100000000})
    symbols.append({"symbol": "NOTICKUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"})
    tickers.append({"symbol": "GHOSTUSDT", "quoteVolume": "9000000000000", "closeTime": 1792100000000})
    return {"serverTime": 1792100001000, "symbols": symbols}, tickers


TOP = [CJK] + [f"S{i:02d}USDT" for i in range(94, 65, -1)]
LOW = [f"S{i:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]
MID = [f"S{i + 32:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]
HIGH = [f"S{i + 64:02d}USDT" for i in (1, 4, 8, 11, 14, 17, 20, 24, 27, 30)]

# the window of TODAY: what must be in the manifest and what must not
IN_WINDOW = [
    agg_m(CJK, "2025-10"), agg_m(CJK, "2026-09"), agg_m("S94USDT", "2026-09"),
    agg_d("S94USDT", "2025-10-10"),  # a crash day of a top symbol without its monthly file of that month
    agg_d("S00USDT", "2022-05-10"),  # crash days: every symbol folder, selected or not
    agg_d("OLDUSDT", "2020-03-12"),  # delisted
    agg_d("BTCUSDT_220624", "2022-05-11"),  # dated
    metrics("S94USDT", "2025-10-01"), metrics("S94USDT", "2026-09-30"),
    metrics("OLDUSDT", "2025-12-01"),  # a perpetual delisted inside the window (survivorship)
    depth("S01USDT", "2023-01-01"), depth("S01USDT", "2026-09-30"),
]
OUT_OF_WINDOW = [
    agg_m(CJK, "2025-09"), agg_m("S94USDT", "2026-10"),  # before and after the 12 months
    agg_m("S00USDT", "2026-09"),  # not a top symbol
    f"{UM}monthly/aggTrades/S94USDT/part-00000.zip",  # not an exact name
    f"{UM}monthly/aggTrades/S94USDT/S94USDT-aggTrades-2026-09-x.zip",
    agg_d(CJK, "2025-10-10"),  # its monthly file of 2025-10 is in the manifest
    agg_d("S00USDT", "2022-05-13"), agg_d("OLDUSDT", "2020-03-14"),  # not crash days
    agg_d("S94USDT", "2026-09-15"),  # its monthly file is out: no daily files of that month
    f"{UM}daily/aggTrades/__HIVE_DEFAULT_PARTITION__/__HIVE_DEFAULT_PARTITION__-aggTrades-2022-05-10.zip",
    metrics("S94USDT", "2025-09-30"), metrics("S94USDT", "2026-10-01"),
    metrics("BTCUSDT_251226", "2026-01-01"),  # a dated contract is not a perpetual
    depth("S01USDT", "2022-12-31"), depth("S01USDT", "2026-10-01"),
    depth("S00USDT", "2024-01-01"), depth(CJK, "2024-01-01"),  # not bookDepth picks
]


class FakeArchive2(FakeArchive):
    """FakeArchive plus the S3 marker, the .CHECKSUM keys in listings, percent-encoded download URLs,
    and the public fapi host."""

    def __init__(self):
        super().__init__()
        info, tickers = universe()
        self.fapi = {
            "/fapi/v1/exchangeInfo": json.dumps(info).encode(),
            "/fapi/v1/ticker/24hr": json.dumps(tickers).encode(),
        }
        self.fapi_gets = []

    def s3_list(self, prefix, delimiter="/", start_after=""):
        self.listed.append(prefix)
        keys = {}
        for key, (data, lm) in self.objects.items():
            keys[key] = (len(data), lm)
            if isinstance(self.checksums.get(key), bytes):
                keys[key + ".CHECKSUM"] = (len(self.checksums[key]), lm)
        prefixes, objects = set(), []
        for key, (size, lm) in keys.items():
            if key.startswith(prefix) and key > start_after:
                rest = key[len(prefix):]
                if delimiter in rest:
                    prefixes.add(prefix + rest.split(delimiter)[0] + delimiter)
                else:
                    objects.append((key, size, lm))
        return sorted(prefixes), sorted(objects)

    def urlopen(self, req, timeout=None):
        url = req.full_url
        assert url.isascii(), url  # http.client sends no other request line
        if url.startswith(mirror.FAPI_URL):
            path = url.removeprefix(mirror.FAPI_URL)
            self.fapi_gets.append(path)
            body = self.fapi.get(path, 404)
            if isinstance(body, int):
                self.errors.append(urllib.error.HTTPError(url, body, "fake", {}, io.BytesIO()))
                raise self.errors[-1]
            return io.BytesIO(body)
        self.gets.append(url)
        path = urllib.parse.unquote(url.removeprefix(mirror.GET_URL))
        if path.endswith(".CHECKSUM"):
            body = self.checksums.get(path.removesuffix(".CHECKSUM"), 404)
        else:
            body = self.served.get(path, self.objects.get(path, (404,))[0])
        if body is None or isinstance(body, int):
            self.errors.append(urllib.error.HTTPError(url, body or 404, "fake", {}, io.BytesIO()))
            raise self.errors[-1]
        return io.BytesIO(body)


class Stage2Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "archive"
        self.root.mkdir()
        self.net = FakeArchive2()
        self.addCleanup(lambda: [error.close() for error in self.net.errors])
        for target, name, value in (
            (mirror, "ROOT", self.root),
            (mirror, "s3_list", self.net.s3_list),
            (mirror.urllib.request, "urlopen", self.net.urlopen),
            (mirror.time, "sleep", lambda seconds: None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def publish(self, keys):
        for key in keys:
            self.net.publish(key, f"zip of {key}".encode())

    def manifest_keys(self):
        return [key for key, _, _ in mirror.read_manifest("2")]

    def summary(self):
        return json.loads((self.root / "manifests" / "stage2.summary.json").read_text())

    def complete(self):
        return self.root / "manifests" / "stage2.complete"

    def sync_at(self, *when):
        now = gmtime_at(*when)
        with mock.patch.object(mirror.time, "gmtime", lambda *args: now):
            mirror.sync()


class SelectionTests(unittest.TestCase):
    def test_universe_top_and_terciles(self):
        selection = mirror.select_symbols(*universe())
        self.assertEqual(selection["universe"], 96)
        self.assertEqual(selection["top"], TOP)
        self.assertEqual(selection["book_depth"], {"low": LOW, "mid": MID, "high": HIGH})
        self.assertEqual(len(selection["quote_volume_24h"]), 96)
        for left_out in ("TSLAUSDT", "GONEUSDT", "BTCUSDT_261225", "ETHBTC", "badusdt", "ZEROUSDT", "NOTICKUSDT", "GHOSTUSDT"):
            self.assertNotIn(left_out, selection["quote_volume_24h"])
        self.assertEqual(selection["tercile_quote_volume"]["low"], [1000000.5, 32000000.5])
        self.assertEqual(selection["tercile_quote_volume"]["high"], [65000000.5, 200000000.0])

    def test_ties_by_name_and_small_terciles(self):
        info = {"symbols": [{"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDC"} for s in "CBA"]}
        tickers = [{"symbol": s, "quoteVolume": "5"} for s in "CBA"]
        selection = mirror.select_symbols(info, tickers)
        self.assertEqual(selection["top"], ["A", "B", "C"])
        self.assertEqual(selection["book_depth"], {"low": ["C"], "mid": ["B"], "high": ["A"]})

    def test_spaced_takes_the_middle_of_equal_slices(self):
        self.assertEqual(mirror.spaced(list(range(32)), 10), [1, 4, 8, 11, 14, 17, 20, 24, 27, 30])
        self.assertEqual(mirror.spaced(list(range(30)), 10), [1, 4, 7, 10, 13, 16, 19, 22, 25, 28])
        self.assertEqual(mirror.spaced([1, 2, 3], 10), [1, 2, 3])


class DateTests(unittest.TestCase):
    def test_window_is_the_last_12_complete_months_before_the_list_date(self):
        self.assertEqual(mirror.stage2_window(dt.date(2026, 10, 16)), ("2025-10", "2026-09"))
        self.assertEqual(mirror.stage2_window(dt.date(2026, 10, 1)), ("2025-10", "2026-09"))
        self.assertEqual(mirror.stage2_window(dt.date(2026, 9, 30)), ("2025-09", "2026-08"))
        self.assertEqual(mirror.stage2_window(dt.date(2026, 1, 31)), ("2025-01", "2025-12"))
        self.assertEqual(mirror.stage2_window(dt.date(2026, 3, 1)), ("2025-03", "2026-02"))

    def test_month_helpers(self):
        self.assertEqual(mirror.month_add("2026-01", -1), "2025-12")
        self.assertEqual(mirror.month_add("2025-12", 1), "2026-01")
        self.assertEqual(mirror.month_add("2026-09", -11), "2025-10")
        self.assertEqual(mirror.months_from("2025-11", "2026-02"), ["2025-11", "2025-12", "2026-01", "2026-02"])
        self.assertEqual(mirror.months_from("2026-03", "2026-02"), [])
        self.assertEqual(mirror.month_end("2024-02"), dt.date(2024, 2, 29))
        self.assertEqual(mirror.month_end("2026-12"), dt.date(2026, 12, 31))
        self.assertEqual(mirror.date_of(agg_m(CJK, "2026-09")), "2026-09")
        self.assertEqual(mirror.date_of(metrics("S01USDT", "2026-09-30")), "2026-09-30")

    def test_crash_days_of_the_plan_and_q17(self):
        self.assertEqual(len(mirror.CRASH_DAYS), 15)
        for day in ("2020-03-12", "2020-03-13", "2021-05-19", "2025-10-10", "2025-10-11", "2021-12-04", "2022-05-09",
                    "2022-05-12", "2022-06-13", "2022-11-08", "2022-11-10", "2024-08-05"):
            self.assertIn(day, mirror.CRASH_DAYS)
        self.assertEqual(list(mirror.CRASH_DAYS), sorted(mirror.CRASH_DAYS))


class ManifestTests(Stage2Case):
    def test_list_writes_the_window_and_the_selection(self):
        self.publish(IN_WINDOW + OUT_OF_WINDOW)
        with self.assertLogs("mirror", "INFO") as logs:
            mirror.build_manifest2(TODAY)
        self.assertEqual(self.manifest_keys(), sorted(IN_WINDOW))
        self.assertEqual(self.net.fapi_gets, ["/fapi/v1/exchangeInfo", "/fapi/v1/ticker/24hr"])
        self.assertEqual(self.net.gets, [])  # listing only
        self.assertTrue(any("__HIVE_DEFAULT_PARTITION__" in line for line in logs.output))
        summary = self.summary()
        data = (self.root / "manifests" / "stage2.tsv").read_bytes()
        self.assertEqual(summary["stage"], "2")
        self.assertEqual(summary["rows"], len(IN_WINDOW))
        self.assertEqual(summary["sha256"], sha(data))
        self.assertEqual(summary["list_date"], "2026-10-16")
        self.assertEqual(summary["window"], {"first_month": "2025-10", "last_month": "2026-09"})
        self.assertEqual(summary["through"], "2026-09-30")
        self.assertEqual(summary["book_depth_from"], "2023-01-01")
        self.assertEqual(summary["crash_days"], list(mirror.CRASH_DAYS))
        parts = summary["parts"]
        self.assertEqual({name: (p["files"], p["symbols"]) for name, p in parts.items()}, {
            "aggTrades crash days": (4, 4),
            "aggTrades monthly": (3, 2),
            "bookDepth daily": (2, 1),
            "metrics daily": (3, 2),
        })
        self.assertEqual((parts["bookDepth daily"]["first"], parts["bookDepth daily"]["last"]), ("2023-01-01", "2026-09-30"))
        selection = summary["selection"]
        self.assertEqual(selection["top"], TOP)
        self.assertEqual(selection["book_depth"], {"low": LOW, "mid": MID, "high": HIGH})
        self.assertEqual(selection["server_time_ms"], 1792100001000)
        self.assertEqual(selection["ticker_close_time_ms"], 1792100000500)
        self.assertEqual(selection["sources"]["ticker_24hr"]["sha256"], sha(self.net.fapi["/fapi/v1/ticker/24hr"]))
        self.assertEqual(selection["sources"]["exchangeInfo"]["sha256"], sha(self.net.fapi["/fapi/v1/exchangeInfo"]))

    def test_selection_is_reproducible_from_the_summary_alone(self):
        self.publish(IN_WINDOW)
        mirror.build_manifest2(TODAY)
        selection = self.summary()["selection"]
        volumes = selection["quote_volume_24h"]
        info = {"symbols": [{"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT"} for s in volumes]}
        again = mirror.select_symbols(info, [{"symbol": s, "quoteVolume": repr(v)} for s, v in volumes.items()])
        self.assertEqual((again["top"], again["book_depth"]), (selection["top"], selection["book_depth"]))

    def test_month_whose_monthly_file_is_not_out_yet_uses_daily_files(self):
        today = dt.date(2026, 10, 2)  # window 2025-10 .. 2026-09; the 2026-09 monthly files are not out yet
        self.publish([
            agg_m("S94USDT", "2026-08"), agg_m(CJK, "2026-08"),
            agg_d("S94USDT", "2026-09-01"), agg_d("S94USDT", "2026-09-30"), agg_d("S94USDT", "2026-10-01"),
            agg_d(CJK, "2026-09-12"),
        ])
        mirror.build_manifest2(today)
        self.assertEqual(self.manifest_keys(), sorted([
            agg_d("S94USDT", "2026-09-01"), agg_d("S94USDT", "2026-09-30"), agg_d(CJK, "2026-09-12"),
            agg_m("S94USDT", "2026-08"), agg_m(CJK, "2026-08"),
        ]))
        self.assertEqual(self.summary()["parts"]["aggTrades daily (month without its monthly file yet)"]["files"], 3)
        self.assertIn(f"{UM}daily/aggTrades/S93USDT/S93USDT-aggTrades-2026-09-", self.net.listed)
        # months before the newest monthly file out are not listed day by day, even for a symbol without any
        self.assertEqual([p for p in self.net.listed if re.search(r"-aggTrades-202(5-\d\d|6-0[1-7])-$", p)], [])

    def test_fetch_downloads_and_verifies_the_manifest(self):
        self.publish(IN_WINDOW + OUT_OF_WINDOW)
        mirror.build_manifest2(TODAY)
        self.assertEqual(mirror.fetch("2"), {"ok": len(IN_WINDOW)})
        self.assertTrue(self.complete().exists())
        for key in IN_WINDOW:
            self.assertEqual((self.root / key).read_bytes(), f"zip of {key}".encode())
            self.assertEqual((self.root / (key + ".ok")).read_text(), f"{sha(f'zip of {key}'.encode())} {LM1}\n")
        self.assertIn(mirror.url_of(agg_m(CJK, "2025-10")), self.net.gets)
        for key in OUT_OF_WINDOW:
            self.assertFalse((self.root / key).exists(), key)
        self.net.gets.clear()
        self.assertEqual(mirror.fetch("2"), {"skip": len(IN_WINDOW)})
        self.assertEqual(self.net.gets, [])

    def test_fetch_failure_goes_to_retry_without_complete(self):
        self.publish(IN_WINDOW)
        self.net.served[metrics("S94USDT", "2025-10-01")] = b"x" * len(f"zip of {metrics('S94USDT', '2025-10-01')}")
        mirror.build_manifest2(TODAY)
        self.assertEqual(mirror.fetch("2"), {"ok": len(IN_WINDOW) - 1, "failed": 1})
        self.assertFalse(self.complete().exists())
        self.assertIn(metrics("S94USDT", "2025-10-01"), (self.root / "manifests" / "stage2.retry").read_text())

    def test_fetch_without_a_manifest_is_refused(self):
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("2")
        self.assertEqual((self.net.fapi_gets, self.net.listed, self.net.gets), ([], [], []))

    def test_rate_limited_selection_is_refused_and_not_repeated(self):
        self.net.fapi["/fapi/v1/exchangeInfo"] = 429
        with self.assertRaises(mirror.ManifestError):
            mirror.build_manifest2(TODAY)
        self.assertEqual(self.net.fapi_gets, ["/fapi/v1/exchangeInfo"])
        self.assertFalse((self.root / "manifests" / "stage2.tsv").exists())

    def test_too_small_a_universe_is_refused(self):
        info, tickers = universe()
        self.net.fapi["/fapi/v1/ticker/24hr"] = json.dumps(tickers[:20]).encode()
        with self.assertRaises(mirror.ManifestError):
            mirror.build_manifest2(TODAY)
        self.assertEqual(self.net.listed, [])

    def test_a_new_list_removes_stage2_complete(self):
        self.publish(IN_WINDOW)
        mirror.build_manifest2(TODAY)
        mirror.fetch("2")
        self.assertTrue(self.complete().exists())
        with self.assertLogs("mirror", "WARNING"):
            mirror.build_manifest2(TODAY)
        self.assertFalse(self.complete().exists())


class CommandTests(Stage2Case):
    def main(self, *args):
        now = gmtime_at(2026, 10, 16, 9, 0)
        with mock.patch.object(mirror.sys, "argv", ["mirror.py", *args]), \
                mock.patch.object(mirror.logging, "basicConfig"), \
                mock.patch.object(mirror.time, "gmtime", lambda *a: now), \
                warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)  # main() keeps its lock file open for its life
            mirror.main()

    def test_list_2_then_fetch_2(self):
        self.publish(IN_WINDOW)
        self.main("list", "2")
        self.assertEqual(self.manifest_keys(), sorted(IN_WINDOW))
        self.assertEqual(self.summary()["window"]["last_month"], "2026-09")
        self.assertEqual(self.net.gets, [])
        self.main("fetch", "2")
        self.assertTrue(self.complete().exists())

    def refusal(self, *args):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)  # the lock file is closed with the frame
            with self.assertRaises(SystemExit) as refused:
                self.main(*args)
        return str(refused.exception)

    def test_fetch_2_without_list_is_refused(self):
        self.assertIn("list 2", self.refusal("fetch", "2"))
        self.assertEqual((self.net.fapi_gets, self.net.listed, self.net.gets), ([], [], []))

    def test_unknown_stage_is_refused(self):
        self.assertIn("unknown stage", self.refusal("list", "3"))
        self.assertEqual((self.net.fapi_gets, self.net.listed), ([], []))


class SyncTests(Stage2Case):
    """The sync extends a completed stage 2 forward with the same symbols, and leaves any other alone."""

    NEW_DAYS = [
        agg_d(CJK, "2026-10-01"), agg_d(CJK, "2026-11-01"), agg_d("S94USDT", "2026-10-31"),  # months without monthly files
        metrics("S94USDT", "2026-10-01"), metrics("S94USDT", "2026-11-01"),
        metrics("NEWUSDT", "2026-10-20"),  # a perpetual listed after the list date: metrics take every perpetual
        depth("S01USDT", "2026-10-15"),
    ]
    NOT_TAKEN = [
        metrics("S94USDT", "2026-11-02"),  # today: after yesterday
        agg_m("S00USDT", "2026-10"), agg_d("S00USDT", "2026-11-01"), depth("S00USDT", "2026-10-15"),  # not selected
        agg_d("S00USDT", "2022-06-13"),  # a crash-day file that appears late: crash days are not listed again
    ]

    def completed_stage2(self):
        self.publish(IN_WINDOW)
        mirror.build_manifest2(TODAY)
        mirror.fetch("2")
        self.assertTrue(self.complete().exists())
        # the market has changed since: a selection now would differ, and any fapi request fails
        info, tickers = universe()
        for t in tickers:
            if t["symbol"] == "S00USDT":
                t["quoteVolume"] = "900000000"
        self.net.fapi = {"/fapi/v1/ticker/24hr": json.dumps(tickers).encode()}
        self.net.fapi_gets.clear()

    def test_sync_extends_the_same_selection_to_yesterday(self):
        self.completed_stage2()
        before = self.summary()
        self.publish(self.NEW_DAYS + self.NOT_TAKEN)
        self.net.listed.clear()
        self.sync_at(2026, 11, 2, 15, 30)
        self.assertEqual(self.net.fapi_gets, [])
        self.assertEqual(self.manifest_keys(), sorted(IN_WINDOW + self.NEW_DAYS))
        after = self.summary()
        for field in ("selection", "window", "list_date", "listed_at", "crash_days", "book_depth_from"):
            self.assertEqual(after[field], before[field], field)
        self.assertEqual(after["through"], "2026-11-01")
        self.assertIn("extended_at", after)
        self.assertEqual(after["rows"], len(IN_WINDOW) + len(self.NEW_DAYS))
        self.assertNotIn(f"{UM}daily/aggTrades/", self.net.listed)  # the crash days are carried over
        self.assertEqual([p for p in self.net.listed if re.search(r"-aggTrades-20(20|21|22|24|25)-", p)], [])
        for key in self.NEW_DAYS:
            self.assertTrue((self.root / key).exists(), key)
        for key in self.NOT_TAKEN:
            self.assertFalse((self.root / key).exists(), key)
        self.assertTrue(self.complete().exists())

    def test_sync_swaps_the_daily_files_for_the_monthly_file_when_it_is_out(self):
        self.completed_stage2()
        self.publish(self.NEW_DAYS)
        self.sync_at(2026, 11, 2, 15, 30)
        self.publish([agg_m(CJK, "2026-10"), agg_d(CJK, "2026-11-04")])
        self.sync_at(2026, 11, 5, 15, 30)
        keys = self.manifest_keys()
        self.assertIn(agg_m(CJK, "2026-10"), keys)
        self.assertNotIn(agg_d(CJK, "2026-10-01"), keys)
        self.assertIn(agg_d(CJK, "2026-11-01"), keys)
        self.assertIn(agg_d(CJK, "2026-11-04"), keys)
        self.assertIn(agg_d("S94USDT", "2026-10-31"), keys)  # its monthly file is not out yet
        self.assertTrue((self.root / agg_m(CJK, "2026-10")).exists())
        self.assertFalse((self.root / agg_d(CJK, "2026-10-01")).exists())  # dropped once the monthly verified
        self.assertTrue((self.root / agg_d(CJK, "2026-11-01")).exists())
        self.assertEqual(self.summary()["through"], "2026-11-04")

    def test_sync_leaves_a_listed_but_unfetched_stage2_alone(self):
        self.publish(IN_WINDOW)
        mirror.build_manifest2(TODAY)
        data = (self.root / "manifests" / "stage2.tsv").read_bytes()
        self.publish(self.NEW_DAYS)
        self.net.listed.clear()
        self.sync_at(2026, 11, 2, 15, 30)
        self.assertEqual((self.root / "manifests" / "stage2.tsv").read_bytes(), data)
        self.assertEqual(self.net.gets, [])
        self.assertEqual([p for p in self.net.listed if "/aggTrades/" in p or "/metrics/" in p or "/bookDepth/" in p], [])
        self.assertFalse(self.complete().exists())

    def test_sync_refuses_a_changed_manifest_or_summary(self):
        self.completed_stage2()
        tsv = self.root / "manifests" / "stage2.tsv"
        with open(tsv, "a", encoding="utf-8") as f:
            f.write(f"{agg_m('S00USDT', '2026-09')}\t1\t{LM1}\n")
        self.net.gets.clear()
        with self.assertRaises(mirror.ManifestError):
            self.sync_at(2026, 11, 2, 15, 30)
        self.assertEqual(self.net.gets, [])
        self.net.fapi = FakeArchive2().fapi
        mirror.build_manifest2(TODAY)  # a fresh, matching manifest ...
        mirror.fetch("2")
        summary = self.summary()
        summary["selection"]["top"] = ["../../../etc"]  # ... whose summary names a path, not a symbol
        (self.root / "manifests" / "stage2.summary.json").write_text(json.dumps(summary))
        self.net.gets.clear()
        with self.assertRaises(mirror.ManifestError):
            self.sync_at(2026, 11, 2, 15, 30)
        self.assertEqual(self.net.gets, [])


if __name__ == "__main__":
    unittest.main()
