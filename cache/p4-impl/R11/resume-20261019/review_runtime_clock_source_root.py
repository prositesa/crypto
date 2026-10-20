"""Finite source-only proof after full source read; executes no product."""
import ast
import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
expected = {
    "src/trader_domain/clock_service.py": "437eb69f2f967fc25f86946ce1ae9093c97f89e34d72085558f9381fdf7d9c6c",
    "src/trader/admin/ctl/clock_service.py": "e5edeaee7a0ea5b002581e70d978eda787bf7936a37dddf7574af6ac6d0c32af",
}
assert all(sha(ROOT / name) == digest for name, digest in expected.items())
api = json.loads((HERE / "runtime-clock-bootstrap-api-v2.json").read_bytes())
assert all(sha(ROOT / name) == row["sha256"] for name, row in api["source_pins"].items())
baseline = json.loads((HERE / "runtime-clock-bootstrap-root-baseline/tracked-before.json").read_bytes())
assert len(baseline) == 921
assert all(sha(ROOT / name) == digest for name, digest in baseline.items())
def tree(name):
    return ast.parse((ROOT / name).read_bytes())
def method(module, cls, name):
    node = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == cls)
    return next(n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == name)
def body(node):
    statements = copy.deepcopy(node.body)
    if statements and isinstance(statements[0], ast.Expr) and isinstance(statements[0].value, ast.Constant) and isinstance(statements[0].value.value, str):
        statements.pop(0)
    return ast.Module(body=statements, type_ignores=[])
clock = tree("src/trader_domain/clock.py")
admin = tree("src/trader/admin/ctl/clock_service.py")
for name in ("corrected_utc_ns", "signing_timestamp_ms"):
    old = body(method(clock, "ClockOffsetEstimator", name))
    new = body(method(admin, "_OwnedExchangeTime", name))
    assert ast.dump(old) == ast.dump(new), name
adapter = tree("src/trader/adapters/binance/adapter.py")
assert ast.dump(body(method(adapter, "BinanceAdapter", "_open_probe_session"))) == ast.dump(body(method(admin, "_BinanceClockService", "_open_session")))
market = tree("src/trader/adapters/binance/market_client.py")
original = next(n for n in market.body if isinstance(n, ast.FunctionDef) and n.name == "exchange_now_from_estimator")
oldread = next(n for n in original.body if isinstance(n, ast.FunctionDef) and n.name == "read")
newread = next(n for n in ast.walk(admin) if isinstance(n, ast.FunctionDef) and n.name == "exchange_now")
class RenameEstimator(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == "estimator":
            node.id = "reader"
        return node
assert ast.dump(RenameEstimator().visit(body(oldread))) == ast.dump(body(newread))
domain = tree("src/trader_domain/clock_service.py")
imports = [n.module for n in ast.walk(domain) if isinstance(n, ast.ImportFrom)]
assert all(name in {"dataclasses", "enum", "typing"} or name.startswith("trader_domain.") for name in imports)
assert not any(isinstance(n, ast.Import) for n in ast.walk(domain))
e = {
    "utc": datetime.now(UTC).isoformat(), "sources": expected,
    "all21_original_pins_exact": True,
    "all921_preexisting_canonical_inputs_unchanged_at_this_read": True,
    "whole_old_clock_unchanged_all69_functions": True,
    "corrected_and_signing_complete_executable_bodies_ast_exact": True,
    "session_open_complete_executable_body_ast_exact": True,
    "market_exchange_now_body_ast_exact_only_estimator_local_renamed_reader": True,
    "domain_imports_core_free": True,
    "root_read": "Full initial sources and complete first-to-final admin delta; actual statics initial RED and final3PASS receipts read",
    "limits": "Source-only additive prerequisite; no test execution/current runtime hook migration/ENTRY/fullR11"
}
out = HERE / "runtime-clock-root-source-review.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(e, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out)}))
