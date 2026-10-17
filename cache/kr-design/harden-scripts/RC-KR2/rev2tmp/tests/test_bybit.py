"""Bybit through the fake api.bybit.com: universe (live + delisted), first-candle probe, planning, complete
gzip CSV files, resume, the month seal, pacing answers (403 pause and stop, 429/5xx/10006 backoff)."""

import contextlib
import gzip
import io
import json

import venues
from tests.fakes import DAY, HOUR, MIN, VenuesCase, kline_row, ms, secs


class BybitCase(VenuesCase):
    def setUp(self):
        super().setUp()
        b = self.net.bybit
        b.add("BTCUSDT", ms(2026, 9, 29, 22))
        b.add("ETHUSDT", ms(2026, 10, 14))
        b.add("XTZUSDT", ms(2026, 10, 15, 9, 30), launch=venues.BYBIT_PROBE_FROM)  # placeholder launchTime
        b.add("LUNAUSDT", ms(2026, 9, 30, 20), status="Closed", delivery=ms(2026, 10, 3, 12, 0, 30))
        b.add("OLDUSDT", ms(2026, 7, 31, 23), status="Closed", delivery=ms(2026, 8, 1, 1))
        b.add("BTCPERP", ms(2026, 10, 1), quote="USDC")
        b.add("BTCUSDT-26DEC26", ms(2026, 10, 1), contract="LinearFutures")
        b.add("NEWUSDT", ms(2026, 10, 16), status="PreLaunch")
        b.add("bad/../USDT", ms(2026, 10, 1))

    def fetch(self):
        return venues.run_venues(["bybit"], "fetch")["bybit"]

    def list(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return venues.run_venue(venues.Ctx(), "bybit", "list")

    def kline_data_calls(self):
        """Kline calls that fetch data: the first-candle probes have no end (start only) or end before
        the first candle (the check that nothing older exists)."""
        return [(p, existed) for p, existed in self.net.bybit.kline_calls if "end" in p and int(p["start"]) >= self.net.bybit.symbols[p["symbol"]]["first"]]


class UniverseAndPlan(BybitCase):
    def test_universe_keeps_usdt_perpetuals_live_and_delisted(self):
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.list())
        universe = json.loads((self.root / "manifests" / "bybit-universe.json").read_text())
        self.assertEqual(sorted(universe), ["BTCUSDT", "ETHUSDT", "LUNAUSDT", "OLDUSDT", "XTZUSDT"])
        self.assertEqual(universe["LUNAUSDT"]["status"], "Closed")
        self.assertEqual(universe["BTCUSDT"]["first"], ms(2026, 9, 29, 22))
        self.assertEqual(universe["XTZUSDT"]["first"], ms(2026, 10, 15, 9, 30))  # probed from 2018-01-01
        self.assertTrue(any("bad/../USDT" in line and "refused" in line for line in logs.output))
        # the cursor was followed (2 rows a page) and each status list is kept raw for the day
        self.assertGreater(self.net.count("cursor="), 0)
        for label in ("Trading", "Closed", "PreLaunch"):
            snap = self.root / "bybit" / "instruments" / "ALL" / f"instruments-{label}-2026-10-16.json.gz"
            self.assertEqual(json.loads(gzip.decompress(snap.read_bytes()))["status"], label)

    def test_list_writes_manifests_with_matching_summaries_and_no_data(self):
        self.list()
        for ds in venues.BYBIT_DATASETS:
            self.assertIsNotNone(venues.read_manifest("bybit", ds.name))
            summary = json.loads((self.root / "manifests" / f"bybit-{ds.name}.summary.json").read_text())
            self.assertIn("estimate", summary)
        self.assertFalse((self.root / "bybit" / "klines_1m").exists())
        self.assertEqual(self.kline_data_calls(), [])
        self.assertEqual(self.net.count("funding/history") + self.net.count("open-interest"), 0)

    def test_plan_months_then_days_delisted_stop_at_delivery_delisted_first(self):
        self.list()
        keys = [r["key"] for r in self.manifest("bybit", "klines_1m")]
        self.assertTrue(keys[0].startswith("bybit/klines_1m/LUNAUSDT/"))  # delisted first
        btc = [r for r in self.manifest("bybit", "klines_1m") if r["symbol"] == "BTCUSDT"]
        self.assertEqual(btc[0], {"key": "bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-09.csv.gz", "symbol": "BTCUSDT", "start": ms(2026, 9, 29, 22), "end": ms(2026, 10, 1), "kind": "m"})
        self.assertEqual([r["key"].rsplit("-", 3)[-3:] for r in btc[1:3]], [["2026", "10", "01.csv.gz"], ["2026", "10", "02.csv.gz"]])
        self.assertEqual(len(btc), 1 + 15)  # September, then Oct 1..15 (today, Oct 16, is not complete)
        luna = [r for r in self.manifest("bybit", "klines_1m") if r["symbol"] == "LUNAUSDT"]
        self.assertEqual(luna[-1]["key"], "bybit/klines_1m/LUNAUSDT/LUNAUSDT-1m-2026-10-03.csv.gz")
        self.assertEqual(luna[-1]["end"], ms(2026, 10, 3, 12, 1))  # delivery 12:00:30 -> the 12:00 minute is the last
        old = [r for r in self.manifest("bybit", "klines_1m") if r["symbol"] == "OLDUSDT"]
        self.assertEqual([(r["kind"], r["end"] - r["start"]) for r in old], [("m", HOUR), ("m", HOUR)])


class Fetch(BybitCase):
    def test_fetch_writes_complete_ascending_files_and_marks_the_venue_complete(self):
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "bybit.complete").exists())
        sep = self.lines("bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-09.csv.gz")
        self.assertEqual(sep[0], "open_time_ms,open,high,low,close,volume,turnover")
        self.assertEqual(len(sep) - 1, 26 * 60)  # 22:00 Sep 29 .. 23:59 Sep 30
        day = self.lines("bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10-01.csv.gz")[1:]
        self.assertEqual(len(day), 1440)
        stamps = [int(line.split(",")[0]) for line in day]
        self.assertEqual(stamps, list(range(ms(2026, 10, 1), ms(2026, 10, 2), MIN)))
        self.assertEqual(day[5], ",".join(kline_row(stamps[5])))
        for prev, cur in zip(day, day[1:]):
            self.assertEqual(cur.split(",")[1], prev.split(",")[4])  # Bybit: open = previous close
        self.assertEqual(len(self.lines("bybit/klines_1m/LUNAUSDT/LUNAUSDT-1m-2026-10-03.csv.gz")) - 1, 721)
        self.assertFalse((self.root / "bybit/klines_1m/LUNAUSDT/LUNAUSDT-1m-2026-10-04.csv.gz").exists())
        funding = self.lines("bybit/funding/BTCUSDT/BTCUSDT-funding-2026-10-01.csv.gz")
        self.assertEqual([line.split(",")[0] for line in funding[1:]], [str(ms(2026, 10, 1, h)) for h in (0, 8, 16)])
        oi = self.lines("bybit/open_interest_1h/BTCUSDT/BTCUSDT-oi-1h-2026-10-01.csv.gz")
        self.assertEqual(oi[0], "timestamp_ms,open_interest,single_open_interest")
        self.assertEqual(len(oi) - 1, 24)
        # every file is in the ledger with its size, sha256 and row count
        ledger = self.ledger("bybit", "klines_1m")
        rec = ledger["bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10-01.csv.gz"]
        self.assertEqual((rec["rows"], rec["first"], rec["last"]), (1440, ms(2026, 10, 1), ms(2026, 10, 2) - MIN))
        self.assertEqual(rec["bytes"], (self.root / rec["key"]).stat().st_size)
        self.assertEqual(len(ledger), len(self.manifest("bybit", "klines_1m")))
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_kline_pages_are_windows_of_1000_minutes_fetched_after_the_manifest(self):
        self.fetch()
        data = self.kline_data_calls()
        self.assertTrue(data)
        for p, existed in data:
            self.assertLessEqual(int(p["end"]) - int(p["start"]) + 1, 1000 * MIN)
            self.assertEqual(p["limit"], "1000")
            self.assertTrue(existed, "a kline page was fetched before the manifest was written")
        btc_days = [p for p, _ in data if p["symbol"] == "BTCUSDT" and int(p["start"]) >= ms(2026, 10, 1)]
        self.assertEqual(len(btc_days), 15 * 2)  # 1000 + 440 minutes a day

    def test_second_fetch_makes_no_request(self):
        self.fetch()
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])

    def test_sync_next_day_fetches_only_the_new_day_of_live_symbols(self):
        self.fetch()
        self.clock.set(secs(2026, 10, 17, 16, 0))
        self.net.calls.clear()
        self.net.bybit.kline_calls.clear()
        self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])
        klines = [p for p, _ in self.net.bybit.kline_calls]
        self.assertEqual(sorted({p["symbol"] for p in klines}), ["BTCUSDT", "ETHUSDT", "XTZUSDT"])
        self.assertEqual(len(klines), 3 * 2)
        self.assertTrue(all(int(p["start"]) >= ms(2026, 10, 16) for p in klines))
        self.assertEqual(self.net.count("funding/history"), 3)
        self.assertEqual(self.net.count("open-interest"), 3)
        self.assertEqual(len(self.lines("bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-16.csv.gz")) - 1, 1440)

    def test_new_month_is_sealed_from_daily_files_and_rest_for_the_missing_day(self):
        self.clock.set(secs(2026, 10, 31, 17, 0))
        self.fetch()  # October 1..30 as daily files
        self.clock.set(secs(2026, 11, 1, 17, 0))
        self.net.bybit.kline_calls.clear()
        with self.assertLogs(venues.log, "INFO") as logs:
            self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])
        btc = [p for p, _ in self.net.bybit.kline_calls if p["symbol"] == "BTCUSDT"]
        self.assertEqual([int(p["start"]) for p in btc], [ms(2026, 10, 31), ms(2026, 10, 31) + 1000 * MIN])
        october = self.lines("bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10.csv.gz")[1:]
        self.assertEqual([int(line.split(",")[0]) for line in october], list(range(ms(2026, 10, 1), ms(2026, 11, 1), MIN)))
        self.assertEqual(list((self.root / "bybit/klines_1m/BTCUSDT").glob("*-2026-10-*.csv.gz")), [])
        self.assertTrue(any("sealed from 30 daily files" in line for line in logs.output))
        # the ledger keeps no row of a deleted daily file
        self.assertFalse([k for k in self.ledger("bybit", "klines_1m") if "2026-10-" in k])
        luna = self.lines("bybit/klines_1m/LUNAUSDT/LUNAUSDT-1m-2026-10.csv.gz")[1:]
        self.assertEqual(int(luna[-1].split(",")[0]), ms(2026, 10, 3, 12))

    def test_daily_files_left_beside_a_sealed_month_are_swept(self):
        self.clock.set(secs(2026, 10, 31, 17, 0))
        self.fetch()
        stray_key = "bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10-05.csv.gz"
        stray = (self.root / stray_key).read_bytes()
        rec = self.ledger("bybit", "klines_1m")[stray_key]
        self.clock.set(secs(2026, 11, 1, 17, 0))
        self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])
        # a crash after the month landed but before its daily files went: one daily file and its row are back
        (self.root / stray_key).write_bytes(stray)
        with open(self.root / "manifests" / "bybit-klines_1m.done.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])
        self.assertFalse((self.root / stray_key).exists())
        self.assertNotIn(stray_key, self.ledger("bybit", "klines_1m"))

    def test_a_recorded_file_whose_window_grew_is_fetched_again_not_adopted(self):
        self.fetch()
        key = "bybit/klines_1m/LUNAUSDT/LUNAUSDT-1m-2026-10-03.csv.gz"
        self.assertEqual(len(self.lines(key)) - 1, 721)
        # LUNAUSDT is listed again: its last day now runs to midnight
        self.net.bybit.symbols["LUNAUSDT"] |= {"status": "Trading", "delivery": 0}
        self.clock.set(secs(2026, 10, 17, 16, 0))
        self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])
        self.assertEqual(len(self.lines(key)) - 1, 1440)
        self.assertNotEqual(self.ledger("bybit", "klines_1m")[key].get("note"), "adopted")

    def test_funding_paged_backwards_for_an_hourly_contract(self):
        self.net.bybit.add("HOURUSDT", ms(2026, 9, 1), funding_h=1)
        self.fetch()
        sep = self.lines("bybit/funding/HOURUSDT/HOURUSDT-funding-2026-09.csv.gz")[1:]
        self.assertEqual([int(line.split(",")[0]) for line in sep], list(range(ms(2026, 9, 1), ms(2026, 10, 1), HOUR)))
        pages = [url for _, url in self.net.calls if "funding/history" in url and "HOURUSDT" in url and f"endTime={ms(2026, 10, 1) - 1}" in url]
        self.assertEqual(len(pages), 1)
        self.assertEqual(sum("funding/history" in url and "HOURUSDT" in url for _, url in self.net.calls), 4 + 15)  # 720 rows / 200 a page, then a day each


class Resume(BybitCase):
    def test_lost_ledger_files_are_adopted_without_requests(self):
        self.fetch()
        (self.root / "manifests" / "bybit-klines_1m.done.jsonl").unlink()
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])
        ledger = self.ledger("bybit", "klines_1m")
        self.assertEqual(len(ledger), len(self.manifest("bybit", "klines_1m")))
        self.assertTrue(all(r.get("note") == "adopted" for r in ledger.values()))

    def test_a_damaged_file_is_fetched_again(self):
        self.fetch()
        key = "bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10-05.csv.gz"
        good = (self.root / key).read_bytes()
        (self.root / key).write_bytes(good[: len(good) // 2])
        self.net.bybit.kline_calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(len(self.net.bybit.kline_calls), 2)
        self.assertEqual((self.root / key).read_bytes(), good)  # gzip with mtime 0: the same bytes again

    def test_torn_ledger_tail_is_cut_and_the_file_adopted(self):
        self.fetch()
        path = self.root / "manifests" / "bybit-klines_1m.done.jsonl"
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(b"".join(lines[:-1]) + lines[-1][:20])
        self.net.calls.clear()
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        self.assertTrue(any("torn last line" in line for line in logs.output))
        self.assertEqual(self.net.calls, [])

    def test_manifest_that_does_not_match_its_summary_is_built_again(self):
        self.list()
        path = self.root / "manifests" / "bybit-funding.jsonl"
        path.write_bytes(path.read_bytes()[:-30])
        self.net.calls.clear()
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        self.assertTrue(any("does not match its summary" in line for line in logs.output))
        self.assertGreater(self.net.count("instruments-info"), 0)  # the universe was read again
        self.assertIsNotNone(venues.read_manifest("bybit", "funding"))


class Answers(BybitCase):
    def test_403_pauses_every_bybit_request_15_minutes_then_goes_on(self):
        self.list()
        began = self.clock.now()
        self.net.force("/v5/market/kline", (403, {}, b"access too frequent"))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        self.assertTrue(any("HTTP 403" in line for line in logs.output))
        self.assertGreaterEqual(self.clock.now() - began, 900)
        self.assertTrue((self.root / "manifests" / "bybit.complete").exists())

    def test_403_again_and_again_stops_bybit_after_three_bans(self):
        self.net.force("api.bybit.com", (403, {}, b"Forbidden"), times=1000)
        with self.assertLogs(venues.log, "ERROR") as logs:
            self.assertFalse(self.fetch())
        self.assertEqual(self.net.count("api.bybit.com"), venues.BAN_STRIKES + 1)
        self.assertTrue(any("refuses requests" in line for line in logs.output))
        self.assertFalse((self.root / "manifests" / "bybit.complete").exists())

    def test_403_during_the_data_walk_stops_without_flooding(self):
        self.list()
        self.net.calls.clear()
        self.net.force("/v5/market/kline", (403, {}, b"Forbidden"), times=1000)
        with self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(self.fetch())
        self.assertLessEqual(self.net.count("/v5/market/kline"), venues.BAN_STRIKES + 1 + venues.BYBIT_WORKERS)
        self.assertEqual(self.net.count("funding/history"), 0)  # the venue's run stopped

    def test_429_5xx_timeouts_and_rate_codes_back_off_and_retry(self):
        self.list()
        self.net.force("/v5/market/kline", (429, {}, b""))
        self.net.force("/v5/market/kline", (503, {}, b""))
        self.net.force("/v5/market/kline", venues.NetError("timed out"))
        self.net.force("/v5/market/kline", (200, {}, json.dumps({"retCode": 10006, "retMsg": "Too many visits"}).encode()))
        began = len(self.clock.slept)
        self.assertTrue(self.fetch())
        self.assertGreaterEqual(len([s for s in self.clock.slept[began:] if s >= 2]), 4)

    def test_error_code_fails_that_file_only_and_the_next_run_completes_it(self):
        self.list()
        self.net.force(f"symbol=ETHUSDT&interval=1&start={ms(2026, 10, 15)}", (200, {}, json.dumps({"retCode": 10001, "retMsg": "params error"}).encode()))
        with self.assertLogs(venues.log, "WARNING"):
            self.assertFalse(self.fetch())
        self.assertFalse((self.root / "bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-15.csv.gz").exists())
        self.assertTrue((self.root / "bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-14.csv.gz").exists())
        self.assertFalse((self.root / "manifests" / "bybit.complete").exists())
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "bybit.complete").exists())

    def test_a_row_of_the_wrong_shape_is_refused_and_nothing_written(self):
        self.list()
        bad = {"retCode": 0, "result": {"list": [[str(ms(2026, 10, 14) + 30_000), "1", "1", "1", "1", "1", "1"]]}}
        self.net.force(f"symbol=ETHUSDT&interval=1&start={ms(2026, 10, 14)}&", (200, {}, json.dumps(bad).encode()))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(self.fetch())
        self.assertTrue(any("not a whole minute" in line for line in logs.output))
        self.assertFalse((self.root / "bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-14.csv.gz").exists())

    def test_gzip_answers_are_decoded(self):
        self.list()
        self.assertTrue(self.fetch())  # the fake answers gzip whenever asked (Accept-Encoding: gzip)
        self.assertEqual(len(self.lines("bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-14.csv.gz")) - 1, 1440)


class FailedRefresh(BybitCase):
    def test_sync_works_from_the_last_manifests_when_the_universe_cannot_be_read(self):
        self.fetch()
        self.clock.set(secs(2026, 10, 17, 16, 0))
        self.net.force("instruments-info", (200, {}, json.dumps({"retCode": 10016, "retMsg": "server error"}).encode()))
        self.net.bybit.kline_calls.clear()
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])
        self.assertTrue(any("works from the last manifests" in line for line in logs.output))
        self.assertEqual(self.net.bybit.kline_calls, [])  # nothing new is planned; nothing is lost either
        self.assertTrue(venues.run_venues(["bybit"], "sync")["bybit"])  # the next night reads it again
        self.assertTrue((self.root / "bybit/klines_1m/BTCUSDT/BTCUSDT-1m-2026-10-16.csv.gz").exists())

    def test_fetch_without_manifests_needs_the_universe(self):
        self.net.force("instruments-info", (200, {}, json.dumps({"retCode": 10016, "retMsg": "server error"}).encode()))
        with self.assertLogs(venues.log, "ERROR"):
            self.assertFalse(self.fetch())
