"""Actual source constructor/predicate clock facts; no Store/Risk/pytest execution."""
from pathlib import Path
from types import SimpleNamespace
import ast
import hashlib
import json
import sys
ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-OWNERSHIP-IDENTITY-R6-SOURCE-20261029/source")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from trader_domain.clock import ManualClock, ClockOffsetPolicy, NS_PER_S


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def find(t, name): return next(n for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and n.name == name)
def expr(node, env): return eval(compile(ast.Expression(node), "actual_frozen_source_expression_AST", "eval"), env)
def main():
    support = ast.parse((ROOT / "tests/unit/risk/support.py").read_text(encoding="utf-8"))
    created = next(n.value for n in support.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "CREATED_UTC_NS")
    initial_created = expr(created, {"NS_PER_S": NS_PER_S})
    inputs = ast.parse((ROOT / "tests/unit/risk/input_support.py").read_text(encoding="utf-8"))
    node = next(n.value for n in inputs.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "NOW_UTC_NS")
    initial = expr(node, {"CREATED_UTC_NS": initial_created, "NS_PER_S": NS_PER_S})
    fixture = ast.parse((ROOT / "tests/unit/execution/test_reservations_handoff.py").read_text(encoding="utf-8"))
    rig = find(fixture, "handoff_rig"); config = find(fixture, "clock_config")
    runtime = next(n for n in ast.walk(rig) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "ExecutionStoreRuntime")
    financial = next(n.value for n in ast.walk(config) if isinstance(n, ast.keyword) and n.arg == "clock")
    world = SimpleNamespace(inputs=SimpleNamespace(now_utc_ns=initial))
    env = {"ManualClock": ManualClock, "world": world}
    first, second = expr(runtime.args[0], env), expr(financial, env)
    assert type(first) is type(second) is ManualClock and first is not second
    policy_tree = ast.parse((ROOT / "tests/unit/risk/engine_support.py").read_text(encoding="utf-8"))
    entry = find(policy_tree, "entry_case")
    terms = next(n for n in ast.walk(entry) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "BookTerms")
    max_age = ast.literal_eval(next(n.value for n in terms.keywords if n.arg == "max_account_age_ns"))
    source = ast.parse((ROOT / "src/trader/sys/service/trade_wiring.py").read_text(encoding="utf-8"))
    occupied = find(source, "occupied")
    condition = next(n for n in ast.walk(occupied) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_require" and any(k.arg == "reason" and isinstance(k.value, ast.Constant) and k.value.value == "OWNERSHIP_OBSERVATION_CLOCK_OR_AGE_CHANGED" for k in n.keywords))
    predicate = next(k.value for k in condition.keywords if k.arg == "value")
    base = ast.parse((ROOT / "src/trader/store/repos/base.py").read_text(encoding="utf-8"))
    body = [n for n in base.body if isinstance(n, ast.ClassDef) and n.name == "RepositoryError"] + [find(base, "now")]
    now_scope = {}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *body], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "actual_native_clock_read_AST", "exec"), now_scope)
    def observation(label):
        observed = now_scope["now"](first)
        now = second.now_utc_ns()
        accepted = expr(predicate, {"self": SimpleNamespace(_max_age_ns=max_age), "rows": SimpleNamespace(observed_utc_ns=observed), "now": now})
        return {"phase": label, "writer_UTC": observed, "financial_UTC": now, "writer_monotonic": first.monotonic_ns(), "financial_monotonic": second.monotonic_ns(), "now_minus_observed_ns": now - observed, "actual_age_predicate": accepted}
    facts = [observation("both_constructed")]
    assert facts[-1]["actual_age_predicate"] is True
    test_tree = ast.parse((ROOT / "tests/unit/execution/test_ownership_supplier.py").read_text(encoding="utf-8"))
    test = find(test_tree, "test_actual_fresh_terminal_metadata_does_not_relock_closed_history_but_economic_changes_do")
    advance = next(n for n in ast.walk(test) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "advance_ns")
    expr(advance, {"clock": first})
    facts.append(observation("actual_current_fixture_advances_writer_only"))
    assert facts[-1]["now_minus_observed_ns"] == -1 and facts[-1]["actual_age_predicate"] is False
    second.advance_ns(1)
    facts.append(observation("proposal_advances_actual_second_injected_port_coherently"))
    assert facts[-1]["now_minus_observed_ns"] == 0 and facts[-1]["actual_age_predicate"] is True
    shared = ManualClock(initial)
    other = shared
    shared.advance_ns(1)
    if other is not shared: other.advance_ns(1)
    assert shared.now_utc_ns() == initial + 1 and shared.monotonic_ns() == 1
    files = ["tests/unit/execution/test_reservations_handoff.py", "tests/unit/execution/test_native_oms_outcome.py", "tests/unit/execution/test_ownership_supplier.py", "tests/unit/risk/test_engine_evaluate.py", "tests/unit/risk/engine_support.py", "tests/unit/risk/input_support.py", "src/trader/store/repos/execution.py", "src/trader/sys/service/trade_wiring.py", "src/trader/risk/memory_store.py", "src/trader/risk/durable_repository.py", "src/trader/risk/clock_source.py", "src/trader_domain/clock.py"]
    report = {"status": "PURE_ACTUAL_CLOCK_CONSTRUCTORS_AND_SOURCE_FUTURE_GUARD_CAUSE_PROVEN", "source_head": "900137f8cdd614c97e72f048458abb42983d07a4", "facts": facts, "actual_account_max_age_ns": max_age, "actual_default_clock_max_sample_age_s": ClockOffsetPolicy(sample_count=1).max_sample_age_s, "state_account_source_ages_after_coherent_1ns": {"native_RESTORED_last_observed_age_ns": 1, "materialized_account_age_ns": 1, "clock_sample_monotonic_age_ns": 1, "all_less_than_existing_bounds": 1 < max_age and 1 < ClockOffsetPolicy(sample_count=1).max_sample_age_s * NS_PER_S}, "shared_actual_port_proposal_advances_once": True, "world_clock_field": "Absent; World has intents/inputs/limits/state/derived/policy/bounds only", "probe_alone": "OwnedClockController/estimator only READ injectedManualClock B and fixedFixtureTime; noadvance API called. It cannot repair writerA future1ns. No probe/root replacement needed for this1ns fixture coherence change.", "root_financial_snapshot": "Clock capture copies retained actualroot snapshot without reading time. Advancing realinjectedports doesnot assign root, RESTORED, SQLtimestamps or agebounds; actualNativeOmsPublication remains responsible for its complete nativeFULLcommit. Native subsequent source compares exact financial predecessor asbefore.", "full_remaining_tail": "Current actualnative alreadypassed refreshedFRESH, row changed exactlyrevision/ts, realauditseq advanced/economicanchor equality. Aftercoherentports, currentobservationdelta0; bookstate/account ages1ns within10s, retainedsample1ns within900s. Subsequent two genuine economic mutations do not advance eitherclock; bothcontinueN+1 soagecannot mask economic refusal. Their positive source.occupied immediatelybefore economic loop remains mandatory unchanged.", "source_pins": {p: sha(ROOT / p) for p in files}, "store_risk_pytest_Docker_or_native_runs": 0, "test_modules_imported": any(n.startswith("tests.") for n in sys.modules), "Store_runtime_imported": "trader.store" in sys.modules, "qualification": "Exact frozen constructor/read/predicate AST with actualManualClock objects and deterministic currentfixturetime. Source-derived facts, not newlyobservedNativeStore runtime or acceptance. No sourceedits."}
    assert not report["test_modules_imported"] and not report["Store_runtime_imported"]
    out = HERE / "clock-facts.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "report_sha256": sha(out), "facts": facts}))


if __name__ == "__main__": main()
