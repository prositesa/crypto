"""Host-only static AST findings; imports no product or pytest modules."""
from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import importlib
import json
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-pairing"
E = R / ".cache/p6-full-closure/early-portal-20261113/pairing-architecture-preflight-v1"
E.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
packet = json.loads((R / ".cache/p6-full-closure/early-portal-20261113/pairing-author-v1/checkpoint-002/CHECKPOINT.json").read_bytes())
before = {name: sha((W / name).read_bytes()) for name in packet["files"]}
assert before == {name: row["sha256"] for name, row in packet["files"].items()}
rule_names = [
    "tests/__init__.py", "tests/architecture/__init__.py", "tests/architecture/rules/__init__.py",
    "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py", "tests/architecture/rules/sources.py",
]
rules = {name: sha((W / name).read_bytes()) for name in rule_names}
sys.path.insert(0, str(W))
scanner = importlib.import_module("tests.architecture.rules.scope")
assert not any(name == "pytest" or name.startswith(("trader.", "trader_", "pytest.")) for name in sys.modules)
findings = []
for name in ("src/trader_domain/portal_pairing_wire.py", "src/trader_dash/pairing.py"):
    findings.extend(asdict(row) for row in scanner.scan_scope_law(ast.parse((W / name).read_text(encoding="utf-8")), name))
assert before == {name: sha((W / name).read_bytes()) for name in before}
assert rules == {name: sha((W / name).read_bytes()) for name in rules}
result = {
    "status": "HOST_STATIC_AST_FINDINGS_ONLY_NOT_LINUX_GATE_OR_ACCEPTANCE",
    "source": before, "scanner_helpers": rules, "findings": findings,
    "no_product_or_pytest_imports": True,
    "no_source_or_scanner_changes": True,
    "lookup_failures": [
        {"chunk": "d388cb", "cause": "Guessed scope_net.py and literal test_* argument absent/invalid", "effect": "READ_ONLY_NO_SOURCE_CHANGE"},
        {"chunk": "b9668a", "cause": "Unneeded guessed scan.py path absent", "effect": "READ_ONLY_NO_SOURCE_CHANGE"},
    ],
    "next": "Root adds only actual owned L12 individual finding grants and bounded invariant controls; unchanged scanner/restricted grants; required Linux gates remain.",
}
(E / "FINDINGS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": result["status"], "findings": findings}, indent=2))
