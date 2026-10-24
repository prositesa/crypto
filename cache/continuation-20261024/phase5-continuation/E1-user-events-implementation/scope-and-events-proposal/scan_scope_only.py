"""Execute the existing architecture AST scanner only, never import production or pytest."""
import ast
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-proposal"
LABEL = "src/trader_domain/user_events.py"
source = (WT / LABEL).read_bytes()
before = hashlib.sha256(source).hexdigest()
sys.path.insert(0, str(WT))
from tests.architecture.rules.scope import scan_scope_law

findings = scan_scope_law(ast.parse(source.decode("utf-8")), LABEL)
rows = [{"path": f.path, "line": f.line, "rule": f.rule, "detail": f.detail} for f in findings]
loaded = {name: str(getattr(module, "__file__", "")) for name, module in sys.modules.items()
          if name == "trader" or name.startswith("trader.") or name.startswith("trader_")}
origins = {name: str(getattr(sys.modules[name], "__file__", "")) for name in (
    "tests.architecture.rules.scope", "tests.architecture.rules.sources",
    "tests.architecture.rules.imports", "tests.conftest",
)}
result = {
    "status": "ACTUAL_EXISTING_RULE_RAW_AST_SCAN_ONLY",
    "source": {"path": str(WT / LABEL), "sha256_before": before,
               "sha256_after": hashlib.sha256((WT / LABEL).read_bytes()).hexdigest()},
    "raw_findings": rows,
    "total_occurrences": len(rows),
    "unique_detail_counts": dict(Counter((r["rule"] + ": " + r["detail"]) for r in rows)),
    "checker_module_origins": origins,
    "checker_source_pins": {name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in origins.items()},
    "production_modules_loaded": loaded,
    "execution_boundaries": {"production_imports": len(loaded), "pytest_execution": 0, "native": 0,
                             "scanner_calls": 1, "source_edits": 0, "Git": 0},
    "note": "The checker imports its original tests.conftest to locate PROJECT_ROOT/register test profiles; no pytest collection, test function, or producer import was invoked.",
}
OUT.mkdir(parents=True, exist_ok=True)
path = OUT / "raw-scope-scan.json"
path.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "findings": rows, "production_modules_loaded": loaded,
                  "source_unchanged": before == result["source"]["sha256_after"]}))
