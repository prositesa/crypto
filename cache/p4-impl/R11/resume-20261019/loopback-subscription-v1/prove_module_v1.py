"""Finite full-module AST proof; only stdlib parsing and cache output."""

from pathlib import Path
import ast
import copy
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
REL = "tests/unit/ctl/test_market_loopback_hub.py"
before = (HERE / "preimages" / REL).read_bytes()
after = (HERE / "candidates-v1" / REL).read_bytes()
old = ast.parse(before)
new = ast.parse(after)
dump = lambda node: ast.dump(node, include_attributes=False)
name = "test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind"
old_test = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == name)
new_test = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == name)
expected_left = ast.parse('set(first[("f", "/market/stream")]["params"])', mode="eval").body
old_assert = next(n for n in old_test.body if isinstance(n, ast.Assert) and isinstance(n.test, ast.Compare) and dump(n.test.left) == dump(expected_left))
assert isinstance(old_assert.test, ast.Compare) and isinstance(old_assert.test.ops[0], ast.Eq)
changed = []
for index, node in enumerate(new_test.body):
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare) and dump(node.test.left) == dump(old_assert.test.left):
        changed.append(index)
        assert isinstance(node.test.ops[0], ast.In)
        assert isinstance(node.test.comparators[0], ast.Tuple)
        values = [ast.literal_eval(item) for item in node.test.comparators[0].elts]
        assert values == [
            {"!markPrice@arr@1s", "tradingSession"},
            {"!markPrice@arr@1s", "tradingSession", "btcusdt@kline_1m"},
        ]
        new_test.body[index] = copy.deepcopy(old_assert)
assert len(changed) == 1
imports_before = {dump(n) for n in old.body if isinstance(n, (ast.Import, ast.ImportFrom))}
new_imports = [n for n in new.body if isinstance(n, (ast.Import, ast.ImportFrom)) and dump(n) not in imports_before]
assert [ast.unparse(n) for n in new_imports] == [
    "from trader.adapters.binance.stream_names import BinanceStreamCatalog",
    "from trader.marketdata.subscriptions import ControlLedger, ReplyVerdict",
    "from trader_domain.market_ports import ControlReply, ControlReplyKind",
    "from trader_domain.stream_seam import ControlMethod",
]
new_names = {
    "test_a_watch_update_after_the_first_batch_keeps_the_original_list_echo",
    "test_a_watch_update_before_the_first_batch_is_subscribed_together",
}
new_functions = [n for n in new.body if isinstance(n, ast.FunctionDef) and n.name in new_names]
assert len(new_functions) == 2
assert all(not n.decorator_list and not n.args.args for n in new_functions)
new.body = [n for n in new.body if n not in new_imports and n not in new_functions]
assert dump(new) == dump(old)
candidate_path = HERE / "candidates-v1" / REL
assert candidate_path.read_bytes() == after
receipt = {
    "schema": "same-r11-loopback-entire-original-module-normalization-v1",
    "original_sha256": hashlib.sha256(before).hexdigest(),
    "candidate_sha256": hashlib.sha256(after).hexdigest(),
    "normalized_module_ast_sha256": hashlib.sha256(dump(new).encode()).hexdigest(),
    "entire_original_module_ast_exact_after_finite_normalization": True,
    "normalization_only": ["Restore exactly one finite two-set membership assertion to its original equality", "Remove exactly four named import declarations used only by added controls", "Remove exactly two named new test functions"],
    "all_other_original_assertions_and_helpers_and_constants_exact": True,
    "candidate_static_receipt_sha256": hashlib.sha256((HERE / "static-v1/receipt.json").read_bytes()).hexdigest(),
    "source_raw_diagnosis_sha256": hashlib.sha256((HERE / "source-raw-diagnosis-01a15df5-v1.json").read_bytes()).hexdigest(),
    "patch_sha256": hashlib.sha256((HERE / "candidate-v1.patch").read_bytes()).hexdigest(),
    "no_product_imports_runtime_tests_or_tracked_edits": True,
}
target = HERE / "full-module-proof-v1.json"
target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), **receipt}, indent=2))
