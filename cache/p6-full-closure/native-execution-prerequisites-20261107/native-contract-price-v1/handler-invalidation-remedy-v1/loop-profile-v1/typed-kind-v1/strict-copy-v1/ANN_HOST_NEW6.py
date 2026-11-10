"""New Field guards only; do not import tests or rerun old copy-count cases."""
import ast
import hashlib
import json
import sys
from pathlib import Path

w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-checked-market-copy")
q = Path(__file__).parent
source_path = w / "src/trader_domain/market_source.py"
test_path = w / "tests/unit/domain/test_checked_market_copy.py"
source_before, test_before = source_path.read_bytes(), test_path.read_bytes()
tree = ast.parse(test_before.decode("utf-8"))
sys.path.insert(0, str(w / "src"))
# Extract only the two existing DATA builders and their precise original imports.
# No test module, pytest or conftest is imported/executed.
imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module in {
    "decimal", "pathlib", "trader.adapters.binance.parse_market_rest",
    "trader_domain.contract_family", "trader_domain.market_models",
    "trader_domain.market_source", "trader_domain.venues",
}]
helpers = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {"_instrument", "_schedule"}]
assert len(helpers) == 2
cold = next(n.value.value for n in tree.body if isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "_COLD_DEFINITION")
cold_tree = ast.parse(cold)
removed = [n for n in cold_tree.body if isinstance(n, ast.ImportFrom)
           and n.module == "tests.unit.domain.test_checked_market_copy"]
assert len(removed) == 1 and {n.name for n in removed[0].names} == {"_instrument", "_schedule"}
cold_tree.body.remove(removed[0])
compiled = compile(cold_tree, "<actual-cold-Field-subject>", "exec")
checks = []
argv = sys.argv
try:
    for subject in ("instrument", "schedule"):
        for damage in ("annotator_alias", "annotator_code", "annotation_cache_clear"):
            home = {"__name__": "checked_Field_host", "ROOT": w, "json": json}
            exec(compile(ast.Module(body=[*imports, *helpers], type_ignores=[]),
                         "<original-DATA-helpers-only>", "exec"), home)
            sys.argv = ["Field-host", str(w), subject, damage]
            exec(compiled, home)
            assert home["calls"] == []
            assert home["copied"] == home["value"] and home["copied"] is not home["value"]
            checks.append({"subject": subject, "damage": damage, "donor_calls": 0,
                           "actual_original_refusal_and_restoration": True})
finally:
    sys.argv = argv
assert not any(n == "tests" or n.startswith("tests.") for n in sys.modules)
assert source_path.read_bytes() == source_before and test_path.read_bytes() == test_before
result = {
    "grade": "HOST_ORIGINAL_FAILED_ANNOTATION_TWO_ONLY_NOT_NATIVE",
    "python": sys.version, "checks": checks,
    "source_sha256": hashlib.sha256(source_before).hexdigest(),
    "test_sha256": hashlib.sha256(test_before).hexdigest(),
    "source_test_held": True,
    "extraction": "Actual original cold program AST; removed ONLY test-module helper import, injected ONLY original two DATA builders and their original parser/Domain imports. No modified subject branch/assertion.",
    "old_seven": "NOT rerun; old HOST7+7 baseline/remedy and strict6 retained separately",
    "native": "Successor43UNRUN; actualold35PASS2FAIL retained; no pytest/native/ARM/performance/ENTRY acceptance",
}
p = q / "ANN_HOST_NEW6.json"
p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
print("Actual annotation controls donor0+original restoration; no tests/conftest import; source/test held")
