"""Tests of tape_recorder.py in a temporary folder, with fakes (no network): the LA-2 fixes (R-1 atomic gzip
rollover, R-2 torn tail and fsync pacing, R-3 the gap row of a restart) and RC-KR3 of 2026-10-16 (the Kraken
trade stream, tickers, status, depth, the Kraken REST pause, the funding snapshots of Binance, Bybit and OKX,
and the gzip worker of the new folders)."""

import asyncio
import contextlib
import datetime as dt
import email.message
import gzip
import io
import json
import logging
import os
import signal
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))  # the websockets stand-in
sys.path.insert(0, str(HERE.parent))
try:
    import fcntl  # noqa: F401
except ImportError:  # a Windows test host: only main() uses fcntl (the router is Linux)
    sys.modules["fcntl"] = types.ModuleType("fcntl")
import tape_recorder as tr  # noqa: E402

tr.log.addHandler(logging.NullHandler())  # quiet unless a test asks with assertLogs

if os.name == "nt":
    # The router is Linux. On a Windows test host the recorder's text files are opened without newline
    # translation (as on Linux), and the folder fsync, a POSIX call, does nothing.
    def _posix_open(file, mode="r", *args, **kwargs):
        if "b" not in mode:
            kwargs.setdefault("newline", "")
        return io.open(file, mode, *args, **kwargs)

    tr.open = _posix_open
    tr.fsync_dir = lambda folder: None


def ms(text):
    return int(dt.datetime.fromisoformat(text).replace(tzinfo=dt.UTC).timestamp() * 1000)


def lines_of(rows):
    return b"".join(json.dumps(r, separators=(",", ":")).encode() + b"\n" for r in rows)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patcher = mock.patch.object(tr, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        # the reserve guard sees a roomy disk (the test host's own free space must not pause these writes)
        roomy = mock.patch.object(tr, "GUARD", tr.ReserveGuard(statvfs=lambda path: types.SimpleNamespace(
            f_frsize=4096, f_blocks=10**12 // 4096, f_bavail=5 * 10**11 // 4096)))
        roomy.start()
        self.addCleanup(roomy.stop)
        self.addCleanup(tr.join_gzip_workers, 30)  # runs before the folder is removed
        self.folder = self.root / "books" / "um"
        self.folder.mkdir(parents=True)


class GzipRolloverTests(Case):
    """R-1: .gz.tmp, fsync, read back and compare, rename, folder fsync, THEN unlink the .jsonl."""

    OLD = lines_of([{"rt": i, "rows": [i] * 50} for i in range(2000)])

    def test_new_day_gzips_the_old_day_with_the_same_bytes(self):
        (self.folder / "2026-10-14.jsonl").write_bytes(self.OLD)
        files = tr.DayFiles(self.folder)
        files.write('{"rt":1}', ms("2026-10-15T00:00:01"))
        files.close()
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["2026-10-14.jsonl.gz", "2026-10-15.jsonl"])
        self.assertEqual(gzip.decompress((self.folder / "2026-10-14.jsonl.gz").read_bytes()), self.OLD)
        self.assertEqual((self.folder / "2026-10-15.jsonl").read_bytes(), b'{"rt":1}\n')

    def test_steps_run_in_order(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.OLD)
        events = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd):
            events.append("fsync")
            real_fsync(fd)

        def replace(src, dst):
            events.append(f"rename {Path(src).name} -> {Path(dst).name}")
            real_replace(src, dst)

        def fsync_dir(folder):
            events.append(f"folder fsync (plain file still there: {plain.exists()})")

        with mock.patch.object(tr.os, "fsync", fsync), mock.patch.object(tr.os, "replace", replace), \
                mock.patch.object(tr, "fsync_dir", fsync_dir):
            self.assertTrue(tr.gzip_day(plain))
        self.assertEqual(events, [
            "fsync",
            "rename 2026-10-14.jsonl.gz.tmp -> 2026-10-14.jsonl.gz",
            "folder fsync (plain file still there: True)",
        ])
        self.assertFalse(plain.exists())

    def test_read_back_that_differs_keeps_the_plain_file(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.OLD)
        with mock.patch.object(tr.gzip, "open", lambda *a, **k: io.BytesIO(b"something else")), \
                self.assertLogs("tape", "ERROR"):
            self.assertFalse(tr.gzip_day(plain))
        self.assertEqual(plain.read_bytes(), self.OLD)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["2026-10-14.jsonl"])

    def test_unreadable_read_back_keeps_the_plain_file(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.OLD)

        def broken(*args, **kwargs):
            raise gzip.BadGzipFile("torn")

        with mock.patch.object(tr.gzip, "open", broken), self.assertLogs("tape", "ERROR"):
            self.assertFalse(tr.gzip_day(plain))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["2026-10-14.jsonl"])

    def test_rollover_after_a_crash_mid_gzip_or_before_the_unlink(self):
        (self.folder / "2026-10-13.jsonl").write_bytes(self.OLD)
        (self.folder / "2026-10-13.jsonl.gz.tmp").write_bytes(b"\x1f\x8b torn")  # crash while writing
        (self.folder / "2026-10-14.jsonl").write_bytes(self.OLD)
        (self.folder / "2026-10-14.jsonl.gz").write_bytes(gzip.compress(self.OLD))  # crash before the unlink
        files = tr.DayFiles(self.folder)
        files.write('{"rt":1}', ms("2026-10-15T00:00:01"))
        files.close()
        names = sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(names, ["2026-10-13.jsonl.gz", "2026-10-14.jsonl.gz", "2026-10-15.jsonl"])
        for name in names[:2]:
            self.assertEqual(gzip.decompress((self.folder / name).read_bytes()), self.OLD)

    def test_torn_tail_of_an_old_day_is_cut_before_the_gzip(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.OLD + b'{"rt":99,"ro')
        self.assertTrue(tr.gzip_day(plain))
        self.assertEqual(gzip.decompress((self.folder / "2026-10-14.jsonl.gz").read_bytes()), self.OLD)


class TornTailAndFsyncTests(Case):
    """R-2: a torn tail is cut on open for append; every write is flushed; fsync at most once a second."""

    def test_torn_tail_is_cut_when_the_day_file_is_opened(self):
        path = self.folder / "2026-10-15.jsonl"
        path.write_bytes(b'{"rt":1}\n{"rt":2}\n{"rt":3,"rows":[1,')
        files = tr.DayFiles(self.folder)
        with self.assertLogs("tape", "WARNING"):
            files.write('{"rt":4}', ms("2026-10-15T10:00:00"))
        files.close()
        self.assertEqual(path.read_bytes(), b'{"rt":1}\n{"rt":2}\n{"rt":4}\n')

    def test_file_without_any_newline_is_emptied(self):
        path = self.folder / "2026-10-15.jsonl"
        path.write_bytes(b'{"rt":1')
        self.assertEqual(tr.trim_torn_tail(path), 7)
        self.assertEqual(path.read_bytes(), b"")

    def test_long_torn_tail_is_cut(self):
        path = self.folder / "2026-10-15.jsonl"
        path.write_bytes(b'{"rt":1}\n' + b"x" * 200_000)
        self.assertEqual(tr.trim_torn_tail(path), 200_000)
        self.assertEqual(path.read_bytes(), b'{"rt":1}\n')

    def test_whole_file_and_missing_file_are_left_alone(self):
        path = self.folder / "2026-10-15.jsonl"
        self.assertEqual(tr.trim_torn_tail(path), 0)
        path.write_bytes(b'{"rt":1}\n{"rt":2}\n')
        self.assertEqual(tr.trim_torn_tail(path), 0)
        self.assertEqual(path.read_bytes(), b'{"rt":1}\n{"rt":2}\n')

    def test_every_write_is_flushed_and_fsync_runs_at_most_once_a_second(self):
        path = self.folder / "2026-10-15.jsonl"
        clock = [100.0, 100.2, 100.5, 100.9, 101.1, 101.3]
        files = tr.DayFiles(self.folder)
        with mock.patch.object(tr.time, "monotonic", side_effect=clock), \
                mock.patch.object(tr.os, "fsync", wraps=os.fsync) as fsync:
            for i in range(len(clock)):
                files.write(json.dumps({"rt": i}), ms("2026-10-15T10:00:00") + i)
                self.assertEqual(len(path.read_bytes().splitlines()), i + 1)  # on disk before any close
            self.assertEqual(fsync.call_count, 2)  # at 100.0 and at 101.1
            files.close()
            self.assertEqual(fsync.call_count, 3)


class FakeSocket:
    """One connection: the clock moves to its open time, to each message's time, then to its close time."""

    def __init__(self, clock, opened, messages, closed, stop=None):
        self.clock, self.opened, self.messages, self.closed, self.stop = clock, opened, messages, closed, stop

    async def __aenter__(self):
        self.clock[0] = self.opened
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        return self.receive()

    async def receive(self):
        for at, message in self.messages:
            self.clock[0] = at
            yield json.dumps(message)
        self.clock[0] = self.closed
        if self.stop is not None:
            self.stop.set()


class StartGapTests(Case):
    """R-3: on start, a gap row from the last record of the newest day file to the first new message."""

    T = ms("2026-10-15T08:00:00")

    def liquidations(self):
        folder = self.root / "liquidations" / "um"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def run_stream(self, sockets_of):
        clock = [self.T]

        async def scenario():
            stop = asyncio.Event()
            sockets = iter(sockets_of(clock, stop))
            with mock.patch.object(tr.websockets, "connect", lambda url, **kwargs: next(sockets)), \
                    mock.patch.object(tr, "now_ms", lambda: clock[0]):
                await asyncio.wait_for(tr.record_stream("um", lambda: "wss://test/!forceOrder@arr", stop), 20)

        asyncio.run(scenario())

    def gap_rows(self):
        path = self.root / "liquidations" / "um-gaps" / "2026-10-15.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()]

    def test_last_record_ms(self):
        folder = self.liquidations()
        self.assertIsNone(tr.last_record_ms(folder))
        (folder / "2026-10-14.jsonl.gz").write_bytes(gzip.compress(lines_of([{"rt": 10}, {"rt": 20}])))
        self.assertEqual(tr.last_record_ms(folder), 20)
        (folder / "2026-10-15.jsonl").write_bytes(lines_of([{"rt": 30}, {"rt": 40}]) + b'{"rt":50,"m"')
        (folder / "2026-10-15.jsonl.gz.tmp").write_bytes(b"junk")
        self.assertEqual(tr.last_record_ms(folder), 40)
        (folder / "2026-10-16.jsonl").write_bytes(b"")
        self.assertEqual(tr.last_record_ms(folder), 40)

    def test_last_record_ms_of_a_large_file_reads_its_tail(self):
        folder = self.liquidations()
        (folder / "2026-10-15.jsonl").write_bytes(lines_of([{"rt": i, "m": "x" * 300} for i in range(10_000)]))
        self.assertEqual(tr.last_record_ms(folder), 9_999)

    def test_gap_from_the_last_record_to_the_first_message_then_reconnect_gaps(self):
        folder = self.liquidations()
        last = ms("2026-10-14T23:59:50")
        (folder / "2026-10-14.jsonl").write_bytes(lines_of([{"rt": last - 5000}, {"rt": last}]) + b'{"rt":')
        t = self.T
        self.run_stream(lambda clock, stop: [
            FakeSocket(clock, t + 5_000, [(t + 10_000, {"o": 1}), (t + 11_000, {"o": 2})], t + 12_000),
            FakeSocket(clock, t + 60_000, [(t + 61_000, {"o": 3})], t + 62_000, stop),
        ])
        self.assertEqual(self.gap_rows(), [{"from": last, "to": t + 10_000}, {"from": t + 12_000, "to": t + 60_000}])
        rows = [json.loads(line) for line in (folder / "2026-10-15.jsonl").read_text().splitlines()]
        self.assertEqual([(r["rt"], r["m"]["o"]) for r in rows], [(t + 10_000, 1), (t + 11_000, 2), (t + 61_000, 3)])
        old = gzip.decompress((folder / "2026-10-14.jsonl.gz").read_bytes())
        self.assertEqual(old, lines_of([{"rt": last - 5000}, {"rt": last}]))

    def test_reconnects_before_the_first_message_lie_inside_the_start_gap(self):
        folder = self.liquidations()
        last = ms("2026-10-15T07:00:00")
        (folder / "2026-10-15.jsonl").write_bytes(lines_of([{"rt": last}]))
        t = self.T
        self.run_stream(lambda clock, stop: [
            FakeSocket(clock, t + 5_000, [], t + 6_000),
            FakeSocket(clock, t + 30_000, [(t + 31_000, {"o": 1})], t + 32_000, stop),
        ])
        self.assertEqual(self.gap_rows(), [{"from": last, "to": t + 31_000}])

    def test_without_earlier_records_the_gap_starts_at_this_start(self):
        t = self.T
        self.run_stream(lambda clock, stop: [FakeSocket(clock, t + 5_000, [(t + 7_000, {"o": 1})], t + 8_000, stop)])
        self.assertEqual(self.gap_rows(), [{"from": t, "to": t + 7_000}])

    def test_binance_backoff_restarts_at_1_s_on_every_connect(self):
        t = self.T
        slept = []
        real_sleep = asyncio.sleep

        async def fake_sleep(seconds, *args):
            if seconds:
                slept.append(seconds)
            await real_sleep(0)

        with mock.patch.object(tr.asyncio, "sleep", fake_sleep):
            self.run_stream(lambda clock, stop: [
                FakeSocket(clock, t + 1_000, [(t + 1_100, {"o": 1})], t + 2_000),
                FakeSocket(clock, t + 10_000, [(t + 10_100, {"o": 2})], t + 11_000),
                FakeSocket(clock, t + 20_000, [(t + 20_100, {"o": 3})], t + 21_000, stop),
            ])
        self.assertEqual(slept, [1.0, 1.0])

    def test_binance_streams_connect_and_log_exactly_as_before(self):
        t = self.T
        calls = []

        async def scenario():
            stop = asyncio.Event()
            clock = [t]
            sockets = iter([FakeSocket(clock, t + 5_000, [(t + 7_000, {"o": 1})], t + 8_000, stop)])

            def connect(url, **kwargs):
                calls.append((url, kwargs))
                return next(sockets)

            with mock.patch.object(tr.websockets, "connect", connect), mock.patch.object(tr, "now_ms", lambda: clock[0]):
                await asyncio.wait_for(tr.record_stream("um", lambda: "wss://test/!forceOrder@arr", stop), 20)

        with self.assertLogs("tape", "INFO") as logs:
            asyncio.run(scenario())
        self.assertEqual(calls, [("wss://test/!forceOrder@arr", {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22})])
        self.assertIn("INFO:tape:um: connected (1 streams)", logs.output)
        self.assertEqual(sorted(p.name for p in (self.root / "liquidations").iterdir()), ["um", "um-gaps"])
        self.assertFalse((self.root / "kraken").exists())


# ---------------------------------------------------------------------------------------------------------
# RC-KR3 (2026-10-16): Kraken and the funding snapshots. Bodies are cut from the LIVE captures of
# .cache/kr-design/kraken-api/fixtures and .cache/kr-design/integration/live (shapes kept, rows trimmed).

KR_INFO = {"event": "info", "version": 1}
KR_SNAPSHOT = {"feed": "trade_snapshot", "product_id": "PF_XBTUSD", "trades": [
    {"product_id": "PF_XBTUSD", "feed": "trade", "uid": "a1", "side": "sell", "type": "partialLiquidation",
     "time": 1792122722209, "qty": 0.99, "price": 82102.0, "seq": 7442},
    {"product_id": "PF_XBTUSD", "feed": "trade", "uid": "a2", "side": "buy", "type": "fill",
     "time": 1792122664890, "qty": 1.66, "price": 82103.0, "seq": 7441},
]}
KR_LIQUIDATION = {"product_id": "PF_XBTUSD", "feed": "trade", "uid": "b1", "side": "buy", "type": "liquidation",
                  "time": 1792122978852, "qty": 0.0451, "price": 82110.5, "seq": 7443}
KR_PARTIAL = {"product_id": "PF_ETHUSD", "feed": "trade", "uid": "b2", "side": "sell", "type": "partial liquidation",
              "time": 1792122978900, "qty": 1.5, "price": 2437.9, "seq": 31006}
KR_FILL = {"product_id": "PF_ONDOUSD", "feed": "trade", "uid": "9c3d62d1", "side": "sell", "type": "fill",
           "time": 1792122978852, "qty": 1669.0, "price": 0.4649, "seq": 11571}
KR_ALERT = {"event": "alert", "message": "Couldn't subscribe to invalid product `PF_NOSUCHUSD`"}


def subscribed(ids):
    return {"event": "subscribed", "feed": "trade", "product_ids": ids}


def instrument(symbol, **extra):
    return {"symbol": symbol, "type": "flexible_futures", "tradeable": True, "isExpired": False} | extra


def ticker(symbol, index):
    return {"symbol": symbol, "last": index, "tag": "perpetual", "markPrice": index * 1.0001, "bid": index * 0.9999,
            "bidSize": 2661, "ask": index * 1.0001, "askSize": 3997, "vol24h": 10027, "volumeQuote": 10012.6962,
            "openInterest": 14384.0, "fundingRate": -4.2375361944041e-05, "fundingRatePrediction": -2.95e-05,
            "relativeFundingRate": -4.2433495833333e-05, "relativeFundingRatePrediction": -2.95820375e-05,
            "suspended": False, "indexPrice": index, "postOnly": False, "change24h": 0.01}


def status(name, dislocated=False, multiplier=1):
    return {"tradeable": name, "experiencingDislocation": dislocated, "priceDislocationDirection": None,
            "experiencingExtremeVolatility": multiplier > 1, "extremeVolatilityInitialMarginMultiplier": multiplier}


def success(**fields):
    return {"result": "success", "serverTime": "2026-10-15T10:00:00.000Z"} | fields


class KrakenFakeSocket(FakeSocket):
    """A Kraken connection: keeps what the client sends, and yields to the loop before and after each message
    so the subscribe task runs; a callable in the message list runs at that point (an /instruments update)."""

    def __init__(self, clock, opened, messages, closed, stop=None):
        super().__init__(clock, opened, messages, closed, stop)
        self.sent = []

    async def send(self, text):
        self.sent.append(json.loads(text))

    async def receive(self):
        await settle()
        for at, message in self.messages:
            if callable(message):
                message()
                await settle()
                continue
            self.clock[0] = at
            yield json.dumps(message)
            await settle()
        self.clock[0] = self.closed
        if self.stop is not None:
            self.stop.set()


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def day_rows(folder):
    """Every row of a day-file folder, oldest day first, gzipped days included."""
    rows = []
    for path in sorted(folder.glob("*.jsonl*")):
        if path.name.endswith(".jsonl"):
            rows += [json.loads(line) for line in path.read_text().splitlines()]
        elif path.name.endswith(".jsonl.gz"):
            rows += [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
    return rows


class KrakenTradeStreamTests(Case):
    """The trade feed of every live PF_ on one WebSocket: subscribe on connect, new listings on the open
    connection, ping 30 s, every message kept as {"rt", "m"}, resubscribe and a gap row on reconnect."""

    T = ms("2026-10-15T08:00:00")

    def run_kraken(self, script, symbols):
        calls = []
        sockets = []
        self.slept = []
        real_sleep = asyncio.sleep

        async def fake_sleep(seconds, *args):  # the reconnect backoff, recorded instead of slept
            if seconds:
                self.slept.append(seconds)
            await real_sleep(0)

        async def scenario():
            stop = asyncio.Event()
            clock = [self.T]
            kraken = tr.KrakenTrades()
            kraken.update(symbols)
            sockets.extend(script(clock, stop, kraken))
            pending = iter(sockets)

            def connect(url, **kwargs):
                calls.append((url, kwargs))
                return next(pending)

            with mock.patch.object(tr.websockets, "connect", connect), mock.patch.object(tr, "now_ms", lambda: clock[0]), \
                    mock.patch.object(tr.asyncio, "sleep", fake_sleep):
                await asyncio.wait_for(tr.record_stream(
                    "trades", lambda: tr.KRAKEN_WS, stop, kraken.subscribe, base="kraken",
                    options={"ping_interval": tr.KRAKEN_PING_S}, observe=kraken.observe,
                    files_class=tr.BackgroundDayFiles, stable_s=tr.KRAKEN_STABLE_S), 20)

        with self.assertLogs("tape", "INFO") as logs:
            asyncio.run(scenario())
        tr.join_gzip_workers(30)
        return calls, sockets, logs.output

    def test_subscribe_resubscribe_new_listing_gap_rows_and_every_message_kept(self):
        t = self.T
        first = [(t + 1_100, KR_INFO), (t + 1_200, subscribed(["PF_ETHUSD", "PF_XBTUSD"])), (t + 1_300, KR_SNAPSHOT),
                 (t + 1_400, KR_LIQUIDATION), (t + 1_500, KR_PARTIAL), (t + 1_600, KR_ALERT)]
        second = [(t + 30_100, KR_INFO), (t + 30_200, KR_FILL)]

        def script(clock, stop, kraken):
            listing = (0, lambda: kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_NEWUSD"}))
            return [KrakenFakeSocket(clock, t + 1_000, first[:4] + [listing] + first[4:], t + 2_000),
                    KrakenFakeSocket(clock, t + 30_000, second, t + 31_000, stop)]

        calls, sockets, logs = self.run_kraken(script, {"PF_XBTUSD", "PF_ETHUSD"})
        options = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22, "ping_interval": 30.0}
        self.assertEqual(calls, [("wss://futures.kraken.com/ws/v1", options)] * 2)
        self.assertEqual(sockets[0].sent, [
            {"event": "subscribe", "feed": "trade", "product_ids": ["PF_ETHUSD", "PF_XBTUSD"]},
            {"event": "subscribe", "feed": "trade", "product_ids": ["PF_NEWUSD"]},
        ])
        self.assertEqual(sockets[1].sent, [
            {"event": "subscribe", "feed": "trade", "product_ids": ["PF_ETHUSD", "PF_NEWUSD", "PF_XBTUSD"]},
        ])
        rows = day_rows(self.root / "kraken" / "trades")
        self.assertEqual(rows, [{"rt": at, "m": m} for at, m in first + second])  # every type, every message
        gaps = day_rows(self.root / "kraken" / "trades-gaps")
        self.assertEqual(gaps, [{"from": t, "to": t + 1_100}, {"from": t + 2_000, "to": t + 30_000}])
        line = (self.root / "kraken" / "trades" / "2026-10-15.jsonl").read_text().splitlines()[3]
        self.assertEqual(line, json.dumps({"rt": t + 1_400, "m": KR_LIQUIDATION}, separators=(",", ":")))
        for wanted in ("trade type 'partialLiquidation' first seen (snapshot:PF_XBTUSD)",
                       "trade type 'fill' first seen (snapshot:PF_XBTUSD)",
                       "trade type 'liquidation' first seen (PF_XBTUSD)",
                       "trade type 'partial liquidation' first seen (PF_ETHUSD)"):
            self.assertTrue(any(wanted in entry for entry in logs), wanted)
        self.assertEqual(sum("first seen" in entry for entry in logs), 4)  # once per type
        self.assertTrue(any(e.startswith("WARNING:tape:kraken/trades: alert: Couldn't subscribe") for e in logs))
        self.assertIn("INFO:tape:kraken/trades: connected", logs)

    def test_connection_before_the_product_list_subscribes_when_it_arrives(self):
        t = self.T

        def script(clock, stop, kraken):
            arrive = (0, lambda: kraken.update({"PF_SOLUSD"}))
            return [KrakenFakeSocket(clock, t + 1_000, [(t + 1_100, KR_INFO), arrive, (t + 1_200, KR_FILL)], t + 2_000, stop)]

        calls, sockets, logs = self.run_kraken(script, set())
        self.assertEqual(sockets[0].sent, [{"event": "subscribe", "feed": "trade", "product_ids": ["PF_SOLUSD"]}])

    def test_restart_gap_starts_at_the_last_kraken_record(self):
        folder = self.root / "kraken" / "trades"
        folder.mkdir(parents=True)
        last = ms("2026-10-15T07:59:00")
        (folder / "2026-10-15.jsonl").write_bytes(lines_of([{"rt": last, "m": KR_FILL}]))
        t = self.T

        def script(clock, stop, kraken):
            return [KrakenFakeSocket(clock, t + 1_000, [(t + 1_100, KR_INFO)], t + 2_000, stop)]

        self.run_kraken(script, {"PF_XBTUSD"})
        self.assertEqual(day_rows(self.root / "kraken" / "trades-gaps"), [{"from": last, "to": t + 1_100}])

    def test_a_listing_after_a_reconnect_goes_to_the_new_connection_only(self):
        t = self.T

        def script(clock, stop, kraken):
            listing = (0, lambda: kraken.update({"PF_XBTUSD", "PF_NEWUSD"}))
            return [KrakenFakeSocket(clock, t + 1_000, [(t + 1_100, KR_INFO)], t + 2_000),
                    KrakenFakeSocket(clock, t + 30_000, [(t + 30_100, KR_INFO), listing, (t + 30_200, KR_FILL)],
                                     t + 31_000, stop)]

        _, sockets, _ = self.run_kraken(script, {"PF_XBTUSD"})
        trade = {"event": "subscribe", "feed": "trade"}
        self.assertEqual(sockets[0].sent, [trade | {"product_ids": ["PF_XBTUSD"]}])  # its subscribe ended with it
        self.assertEqual(sockets[1].sent, [trade | {"product_ids": ["PF_XBTUSD"]}, trade | {"product_ids": ["PF_NEWUSD"]}])

    def test_backoff_restarts_only_after_a_connection_that_lasted_30_s(self):
        t = self.T

        def script(clock, stop, kraken):
            return [KrakenFakeSocket(clock, t + 1_000, [(t + 1_100, KR_INFO)], t + 2_000),  # dropped after 1 s
                    KrakenFakeSocket(clock, t + 10_000, [(t + 10_100, KR_INFO)], t + 11_000),  # and again
                    KrakenFakeSocket(clock, t + 20_000, [(t + 20_100, KR_INFO)], t + 50_000),  # 30 s: stable
                    KrakenFakeSocket(clock, t + 60_000, [(t + 60_100, KR_INFO)], t + 61_000),
                    KrakenFakeSocket(clock, t + 70_000, [(t + 70_100, KR_INFO)], t + 71_000, stop)]

        calls, sockets, _ = self.run_kraken(script, {"PF_XBTUSD"})
        self.assertEqual(len(calls), 5)
        self.assertEqual(self.slept, [1.0, 2.0, 1.0, 2.0])
        wanted = [{"event": "subscribe", "feed": "trade", "product_ids": ["PF_XBTUSD"]}]
        self.assertTrue(all(s.sent == wanted for s in sockets))


class KrakenTradesUnitTests(unittest.TestCase):
    def test_live_perpetuals_keeps_live_pf_only(self):
        rows = [instrument("PF_XBTUSD"), instrument("PF_ANTHROPICXUSD"), instrument("PF_1000X2USD"),
                instrument("PI_XBTUSD", type="futures_inverse"), instrument("FI_XBTUSD_261030"),
                instrument("FF_XBTUSD_261030"), instrument("PF_GONEUSD", isExpired=True),
                instrument("PF_HALTUSD", tradeable=False), instrument("PF_bad"), instrument("PF_X USD"),
                instrument("PF_XBTUSDT"), instrument("XPF_XBTUSD"),
                {"symbol": 7}, "junk", instrument("PF_NOFLAGSUSD") | {"tradeable": None}]
        self.assertEqual(tr.live_perpetuals(rows), {"PF_XBTUSD", "PF_ANTHROPICXUSD", "PF_1000X2USD", "PF_NOFLAGSUSD"})
        self.assertEqual(tr.live_perpetuals({"instruments": rows}), set())
        self.assertEqual(tr.live_perpetuals(None), set())

    def test_subscribe_sends_chunks_of_at_most_200(self):
        class Ws:
            def __init__(self):
                self.sent = []

            async def send(self, text):
                self.sent.append(json.loads(text)["product_ids"])

        async def scenario():
            kraken = tr.KrakenTrades()
            kraken.update({f"PF_C{i:03d}USD" for i in range(450)})
            ws = Ws()
            task = asyncio.create_task(kraken.subscribe(ws))
            await settle()
            task.cancel()
            return ws.sent

        sent = asyncio.run(scenario())
        self.assertEqual([len(ids) for ids in sent], [200, 200, 50])
        self.assertEqual(sum(sent, []), sorted(f"PF_C{i:03d}USD" for i in range(450)))

    def test_a_listing_that_arrives_during_the_sends_is_subscribed(self):
        class Ws:
            def __init__(self, kraken):
                self.kraken, self.sent = kraken, []

            async def send(self, text):
                self.sent.append(json.loads(text)["product_ids"])
                if len(self.sent) == 1:
                    self.kraken.update({"PF_XBTUSD", "PF_NEWUSD"})  # /instruments answers while the send is out
                await asyncio.sleep(0)

        async def scenario():
            kraken = tr.KrakenTrades()
            kraken.update({"PF_XBTUSD"})
            ws = Ws(kraken)
            task = asyncio.create_task(kraken.subscribe(ws))
            await settle()
            task.cancel()
            return ws.sent

        self.assertEqual(asyncio.run(scenario()), [["PF_XBTUSD"], ["PF_NEWUSD"]])

    def test_subscribe_ends_quietly_when_the_send_fails(self):
        class Ws:
            async def send(self, text):
                raise tr.websockets.WebSocketException("closed")

        async def scenario():
            kraken = tr.KrakenTrades()
            kraken.update({"PF_XBTUSD"})
            await asyncio.wait_for(kraken.subscribe(Ws()), 5)

        with self.assertLogs("tape", "WARNING") as logs:
            asyncio.run(scenario())
        self.assertIn("subscribe failed: WebSocketException: closed", logs.output[0])

    def test_update_logs_only_changes_and_wakes_on_additions_and_delistings(self):
        async def scenario():
            kraken = tr.KrakenTrades()
            first = kraken.changed
            kraken.update({"PF_XBTUSD", "PF_ETHUSD"})
            second = kraken.changed
            kraken.update({"PF_XBTUSD"})  # a delisting: an unsubscribe on the open socket (PLAT-10)
            third = kraken.changed
            kraken.update({"PF_XBTUSD"})  # no change: nothing wakes
            return first.is_set(), second.is_set(), third.is_set(), third is kraken.changed

        with self.assertLogs("tape", "INFO") as logs:
            woke_first, woke_second, woke_third, same = asyncio.run(scenario())
        self.assertEqual((woke_first, woke_second, woke_third, same), (True, True, False, True))
        self.assertEqual(logs.output, ["INFO:tape:kraken: 2 live PF_ perpetuals (2 new, 0 gone)",
                                       "INFO:tape:kraken: 1 live PF_ perpetuals (0 new, 1 gone)"])

    def test_hourly_traffic_and_type_counts(self):
        kraken = tr.KrakenTrades()
        with self.assertLogs("tape", "INFO"):
            kraken.observe(KR_FILL, 1_000_000)
            kraken.observe(KR_SNAPSHOT, 500_000)
        kraken.window = time.monotonic() - 3_601
        with self.assertLogs("tape", "INFO") as logs:
            kraken.observe(KR_LIQUIDATION, 500_000)
        stats = [entry for entry in logs.output if "last 60 min" in entry]
        self.assertEqual(stats, ["INFO:tape:kraken/trades: last 60 min: 3 messages, 2.0 MB, trade types "
                                 "{'fill': 1, 'liquidation': 1, 'snapshot:fill': 1, 'snapshot:partialLiquidation': 1}"])
        self.assertEqual((kraken.messages, kraken.size, len(kraken.counts)), (0, 0, 0))

    def test_observe_ignores_events_and_odd_shapes(self):
        kraken = tr.KrakenTrades()
        for message in (subscribed(["PF_XBTUSD"]), {"event": "subscribed", "feed": "trade_snapshot"}, [1, 2], "x",
                        {"feed": "trade_snapshot", "trades": "no"}, {"feed": "heartbeat", "time": 1}):
            kraken.observe(message, 10)
        self.assertEqual((kraken.messages, kraken.size, dict(kraken.counts)), (6, 60, {}))


class FakeRest:
    """KrakenRest's stand-in: the answers in call order as (path, clock ms, body); the clock moves to each."""

    def __init__(self, script, clock):
        self.script, self.clock, self.asked = list(script), clock, []

    async def get(self, path):
        self.asked.append(path)
        if not self.script:
            return None
        wanted, at, body = self.script.pop(0)
        assert path == wanted, (path, wanted)
        self.clock[0] = at
        return body


class PollCase(Case):
    T = ms("2026-10-15T10:00:00")

    def run_poll(self, poll, passes, now=None):
        """Runs poll(stop) until wait_until has been called `passes` times; returns each wait's length in s."""
        clock = [now or self.T]
        waits = []

        async def fake_wait(stop, deadline):
            waits.append(deadline - time.monotonic())
            if len(waits) >= passes:
                stop.set()

        async def scenario():
            stop = asyncio.Event()
            with mock.patch.object(tr, "wait_until", fake_wait), mock.patch.object(tr, "now_ms", lambda: clock[0]):
                await asyncio.wait_for(poll(stop, clock), 20)

        asyncio.run(scenario())
        tr.join_gzip_workers(30)
        return waits

    def assertWaits(self, waits, wanted):  # noqa: N802 - unittest style
        self.assertEqual(len(waits), len(wanted))
        for got, want in zip(waits, wanted):
            self.assertAlmostEqual(got, want, delta=1.0)


class KrakenPollTests(PollCase):
    def test_tickers_every_60_s_keep_every_ticker_and_the_usdt_index(self):
        tickers = [ticker("PF_XBTUSD", 82088.21), ticker("PF_USDTUSD", 0.99863), ticker("FF_XBTUSD_261030", 82100.0)]
        t = self.T

        def poll(stop, clock):
            rest = FakeRest([("/tickers", t, success(tickers=tickers)), ("/tickers", t + 60_000, {"bad": 1})], clock)
            return tr.poll_kraken_tickers(stop, rest)

        waits = self.run_poll(poll, 3)
        self.assertWaits(waits, [60, 60, 60])
        rows = day_rows(self.root / "kraken" / "tickers")
        self.assertEqual(rows, [{"rt": t, "st": "2026-10-15T10:00:00.000Z", "usdt": 0.99863, "rows": tickers}])

    def test_status_writes_the_full_list_then_changes_only_and_the_full_list_again_each_day(self):
        t = self.T
        day2 = ms("2026-10-16T00:01:00")
        base = [status("PF_XBTUSD"), status("PF_ETHUSD"), status("PF_OLDUSD")]
        changed = [status("PF_XBTUSD", dislocated=True), status("PF_ETHUSD"), status("PF_NEWUSD", multiplier=2)]
        script = [
            ("/instruments/status", t, success(instrumentStatus=base)),
            ("/instruments/status", t + 300_000, success(instrumentStatus=list(reversed(base)))),  # same: no row
            ("/instruments/status", t + 600_000, success(instrumentStatus=changed)),
            ("/instruments/status", t + 900_000, None),  # a failed read: no row, the state is kept
            ("/instruments/status", t + 1_200_000, success(instrumentStatus=changed)),  # same: no row
            ("/instruments/status", day2, success(instrumentStatus=changed)),  # a new day: the full list
        ]

        def poll(stop, clock):
            return tr.poll_kraken_status(stop, FakeRest(script, clock))

        waits = self.run_poll(poll, 6)
        self.assertWaits(waits, [300] * 6)
        st = "2026-10-15T10:00:00.000Z"
        self.assertEqual(day_rows(self.root / "kraken" / "status"), [
            {"rt": t, "st": st, "full": True, "rows": sorted(base, key=lambda s: s["tradeable"])},
            {"rt": t + 600_000, "st": st, "full": False, "rows": [changed[2], changed[0]], "gone": ["PF_OLDUSD"]},
            {"rt": day2, "st": st, "full": True, "rows": sorted(changed, key=lambda s: s["tradeable"])},
        ])
        names = sorted(p.name for p in (self.root / "kraken" / "status").iterdir())
        self.assertEqual(names, ["2026-10-15.jsonl.gz", "2026-10-16.jsonl"])  # the finished day gzipped by the worker

    def test_depth_of_the_13_floor_coins_trimmed_to_20_levels_best_first_evenly_spaced(self):
        t = self.T
        # Kraken's REST book: both sides in RISING price (bids worst first), full depth.
        bids = [[float(p), 0.5] for p in range(81_000, 82_067)]
        asks = [[float(p), 0.25] for p in range(82_067, 83_000)] + [["junk", 1], [True, 1], [82_100.0]]
        script = []
        for i, symbol in enumerate(tr.KRAKEN_FLOOR):
            body = success(orderBook={"bids": bids, "asks": asks}) if symbol != "PF_TAOUSD" else None
            script.append((f"/orderbook?symbol={symbol}", t + i * 138_000, body))

        def poll(stop, clock):
            return tr.poll_kraken_depth(stop, FakeRest(script, clock))

        with self.assertLogs("tape", "INFO") as logs:
            waits = self.run_poll(poll, 13)
        self.assertEqual(len(tr.KRAKEN_FLOOR), 13)
        self.assertWaits(waits, [1800 / 13 * (i + 1) for i in range(13)])
        rows = day_rows(self.root / "kraken" / "depth")
        self.assertEqual([r["s"] for r in rows], [s for s in tr.KRAKEN_FLOOR if s != "PF_TAOUSD"])
        first = rows[0]
        self.assertEqual(first["rt"], t)
        self.assertEqual(first["b"], [[float(p), 0.5] for p in range(82_066, 82_046, -1)])
        self.assertEqual(first["a"], [[float(p), 0.25] for p in range(82_067, 82_087)])
        self.assertEqual(first["st"], "2026-10-15T10:00:00.000Z")
        self.assertIn("INFO:tape:kraken depth pass: 12 of 13 symbols", logs.output[-1])

    def test_the_floor_coins_are_the_13_of_the_plan(self):
        # PLAN 6.4 RC-KR4: BTC, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA (BTC is XBT on Kraken)
        coins = ("XBT", "ETH", "ZEC", "SOL", "XRP", "NEAR", "HYPE", "DOGE", "STRK", "LINK", "BNB", "TAO", "ADA")
        self.assertEqual(tr.KRAKEN_FLOOR, tuple(f"PF_{coin}USD" for coin in coins))

    def test_instruments_hourly_and_every_minute_until_a_read_works(self):
        t = self.T
        live = [instrument("PF_XBTUSD"), instrument("PF_ETHUSD"), instrument("PI_XBTUSD")]
        seen = []

        def poll(stop, clock):
            kraken = tr.KrakenTrades()
            kraken.update = lambda symbols: seen.append(sorted(symbols))
            script = [("/instruments", t, None),  # an error (logged by KrakenRest)
                      ("/instruments", t + 60_000, success(instruments=[instrument("PI_XBTUSD")])),
                      ("/instruments", t + 120_000, success(instruments=live))]
            return tr.poll_kraken_instruments(stop, FakeRest(script, clock), kraken)

        with self.assertLogs("tape", "WARNING") as logs:
            waits = self.run_poll(poll, 3)
        self.assertWaits(waits, [60, 60, 3600])
        self.assertEqual(seen, [["PF_ETHUSD", "PF_XBTUSD"]])
        self.assertIn("no live PF_ perpetual", logs.output[0])


class KrakenRestTests(unittest.TestCase):
    """2 a second at most; a 429, 403, Cloudflare 1015 or apiLimitExceeded stops every Kraken poll 600 s."""

    def run_gets(self, answers, paths, rest=None):
        rest = rest or tr.KrakenRest()
        asked = []

        def fake_http(url):
            asked.append(url)
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        async def scenario():
            with mock.patch.object(tr, "http_get_json", fake_http), mock.patch.object(tr, "KRAKEN_MIN_GAP_S", 0.0):
                return [await rest.get(path) for path in paths]

        return asyncio.run(scenario()), asked, rest

    def test_success_answer_is_returned(self):
        body = success(tickers=[])
        got, asked, _ = self.run_gets([(200, body, {})], ["/tickers"])
        self.assertEqual(got, [body])
        self.assertEqual(asked, ["https://futures.kraken.com/derivatives/api/v3/tickers"])

    def test_rate_limit_answers_pause_all_kraken_rest_for_600_s(self):
        for answer in [(429, "error code: 1015", {}), (403, "<html>Forbidden</html>", {}),
                       (400, "error code: 1015", {}), (503, '<span class="cf-error-code">1015</span>', {}),
                       (200, {"result": "error", "error": "apiLimitExceeded"}, {}),
                       (429, {"result": "error", "error": "x"}, {"Retry-After": "30"})]:
            with self.subTest(answer=answer), self.assertLogs("tape", "WARNING") as logs:
                got, asked, rest = self.run_gets([answer], ["/tickers", "/instruments/status", "/orderbook?symbol=PF_XBTUSD"])
                self.assertEqual(got, [None, None, None])
                self.assertEqual(len(asked), 1)  # the other two never reached Kraken
                self.assertAlmostEqual(rest.paused_until - time.monotonic(), 600, delta=2)
                self.assertIn("all Kraken REST paused 600 s", logs.output[0])
                rest.paused_until = 0.0  # the pause is over
                got, asked, _ = self.run_gets([(200, success(), {})], ["/tickers"], rest)
                self.assertEqual(got, [success()])

    def test_a_longer_retry_after_wins(self):
        with self.assertLogs("tape", "WARNING"):
            _, _, rest = self.run_gets([(429, "", {"retry-after": "1200"})], ["/tickers"])
        self.assertAlmostEqual(rest.paused_until - time.monotonic(), 1200, delta=2)
        self.assertEqual(tr.retry_after_s({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), 0.0)
        for value, seconds in (("inf", 3600.0), ("1e12", 3600.0), ("nan", 0.0), ("-5", 0.0), ("3599", 3599.0)):
            self.assertEqual(tr.retry_after_s({"Retry-After": value}), seconds, value)  # never an endless pause

    def test_error_shapes_and_failures_give_none_without_a_pause(self):
        answers = [
            (200, {"result": "error", "error": "invalidArgument"}, {}),  # flat error
            (400, {"status": "BAD_REQUEST", "result": "error", "errors": [{"code": 11, "message": "x"}]}, {}),
            (404, {"status": "NOT_FOUND"}, {}),
            (400, "Unsupported resolution", {}),  # plain text (charts)
            (502, "<html>Bad gateway. Cloudflare Ray ID: 8c2b1015af3e9d21</html>", {}),  # 1015 inside a Ray ID
            (200, [1, 2], {}),
            TimeoutError("timed out"),
            ValueError("Expecting value"),  # a page that is not JSON
            tr.http.client.IncompleteRead(b"x"),
        ]
        n = len(answers)
        with self.assertLogs("tape", "WARNING") as logs:
            got, asked, rest = self.run_gets(answers, ["/tickers"] * n)
        self.assertEqual(got, [None] * n)
        self.assertEqual(len(asked), n)
        self.assertEqual(rest.paused_until, 0.0)
        self.assertEqual(len(logs.output), n)

    def test_a_pause_stops_a_request_already_waiting_for_its_slot(self):
        asked, release = [], threading.Event()

        def fake_http(url):
            asked.append(url)
            release.wait(5)  # the first request stays out until the second waits for its slot
            return 429, "error code: 1015", {}

        async def scenario():
            rest = tr.KrakenRest()
            with mock.patch.object(tr, "http_get_json", fake_http):  # the real 0.5 s spacing
                first = asyncio.create_task(rest.get("/tickers"))
                while not asked:
                    await asyncio.sleep(0.01)
                second = asyncio.create_task(rest.get("/instruments/status"))
                await asyncio.sleep(0.05)
                self.assertGreater(rest.next_at - time.monotonic(), 0.6)  # the second holds the next slot and sleeps
                release.set()  # the first answers 429 while the second sleeps
                return [await first, await second]

        with self.assertLogs("tape", "WARNING") as logs:
            got = asyncio.run(scenario())
        self.assertEqual(got, [None, None])
        self.assertEqual(asked, ["https://futures.kraken.com/derivatives/api/v3/tickers"])
        self.assertEqual(len(logs.output), 1)

    def test_requests_are_at_least_half_a_second_apart(self):
        slept = []

        async def fake_sleep(seconds):
            slept.append(seconds)

        async def scenario():
            rest = tr.KrakenRest()
            with mock.patch.object(tr, "http_get_json", lambda url: (200, success(), {})), \
                    mock.patch.object(tr.asyncio, "sleep", fake_sleep):
                for _ in range(3):
                    await rest.get("/tickers")

        asyncio.run(scenario())
        self.assertEqual(len(slept), 2)
        self.assertAlmostEqual(slept[0], 0.5, delta=0.1)
        self.assertAlmostEqual(slept[1], 1.0, delta=0.1)


class HttpGetJsonTests(unittest.TestCase):
    class Response:
        def __init__(self, body, headers):
            self.status, self.body, self.headers = 200, body, headers

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return self.body

    def get(self, opened):
        seen = []

        def urlopen(request, timeout):
            seen.append((request.full_url, dict(request.header_items()), timeout))
            if isinstance(opened, Exception):
                raise opened
            return opened

        with mock.patch.object(tr.urllib.request, "urlopen", urlopen):
            return tr.http_get_json("https://futures.kraken.com/derivatives/api/v3/tickers"), seen

    def test_gzip_and_plain_answers(self):
        body = {"result": "success", "tickers": [{"symbol": "PF_XBTUSD"}]}
        packed = gzip.compress(json.dumps(body).encode())
        (status, got, headers), seen = self.get(self.Response(packed, {"Content-Encoding": "gzip"}))
        self.assertEqual((status, got), (200, body))
        self.assertEqual(seen[0][1], {"User-agent": tr.USER_AGENT, "Accept-encoding": "gzip"})
        self.assertEqual(seen[0][2], tr.HTTP_TIMEOUT_S)
        (status, got, _), _ = self.get(self.Response(json.dumps(body).encode(), {}))
        self.assertEqual((status, got), (200, body))

    def test_error_answers_give_json_or_text(self):
        def error(code, body, **headers):
            message = email.message.Message()
            for key, value in headers.items():
                message[key.replace("_", "-")] = value
            return urllib.error.HTTPError("https://x", code, "x", message, io.BytesIO(body))

        (status, got, headers), _ = self.get(error(429, b"error code: 1015", Retry_After="60"))
        self.assertEqual((status, got, headers), (429, "error code: 1015", {"Retry-After": "60"}))
        (status, got, _), _ = self.get(error(404, b'{"status":"NOT_FOUND"}'))
        self.assertEqual((status, got), (404, {"status": "NOT_FOUND"}))
        (status, got, _), _ = self.get(error(403, gzip.compress(b"x" * 5000), Content_Encoding="gzip"))
        self.assertEqual((status, got), (403, "x" * 2000))
        (status, got, _), _ = self.get(error(500, b"\x1f\x8b broken", Content_Encoding="gzip"))
        self.assertEqual((status, got), (500, ""))


class FundingSnapshotTests(PollCase):
    BN = [{"symbol": "BLURUSDT", "markPrice": "0.01060000", "indexPrice": "0.01063386", "estimatedSettlePrice": "0.01061896",
           "lastFundingRate": "-0.00158960", "interestRate": "0.00010000", "nextFundingTime": 1792123200000, "time": 1792122374000}]
    BY = {"retCode": 0, "retMsg": "OK", "result": {"category": "linear", "list": [
        {"symbol": "0GUSDT", "indexPrice": "0.2491", "markPrice": "0.2490", "fundingRate": "0.00005",
         "nextFundingTime": "1792123200000", "fundingIntervalHour": "4", "fundingCap": "0.005"}]},
        "retExtInfo": {}, "time": 1792122375620}
    OK = {"code": "0", "data": [{"fundingRate": "-0.0001137047074598", "fundingTime": "1792123200000", "instId": "CHIP-USDT-SWAP",
                                 "instType": "SWAP", "nextFundingTime": "1792137600000", "ts": "1792122364404"}], "msg": ""}

    def run_venue(self, venue, answers):
        """T is 10:00:00 UTC, a grid instant, and every settlement time in the answers is days away: a start
        snapshot at T, then one each 300 s on the grid (the settlement extras are tested in test_tape_recorder_rev)."""
        asked = []
        clocks = []
        t = self.T

        async def fake_get_json(url):
            asked.append(url)
            clocks[0][0] = t + 300_000 * (len(asked) - 1)
            answer = answers[len(asked) - 1]
            if isinstance(answer, Exception):
                raise answer
            return answer

        def poll(stop, clock):
            clocks.append(clock)
            return tr.poll_funding(stop, venue)

        with mock.patch.object(tr, "get_json", fake_get_json):
            waits = self.run_poll(poll, len(answers))
        self.assertWaits(waits, [300] * len(answers))
        rows = day_rows(self.root / "funding" / venue)
        for row in rows:  # the slot each row was taken for: null for the start one, then the grid instants
            self.assertEqual(row.pop("slot"), None if row["rt"] == t else row["rt"])
        return asked, rows

    def test_binance_premium_index(self):
        with self.assertLogs("tape", "WARNING"):
            asked, rows = self.run_venue("bn", [self.BN, None, {"code": -1003}, OSError("reset")])
        self.assertEqual(asked, ["https://fapi.binance.com/fapi/v1/premiumIndex"] * 4)
        self.assertEqual(rows, [{"rt": self.T, "rows": self.BN}])

    def test_bybit_linear_tickers(self):
        refused = {"retCode": 10006, "retMsg": "Too many visits!", "result": {}, "time": 1}
        refused_with_list = {"retCode": 10002, "retMsg": "x", "result": {"list": [{"symbol": "X"}]}, "time": 2}
        with self.assertLogs("tape", "WARNING"):
            asked, rows = self.run_venue("by", [self.BY, refused, refused_with_list, tr.http.client.IncompleteRead(b"")])
        self.assertEqual(asked, ["https://api.bybit.com/v5/market/tickers?category=linear"] * 4)
        self.assertEqual(rows, [{"rt": self.T, "t": 1792122375620, "rows": self.BY["result"]["list"]}])

    def test_okx_funding_rate_of_every_swap(self):
        refused = {"code": "50011", "data": [], "msg": "Too Many Requests"}
        with self.assertLogs("tape", "WARNING"):
            asked, rows = self.run_venue("ok", [refused, self.OK])
        self.assertEqual(asked, ["https://www.okx.com/api/v5/public/funding-rate?instId=ANY"] * 2)
        self.assertEqual(rows, [{"rt": self.T + 300_000, "rows": self.OK["data"]}])

    def test_the_three_venues_and_their_folders(self):
        self.assertEqual(sorted(tr.FUNDING_URLS), ["bn", "by", "ok"])


class BackgroundGzipTests(Case):
    """The new folders gzip a finished day in a worker thread with the same gzip_day steps."""

    OLD = lines_of([{"rt": i, "rows": [i] * 50} for i in range(2000)])

    def test_rollover_returns_before_the_gzip_and_the_gzip_keeps_the_bytes(self):
        folder = self.root / "kraken" / "tickers"
        folder.mkdir(parents=True)
        (folder / "2026-10-14.jsonl").write_bytes(self.OLD)
        release, started = threading.Event(), threading.Event()
        real = tr.gzip_day

        def slow_gzip(path):
            started.set()
            release.wait(10)
            return real(path)

        with mock.patch.object(tr, "gzip_day", slow_gzip):
            files = tr.BackgroundDayFiles(folder)
            files.write('{"rt":1}', ms("2026-10-15T00:00:01"))  # returns while the gzip waits
            self.assertTrue(started.wait(5))
            files.write('{"rt":2}', ms("2026-10-15T00:00:02"))
            self.assertTrue((folder / "2026-10-14.jsonl").exists())
            release.set()
            tr.join_gzip_workers(30)
        files.close()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["2026-10-14.jsonl.gz", "2026-10-15.jsonl"])
        self.assertEqual(gzip.decompress((folder / "2026-10-14.jsonl.gz").read_bytes()), self.OLD)
        self.assertEqual((folder / "2026-10-15.jsonl").read_bytes(), b'{"rt":1}\n{"rt":2}\n')

    def test_a_failed_gzip_in_the_worker_keeps_the_plain_file_and_is_logged(self):
        folder = self.root / "funding" / "by"
        folder.mkdir(parents=True)
        (folder / "2026-10-14.jsonl").write_bytes(self.OLD)

        def broken(path):
            path.with_name(path.name + ".gz.tmp").write_bytes(b"half")
            raise OSError("disk full")

        with mock.patch.object(tr, "gzip_day", broken), self.assertLogs("tape", "ERROR") as logs:
            files = tr.BackgroundDayFiles(folder)
            files.write('{"rt":1}', ms("2026-10-15T00:00:01"))
            tr.join_gzip_workers(30)
            files.close()
        self.assertIn("disk full", logs.output[0])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["2026-10-14.jsonl", "2026-10-15.jsonl"])

    def test_two_rollovers_in_a_row_gzip_one_file_at_a_time(self):
        folder = self.root / "kraken" / "status"
        folder.mkdir(parents=True)
        (folder / "2026-10-13.jsonl").write_bytes(self.OLD)
        active, peak, guard = [0], [0], threading.Lock()
        real = tr.gzip_day

        def counted(path):
            with guard:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.2)
            try:
                return real(path)
            finally:
                with guard:
                    active[0] -= 1

        with mock.patch.object(tr, "gzip_day", counted):
            files = tr.BackgroundDayFiles(folder)
            files.write('{"rt":1}', ms("2026-10-14T00:00:01"))  # a worker gzips 10-13
            files.write('{"rt":2}', ms("2026-10-15T00:00:01"))  # a second worker, for 10-14, waits for the first
            tr.join_gzip_workers(30)
        files.close()
        self.assertEqual(peak[0], 1)
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         ["2026-10-13.jsonl.gz", "2026-10-14.jsonl.gz", "2026-10-15.jsonl"])
        self.assertEqual(gzip.decompress((folder / "2026-10-13.jsonl.gz").read_bytes()), self.OLD)

    def test_binance_folders_keep_the_inline_day_files(self):
        self.assertIsNot(tr.BackgroundDayFiles.compress_old, tr.DayFiles.compress_old)
        defaults = tr.record_stream.__kwdefaults__
        self.assertEqual((defaults["base"], defaults["files_class"], defaults["options"], defaults["observe"],
                          defaults["stable_s"]), ("liquidations", tr.DayFiles, None, None, None))


class MainWiringTests(Case):
    """main(): every stream and poll started with its arguments, one KrakenRest and one KrakenTrades shared, the
    Binance streams with the defaults, and the gzip workers joined after the tasks end (while the lock is held)."""

    def test_main_starts_every_task_and_joins_the_gzip_workers_last(self):
        started, joined = [], []
        names = ("record_stream", "poll_statistics", "poll_books", "poll_depth", "watch_public_ip",
                 "poll_kraken_instruments", "poll_kraken_tickers", "poll_kraken_status", "poll_kraken_depth", "poll_funding")

        def fake(name):
            async def task(*args, **kwargs):
                started.append((name, args, kwargs))
            return task

        class Loop:
            def add_signal_handler(self, sig, callback):
                pass

        flock = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=lambda handle, operation: None)
        handles, previous_open = [], getattr(tr, "open", open)

        def kept_open(file, *args, **kwargs):  # the lock file main holds for its life, closed by the test
            handle = previous_open(file, *args, **kwargs)
            handles.append(handle)
            return handle

        with contextlib.ExitStack() as stack:
            stack.callback(lambda: [handle.close() for handle in handles])
            stack.enter_context(mock.patch.object(tr, "open", kept_open, create=True))
            for name in names:
                stack.enter_context(mock.patch.object(tr, name, fake(name)))
            stack.enter_context(mock.patch.object(tr, "fcntl", flock))
            stack.enter_context(mock.patch.object(tr, "setup_logging", lambda: None))
            stack.enter_context(mock.patch.object(tr.asyncio, "get_running_loop", Loop))
            stack.enter_context(mock.patch.object(tr, "join_gzip_workers", lambda: joined.append(len(started))))
            stack.enter_context(mock.patch.object(signal, "SIGHUP", getattr(signal, "SIGHUP", 1), create=True))
            logs = stack.enter_context(self.assertLogs("tape", "INFO"))
            asyncio.run(tr.main())
        self.assertTrue(any("recorder started" in entry for entry in logs.output))
        self.assertEqual(sorted(n for n, _, _ in started),
                         sorted(names + ("record_stream", "record_stream", "poll_funding", "poll_funding")))
        self.assertEqual(joined, [14])  # after all 14 tasks ended
        streams = [(args, kwargs) for n, args, kwargs in started if n == "record_stream"]
        self.assertEqual([args[0] for args, _ in streams], ["um", "cm", "trades"])
        (um, um_kw), (cm, cm_kw), (kr, kr_kw) = streams
        self.assertEqual((len(um), um_kw, um[1]()), (3, {}, tr.UM_LIQUIDATIONS))  # Binance: the defaults
        self.assertEqual((len(cm), cm_kw), (3, {}))
        self.assertIs(cm[1], tr.coinm_url)
        trades = kr[3].__self__
        self.assertEqual((kr[1](), kr[3].__func__), ("wss://futures.kraken.com/ws/v1", tr.KrakenTrades.subscribe))
        self.assertEqual(kr_kw.pop("observe"), trades.observe)
        self.assertEqual(kr_kw, {"base": "kraken", "options": {"ping_interval": 30.0},
                                 "files_class": tr.BackgroundDayFiles, "stable_s": 30.0, "ready": tr.kraken_ready})
        polls = {n: args for n, args, _ in started if n.startswith("poll_kraken_")}
        self.assertIs(polls["poll_kraken_instruments"][2], trades)
        self.assertEqual(len({id(args[1]) for args in polls.values()}), 1)  # one KrakenRest: one spacing, one pause
        self.assertIsInstance(polls["poll_kraken_tickers"][1], tr.KrakenRest)
        self.assertEqual([args[1] for n, args, _ in started if n == "poll_funding"], ["bn", "by", "ok"])
        self.assertEqual((self.root / ".lock").read_text(), f"{os.getpid()}\n")


if __name__ == "__main__":
    unittest.main()
