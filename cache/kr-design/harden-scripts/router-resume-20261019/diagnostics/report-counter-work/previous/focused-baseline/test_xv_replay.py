"""Offline focused tests for the separate capture replay tool; no live locks or source changes."""
import asyncio
import contextlib
import io
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
WORK = HERE.parent if HERE.name == "tests" else HERE
REPO = HERE.parents[2] if HERE.name == "tests" else HERE.parents[4]
# The harness replaces receive transport itself. Existing offline websockets stub is sufficient
# for these pipeline/behavior checks, not evidence of real websocket performance.
sys.path.insert(0, str(REPO / ".cache/recorder/tests/stub"))
import websockets
websockets.__version__ = "17.2"  # existing test stub deliberately has no package version
if os.name == "nt":
    tempfile.tempdir = str(HERE)
spec = importlib.util.spec_from_file_location("replay_tested", WORK / "xv_replay.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
PRODUCTION = REPO / ".cache/recorder/xv_tops.py"


class ReplayChecks(unittest.TestCase):
    def test_bundle_identity_and_each_frame_hash(self):
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        self.assertEqual({v: len(d["frames"]) for v, d in bundle["venues"].items()},
                         {"binance": 13781, "bybit": 1144, "okx": 1515, "kraken": 15528})
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "tampered.json"
            path.write_bytes((WORK / "xv_replay_frames.json").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                replay.load_bundle(path)

    def test_original_capture_provenance_and_raw_frames(self):
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        for venue, entry in bundle["venues"].items():
            source = REPO / entry["source"]["path"]
            self.assertEqual(replay.digest(source.read_bytes()), entry["source"]["sha256"])
            rows = {row["source_index"]: row for row in (json.loads(line) for line in source.read_text().splitlines())}
            for frame in entry["frames"]:
                original = rows[frame["source_index"]]
                self.assertEqual(frame["raw"], original["raw"])
                self.assertEqual(frame["rt_ns"], original["rt_ns"])
                self.assertEqual(frame["mono_ns"], original["mono_ns"])

    def test_four_production_pipelines_all_frames_nonzero_top_and_cleanup(self):
        xv = replay.load_production(PRODUCTION)
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        old_root, connect = xv.ROOT, xv.websockets.connect
        with mock.patch.object(xv, "take_lock", side_effect=AssertionError("live lock")), \
             mock.patch.object(xv.urllib.request, "urlopen", side_effect=AssertionError("network")):
            for venue in replay.RATES:
                result = asyncio.run(replay.replay(xv, bundle, venue, 0.12))
                self.assertEqual(result["frames_processed"], result["frames_required"], result)
                self.assertGreater(result["top_rows"], 0, result)
                self.assertEqual(result["task_errors"], [], result)
                self.assertEqual(result["resubscribe_messages"], 0, result)
                self.assertGreater(result["loop_windows"], 0, result)
                self.assertTrue(result["lag_terminal_sample_after_delivery"], result)
                self.assertFalse(result["full_duration_arm64"])
                self.assertIn("INCOMPLETE", result["rc_kr4_acceptance"])
                self.assertEqual(xv.ROOT, old_root)
                self.assertIs(xv.websockets.connect, connect)

    def test_corrupted_production_frames_and_sequence_gap_do_not_pass(self):
        xv = replay.load_production(PRODUCTION)
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        broken = json.loads(json.dumps(bundle))
        # Actual production decode receives malformed data, rather than an artificial assess(dict).
        broken["venues"]["binance"]["frames"][0]["raw"] = "not JSON"
        result = asyncio.run(replay.replay(xv, broken, "binance", 0.12))
        self.assertFalse(result["pipeline_pass"])
        self.assertGreater(result["decode_errors"], 0)
        broken = json.loads(json.dumps(bundle))
        frames = broken["venues"]["kraken"]["frames"]
        for frame in frames:
            message = json.loads(frame["raw"])
            if message.get("feed") == "book" and "seq" in message:
                message["seq"] += 2
                frame["raw"] = json.dumps(message)
                break
        result = asyncio.run(replay.replay(xv, broken, "kraken", 0.12))
        self.assertFalse(result["pipeline_pass"])
        self.assertTrue(result["semantic_errors"] or result["resubscribe_messages"] or result["unexpected_gap_rows"])

    def test_real_thresholds_fail_closed(self):
        result = {"frames_processed": 299, "frames_required": 300, "elapsed_s": 130, "duration_s": 120,
                  "cpu_cores": 0.71, "loop_windows": 12, "loop_p99_ms": 20.1, "top_rows": 0,
                  "task_errors": ["failed"], "resubscribe_messages": 1}
        result["lag_rows"] = [{"loop_p99_ms": 20.1}]
        self.assertEqual(len(replay.assess(result)), 7)
        result.update(frames_processed=300, elapsed_s=120, cpu_cores=0.7, loop_p99_ms=20,
                      top_rows=1, task_errors=[], resubscribe_messages=0)
        self.assertEqual(replay.assess(result), [])
        result["elapsed_s"] = 120.051
        self.assertIn("target receive rate was not sustained", replay.assess(result))
        result["elapsed_s"] = 120
        result.update(loop_windows=0, loop_p99_ms=None)
        self.assertTrue(replay.assess(result))

    def test_okx_captured_subscription_acks_are_controls_and_data_is_processed(self):
        xv = replay.load_production(PRODUCTION)
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        messages = [json.loads(frame["raw"]) for frame in bundle["venues"]["okx"]["frames"]]
        acks = [message for message in messages if message.get("event") == "subscribe"]
        self.assertEqual(len(acks), 13)
        for ack in acks:
            self.assertNotIn("data", ack)
            self.assertIsNone(replay.expected_symbol("okx", ack))
        data = next(message for message in messages if message.get("data"))
        self.assertEqual(replay.expected_symbol("okx", data), data["arg"]["instId"])
        result = asyncio.run(replay.replay(xv, bundle, "okx", 0.12))
        self.assertEqual(result["semantic_errors"], 0, result)
        self.assertEqual(result["decode_errors"], 0, result)
        self.assertEqual(result["handled_frames"], result["frames_required"], result)
        self.assertGreater(result["top_rows"], 0, result)
        self.assertTrue(result["pipeline_pass"], result)

    def test_okx_dropped_real_data_still_fails_after_other_top_rows_are_written(self):
        xv = replay.load_production(PRODUCTION)
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        original = xv.OkxFeed.handle
        data_seen = dropped = 0

        def drop_after_first(feed, message, rt_ns, sink):
            nonlocal data_seen, dropped
            if message.get("data"):
                data_seen += 1
                if data_seen > 1:
                    dropped += 1
                    return []
            return original(feed, message, rt_ns, sink)

        with mock.patch.object(xv.OkxFeed, "handle", drop_after_first):
            result = asyncio.run(replay.replay(xv, bundle, "okx", 0.12))
        self.assertGreater(dropped, 0)
        self.assertGreater(result["top_rows"], 0, result)
        self.assertEqual(result["semantic_errors"], dropped, result)
        self.assertFalse(result["pipeline_pass"], result)

    def test_okx_missing_or_empty_data_is_not_exempted_as_a_control(self):
        xv = replay.load_production(PRODUCTION)
        bundle = replay.load_bundle(WORK / "xv_replay_frames.json")
        for missing in (True, False):
            with self.subTest(missing=missing):
                broken = json.loads(json.dumps(bundle))
                for frame in broken["venues"]["okx"]["frames"]:
                    message = json.loads(frame["raw"])
                    if message.get("data"):
                        if missing:
                            del message["data"]
                        else:
                            message["data"] = []
                        frame["raw"] = json.dumps(message)
                        self.assertEqual(replay.expected_symbol("okx", message), message["arg"]["instId"])
                        break
                result = asyncio.run(replay.replay(xv, broken, "okx", 0.12))
                self.assertGreater(result["top_rows"], 0, result)
                self.assertEqual(result["semantic_errors"], 1, result)
                self.assertFalse(result["pipeline_pass"], result)

    def test_network_guard_and_changed_source_refused(self):
        with self.assertRaisesRegex(RuntimeError, "network"):
            replay.deny_network("socket.connect", ())
        replay.deny_network("open", ())
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "xv_tops.py"
            path.write_text("print('changed')")
            with self.assertRaisesRegex(ValueError, "reviewed production"):
                replay.load_production(path)

    def test_selftest_command_runs_under_network_audit_hook(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = replay.main(["--selftest", "--production", str(PRODUCTION),
                                  "--frames", str(WORK / "xv_replay_frames.json")])
        self.assertEqual(result, 0)
        self.assertIn("SELFTEST: PASS", output.getvalue())


if __name__ == "__main__":
    unittest.main()
