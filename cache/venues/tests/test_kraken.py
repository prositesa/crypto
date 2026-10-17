"""Kraken through the fake futures.kraken.com: the universe (live and ?expired=true, the 13-category crypto
allow-list, the symbol shape, the sticky top set), the dataset scopes, the three answer shapes and the
four REST error shapes, paging (more_candles, 2000 buckets, the empty-window step), the time units
(analytics SECONDS, candles ms, funding ISO; every file in ms), the delisted cut and stage order, the
month seal, strikes (429, 403, 1015, apiLimitExceeded), safe_path, venues.enabled and the start script."""

import contextlib
import fcntl
import gzip
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import venues
from tests.fakes import GB, HOUR, MIN, NOW, FakeClock, FakeDisk, VenuesCase, kr_funding, kr_liq, kr_oi, ms, secs, statvfs_of
from tests.test_start_venues import FAKE_APP, SCRIPT

HERE = Path(__file__).resolve().parent.parent
ALL = ["PF_DEADUSD", "PF_ETHUSD", "PF_MATICUSD", "PF_RAVEUSD", "PF_TSLAXUSD", "PF_USDTUSD", "PF_WIFUSD", "PF_XBTUSD"]
MATIC_TRADED_UNTIL = ms(2026, 9, 2, 1, 0, 30)


def matic_cut():
    last = max(t for t in range(ms(2026, 9, 2), MATIC_TRADED_UNTIL, MIN) if (t // MIN) % 7)
    return last + MIN


def body(obj):
    return json.dumps(obj).encode()


class KrakenCase(VenuesCase):
    VENUES_IN_PLAY = None  # the real VENUES: bybit, okx, kraken

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(venues, "KRAKEN_TOP", 2)
        patcher.start()
        self.addCleanup(patcher.stop)
        k = self.net.kraken
        k.add("PF_XBTUSD", ms(2026, 9, 29, 13, 15, 36), "Layer 1", volume=473781710.68)
        k.add("PF_ETHUSD", ms(2026, 10, 14, 9), "Layer 1", volume=169214540.38)
        k.add("PF_WIFUSD", ms(2026, 10, 13), "Community", volume=2921101.99)
        k.add("PF_USDTUSD", ms(2026, 10, 12), "Stablecoin", volume=10012.69)
        k.add("PF_TSLAXUSD", ms(2026, 10, 14), "xStocks", volume=968890.99)
        k.add("PF_RAVEUSD", ms(2026, 9, 30, 10), "DeFi", expired=True, traded_until=ms(2026, 10, 3, 12, 0, 30), zero_funding=True)
        k.add("PF_MATICUSD", ms(2026, 8, 31, 22), "Layer 2", expired=True, traded_until=MATIC_TRADED_UNTIL, funding=False)
        k.add("PF_DEADUSD", ms(2026, 9, 10), "Meme", expired=True, traded_until=ms(2026, 9, 10), funding=False)
        k.others += [
            {"symbol": "FF_XBTUSD_261030", "type": "flexible_futures", "openingDate": "2026-09-18T08:00:56Z", "category": "Layer 1", "isExpired": False},
            {"symbol": "PI_XBTUSD", "type": "futures_inverse", "openingDate": "2018-08-31T00:00:00Z", "isExpired": False},
            {"symbol": "PF_BAD/../USD", "type": "flexible_futures", "openingDate": "2026-09-01T00:00:00Z", "category": "DeFi", "isExpired": False},
            {"symbol": "PF_ETHUSD", "type": "flexible_futures", "openingDate": "2022-03-22T13:18:45Z", "category": "Layer 1", "isExpired": True},
            {"symbol": "FI_XBTUSD_250926", "type": "futures_inverse", "openingDate": "2025-06-01T00:00:00Z", "isExpired": True},
        ]

    def fetch(self):
        return venues.run_venues(["kraken"], "fetch")["kraken"]

    def list(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return venues.run_venue(venues.Ctx(), "kraken", "list")

    def universe(self):
        return json.loads((self.root / "manifests" / "kraken-universe.json").read_text())

    def symbols_of(self, dataset):
        return sorted({r["symbol"] for r in self.manifest("kraken", dataset)})

    def data_calls(self, part=""):
        """Kraken calls made after the manifests were written (the fetch, not the universe step)."""
        return [(path, p) for path, p, existed in self.net.kraken.calls if existed and part in path]

    def candle_line(self, symbol, tick, t, volume=True):
        c = self.net.kraken.candle(symbol, self.net.kraken.symbols[symbol], tick, t, MIN)
        return ",".join([str(t), c["open"], c["high"], c["low"], c["close"]] + ([c["volume"]] if volume else []))

    def dataset(self, name):
        return next(ds for ds in venues.KRAKEN_DATASETS if ds.name == name)


class Universe(KrakenCase):
    def test_live_and_expired_pf_with_snapshots_categories_cuts_and_state(self):
        with self.assertLogs(venues.log, "INFO") as logs:
            self.assertTrue(self.list())
        universe = self.universe()
        self.assertEqual(sorted(universe), ALL)  # FF_, PI_, FI_ and the odd symbol are not perpetual PF_
        self.assertTrue(any("PF_BAD/../USD" in line and "refused" in line for line in logs.output))
        self.assertEqual(universe["PF_ETHUSD"], {"status": "live", "opening": ms(2026, 10, 14, 9), "category": "Layer 1", "top": True})
        self.assertEqual(universe["PF_XBTUSD"]["opening"], ms(2026, 9, 29, 13, 15, 36))
        self.assertEqual([s for s in ALL if universe[s]["top"]], ["PF_ETHUSD", "PF_XBTUSD"])  # top 2 here, by volumeQuote
        self.assertEqual({s: universe[s]["status"] for s in ("PF_RAVEUSD", "PF_MATICUSD", "PF_DEADUSD")}, dict.fromkeys(("PF_RAVEUSD", "PF_MATICUSD", "PF_DEADUSD"), "delisted"))
        self.assertEqual(universe["PF_RAVEUSD"]["cut"], ms(2026, 10, 3, 13))  # the last funding row (12:00) + 1 h
        self.assertEqual(universe["PF_MATICUSD"]["cut"], matic_cut())  # no funding row: after the last minute with volume
        self.assertEqual(universe["PF_DEADUSD"]["cut"], -1)  # never traded
        calls = [(path, p) for path, p, _ in self.net.kraken.calls if path.endswith("/instruments")]
        self.assertEqual([p for _, p in calls], [{}, {"expired": "true"}])
        self.assertEqual(self.net.count("/derivatives/api/v3/tickers"), 1)
        for label, inside in (("live", "PF_XBTUSD"), ("expired", "PF_RAVEUSD")):
            snap = self.root / "kraken" / "instruments" / "ALL" / f"instruments-{label}-2026-10-16.json.gz"
            rows = json.loads(gzip.decompress(snap.read_bytes()))["list"]
            self.assertIn(inside, [r["symbol"] for r in rows])
        state = json.loads((self.root / "manifests" / "kraken-state.json").read_text())
        self.assertEqual(state["liq1m_from"], ms(2026, 10, 16))
        self.assertFalse((self.root / "kraken" / "klines_1m").exists())  # list writes manifests, no data

    def test_the_cut_probe_reads_daily_then_minute_candles_once(self):
        self.list()
        matic = [p for path, p, _ in self.net.kraken.calls if "/PF_MATICUSD/" in path]
        self.assertEqual(len(matic), 2)  # 1d over its life, then the minutes of its last traded day
        self.assertEqual(int(matic[1]["from"]) * 1000, ms(2026, 9, 2))
        self.net.kraken.calls.clear()
        self.list()  # cuts are kept: no probe again
        self.assertEqual([p for path, p, _ in self.net.kraken.calls if "/PF_MATICUSD/" in path or "symbol" in p], [])

    def test_the_top_set_is_sticky_and_grows(self):
        self.list()
        self.net.kraken.symbols["PF_WIFUSD"]["volume"] = 9e9
        self.net.kraken.symbols["PF_ETHUSD"]["volume"] = 1.0
        self.list()
        universe = self.universe()
        self.assertEqual([s for s in ALL if universe[s]["top"]], ["PF_ETHUSD", "PF_WIFUSD", "PF_XBTUSD"])
        self.assertEqual(self.symbols_of("mark_1m"), ["PF_ETHUSD", "PF_WIFUSD", "PF_XBTUSD"])

    def test_a_failed_ticker_read_keeps_the_top_set_only_when_one_exists(self):
        self.net.force("/tickers", (503, {}, b""), times=1000)
        with self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(self.list())  # first run: no top set to keep
        self.net.forced.clear()
        self.list()
        self.net.force("/tickers", (200, {}, body({"result": "error", "error": "marketUnavailable"})))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.list())
        self.assertTrue(any("top set stays" in line for line in logs.output))
        self.assertTrue(self.universe()["PF_XBTUSD"]["top"])


class Plan(KrakenCase):
    def test_dataset_scopes(self):
        self.list()
        self.assertEqual(self.symbols_of("funding_1h"), ["PF_ETHUSD", "PF_MATICUSD", "PF_RAVEUSD", "PF_TSLAXUSD", "PF_USDTUSD", "PF_WIFUSD", "PF_XBTUSD"])
        crypto = ["PF_ETHUSD", "PF_MATICUSD", "PF_RAVEUSD", "PF_WIFUSD", "PF_XBTUSD"]
        self.assertEqual(self.symbols_of("klines_1m"), crypto)
        self.assertEqual(self.symbols_of("oi_5m"), crypto)
        self.assertEqual(self.symbols_of("mark_1m"), ["PF_ETHUSD", "PF_XBTUSD"])
        self.assertEqual(self.symbols_of("index_1m"), ["PF_ETHUSD", "PF_USDTUSD", "PF_XBTUSD"])
        self.assertEqual(self.symbols_of("liqvol_1h"), ["PF_MATICUSD", "PF_RAVEUSD", "PF_WIFUSD"])
        self.assertEqual(self.symbols_of("liqvol_1m"), ["PF_ETHUSD", "PF_XBTUSD"])  # the others start today (first sync)
        xbt = [r for r in self.manifest("kraken", "klines_1m") if r["symbol"] == "PF_XBTUSD"]
        self.assertEqual(xbt[0], {"key": "kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-09.csv.gz", "symbol": "PF_XBTUSD", "start": ms(2026, 9, 29), "end": ms(2026, 10, 1), "kind": "m", "stage": "live"})
        self.assertEqual(len(xbt), 1 + 15)  # September, then Oct 1..15 (today is not complete)
        rave = [r for r in self.manifest("kraken", "klines_1m") if r["symbol"] == "PF_RAVEUSD"]
        self.assertEqual([r["stage"] for r in rave], ["delisted"] * 4)
        self.assertEqual(rave[-1]["end"], ms(2026, 10, 3, 13))
        summary = json.loads((self.root / "manifests" / "kraken-klines_1m.summary.json").read_text())
        self.assertEqual(summary["estimate"]["delisted_files"], 4 + 2)
        self.assertEqual(json.loads((self.root / "manifests" / "kraken-funding_1h.summary.json").read_text())["estimate"]["requests_to_do"], 7)

    def test_start_days_of_an_old_symbol(self):
        universe = {
            "PF_OLDUSD": {"status": "live", "opening": ms(2022, 3, 22, 14, 33, 15), "category": "DeFi", "top": False},
            "PF_USDCUSD": {"status": "live", "opening": ms(2023, 3, 11), "category": "Stablecoin", "top": False},
            "PF_EURUSD": {"status": "live", "opening": ms(2025, 4, 17), "category": "Forex", "top": True},
            "PF_GONEUSD": {"status": "delisted", "opening": ms(2026, 1, 5), "category": "AI", "top": False, "cut": None},
        }
        plans = venues.kraken_plans(universe, ms(2026, 10, 16, 17), ms(2026, 10, 1))

        def first(dataset, symbol):
            return min((r["start"] for r in plans[dataset] if r["symbol"] == symbol), default=None)

        self.assertEqual(first("klines_1m", "PF_OLDUSD"), ms(2022, 3, 22))  # the listing day
        self.assertEqual(first("oi_5m", "PF_OLDUSD"), ms(2023, 3, 7))  # open interest from 2023-03-07
        self.assertEqual(first("funding_1h", "PF_OLDUSD"), venues.KRAKEN_FUNDING_FROM)
        self.assertEqual(first("liqvol_1h", "PF_OLDUSD"), ms(2022, 3, 22))
        self.assertEqual(first("liqvol_1m", "PF_OLDUSD"), ms(2026, 10, 1))  # from the first sync on
        self.assertEqual(first("index_1m", "PF_USDCUSD"), ms(2023, 3, 11))  # the USDC/USD index
        self.assertIsNone(first("mark_1m", "PF_EURUSD"))  # top only counts for crypto
        self.assertIsNone(first("klines_1m", "PF_EURUSD"))
        self.assertEqual(first("funding_1h", "PF_EURUSD"), ms(2025, 10, 15))
        self.assertEqual([r for rows in plans.values() for r in rows if r["symbol"] == "PF_GONEUSD"], [])  # cut not known yet
        self.assertEqual(venues.KRAKEN_OI_FROM, ms(2023, 3, 7))
        self.assertEqual(venues.KRAKEN_FUNDING_FROM, ms(2025, 10, 15))


class Fetch(KrakenCase):
    def test_fetch_writes_complete_files_in_ms_and_marks_kraken_complete(self):
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())
        sep = self.lines("kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-09.csv.gz")
        self.assertEqual(sep[0], "open_time_ms,open,high,low,close,volume")
        self.assertEqual(len(sep) - 1, 645 + 1440)  # 13:15 Sep 29 .. 23:59 Sep 30
        self.assertEqual(sep[1], self.candle_line("PF_XBTUSD", "trade", ms(2026, 9, 29, 13, 15)))
        day = self.lines("kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-10-01.csv.gz")[1:]
        self.assertEqual([int(line.split(",")[0]) for line in day], list(range(ms(2026, 10, 1), ms(2026, 10, 2), MIN)))
        mark = self.lines("kraken/mark_1m/PF_XBTUSD/PF_XBTUSD-mark-1m-2026-10-01.csv.gz")
        self.assertEqual(mark[0], "open_time_ms,open,high,low,close")
        self.assertEqual(mark[2], self.candle_line("PF_XBTUSD", "mark", ms(2026, 10, 1, 0, 1), volume=False))
        index = self.lines("kraken/index_1m/PF_USDTUSD/PF_USDTUSD-index-1m-2026-10-12.csv.gz")
        self.assertEqual(len(index) - 1, 1440)
        funding = self.lines("kraken/funding_1h/PF_XBTUSD/PF_XBTUSD-funding-1h-2026-09.csv.gz")
        self.assertEqual(funding[0], "funding_time_ms,funding_rate_abs,funding_rate_rel")
        t = ms(2026, 9, 29, 14)
        absolute, relative = kr_funding(t // HOUR)
        self.assertEqual(funding[1], f"{t},{json.dumps(absolute)},{json.dumps(relative)}")  # Kraken's number text kept
        self.assertEqual(len(funding) - 1, 10 + 24)
        oi = self.lines("kraken/oi_5m/PF_XBTUSD/PF_XBTUSD-oi-5m-2026-10-01.csv.gz")
        self.assertEqual(oi[0], "timestamp_ms,oi_open,oi_high,oi_low,oi_close")
        self.assertEqual(len(oi) - 1, 288)
        sec = ms(2026, 10, 1) // 1000
        self.assertEqual(oi[1], ",".join([str(sec * 1000)] + kr_oi(sec, 300)))  # seconds in the answer, ms in the file
        liq = self.lines("kraken/liqvol_1m/PF_XBTUSD/PF_XBTUSD-liqvol-1m-2026-10-01.csv.gz")
        self.assertEqual(liq[0], "timestamp_ms,liquidation_volume")
        self.assertEqual(liq[1:6], [f"{(sec + 60 * i) * 1000},{kr_liq(sec + 60 * i, 60)}" for i in range(5)])
        hourly = self.lines("kraken/liqvol_1h/PF_WIFUSD/PF_WIFUSD-liqvol-1h-2026-10-13.csv.gz")
        self.assertEqual(len(hourly) - 1, 24)
        ledger = self.ledger("kraken", "klines_1m")
        rec = ledger["kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-10-01.csv.gz"]
        self.assertEqual((rec["rows"], rec["first"], rec["last"]), (1440, ms(2026, 10, 1), ms(2026, 10, 2) - MIN))
        self.assertEqual(len(ledger), len(self.manifest("kraken", "klines_1m")))
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_funding_costs_one_call_per_symbol_and_requests_follow_the_manifests(self):
        self.fetch()
        funding = [p["symbol"] for _, p in self.data_calls("historical-funding-rates")]
        self.assertEqual(sorted(funding), ["PF_ETHUSD", "PF_MATICUSD", "PF_RAVEUSD", "PF_TSLAXUSD", "PF_USDTUSD", "PF_WIFUSD", "PF_XBTUSD"])
        klines = [p for path, p in self.data_calls("/api/charts/v1/trade/")]
        self.assertEqual(len(klines), 2 + 15 + 2 + 3 + 4 + 2)  # XBT Sep needs two pages (2085 candles)
        self.assertTrue(all(existed for path, p, existed in self.net.kraken.calls if "/api/charts/v1/analytics/" in path))

    def test_live_symbols_first_then_delisted_ones(self):
        self.fetch()
        calls = self.data_calls("/api/charts/v1/")
        live = [i for i, (path, _) in enumerate(calls) if any(f"/{s}/" in path for s in ("PF_XBTUSD", "PF_ETHUSD", "PF_WIFUSD", "PF_USDTUSD"))]
        gone = [i for i, (path, _) in enumerate(calls) if any(f"/{s}/" in path for s in ("PF_RAVEUSD", "PF_MATICUSD"))]
        self.assertTrue(live and gone)
        self.assertLess(max(live), min(gone))

    def test_delisted_files_end_at_the_cut(self):
        self.fetch()
        rave = self.lines("kraken/klines_1m/PF_RAVEUSD/PF_RAVEUSD-1m-2026-10-03.csv.gz")[1:]
        self.assertEqual(int(rave[-1].split(",")[0]), ms(2026, 10, 3, 12, 59))  # cut 13:00 from funding
        self.assertTrue(all(line.endswith(",0") for line in rave[-59:]))  # flat zero-volume minutes after the last trade
        self.assertFalse((self.root / "kraken/klines_1m/PF_RAVEUSD/PF_RAVEUSD-1m-2026-10-04.csv.gz").exists())
        matic = self.lines("kraken/klines_1m/PF_MATICUSD/PF_MATICUSD-1m-2026-09.csv.gz")[1:]
        self.assertEqual(int(matic[-1].split(",")[0]), matic_cut() - MIN)
        self.assertEqual(len(matic), (matic_cut() - ms(2026, 9, 1)) // MIN)
        self.assertFalse(list(self.root.glob("kraken/*/PF_DEADUSD")))
        zero = self.lines("kraken/funding_1h/PF_RAVEUSD/PF_RAVEUSD-funding-1h-2026-10-03.csv.gz")
        self.assertEqual(zero[1], f"{ms(2026, 10, 3)},0E-18,0E-18")  # Kraken's 0E-18 kept as written
        self.assertEqual(int(zero[-1].split(",")[0]), ms(2026, 10, 3, 12))

    def test_second_fetch_makes_no_request(self):
        self.fetch()
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])

    def test_sync_next_day_fetches_only_the_new_day(self):
        self.fetch()
        self.clock.set(secs(2026, 10, 17, 16))
        self.net.kraken.calls.clear()
        self.assertTrue(venues.run_venues(["kraken"], "sync")["kraken"])
        funding = sorted(p["symbol"] for _, p in self.data_calls("historical-funding-rates"))
        self.assertEqual(funding, ["PF_ETHUSD", "PF_TSLAXUSD", "PF_USDTUSD", "PF_WIFUSD", "PF_XBTUSD"])  # delisted ones are done
        charts = self.data_calls("/api/charts/v1/")
        self.assertTrue(charts)
        for path, p in charts:
            start = int(p.get("from", p.get("since"))) * 1000
            self.assertGreaterEqual(start, ms(2026, 10, 16), path)
        self.assertEqual(len(self.lines("kraken/klines_1m/PF_ETHUSD/PF_ETHUSD-1m-2026-10-16.csv.gz")) - 1, 1440)
        self.assertEqual(len(self.lines("kraken/liqvol_1m/PF_WIFUSD/PF_WIFUSD-liqvol-1m-2026-10-16.csv.gz")) - 1, 1440)  # 1m from the first sync on
        self.assertEqual(len([path for path, _, _ in self.net.kraken.calls if path.endswith("/instruments")]), 2)

    def test_new_month_is_sealed_from_daily_files(self):
        self.clock.set(secs(2026, 10, 31, 17))
        self.assertTrue(self.fetch())
        self.clock.set(secs(2026, 11, 1, 17))
        self.net.kraken.calls.clear()
        with self.assertLogs(venues.log, "INFO") as logs:
            self.assertTrue(venues.run_venues(["kraken"], "sync")["kraken"])
        xbt = [p for path, p in self.data_calls("/trade/PF_XBTUSD/")]
        self.assertEqual([int(p["from"]) * 1000 for p in xbt], [ms(2026, 10, 31)])  # only the missing day from REST
        october = self.lines("kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-10.csv.gz")[1:]
        self.assertEqual([int(line.split(",")[0]) for line in october], list(range(ms(2026, 10, 1), ms(2026, 11, 1), MIN)))
        self.assertEqual(list((self.root / "kraken/klines_1m/PF_XBTUSD").glob("*-2026-10-*.csv.gz")), [])
        self.assertTrue(any("PF_XBTUSD-1m-2026-10.csv.gz: sealed from 30 daily files" in line for line in logs.output))
        self.assertFalse([k for k in self.ledger("kraken", "oi_5m") if "2026-10-" in k])
        funding = self.lines("kraken/funding_1h/PF_XBTUSD/PF_XBTUSD-funding-1h-2026-10.csv.gz")[1:]
        self.assertEqual(len(funding), 31 * 24)

    def test_lost_ledger_files_are_adopted_without_requests(self):
        self.fetch()
        (self.root / "manifests" / "kraken-oi_5m.done.jsonl").unlink()
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])
        self.assertTrue(all(r.get("note") == "adopted" for r in self.ledger("kraken", "oi_5m").values()))


class Paging(KrakenCase):
    def test_klines_follow_more_candles(self):
        ds = self.dataset("klines_1m")
        lines = ds.fetch(venues.Ctx(), "PF_XBTUSD", ms(2026, 10, 1), ms(2026, 10, 1) + 5000 * MIN)
        self.assertEqual([int(line.split(",")[0]) for line in lines], list(range(ms(2026, 10, 1), ms(2026, 10, 1) + 5000 * MIN, MIN)))
        pages = [p for _, p, _ in self.net.kraken.calls]
        self.assertEqual([int(p["from"]) for p in pages], [(ms(2026, 10, 1) + i * 2000 * MIN) // 1000 for i in range(3)])
        self.assertTrue(all(int(p["to"]) == (ms(2026, 10, 1) + 5000 * MIN - 1) // 1000 for p in pages))  # `to` is inclusive

    def test_analytics_pages_of_2000_buckets(self):
        ds = self.dataset("oi_5m")
        start = ms(2026, 9, 30)
        lines = ds.fetch(venues.Ctx(), "PF_XBTUSD", start, start + 4500 * 5 * MIN)
        self.assertEqual(len(lines), 4500)
        pages = [int(p["since"]) for _, p, _ in self.net.kraken.calls]
        self.assertEqual(pages, [start // 1000 + i * 2000 * 300 for i in range(3)])
        end_s = (start + 4500 * 5 * MIN - 1) // 1000
        self.assertEqual([int(p["to"]) for _, p, _ in self.net.kraken.calls], [end_s] * 3)  # `to` keeps each answer inside the file

    def test_an_empty_candle_page_with_more_steps_from_forward(self):
        """A page with no candle but more_candles true (a window before the data) does not end the walk."""
        start = ms(2026, 10, 1)
        self.net.force("/trade/PF_XBTUSD/1m", (200, {}, body({"candles": [], "more_candles": True})))
        lines = self.dataset("klines_1m").fetch(venues.Ctx(), "PF_XBTUSD", start, start + 3000 * MIN)
        urls = [url for _, url in self.net.calls if "/trade/PF_XBTUSD/1m" in url]  # the forced answer never reaches the fake
        froms = [int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["from"][0]) * 1000 for url in urls]
        self.assertEqual(froms, [start, start + 2000 * MIN])
        self.assertEqual([int(line.split(",")[0]) for line in lines], list(range(start + 2000 * MIN, start + 3000 * MIN, MIN)))

    def test_an_empty_window_with_more_steps_since_forward(self):
        self.net.kraken.add("PF_LIQUSD", ms(2026, 1, 1), "DeFi", liq_from=ms(2026, 1, 1) + 4500 * HOUR)
        ds = self.dataset("liqvol_1h")
        start, end = ms(2026, 1, 1), ms(2026, 10, 16)
        lines = ds.fetch(venues.Ctx(), "PF_LIQUSD", start, end)
        sinces = [int(p["since"]) * 1000 for _, p, _ in self.net.kraken.calls]
        self.assertEqual(sinces, [start, start + 2000 * HOUR, start + 4000 * HOUR, start + 6000 * HOUR])
        self.assertEqual(int(lines[0].split(",")[0]), start + 4500 * HOUR)
        self.assertEqual([int(line.split(",")[0]) for line in lines], list(range(start + 4500 * HOUR, end, HOUR)))


class Shapes(KrakenCase):
    """The answers of the 2026-10-16 captures, byte for byte where short (kraken-api/fixtures)."""

    OI_5M = {"result": {"timestamp": [1792036500, 1792036800], "data": [["2271.1398", "2271.6362", "2268.7847", "2268.7847"], ["2268.7847", "2279.3929", "2268.5317", "2279.1974"]], "more": False}, "errors": []}
    LIQ_1H = {"result": {"timestamp": [1791518400, 1791522000, 1791525600], "data": ["0.0003", "0", "0.037"], "more": False}, "errors": []}
    CANDLES = {"candles": [
        {"time": 1791517920000, "open": "82308", "high": "82308", "low": "82279", "close": "82286", "volume": "0.3452999999999999"},
        {"time": 1791517980000, "open": "82286", "high": "82327", "low": "82282", "close": "82327", "volume": "0.545899999999999"},
    ], "more_candles": False}
    FUNDING = (
        b'{"result":"success","serverTime":"2026-10-16T03:51:28.423Z","rates":[{"timestamp":"2025-10-15T08:00:00Z",'
        b'"fundingRate":0.7682762934918249,"relativeFundingRate":6.820506944444e-06},{"timestamp":"2025-10-15T09:00:00Z",'
        b'"fundingRate":0.9171361571228248,"relativeFundingRate":8.114481944444e-06}]}'
    )

    def test_the_three_answer_shapes_as_captured(self):
        ctx = venues.Ctx()
        self.net.force("/analytics/PF_XBTUSD/open-interest", (200, {}, body(self.OI_5M)))
        self.assertEqual(self.dataset("oi_5m").fetch(ctx, "PF_XBTUSD", 1792036500000, 1792036800000 + 300_000), [
            "1792036500000,2271.1398,2271.6362,2268.7847,2268.7847", "1792036800000,2268.7847,2279.3929,2268.5317,2279.1974",
        ])
        self.net.force("/analytics/PF_XBTUSD/liquidation-volume", (200, {}, body(self.LIQ_1H)))
        self.assertEqual(self.dataset("liqvol_1h").fetch(ctx, "PF_XBTUSD", 1791518400000, 1791529200000), [
            "1791518400000,0.0003", "1791522000000,0", "1791525600000,0.037",
        ])
        self.net.force("/trade/PF_XBTUSD/1m", (200, {}, body(self.CANDLES)))
        self.assertEqual(self.dataset("klines_1m").fetch(ctx, "PF_XBTUSD", 1791517920000, 1791518040000), [
            "1791517920000,82308,82308,82279,82286,0.3452999999999999", "1791517980000,82286,82327,82282,82327,0.545899999999999",
        ])
        self.net.force("historical-funding-rates", (200, {}, self.FUNDING))
        self.assertEqual(self.dataset("funding_1h").fetch(ctx, "PF_ETHUSD", ms(2025, 10, 15), ms(2025, 10, 16)), [
            f"{ms(2025, 10, 15, 8)},0.7682762934918249,6.820506944444e-06", f"{ms(2025, 10, 15, 9)},0.9171361571228248,8.114481944444e-06",
        ])

    def test_the_error_shapes(self):
        ctx = venues.Ctx()
        cases = (
            ("rest", (400, {}, b'{"result":"error","error":"invalidArgument: symbol","serverTime":"2026-10-16T04:00:35.888Z"}'), "invalidArgument: symbol"),
            ("rest", (400, {}, body({"status": "BAD_REQUEST", "result": "error", "errors": [{"code": 11, "message": "Argument invalid: symbol"}], "serverTime": "x"})), "11: Argument invalid: symbol"),
            ("rest", (404, {}, body({"status": "NOT_FOUND", "result": "error", "errors": [{"code": 0, "message": "404 NOT_FOUND"}], "serverTime": "x"})), "0: 404 NOT_FOUND"),
            ("rest", (404, {}, body({"status": "NOT_FOUND"})), "NOT_FOUND"),
            ("rest", (200, {}, body({"result": "error", "error": "marketUnavailable"})), "marketUnavailable"),
            ("charts", (400, {"content-type": "text/plain"}, b"Invalid resolution"), "Invalid resolution"),
            ("analytics", (200, {}, body({"result": {"timestamp": [], "data": [], "more": False}, "errors": ["unknown market"]})), "unknown market"),
        )
        for shape, response, code in cases:
            with self.subTest(code=code):
                self.net.force("/x", response)
                with self.assertRaises(venues.ApiError) as caught:
                    venues.kraken_get(ctx, "/x", {}, shape)
                self.assertEqual(caught.exception.code, code)
        for shape, answer in (("charts", {"candles": []}), ("analytics", {"result": {"timestamp": []}, "errors": []}), ("rest", {"instruments": []})):
            with self.subTest(shape=shape):
                self.net.force("/x", (200, {}, body(answer)))
                with self.assertRaises(venues.DataError):
                    venues.kraken_get(ctx, "/x", {}, shape)
        self.assertEqual(ctx.kraken.pacer.strikes, 0)

    def test_an_invalid_symbol_for_funding_is_nodata(self):
        self.list()
        self.net.force("historical-funding-rates?symbol=PF_WIFUSD", (400, {}, body({"status": "BAD_REQUEST", "result": "error", "errors": [{"code": 11, "message": "Argument invalid: symbol"}]})))
        self.assertTrue(self.fetch())
        rec = self.ledger("kraken", "funding_1h")["kraken/funding_1h/PF_WIFUSD/PF_WIFUSD-funding-1h-2026-10-13.csv.gz"]
        self.assertEqual(rec["rows"], 0)
        self.assertTrue(rec["note"].startswith("nodata"))
        self.assertEqual(self.net.count("historical-funding-rates?symbol=PF_WIFUSD"), 1)  # NoData is kept for the run

    def test_time_units_are_checked(self):
        ctx = venues.Ctx()
        in_ms = {"result": {"timestamp": [1792036500000], "data": [["1", "1", "1", "1"]], "more": False}, "errors": []}
        self.net.force("/open-interest", (200, {}, body(in_ms)))
        with self.assertRaisesRegex(venues.DataError, "not in epoch seconds"):
            self.dataset("oi_5m").fetch(ctx, "PF_XBTUSD", 1792036500000, 1792036800000)
        in_s = {"candles": [{"time": 1791517920, "open": "1", "high": "1", "low": "1", "close": "1", "volume": "1"}], "more_candles": False}
        self.net.force("/trade/PF_XBTUSD/1m", (200, {}, body(in_s)))
        with self.assertRaisesRegex(venues.DataError, "not in epoch ms"):
            self.dataset("klines_1m").fetch(ctx, "PF_XBTUSD", 1791517920000, 1791517980000)
        self.net.force("historical-funding-rates", (200, {}, body({"result": "success", "rates": [{"timestamp": 1760515200000, "fundingRate": 1, "relativeFundingRate": 1}]})))
        with self.assertRaisesRegex(venues.DataError, "not a UTC time"):
            self.dataset("funding_1h").fetch(ctx, "PF_ETHUSD", 0, ms(2026, 1, 1))
        self.assertEqual(venues.iso_ms("2026-10-16T05:31:39.07Z"), ms(2026, 10, 16, 5, 31, 39) + 70)

    def test_a_bad_unit_fails_alone_and_the_next_run_completes_it(self):
        self.list()
        sec = ms(2026, 10, 14) // 1000
        self.net.force(f"/analytics/PF_ETHUSD/open-interest?since={sec}&", (200, {}, body({"result": {"timestamp": [sec * 1000], "data": [["1", "1", "1", "1"]], "more": False}, "errors": []})))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(self.fetch())
        self.assertTrue(any("not in epoch seconds" in line for line in logs.output))
        self.assertFalse((self.root / "kraken/oi_5m/PF_ETHUSD/PF_ETHUSD-oi-5m-2026-10-14.csv.gz").exists())
        self.assertFalse((self.root / "manifests" / "kraken.complete").exists())
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())


class Strikes(KrakenCase):
    def get(self, ctx):
        return venues.kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest")

    def test_one_refusal_pauses_kraken_ten_minutes_then_it_goes_on(self):
        self.list()
        began = self.clock.now()
        self.net.force("/api/charts/v1/trade/", (429, {}, b""))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        self.assertTrue(any("pauses 10 min" in line for line in logs.output))
        self.assertGreaterEqual(self.clock.now() - began, 600)
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())

    def test_two_refusals_in_a_row_stop_kraken_until_the_next_run(self):
        self.net.force("futures.kraken.com", (429, {}, b"Too Many Requests"), times=1000)
        with self.assertLogs(venues.log, "ERROR") as logs:
            self.assertFalse(self.fetch())
        self.assertEqual(self.net.count("futures.kraken.com"), venues.KRAKEN_STOP_AFTER)
        self.assertTrue(any("refuses requests" in line for line in logs.output))
        self.assertFalse((self.root / "manifests" / "kraken.complete").exists())
        self.net.forced.clear()
        self.assertTrue(self.fetch())  # the next run starts afresh

    def test_two_refusals_during_the_data_walk_stop_without_flooding(self):
        self.list()
        self.net.calls.clear()
        self.net.force("/api/charts/v1/", (403, {}, b"Forbidden"), times=1000)
        with self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(self.fetch())
        self.assertEqual(self.net.count("/api/charts/v1/"), 2)
        self.assertLessEqual(self.net.count("historical-funding-rates"), 7)  # funding came first; nothing after the stop

    def test_every_kind_of_refusal_is_a_strike(self):
        refusals = (
            (429, {}, b""),
            (403, {"content-type": "text/html"}, b"<html><title>Access denied</title></html>"),
            (503, {"content-type": "text/plain"}, b"error code: 1015"),
            (429, {"content-encoding": "gzip"}, b"<html>Too Many Requests</html>"),  # a body that does not decompress
            (200, {}, body({"result": "error", "error": "apiLimitExceeded", "serverTime": "x"})),
            (400, {}, body({"result": "error", "error": "apiLimitExceeded"})),
        )
        for response in refusals:
            with self.subTest(response=response[:1] + response[2:]):
                ctx = venues.Ctx()
                self.net.calls.clear()
                self.net.force("/tickers", response, times=2)
                with self.assertLogs(venues.log, "WARNING"), self.assertRaises(venues.Blocked):
                    self.get(ctx)
                self.assertEqual(self.net.count("/tickers"), 2)

    def test_a_good_answer_between_refusals_resets_the_strikes(self):
        ctx = venues.Ctx()
        for _ in range(3):
            self.net.force("/tickers", (429, {}, b""))
            with self.assertLogs(venues.log, "WARNING"):
                self.assertEqual(self.get(ctx)["result"], "success")
            self.assertEqual(ctx.kraken.pacer.strikes, 0)

    def test_5xx_timeouts_and_unreadable_answers_back_off_without_a_strike(self):
        ctx = venues.Ctx()
        self.net.force("/tickers", (502, {}, b"Bad Gateway"))
        self.net.force("/tickers", venues.NetError("timed out"))
        self.net.force("/tickers", (200, {"content-encoding": "gzip"}, b"not gzip"))
        self.net.force("/tickers", (200, {}, b"<html>challenge</html>"))
        began = len(self.clock.slept)
        self.assertEqual(self.get(ctx)["result"], "success")
        self.assertFalse(ctx.kraken.pacer.blocked)
        self.assertEqual(ctx.kraken.pacer.strikes, 0)
        self.assertGreaterEqual(len([s for s in self.clock.slept[began:] if s >= 2]), 4)
        self.assertLess(max(self.clock.slept[began:]), venues.KRAKEN_BAN_S)  # backoff, never the refusal pause

    def test_pace_is_one_request_a_second(self):
        """kr-design RC-KR2 and U-KR-12: 1 request/s; the lead raises VENUES_KRAKEN_RPS to 2 after a clean 24 h."""
        ctx = venues.Ctx()
        for _ in range(5):
            self.get(ctx)
        self.assertAlmostEqual(sum(self.clock.slept), 4 * 1.0, places=5)

    def test_a_429_with_a_1015_page_is_a_strike_with_no_backoff_retry(self):
        """The plan's case: a fake 429 whose body is Cloudflare's 1015 HTML page. The first pauses Kraken
        600 s (the only long sleep: no backoff), the second in a row stops Kraken (Blocked)."""
        page = b"<!DOCTYPE html><html><head><title>Access denied | futures.kraken.com used Cloudflare to restrict access</title></head><body>error code: 1015</body></html>"
        ctx = venues.Ctx()
        self.net.force("/tickers", (429, {"content-type": "text/html"}, page), times=2)
        with self.assertLogs(venues.log, "WARNING"), self.assertRaises(venues.Blocked):
            self.get(ctx)
        self.assertEqual(self.net.count("/tickers"), 2)
        self.assertEqual([s for s in self.clock.slept if s > 1.0], [venues.KRAKEN_BAN_S])


class Governance(KrakenCase):
    def test_constants(self):
        self.assertEqual(venues.VENUES, ("bybit", "okx", "kraken"))
        self.assertEqual(venues.KRAKEN_API, "https://futures.kraken.com")
        self.assertEqual((venues.KRAKEN_RPS, venues.KRAKEN_WORKERS, venues.KRAKEN_STOP_AFTER), (1.0, 1, 2))
        self.assertEqual((venues.KRAKEN_RPS_CAP, venues.SYNC_BUDGET_S), (1, 20 * 3600))
        self.assertEqual(len(venues.KRAKEN_CRYPTO), 13)
        for symbol, ok in (("PF_XBTUSD", True), ("PF_1MBABYDOGEUSD", True), ("PF_TSLAxUSD", False), ("PI_XBTUSD", False),
                           ("PF_XBTUSDT", False), ("FF_XBTUSD_261030", False), ("PF_USD", False), ("PF_" + "A" * 31 + "USD", False)):
            with self.subTest(symbol=symbol):
                self.assertEqual(bool(venues.KRAKEN_SYMBOL_RE.fullmatch(symbol)), ok)

    def test_pace_comes_from_the_environment(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import venues; print(venues.KRAKEN_RPS, venues.KRAKEN_WORKERS)"
        env = {k: v for k, v in os.environ.items() if not k.startswith("VENUES_")}
        default = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(default.stdout.split(), ["1.0", "1"])
        moved = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], capture_output=True, text=True, env=env | {"VENUES_KRAKEN_RPS": "2"}, check=True)
        self.assertEqual(moved.stdout.split(), ["2.0", "1"])

    def test_safe_path_takes_kraken_keys_and_refuses_the_rest(self):
        key = "kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-09.csv.gz"
        self.assertEqual(venues.safe_path(key), self.root / key)
        self.assertEqual(venues.safe_path("kraken/instruments/ALL/instruments-expired-2026-10-16.json.gz"), self.root / "kraken/instruments/ALL/instruments-expired-2026-10-16.json.gz")
        for bad in ("kraken/../x/y.csv.gz", "kraken/klines_1m/PF_BAD/../x.csv.gz", "kraken/a/b", "krakenx/a/b/c.csv.gz", "kraken/a b/c/d.csv.gz", "kraken/klines_1m/PF_X/.hidden"):
            with self.subTest(key=bad), self.assertLogs(venues.log, "WARNING"):
                self.assertIsNone(venues.safe_path(bad))

    def test_command_line_takes_kraken(self):
        self.assertEqual(venues.parse_args(["fetch", "kraken"]), ("fetch", ["kraken"]))
        self.assertEqual(venues.parse_args(["fetch", "kraken", "okx", "kraken"]), ("fetch", ["kraken", "okx"]))
        self.assertEqual(venues.parse_args(["list", "kraken"]), ("list", ["kraken"]))
        self.assertIn("kraken", venues.USAGE)
        for argv in (["fetch", "Kraken"], ["list", "kraken", "okx"], ["fetch", "krakenfutures"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                venues.parse_args(argv)

    def test_venues_enabled_governs_kraken(self):
        self.assertEqual(venues.enabled_venues(), ["okx"])
        (self.root / "venues.enabled").write_text("kraken\n")
        self.assertEqual(venues.enabled_venues(), ["kraken"])
        (self.root / "venues.enabled").write_text("Kraken, okx\r\nnasdaq\r\n")
        self.assertEqual(venues.enabled_venues(), ["okx", "kraken"])

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = venues.main(list(argv))
        return code, out.getvalue()

    def test_sync_touches_kraken_only_when_enabled(self):
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))
        code, out = self.main("sync")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.net.count("futures.kraken.com"), 0)
        (self.root / "venues.enabled").write_text("okx,kraken\n")
        code, out = self.main("sync")
        self.assertEqual(code, 0, out)
        self.assertIn("kraken: complete", out)
        self.assertGreater(self.net.count("futures.kraken.com"), 0)
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())
        self.assertIn("kraken sync finished", (self.root / "venues.log").read_text())

    def test_fetch_of_three_venues_marks_all_three_complete(self):
        self.net.bybit.add("ETHUSDT", ms(2026, 10, 14))
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))
        code, out = self.main("fetch", "bybit", "okx", "kraken")
        self.assertEqual(code, 0, out)
        for venue in venues.VENUES:
            self.assertIn(f"{venue}: complete", out)
            self.assertTrue((self.root / "manifests" / f"{venue}.complete").exists())

    def test_kraken_failing_does_not_stop_the_others(self):
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))
        self.net.force("futures.kraken.com", (403, {}, b"Forbidden"), times=1000)
        with self.assertLogs(venues.log, "ERROR"):
            code, out = self.main("fetch", "okx", "kraken")
        self.assertEqual(code, 1)
        self.assertIn("kraken: NOT complete", out)
        self.assertIn("okx: complete", out)


class Pins(unittest.TestCase):
    """Values the Kraken cases patch (KRAKEN_TOP is 2 there), checked unpatched."""

    def test_top_40(self):
        self.assertEqual(venues.KRAKEN_TOP, 40)


class Order(KrakenCase):
    def test_funding_is_read_first_in_each_stage(self):
        """Kraken serves about one year of funding (U-KR-14): each stage starts with it."""
        self.fetch()
        calls = self.data_calls()
        gone = ("PF_RAVEUSD", "PF_MATICUSD")
        stage2 = next(i for i, (path, p) in enumerate(calls) if p.get("symbol") in gone or any(f"/{s}/" in path for s in gone))
        for first in (calls[0], calls[stage2]):
            self.assertTrue(first[0].endswith("/historical-funding-rates"), first)


class StartScript(unittest.TestCase):
    def test_the_start_script_admits_kraken(self):
        text = SCRIPT.read_text()
        self.assertIn('case "$name" in bybit|okx|kraken)', text)

    @unittest.skipUnless(shutil.which("setsid") and shutil.which("nohup") and shutil.which("sh"), "needs setsid, nohup and sh")
    def test_kraken_in_venues_enabled_is_fetched(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        root, app = base / "archive", base / "app" / "venues.py"
        app.parent.mkdir()
        app.write_text(FAKE_APP)
        root.mkdir()
        (root / "venues.enabled").write_text("okx,kraken\n")
        (root / "manifests").mkdir()
        (root / "manifests" / "okx.complete").write_text("done\n")
        calls = root / "calls"

        def stop():
            for line in calls.read_text().splitlines() if calls.exists() else []:
                with contextlib.suppress(ProcessLookupError, ValueError):
                    os.kill(int(line.rsplit(" ", 1)[1]), signal.SIGTERM)

        self.addCleanup(stop)
        env = {**os.environ, "VENUES_ROOT": str(root), "VENUES_PY": sys.executable, "VENUES_APP": str(app)}
        result = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True, timeout=60, env=env)
        deadline = time.monotonic() + 15
        while (not calls.exists() or len(calls.read_text().splitlines()) < 2) and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fetch kraken started", result.stdout)
        self.assertEqual(sorted(line.rsplit(" ", 1)[0] for line in calls.read_text().splitlines()), ["fetch kraken", "loop"])


# ---------------------------------------------------------------- the revised plan (hardening rounds 1 and 2)


class RpsCap(KrakenCase):
    """kr-design RC-KR2 (KC17, U-KR-12): any refusal in a run writes kraken_rps_cap = 1 into the archive's own
    state (manifests/kraken-state.json), which caps every later run at 1 request/s."""

    def state(self):
        path = self.root / "manifests" / "kraken-state.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def test_a_refusal_writes_the_cap_and_keeps_the_first_sync_day(self):
        self.list()
        first = self.state()["liq1m_from"]
        self.net.force("/api/charts/v1/trade/", (429, {}, b""))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        state = self.state()
        self.assertEqual(state["kraken_rps_cap"], 1)
        self.assertEqual(state["liq1m_from"], first)
        self.assertTrue(state["kraken_rps_cap_path"].startswith("/api/charts/v1/trade/"), state)  # the refused path, for the lead (U-KR-12)
        self.assertIn("HTTP 429", state["kraken_rps_cap_why"])
        self.assertTrue(any("kraken_rps_cap = 1" in line for line in logs.output))

    def test_a_clean_run_writes_no_cap(self):
        self.assertTrue(self.fetch())
        self.assertNotIn("kraken_rps_cap", self.state())

    def test_a_refusal_in_the_first_universe_step_survives_the_first_plan(self):
        self.net.force("/derivatives/api/v3/instruments", (403, {}, b"Forbidden"))
        with self.assertLogs(venues.log, "WARNING"):
            self.assertTrue(self.fetch())
        state = self.state()
        self.assertEqual(state["kraken_rps_cap"], 1)
        self.assertEqual(state["liq1m_from"], ms(2026, 10, 16))

    def test_every_later_run_is_capped_at_1_even_when_the_environment_asks_for_2(self):
        with mock.patch.object(venues, "KRAKEN_RPS", 2.0):
            self.assertEqual(venues.Ctx().kraken.pacer.gap, 0.5)  # no refusal recorded: the raised pace holds
            self.net.force("futures.kraken.com", (429, {}, b"Too Many Requests"), times=1000)
            with self.assertLogs(venues.log, "ERROR"):
                self.assertFalse(self.fetch())  # two refusals in a row stop this run
            self.net.forced.clear()
            ctx = venues.Ctx()
            self.assertEqual(ctx.kraken.pacer.gap, 1.0)
            began = len(self.clock.slept)
            for _ in range(5):
                venues.kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest")
            self.assertAlmostEqual(sum(self.clock.slept[began:]), 4 * 1.0, places=5)
            self.assertTrue(self.fetch())  # the next run completes, at 1 request/s
            self.assertEqual(self.state()["kraken_rps_cap"], 1)
        with mock.patch.object(venues, "KRAKEN_RPS", 0.5):
            self.assertEqual(venues.Ctx().kraken.pacer.gap, 2.0)  # the cap never raises a slower pace


class PidLines(KrakenCase):
    """kr-design RC-KR2 and LA-KR6: the loop writes its pid into .venues-loop.lock; a fetch or sync writes its pid
    into .venues.lock after taking the flock, the file truncated first, so a stop step can read the pids."""

    PID = f"{os.getpid()}\n"

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = venues.main(list(argv))
        return code, out.getvalue()

    def held(self, path):
        """True while some open file (here: venues.main's) holds the flock on path."""
        with open(path, "rb") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(other, fcntl.LOCK_UN)
            return False

    def test_fetch_and_sync_write_their_pid_after_taking_the_lock(self):
        lock = self.root / ".venues.lock"
        for argv in (("fetch", "kraken"), ("sync",)):
            with self.subTest(argv=argv):
                lock.write_text("424242\nleft by an older run, longer than a pid line\n")
                seen = []

                def run(*args, **kwargs):
                    seen.append((lock.read_text(), self.held(lock)))
                    return {"kraken": True}

                with mock.patch.object(venues, "run_venues", side_effect=run), mock.patch.object(venues, "sync", side_effect=run):
                    code, out = self.main(*argv)
                self.assertEqual(code, 0, out)
                self.assertEqual(seen, [(self.PID, True)])
                self.assertEqual(lock.read_text(), self.PID)

    def test_the_loop_writes_its_pid_into_the_loop_lock(self):
        loop_lock = self.root / ".venues-loop.lock"
        loop_lock.write_text("1\n2\n3\n")
        seen = []
        with mock.patch.object(venues, "loop", side_effect=lambda work: seen.append((loop_lock.read_text(), self.held(loop_lock)))):
            code, out = self.main("loop")
        self.assertEqual(code, 0, out)
        self.assertEqual(seen, [(self.PID, True)])

    def test_the_loop_writes_its_pid_into_the_work_lock_while_it_syncs(self):
        class Stop(BaseException):
            pass

        class StoppingClock(FakeClock):
            def sleep(self, seconds):
                self.slept.append(seconds)
                if len(self.slept) == 2:
                    raise Stop
                self.t += seconds

        work_lock = self.root / ".venues.lock"
        work_lock.write_text("99999\nstale\n")
        seen = []

        def night():
            seen.append((work_lock.read_text(), self.held(work_lock)))
            return {}

        with mock.patch.object(venues, "CLOCK", StoppingClock(NOW)), mock.patch.object(venues, "sync", side_effect=night), open(work_lock, "a") as work:
            with self.assertRaises(Stop):
                venues.loop(work)
        self.assertEqual(seen, [(self.PID, True)])

    def test_a_pid_that_cannot_be_written_is_logged_and_the_work_goes_on(self):
        lock = self.root / ".venues.lock"
        lock.write_text("5\n")
        with open(lock, "rb") as read_only, self.assertLogs(venues.log, "WARNING") as logs:
            venues.write_pid(read_only)  # ftruncate on a read-only file fails
        self.assertTrue(any("pid not written" in line for line in logs.output))
        self.assertEqual(lock.read_text(), "5\n")

    def test_a_refused_second_instance_leaves_the_holders_pid(self):
        lock = self.root / ".venues.lock"
        with open(lock, "a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            holder.write("777\n")
            holder.flush()
            code, out = self.main("fetch", "kraken")
        self.assertEqual(code, 0)
        self.assertIn("another venues process runs", out)
        self.assertEqual(lock.read_text(), "777\n")
        self.assertEqual(self.net.calls, [])


class SyncBudget(KrakenCase):
    """kr-design RC-KR2: each venue's sync pass stops taking new files after SYNC_BUDGET_S (20 h) and the next
    day's sync takes the rest, so an unfinished Kraken first fetch never holds up Bybit's and OKX's syncs."""

    def test_a_sync_takes_no_new_file_after_its_budget_and_the_next_sync_takes_the_rest(self):
        with mock.patch.object(venues, "SYNC_BUDGET_S", 60), self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(venues.run_venues(["kraken"], "sync")["kraken"])
        self.assertTrue(any("SYNC_BUDGET_S" in line for line in logs.output))
        self.assertTrue(any("not complete" in line and "budget" in line for line in logs.output))
        self.assertFalse((self.root / "manifests" / "kraken.complete").exists())
        taken = len(self.data_calls())
        self.assertGreater(taken, 0)
        self.assertLessEqual(taken, 70)  # 1 request/s: nothing new after the 60 s
        self.net.kraken.calls.clear()
        self.assertTrue(venues.run_venues(["kraken"], "sync")["kraken"])  # the next sync (20 h budget) takes the rest
        self.assertGreater(len(self.data_calls()), taken)
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())

    def test_a_fetch_has_no_budget(self):
        with mock.patch.object(venues, "SYNC_BUDGET_S", 0):
            self.assertTrue(self.fetch())

    def test_the_budget_covers_okx_files_and_bybit_too(self):
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))
        self.net.bybit.add("ETHUSDT", ms(2026, 10, 14))
        with mock.patch.object(venues, "SYNC_BUDGET_S", 0), self.assertLogs(venues.log, "WARNING"):
            self.assertEqual(venues.run_venues(["bybit", "okx"], "sync"), {"bybit": False, "okx": False})
        self.assertEqual([c for c in self.net.okx.static_calls if c[0] == "GET"], [])
        self.assertEqual(list(self.root.rglob("*.csv.gz")), [])
        self.assertEqual(venues.run_venues(["bybit", "okx"], "sync"), {"bybit": True, "okx": True})


class Reserve(KrakenCase):
    """kr-design 6.4 head, the interim reserve guard: before a new data file the writer reads statvfs; below 10 % of
    the filesystem + 20 GB free it writes no data file, writes one gap row {reason: disk_reserve} and logs ERROR once
    an hour; it resumes by itself above 10 % + 30 GB. The fake disk has 1000 GB: pause below 120 GB, resume above 130."""

    def gaps(self):
        path = self.root / "venues-gaps.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_below_the_reserve_no_data_file_is_written_and_one_gap_row_is_left(self):
        self.list()
        self.disk.free_gb = 119.9
        self.net.kraken.calls.clear()
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(self.fetch())
        self.assertEqual(self.data_calls(), [])  # no request spent on a file that could not be written
        self.assertEqual(list(self.root.rglob("*.csv.gz")), [])
        self.assertFalse((self.root / "manifests" / "kraken.complete").exists())
        gaps = self.gaps()
        self.assertEqual(len(gaps), 1)
        self.assertEqual((gaps[0]["reason"], gaps[0]["to"]), ("disk_reserve", None))
        self.assertGreaterEqual(gaps[0]["from"], ms(2026, 10, 16, 17))
        self.assertEqual(len([line for line in logs.output if line.startswith("ERROR") and "disk_reserve" in line]), 1)
        self.assertTrue(self.disk.paths and all(p == self.root for p in self.disk.paths))

    def test_it_resumes_by_itself_only_above_10_percent_plus_30_gb(self):
        seen = []
        with self.assertLogs(venues.log, "INFO"):
            for free in (125, 119, 125, 129.9, 130.1, 125, 119):
                self.disk.free_gb = free
                seen.append(venues.RESERVE.ok())
        self.assertEqual(seen, [True, False, False, False, True, True, False])
        self.assertEqual([g["reason"] for g in self.gaps()], ["disk_reserve", "disk_reserve"])  # one row per pause

    def test_the_error_is_logged_once_an_hour_while_paused(self):
        self.disk.free_gb = 50
        with self.assertLogs(venues.log, "ERROR") as logs:
            for minutes in range(0, 181, 10):
                self.clock.set(NOW + minutes * 60)
                self.assertFalse(venues.RESERVE.ok())
        self.assertEqual(len([line for line in logs.output if "disk_reserve" in line]), 4)  # at 0, 60, 120 and 180 min
        self.assertEqual(len(self.gaps()), 1)

    def governor_lines(self, logs):
        return [line for line in logs.output if line.startswith("ERROR") and "the storage governor is not built" in line]

    def test_below_the_reserve_plus_60_gb_an_error_once_a_day_gives_the_days_left(self):
        # 6.4 head: between the reserve + 30 GB and + 60 GB (here 130-160 GB), with no governor, ERROR once a day with
        # the days left at the measured fill rate; writing goes on.
        seen = []
        with self.assertLogs(venues.log, "ERROR") as logs:
            for hours, free in ((0, 150), (1, 149), (12, 145), (24, 140), (30, 139), (48, 130.5)):
                self.clock.set(NOW + hours * 3600)
                self.disk.free_gb = free
                seen.append(venues.RESERVE.ok())
        self.assertEqual(seen, [True] * 6)
        lines = self.governor_lines(logs)
        self.assertEqual(len(lines), 3, logs.output)  # at 0 h, 24 h and 48 h only
        self.assertIn("raw recording pauses in about an unknown number of days", lines[0])  # no rate yet
        self.assertIn("140.0 GB free", lines[1])
        self.assertIn("raw recording pauses in about 2.0 days", lines[1])  # 10 GB a day, 20 GB above the pause level
        self.assertIn("about 1.1 days", lines[2])  # 19.5 GB in 48 h (9.75 GB a day); 10.5 GB left
        self.assertEqual(self.gaps(), [])

    def test_above_the_reserve_plus_60_gb_there_is_no_daily_error(self):
        with self.assertNoLogs(venues.log, "ERROR"):
            for hours, free in ((0, 300), (25, 200), (50, 160.1)):
                self.clock.set(NOW + hours * 3600)
                self.disk.free_gb = free
                self.assertTrue(venues.RESERVE.ok())

    def test_free_space_is_what_an_unprivileged_writer_may_use(self):
        guard = venues.ReserveGuard(statvfs=lambda path: statvfs_of(1000 * GB, 100 * GB, bfree=200 * GB))
        with self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(guard.ok())  # f_bavail (100 GB) counts, not f_bfree (200 GB)

    def test_a_failing_statvfs_does_not_stop_the_archive(self):
        def broken(path):
            raise OSError(5, "Input/output error")

        with self.assertLogs(venues.log, "WARNING"):
            self.assertTrue(venues.ReserveGuard(statvfs=broken).ok())

    def test_after_the_pause_the_next_run_completes(self):
        self.disk.free_gb = 100
        with self.assertLogs(venues.log, "WARNING"):
            self.assertFalse(self.fetch())
        self.assertEqual(list(self.root.glob("kraken/instruments/ALL/*")), [])  # the instrument snapshots are data files too
        self.disk.free_gb = 131
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "kraken.complete").exists())

    def test_okx_files_are_guarded_too(self):
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))
        self.disk.free_gb = 100
        with self.assertLogs(venues.log, "WARNING"):
            self.assertFalse(venues.run_venues(["okx"], "fetch")["okx"])
        self.assertEqual([c for c in self.net.okx.static_calls if c[0] == "GET"], [])

    def test_the_real_guard_reads_statvfs(self):
        guard = venues.ReserveGuard()
        with mock.patch.object(venues.os, "statvfs", FakeDisk(free_gb=10)) as disk, self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(guard.ok())
        self.assertEqual(disk.paths, [self.root])


class SelfTest(unittest.TestCase):
    """kr-design LA-KR6: `venues.py --selftest` is the router deploy's after-check: offline (no network, no key),
    no lock, nothing written under ROOT, one final SELFTEST line."""

    LINE = re.compile(r"SELFTEST: PASS \((\d+) of (\d+) checks passed; no network was used\)")
    CHECKS = 14

    def run_inproc(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = venues.main(["--selftest"])
        return code, out.getvalue()

    def test_the_command_passes_offline_and_writes_nothing_under_root(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "archive-never"
        env = {k: v for k, v in os.environ.items() if not k.startswith("VENUES_")} | {"VENUES_ROOT": str(root)}
        result = subprocess.run([sys.executable, "-I", str(HERE / "venues.py"), "--selftest"], capture_output=True, text=True, env=env, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        last = result.stdout.strip().splitlines()[-1]
        found = self.LINE.fullmatch(last)
        self.assertIsNotNone(found, last)
        self.assertEqual(found.groups(), (str(self.CHECKS), str(self.CHECKS)))
        self.assertEqual(len([line for line in result.stdout.splitlines() if line.startswith("PASS  ")]), self.CHECKS)
        self.assertFalse(root.exists())
        self.assertEqual(result.stderr, "")

    def test_in_process_it_takes_no_lock_and_restores_what_it_swapped(self):
        def state():
            return (venues.ROOT, venues.CLOCK, venues.transport, venues.RESERVE, venues.http.client.HTTPSConnection, venues.KRAKEN_RPS, list(venues.log.handlers))

        before = state()
        with mock.patch.object(venues.fcntl, "flock", side_effect=AssertionError("the selftest took a lock")):
            code, out = self.run_inproc()
        self.assertEqual(code, 0, out)
        self.assertIsNotNone(self.LINE.search(out), out)
        self.assertEqual(state(), before)

    def test_a_network_attempt_fails_the_selftest(self):
        class Leaky(venues._SelftestNet):
            def __call__(self, method, url, headers, timeout, sink=None):
                with contextlib.suppress(OSError):
                    venues.http.client.HTTPSConnection("futures.kraken.com", timeout=1)  # refused inside the selftest
                return super().__call__(method, url, headers, timeout, sink)

        code, out = self.sabotaged(venues, "_SelftestNet", Leaky)
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL  no network request was attempted", out)
        self.assertTrue(out.strip().splitlines()[-1].endswith("; a network request was attempted and refused)"), out)

    def sabotaged(self, target, name, value):
        with mock.patch.object(target, name, value):
            return self.run_inproc()

    def test_a_broken_part_fails_its_check_and_the_selftest(self):
        real_funding = venues.kraken_funding

        def no_cache(ctx, *args):
            ctx.kraken_funding.clear()
            return real_funding(ctx, *args)

        def broken_write(*args, **kwargs):
            raise RuntimeError("disk on fire")

        real_ban = venues.Pacer.ban

        def ban_with_backoff(pacer, seconds):  # a refusal that also backs off before its pause
            venues.CLOCK.sleep(5.0)
            real_ban(pacer, seconds)

        cases = (
            (venues.Pacer, "ban", ban_with_backoff, "a 429 with Cloudflare's 1015 page"),
            (venues, "KRAKEN_STOP_AFTER", 3, "a 429 with Cloudflare's 1015 page"),
            (venues, "kraken_error", lambda data: "", "the four error shapes"),
            (venues, "kraken_shape_ok", lambda data, shape: True, "the three Kraken answer shapes"),
            (venues, "safe_path", lambda key, quiet=False: venues.ROOT / "x", "safe_path"),
            (venues, "parse_args", lambda argv: ("sync", []), "command line"),
            (venues, "KRAKEN_PAGE", 1000, "analytics SECONDS"),
            (venues, "kraken_funding", no_cache, "funding_1h: one call"),
            (venues, "kraken_cap_rps", lambda ctx, why, url: None, "a refusal writes kraken_rps_cap = 1"),
            (venues, "kraken_rate", lambda: venues.KRAKEN_RPS, "a later run paces Kraken"),
            (venues, "write_pid", lambda f: None, "pid line"),
            (venues, "over_budget", lambda ctx, venue: False, "SYNC_BUDGET_S:"),
            (venues.ReserveGuard, "ok", lambda self: True, "reserve guard"),
            (venues, "RESERVE_WARN_EXTRA", 30 * 10**9, "reserve guard"),
            (venues, "write_unit", broken_write, "a unit file"),
            (venues, "SYNC_BUDGET_S", 24 * 3600, "constants"),
        )
        for target, name, value, check in cases:
            with self.subTest(sabotage=name):
                code, out = self.sabotaged(target, name, value)
                self.assertEqual(code, 1, out)
                self.assertTrue(any(line.startswith("FAIL  ") and check in line for line in out.splitlines()), out)
                last = out.strip().splitlines()[-1]
                self.assertTrue(last.startswith("SELFTEST: FAIL ("), last)
                self.assertNotIn("SELFTEST: PASS", out)


if __name__ == "__main__":
    unittest.main()
