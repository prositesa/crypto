"""The parts both venues share: planning, keys that would leave ROOT, atomic writes, the ledger, the byte
cap and request pacing, the single-instance lock, the daily loop and the command line."""

import contextlib
import fcntl
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import venues
from tests.fakes import DAY, HOUR, MIN, NOW, FakeClock, VenuesCase, ms, secs

HERE = Path(__file__).resolve().parent.parent


class Planning(VenuesCase):
    def test_months_then_days_and_nothing_past_today(self):
        ds = venues.BYBIT_DATASETS[0]
        today = ms(2026, 10, 16)
        units = venues.plan_units(ds, "BTCUSDT", ms(2026, 8, 31, 23, 59), ms(2026, 12, 1), today)
        self.assertEqual([u["kind"] for u in units], ["m", "m"] + ["d"] * 15)
        self.assertEqual((units[0]["start"], units[0]["end"]), (ms(2026, 8, 31, 23, 59), ms(2026, 9, 1)))
        self.assertEqual(units[-1]["end"], today)
        for a, b in zip(units, units[1:]):
            self.assertEqual(a["end"], b["start"])  # the files tile the symbol's life without overlap

    def test_monthly_only_dataset_keeps_no_current_month(self):
        oi1d = venues.OKX_REST_DATASETS[0]
        units = venues.plan_units(oi1d, "BTC-USDT-SWAP", venues.OKX_OI_1D_FROM, ms(2026, 10, 16), ms(2026, 10, 16))
        self.assertEqual(len(units), 33)  # 2024-01 .. 2026-09
        self.assertTrue(all(u["kind"] == "m" for u in units))

    def test_empty_when_the_life_ends_before_it_starts(self):
        ds = venues.BYBIT_DATASETS[0]
        self.assertEqual(venues.plan_units(ds, "X", ms(2026, 10, 5), ms(2026, 10, 5), ms(2026, 10, 16)), [])

    def test_utc8_days(self):
        self.assertEqual(venues.utc8_ms(venues.dt.date(2026, 10, 14)), 1791907200000)  # the listing's dateTs
        self.assertEqual(venues.utc8_today().isoformat(), "2026-10-17")  # 17:00 UTC is 01:00 the next day


class Keys(VenuesCase):
    def test_keys_of_another_shape_are_refused(self):
        for key in ("bybit/../x/y.csv.gz", "/etc/passwd", "bybit/a/b", "evil/a/b/c.zip", "bybit/a/b/.hidden",
                    "bybit/a/b/c/d.zip", "bybit/a/../c.zip", "okx/a/b/..zip", "bybit/a b/c/d.zip", ""):
            with self.subTest(key=key), self.assertLogs(venues.log, "WARNING"):
                self.assertIsNone(venues.safe_path(key))

    def test_a_folder_or_file_linked_outside_root_is_refused(self):
        outside = self.base / "outside"
        outside.mkdir()
        (self.root / "bybit" / "klines_1m").mkdir(parents=True)
        (self.root / "bybit" / "klines_1m" / "LINKUSDT").symlink_to(outside, target_is_directory=True)
        with self.assertLogs(venues.log, "WARNING"):
            self.assertIsNone(venues.safe_path("bybit/klines_1m/LINKUSDT/LINKUSDT-1m-2026-09.csv.gz"))
        (self.root / "bybit" / "klines_1m" / "BTCUSDT").mkdir()
        (self.root / "bybit" / "klines_1m" / "BTCUSDT" / "f.csv.gz").symlink_to(outside / "f")
        with self.assertLogs(venues.log, "WARNING"):
            self.assertIsNone(venues.safe_path("bybit/klines_1m/BTCUSDT/f.csv.gz"))
        self.assertEqual(venues.safe_path("bybit/klines_1m/BTCUSDT/g.csv.gz"), self.root / "bybit/klines_1m/BTCUSDT/g.csv.gz")

    def test_a_manifest_row_with_a_bad_key_is_skipped_not_written(self):
        venues.write_manifest("bybit", "klines_1m", [{"key": "bybit/klines_1m/../../../escape.csv.gz", "symbol": "X", "start": 0, "end": MIN, "kind": "d"}])
        rows = venues.read_manifest("bybit", "klines_1m")
        with self.assertLogs(venues.log, "WARNING"):
            counts = venues.run_rest(venues.Ctx(), venues.BYBIT_DATASETS[0], rows, 1)
        self.assertEqual(counts, {"invalid": 1})
        self.assertFalse((self.base / "escape.csv.gz").exists())
        self.assertEqual(self.net.calls, [])


class Files(VenuesCase):
    def test_write_atomic_leaves_no_tmp(self):
        path = self.root / "a" / "b.json"
        venues.write_atomic(path, b"one")
        venues.write_atomic(path, b"two")
        self.assertEqual(path.read_bytes(), b"two")
        self.assertEqual([p.name for p in path.parent.iterdir()], ["b.json"])

    def test_ledger_last_row_wins_and_compaction_drops_rows_of_missing_files(self):
        ledger = venues.Ledger("bybit", "klines_1m")
        for name in ("a", "b"):
            path = self.root / "bybit" / "klines_1m" / "X" / f"{name}.csv.gz"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
            ledger.add({"key": f"bybit/klines_1m/X/{name}.csv.gz", "bytes": 1})
        ledger.add({"key": "bybit/klines_1m/X/a.csv.gz", "bytes": 2})
        (self.root / "bybit" / "klines_1m" / "X" / "b.csv.gz").unlink()
        ledger.compact()
        again = venues.Ledger("bybit", "klines_1m")
        self.assertEqual(again.rows, {"bybit/klines_1m/X/a.csv.gz": {"key": "bybit/klines_1m/X/a.csv.gz", "bytes": 2}})

    def test_unit_read_check_rejects_rows_outside_or_out_of_order(self):
        ds = venues.BYBIT_DATASETS[1]
        path = self.root / "f.csv.gz"
        for body, ok in (
            ("1000,0.1\n2000,0.2\n", True), ("2000,0.2\n1000,0.1\n", False), ("1000,0.1\n9000,0.2\n", False),
            ("1000,0.1,7\n", False), ("x,0.1\n", False), ("1000,0.1", False),
        ):
            path.write_bytes(venues.gzip.compress((ds.header + "\n" + body).encode()))
            with self.subTest(body=body):
                if ok:
                    self.assertEqual(len(venues.read_unit(path, ds.header, 1000, 3000)), 2)
                else:
                    with self.assertRaises(venues.DataError):
                        venues.read_unit(path, ds.header, 1000, 3000)


class Pacing(VenuesCase):
    def test_byte_cap(self):
        bucket = venues.Bucket(1000)
        bucket.take(500)
        self.assertEqual(self.clock.slept, [])
        bucket.take(1500)
        self.assertAlmostEqual(sum(self.clock.slept), 1.0)
        bucket.take(100_000)  # any size works (debt), at the cap's pace
        self.assertAlmostEqual(sum(self.clock.slept), 101.0)

    def test_pacer_spacing_ban_and_block(self):
        pacer = venues.Pacer("t", 10)
        for _ in range(5):
            pacer.wait()
        self.assertAlmostEqual(sum(self.clock.slept), 0.4, places=5)
        pacer.ban(900)
        pacer.ban(900)  # a second 403 inside the same pause counts once
        self.assertEqual(pacer.strikes, 1)
        before = self.clock.now()
        pacer.wait()
        self.assertGreaterEqual(self.clock.now() - before, 899)
        pacer.ban(900)
        self.clock.sleep(901)
        pacer.ban(900)
        with self.assertRaises(venues.Blocked):
            pacer.wait()

    def test_default_pace_is_far_below_the_documented_limits(self):
        self.assertLessEqual(venues.BYBIT_RPS, 120 / 10)  # Bybit: 600 per 5 s per IP
        self.assertLessEqual(venues.OKX_LIST_PER_S, 2.5 / 2)  # OKX listing: 5 per 2 s
        self.assertLessEqual(venues.OKX_RPS, 5)  # OKX rubik: 10 per 2 s
        self.assertEqual(venues.RATE_BYTES_S, 60 * 1_000_000 / 8)


class Loop(VenuesCase):
    def test_next_sync_is_16_utc(self):
        self.assertEqual(venues.next_sync(secs(2026, 10, 16, 15, 59)), secs(2026, 10, 16, 16, 0))
        self.assertEqual(venues.next_sync(secs(2026, 10, 16, 16, 0)), secs(2026, 10, 17, 16, 0))
        self.assertEqual(venues.next_sync(NOW), secs(2026, 10, 17, 16, 0))

    def test_loop_survives_a_failed_night(self):
        class Stop(BaseException):
            pass

        class StoppingClock(FakeClock):
            def sleep(self, seconds):
                self.slept.append(seconds)
                if len(self.slept) == 3:
                    raise Stop
                self.t += seconds

        clock = StoppingClock(NOW)
        nights = mock.Mock(side_effect=[RuntimeError("router lost its line"), {"bybit": True, "okx": True}])
        with mock.patch.object(venues, "CLOCK", clock), mock.patch.object(venues, "sync", nights), open(self.root / ".venues.lock", "a") as work:
            with self.assertLogs(venues.log, "ERROR") as logs, self.assertRaises(Stop):
                venues.loop(work)
        self.assertEqual(nights.call_count, 2)
        self.assertTrue(any("router lost its line" in line for line in logs.output))
        self.assertEqual(clock.slept[:2], [secs(2026, 10, 17, 16) - NOW, 86_400])


class CommandLine(VenuesCase):
    def setUp(self):
        super().setUp()
        self.net.bybit.add("ETHUSDT", ms(2026, 10, 14))
        self.net.bybit.add("OLDUSDT", ms(2026, 9, 30, 23), status="Closed", delivery=ms(2026, 10, 1, 1))
        self.net.okx.add_candle_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_funding_day("2026-10-14", ["ETH-USDT-SWAP"])
        self.net.okx.add_instrument("ETH-USDT-SWAP", ms(2026, 10, 13))

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = venues.main(list(argv))
        return code, out.getvalue()

    def test_usage(self):
        for argv in ([], ["fetch"], ["fetch", "binance"], ["list"], ["list", "bybit", "okx"], ["sync", "x"], ["nope"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                venues.main(argv)

    def test_fetch_both_venues_logs_to_root_and_marks_both_complete(self):
        code, out = self.main("fetch", "bybit", "okx")
        self.assertEqual(code, 0, out)
        self.assertIn("bybit: complete", out)
        self.assertIn("okx: complete", out)
        for venue in venues.VENUES:
            self.assertTrue((self.root / "manifests" / f"{venue}.complete").exists())
        log = (self.root / "venues.log").read_text()
        self.assertIn("bybit fetch finished", log)
        self.assertIn("okx fetch finished", log)
        self.assertEqual(venues.log.handlers[-1].__class__.__name__, "NullHandler")  # the file handler is gone again

    def test_sync_runs_both_venues(self):
        (self.root / "venues.enabled").write_text("bybit,okx\n")
        self.main("fetch", "bybit", "okx")
        self.clock.set(secs(2026, 10, 17, 16))
        self.net.calls.clear()
        code, out = self.main("sync")
        self.assertEqual(code, 0, out)
        self.assertGreater(self.net.count("api.bybit.com"), 0)
        self.assertGreater(self.net.count("www.okx.com"), 0)
        self.assertTrue((self.root / "bybit/klines_1m/ETHUSDT/ETHUSDT-1m-2026-10-16.csv.gz").exists())

    def test_sync_without_venues_enabled_touches_okx_only(self):
        self.main("fetch", "okx")
        self.clock.set(secs(2026, 10, 17, 16))
        self.net.calls.clear()
        code, out = self.main("sync")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.net.count("api.bybit.com"), 0)
        self.assertGreater(self.net.count("www.okx.com"), 0)

    def test_list_prints_the_totals(self):
        code, out = self.main("list", "okx")
        self.assertEqual(code, 0)
        self.assertIn("okx candles_1m:", out)
        self.assertIn("est_gb", out)
        self.assertFalse((self.root / "okx" / "candles_1m").exists())

    def test_a_second_instance_starts_nothing(self):
        with open(self.root / ".venues.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            code, out = self.main("fetch", "bybit")
        self.assertEqual(code, 0)
        self.assertIn("another venues process runs", out)
        self.assertEqual(self.net.calls, [])

    def test_a_second_loop_starts_nothing(self):
        with open(self.root / ".venues-loop.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with mock.patch.object(venues, "loop", side_effect=AssertionError("a second loop ran")):
                code, out = self.main("loop")
        self.assertEqual(code, 0)
        self.assertIn("another venues loop runs", out)

    def test_one_venue_failing_does_not_stop_the_other(self):
        self.net.force("api.bybit.com", (403, {}, b"Forbidden"), times=1000)
        with self.assertLogs(venues.log, "ERROR"):
            code, out = self.main("fetch", "bybit", "okx")
        self.assertEqual(code, 1)
        self.assertIn("bybit: NOT complete", out)
        self.assertIn("okx: complete", out)

    def test_root_comes_from_the_environment(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import venues; print(venues.ROOT, venues.RATE_BYTES_S)"
        env = {k: v for k, v in os.environ.items() if not k.startswith("VENUES_")}
        default = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(default.stdout.split(), ["/data/archive", "7500000.0"])
        env |= {"VENUES_ROOT": str(self.base / "elsewhere"), "VENUES_MBIT": "8"}
        moved = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(moved.stdout.split(), [str(self.base / "elsewhere"), "1000000.0"])


class ManifestSummary(VenuesCase):
    def test_summary_holds_rows_and_sha256(self):
        rows = [{"key": "bybit/klines_1m/X/X-1m-2026-09.csv.gz", "start": 0, "end": DAY, "symbol": "X", "kind": "m"}]
        venues.write_manifest("bybit", "klines_1m", rows, {"estimate": {"files": 1}})
        summary = json.loads((self.root / "manifests" / "bybit-klines_1m.summary.json").read_text())
        self.assertEqual(summary["rows"], 1)
        self.assertEqual(summary["sha256"], venues.hashlib.sha256((self.root / "manifests" / "bybit-klines_1m.jsonl").read_bytes()).hexdigest())
        self.assertEqual(venues.read_manifest("bybit", "klines_1m"), rows)
        (self.root / "manifests" / "bybit-klines_1m.summary.json").write_text("{}")
        with self.assertLogs(venues.log, "WARNING"):
            self.assertIsNone(venues.read_manifest("bybit", "klines_1m"))
        self.assertEqual(HOUR, 60 * MIN)
