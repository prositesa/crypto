"""Separate split harness controls; native120s performance is never inferred from unit fixtures."""
import asyncio
import copy
import hashlib
import importlib.util
import json
import pathlib
import struct
import time
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("split_replay_tested", HERE / "xv_split_replay.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
ROOT = HERE.parents[4]
PRODUCTION = ROOT / ".cache/recorder/xv_tops.py"
FRAMES = HERE.parent / "harness-work/xv_replay_frames.json"


class Channel:
    def __init__(self, seconds):
        self.seconds = seconds
        self.ready = []

    def send(self, value):
        self.ready.append(value)

    def recv(self):
        epoch = time.perf_counter_ns() + 20_000_000
        return {"epoch_ns": epoch, "deadline_ns": epoch + round(self.seconds * 1_000_000_000)}


class SplitChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = h.load_bundle(FRAMES)
        symbols = {row["kraken"] for row in cls.bundle["capture"]["name_table"].values()}
        cls.groups = {h.MAJORS: ("PF_XBTUSD", "PF_ETHUSD"),
                      h.OTHER: tuple(sorted(symbols - {"PF_XBTUSD", "PF_ETHUSD"}))}

    def test_full720000_indices_are_exact_disjoint_original_routes(self):
        route = h.plan(self.bundle, self.groups, 120)
        sets = {w: set(v) for w, v in route["indices"].items()}
        self.assertEqual(route["target"], 720000)
        self.assertFalse(sets[h.MAJORS] & sets[h.OTHER])
        self.assertEqual(sets[h.MAJORS] | sets[h.OTHER], set(range(720000)))
        raw = self.bundle["venues"]["kraken"]["frames"]
        for worker, indices in route["indices"].items():
            self.assertEqual(route["index_sha256"][worker], hashlib.sha256(b"".join(struct.pack(">Q", i) for i in indices)).hexdigest())
            self.assertTrue(all(h.owner(json.loads(raw[i]["raw"]), self.groups) == worker
                                for i in range(len(raw)) if route["routes"][i] == worker))
        self.assertEqual(len(raw), 15528)  # controls and original13 snapshots are never discarded

    def test_control_and_fx_routing_has_one_owner_and_unknowns_fail_closed(self):
        self.assertEqual(h.owner({"feed": "ticker", "product_id": h.INDEX}, self.groups), h.MAJORS)
        self.assertEqual(h.owner({"event": "info", "version": 1}, self.groups), h.MAJORS)
        self.assertEqual(h.owner({"feed": "heartbeat"}, self.groups), h.MAJORS)
        for worker, symbols in self.groups.items():
            for symbol in symbols:
                self.assertEqual(h.owner({"event": "subscribed", "feed": "book", "product_ids": [symbol]}, self.groups), worker)
        for message in ({"feed": "challenge"}, {"feed": "book", "product_id": "OTHER"},
                        {"event": "subscribed", "feed": "book", "product_ids": ["PF_ETHUSD", "PF_SOLUSD"]}):
            with self.assertRaises(ValueError):
                h.owner(message, self.groups)

    def test_network_audit_refuses_production_connect_bind_dns(self):
        for event in ("socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"):
            with self.assertRaisesRegex(RuntimeError, "network"):
                h.deny_network(event, ())
        h.deny_network("open", ())

    def test_literal13_prevents_self_confirming_capture_and_production_omission(self):
        h.require_products(h.EXPECTED_PRODUCTS)
        self.assertEqual(len(h.EXPECTED_PRODUCTS), 13)
        self.assertEqual(h.INDEX, "PF_USDTUSD")
        for missing in h.EXPECTED_PRODUCTS:
            with self.assertRaisesRegex(ValueError, "literal"):
                h.require_products(h.EXPECTED_PRODUCTS - {missing})

    def test_early_child_error_preserves_cause_and_no_unbound_epoch(self):
        ctx = mock.Mock()
        def pipe(**kwargs):
            receiver, sender = mock.Mock(), mock.Mock()
            receiver.poll.return_value = True
            receiver.recv.return_value = {"kind": "error", "text": "controlled pre-ready failure"}
            return receiver, sender
        def process(**kwargs):
            proc = mock.Mock()
            proc.is_alive.return_value = False
            proc.exitcode = 0
            return proc
        ctx.Pipe.side_effect = pipe
        ctx.Process.side_effect = process
        with mock.patch.object(h, "load_production", return_value=SimpleNamespace(KRAKEN_WORKERS=self.groups)), \
             mock.patch.object(h.multiprocessing, "get_context", return_value=ctx):
            result = h.run_group(PRODUCTION, FRAMES, .12)
        self.assertFalse(result["pipeline_pass"])
        self.assertIsNone(result["epoch_ns"])
        self.assertIn("controlled pre-ready failure", str(result["errors"]))

    def good_record(self, worker, route):
        return {"worker": worker, "seconds": 120, "frames_required": len(route["indices"][worker]),
                **dict.fromkeys(("received", "decoded", "handled", "production_count"), len(route["indices"][worker])),
                "index_sha256": route["index_sha256"][worker], "expected_index_sha256": route["index_sha256"][worker],
                "epoch_ns": 1000000000, "deadline_ns": 121000000000, "started_ns": 1000000000, "completed_ns": 121000000000,
                "connections": 1, "outgoing_mismatch": False, "decode_errors": 0, "handler_errors": 0, "semantic_errors": 0,
                "task_errors": [], "unexpected_gaps": [], "missing_symbols": [], "foreign_symbols": [], "foreign_worker_rows": 0,
                "recorded_symbols": list(self.groups[worker]), "top_rows": 1, "cpu_cores": .7,
                "lag_windows": [{"p99_ms": 20}], "loop_p99_ms": 20,
                "terminal_sample_after_interval_and_delivery": True, "lag_rows": [{"loop_p99_ms": 20}] * 11,
                "full_duration_arm64": True, "index_rows": 1 if worker == h.MAJORS else 0,
                "problems": [], "pipeline_pass": True}

    def test_selftest_selects_real10s60000_aggregate_with_explicit_scope(self):
        with mock.patch.object(h, "run_group", return_value={"pipeline_pass": True}) as group, \
             mock.patch.object(h.sys, "addaudithook"), mock.patch("builtins.print") as output:
            code = h.main(["--selftest", "--seconds", ".12", "--production", str(PRODUCTION), "--frames", str(FRAMES)])
        self.assertEqual(code, 0)
        self.assertEqual(group.call_args.args[2], 10)
        route = h.plan(self.bundle, self.groups, group.call_args.args[2])
        self.assertEqual(route["target"], 60000)
        self.assertEqual(sum(map(len, route["indices"].values())), 60000)
        self.assertIn("10-second pipeline smoke", output.call_args_list[-1].args[0])
        self.assertIn("native120s acceptance not established", output.call_args_list[-1].args[0])

    def test_real10s_smoke_requires_actual_production_lag_without_120_waiver(self):
        route = h.plan(self.bundle, self.groups, 120)
        record = self.good_record(h.MAJORS, route)
        record.update(seconds=10, full_duration_arm64=False, lag_rows=[{"loop_p99_ms": 20}])
        self.assertEqual(h.assess_worker(record), [])
        record["lag_rows"] = []
        self.assertIn("actual production10s lag window missing", h.assess_worker(record))
        record.update(seconds=120, lag_rows=[{"loop_p99_ms": 20}] * 10)
        self.assertIn("native arm64 production lag evidence missing", h.assess_worker(record))

    def test_parent_recomputes_guards_and_rejects_child_forged_pass(self):
        route = h.plan(self.bundle, self.groups, 120)
        result = {"epoch_ns": 1000000000, "deadline_ns": 121000000000, "errors": [], "child_exit_codes": dict.fromkeys(h.WORKERS, 0),
                  "workers": {w: self.good_record(w, route) for w in h.WORKERS}}
        self.assertEqual(h.assess_group(result, route), [])
        for key, value in (("received", 1), ("decoded", 1), ("semantic_errors", 1),
                           ("cpu_cores", .700001), ("loop_p99_ms", 20.0001),
                           ("terminal_sample_after_interval_and_delivery", False),
                           ("outgoing_mismatch", True), ("index_sha256", "0" * 64),
                           ("lag_rows", []), ("full_duration_arm64", False),
                           ("completed_ns", 121050000001), ("foreign_worker_rows", 1)):
            with self.subTest(key=key):
                bad = copy.deepcopy(result)
                bad["workers"][h.MAJORS][key] = value
                self.assertTrue(h.assess_group(bad, route))
        bad = copy.deepcopy(result)
        bad["workers"][h.OTHER]["index_rows"] = 1
        self.assertTrue(h.assess_group(bad, route))
        bad = copy.deepcopy(result)
        indices = list(route["indices"][h.MAJORS])
        indices[0] = indices[1]  # same total count: one genuine index omitted and another duplicated
        bad["workers"][h.MAJORS]["index_sha256"] = hashlib.sha256(b"".join(struct.pack(">Q", i) for i in indices)).hexdigest()
        self.assertTrue(h.assess_group(bad, route))
        bad = copy.deepcopy(result)
        bad["child_exit_codes"][h.OTHER] = 7
        self.assertTrue(h.assess_group(bad, route))

    def exercise(self, bundle=None, mutate=None):
        xv = h.load_production(PRODUCTION)
        bundle = copy.deepcopy(self.bundle) if bundle is None else bundle
        route = h.plan(self.bundle, xv.KRAKEN_WORKERS, .12)
        channel = Channel(.12)
        if mutate is not None:
            mutate(bundle)
        result = asyncio.run(h.replay_worker(xv, bundle, h.MAJORS, .12, channel, channel, supplied_plan=route))
        self.assertEqual(len(channel.ready), 1)
        self.assertGreater(result["top_rows"], 0)
        return result

    def test_actual_split_worker_pipeline_counts_metadata_and_terminal_sampler(self):
        result = self.exercise()
        self.assertEqual(result["received"], result["frames_required"])
        self.assertEqual(result["decoded"], result["frames_required"])
        self.assertEqual(result["handled"], result["frames_required"])
        self.assertEqual(result["production_count"], result["frames_required"])
        self.assertEqual(result["foreign_worker_rows"], 0)
        self.assertEqual(result["semantic_errors"], 0)
        self.assertEqual(result["outgoing_mismatch"], False)
        self.assertTrue(result["terminal_sample_after_interval_and_delivery"])
        self.assertGreater(result["index_rows"], 0)
        self.assertEqual(set(result["recorded_symbols"]), set(self.groups[h.MAJORS]))
        self.assertFalse(result["full_duration_arm64"])

    def test_real_malformed_control_is_not_silently_omitted(self):
        result = self.exercise(mutate=lambda b: b["venues"]["kraken"]["frames"][0].update(raw="not JSON"))
        self.assertGreater(result["decode_errors"], 0)
        self.assertLess(result["handled"], result["frames_required"])
        self.assertFalse(result["pipeline_pass"])

    def test_real_book_seq_jump_is_rejected_by_production_and_audit(self):
        def corrupt(bundle):
            for frame in bundle["venues"]["kraken"]["frames"]:
                message = json.loads(frame["raw"])
                if message.get("feed") == "book" and message.get("product_id") in self.groups[h.MAJORS]:
                    message["seq"] += 2
                    frame["raw"] = json.dumps(message)
                    break
        result = self.exercise(mutate=corrupt)
        self.assertTrue(result["semantic_errors"] or result["outgoing_mismatch"] or result["unexpected_gaps"])
        self.assertFalse(result["pipeline_pass"])

    def test_actual_dropped_ticker_is_a_semantic_failure(self):
        xv = h.load_production(PRODUCTION)
        real = xv.KrakenFeed.handle
        def dropped(self, message, rt_ns, sink):
            if message.get("feed") == "ticker" and message.get("product_id") == h.INDEX:
                return []
            return real(self, message, rt_ns, sink)
        channel = Channel(.12)
        with mock.patch.object(xv.KrakenFeed, "handle", dropped):
            result = asyncio.run(h.replay_worker(xv, self.bundle, h.MAJORS, .12, channel, channel))
        self.assertGreater(result["semantic_errors"], 0)
        self.assertEqual(result["index_rows"], 0)
        self.assertFalse(result["pipeline_pass"])

    def test_actual_dropped_book_handler_is_a_semantic_failure(self):
        xv = h.load_production(PRODUCTION)
        real = xv.KrakenFeed.handle
        dropped_once = False
        def dropped(self, message, rt_ns, sink):
            nonlocal dropped_once
            if not dropped_once and message.get("feed") == "book" and message.get("product_id") in self.symbols:
                dropped_once = True
                return []
            return real(self, message, rt_ns, sink)
        channel = Channel(.12)
        with mock.patch.object(xv.KrakenFeed, "handle", dropped):
            result = asyncio.run(h.replay_worker(xv, self.bundle, h.MAJORS, .12, channel, channel))
        self.assertTrue(dropped_once)
        self.assertGreater(result["semantic_errors"], 0)
        self.assertFalse(result["pipeline_pass"])


if __name__ == "__main__":
    unittest.main()
