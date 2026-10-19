from __future__ import annotations

import ast
import asyncio
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


model = load(HERE.parent / "websockets_callback_model.py", "callback_model_for_observations")
API = model.load_package()
xv = load(HERE / "xv_tops.py", "observed_xv")
xv.log.disabled = True
BUNDLE = model.read_pinned(ROOT / ".cache/recorder/xv_replay_frames.json", model.FRAME_SHA)
TEXTS = model.captured_texts(BUNDLE)
SYMBOLS = [row["binance"] for row in xv.NAME_TABLE.values()]


def network_guard(event, args):
    if event in {"socket.connect", "socket.connect_ex", "socket.bind", "socket.getaddrinfo", "socket.sendto"}:
        raise AssertionError("no-network focused control refused " + event)


sys.addaudithook(network_guard)


class MemoryFiles:
    def __init__(self):
        self.rows = []
        self.synced = 0
        self.on_lag = None

    def write(self, line, at_ms):
        row = json.loads(line)
        self.rows.append(row)
        if "lag" in row and self.on_lag:
            self.on_lag()

    def sync(self, force=False):
        self.synced += 1


def make_connection(cls):
    protocol = API["ClientProtocol"](API["parse_uri"]("wss://example.test/"),
                                      state=API["OPEN"], max_size=xv.WS_OPTIONS["max_size"], extensions=None)
    conn = cls(protocol, ping_interval=20, ping_timeout=20, close_timeout=5)
    conn.response = API["Response"](101, "Switching Protocols", API["Headers"]())
    transport = model.FakeTransport()
    conn.connection_made(transport)
    return conn, transport


class PureObservations(unittest.TestCase):
    def test_fixed_histograms_two_windows_stable_references_and_overflow(self):
        clock = [0]
        obs = xv.BinanceObservations(lambda: clock[0])
        references = (obs.callback, obs.flusher, obs.callback.wall_hist, obs.callback.byte_hist, obs.receivedtops)
        for duration, size in [(100_000, 4096), (100_001, 4097), (20_000_000, 262144), (100_000_001, 1048576)]:
            obs.record("callback", 0, duration, False, size)
        obs.record("flusher", 0, 10, True)
        obs.top(SYMBOLS[0])
        obs.top("not-a-retained-name")
        clock[0] = 1_000_000_000
        row = obs.take()
        self.assertTrue(row["valid"])
        self.assertEqual(row["callback"]["calls"], 4)
        self.assertEqual(row["callback"]["bytes_hist_counts"], [1, 1, 0, 1, 1])
        self.assertEqual(row["callback"]["wall_ns_hist_counts"], [1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 1])
        self.assertEqual(row["callback"]["wall_ns_sum"], 120_200_002)
        self.assertEqual(row["callback"]["slowest"]["bytes"], 1048576)
        self.assertEqual(row["unexpected_top_symbol_calls"], 1)
        self.assertNotIn("not-a-retained-name", json.dumps(row))
        self.assertTrue(row["first_window_includes_initialization_prefix"])
        obs.record("callback", 1_000_000_000, 1_001_000_000, False, 7)
        obs.top(SYMBOLS[1])
        clock[0] = 2_000_000_000
        second = obs.take()
        self.assertEqual(second["window_start_mono_ns"], row["window_end_mono_ns"])
        self.assertEqual(second["callback"]["calls"], 1)
        self.assertEqual(second["receivedtops"][SYMBOLS[0]], 0)
        self.assertEqual(second["receivedtops"][SYMBOLS[1]], 1)
        self.assertFalse(second["first_window_includes_initialization_prefix"])
        self.assertTrue(all(a is b for a, b in zip(references,
            (obs.callback, obs.flusher, obs.callback.wall_hist, obs.callback.byte_hist, obs.receivedtops), strict=True)))
        for _ in range(100):
            obs.top(SYMBOLS[0])
            clock[0] += 1
            self.assertEqual(set(obs.take()["receivedtops"]), set(SYMBOLS))
        self.assertEqual(len(obs.callback.wall_hist), 11)
        self.assertEqual(len(obs.callback.byte_hist), 5)

    def test_clock_faults_and_backward_time_never_produce_valid_measurements(self):
        obs = xv.BinanceObservations(lambda: "bad")
        row = obs.take()
        self.assertFalse(row["valid"])
        self.assertGreater(row["diag_errors"], 0)
        obs = xv.BinanceObservations(lambda: 10)
        obs.record("callback", 20, 10, False, 4)
        self.assertFalse(obs.take()["valid"])

    def test_source_scope_keeps_old_sink_workers_payloads_constants_and_other_helpers(self):
        baseline = ast.parse((HERE / "baseline-xv_tops.py").read_bytes())
        candidate = ast.parse((HERE / "xv_tops.py").read_bytes())
        named = lambda tree: {n.name: ast.dump(n, include_attributes=False) for n in tree.body
                             if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
        old, new = named(baseline), named(candidate)
        allowed = {"run_venue", "flusher", "lag_reporter", "main", "selftest"}
        for key in old.keys() - allowed:
            self.assertEqual(old[key], new[key], key)
        assignments = lambda tree: {ast.unparse(n.targets[0]): ast.dump(n, include_attributes=False)
                                   for n in tree.body if isinstance(n, ast.Assign)}
        a, b = assignments(baseline), assignments(candidate)
        for key in a:
            self.assertEqual(a[key], b[key], key)

    def test_actual_feed_sink_outputs_equal_receivedtops_before_conflation(self):
        ordinary_files, observed_files = MemoryFiles(), MemoryFiles()
        ordinary = xv.Sink(ordinary_files)
        obs = xv.BinanceObservations(lambda: 0)
        observed = xv.ObservedBinanceSink(observed_files, obs)
        feeds = [xv.BinanceFeed(SYMBOLS), xv.BinanceFeed(SYMBOLS)]
        expected = Counter()
        for index, raw in enumerate(TEXTS):
            message = xv.decode(raw)
            at = 1_792_200_000_000_000_000 + index * 1_000_000
            for feed, sink in zip(feeds, (ordinary, observed), strict=True):
                self.assertEqual(feed.handle(message, at, sink), [])
            expected[message["data"]["s"]] += 1
        for sink in (ordinary, observed):
            sink.flush(1_792_200_020_000_000_000)
        self.assertEqual(ordinary_files.rows, observed_files.rows)
        self.assertEqual(observed.pending, ordinary.pending)
        row = obs.take()
        self.assertEqual(row["receivedtops"], dict(expected))
        self.assertEqual(len(expected), 13)
        self.assertGreater(sum(expected.values()), len(observed_files.rows))
        # Missing exchange timestamps, same-state suppression and reserve-paused
        # offers all remain semantic received top calls, before _offer decides.
        symbol = SYMBOLS[0]
        observed.top("binance", symbol, ("1", "2", "1", "1"), None, 1_792_200_030_000_000_000)
        observed.top("binance", symbol, ("1", "2", "1", "1"), None, 1_792_200_030_000_000_001)
        observed.guard = type("Guard", (), {"paused_from": 1, "allow": lambda self: False})()
        observed.top("binance", symbol, ("2", "3", "1", "1"), None, 1_792_200_030_000_000_002)
        self.assertEqual(obs.take()["receivedtops"][symbol], 3)


class ActualConnectionControls(unittest.IsolatedAsyncioTestCase):
    async def test_run_venue_factory_keyword_only_for_observed_binance(self):
        for venue, enabled in [("binance", True), ("binance", False), ("bybit", False), ("okx", False), ("kraken", False)]:
            stop = asyncio.Event()
            files = MemoryFiles()
            sink = xv.ObservedBinanceSink(files, xv.BinanceObservations()) if enabled else xv.Sink(files)
            captured = []

            class Check:
                async def accepted(self, name, stop):
                    return [row[name] for row in xv.NAME_TABLE.values()]

            class Wire:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return False

                async def send(self, text):
                    pass

                async def recv(self):
                    stop.set()
                    raise xv.websockets.WebSocketException("bounded offline close")

            def connect(url, **kwargs):
                captured.append(kwargs)
                return Wire()

            with patch.object(xv.websockets, "connect", connect):
                await xv.run_venue(venue, Check(), sink, stop, 0)
            self.assertEqual(len(captured), 1)
            actual = captured[0]
            self.assertEqual("create_connection" in actual, enabled)
            if enabled:
                cls = actual.pop("create_connection")
                self.assertTrue(issubclass(cls, API["ClientConnection"]))
            self.assertEqual(actual, xv.WS_OPTIONS)

    async def test_sink_observer_fault_does_not_skip_or_replace_original_offer_exception(self):
        obs = xv.BinanceObservations()
        sink = xv.ObservedBinanceSink(MemoryFiles(), obs)
        obs.top = lambda symbol: (_ for _ in ()).throw(RuntimeError("observation"))
        original_error = ValueError("unchanged Sink.top")
        with patch.object(xv.Sink, "top", side_effect=original_error) as delegate:
            with self.assertRaises(ValueError) as caught:
                sink.top("binance", SYMBOLS[0], ("1", "2", "1", "1"), None, 1)
        self.assertIs(caught.exception, original_error)
        delegate.assert_called_once()
        self.assertFalse(obs.take()["valid"])

    async def test_real_17_factory_options_and_three_connections_two_windows_payload_equivalence(self):
        from websockets.asyncio.client import connect
        clock = [0]
        obs = xv.BinanceObservations(lambda: clock[0])
        cls = xv.observed_binance_connection(obs)
        factory = connect("wss://example.test/", create_connection=cls, **xv.WS_OPTIONS)
        constructed = factory.factory(factory.ws_uri)
        self.assertIsInstance(constructed, cls)
        self.assertEqual((constructed.ping_interval, constructed.ping_timeout, constructed.close_timeout), (20, 20, 5))
        self.assertEqual(constructed.protocol.max_message_size, 2**22)
        self.assertEqual(constructed.protocol.available_extensions, None)
        self.assertEqual(constructed.max_queue_high, 16)
        for window in range(2):
            totals = 0
            for _ in range(window + 1):
                base, base_transport = make_connection(API["ClientConnection"])
                actual, transport = make_connection(cls)
                original_data = b"".join(API["Frame"](API["TEXT"], t.encode()).serialize(mask=False) for t in TEXTS[:256])
                count = []
                original = API["ClientConnection"].data_received

                def spy(self, data):
                    if self is actual:
                        self_outer.assertIs(data, original_data)
                        count.append(data)
                    return original(self, data)

                self_outer = self
                base.data_received(original_data)
                with patch.object(API["ClientConnection"], "data_received", spy):
                    actual.data_received(original_data)
                self.assertEqual(len(count), 1)
                self.assertEqual((transport.pauses, len(actual.recv_messages.frames)),
                                 (base_transport.pauses, len(base.recv_messages.frames)))
                for expected in TEXTS[:256]:
                    self.assertEqual(await base.recv(), expected)
                    self.assertEqual(await actual.recv(), expected)
                self.assertEqual(transport.writes, base_transport.writes)
                totals += len(original_data)
            clock[0] += 10_000_000_000
            row = obs.take()
            self.assertTrue(row["valid"])
            self.assertEqual(row["callback"]["calls"], window + 1)
            self.assertEqual(row["callback"]["bytes_sum"], totals)

    async def test_delegate_once_same_bytes_return_and_exception_identity_despite_clock_or_record_fault(self):
        for error in [None, ValueError("delegate"), asyncio.CancelledError("delegate")]:
            for fault in ["initial-clock", "final-clock", "record"]:
                counter = [0]

                def clock():
                    counter[0] += 1
                    if counter[0] == (2 if fault == "initial-clock" else 3 if fault == "final-clock" else -1):
                        raise RuntimeError("observer clock fault")
                    return counter[0]

                obs = xv.BinanceObservations(clock)
                if fault == "record":
                    obs.record = lambda *a: (_ for _ in ()).throw(RuntimeError("observer record fault"))
                cls = xv.observed_binance_connection(obs)
                conn, _ = make_connection(cls)
                original_data = b"original object"
                called = []
                sentinel = object()

                def delegate(self, data):
                    called.append(data)
                    if error is not None:
                        raise error
                    return sentinel

                with patch.object(API["ClientConnection"], "data_received", delegate):
                    if error is None:
                        self.assertIs(conn.data_received(original_data), sentinel)
                    else:
                        with self.assertRaises(type(error)) as caught:
                            conn.data_received(original_data)
                        self.assertIs(caught.exception, error)
                self.assertEqual(len(called), 1)
                self.assertIs(called[0], original_data)
                row = obs.take()
                self.assertFalse(row["valid"])
                self.assertGreater(row["diag_errors"], 0)

    async def test_flusher_existing_calls_errors_cancellation_and_clock_faults_preserved(self):
        obs = xv.BinanceObservations(lambda: 0)
        stop = asyncio.Event()

        class FlushSink:
            observations = obs
            calls = []

            def flush(self, at):
                self.calls.append(at)
                if len(self.calls) == 1:
                    raise OSError("same old error path")
                stop.set()

        sink = FlushSink()
        with patch.object(xv, "now_ns", return_value=123) as clock, patch.object(xv, "FLUSH_EVERY_S", .001):
            await xv.flusher(sink, stop)
        self.assertEqual(sink.calls, [123, 123])
        self.assertEqual(clock.call_count, 2)
        row = obs.take()
        self.assertEqual((row["flusher"]["calls"], row["flusher"]["errors"]), (2, 1))
        cancel = asyncio.CancelledError("same cancellation")
        obs.clock_ns = lambda: (_ for _ in ()).throw(RuntimeError("observer clock"))
        sink.flush = lambda at: (_ for _ in ()).throw(cancel)
        with self.assertRaises(asyncio.CancelledError) as caught:
            await xv.flusher(sink, asyncio.Event())
        self.assertIs(caught.exception, cancel)
        self.assertFalse(obs.take()["valid"])

    async def test_lag_keeps_existing_shape_and_fields_additive_only_for_observed_sink(self):
        async def one(observed):
            stop = asyncio.Event()
            files = MemoryFiles()
            files.on_lag = stop.set
            sink = xv.ObservedBinanceSink(files, xv.BinanceObservations(lambda: 0)) if observed else xv.Sink(files)
            sink.top("binance", SYMBOLS[0], ("1", "2", "1", "1"), 1, 1_000_000)
            ticks = [0]

            def clock():
                ticks[0] += 1
                return ticks[0] * .001

            with patch.object(xv, "now_ns", return_value=123), patch.object(xv, "cpu_seconds", return_value=1.0):
                await xv.lag_reporter(sink, "binance", stop, every_s=.002, tick_s=.001, clock=clock)
            return [row for row in files.rows if "lag" in row][0]

        baseline, observed = await one(False), await one(True)
        diagnostic = observed.pop("diag_v1")
        self.assertEqual(observed, baseline)
        self.assertTrue(diagnostic["valid"])
        self.assertEqual(diagnostic["receivedtops"][SYMBOLS[0]], 1)
        self.assertEqual(set(baseline), {"lag", "loop_p99_ms", "loop_max_ms", "frames", "cpu_s", "symbols", "rt_ns"})
        diagnostic["receivedtops"] = {s: 2**63 - 1 for s in SYMBOLS}
        self.assertLess(len(json.dumps(diagnostic)), 4096)


if __name__ == "__main__":
    unittest.main()
