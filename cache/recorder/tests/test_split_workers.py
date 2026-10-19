"""New Kraken split: coverage, exclusive ownership, gap meaning, compatibility and real helper recovery."""
import asyncio
import contextlib
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv
from tests.test_xv_tops import FakeFiles, FakeSocket, FakeVenue, FixedCheck, MS, SOL_SNAPSHOT, top
from tests.test_restart_recorder import RestartRecorder, FAKE_XV, FOREIGN, ALL


class SplitWorkerTests(unittest.TestCase):
    def test_complete_disjoint_coverage_and_all_ownership_paths(self):
        groups = list(map(set, xv.KRAKEN_WORKERS.values()))
        self.assertEqual(list(map(len, groups)), [2, 11])
        self.assertFalse(groups[0] & groups[1])
        self.assertEqual(set.union(*groups), {r["kraken"] for r in xv.NAME_TABLE.values()})
        self.assertEqual(groups[0], {"PF_XBTUSD", "PF_ETHUSD"})
        for path_of in (xv.venue_folder, xv.summary_folder, xv.log_path, xv.lock_name):
            self.assertEqual(len({path_of(worker) for worker in xv.WORKERS}), 5)
        self.assertNotIn(xv.venue_folder("kraken"), {xv.venue_folder(w) for w in xv.KRAKEN_WORKERS})

    def test_every_global_gap_cause_is_scoped_including_the_single_index(self):
        for worker in xv.KRAKEN_WORKERS:
            for reason in ("start", "reconnect", "disk_reserve", "silent"):
                files = FakeFiles()
                guard = types.SimpleNamespace(paused_from=1)
                sink = xv.WorkerSink(files, worker, guard=guard)
                if reason == "disk_reserve":
                    sink._reserve_pause("kraken")
                    sink.close(2 * MS)
                elif reason == "silent":
                    sink.silent("kraken", 1, 2 * MS)
                else:
                    sink.open_gap("kraken", None, 1, reason)
                    sink.close(2 * MS)
                self.assertEqual({row["symbol"] for row in files.lines}, set(sink.scope))
                self.assertTrue(all(row["gap"] == "kraken" and row["why"] == reason for row in files.lines))
                self.assertNotIn(None, {row["symbol"] for row in files.lines})
                self.assertEqual(xv.KRAKEN_USDT_INDEX in sink.scope, worker == "kraken-btc-eth")

    def test_worker_metadata_readback_summaries_and_other_venues_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            files = xv.DayFile(Path(folder), worker="kraken-btc-eth")
            sink = xv.WorkerSink(files, "kraken-btc-eth")
            sink.top("kraken", "PF_XBTUSD", top("100", "101"), 1000, 1_000 * MS)
            sink.index("kraken", "PF_USDTUSD", "0.999", 1000, 1_000 * MS)
            sink.lag({"lag": "kraken", "loop_p99_ms": 1, "rt_ns": 1_000 * MS})
            sink.close(1100 * MS)
            path = next(Path(folder).glob("*.jsonl"))
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertTrue(all(row["worker"] == "kraken-btc-eth" for row in rows))
            summaries = [json.loads(line) for line in xv.summary_lines([path])]
            self.assertTrue(all(row.get("worker") == "kraken-btc-eth" for row in summaries if "bid" in row))
        files = FakeFiles()
        plain = xv.Sink(files)
        plain.top("bybit", "BTCUSDT", top("100", "101"), 1000, 1000 * MS)
        self.assertNotIn("worker", files.lines[0])

    def test_reject_cross_partition_books_fx_and_gap(self):
        sink = xv.WorkerSink(FakeFiles(), "kraken-other")
        for call in (
            lambda: sink.top("kraken", "PF_XBTUSD", top("1", "2"), 1, MS),
            lambda: sink.index("kraken", xv.KRAKEN_USDT_INDEX, "1", 1, MS),
            lambda: sink.open_gap("kraken", "PF_ETHUSD", 1, "seq"),
        ):
            with self.assertRaises(ValueError):
                call()

    def test_legacy_exclusive_and_new_shared_gates_cannot_overlap_or_rewrite_pid(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(xv, "ROOT", Path(folder)):
            legacy = xv.take_lock(xv.ROOT / xv.lock_name("kraken"))
            before = (xv.ROOT / xv.lock_name("kraken")).read_bytes()
            self.assertIsNone(xv.take_legacy_guard())
            self.assertEqual((xv.ROOT / xv.lock_name("kraken")).read_bytes(), before)
            legacy.close()
            first, second = xv.take_legacy_guard(), xv.take_legacy_guard()
            self.assertIsNotNone(first)
            self.assertIsNotNone(second)
            self.assertEqual((xv.ROOT / xv.lock_name("kraken")).read_bytes(), before)
            self.assertIsNone(xv.take_lock(xv.ROOT / xv.lock_name("kraken")))
            first.close()
            self.assertIsNone(xv.take_lock(xv.ROOT / xv.lock_name("kraken")))
            second.close()
            lock = xv.take_lock(xv.ROOT / xv.lock_name("kraken"))
            self.assertIsNotNone(lock)
            lock.close()

    def test_old_process_refusal_releases_new_own_lock_before_network(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(xv, "ROOT", Path(folder)), \
                mock.patch.object(xv, "setup_logging") as setup, mock.patch.object(xv, "NameCheck", side_effect=AssertionError("network")):
            legacy = xv.take_lock(xv.ROOT / xv.lock_name("kraken"))
            asyncio.run(xv.main("kraken", worker="kraken-btc-eth"))
            own = xv.take_lock(xv.ROOT / xv.lock_name("kraken-btc-eth"))
            self.assertIsNotNone(own)
            setup.assert_not_called()
            self.assertFalse((xv.ROOT / "xv").exists())
            own.close()
            legacy.close()

    def test_duplicate_worker_refuses_before_any_log_or_day_file_open(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(xv, "ROOT", Path(folder)), \
                mock.patch.object(xv, "setup_logging") as setup, mock.patch.object(xv, "NameCheck", side_effect=AssertionError("network")):
            own = xv.take_lock(xv.ROOT / xv.lock_name("kraken-btc-eth"))
            gate = xv.take_legacy_guard()
            asyncio.run(xv.main("kraken", worker="kraken-btc-eth"))
            setup.assert_not_called()
            self.assertFalse((xv.ROOT / "xv").exists())
            self.assertIsNone(xv.take_lock(xv.ROOT / xv.lock_name("kraken-btc-eth")))
            gate.close()
            own.close()

    def test_layout_contract_is_offline_and_identifies_legacy_history_and_single_fx_owner(self):
        layout = xv.worker_layout()
        self.assertFalse(layout["legacy_kraken_history"]["active_writer"])
        self.assertEqual(sum(w["index_symbol"] == xv.KRAKEN_USDT_INDEX for w in layout["workers"]), 1)
        self.assertEqual({w["worker"] for w in layout["workers"]}, set(xv.WORKERS))
        with mock.patch.object(xv, "take_lock", side_effect=AssertionError("lock")), mock.patch.object(xv.urllib.request, "urlopen", side_effect=AssertionError("network")):
            with mock.patch("builtins.print") as printer:
                self.assertEqual(xv.cli(["--layout"]), 0)
            self.assertEqual(json.loads(printer.call_args.args[0]), layout)

    def test_migration_and_rollback_forward_gap_start_uses_latest_preserved_history(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(xv, "ROOT", Path(folder)), mock.patch.object(xv, "now_ms", return_value=999999):
            owner = "kraken-btc-eth"
            self.assertEqual(asyncio.run(xv.start_record_ms(owner)), 999999)
            legacy = xv.venue_folder("kraken")
            legacy.mkdir(parents=True)
            (legacy / "2026-10-19.jsonl").write_text(json.dumps({"rt_ns": 1000 * MS}) + "\n")
            self.assertEqual(asyncio.run(xv.start_record_ms(owner)), 1000)
            own = xv.venue_folder(owner)
            own.mkdir(parents=True)
            path = own / "2026-10-19.jsonl"
            path.write_text(json.dumps({"rt_ns": 800 * MS}) + "\n")
            self.assertEqual(asyncio.run(xv.start_record_ms(owner)), 1000)
            path.write_text(json.dumps({"rt_ns": 1200 * MS}) + "\n")
            self.assertEqual(asyncio.run(xv.start_record_ms(owner)), 1200)

    def test_only_major_worker_maintains_legacy_finished_days_and_summaries(self):
        for worker in xv.KRAKEN_WORKERS:
            async def run():
                stop = asyncio.Event()
                calls = []
                async def run_thread(fn, *args):
                    calls.append((fn, args))
                    stop.set()
                files = types.SimpleNamespace(folder=xv.venue_folder(worker), day="2026-10-19")
                sink = types.SimpleNamespace(guard=None)
                with mock.patch.object(xv.asyncio, "to_thread", run_thread):
                    await xv.maintenance(files, sink, "kraken", stop, worker=worker)
                expected = [worker, "kraken"] if worker == "kraken-btc-eth" else [worker]
                self.assertEqual([args[0] for fn, args in calls], [xv.venue_folder(owner) for owner in expected])
                self.assertEqual([args[2] for fn, args in calls], [xv.summary_folder(owner) for owner in expected])
            asyncio.run(run())

    def test_shutdown_joins_cancelled_legacy_maintenance_before_releasing_both_locks(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(xv, "ROOT", Path(folder)):
            async def run():
                own_path = xv.ROOT / xv.lock_name("kraken-btc-eth")
                own = xv.take_lock(own_path)
                gate = xv.take_legacy_guard()
                started, release = threading.Event(), threading.Event()
                def pending_maintenance():
                    started.set()
                    if not release.wait(5):
                        raise RuntimeError("test maintenance was not released")
                task = asyncio.create_task(asyncio.to_thread(pending_maintenance))
                while not started.is_set():
                    await asyncio.sleep(0.001)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                async def finish():
                    try:
                        await xv.finish(types.SimpleNamespace(close=lambda stamp: None, rows=0), own)
                    finally:
                        gate.close()
                finishing = asyncio.create_task(finish())
                await asyncio.sleep(0.03)
                self.assertFalse(finishing.done())
                self.assertIsNone(xv.take_lock(own_path))
                self.assertIsNone(xv.take_lock(xv.ROOT / xv.lock_name("kraken")))
                release.set()
                await finishing
                for path in (own_path, xv.ROOT / xv.lock_name("kraken")):
                    handle = xv.take_lock(path)
                    self.assertIsNotNone(handle)
                    handle.close()
            asyncio.run(run())

    def test_run_venue_subscription_owns_only_its_partition_and_one_index(self):
        for worker in xv.KRAKEN_WORKERS:
            async def run():
                stop = asyncio.Event()
                wire = FakeSocket([0], [], stop=stop)
                venue = FakeVenue([wire])
                sink = xv.WorkerSink(FakeFiles(), worker)
                check = FixedCheck([row["kraken"] for row in xv.NAME_TABLE.values()])
                with mock.patch.object(xv.websockets, "connect", venue.connect):
                    await xv.run_venue("kraken", check, sink, stop, 1, worker=worker)
                sent = [json.loads(raw) for raw in wire.sent]
                books = [row for row in sent if row.get("feed") == "book"]
                self.assertEqual(set(books[0]["product_ids"]), set(xv.KRAKEN_WORKERS[worker]))
                self.assertEqual(sum(row.get("feed") == "ticker" for row in sent), worker == "kraken-btc-eth")
            asyncio.run(run())


@unittest.skipUnless(os.environ.get("START_SCRIPT_TEST") == "1", "isolated /data tmpfs only")
class SplitRestartTests(RestartRecorder):
    def test_legacy_unsplit_process_is_stopped_before_new_workers_start(self):
        proc = subprocess.Popen([sys.executable, "-I", "/data/recorder/xv_tops.py", "--venue", "kraken"], stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.wait_running(["xv-kraken"])
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"SIGTERM to pid {proc.pid}", result.stdout)
        self.wait_running(ALL)

    def test_a_single_split_worker_and_stale_legacy_pid_are_recovered(self):
        proc = subprocess.Popen([sys.executable, "-I", "/data/recorder/xv_tops.py", "--worker", "kraken-other"], stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.wait_running(["xv-kraken-other"])
        Path("/data/tape/.xv-kraken.lock").write_text("99999999\n")
        result = self.restart()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"SIGTERM to pid {proc.pid}", result.stdout)
        self.wait_running(ALL)

    def test_partial_split_start_failure_restores_legacy_source_and_start_script(self):
        rec = Path("/data/recorder")
        legacy_start = (rec / "start-recorder.sh").read_text().replace("kraken-btc-eth kraken-other", "kraken")
        (rec / "start-recorder.sh.sync-prev").write_text(legacy_start)
        shutil.copy2(rec / "xv_tops.py", rec / "xv_tops.py.sync-prev")
        (rec / "xv_tops.py").write_text(FAKE_XV.replace('venue = sys.argv[2]',
            'venue = sys.argv[2]\nif venue == "kraken-other": sys.exit(3)'))
        result = self.restart()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("put back /data/recorder/xv_tops.py", result.stdout)
        self.wait_running(["recorder", "xv-binance", "xv-bybit", "xv-okx", "xv-kraken"])

    def test_recognized_shared_gate_holder_without_own_pid_lock_refuses_every_stop(self):
        before = self.start()
        code = FOREIGN.replace('lock = open(sys.argv[1], "a")', 'lock = open("/data/tape/.xv-kraken.lock", "a")')
        code = code.replace("fcntl.LOCK_EX", "fcntl.LOCK_SH")
        Path("/data/recorder/xv_tops.py").write_text(code)
        proc = subprocess.Popen([sys.executable, "-I", "/data/recorder/xv_tops.py", "--worker", "kraken-other"],
                                stdout=subprocess.PIPE, text=True)
        self.foreign.append(proc)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        result = self.restart()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("SIGTERM", result.stdout)
        self.assertEqual(self.running(), before)


def load_tests(loader, tests, pattern):
    # The original restart suite runs once as its own module; this module adds only new migration cases.
    suite = unittest.TestSuite([loader.loadTestsFromTestCase(SplitWorkerTests)])
    for name in ("test_legacy_unsplit_process_is_stopped_before_new_workers_start",
                 "test_a_single_split_worker_and_stale_legacy_pid_are_recovered",
                 "test_partial_split_start_failure_restores_legacy_source_and_start_script",
                 "test_recognized_shared_gate_holder_without_own_pid_lock_refuses_every_stop"):
        suite.addTest(SplitRestartTests(name))
    return suite
