"""Offline tests of the 2026-10-17 revision of xv_tops.py (RC-KR4 of .cache/kr-design/PLAN.md as revised by its
hardening rounds 1 and 2): one process per venue (--venue, its own lock, folder and log), compression=None on every
connect, the Binance /public route checks (a), (b) and (c), the heap book against a brute-force top, the lag rows,
the silent rows, the interim reserve guard (gap rows why "disk_reserve"), no deletion by age, the 1 s summaries, and
--selftest. No network: websockets.connect and the REST fetch are fakes."""

import ast
import asyncio
import gzip
import json
import logging
import os
import random
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv  # noqa: E402
from tests.test_xv_tops import (  # noqa: E402
    MS, SOL_SNAPSHOT, T0, FakeFiles, FakeSocket, FakeVenue, FixedCheck, binance_frame, bybit_frame, kraken_delta,
    ms, okx_frame, top,
)

xv.log.addHandler(logging.NullHandler())
GB = 10**9


class Disk:
    def __init__(self, total=1000 * GB, free=500 * GB):
        self.total, self.free, self.calls = total, free, 0

    def __call__(self, path):
        self.calls += 1
        return types.SimpleNamespace(f_frsize=4096, f_blocks=self.total // 4096, f_bavail=self.free // 4096)


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patcher = mock.patch.object(xv, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)


# ---------------------------------------------------------------------------------------------------------------
# One process per venue
# ---------------------------------------------------------------------------------------------------------------

class PerVenueTests(TempCase):
    def test_names_of_each_venue(self):
        self.assertEqual([xv.lock_name(v) for v in xv.VENUES],
                         [".xv-binance.lock", ".xv-bybit.lock", ".xv-okx.lock", ".xv-kraken.lock"])
        self.assertEqual(xv.venue_folder("okx"), self.root / "xv" / "okx")
        self.assertEqual(xv.log_path("kraken"), self.root / "xv" / "kraken.log")
        self.assertEqual(xv.summary_folder("bybit"), self.root / "xv-1s" / "bybit")

    def test_cli_runs_one_venue_or_the_selftest(self):
        ran = []

        async def fake_main(venue, worker=None):
            ran.append((venue, worker))

        with mock.patch.object(xv, "main", fake_main):
            for venue in ("binance", "bybit", "okx"):
                self.assertEqual(xv.cli(["--venue", venue]), 0)
            for worker in xv.KRAKEN_WORKERS:
                self.assertEqual(xv.cli(["--worker", worker]), 0)
        self.assertEqual(ran, [(v, None) for v in ("binance", "bybit", "okx")] + [("kraken", w) for w in xv.KRAKEN_WORKERS])
        with mock.patch.object(xv, "selftest", return_value=0) as selftest:
            self.assertEqual(xv.cli(["--selftest"]), 0)
        selftest.assert_called_once_with()
        with mock.patch("sys.stderr"), mock.patch.object(xv, "main", side_effect=AssertionError("must not run")):
            for bad in ([], ["--venue"], ["--venue", "kucoin"], ["--venue", "kraken"], ["--worker", "kraken"], ["binance"], ["--venue", "okx", "x"]):
                self.assertEqual(xv.cli(bad), 2, bad)

    def test_main_runs_only_its_venue_with_its_own_lock_folder_and_guard(self):
        started = {}

        async def fake_run_venue(venue, check, sink, stop, start_from_ms):
            started["venue"] = (venue, sink, start_from_ms)
            stop.set()

        async def idle(*args, **kwargs):
            return None

        class Loop:
            def add_signal_handler(self, sig, callback):
                pass

            async def shutdown_default_executor(self):
                return None

        locks = []

        def fake_lock(path):
            locks.append(path)
            return types.SimpleNamespace(close=lambda: None)

        (self.root / "xv" / "bybit").mkdir(parents=True)
        (self.root / "xv" / "bybit" / "2026-10-16.jsonl").write_text('{"rt_ns":5000000000}\n')
        import signal
        with mock.patch.object(xv, "setup_logging") as setup, mock.patch.object(xv, "take_lock", fake_lock), \
                mock.patch.object(xv, "run_venue", fake_run_venue), mock.patch.object(xv, "flusher", idle), \
                mock.patch.object(xv, "maintenance", idle), mock.patch.object(xv, "lag_reporter", idle), \
                mock.patch.object(xv.asyncio, "get_running_loop", Loop), \
                mock.patch.object(signal, "SIGHUP", getattr(signal, "SIGHUP", 1), create=True), \
                self.assertLogs("xv", "INFO") as logs:
            asyncio.run(xv.main("bybit"))
        setup.assert_called_once_with("bybit")
        self.assertEqual(locks, [self.root / ".xv-bybit.lock"])
        venue, sink, start_from = started["venue"]
        self.assertEqual((venue, start_from), ("bybit", 5000))
        self.assertEqual(sink.files.folder, self.root / "xv" / "bybit")
        self.assertIsInstance(sink.guard, xv.ReserveGuard)
        self.assertIs(sink.files.guard, sink.guard)
        self.assertTrue(any("xv tops recorder started (pid" in e and "venue bybit" in e for e in logs.output))

    def test_main_exits_when_its_venue_lock_is_held(self):
        with mock.patch.object(xv, "setup_logging"), mock.patch.object(xv, "take_lock", return_value=None), \
                mock.patch.object(xv, "run_venue", side_effect=AssertionError("must not start")), \
                self.assertLogs("xv", "ERROR") as logs:
            asyncio.run(xv.main("okx"))
        self.assertIn(".xv-okx.lock", logs.output[0])

    def test_setup_logging_writes_the_venue_log(self):
        root_logger = logging.getLogger()
        before = list(root_logger.handlers)
        try:
            with mock.patch.object(xv.logging, "basicConfig") as basic:
                xv.setup_logging("okx")
            handler = basic.call_args.kwargs["handlers"][0]
            self.assertEqual(Path(handler.baseFilename), self.root / "xv" / "okx.log")
            handler.close()
        finally:
            root_logger.handlers[:] = before


# ---------------------------------------------------------------------------------------------------------------
# compression=None and the Binance /public route
# ---------------------------------------------------------------------------------------------------------------

class CompressionAndRouteTests(unittest.TestCase):
    START = ms("2026-10-17T10:00:00")

    def run_venue(self, venue, symbols, frames_of, binance_ws=None):
        clock = [self.START * MS]
        files = FakeFiles(clock)
        sink = xv.Sink(files)

        async def scenario():
            stop = asyncio.Event()
            fake = FakeVenue([FakeSocket(clock, frames_of(), stop)])
            patches = [mock.patch.object(xv.websockets, "connect", fake.connect),
                       mock.patch.object(xv, "now_ns", lambda: clock[0]), mock.patch.object(xv, "RECONNECT_FIRST_S", 0.0)]
            if binance_ws is not None:
                patches.append(mock.patch.object(xv, "BINANCE_WS", binance_ws))
            for p in patches:
                p.start()
            try:
                await asyncio.wait_for(xv.run_venue(venue, FixedCheck(symbols), sink, stop, self.START), 10)
            finally:
                for p in patches:
                    p.stop()
            return fake

        fake = asyncio.run(scenario())
        return fake, files.lines

    def test_compression_none_on_every_connect_of_the_four_venues(self):
        self.assertIsNone(xv.WS_OPTIONS["compression"])
        t = self.START
        cases = {"binance": (["BTCUSDT"], [(t + 1, binance_frame("BTCUSDT", "1", "2"))]),
                 "bybit": (["BTCUSDT"], [(t + 1, bybit_frame("BTCUSDT", "1", "2"))]),
                 "okx": (["BTC-USDT-SWAP"], [(t + 1, okx_frame("BTC-USDT-SWAP", "1", "2"))]),
                 "kraken": (["PF_SOLUSD"], [(t + 1, SOL_SNAPSHOT)])}
        for venue, (symbols, frames) in cases.items():
            with self.subTest(venue=venue):
                fake, _ = self.run_venue(venue, symbols, lambda frames=frames: list(frames))
                self.assertTrue(fake.options)
                for options in fake.options:
                    self.assertIn("compression", options)
                    self.assertIsNone(options["compression"])

    def test_a_the_binance_url_comes_from_binance_ws_on_public_stream(self):
        from urllib.parse import urlsplit
        feed = xv.BinanceFeed(["BTCUSDT"])
        self.assertTrue(feed.url.startswith(xv.BINANCE_WS))
        self.assertTrue(urlsplit(xv.BINANCE_WS).path.startswith("/public/stream"))
        with mock.patch.object(xv, "BINANCE_WS", "wss://example.invalid/x?streams="):
            self.assertTrue(xv.BinanceFeed(["BTCUSDT"]).url.startswith("wss://example.invalid/x?streams="))

    def binance_fake(self):
        """Binance as measured on 2026-10-10: /market acknowledges a bookTicker subscription and then sends nothing;
        frames come only on /public."""
        t = self.START

        def frames():
            return []

        class Venue(FakeVenue):
            def __init__(self, clock, stop):
                super().__init__([])
                self.clock, self.stop = clock, stop

            def connect(self, url, **options):
                self.urls.append(url)
                if "/market/" in url:
                    return FakeSocket(self.clock, [(t + 1, {"result": None, "id": 1})], self.stop)
                if "/public/" in url:
                    return FakeSocket(self.clock, [(t + 1, binance_frame("BTCUSDT", "1", "2")),
                                                   (t + 2, binance_frame("BTCUSDT", "1", "3"))], self.stop)
                raise OSError("no such route")

        return Venue, frames

    def run_binance(self, binance_ws=None):
        clock = [self.START * MS]
        files = FakeFiles(clock)
        sink = xv.Sink(files)
        venue_class, _ = self.binance_fake()

        async def scenario():
            stop = asyncio.Event()
            fake = venue_class(clock, stop)
            patches = [mock.patch.object(xv.websockets, "connect", fake.connect),
                       mock.patch.object(xv, "now_ns", lambda: clock[0]), mock.patch.object(xv, "RECONNECT_FIRST_S", 0.0)]
            if binance_ws:
                patches.append(mock.patch.object(xv, "BINANCE_WS", binance_ws))
            for p in patches:
                p.start()
            try:
                await asyncio.wait_for(xv.run_venue("binance", FixedCheck(["BTCUSDT"]), sink, stop, self.START), 10)
            finally:
                for p in patches:
                    p.stop()
            return fake

        fake = asyncio.run(scenario())
        sink.close(clock[0])  # the merged second frame too
        return fake, [r for r in files.lines if "bid" in r]

    def test_b_a_wrong_route_build_writes_no_binance_top_rows(self):
        fake, tops = self.run_binance()
        self.assertIn("/public/stream?streams=btcusdt@bookTicker", fake.urls[0])
        self.assertEqual(len(tops), 2)
        fake, tops = self.run_binance("wss://fstream.binance.com/market/stream?streams=")  # the wrong route
        self.assertEqual(tops, [])  # acknowledged and silent: the build that used it would fail the test above

    def test_c_static_route_pairing(self):
        xv_path, tr_path = Path(xv.__file__), HERE.parent / "tape_recorder.py"
        xv_source = xv_path.read_text(encoding="utf-8")
        tree = ast.parse(xv_source)
        doc = tree.body[0].value if isinstance(tree.body[0], ast.Expr) else None
        literals = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n is not doc]
        stream_names = [n for n in literals if "@bookTicker" in n.value or "@depth" in n.value]
        self.assertTrue(stream_names)  # the stream name is built in code
        lines = xv_source.splitlines()
        for node in stream_names:
            self.assertIn("BINANCE_WS", lines[node.lineno - 1], f"xv_tops.py:{node.lineno} builds a stream name off BINANCE_WS")
        self.assertIn("/public/stream", xv.BINANCE_WS)
        # the Binance market route (a WebSocket path; Bybit's and OKX's REST /v5/market/tickers are another thing)
        def market_route(value):
            return "/market" in value and ("wss://" in value or "fstream" in value or "dstream" in value)

        self.assertEqual([n.value for n in literals if market_route(n.value)], [])
        tr_tree = ast.parse(tr_path.read_text(encoding="utf-8"))
        tr_doc = tr_tree.body[0].value
        market = [n.value for n in ast.walk(tr_tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                  and n is not tr_doc and market_route(n.value)]
        self.assertTrue(market)
        self.assertTrue(all("forceOrder" in value for value in market), market)


# ---------------------------------------------------------------------------------------------------------------
# The heap book
# ---------------------------------------------------------------------------------------------------------------

class HeapBookTests(unittest.TestCase):
    def test_10000_best_level_removals_on_a_3000_level_book_match_a_brute_force_top(self):
        rng = random.Random(20261017)
        bids = [{"price": 1000.0 - i * 0.5, "qty": float(rng.randint(1, 9))} for i in range(1500)]
        asks = [{"price": 1000.5 + i * 0.5, "qty": float(rng.randint(1, 9))} for i in range(1500)]
        book = xv.KrakenBook({"bids": bids, "asks": asks, "seq": 1}, 0)
        mirror_b = {b["price"]: b["qty"] for b in bids}
        mirror_a = {a["price"]: a["qty"] for a in asks}
        removed = 0
        while removed < 10_000:
            side = rng.choice(("buy", "sell"))
            levels = mirror_b if side == "buy" else mirror_a
            best = max(levels) if side == "buy" else min(levels)
            book.apply(side, best, 0.0)  # the best level is removed
            del levels[best]
            removed += 1
            # refill so the book stays about 3,000 levels deep: a new level somewhere inside the side
            far = (min(levels) - rng.randint(0, 3) * 0.5) if side == "buy" else (max(levels) + rng.randint(0, 3) * 0.5)
            near = best - rng.choice((0.0, 0.5, 1.0)) if side == "buy" else best + rng.choice((0.0, 0.5, 1.0))
            price = rng.choice((far, near))
            qty = float(rng.randint(1, 9))
            book.apply(side, price, qty)
            levels[price] = qty
            if rng.random() < 0.2:  # a removal deep in the book (lazy in the heap)
                deep = rng.choice(list(levels))
                book.apply(side, deep, 0.0)
                del levels[deep]
            while len(levels) < 1500:  # the side stays 1,500 levels deep: a new level at its far end
                edge = (min(levels) - 0.5) if side == "buy" else (max(levels) + 0.5)
                book.apply(side, edge, 1.0)
                levels[edge] = 1.0
            want = (max(mirror_b), min(mirror_a), mirror_b[max(mirror_b)], mirror_a[min(mirror_a)])
            self.assertEqual(book.top(), want)
        self.assertGreater(len(book.bids) + len(book.asks), 2_500)
        self.assertLessEqual(len(book.bid_heap), 2 * len(book.bids) + 64)  # stale entries are rebuilt away
        self.assertLessEqual(len(book.ask_heap), 2 * len(book.asks) + 64)

    def test_a_removed_best_is_found_without_an_o_depth_rescan(self):
        book = xv.KrakenBook({"bids": [{"price": float(p), "qty": 1.0} for p in range(1, 3001)], "asks": [], "seq": 1}, 0)
        with mock.patch.object(xv, "max", side_effect=AssertionError("no rescan"), create=True):
            book.apply("buy", 3000.0, 0.0)
        self.assertEqual(book.best_bid, 2999.0)

    def test_a_heap_bloated_by_deep_removals_is_rebuilt_and_keeps_the_new_level(self):
        book = xv.KrakenBook({"bids": [{"price": float(p), "qty": 1.0} for p in range(1, 101)],
                              "asks": [{"price": float(p), "qty": 1.0} for p in range(201, 301)], "seq": 1}, 0)
        for p in range(1, 91):  # 90 levels removed deep in the book: 90 stale heap entries per side
            book.apply("buy", float(p), 0.0)
            book.apply("sell", float(p + 210), 0.0)
        book.apply("buy", 50.5, 7.0)  # a new deep level: the heap (100 > 2 x 11 + 64) is rebuilt with it
        book.apply("sell", 250.5, 7.0)
        self.assertLessEqual(len(book.bid_heap), 2 * len(book.bids) + 64)
        self.assertLessEqual(len(book.ask_heap), 2 * len(book.asks) + 64)
        for p in range(100, 90, -1):  # every better level leaves: the new deep level becomes the best
            book.apply("buy", float(p), 0.0)
        for p in (201, 202, 203, 204, 205, 206, 207, 208, 209, 210):
            book.apply("sell", float(p), 0.0)
        self.assertEqual(book.top(), (50.5, 250.5, 7.0, 7.0))

    def test_a_level_removed_and_added_again(self):
        book = xv.KrakenBook({"bids": [{"price": 10.0, "qty": 1.0}, {"price": 9.0, "qty": 1.0}],
                              "asks": [{"price": 11.0, "qty": 1.0}], "seq": 1}, 0)
        book.apply("buy", 10.0, 0.0)
        book.apply("buy", 10.0, 2.0)
        book.apply("buy", 10.0, 0.0)
        self.assertEqual(book.top(), (9.0, 11.0, 1.0, 1.0))
        book.apply("sell", 11.0, 0.0)
        self.assertEqual(book.top(), (9.0, None, 1.0, None))
        book.apply("sell", 12.0, 3.0)
        self.assertEqual(book.top(), (9.0, 12.0, 1.0, 3.0))


# ---------------------------------------------------------------------------------------------------------------
# Lag rows and silent rows
# ---------------------------------------------------------------------------------------------------------------

class LagTests(unittest.TestCase):
    def test_percentiles(self):
        self.assertIsNone(xv.percentile([], 99))
        self.assertEqual(xv.percentile([5.0], 50), 5.0)
        values = list(range(1, 101))
        self.assertEqual((xv.percentile(values, 50), xv.percentile(values, 99), xv.percentile(values, 100)), (50, 99, 100))

    def test_the_lag_row_every_10_s_with_loop_delay_frames_cpu_and_symbol_latency(self):
        files = FakeFiles()
        sink = xv.Sink(files, top_every_ns=0)
        def late(i):  # how late the sleeper of tick i woke: one 150 ms, twenty 90 ms in the first window, else 2 ms
            return 0.150 if i == 7 else 0.090 if i % 50 == 0 and i <= 1000 else 0.002

        ticks = iter([0.0] + [x for i in range(1, 2101) for x in (i * 0.010 - 0.010, i * 0.010 + late(i))])
        clock_now = [0.0]

        def clock():
            clock_now[0] = next(ticks)
            return clock_now[0]

        cpu = iter([10.0, 12.5, 13.0])
        rt = T0

        async def scenario():
            stop = asyncio.Event()
            sink.top("binance", "BTCUSDT", top("1", "2"), rt // MS - 40, rt)
            sink.top("binance", "BTCUSDT", top("1.1", "2"), rt // MS - 10, rt)
            sink.top("binance", "ETHUSDT", top("5", "6"), None, rt)  # no exchange time: no latency sample
            xv.LAG_FRAMES["binance"] = 0

            async def fake_sleep(seconds):
                xv.LAG_FRAMES["binance"] += 3
                if len([r for r in files.lines if "lag" in r]) >= 2:
                    stop.set()

            with mock.patch.object(xv.asyncio, "sleep", fake_sleep), mock.patch.object(xv, "cpu_seconds", lambda: next(cpu)), \
                    mock.patch.object(xv, "now_ns", lambda: rt):
                await asyncio.wait_for(xv.lag_reporter(sink, "binance", stop, clock=clock), 10)

        asyncio.run(scenario())
        lag = [r for r in files.lines if "lag" in r]
        self.assertEqual(len(lag), 2)
        row = lag[0]
        self.assertEqual(set(row), {"lag", "loop_p99_ms", "loop_max_ms", "frames", "cpu_s", "symbols", "rt_ns"})
        self.assertEqual(row["lag"], "binance")
        self.assertEqual(row["loop_max_ms"], 150.0)
        self.assertEqual(row["loop_p99_ms"], 90.0)  # 1,000 wake-ups: 979 at 2 ms, 20 at 90 ms, one at 150 ms
        self.assertEqual(row["frames"], 3000)
        self.assertEqual(row["cpu_s"], 2.5)
        self.assertEqual(row["symbols"], {"BTCUSDT": {"p50": 10.0, "p99": 40.0}})
        self.assertEqual(row["rt_ns"], rt)
        second = lag[1]  # the next 10 s: its own frames, CPU and loop numbers; no latency sample in it
        self.assertEqual((second["frames"], second["cpu_s"], second["loop_p99_ms"], second["loop_max_ms"], second["symbols"]),
                         (3027, 0.5, 2.0, 2.0, {}))
        self.assertEqual(sink.latency, {})  # taken for the next window

    def test_cpu_seconds_reads_proc_self_stat(self):
        stat = "1234 (python3) S 1 2 3 4 5 6 7 8 9 10 250 150 0 0 20 0 1 0 100 0 0\n"
        with mock.patch.object(xv, "_read_proc_stat", return_value=stat), mock.patch.object(xv.os, "sysconf", return_value=100, create=True):
            self.assertEqual(xv.cpu_seconds(), 4.0)
        with mock.patch.object(xv, "_read_proc_stat", side_effect=OSError("no /proc")):
            self.assertIsInstance(xv.cpu_seconds(), float)

    def test_lag_rows_are_written_even_with_the_flag_threshold_exceeded(self):
        files = FakeFiles()
        sink = xv.Sink(files)
        sink.lag({"lag": "kraken", "loop_p99_ms": 75.0})  # over 50 ms: flagged by the Lab, never dropped here
        self.assertEqual(files.lines, [{"lag": "kraken", "loop_p99_ms": 75.0}])


class SilentTests(unittest.TestCase):
    def test_a_venue_with_zero_top_rows_in_ten_minutes_gets_an_error_and_a_silent_gap_row(self):
        files = FakeFiles()
        sink = xv.Sink(files, top_every_ns=0)
        sink.top("okx", "BTC-USDT-SWAP", top("1", "2"), 1, T0)
        with self.assertLogs("xv", "INFO") as logs:
            xv.report(sink, "okx", 600.0, T0 // MS, T0 + 600_000 * MS)
        self.assertTrue(any("top rows 1" in e for e in logs.output))
        self.assertEqual([r for r in files.lines if "gap" in r], [])
        with self.assertLogs("xv", "ERROR") as logs:
            xv.report(sink, "okx", 600.0, T0 // MS + 600_000, T0 + 1_200_000 * MS)
        self.assertIn("okx: no top row in the last 600 s", logs.output[0])
        gap = [r for r in files.lines if "gap" in r]
        self.assertEqual(gap, [{"gap": "okx", "symbol": None, "from": T0 // MS + 600_000, "to": (T0 + 1_200_000 * MS) // MS,
                                "why": "silent", "rt_ns": T0 + 1_200_000 * MS}])
        sink.top("okx", "BTC-USDT-SWAP", top("1", "2"), 1, T0 + 1_300_000 * MS)  # unchanged, but after a gap: written
        self.assertEqual(files.lines[-1]["bid"], "1")

    def test_index_rows_alone_do_not_make_a_venue_alive(self):
        files = FakeFiles()
        sink = xv.Sink(files)
        sink.index("kraken", "PF_USDTUSD", "0.9986", 1, T0)  # the ticker lives, the books are dead
        with self.assertLogs("xv", "ERROR"):
            xv.report(sink, "kraken", 600.0, T0 // MS, T0 + 600_000 * MS)
        self.assertEqual([r.get("why") for r in files.lines if "gap" in r], ["silent"])

    def test_maintenance_gzips_summarises_and_reports(self):
        calls = []

        def fake_maintain(*args):
            calls.append(args)

        async def one_round(stop, seconds):
            stop.set()

        async def scenario():
            files = types.SimpleNamespace(day="2026-10-17", folder=Path("f"))
            guard = types.SimpleNamespace(allow=lambda force=False: True, paused=False)
            sink = xv.Sink(FakeFiles(), guard=guard)
            with mock.patch.object(xv, "maintain", fake_maintain), mock.patch.object(xv, "wait_stop", one_round), \
                    mock.patch.object(xv, "REPORT_EVERY_S", 0.0), mock.patch.object(xv, "report") as report:
                await asyncio.wait_for(xv.maintenance(files, sink, "okx", asyncio.Event()), 10)
            return sink, guard, report

        sink, guard, report = asyncio.run(scenario())
        self.assertEqual(calls, [(Path("f"), "2026-10-17", xv.summary_folder("okx"), guard)])
        self.assertEqual(report.call_args.args[:2], (sink, "okx"))

    def test_no_silent_row_while_the_reserve_guard_pauses(self):
        files = FakeFiles()
        guard = types.SimpleNamespace(allow=lambda force=False: False, paused=True, paused_from=5)
        sink = xv.Sink(files, guard=guard)
        with self.assertLogs("xv", "INFO") as logs:
            xv.report(sink, "okx", 600.0, 0, T0)
        self.assertEqual(files.lines, [])
        self.assertTrue(any("disk reserve" in e for e in logs.output))


# ---------------------------------------------------------------------------------------------------------------
# The interim reserve guard and no deletion by age
# ---------------------------------------------------------------------------------------------------------------

class ReserveGuardTests(TempCase):
    def guard(self, disk):
        self.clock = [1000.0]
        self.wall = [ms("2026-10-17T10:00:00")]
        return xv.ReserveGuard(statvfs=disk, clock=lambda: self.clock[0], wall=lambda: self.wall[0])

    def test_thresholds(self):
        disk = Disk(free=121 * GB)
        guard = self.guard(disk)
        self.assertTrue(guard.allow(force=True))
        disk.free = 119 * GB
        with self.assertLogs("xv", "ERROR"):
            self.assertFalse(guard.allow(force=True))
        disk.free = 130 * GB
        self.assertFalse(guard.allow(force=True))
        disk.free = 131 * GB
        with self.assertLogs("xv", "INFO"):
            self.assertTrue(guard.allow(force=True))
        self.assertEqual((xv.RESERVE_FRACTION, xv.RESERVE_PAUSE_BYTES, xv.RESERVE_RESUME_BYTES, xv.RESERVE_WARN_BYTES),
                         (0.10, 20 * GB, 30 * GB, 60 * GB))

    def test_once_a_minute_and_the_hourly_error_and_the_governor_line(self):
        disk = Disk(free=150 * GB)
        guard = self.guard(disk)
        with self.assertLogs("xv", "ERROR") as logs:
            guard.allow()
        self.assertIn("the storage governor is not built; raw recording pauses in about", logs.output[0])
        self.clock[0] += 30
        guard.allow()
        self.assertEqual(disk.calls, 1)
        disk.free = 1 * GB
        self.clock[0] += 30
        with self.assertLogs("xv", "ERROR") as logs:
            guard.allow()
            self.clock[0] += 3601
            guard.allow()
        self.assertEqual(len(logs.output), 2)
        failing = xv.ReserveGuard(statvfs=mock.Mock(side_effect=OSError("x")))
        with self.assertLogs("xv", "WARNING"):
            self.assertTrue(failing.allow(force=True))

    def test_tops_pause_and_the_gap_row_why_disk_reserve_then_a_forced_top(self):
        disk = Disk(free=500 * GB)
        guard = self.guard(disk)
        files = FakeFiles()
        sink = xv.Sink(files, guard=guard, top_every_ns=0)
        sink.top("kraken", "PF_XBTUSD", top("1", "2"), 1, T0)
        disk.free = 1 * GB
        self.clock[0] += 60
        pause_wall = self.wall[0]
        with self.assertLogs("xv", "ERROR"):
            sink.top("kraken", "PF_XBTUSD", top("1.5", "2"), 1, T0 + 1 * MS)
        sink.top("kraken", "PF_XBTUSD", top("1.6", "2"), 1, T0 + 2 * MS)
        sink.lag({"lag": "kraken"})
        sink.flush(T0 + 3 * MS)
        self.assertEqual(len(files.lines), 1)  # nothing written while paused
        disk.free = 500 * GB
        self.clock[0] += 60
        with self.assertLogs("xv", "INFO"):
            sink.top("kraken", "PF_XBTUSD", top("1", "2"), 1, T0 + 90_000 * MS)  # as before the pause: still written
        self.assertEqual(files.lines[1], {"gap": "kraken", "symbol": None, "from": pause_wall,
                                          "to": (T0 + 90_000 * MS) // MS, "why": "disk_reserve", "rt_ns": T0 + 90_000 * MS})
        self.assertEqual(files.lines[2]["bid"], "1")

    def test_merged_rows_are_dropped_not_written_while_paused(self):
        disk = Disk(free=500 * GB)
        guard = self.guard(disk)
        files = FakeFiles()
        sink = xv.Sink(files, guard=guard)
        sink.top("okx", "BTC-USDT-SWAP", top("1", "2"), 1, T0)
        sink.top("okx", "BTC-USDT-SWAP", top("1.1", "2"), 1, T0 + 10 * MS)  # merged
        disk.free = 1 * GB
        self.clock[0] += 60
        with self.assertLogs("xv", "ERROR"):
            sink.flush(T0 + 200 * MS)
        self.assertEqual(len(files.lines), 1)
        self.assertEqual(sink.pending, {})
        self.assertIn(("okx", None), sink.gaps)

    def test_the_day_file_reads_statvfs_before_it_opens_a_new_day(self):
        disk = Disk()
        guard = self.guard(disk)
        files = xv.DayFile(self.root / "xv" / "okx", guard)
        files.write("{}", ms("2026-10-17T10:00:00"))
        files.write("{}", ms("2026-10-17T10:00:01"))
        self.assertEqual(disk.calls, 1)
        files.write("{}", ms("2026-10-18T00:00:01"))
        self.assertEqual(disk.calls, 2)
        files.close()

    def test_no_file_is_ever_deleted_by_age(self):
        folder = self.root / "xv" / "okx"
        folder.mkdir(parents=True)
        body = b'{"rt_ns":1}\n'
        for name in ("2020-01-01.jsonl.gz", "2024-01-01.jsonl", "2025-06-01.jsonl.gz.tmp", "2026-10-15.jsonl"):
            (folder / name).write_bytes(gzip.compress(body) if name.endswith(".gz") else body)
        xv.maintain(folder, "2026-10-17")
        names = sorted(p.name for p in folder.iterdir())
        self.assertEqual(names, ["2020-01-01.jsonl.gz", "2024-01-01.jsonl.gz", "2025-06-01.jsonl.gz.tmp",
                                 "2026-10-15.jsonl.gz"])
        self.assertFalse(hasattr(xv, "prune"))
        self.assertFalse(hasattr(xv, "KEEP_DAYS"))
        source = Path(xv.__file__).read_text(encoding="utf-8")
        self.assertNotIn("KEEP_DAYS", source)
        self.assertNotIn("90 days", source)


# ---------------------------------------------------------------------------------------------------------------
# The 1 s summaries
# ---------------------------------------------------------------------------------------------------------------

class SummaryTests(TempCase):
    DAY = "2026-10-16"

    def rows(self):
        s0 = ms("2026-10-16T12:00:00") * MS
        return [
            {"gap": "okx", "symbol": None, "from": 1, "to": 2, "why": "start", "rt_ns": s0},
            {"venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "100.0", "ask": "100.2", "bid_qty": "1", "ask_qty": "2",
             "exchange_ts": s0 // MS + 50, "rt_ns": s0 + 60 * MS},
            {"venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "100.5", "ask": "100.6", "bid_qty": "3", "ask_qty": "4",
             "exchange_ts": s0 // MS + 300, "rt_ns": s0 + 310 * MS},
            {"venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "100.1", "ask": "100.9", "bid_qty": "5", "ask_qty": "6",
             "exchange_ts": s0 // MS + 700, "rt_ns": s0 + 720 * MS},
            {"venue": "okx", "symbol": "ETH-USDT-SWAP", "bid": None, "ask": "5", "bid_qty": None, "ask_qty": "1",
             "exchange_ts": None, "rt_ns": s0 + 900 * MS},
            {"lag": "okx", "loop_p99_ms": 1.0, "rt_ns": s0 + 950 * MS},
            {"venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "101", "ask": "102", "bid_qty": "1", "ask_qty": "1",
             "exchange_ts": s0 // MS + 1500, "rt_ns": s0 + 1_600 * MS},
        ]

    def test_one_row_per_second_and_symbol_with_last_extremes_count_and_age_plus_the_gap_rows(self):
        folder = self.root / "xv" / "okx"
        folder.mkdir(parents=True)
        (folder / f"{self.DAY}.jsonl.gz").write_bytes(gzip.compress(
            b"".join(json.dumps(r).encode() + b"\n" for r in self.rows())))
        out = self.root / "xv-1s" / "okx"
        self.assertEqual(xv.summarise(folder, out, "2026-10-17"), [f"{self.DAY}.jsonl.gz"])
        got = [json.loads(line) for line in gzip.decompress((out / f"{self.DAY}.jsonl.gz").read_bytes()).splitlines()]
        s = ms("2026-10-16T12:00:00") // 1000
        self.assertEqual(got, [
            {"gap": "okx", "symbol": None, "from": 1, "to": 2, "why": "start", "rt_ns": ms("2026-10-16T12:00:00") * MS},
            {"s": s, "venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "100.1", "ask": "100.9", "bid_qty": "5",
             "ask_qty": "6", "max_bid": "100.5", "min_ask": "100.2", "rows": 3, "age_ms": 300},
            {"s": s, "venue": "okx", "symbol": "ETH-USDT-SWAP", "bid": None, "ask": "5", "bid_qty": None, "ask_qty": "1",
             "max_bid": None, "min_ask": "5", "rows": 1, "age_ms": 100},
            {"s": s + 1, "venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "101", "ask": "102", "bid_qty": "1",
             "ask_qty": "1", "max_bid": "101", "min_ask": "102", "rows": 1, "age_ms": 500},
        ])
        # done once: a second call writes nothing, and the current day is never summarised
        self.assertEqual(xv.summarise(folder, out, "2026-10-17"), [])
        (folder / "2026-10-17.jsonl").write_text(json.dumps(self.rows()[1]) + "\n")
        self.assertEqual(xv.summarise(folder, out, "2026-10-17"), [])

    def test_a_paused_guard_writes_no_summary_and_maintain_summarises_after_the_gzip(self):
        folder = self.root / "xv" / "okx"
        folder.mkdir(parents=True)
        (folder / f"{self.DAY}.jsonl").write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in self.rows()))
        out = self.root / "xv-1s" / "okx"
        paused = types.SimpleNamespace(allow=lambda force=False: False)
        self.assertEqual(xv.summarise(folder, out, "2026-10-17", paused), [])
        self.assertFalse(out.exists() and any(out.iterdir()))
        xv.maintain(folder, "2026-10-17", out)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), [f"{self.DAY}.jsonl.gz"])
        self.assertEqual(sorted(p.name for p in out.iterdir()), [f"{self.DAY}.jsonl.gz"])

    def test_a_summary_that_reads_back_different_is_not_kept(self):
        folder = self.root / "xv" / "okx"
        folder.mkdir(parents=True)
        (folder / f"{self.DAY}.jsonl.gz").write_bytes(gzip.compress(json.dumps(self.rows()[1]).encode() + b"\n"))
        out = self.root / "xv-1s" / "okx"
        real_open = xv.gzip.open

        def lying_open(path, mode="rb", *args, **kwargs):
            if str(path).endswith(".tmp") and "r" in mode:
                chunks = iter([b"other", b""])
                handle = mock.MagicMock()
                handle.__enter__.return_value = types.SimpleNamespace(read=lambda *a: next(chunks))
                return handle
            return real_open(path, mode, *args, **kwargs)

        with mock.patch.object(xv.gzip, "open", lying_open), self.assertLogs("xv", "ERROR"):
            self.assertEqual(xv.summarise(folder, out, "2026-10-17"), [])
        self.assertEqual(list(out.iterdir()), [])


# ---------------------------------------------------------------------------------------------------------------
# --selftest
# ---------------------------------------------------------------------------------------------------------------

class SelftestTests(unittest.TestCase):
    def run_selftest(self, version="17.2"):
        with mock.patch.object(xv.websockets, "__version__", version, create=True), mock.patch("builtins.print") as out:
            code = xv.selftest()
        return code, [" ".join(str(a) for a in call.args) for call in out.call_args_list]

    def test_pass_line(self):
        code, lines = self.run_selftest()
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertRegex(lines[-1], r"^SELFTEST: PASS \((\d+) of \1 checks passed; no network was used\)$")
        self.assertGreaterEqual(int(lines[-1].split("(")[1].split()[0]), 10)

    def test_another_websockets_version_fails(self):
        code, lines = self.run_selftest("16.0")
        self.assertEqual(code, 1)
        self.assertTrue(lines[-1].startswith("SELFTEST: FAIL ("))

    def test_no_network_no_lock_nothing_under_the_root(self):
        def no(*args, **kwargs):
            raise AssertionError("the selftest must not do this")

        root = xv.ROOT
        with mock.patch.object(xv.urllib.request, "urlopen", no), mock.patch.object(xv.websockets, "connect", no), \
                mock.patch.object(xv, "take_lock", no), mock.patch.object(xv, "setup_logging", no):
            code, lines = self.run_selftest()
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertEqual(xv.ROOT, root)

    def test_the_network_is_closed_while_the_checks_run(self):
        seen = []
        real = xv.report

        def spy(*args):  # called by one of the checks: what urlopen and websockets.connect are at that moment
            seen.append((xv.urllib.request.urlopen.__name__, xv.websockets.connect.__name__))
            return real(*args)

        with mock.patch.object(xv, "report", spy):
            code, lines = self.run_selftest()
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertEqual(seen, [("refused_urlopen", "refused_connect")])

    def test_as_a_process(self):
        code = ("import runpy, sys; sys.path.insert(0, sys.argv[1]); import websockets; websockets.__version__ = '17.2'; "
                "sys.argv = [sys.argv[2], '--selftest']; runpy.run_path(sys.argv[0], run_name='__main__')")
        env = dict(os.environ, TAPE_ROOT=str(HERE / "no-such-root"))
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(HERE / "stub"), str(HERE.parent / "xv_tops.py")],
                              capture_output=True, text=True, timeout=120, env=env, cwd=str(HERE))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(done.stdout.strip().splitlines()[-1],
                         r"^SELFTEST: PASS \((\d+) of \1 checks passed; no network was used\)$")
        self.assertFalse((HERE / "no-such-root").exists())


if __name__ == "__main__":
    unittest.main()
