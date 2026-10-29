"""Pure exact fixture clock block using actual ManualClock ports; not native acceptance."""
from pathlib import Path
from types import SimpleNamespace
import ast
import hashlib
import json
import sys
ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-OWNERSHIP-CLOCK-R7-SOURCE-20261029/source")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader_domain.clock import ManualClock


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    path = ROOT / "tests/unit/execution/test_ownership_supplier.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do")
    start = next(i for i,n in enumerate(fn.body[0].body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id == "clock" for t in n.targets))
    end = next(i for i,n in enumerate(fn.body[0].body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id == "refreshed" for t in n.targets))
    block = fn.body[0].body[start:end]
    assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id == "ManualClock" for n in ast.walk(ast.Module(body=block,type_ignores=[])))
    assert not any(isinstance(t,ast.Attribute) for n in block if isinstance(n,ast.Assign) for t in n.targets)
    facts = json.loads((HERE / "clock-facts-before.json").read_text(encoding="utf-8"))
    initial = facts["facts"][0]["writer_UTC"]
    results = []
    for same in (False, True):
        writer = ManualClock(initial)
        financial = writer if same else ManualClock(initial)
        controller = SimpleNamespace(_clock=financial)
        repository = SimpleNamespace(clock_source=lambda: controller)
        rig = SimpleNamespace(risk=SimpleNamespace(durable=SimpleNamespace(repository=repository)))
        scope = {"owner": SimpleNamespace(clock=writer), "rig": rig, "ManualClock": ManualClock}
        exec(compile(ast.Module(body=block,type_ignores=[]), "actual_new_fixture_clock_block_AST", "exec"), scope)
        assert scope["clock"] is writer and scope["financial_clock"] is financial
        assert writer.now_utc_ns() == financial.now_utc_ns() == initial + 1
        assert writer.monotonic_ns() == financial.monotonic_ns() == 1
        assert financial.now_utc_ns() - writer.now_utc_ns() == 0
        results.append({"same_actual_object": same, "writer_delta_ns": 1, "financial_delta_ns": 1, "both_monotonic_ns": 1, "source_now_minus_observed_ns": 0, "actual_original_ports_retained": True})
    tail = fn.body[0].body[end:]
    assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {"advance_ns","step_utc_ns","probe_once"} for stmt in tail for n in ast.walk(stmt))
    out = HERE / "clock-block-result.json"
    report = {"status": "PURE_EXACT_FIXTURE_CLOCK_BLOCK_DISTINCT_AND_SHARED_PORTS_PASS", "source_test_sha256": sha(path), "source_time_fact_sha256": sha(HERE / "clock-facts-before.json"), "actual_block_AST_sha256": hashlib.sha256(ast.dump(ast.Module(body=block,type_ignores=[]),include_attributes=False).encode()).hexdigest(), "cases": results, "no_new_clock_constructor_or_port_attribute_assignment": True, "remaining_tail_does_not_advance_step_or_probe_clocks": True, "maxages_root_sample_RESTORED_accountSQL_or_timestamps_changed": False, "Store_Risk_pytest_Docker_or_native_runs": 0, "test_modules_imported": any(n.startswith("tests.") for n in sys.modules), "Store_runtime_imported": "trader.store" in sys.modules, "qualification": "Actual current fixture statement AST, actual ManualClock objects; repository/controller wiring is synthetic for this pure block check. Full actual original collaborator construction and all clock/freshness inputs are independently bound by prior frozen e739 facts; no native Store acceptance claimed."}
    assert not report["test_modules_imported"] and not report["Store_runtime_imported"]
    out.write_text(json.dumps(report,indent=2) + "\n",encoding="utf-8",newline="\n")
    print(json.dumps({"status":report["status"],"report_sha256":sha(out)}))


if __name__ == "__main__": main()
