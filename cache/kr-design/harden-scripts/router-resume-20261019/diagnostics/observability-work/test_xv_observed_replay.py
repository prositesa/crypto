"""Functional SHADOW controls, not a120s or machine latency acceptance run."""
from __future__ import annotations

import ast
import asyncio
import copy
import importlib.util
import inspect
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("whole_path_control", HERE / "xv_observed_replay.py")
h = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = h
spec.loader.exec_module(h)
FRAMES = h.ROOT / ".cache/recorder/xv_replay_frames.json"
base, _, original_bundle, api = h.load_inputs("baseline", HERE / "baseline-xv_tops.py", FRAMES)
sys.addaudithook(base.deny_network)


def fixture_bundle():
    """Only controls:13 unchanged genuine first-per-symbol payloads, source order retained.

    This deliberately non-contiguous subset is NOT the CLI's pinned full clip and
    cannot be used to make a capacity claim. No price/timestamp/payload is edited.
    """
    bundle = copy.deepcopy(original_bundle)
    seen, selected = set(), []
    for row in bundle["venues"]["binance"]["frames"]:
        symbol = base.expected_symbol("binance", json.loads(row["raw"]))
        if symbol is not None and symbol not in seen:
            seen.add(symbol)
            selected.append(row)
    assert len(seen) == 13
    bundle["venues"]["binance"]["frames"] = selected
    return bundle


BUNDLE = fixture_bundle()


def source(arm):
    name = "xv_tops.py" if arm == "observed" else "baseline-xv_tops.py"
    return h.load_pinned(HERE / name, h.SOURCE_SHAS[arm], "test_pipeline_" + arm)


def run(arm="observed", *, bundle=BUNDLE, xv=None, observations=None, guard_root=None):
    xv = source(arm) if xv is None else xv
    return asyncio.run(h.replay(base, xv, bundle, arm, .12,
                               observations=observations,
                               guard_root=h.ROOT if guard_root is None else guard_root))


class WholePathControls(unittest.TestCase):
    def test_pins_and_reused_feed_decode_and_sampler_are_unchanged(self):
        xv = source("observed")
        context = h.ReplayContext(base, xv, BUNDLE, "observed", .12)
        adapted = h.adapted_replay(base, context)
        def nested(tree, name):
            for value in ast.walk(tree):
                if isinstance(value, (ast.ClassDef, ast.FunctionDef)) and value.name == name:
                    return value
            raise AssertionError(name)
        for name in ("decode", "AuditedFeed"):
            left = nested(ast.parse(inspect.getsource(base.replay)), name)
            right = nested(adapted.adapted_ast, name)
            self.assertEqual(ast.dump(left, include_attributes=False), ast.dump(right, include_attributes=False))
        self.assertIs(adapted.__globals__["full_interval_lag"], base.full_interval_lag)
        self.assertIs(adapted.__globals__["ReplaySocket"], base.ReplaySocket)
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "altered.py"
            bad.write_bytes((HERE / "xv_tops.py").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                h.load_pinned(bad, h.SOURCE_SHAS["observed"], "altered")

    def test_actual_sink_dayfile_both_arms_semantics_counts_factory_and_cleanup(self):
        results = [run(arm) for arm in ("baseline", "observed")]
        for result in results:
            self.assertEqual(result["frames_processed"], 360)
            self.assertEqual(result["decoded_frames"], 360)
            self.assertEqual(result["semantic_errors"], 0)
            self.assertEqual(result["handler_errors"], 0)
            self.assertEqual(result["decode_errors"], 0)
            self.assertEqual(len(result["recorded_symbols"]), 13)
            self.assertEqual(result["audited_top_calls"], result["expected_top_calls"])
            self.assertEqual(result["audited_top_calls"], result["terminal_top_calls"])
            self.assertEqual(result["task_errors"], [])
            self.assertEqual(result["connections"], 1)
            self.assertTrue(result["lag_terminal_sample_after_delivery"])
            self.assertFalse(result["transport_observer_exercised"])
            self.assertTrue(result["storage_facts"]["reserve_guard_target"]["statvfs_ok"])
            self.assertFalse(result["reserve_guard_state"]["paused"])
            self.assertFalse(Path(result["storage_facts"]["temporary_output"]["path"]).exists())
            self.assertGreaterEqual(result["cpu_s"], result["accepted_inner_cpu_s"])
            self.assertIn("temporary-directory cleanup", result["cpu_measurement_scope"])
        self.assertEqual(results[0]["semantic_top_sha256"], results[1]["semantic_top_sha256"])
        self.assertIsNone(results[0]["receivedtops_totals"])
        self.assertEqual(results[1]["receivedtops_totals"], results[1]["expected_top_calls"])
        self.assertFalse(results[0]["connection_option_checks"][0]["observed_factory"])
        self.assertTrue(results[1]["connection_option_checks"][0]["observed_factory"])

    def test_two_production_reports_plus_terminal_counts_and_negative_omission(self):
        xv = source("observed")
        original = xv.lag_reporter
        async def fast_reports(sink, venue, stop, **kwargs):
            # Functional window-reset control only; CLI never changes production cadence.
            await original(sink, venue, stop, every_s=.02, tick_s=.005)
        xv.lag_reporter = fast_reports
        result = run(xv=xv)
        self.assertGreaterEqual(len(result["observation_windows"]), 2)
        self.assertGreater(sum(result["terminal_partial_window"]["receivedtops"].values()), 0)
        self.assertEqual(result["receivedtops_totals"], result["audited_top_calls"])
        context = h.ReplayContext(base, xv, BUNDLE, "observed", .12)
        self.assertFalse(any("observer" in p or "receivedtops" in p for p in context.assess(result)))
        missing = copy.deepcopy(result)
        missing["receivedtops_totals"][next(iter(missing["receivedtops_totals"]))] -= 1
        self.assertIn("persisted plus terminal receivedtops do not equal independent top counts", context.assess(missing))
        missing = copy.deepcopy(result)
        missing["observation_windows"].pop(0)
        self.assertIn("a production lag row lacks observer diagnostics", context.assess(missing))
        missing = copy.deepcopy(result)
        window = missing["terminal_partial_window"]["receivedtops"]
        window[next(s for s, count in window.items() if count)] -= 1
        self.assertIn("persisted plus terminal receivedtops do not equal independent top counts", context.assess(missing))

    def test_corrupt_received_frame_is_rejected_by_actual_decode_path(self):
        original = base.ReplaySocket
        class CorruptWire(original):
            async def recv(self):
                raw = await super().recv()
                return "{" if self.count == 1 else raw
        with patch.object(base, "ReplaySocket", CorruptWire):
            result = run()
        self.assertEqual(result["frames_processed"], 360)
        self.assertEqual(result["decode_errors"], 1)
        self.assertFalse(result["pipeline_pass"])
        self.assertIn("a captured frame was dropped or rejected", result["problems"])

    def test_skipped_semantic_top_is_rejected_by_actual_feed_audit_and_readback(self):
        xv = source("observed")
        real = xv.FEEDS["binance"]
        omitted = next(iter(xv.NAME_TABLE.values()))["binance"]
        class MissingSymbol(real):
            def handle(self, message, rt_ns, sink):
                if message.get("data", {}).get("s") == omitted:
                    return []
                return super().handle(message, rt_ns, sink)
        xv.FEEDS["binance"] = MissingSymbol
        result = run(xv=xv)
        self.assertGreater(result["semantic_errors"], 0)
        self.assertIn(omitted, result["missing_symbols"])
        self.assertNotIn(omitted, result["recorded_symbols"])
        self.assertFalse(result["pipeline_pass"])

    def test_actual_disconnect_reconnect_refuses_second_connection(self):
        original = base.ReplaySocket
        class ReconnectWire(original):
            async def recv(self):
                if self.count == 2:
                    raise OSError("injected connection loss")
                return await super().recv()
            async def __aenter__(self):
                if self.connections:
                    self.completed_at = time.perf_counter()
                    self.finished.set()
                return await super().__aenter__()
        with patch.object(base, "ReplaySocket", ReconnectWire):
            result = run()
        self.assertEqual(result["connections"], 2)
        self.assertFalse(result["pipeline_pass"])
        self.assertIn("replay unexpectedly reconnected", result["problems"])
        self.assertTrue(any("RuntimeError" in item for item in result["task_errors"]))
        self.assertTrue(result["unexpected_gap_rows"])

    def test_observer_clock_fault_does_not_lose_frames_but_refuses_metrics(self):
        xv = source("observed")
        def broken_clock():
            raise ValueError("injected diagnostic clock failure")
        obs = xv.BinanceObservations(broken_clock)
        result = run(xv=xv, observations=obs)
        self.assertEqual(result["frames_processed"], 360)
        self.assertEqual(result["audited_top_calls"], result["expected_top_calls"])
        self.assertFalse(result["terminal_partial_window"]["valid"])
        self.assertFalse(result["pipeline_pass"])
        self.assertIn("observer fault or unknown symbol in a persisted/terminal window", result["problems"])

    def test_caught_production_flush_error_remains_visible_and_fails(self):
        xv = source("observed")
        original = xv.Sink.flush
        failed = [False]
        def fail_once(self, *args, **kwargs):
            if not failed[0]:
                failed[0] = True
                raise OSError("injected flusher failure")
            return original(self, *args, **kwargs)
        with patch.object(xv.Sink, "flush", fail_once):
            result = run(xv=xv)
        self.assertEqual(result["frames_processed"], 360)
        self.assertIn("a production flusher call raised an exception", result["problems"])
        self.assertFalse(result["pipeline_pass"])

    def test_unknown_guard_filesystem_cannot_be_accepted_as_unpaused(self):
        result = run(guard_root=Path("/not-an-existing-observed-recording-filesystem"))
        self.assertFalse(result["storage_facts"]["reserve_guard_target"]["statvfs_ok"])
        self.assertIn("real reserve guard was paused or filesystem observation is unknown", result["problems"])

    def test_options_clock_tail_readback_and_original_threshold_negative_controls(self):
        xv = source("observed")
        context = h.ReplayContext(base, xv, BUNDLE, "observed", .12)
        with self.assertRaisesRegex(ValueError, "URL/options"):
            context.connector(object())(context.expected_url, **dict(xv.WS_OPTIONS, compression="deflate",
                create_connection=xv.observed_binance_connection(context.observations)))
        result = run()
        for key, value, reason in [
            ("lag_terminal_sample_after_delivery", False, "independent terminal lag tail was omitted"),
            ("recorded_symbols", [], "actual DayFile readback did not publish exactly all13 expected symbols"),
            ("cpu_cores", .700001, "CPU exceeds 0.7 core"),
            ("loop_p99_ms", 20.000001, "loop p99 exceeds 20 ms or no lag windows were measured"),
            ("elapsed_s", .170001, "target receive rate was not sustained"),
        ]:
            with self.subTest(key=key):
                bad = copy.deepcopy(result)
                bad[key] = value
                self.assertIn(reason, context.assess(bad))
        boundary = dict(result, duration_s=120, elapsed_s=120.05, cpu_cores=.7,
                        loop_p99_ms=20, lag_rows=[{"loop_p99_ms":20}])
        self.assertNotIn("target receive rate was not sustained", base.assess(boundary))
        self.assertNotIn("CPU exceeds 0.7 core", base.assess(boundary))
        self.assertNotIn("loop p99 exceeds 20 ms or no lag windows were measured", base.assess(boundary))


if __name__ == "__main__":
    unittest.main()
