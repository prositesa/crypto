"""AST/byte-only facts after root full actual source read; never imports product."""
import argparse
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def functions(node, text, prefix=""):
    result = {}
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if not isinstance(child, ast.ClassDef):
                result[name] = ast.get_source_segment(text, child)
            result.update(functions(child, text, name + "."))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--clock-sha", required=True)
    parser.add_argument("--plan-sha", required=True)
    args = parser.parse_args()
    baseline = (HERE / "clock-plan-history/clock-before-d08f4f54.py").read_bytes()
    clock = (ROOT / "src/trader_domain/clock.py").read_bytes()
    plan = (ROOT / "src/trader_domain/clock_plan.py").read_bytes()
    assert sha(baseline) == "d08f4f541cc59dd2812d230ed92651a068f72406e24b9e793a40a1fc2883aa73"
    assert sha(clock) == args.clock_sha and sha(plan) == args.plan_sha
    old, new = ast.parse(baseline), ast.parse(clock)
    additions = [node for node in new.body if isinstance(node, ast.ClassDef)
                 and node.name == "ClockBracketRead"]
    assert len(additions) == 1
    new.body.remove(additions[0])
    system = next(node for node in new.body if isinstance(node, ast.ClassDef)
                  and node.name == "SystemClock")
    methods = [node for node in system.body if getattr(node, "name", None) == "read_bracket"]
    assert len(methods) == 1
    system.body.remove(methods[0])
    assert ast.dump(old) == ast.dump(new)
    original_functions = functions(old, baseline.decode("utf-8"))
    current_functions = functions(ast.parse(clock), clock.decode("utf-8"))
    assert all(current_functions[name] == value for name, value in original_functions.items())
    native_assignments = [node for node in methods[0].body if isinstance(node, ast.Assign)
                          and isinstance(node.value, ast.Call)
                          and isinstance(node.value.func, ast.Attribute)
                          and isinstance(node.value.func.value, ast.Name)
                          and node.value.func.value.id == "time"]
    assert [node.value.func.attr for node in native_assignments] == ["monotonic_ns", "time_ns", "monotonic_ns"]
    compiled = ast.parse(plan)
    defs = {node.name: node for node in compiled.body if isinstance(node, ast.FunctionDef)}
    final_functions = ("check_clock_plan", "_reading", "_usable_interval", "_covers", "_disjoint", "_membership", "_ceil_div")
    allowed_calls = set(final_functions) | {"any", "bool", "enumerate", "min", "max", "type", "TypeError", "ValueError"}
    called = set()
    for name in final_functions:
        node = defs[name]
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                assert isinstance(child.func, ast.Name), (name, ast.dump(child.func))
                assert child.func.id in allowed_calls, (name, child.func.id)
                called.add(child.func.id)
            if isinstance(child, ast.Attribute):
                assert child.attr not in {"source_snapshot", "reference", "reference_state", "reference_reasons"}, (name, child.attr)
    proposal = json.loads((HERE / "clock-plan-api.json").read_bytes())
    unchanged = {}
    for category in ("source_pins", "design_pins", "producer_and_old_test_pins"):
        for path, metadata in proposal[category].items():
            if path != "src/trader_domain/clock.py":
                assert sha((ROOT / path).read_bytes()) == metadata["sha256"], path
                unchanged[path] = metadata["sha256"]
    assert len(unchanged) == 23
    result = {
        "utc": datetime.now(UTC).isoformat(),
        "scope": "Source-only root complete source/delta read plus independent AST/byte/callgraph facts; no imports/runtime",
        "clock_sha256": args.clock_sha, "plan_sha256": args.plan_sha,
        "baseline_sha256": sha(baseline), "entire_old_clock_ast_unchanged_after_only2additions": True,
        "qualified_old_clock_functions_count": len(original_functions),
        "qualified_old_clock_functions_byte_identical": sorted(original_functions),
        "exact_native_read_order": [node.value.func.attr for node in native_assignments],
        "final_scalar_callgraph": sorted(called),
        "final_has_no_outward_original_model_access": True,
        "all23_other_inputs_still_exact": unchanged,
        "runtime_and_newtests_pending": True,
        "limits": "Arithmetic prerequisite only; direct DTO untrusted, actual owner/producer/complete compiler/ENTRY/fullR11 not established",
    }
    out = HERE / "clock-plan-root-source-review.json"
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2); stream.write("\n")
    print(json.dumps({"path": str(out), "sha256": sha(out.read_bytes()), "old_functions": len(original_functions)}))


if __name__ == "__main__":
    main()
