"""Offline audit only: read saved Hypothesis output; never import project/test code."""

import ast
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
RUN = ROOT / ".cache/continuation-20261024/linux-archives/P4-R14"
SOURCE = RUN / "source"
LOG = RUN / "thorough-P4-R14.log"
ORIGINAL = RUN / "thorough-P4-R14-result.json"
OUTPUT = RUN / "mv14c-thorough-statistics-audit.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_source(path: str, name: str) -> dict:
    source = SOURCE / path
    text = source.read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    return {
        "path": path,
        "sha256": sha(source),
        "decorator_start_line": min(d.lineno for d in node.decorator_list),
        "function_start_line": node.lineno,
        "end_line": node.end_lineno,
        "given": [ast.get_source_segment(text, d) for d in node.decorator_list],
    }


def enum_values(path: str, name: str) -> list[str]:
    tree = ast.parse((SOURCE / path).read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)
    return [
        n.value.value
        for n in node.body
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Constant)
        and isinstance(n.value.value, str)
    ]


if OUTPUT.exists():
    raise SystemExit(f"Refusing to overwrite existing audit: {OUTPUT}")

original_hashes = {str(p): sha(p) for p in (LOG, ORIGINAL)}
old = json.loads(ORIGINAL.read_text(encoding="utf-8"))
text = LOG.read_text(encoding="utf-8")
lines = text.splitlines()
expected = old["expected_properties"]
assert len(expected) == len(set(expected)) == 36
header = re.compile(r"^(tests/unit/risk/[^\r\n]+::[^\r\n]+):\s*$")
starts = [(i, match.group(1)) for i, line in enumerate(lines) if (match := header.fullmatch(line))]
assert len(starts) == 36
assert set(name for _, name in starts) == set(expected)
count_pattern = re.compile(r"^\s*- (\d+) passing, (\d+) failing, and (\d+) invalid test cases\s*$")
stop_pattern = re.compile(r"^\s*- (Stopped because .+?)\s*$")
rows_by_name = {}
for index, (start, name) in enumerate(starts):
    end = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
    counts = [(i + 1, m) for i in range(start + 1, end) if (m := count_pattern.fullmatch(lines[i]))]
    stops = [(i + 1, m.group(1)) for i in range(start + 1, end) if (m := stop_pattern.fullmatch(lines[i]))]
    assert len(counts) == len(stops) == 1, (name, counts, stops)
    line_number, count = counts[0]
    passing, failing, invalid = map(int, count.groups())
    stop_line, stop = stops[0]
    assert failing == 0
    assert stop in {"Stopped because settings.max_examples=10000", "Stopped because nothing left to do"}
    rows_by_name[name] = {
        "nodeid": name,
        "header_line": start + 1,
        "count_line": line_number,
        "passing": passing,
        "failing": failing,
        "invalid": invalid,
        "stop_line": stop_line,
        "stop_reason": stop,
        "literal_10000_met": passing == 10_000,
        "finite_exhaustion": stop == "Stopped because nothing left to do",
    }

limit_path = "tests/unit/risk/test_engine_limit_properties.py"
gate_path = "tests/unit/risk/test_engine_gate_properties.py"
quality_path = "src/trader_domain/market_quality.py"
data_states = enum_values(quality_path, "DataState")
global_states = enum_values(quality_path, "GlobalState")
assert len(data_states) == 10 and len(global_states) == 4
proofs = {
    f"{limit_path}::test_tightening_a_downward_multiplier_never_enlarges_quantity": {
        "source": function_source(limit_path, "test_tightening_a_downward_multiplier_never_enlarges_quantity"),
        "dimensions": {"first": "integers 1..10 inclusive", "second": "integers 1..10 inclusive"},
        "finite_parameter_combinations": 10 * 10,
        "proof": "10 x 10 ordered parameter tuples; sorted factor pairs can have duplicate semantics, so this is not a claim of 100 distinct engine behaviors.",
    },
    f"{limit_path}::test_p2_lowest_leverage_and_liquidation_buffer_have_fraction_oracles": {
        "source": function_source(limit_path, "test_p2_lowest_leverage_and_liquidation_buffer_have_fraction_oracles"),
        "dimensions": {"gap": "integers 40..100 inclusive"},
        "finite_parameter_combinations": 100 - 40 + 1,
        "proof": "One finite integer draw: 100 - 40 + 1 = 61 headroom values, each used by the native engine and independent Fraction oracle.",
    },
    f"{gate_path}::test_p3_real_aggregate_quality_and_forged_flags_obey_independent_gate": {
        "source": function_source(gate_path, "test_p3_real_aggregate_quality_and_forged_flags_obey_independent_gate"),
        "enum_source": {"path": quality_path, "sha256": sha(SOURCE / quality_path)},
        "dimensions": {"state": data_states, "global_state": global_states, "forged_open": [None, False, True]},
        "finite_parameter_combinations": len(data_states) * len(global_states) * 3,
        "proof": "10 DataState values x 4 GlobalState values x 3 forged flags = 120 tuples; all dimensions come directly from saved source AST, without importing it.",
    },
}
rows = [rows_by_name[name] for name in expected]
finite = [row for row in rows if row["finite_exhaustion"]]
assert {r["nodeid"] for r in finite} == set(proofs)
for row in finite:
    row["finite_domain_proof"] = proofs[row["nodeid"]]
    assert row["passing"] == proofs[row["nodeid"]]["finite_parameter_combinations"]
    assert row["invalid"] == 0
assert sum(r["literal_10000_met"] for r in rows) == 33
assert all(r["passing"] == 10_000 for r in rows if not r["finite_exhaustion"])
native_lines = [line.removeprefix("LINUX-GATE-RESULT ") for line in lines if line.startswith("LINUX-GATE-RESULT ")]
assert len(native_lines) == 1
native = json.loads(native_lines[0])
assert native["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 64}
plan_path = ROOT / ".cache/p4-design/PLAN.md"
plan_lines = plan_path.read_text(encoding="utf-8").splitlines()
assert "statistics must show 10,000 examples per property" in plan_lines[1240]
assert "property_cases = 10000" in plan_lines[1246]
payload = {
    "status": "OFFLINE_AUDIT_COMPLETE_NATIVE_PASS_LITERAL_R14_COUNT_UNMET",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "execution": "No tests, product imports, profile changes, source changes, or gate reruns; stdlib-only parsing of saved text/JSON/AST.",
    "head": old["head"],
    "source_unchanged_from_original_wrapper": old["source_unchanged"],
    "raw_log": str(LOG),
    "original_result": str(ORIGINAL),
    "original_hashes_before": original_hashes,
    "original_hashes_after": {str(p): sha(p) for p in (LOG, ORIGINAL)},
    "native_pytest": {"exit": native["steps"]["pytest-B"]["exit"], "passed": 64, "failing": 0, "skipped": 0, "raw_summary": "64 passed in 5830.55s (1:37:10)"},
    "statistics_summary": {
        "expected_properties": len(expected),
        "found_properties": len(starts),
        "missing_properties": [],
        "extra_properties": [],
        "properties_at_10000": 33,
        "finite_exhausted_properties": 3,
        "actual_passing_examples_total": sum(r["passing"] for r in rows),
        "actual_failing_examples_total": sum(r["failing"] for r in rows),
        "actual_invalid_examples_total": sum(r["invalid"] for r in rows),
        "literal_36_times_10000_met": False,
    },
    "parser_diagnosis": {
        "original_empty_arrays": "Original wrapper searched an obsolete 'passing examples' spelling; current Hypothesis prints 'N passing, 0 failing, and N invalid test cases'.",
        "reconciliation_guard_failure": "Exactly three complete, correctly segmented property blocks stop because nothing left to do, rather than settings.max_examples=10000; the max_examples-only guard was correctly unable to certify 10,000 for those three.",
        "segmentation_issue": False,
    },
    "specification": {
        "path": str(plan_path),
        "sha256": sha(plan_path),
        "requirements": [{"line": 1241, "text": plan_lines[1240]}, {"line": 1247, "text": plan_lines[1246]}],
        "interpretation": "Native 64-test PASS is valid and the three small domains were exhausted. Literal R14/AR-P-04 10,000 examples per property remains unmet for those three; finite exhaustion cannot be relabeled as 10,000. No finite-domain waiver found in the R14/amendment text reviewed; no phase acceptance claimed.",
        "next_step": "Parent must claim/coordinate any meaningful behavior-affecting strategy expansion or explicit specification amendment. Reuse the 33 completed 10,000-example blocks and native 64-PASS evidence; do not repeat them automatically.",
    },
    "properties": rows,
}
assert payload["original_hashes_before"] == payload["original_hashes_after"]
assert sum(r["passing"] for r in rows) == 330_281
OUTPUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUTPUT), "sha256": sha(OUTPUT), "summary": payload["statistics_summary"], "originals_unchanged": True}))
