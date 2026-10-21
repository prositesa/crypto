"""Read-only AST/hash receipt; no product imports or test execution."""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
TEST = BASE / "test-candidates-v3/tests/unit/risk/test_engine_feasibility.py"
PATHS = (
    "src/trader/risk/engine.py",
    "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_verify.py",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    tree = ast.parse(TEST.read_text(encoding="utf-8"))
    cases = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        total = 1
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            if not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
                continue
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            total *= len(decorator.args[1].elts)
        cases[node.name] = total
    receipt = {
        "scope": "Unadopted historical ENTER minimum-query test candidate only; full R11 incomplete",
        "candidate_test": str(TEST.relative_to(ROOT)).replace("\\", "/"),
        "candidate_sha256": sha(TEST),
        "test_definitions": len(cases),
        "static_parameter_case_count": sum(cases.values()),
        "cases": cases,
        "candidate_source_pins": {
            path: sha(BASE / "candidates-v1" / path) for path in PATHS
        },
        "actual_source_pins_at_receipt": {path: sha(ROOT / path) for path in PATHS},
        "actual_new_test_exists": (ROOT / "tests/unit/risk/test_engine_feasibility.py").exists(),
        "observed_static_tool_outputs": {
            "mypy": {
                "status": "PASS",
                "stdout": "Success: no issues found in 4 source files\n",
                "origin": "Actual tool output; strict mypy static --shadow-file for three source candidates plus this test; no runtime monkeypatch/module preload/import/test execution",
            },
            "ruff_stdin": (HERE / "ruff-check.log").read_text(encoding="utf-8"),
            "format": (HERE / "ruff-format.log").read_text(encoding="utf-8"),
        },
        "financial_oracles": {
            "base": "50USD min_notional / 100USD own price => native q=.5; 1USD stop/unit => .5USD / 10000 equity",
            "market": "step .2 AND market_step .3 => least joint grid .6; separate .001 MARKET row distinguishes mark100 vs planned100.2 minimum filter",
            "limit": "50/101 rounded UP to .001 gives .496, not mark-based .5",
            "inverse": "q=1 native contract: BTC face100USD, ETH face10USD; no invented min_notional",
            "okx": "captured minSz=lotSz=.01 native contracts, cv=.01BTC/contract, ownprice100 => .01USD",
            "wrapped": "SHIB multiplier1000 identity, native q=.5 times ownprice100 =>50USD once",
            "net": "held +200USD; min SHORT50 leaves150 > tightened cap100; ordinary SHORT100 independently verifies at100",
            "cvar": "same BTC: coefficient .005*1.4*2.3378=.0163646; current200=>3.27292 > budget2.5, min hedged150=>2.45469 <2.5; max-add search forbidden in query",
        },
        "no_runtime_claim": True,
        "no_actual_source_or_tests_edited": True,
        "limitations": [
            "Preview source remains explicit historical injected fixture; no native 69/18P/current ENTRY/commit authority claim",
            "All expected economics are literal Fraction calculations or actual captured filter constants, not candidate calculator output",
            "sys.setprofile only observes ORIGINAL verifier successful return and actual candidate; it does not replace output",
            "No tests/imports/runtime executed; adoption requires root claim/sync, review and authoritative Linux verification",
        ],
    }
    original = BASE / "test-candidates-v1/tests/unit/risk/test_engine_feasibility.py"
    original_tree = ast.parse(original.read_text(encoding="utf-8"))
    old_defs = {
        node.name: ast.dump(node, include_attributes=False)
        for node in original_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    new_defs = {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    assert all(new_defs[name] == value for name, value in old_defs.items())
    receipt["preserved_v1"] = {
        "sha256": sha(original),
        "expected_sha256": "f0bca2bf4db15693abdece6eb2d6297cd69927579ffc2784bc3c2d622056effa",
        "all_original_function_class_AST_exact": True,
        "added_definitions": sorted(set(new_defs) - set(old_defs)),
        "new_controls": "Four caller dry_run False/True x genuine approved/rejected state cases. Public always stripped; internal policy/verdict/approval ID None follows actual source contract confirmed by root; no invented DRY or allocated ID.",
        "initial_v2_before_correction": {
            "path": "history-test-v2-before-policy-id-correction.py",
            "sha256": sha(BASE / "history-test-v2-before-policy-id-correction.py"),
            "note": "Unrun initial internal None assertions were temporarily changed to donor-ID inequality in v2 on root suggestion; root then read source and confirmed original None assertion correct. Final v3 restores stronger None assertions. v1/v2/initial bytes retained; no runtime failure or success claimed.",
        },
    }
    target = HERE / "test-candidate-review-01a15df5-v3.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target), "test_sha256": sha(TEST), "definitions": len(cases), "cases": sum(cases.values())}))


if __name__ == "__main__":
    main()
