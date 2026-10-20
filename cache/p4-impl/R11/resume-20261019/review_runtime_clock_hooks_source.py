"""Bound actual changed functions after full root source review; no product imports."""
import ast
import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
BASE = HERE / "runtime-clock-hooks-root-baseline/sources"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(node):
    return ast.dump(node, include_attributes=False)
def definitions(raw):
    result = {}
    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = ".".join((*prefix, child.name))
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    assert name not in result
                    result[name] = child
                visit(child, (*prefix, child.name))
            else:
                visit(child, prefix)
    visit(ast.parse(raw), ())
    return result
def executable_body(node):
    body = copy.deepcopy(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        body.pop(0)
    return ast.Module(body=body, type_ignores=[])
allowed = {
 "src/trader_domain/clock_service.py": set(),
 "src/trader/admin/ctl/clock_service.py": {"_BinanceClockService.__init__", "BinanceClockBundle.__init__", "BinanceClockBundle.new_signed_read_client"},
 "src/trader/adapters/binance/client.py": set(),
 "src/trader/adapters/base/transport/signing.py": set(),
 "src/trader/adapters/binance/adapter.py": {"BinanceAdapter.__init__", "BinanceAdapter.server_time_offset", "BinanceAdapter.clock_estimate", "BinanceAdapter._as_of_ns", "BinanceAdapter._info_lag_ms"},
 "src/trader/adapters/binance/market_client.py": set(),
 "src/trader/marketdata/restmeter.py": set(),
 "src/trader/marketdata/clock_sync.py": {"ClockSync.__init__", "ClockSync.estimate", "ClockSync.invalidate", "ClockSync.step", "ClockSync.measure_now", "ClockSync._measure_if_due", "ClockSync._round", "ClockSync._probe"},
 "src/trader/marketdata/session.py": {"MarketHub.__init__", "MarketHub.invalidate_all", "MarketHub.diagnostics", "MarketHub._estimate", "MarketHub._maintain", "MarketHub._after_invalidation"},
 "src/trader/admin/ctl/market_real_wiring.py": {"BinanceMarketWiring.__init__", "BinanceMarketWiring.runtime"},
 "src/trader/admin/ctl/real_wiring.py": {"BinanceWiring.public_adapter", "BinanceWiring.read_adapter"},
}
scope = json.loads((HERE / "runtime-clock-hooks-claim-scope.json").read_bytes())
assert set(allowed) == set(scope["source_paths"])
report = {}
for path, permitted in allowed.items():
    oldraw, newraw = (BASE / path).read_bytes(), (ROOT / path).read_bytes()
    old, new = definitions(oldraw), definitions(newraw)
    renamed = {"exchange_now_from_estimator": "exchange_now_from_owned", "exchange_now_from_estimator.read": "exchange_now_from_owned.read"} if path.endswith("market_client.py") else {}
    changed, exact = [], []
    for name, previous in old.items():
        current_name = renamed.get(name, name)
        assert current_name in new, (path, name, "removed old function")
        current = new[current_name]
        if name in renamed:
            continue
        if dump(previous) == dump(current):
            exact.append(name)
        else:
            assert name in permitted, (path, name, "unplanned old function changed")
            changed.append(name)
    report[path] = {"sha256": sha(ROOT / path), "old_functions_ast_exact": exact,
                    "bounded_changed_functions": changed,
                    "added_functions": sorted(set(new) - {renamed.get(name, name) for name in old})}
market_old = definitions((BASE / "src/trader/adapters/binance/market_client.py").read_bytes())
market_new = definitions((ROOT / "src/trader/adapters/binance/market_client.py").read_bytes())
class RenameEstimator(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == "estimator":
            node.id = "reader"
        return node
assert dump(RenameEstimator().visit(executable_body(market_old["exchange_now_from_estimator.read"]))) == dump(executable_body(market_new["exchange_now_from_owned.read"]))
for path in ("src/trader_domain/clock.py", "src/trader/risk/memory_store.py", "src/trader/risk/clock_source.py"):
    assert (ROOT / path).read_bytes() == (BASE / path).read_bytes(), path
assert len(definitions((ROOT / "src/trader_domain/clock.py").read_bytes())) == 69
for path in ("src/trader/adapters/base/transport/signing.py", "src/trader/adapters/binance/client.py", "src/trader/marketdata/restmeter.py"):
    assert report[path]["bounded_changed_functions"] == []
domain = ast.parse((ROOT / "src/trader_domain/clock_service.py").read_bytes())
assert all(node.module in {"collections.abc", "dataclasses", "enum", "typing"} or node.module.startswith("trader_domain.")
           for node in ast.walk(domain) if isinstance(node, ast.ImportFrom))
for path in ("src/trader/adapters/binance/adapter.py", "src/trader/marketdata/clock_sync.py", "src/trader/marketdata/session.py"):
    tree = ast.parse((ROOT / path).read_bytes())
    assert not any(isinstance(n, ast.ImportFrom) and n.module and (n.module.startswith("trader.admin") or n.module.startswith("trader.risk")) for n in ast.walk(tree)), path
e = {"utc": datetime.now(UTC).isoformat(), "scope": "Root full source delta read plus bounded static function comparison; no product imports/runtime.",
     "sources": report, "whole_old_clock_all69_and_memory_owner_source_bytes_exact": True,
     "all_old_signing_client_meter_functions_ast_exact": True,
     "market_combined_floor_and_ceil_body_exact_only_local_rename": True,
     "layering_core_free_L0_no_admin_or_risk_in_consumers": True,
     "first_findings_and_resolutions": "runtime-clock-hooks-source-resolutions.json",
     "limits": "Actual finite hooks only; no governing all-source association/finalENTRY/full69 compiler/fullR11 acceptance."}
out = HERE / "runtime-clock-hooks-root-source-review.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(e, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out), "sources": len(report),
                  "unchanged_old_functions": sum(len(row["old_functions_ast_exact"]) for row in report.values())}))
