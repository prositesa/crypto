"""Pure local controls for the new read-only checker; never invokes SSH or reads router files."""
import ast
import copy
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).with_name("split_runtime_check.py")
spec = importlib.util.spec_from_file_location("runtime_checker_tested", PATH)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def healthy():
    roles = ("recorder", "binance", "bybit", "okx", "kraken-btc-eth", "kraken-other")
    snap = {"schema": 1, "day": "2026-10-19", "boot_id": "test-boot", "mono_ns": 601_000_000_000,
            "processes": {}, "locks": {}, "sources": {"public-source": {"exists": True, "sha256": "x", "expected_sha256": "x"}},
            "workers": {}, "inspection_errors": [], "legacy": {"current": {"exists": True, "bytes": 12, "mtime_ns": 100}}}
    other = {"PF_ZECUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_NEARUSD", "PF_HYPEUSD", "PF_DOGEUSD", "PF_STRKUSD", "PF_LINKUSD", "PF_BNBUSD", "PF_TAOUSD", "PF_ADAUSD"}
    for index, role in enumerate(roles, 100):
        snap["processes"][str(index)] = {"pid": index, "roles": [role], "cpu_s": 10, "start_ticks": 1}
        snap["locks"][role] = {"holders": [index], "pid_line": index, "exclusive_available": False, "shared_available": False}
        if role == "recorder": continue
        books = {"PF_XBTUSD", "PF_ETHUSD"} if role == "kraken-btc-eth" else other if role == "kraken-other" else {"BTCUSDT"}
        snap["workers"][role] = {"raw": {"path": role, "exists": True, "bytes": 1000, "mtime_ns": 1000,
                                            "top_rows": len(books), "symbols": list(books),
                                            "index_symbols": ["PF_USDTUSD"] if role == "kraken-btc-eth" else [],
                                            "wrong_worker_rows": 0, "unscoped_gap_rows": 0, "unflagged_over20": 0, "lag_rows": 1},
                                   "log": {"current_process_traffic": [{"span_s": 600, "top_rows": 12}]}}
    snap["locks"]["legacy-gate"] = {"holders": [104, 105], "exclusive_available": False, "shared_available": True}
    return snap


class CheckerTests(unittest.TestCase):
    def test_valid_current_and_ten_minute_comparison(self):
        now = healthy()
        before = copy.deepcopy(now)
        before["mono_ns"] = 1_000_000_000
        for row in before["processes"].values(): row["cpu_s"] = 5
        for row in before["workers"].values(): row["raw"].update(bytes=800, mtime_ns=800)
        self.assertTrue(checker.evaluate(now, None)["current_and_requested_interval_pass"])
        self.assertTrue(checker.evaluate(now, before, True)["current_and_requested_interval_pass"])

    def test_lock_shared_gate_process_source_and_scoped_data_fail_closed(self):
        mutations = (
            lambda s: s["locks"]["kraken-other"].update(pid_line=999),
            lambda s: s["locks"]["legacy-gate"].update(shared_available=False),
            lambda s: s["processes"].update({"999": {"pid": 999, "roles": ["legacy-kraken"]}}),
            lambda s: s["sources"]["public-source"].update(sha256="changed"),
            lambda s: s["workers"]["kraken-other"]["raw"].update(wrong_worker_rows=1),
            lambda s: s["workers"]["kraken-btc-eth"]["raw"].update(symbols=["PF_XBTUSD"]),
            lambda s: s["workers"]["kraken-other"]["raw"].update(index_symbols=["PF_USDTUSD"]),
            lambda s: s["workers"]["binance"]["raw"].update(unflagged_over20=1),
            lambda s: s["workers"]["binance"]["raw"].update(lag_rows=0),
        )
        for mutate in mutations:
            value = healthy(); mutate(value)
            self.assertFalse(checker.evaluate(value, None)["current_and_requested_interval_pass"])

    def test_interval_unknown_growth_old_legacy_append_and_missing_traffic_are_not_green(self):
        now = healthy()
        self.assertFalse(checker.evaluate(now, None, True)["current_and_requested_interval_pass"])
        before = copy.deepcopy(now)
        before["mono_ns"] = 1_000_000_000
        before["legacy"]["current"]["bytes"] -= 1
        self.assertFalse(checker.evaluate(now, before, True)["current_and_requested_interval_pass"])
        before["legacy"] = copy.deepcopy(now["legacy"])
        for row in before["workers"].values(): row["raw"].update(bytes=800, mtime_ns=800)
        now["workers"]["kraken-other"]["log"]["current_process_traffic"] = []
        self.assertFalse(checker.evaluate(now, before, True)["current_and_requested_interval_pass"])

    def test_remote_payload_compiles_and_has_no_write_or_service_calls(self):
        compile(checker.REMOTE, "remote-health", "exec")
        tree = ast.parse(checker.REMOTE)
        forbidden = {"write_text", "write_bytes", "mkdir", "unlink", "rename", "remove", "rmdir", "truncate", "chmod", "chown", "kill", "Popen", "run"}
        self.assertFalse([node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
                          and isinstance(node.func, ast.Attribute) and node.func.attr in forbidden])


if __name__ == "__main__":
    unittest.main()
