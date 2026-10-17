"""OKX through the fake www.okx.com and static.okx.com: listing in UTC+8 windows of at most 10 days, zips
kept as published and verified (Content-MD5, ETag, size and zip parse check), the monthly funding patch,
recent-days sync, the ETag re-check, open interest from REST, refusals."""

import hashlib
import json

import venues
from tests.fakes import DAY, HOUR, STATIC, VenuesCase, make_zip, ms, secs, utc8

INSTS = ["BTC-USDT-SWAP", "ANC-USDT-SWAP", "ENJ-USDT-SWAP#OLD#1716451253696", "BTC-USD-SWAP", "AAPL-USDT-SWAP"] + [f"C{i}-USDT-SWAP" for i in range(8)]
CANDLE_DAYS = ("2021-09-01", "2021-09-02", "2022-01-01", "2022-01-02", "2026-10-13", "2026-10-14")
FUNDING_DAYS = ("2021-09-01", "2021-09-02", "2026-10-13", "2026-10-14")


def candle_key(day):
    return f"okx/candles_1m/ALLSWAP/allswap-candlesticks-{day}.zip"


class OkxCase(VenuesCase):
    def setUp(self):
        super().setUp()
        o = self.net.okx
        for day in CANDLE_DAYS:
            o.add_candle_day(day, INSTS)
        for day in FUNDING_DAYS:
            o.add_funding_day(day, ["BTC-USDT-SWAP", "ANC-USDT-SWAP"])
        o.add_monthly_funding("BTC-USDT-SWAP", "2022-01")
        o.add_monthly_funding("ANC-USDT-SWAP", "2022-01")
        o.add_instrument("BTC-USDT-SWAP", 1573557408000)
        o.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 10, 2, 30))
        o.add_instrument("BTC-USD-SWAP", 1535424203000, ct="inverse", settle="BTC")
        o.add_instrument("PRE-USDT-SWAP", 0, ct="", settle="", state="preopen")

    def fetch(self):
        return venues.run_venues(["okx"], "fetch")["okx"]

    def path_of(self, day, kind="candles"):
        table = self.net.okx.candle_days if kind == "candles" else self.net.okx.funding_days
        return table[day]


class Fetch(OkxCase):
    def test_fetch_keeps_the_zips_as_published_and_verified(self):
        self.assertTrue(self.fetch())
        self.assertTrue((self.root / "manifests" / "okx.complete").exists())
        for day in CANDLE_DAYS:
            self.assertEqual((self.root / candle_key(day)).read_bytes(), self.net.okx.files[self.path_of(day)])
        for day in FUNDING_DAYS:
            self.assertTrue((self.root / f"okx/funding/ALLSWAP/allswap-fundingrates-{day}.zip").exists())
        ledger = self.ledger("okx", "candles_1m")
        rec = ledger[candle_key("2021-09-01")]
        self.assertEqual(rec["md5"], hashlib.md5((self.root / rec["key"]).read_bytes()).hexdigest())
        self.assertEqual(rec["checksum"], "content-md5")
        self.assertTrue(rec["url"].endswith("?v=1001"))
        gets = [c for c in self.net.okx.static_calls if c[0] == "GET"]
        self.assertEqual(len(gets), len(CANDLE_DAYS) + len(FUNDING_DAYS) + 2)
        self.assertTrue(all(existed for _, _, existed in gets), "a file was fetched before the manifests were written")
        self.assertFalse(list(self.root.rglob("*.part")) + list(self.root.rglob("*.tmp")))
        snap = self.root / "okx" / "instruments" / "ALL" / "instruments-SWAP-2026-10-16.json.gz"
        self.assertTrue(snap.exists())

    def test_listing_uses_utc8_windows_of_at_most_10_days_over_the_whole_archive(self):
        self.fetch()
        for module in ("2", "3"):
            calls = sorted((int(p["begin"]), int(p["end"])) for p in self.net.okx.listing_calls if p["module"] == module and p["dateAggrType"] == "daily")
            self.assertEqual(calls[0][0], utc8("2021-09-01"))
            self.assertEqual(calls[-1][1], utc8("2026-10-17"))  # 17:00 UTC on Oct 16 is Oct 17 in UTC+8
            for (b1, e1), (b2, _) in zip(calls, calls[1:]):
                self.assertLessEqual(e1 - b1, 9 * DAY)
                self.assertEqual(b2, e1 + DAY)
        summary = json.loads((self.root / "manifests" / "okx-candles_1m.summary.json").read_text())
        self.assertIn("2021-09-03", summary["days_without_file"])
        self.assertNotIn("2021-09-01", summary["days_without_file"])
        self.assertEqual([r["period"] for r in self.manifest("okx", "candles_1m")], list(CANDLE_DAYS))

    def test_funding_gap_is_patched_with_monthly_family_files_once(self):
        self.fetch()
        monthly = [p for p in self.net.okx.listing_calls if p["dateAggrType"] == "monthly"]
        self.assertEqual([len(p["instFamilyList"].split(",")) for p in monthly], [10, 2])
        families = {f for p in monthly for f in p["instFamilyList"].split(",")}
        self.assertEqual(families, {"BTC-USDT", "ANC-USDT", "ENJ-USDT", "AAPL-USDT"} | {f"C{i}-USDT" for i in range(8)})
        self.assertTrue(all(p["module"] == "3" and p["begin"] == p["end"] == str(utc8("2022-01-01")) for p in monthly))
        for inst in ("BTC-USDT-SWAP", "ANC-USDT-SWAP"):
            self.assertTrue((self.root / f"okx/funding/{inst}/{inst}-fundingrates-2022-01.zip").exists())
        state = json.loads((self.root / "manifests" / "okx-funding-patch.json").read_text())
        self.assertEqual(state["2022-01"]["files"], 2)
        self.net.okx.listing_calls.clear()
        self.clock.set(secs(2026, 10, 17, 17))
        venues.run_venues(["okx"], "sync")
        self.assertEqual([p for p in self.net.okx.listing_calls if p["dateAggrType"] == "monthly"], [])

    def test_second_fetch_makes_no_request(self):
        self.fetch()
        self.net.calls.clear()
        self.assertTrue(self.fetch())
        self.assertEqual(self.net.calls, [])

    def test_open_interest_daily_and_hourly_files(self):
        self.fetch()
        jan = self.lines("okx/open_interest_1d/BTC-USDT-SWAP/BTC-USDT-SWAP-oi-1d-2024-01.csv.gz")
        self.assertEqual(jan[0], "timestamp_ms,oi_contracts,oi_ccy,oi_usd")
        self.assertEqual([int(line.split(",")[0]) for line in jan[1:]], [ms(2024, 1, d, 16) for d in range(1, 32)])
        self.assertFalse(list((self.root / "okx/open_interest_1d").glob("ETH-USDT-SWAP/*")))  # no complete month yet
        sep = self.lines("okx/open_interest_1h/BTC-USDT-SWAP/BTC-USDT-SWAP-oi-1h-2026-09.csv.gz")
        self.assertEqual(len(sep) - 1, 30 * 24)
        eth = self.lines("okx/open_interest_1h/ETH-USDT-SWAP/ETH-USDT-SWAP-oi-1h-2026-10-10.csv.gz")
        self.assertEqual(int(eth[1].split(",")[0]), ms(2026, 10, 10, 3))  # listed 02:30: from the next whole hour
        aug = self.lines("okx/open_interest_1h/BTC-USDT-SWAP/BTC-USDT-SWAP-oi-1h-2026-08.csv.gz")
        self.assertEqual(int(aug[1].split(",")[0]), ms(2026, 8, 22))  # 55 days back on the first sync
        for p in self.net.okx.rubik_calls:
            step = DAY if p["period"] == "1D" else HOUR
            self.assertLessEqual(int(p["end"]) - int(p["begin"]) - 1, 99 * step)
            self.assertEqual(p["limit"], "100")
        self.assertFalse([k for k in json.loads((self.root / "manifests" / "okx-universe.json").read_text()) if "USD-SWAP" in k or "PRE" in k])


class Verification(OkxCase):
    def test_md5_mismatch_is_not_kept_and_the_next_run_gets_it(self):
        path = self.path_of("2021-09-02")
        good = self.net.okx.files[path]
        self.net.okx.served[path] = bytes(b ^ 0xFF for b in good)  # same length, other bytes
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(self.fetch())
        self.assertTrue(any("md5" in line for line in logs.output))
        self.assertFalse((self.root / candle_key("2021-09-02")).exists())
        self.assertTrue((self.root / candle_key("2021-09-01")).exists())
        self.assertFalse(list(self.root.rglob("*.part")))
        self.assertFalse((self.root / "manifests" / "okx.complete").exists())
        del self.net.okx.served[path]
        self.assertTrue(self.fetch())
        self.assertEqual((self.root / candle_key("2021-09-02")).read_bytes(), good)

    def test_without_checksum_headers_size_and_zip_parse_check_decide(self):
        good, bad = self.path_of("2026-10-13"), self.path_of("2026-10-14")
        self.net.okx.no_checksum |= {good, bad}
        self.net.okx.served[bad] = b"x" * len(self.net.okx.files[bad])
        with self.assertLogs(venues.log, "WARNING"):
            self.assertFalse(self.fetch())
        self.assertEqual(self.ledger("okx", "candles_1m")[candle_key("2026-10-13")]["checksum"], "none")
        self.assertFalse((self.root / candle_key("2026-10-14")).exists())

    def test_a_listed_file_that_is_gone_is_reported_and_asked_again(self):
        self.net.force(self.path_of("2021-09-01"), (404, {}, b"<Error><Code>NoSuchKey</Code></Error>"))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertFalse(self.fetch())
        self.assertTrue(any("HTTP 404" in line for line in logs.output))
        self.assertFalse((self.root / "manifests" / "okx.complete").exists())
        self.assertTrue(self.fetch())  # listed again next run: fetched then
        self.assertTrue((self.root / candle_key("2021-09-01")).exists())

    def test_listing_entries_off_the_okx_archive_are_refused(self):
        self.net.okx.extra_listing = [
            {"filename": "allswap-candlesticks-2026-10-12.zip", "sizeMB": "1", "url": "https://evil.example.com/cdn/okex/traderecords/candlesticks/daily/20261012/allswap-candlesticks-2026-10-12.zip"},
            {"filename": "../allswap-candlesticks-2026-10-11.zip", "sizeMB": "1", "url": f"{STATIC}/cdn/okex/traderecords/candlesticks/daily/20261011/../allswap-candlesticks-2026-10-11.zip"},
            {"filename": "allswap-candlesticks-2026-10-10.zip", "sizeMB": "1", "url": f"{STATIC}/cdn/okex/traderecords/candlesticks/daily/20261010/other.zip"},
        ]
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(self.fetch())
        self.assertTrue(any("listing entry refused" in line for line in logs.output))
        self.assertEqual([r["period"] for r in self.manifest("okx", "candles_1m")], list(CANDLE_DAYS))
        self.assertFalse([u for _, u in self.net.calls if "evil" in u or "other.zip" in u])


class Sync(OkxCase):
    def test_sync_lists_only_recent_days_and_fetches_the_new_ones(self):
        self.fetch()
        self.net.okx.add_candle_day("2026-10-15", INSTS)
        self.net.okx.add_funding_day("2026-10-15", ["BTC-USDT-SWAP"])
        self.clock.set(secs(2026, 10, 17, 16))
        self.net.okx.listing_calls.clear()
        self.net.okx.static_calls.clear()
        self.assertTrue(venues.run_venues(["okx"], "sync")["okx"])
        self.assertEqual(len(self.net.okx.listing_calls), 4)  # 20 days = 2 windows, for candles and funding
        gets = [path for method, path, _ in self.net.okx.static_calls if method == "GET"]
        self.assertEqual(sorted(gets), sorted([self.net.okx.candle_days["2026-10-15"], self.net.okx.funding_days["2026-10-15"]]))
        self.assertTrue((self.root / candle_key("2026-10-15")).exists())
        self.assertFalse([c for c in self.net.okx.static_calls if c[0] == "HEAD"])  # the ETag check is due in 30 days

    def test_monthly_etag_check_fetches_a_republished_file_again(self):
        self.fetch()
        path = self.path_of("2021-09-01")
        self.net.okx.files[path] = make_zip("allswap-candlesticks-2021-09-01.csv", "instrument_name,open,high,low,close,vol,vol_ccy,vol_quote,open_time,confirm\nBTC-USDT-SWAP,1,1,1,1,1,1,1,1630425600000,1\n")
        state = self.root / "manifests" / "okx-recheck.json"
        old = {k: v - 31 * 86_400 for k, v in json.loads(state.read_text()).items()}
        state.write_text(json.dumps(old))
        self.net.okx.static_calls.clear()
        with self.assertLogs(venues.log, "INFO") as logs:
            self.assertTrue(venues.run_venues(["okx"], "sync")["okx"])
        heads = [c for c in self.net.okx.static_calls if c[0] == "HEAD"]
        self.assertEqual(len(heads), len(CANDLE_DAYS) + len(FUNDING_DAYS) + 2)
        self.assertTrue(any("re-published" in line for line in logs.output))
        self.assertEqual((self.root / candle_key("2021-09-01")).read_bytes(), self.net.okx.files[path])
        self.assertEqual(self.ledger("okx", "candles_1m")[candle_key("2021-09-01")]["md5"], hashlib.md5(self.net.okx.files[path]).hexdigest())

    def test_an_instrument_that_vanishes_is_kept_as_gone_and_51001_is_recorded_as_no_data(self):
        self.fetch()
        self.net.okx.instruments = [i for i in self.net.okx.instruments if i["instId"] != "ETH-USDT-SWAP"]
        self.clock.set(secs(2026, 10, 17, 16))
        self.assertTrue(venues.run_venues(["okx"], "sync")["okx"])
        universe = json.loads((self.root / "manifests" / "okx-universe.json").read_text())
        self.assertEqual(universe["ETH-USDT-SWAP"]["gone"], ms(2026, 10, 17))
        key = "okx/open_interest_1h/ETH-USDT-SWAP/ETH-USDT-SWAP-oi-1h-2026-10-16.csv.gz"
        self.assertEqual(self.lines(key), ["timestamp_ms,oi_contracts,oi_ccy,oi_usd"])
        self.assertTrue(self.ledger("okx", "open_interest_1h")[key]["note"].startswith("nodata"))
        self.clock.set(secs(2026, 10, 18, 16))
        self.net.okx.rubik_calls.clear()
        venues.run_venues(["okx"], "sync")
        self.assertFalse([p for p in self.net.okx.rubik_calls if p["instId"] == "ETH-USDT-SWAP"])

    def test_hourly_open_interest_older_than_okx_keeps_is_not_asked(self):
        self.fetch()
        self.clock.set(secs(2026, 12, 30, 16))  # the loop was down for 2 months
        (self.root / "manifests" / "okx-open_interest_1h.done.jsonl").unlink()
        for f in (self.root / "okx" / "open_interest_1h").rglob("*.csv.gz"):
            f.unlink()
        self.net.okx.rubik_calls.clear()
        self.assertTrue(venues.run_venues(["okx"], "sync")["okx"])
        hourly = [p for p in self.net.okx.rubik_calls if p["period"] == "1H"]
        self.assertTrue(hourly)
        self.assertTrue(all(int(p["begin"]) + 1 >= ms(2026, 12, 30) - venues.OKX_OI_1H_REACH_DAYS * DAY for p in hourly))


class FailedListing(OkxCase):
    def test_sync_works_from_the_last_manifest_when_a_listing_or_the_instruments_fail(self):
        self.fetch()
        self.clock.set(secs(2026, 10, 17, 16))
        self.net.calls.clear()
        self.net.force("/api/v5/public/instruments", (200, {}, json.dumps({"code": "50001", "msg": "service unavailable", "data": []}).encode()))
        self.net.force("module=2", (200, {}, json.dumps({"code": "50001", "msg": "service unavailable", "data": []}).encode()))
        with self.assertLogs(venues.log, "WARNING") as logs:
            self.assertTrue(venues.run_venues(["okx"], "sync")["okx"])
        text = " | ".join(logs.output)
        self.assertIn("works from the last universe", text)
        self.assertIn("works from the last manifest", text)
        self.assertEqual(self.net.count("module=3"), 2)  # funding was still listed
