"""Offline tests of the 2026-10-17 revision of tape_recorder.py (RC-KR3 of .cache/kr-design/PLAN.md as revised by its
hardening rounds 1 and 2): the interim reserve guard (6.4 head), the Kraken ready rule and per-product trade_snapshot
gaps, the subscribe/unsubscribe diff on the open socket, the settlement-aligned funding snapshots (PLAT-16), the
write-error survival of the polls, and --selftest. No network: websockets.connect and every GET are fakes."""

import asyncio
import json
import logging
import os
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))
sys.path.insert(0, str(HERE.parent))
try:
    import fcntl  # noqa: F401
except ImportError:
    sys.modules["fcntl"] = types.ModuleType("fcntl")
import tape_recorder as tr  # noqa: E402
from tests.test_tape_recorder import (  # noqa: E402
    KR_FILL, KR_INFO, KR_LIQUIDATION, KR_SNAPSHOT, Case, KrakenFakeSocket, PollCase, day_rows, ms, settle,
)

tr.log.addHandler(logging.NullHandler())
GB = 10**9


class Disk:
    """A fake os.statvfs: a filesystem of `total` bytes with `free` available to the recorder."""

    def __init__(self, total=1000 * GB, free=500 * GB):
        self.total, self.free, self.calls, self.fail = total, free, 0, False

    def __call__(self, path):
        self.calls += 1
        if self.fail:
            raise OSError(5, "I/O error")
        return types.SimpleNamespace(f_frsize=4096, f_blocks=self.total // 4096, f_bavail=self.free // 4096)


class Clock:
    def __init__(self, at=1000.0):
        self.at = at

    def __call__(self):
        return self.at


# ---------------------------------------------------------------------------------------------------------------
# The interim reserve guard
# ---------------------------------------------------------------------------------------------------------------

class ReserveGuardTests(Case):
    """Free < 10 % of the filesystem + 20 GB pauses raw writes; free > 10 % + 30 GB resumes; one disk_reserve row
    per pause; ERROR at the pause and once an hour; the governor warning at + 60 GB; statvfs at most once a minute."""

    def guard(self, disk, clock=None, wall=None):
        self.clock = clock or Clock()
        self.wall = wall or [ms("2026-10-17T10:00:00")]
        return tr.ReserveGuard(lambda: self.root, statvfs=disk, clock=self.clock, wall=lambda: self.wall[0])

    def test_thresholds_with_hysteresis_and_one_row_per_pause(self):
        disk = Disk(free=121 * GB)  # 1000 GB: reserve 100 GB, pause below 120 GB, resume above 130 GB
        guard = self.guard(disk)
        self.assertTrue(guard.allow(force=True))
        disk.free = 119 * GB
        with self.assertLogs("tape", "ERROR") as logs:
            self.assertFalse(guard.allow(force=True))
        self.assertIn("disk reserve", logs.output[0])
        from_ms = self.wall[0]
        guard.drop("liquidations/um")
        guard.drop("liquidations/um")
        guard.drop("kraken/trades")
        disk.free = 125 * GB  # above the pause level but not above the resume level: still paused
        self.wall[0] += 60_000
        self.assertFalse(guard.allow(force=True))
        disk.free = 131 * GB
        self.wall[0] += 60_000
        with self.assertLogs("tape", "INFO"):
            self.assertTrue(guard.allow(force=True))
        rows = day_rows(self.root / "disk-reserve")
        self.assertEqual(rows, [{"reason": "disk_reserve", "from": from_ms, "to": from_ms + 120_000,
                                 "dropped": {"kraken/trades": 1, "liquidations/um": 2}}])
        self.assertEqual(guard.dropped, {})

    def test_exact_levels(self):
        disk = Disk(free=120 * GB)
        guard = self.guard(disk)
        self.assertTrue(guard.allow(force=True))  # exactly the pause level: not below it
        disk.free = 120 * GB - 4096
        with self.assertLogs("tape", "ERROR"):
            self.assertFalse(guard.allow(force=True))
        disk.free = 130 * GB
        self.assertFalse(guard.allow(force=True))  # exactly the resume level: not above it
        disk.free = 130 * GB + 4096
        with self.assertLogs("tape", "INFO"):
            self.assertTrue(guard.allow(force=True))

    def test_statvfs_at_most_once_a_minute_unless_forced(self):
        disk = Disk()
        guard = self.guard(disk)
        guard.allow()
        self.assertEqual(disk.calls, 1)
        self.clock.at += 59
        guard.allow()
        self.assertEqual(disk.calls, 1)
        guard.allow(force=True)
        self.assertEqual(disk.calls, 2)
        self.clock.at += 60
        guard.allow()
        self.assertEqual(disk.calls, 3)

    def test_error_once_an_hour_while_paused(self):
        disk = Disk(free=50 * GB)
        guard = self.guard(disk)
        with self.assertLogs("tape", "ERROR") as logs:
            guard.allow(force=True)
            for _ in range(59):
                self.clock.at += 60
                guard.allow()
            self.clock.at += 61
            guard.allow()
        self.assertEqual(len([e for e in logs.output if "disk reserve" in e]), 2)

    def test_governor_warning_at_the_reserve_plus_60_gb_once_a_day_with_days_left(self):
        disk = Disk(free=200 * GB)
        guard = self.guard(disk)
        guard.allow(force=True)
        disk.free = 155 * GB  # 45 GB used in 9 hours: 5 GB an hour; 35 GB to the pause level = 7 hours
        self.clock.at += 9 * 3600
        with self.assertLogs("tape", "ERROR") as logs:
            self.assertTrue(guard.allow(force=True))
        self.assertIn("the storage governor is not built; raw recording pauses in about 0.3 days", logs.output[0])
        self.clock.at += 3600
        with self.assertNoLogs("tape", "ERROR"):
            guard.allow(force=True)
        self.clock.at += 86_400
        with self.assertLogs("tape", "ERROR") as logs:
            guard.allow(force=True)
        self.assertIn("storage governor is not built", logs.output[0])

    def test_governor_warning_without_a_measured_decline(self):
        guard = self.guard(Disk(free=150 * GB))
        with self.assertLogs("tape", "ERROR") as logs:
            guard.allow(force=True)
        self.assertIn("raw recording pauses in about an unknown number of days", logs.output[0])

    def test_a_failing_statvfs_allows_and_warns(self):
        disk = Disk()
        disk.fail = True
        guard = self.guard(disk)
        with self.assertLogs("tape", "WARNING"):
            self.assertTrue(guard.allow(force=True))

    def test_close_while_paused_writes_the_row_with_the_stop_time(self):
        disk = Disk(free=10 * GB)
        guard = self.guard(disk)
        with self.assertLogs("tape", "ERROR"):
            guard.allow(force=True)
        start = self.wall[0]
        self.wall[0] += 5_000
        guard.close()
        self.assertEqual(day_rows(self.root / "disk-reserve"),
                         [{"reason": "disk_reserve", "from": start, "to": start + 5_000, "dropped": {}}])
        guard.close()  # once only
        self.assertEqual(len(day_rows(self.root / "disk-reserve")), 1)

    def test_day_files_drop_rows_while_paused_and_check_at_each_new_day_file(self):
        disk = Disk(free=500 * GB)
        guard = self.guard(disk)
        with mock.patch.object(tr, "GUARD", guard):
            files = tr.DayFiles(self.root / "liquidations" / "um")
            files.write('{"rt":1}', ms("2026-10-17T10:00:00"))
            self.assertEqual(disk.calls, 1)  # read before the day file was opened
            files.write('{"rt":2}', ms("2026-10-17T10:00:01"))
            self.assertEqual(disk.calls, 1)
            disk.free = 1 * GB
            with self.assertLogs("tape", "ERROR"):
                files.write('{"rt":3}', ms("2026-10-18T00:00:01"))  # a new day file: statvfs read again, refused
            self.assertEqual(disk.calls, 2)
            files.write('{"rt":4}', ms("2026-10-18T00:00:02"))
            disk.free = 500 * GB
            self.clock.at += 60
            with self.assertLogs("tape", "INFO"):
                files.write('{"rt":5}', ms("2026-10-18T00:01:02"))
            files.close()
        self.assertEqual(day_rows(self.root / "liquidations" / "um"), [{"rt": 1}, {"rt": 2}, {"rt": 5}])
        self.assertEqual(day_rows(self.root / "disk-reserve")[0]["dropped"], {"liquidations/um": 2})

    def test_metric_files_skip_while_paused_and_fetch_again_later(self):
        disk = Disk(free=1 * GB)
        guard = self.guard(disk)
        with mock.patch.object(tr, "GUARD", guard), self.assertLogs("tape", "ERROR"):
            mf = tr.MetricFile("open_interest", "BTCUSDT")
            self.assertEqual(mf.append([{"timestamp": 5, "x": 1}]), 0)
            self.assertEqual(mf.last, 0)  # the next pass asks Binance again (it keeps 30 days)
        self.assertFalse(mf.path.exists())
        disk.free = 500 * GB
        self.clock.at += 60
        with mock.patch.object(tr, "GUARD", guard), self.assertLogs("tape", "INFO"):
            self.assertEqual(mf.append([{"timestamp": 5, "x": 1}]), 1)

    def test_the_default_guard_reads_the_tape_root(self):
        self.assertIsInstance(tr.GUARD, tr.ReserveGuard)
        seen = []
        guard = tr.ReserveGuard(statvfs=lambda path: seen.append(path) or Disk()(path))
        guard.allow(force=True)
        self.assertEqual(seen, [str(self.root)])
        self.assertEqual((tr.RESERVE_FRACTION, tr.RESERVE_PAUSE_BYTES, tr.RESERVE_RESUME_BYTES,
                          tr.RESERVE_WARN_BYTES, tr.RESERVE_CHECK_EVERY_S), (0.10, 20 * GB, 30 * GB, 60 * GB, 60.0))

    def test_no_file_is_ever_deleted_by_age(self):
        folder = self.root / "kraken" / "tickers"
        files = tr.DayFiles(folder)
        start = ms("2025-01-01T12:00:00")
        for day in range(400):
            files.write(json.dumps({"rt": day}), start + day * 86_400_000)
        files.close()
        names = sorted(p.name for p in folder.iterdir())
        self.assertEqual(len(names), 400)
        self.assertEqual(names[0], "2025-01-01.jsonl.gz")
        source = Path(tr.__file__).read_text(encoding="utf-8")
        self.assertNotIn("KEEP_DAYS", source)
        self.assertNotIn("retention", source.lower())


class WriteErrorTests(Case):
    """A failing write (ENOSPC) is logged and the row dropped; the caller lives on, and the next write reopens the
    day file (cutting a torn tail) - so poll_books and poll_depth no longer die silently under gather()."""

    def test_a_failed_write_is_logged_dropped_and_the_file_reopened(self):
        files = tr.DayFiles(self.folder)
        files.write('{"rt":1}', ms("2026-10-17T10:00:00"))
        real = files.handle

        class Full:
            name = real.name

            def write(self, text):
                real.write(text[:3])  # a torn part reaches the file
                real.flush()
                raise OSError(28, "No space left on device")

            def fileno(self):
                return real.fileno()

            def flush(self):
                raise OSError(28, "No space left on device")

            def close(self):
                real.close()

        files.handle = Full()
        with self.assertLogs("tape", "ERROR") as logs:
            files.write('{"rt":2}', ms("2026-10-17T10:00:01"))
            files.write('{"rt":3}', ms("2026-10-17T10:00:02"))
        self.assertTrue(any("No space left" in e for e in logs.output))
        files.close()
        self.assertEqual((self.folder / "2026-10-17.jsonl").read_bytes(), b'{"rt":1}\n{"rt":3}\n')

    def test_poll_books_lives_through_a_write_error(self):
        writes = []
        real = tr.DayFiles._write

        def failing_once(files, day, line):
            writes.append(line)
            if len(writes) == 1:
                raise OSError(28, "No space left on device")
            return real(files, day, line)

        passes = []

        async def fake_wait(stop, deadline):
            passes.append(1)
            if len(passes) >= 2:
                stop.set()

        async def fake_get(url):
            return [{"symbol": "BTCUSDT"}]

        opened = []

        class Tracked(tr.DayFiles):  # poll_books keeps its day files open for the process's life; the test closes them
            def __init__(self, folder):
                super().__init__(folder)
                opened.append(self)

        async def scenario():
            stop = asyncio.Event()
            with mock.patch.object(tr.DayFiles, "_write", failing_once), mock.patch.object(tr, "get_json", fake_get), \
                    mock.patch.object(tr, "wait_until", fake_wait), mock.patch.object(tr, "DayFiles", Tracked):
                await asyncio.wait_for(tr.poll_books(stop), 10)

        with self.assertLogs("tape", "ERROR"):
            asyncio.run(scenario())
        for files in opened:
            files.close()
        self.assertEqual(len(writes), 4)  # two venues, two passes: the error did not end the task
        self.assertEqual(len(day_rows(self.root / "books" / "um")) + len(day_rows(self.root / "books" / "cm")), 3)


# ---------------------------------------------------------------------------------------------------------------
# Kraken: ready rule, per-product trade_snapshot gaps, subscribe/unsubscribe diff
# ---------------------------------------------------------------------------------------------------------------

def snapshot(product, *times, uid="s"):
    return {"feed": "trade_snapshot", "product_id": product, "trades": [
        {"product_id": product, "feed": "trade", "uid": f"{uid}{i}", "side": "buy", "type": "fill", "time": t,
         "qty": 1.0, "price": 1.0, "seq": i} for i, t in enumerate(times)]}


def trade(product, at, uid="t"):
    return {"product_id": product, "feed": "trade", "uid": uid, "side": "sell", "type": "fill", "time": at,
            "qty": 1.0, "price": 1.0, "seq": 1}


class KrakenReadyAndSnapshotGapTests(Case):
    T = ms("2026-10-17T08:00:00")

    def run_kraken(self, script, symbols):
        sockets = []
        real_sleep = asyncio.sleep

        async def fake_sleep(seconds, *args):
            await real_sleep(0)

        async def scenario():
            stop = asyncio.Event()
            clock = [self.T]
            kraken = tr.KrakenTrades()
            kraken.update(symbols)
            sockets.extend(script(clock, stop, kraken))
            pending = iter(sockets)
            with mock.patch.object(tr.websockets, "connect", lambda url, **kw: next(pending)), \
                    mock.patch.object(tr, "now_ms", lambda: clock[0]), mock.patch.object(tr.asyncio, "sleep", fake_sleep):
                await asyncio.wait_for(tr.record_stream(
                    "trades", lambda: tr.KRAKEN_WS, stop, kraken.subscribe, base="kraken",
                    options={"ping_interval": tr.KRAKEN_PING_S}, observe=kraken.observe,
                    files_class=tr.BackgroundDayFiles, stable_s=tr.KRAKEN_STABLE_S, ready=tr.kraken_ready), 20)
            return kraken

        with self.assertLogs("tape", "INFO"):
            kraken = asyncio.run(scenario())
        tr.join_gzip_workers(30)
        return kraken, sockets

    def test_the_start_and_reconnect_gaps_close_at_the_first_trade_or_trade_snapshot(self):
        t = self.T
        subscribed = {"event": "subscribed", "feed": "trade", "product_ids": ["PF_XBTUSD"]}

        def script(clock, stop, kraken):
            return [
                KrakenFakeSocket(clock, t + 1_000, [(t + 1_100, KR_INFO), (t + 1_200, subscribed),
                                                    (t + 1_300, {"feed": "heartbeat", "time": 1}),
                                                    (t + 1_400, KR_SNAPSHOT), (t + 1_500, KR_LIQUIDATION)], t + 2_000),
                KrakenFakeSocket(clock, t + 30_000, [(t + 30_100, KR_INFO)], t + 31_000),  # no trade at all
                KrakenFakeSocket(clock, t + 40_000, [(t + 40_100, KR_INFO), (t + 40_200, KR_FILL)], t + 41_000, stop),
            ]

        self.run_kraken(script, {"PF_XBTUSD"})
        gaps = [g for g in day_rows(self.root / "kraken" / "trades-gaps") if "product" not in g]
        self.assertEqual(gaps, [{"from": t, "to": t + 1_400}, {"from": t + 2_000, "to": t + 40_200}])
        rows = day_rows(self.root / "kraken" / "trades")
        self.assertEqual(len(rows), 8)  # every message is still kept, the info and heartbeat frames too

    def test_kraken_ready(self):
        self.assertTrue(tr.kraken_ready(KR_SNAPSHOT))
        self.assertTrue(tr.kraken_ready(KR_LIQUIDATION))
        for message in (KR_INFO, {"feed": "heartbeat"}, {"event": "subscribed", "feed": "trade"}, [1], "trade",
                        {"event": "alert", "feed": "trade"}):
            self.assertFalse(tr.kraken_ready(message), message)

    def test_a_per_product_gap_only_when_its_snapshot_does_not_reach_back(self):
        t = self.T
        last_btc, last_eth = t + 1_500, t + 1_600

        def script(clock, stop, kraken):
            return [
                KrakenFakeSocket(clock, t + 1_000, [
                    (t + 1_100, KR_INFO), (t + 1_200, snapshot("PF_XBTUSD", t - 9_000, t - 8_000)),
                    (t + 1_300, snapshot("PF_ETHUSD", t - 7_000)),
                    (t + 1_500, trade("PF_XBTUSD", last_btc)), (t + 1_600, trade("PF_ETHUSD", last_eth))], t + 2_000),
                KrakenFakeSocket(clock, t + 30_000, [
                    (t + 30_100, KR_INFO),
                    # XBT's 100 past trades start after its last recorded trade: a gap for XBT
                    (t + 30_200, snapshot("PF_XBTUSD", t + 20_000, t + 9_000)),
                    # ETH's reach back to (and past) its last recorded trade: no gap
                    (t + 30_300, snapshot("PF_ETHUSD", t + 25_000, last_eth)),
                    (t + 30_400, snapshot("PF_SOLUSD", t + 29_000)),  # never recorded before: no gap
                    (t + 30_500, snapshot("PF_ADAUSD"))], t + 31_000, stop),  # an empty snapshot: no gap
            ]

        kraken, _ = self.run_kraken(script, {"PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_ADAUSD"})
        products = [g for g in day_rows(self.root / "kraken" / "trades-gaps") if "product" in g]
        self.assertEqual(products, [{"product": "PF_XBTUSD", "from": last_btc, "to": t + 9_000}])
        self.assertEqual(kraken.last_trade["PF_XBTUSD"], t + 20_000)
        self.assertEqual(kraken.last_trade["PF_ETHUSD"], t + 25_000)

    def test_a_boolean_or_missing_time_is_no_trade_time(self):
        kraken = tr.KrakenTrades()
        kraken.observe({"feed": "trade", "product_id": "PF_XBTUSD", "time": True}, 10)
        kraken.observe({"feed": "trade_snapshot", "product_id": "PF_ETHUSD", "trades": [{"time": False}]}, 10)
        self.assertEqual(kraken.last_trade, {})
        self.assertEqual((tr.trade_time({"time": 5}), tr.trade_time({"time": True}), tr.trade_time("x")), (5, None, None))

    def test_snapshot_gap_rows_unit(self):
        kraken = tr.KrakenTrades()
        self.assertIsNone(kraken.observe(snapshot("PF_XBTUSD", 100, 50), 10))
        self.assertIsNone(kraken.observe(trade("PF_XBTUSD", 120), 10))
        self.assertIsNone(kraken.observe(trade("PF_XBTUSD", 110), 10))  # older than the last: the last stays 120
        self.assertEqual(kraken.last_trade["PF_XBTUSD"], 120)
        self.assertIsNone(kraken.observe(snapshot("PF_XBTUSD", 130, 120), 10))  # reaches exactly back: no gap
        self.assertEqual(kraken.observe(snapshot("PF_XBTUSD", 200, 131), 10),
                         [{"product": "PF_XBTUSD", "from": 130, "to": 131}])
        odd = {"feed": "trade_snapshot", "product_id": "PF_XBTUSD", "trades": [{"time": "x"}, "junk", {"time": True}]}
        self.assertIsNone(kraken.observe(odd, 10))
        self.assertIsNone(kraken.observe({"feed": "trade", "product_id": "PF_XBTUSD", "time": None}, 10))
        self.assertEqual(kraken.last_trade["PF_XBTUSD"], 200)


class SubscribeDiffTests(unittest.TestCase):
    """The hourly listing diff goes out on the open socket: subscribe for new products, unsubscribe for gone ones."""

    def test_new_and_gone_products_on_the_open_socket(self):
        class Ws:
            def __init__(self):
                self.sent = []

            async def send(self, text):
                self.sent.append(json.loads(text))

        async def scenario():
            kraken = tr.KrakenTrades()
            kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_OLDUSD"})
            ws = Ws()
            task = asyncio.create_task(kraken.subscribe(ws))
            await settle()
            kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_NEWUSD"})
            await settle()
            kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_NEWUSD"})  # no change: nothing sent
            await settle()
            kraken.update({"PF_XBTUSD"})
            await settle()
            task.cancel()
            return ws.sent

        with self.assertLogs("tape", "INFO"):
            sent = asyncio.run(scenario())
        self.assertEqual(sent, [
            {"event": "subscribe", "feed": "trade", "product_ids": ["PF_ETHUSD", "PF_OLDUSD", "PF_XBTUSD"]},
            {"event": "subscribe", "feed": "trade", "product_ids": ["PF_NEWUSD"]},
            {"event": "unsubscribe", "feed": "trade", "product_ids": ["PF_OLDUSD"]},
            {"event": "unsubscribe", "feed": "trade", "product_ids": ["PF_ETHUSD", "PF_NEWUSD"]},
        ])

    def test_unsubscribe_chunks_of_at_most_200(self):
        class Ws:
            def __init__(self):
                self.sent = []

            async def send(self, text):
                self.sent.append(json.loads(text))

        async def scenario():
            kraken = tr.KrakenTrades()
            kraken.update({f"PF_C{i:03d}USD" for i in range(450)} | {"PF_KEEPUSD"})
            ws = Ws()
            task = asyncio.create_task(kraken.subscribe(ws))
            await settle()
            kraken.update({"PF_KEEPUSD"})
            await settle()
            task.cancel()
            return ws.sent

        with self.assertLogs("tape", "INFO"):
            sent = asyncio.run(scenario())
        gone = [m for m in sent if m["event"] == "unsubscribe"]
        self.assertEqual([len(m["product_ids"]) for m in gone], [200, 200, 50])


# ---------------------------------------------------------------------------------------------------------------
# Funding snapshots aligned to UTC 300 s plus T - 300, T - 120, T + 30 and T + 120 s around each settlement
# ---------------------------------------------------------------------------------------------------------------

class FundingScheduleTests(unittest.TestCase):
    T = ms("2026-10-17T08:00:00")

    def test_settlement_times_of_each_venue(self):
        now = self.T - 3_600_000
        self.assertEqual(tr.settlement_times("bn", [{"nextFundingTime": self.T}, {"nextFundingTime": 0},
                                                    {"nextFundingTime": self.T + 14_400_000}, {"x": 1}, "junk"], now),
                         {self.T, self.T + 14_400_000})
        self.assertEqual(tr.settlement_times("by", [{"nextFundingTime": str(self.T)}, {"nextFundingTime": ""},
                                                    {"nextFundingTime": "0"}], now), {self.T})
        self.assertEqual(tr.settlement_times("ok", [{"fundingTime": str(self.T), "nextFundingTime": str(self.T + 8 * 3_600_000)}],
                                             now), {self.T})
        past, far = now - 1, now + 3 * 86_400_000
        self.assertEqual(tr.settlement_times("bn", [{"nextFundingTime": past}, {"nextFundingTime": far}], now), set())

    def test_grid_slots_and_the_four_instants_around_a_settlement(self):
        schedule = tr.FundingSchedule()
        now = self.T - 1_000_000  # 07:43:20
        schedule.learn({self.T}, now)
        slots = []
        for _ in range(9):
            slot, settle_tags, grid = schedule.next_slot(now)
            slots.append(((slot - self.T) // 1000, settle_tags, grid))
            now = slot
        self.assertEqual(slots, [
            (-900, [], True),  # 07:45 grid
            (-600, [], True),
            (-300, [[self.T, -300]], True),  # 07:55 grid and T - 300
            (-120, [[self.T, -120]], False),
            (0, [], True),
            (30, [[self.T, 30]], False),
            (120, [[self.T, 120]], False),
            (300, [], True),
            (600, [], True),
        ])

    def test_a_late_poll_skips_the_instants_it_overslept(self):
        schedule = tr.FundingSchedule()
        schedule.learn({self.T}, self.T - 1_000_000)
        # the poll was held up (a rate-limit pause) until T + 60 s: T - 300, T - 120 and T + 30 are gone, not taken late
        slot, tags, grid = schedule.next_slot(self.T + 60_000)
        self.assertEqual((slot - self.T, tags, grid), (120_000, [[self.T, 120]], False))
        self.assertEqual(sorted(schedule.extras), [])

    def test_instants_already_past_are_not_scheduled_and_a_t_seen_twice_counts_once(self):
        schedule = tr.FundingSchedule()
        now = self.T - 60_000  # one minute before T: T - 300 and T - 120 are past
        schedule.learn({self.T}, now)
        schedule.learn({self.T}, now)
        got = []
        for _ in range(3):
            slot, settle_tags, grid = schedule.next_slot(now)
            got.append(((slot - self.T) // 1000, settle_tags))
            now = slot
        self.assertEqual(got, [(0, []), (30, [[self.T, 30]]), (120, [[self.T, 120]])])

    def test_the_constants(self):
        self.assertEqual((tr.FUNDING_EVERY_S, tr.FUNDING_SETTLE_OFFSETS_S), (300.0, (-300, -120, 30, 120)))


class FundingPollTests(PollCase):
    T = ms("2026-10-17T07:56:10")
    SETTLE = ms("2026-10-17T08:00:00")

    def test_a_start_snapshot_then_aligned_slots_with_the_settlement_extras(self):
        bn = [{"symbol": "BTCUSDT", "lastFundingRate": "0.0001", "nextFundingTime": self.SETTLE, "time": 1}]
        clocks, asked = [], []

        async def fake_get_json(url):
            asked.append(url)
            return bn

        waits = []

        async def fake_wait(stop, deadline):
            waits.append(round(deadline - time.monotonic()))
            clocks[0][0] += waits[-1] * 1000  # the wait ends at the slot
            if len(waits) >= 5:
                stop.set()

        async def scenario():
            stop = asyncio.Event()
            clock = [self.T]
            clocks.append(clock)
            with mock.patch.object(tr, "get_json", fake_get_json), mock.patch.object(tr, "wait_until", fake_wait), \
                    mock.patch.object(tr, "now_ms", lambda: clock[0]):
                await asyncio.wait_for(tr.poll_funding(stop, "bn"), 20)

        asyncio.run(scenario())
        tr.join_gzip_workers(30)
        rows = day_rows(self.root / "funding" / "bn")
        s = self.SETTLE
        self.assertEqual([(r["rt"], r["slot"], r.get("settle")) for r in rows], [
            (self.T, None, None),  # at start, to learn T
            (s - 120_000, s - 120_000, [[s, -120]]),
            (s, s, None),
            (s + 30_000, s + 30_000, [[s, 30]]),
            (s + 120_000, s + 120_000, [[s, 120]]),
        ])
        self.assertEqual(waits, [110, 120, 30, 90, 180])
        self.assertEqual(asked, [tr.FUNDING_URLS["bn"]] * 5)
        self.assertTrue(all(r["rows"] == bn for r in rows))


# ---------------------------------------------------------------------------------------------------------------
# main wiring and --selftest
# ---------------------------------------------------------------------------------------------------------------

class CliTests(unittest.TestCase):
    def test_selftest_passes_offline_and_prints_the_pass_line(self):
        with mock.patch.object(tr.websockets, "__version__", "17.2", create=True), \
                mock.patch("builtins.print") as out:
            code = tr.selftest()
        lines = [" ".join(str(a) for a in call.args) for call in out.call_args_list]
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertRegex(lines[-1], r"^SELFTEST: PASS \((\d+) of \1 checks passed; no network was used\)$")
        self.assertGreaterEqual(int(lines[-1].split("(")[1].split()[0]), 10)

    def test_selftest_fails_on_another_websockets_version(self):
        with mock.patch.object(tr.websockets, "__version__", "16.0", create=True), \
                mock.patch("builtins.print") as out:
            code = tr.selftest()
        lines = [" ".join(str(a) for a in call.args) for call in out.call_args_list]
        self.assertEqual(code, 1)
        self.assertTrue(lines[-1].startswith("SELFTEST: FAIL ("))
        self.assertTrue(any(line.startswith("FAIL") and "websockets" in line for line in lines))

    def test_selftest_uses_no_network_takes_no_lock_and_writes_nothing_under_the_root(self):
        def no(*args, **kwargs):
            raise AssertionError("the selftest must not do this")

        root_before = tr.ROOT
        with mock.patch.object(tr.websockets, "__version__", "17.2", create=True), \
                mock.patch.object(tr.urllib.request, "urlopen", no), \
                mock.patch.object(tr.websockets, "connect", no), \
                mock.patch.object(tr, "fcntl", types.SimpleNamespace(flock=no)), \
                mock.patch.object(tr, "setup_logging", no), mock.patch("builtins.print"):
            self.assertEqual(tr.selftest(), 0)
        self.assertEqual(tr.ROOT, root_before)

    def test_selftest_closes_the_network_while_its_checks_run(self):
        seen = []
        real = tr.live_perpetuals

        def spy(instruments):  # called by one of the checks: what urlopen and websockets.connect are at that moment
            seen.append((tr.urllib.request.urlopen.__name__, tr.websockets.connect.__name__))
            return real(instruments)

        with mock.patch.object(tr.websockets, "__version__", "17.2", create=True), \
                mock.patch.object(tr, "live_perpetuals", spy), mock.patch("builtins.print"):
            self.assertEqual(tr.selftest(), 0)
        self.assertEqual(seen, [("refused_urlopen", "refused_connect")])

    def test_cli_arguments(self):
        with mock.patch.object(tr, "selftest", return_value=0) as selftest:
            self.assertEqual(tr.cli(["--selftest"]), 0)
        selftest.assert_called_once_with()
        ran = []

        async def fake_main():
            ran.append(1)

        with mock.patch.object(tr, "main", fake_main):
            self.assertEqual(tr.cli([]), 0)
        self.assertEqual(ran, [1])
        with mock.patch("sys.stderr"):
            self.assertEqual(tr.cli(["--venue", "x"]), 2)

    def test_selftest_as_a_process(self):
        # -I ignores PYTHON* variables but not TAPE_ROOT; the stub stands in for websockets 17.2 (the router's venv)
        code = ("import runpy, sys; sys.path.insert(0, sys.argv[1]); import websockets; websockets.__version__ = '17.2'; "
                "sys.argv = [sys.argv[2], '--selftest']; runpy.run_path(sys.argv[0], run_name='__main__')")
        env = dict(os.environ, TAPE_ROOT=str(HERE / "no-such-root"))
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(HERE / "stub"), str(HERE.parent / "tape_recorder.py")],
                              capture_output=True, text=True, timeout=120, env=env, cwd=str(HERE))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(done.stdout.strip().splitlines()[-1], r"^SELFTEST: PASS \((\d+) of \1 checks passed; no network was used\)$")
        self.assertFalse((HERE / "no-such-root").exists())


class MainWiringRevTests(Case):
    def test_the_kraken_stream_gets_the_ready_rule_and_main_closes_the_guard(self):
        started, closed = [], []

        def fake(name):
            async def task(*args, **kwargs):
                started.append((name, args, kwargs))
            return task

        class Loop:
            def add_signal_handler(self, sig, callback):
                pass

        names = ("record_stream", "poll_statistics", "poll_books", "poll_depth", "watch_public_ip",
                 "poll_kraken_instruments", "poll_kraken_tickers", "poll_kraken_status", "poll_kraken_depth", "poll_funding")
        flock = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=lambda handle, operation: None)
        import contextlib
        import signal
        handles, previous_open = [], getattr(tr, "open", open)

        def kept_open(file, *args, **kwargs):
            handle = previous_open(file, *args, **kwargs)
            handles.append(handle)
            return handle

        guard = types.SimpleNamespace(close=lambda: closed.append(len(started)))
        with contextlib.ExitStack() as stack:
            stack.callback(lambda: [h.close() for h in handles])
            stack.enter_context(mock.patch.object(tr, "open", kept_open, create=True))
            for name in names:
                stack.enter_context(mock.patch.object(tr, name, fake(name)))
            stack.enter_context(mock.patch.object(tr, "fcntl", flock))
            stack.enter_context(mock.patch.object(tr, "setup_logging", lambda: None))
            stack.enter_context(mock.patch.object(tr.asyncio, "get_running_loop", Loop))
            stack.enter_context(mock.patch.object(tr, "GUARD", guard))
            stack.enter_context(mock.patch.object(signal, "SIGHUP", getattr(signal, "SIGHUP", 1), create=True))
            stack.enter_context(self.assertLogs("tape", "INFO"))
            asyncio.run(tr.main())
        kr = [kw for n, args, kw in started if n == "record_stream" and args[0] == "trades"][0]
        self.assertIs(kr["ready"], tr.kraken_ready)
        binance = [kw for n, args, kw in started if n == "record_stream" and args[0] in ("um", "cm")]
        self.assertEqual(binance, [{}, {}])  # the Binance call sites are unchanged
        self.assertEqual(closed, [14])


class FakeFcntl:
    """flock per path: a second LOCK_NB flock on a path already held raises BlockingIOError, as the kernel does."""

    LOCK_EX, LOCK_NB = 2, 4

    def __init__(self):
        self.held = set()

    def flock(self, handle, flags):
        if not flags & self.LOCK_NB:
            raise AssertionError("a flock without LOCK_NB would wait for the holder instead of exiting")
        path = os.path.abspath(handle.name)
        if path in self.held:
            raise BlockingIOError("held")
        self.held.add(path)


class LockTests(Case):
    """The lock is opened for append and only the holder, after its flock, truncates it and writes "<pid>\\n": a refused
    second start leaves the running recorder's pid line alone (restart-recorder.sh reads it)."""

    def test_a_refused_second_start_keeps_the_holders_pid_line(self):
        with mock.patch.object(tr, "fcntl", FakeFcntl()):
            first = tr.take_lock(self.root / ".lock")
            self.addCleanup(first.close)
            self.assertEqual((self.root / ".lock").read_text(), f"{os.getpid()}\n")
            self.assertIsNone(tr.take_lock(self.root / ".lock"))
        self.assertEqual((self.root / ".lock").read_text(), f"{os.getpid()}\n")

    def test_the_holder_replaces_an_old_pid_line(self):
        (self.root / ".lock").write_text("99999999\nleft over\n")
        with mock.patch.object(tr, "fcntl", FakeFcntl()):
            handle = tr.take_lock(self.root / ".lock")
        handle.close()
        self.assertEqual((self.root / ".lock").read_text(), f"{os.getpid()}\n")

    def test_main_refused_keeps_the_holders_pid_line_and_starts_nothing(self):
        fake = FakeFcntl()
        with mock.patch.object(tr, "fcntl", fake):
            first = tr.take_lock(self.root / ".lock")
            self.addCleanup(first.close)
            (self.root / ".lock").write_text("4242\n")  # the running recorder's line, as restart-recorder.sh reads it
            with mock.patch.object(tr, "setup_logging", lambda: None), \
                    mock.patch.object(tr, "record_stream", side_effect=AssertionError("must not start")), \
                    self.assertLogs("tape", "ERROR") as logs:
                asyncio.run(tr.main())
        self.assertIn("another recorder holds", logs.output[0])
        self.assertEqual((self.root / ".lock").read_text(), "4242\n")

    @unittest.skipUnless(os.name == "posix" and hasattr(tr.fcntl, "flock"), "a real flock needs Linux")
    def test_a_refused_second_start_keeps_the_pid_line_with_the_real_flock(self):
        first = tr.take_lock(self.root / ".lock")
        self.assertIsNotNone(first)
        self.assertIsNone(tr.take_lock(self.root / ".lock"))  # a second open file description is refused
        self.assertEqual((self.root / ".lock").read_text(), f"{os.getpid()}\n")
        first.close()
        again = tr.take_lock(self.root / ".lock")
        self.assertIsNotNone(again)
        again.close()


if __name__ == "__main__":
    unittest.main()
