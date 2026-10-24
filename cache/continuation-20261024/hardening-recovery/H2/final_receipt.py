"""Summarize existing H2 results without replaying a check."""

import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p4-hardening"
OUT = Path(__file__).resolve().parent
SAVED = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/hard/H2/tree"
TEST = "tests/unit/risk/test_hardening_arithmetic.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cases(label):
    tree = ET.parse(OUT / f"{label}.xml")
    result = {}
    for node in tree.iter("testcase"):
        key = f"{node.attrib['classname']}::{node.attrib['name']}"
        children = {child.tag for child in node}
        status = next((name for name in ("error", "failure", "skipped") if name in children), "passed")
        result[key] = status
    return result


def assertions(function):
    return [ast.dump(node, include_attributes=False) for node in ast.walk(function) if isinstance(node, ast.Assert)]


before_ast = ast.parse((SAVED / TEST).read_text(encoding="utf-8"))
after_ast = ast.parse((WT / TEST).read_text(encoding="utf-8"))
before_tests = {node.name: node for node in before_ast.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}
after_tests = {node.name: node for node in after_ast.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}
preserved = {}
for name, old in before_tests.items():
    new_asserts = assertions(after_tests[name])
    old_asserts = assertions(old)
    # Narrowing asserts may be added, but every saved arithmetic assertion stays byte-equivalent in AST.
    preserved[name] = all(assertion in new_asserts for assertion in old_asserts)
assert len(preserved) == 11 and all(preserved.values()), preserved

labels = ("baseline", "saved-r1", "owned-compat-r1", "pool-counterexample-red", "final-h2-r1", "final-utilization-r2", "final-book-pool-r1")
outcomes = {label: cases(label) for label in labels}
summaries = {label: {name: list(result.values()).count(name) for name in ("passed", "failure", "error", "skipped")} for label, result in outcomes.items()}
union = dict(outcomes["owned-compat-r1"])
union.update(outcomes["final-h2-r1"])
union.update(outcomes["final-utilization-r2"])
union.update(outcomes["final-book-pool-r1"])
assert len(union) == 386 and set(union.values()) == {"passed"}, summaries
paths = [f"src/trader_domain/{name}.py" for name in ("risk_book", "risk_money", "risk_sizing", "risk_evaluate", "risk_verify", "risk_state")]
paths.append(TEST)
hashes = {name: sha(WT / name) for name in paths}
for label in ("pool-counterexample-red", "final-h2-r1", "final-utilization-r2", "final-book-pool-r1"):
    saved_result = json.loads((OUT / f"{label}-result.json").read_text())
    assert saved_result["source_hashes_unchanged"], label

receipt = {
    "scope": "H2 Windows focused checks only; parent owns shared compatibility, Linux and full gates",
    "hashes": hashes,
    "original_saved_test_sha256": sha(SAVED / TEST),
    "original_11_test_ids_and_assertions_preserved": preserved,
    "actual_terminal_results": summaries,
    "distinct_owned_coverage": {"passed": len(union), "failure": 0, "error": 0, "skipped": 0},
    "reused_unchanged_compatibility_cases": len(outcomes["owned-compat-r1"]) - len(outcomes["final-book-pool-r1"]),
    "unique_credit_rule": "Rechecks and the original baseline pass are not additional distinct cases.",
    "fixture_only_delta": {
        "reason": "New native integration fixture price3 with generic tick.01 gave honest SPREAD_TOO_WIDE before sizing.",
        "repair": "Explicit synthetic tick.0001; no price, margin, wallet, oracle or production gate change.",
        "rerun": "Only failed actual utilization node; 16 other H2 results retained. Tick is unused by native opening-cost formula and their assertions.",
    },
    "pool_math": "For native margin M, fee F and margin-asset quantum Q in USD: ceil(q*M/Q)*Q+q*F; Q0 is q*(M+F). Integer-step monotone inversion starts at floor(A/((M+F)*step)); reporting uses same whole-order cash. Fee is not independently rounded.",
    "independence": "Native approval_pool_requirement_usd and explicit Fraction amounts supply new boundary/fee/reporting oracles. PoolCost and _pool_room never call the verifier; the native engine and evaluator deliberately call independent verify_approval before releasing executable approvals.",
    "static": {name: (OUT / file).read_text(encoding="utf-8").strip() for name, file in {"ruff4": "scoped-ruff-final.log", "format4": "scoped-format-check-final.log", "strict_mypy4": "scoped-mypy-final.log"}.items()},
    "affected_map": {
        "new_native_pool_cases": sorted(set(outcomes["final-h2-r1"]) - set(outcomes["saved-r1"])),
        "book_native_pool_rechecks": sorted(outcomes["final-book-pool-r1"]),
        "parent_owned": "Root exact5 former test_engine_execution_caps failures; H1 reviewer exact22 H1 approval/replay cases, disjoint.",
    },
    "remaining": "Parent integrates shared receipts, commits/syncs, and runs authoritative Linux gates. No focused H2 source/test failure remains.",
}
(OUT / "final-verification.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"distinct_owned_passed": len(union), "original_assertions_preserved": len(preserved), "hashes": hashes}, indent=2))
