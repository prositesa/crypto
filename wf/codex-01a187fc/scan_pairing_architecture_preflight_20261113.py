"""Host-only static AST findings; imports no product or pytest modules."""
from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import importlib
import json
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-pairing"
E = R / ".cache/p6-full-closure/early-portal-20261113/pairing-architecture-preflight-v1"
E.mkdir(exist_ok=True)
assert not (E / "FINDINGS.json").exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
packet = json.loads((R / ".cache/p6-full-closure/early-portal-20261113/pairing-author-v1/checkpoint-002/CHECKPOINT.json").read_bytes())
before = {name: sha((W / name).read_bytes()) for name in packet["files"]}
assert before == {name: row["sha256"] for name, row in packet["files"].items()}
rule_names = [
    "tests/__init__.py", "tests/architecture/__init__.py", "tests/architecture/rules/__init__.py",
    "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py", "tests/architecture/rules/sources.py",
]
rules = {name: sha((W / name).read_bytes()) for name in rule_names}
conftest = W / "tests/conftest.py"
root_nodes = [
    node for node in ast.parse(conftest.read_text(encoding="utf-8")).body
    if isinstance(node, ast.Assign) and len(node.targets) == 1
    and isinstance(node.targets[0], ast.Name) and node.targets[0].id in {"TESTS_ROOT", "PROJECT_ROOT"}
]
assert len(root_nodes) == 2
root_namespace = {"Path": Path, "__file__": str(conftest)}
exec(compile(ast.Module(body=root_nodes, type_ignores=[]), str(conftest), "exec"), root_namespace)
assert root_namespace["PROJECT_ROOT"] == W
root_data = ModuleType("tests.conftest")
root_data.PROJECT_ROOT = root_namespace["PROJECT_ROOT"]
sys.modules["tests.conftest"] = root_data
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
    "host_metadata_adapter": {
        "qualification": "NOT A GATE; original two conftest path assignments supply only actual PROJECT_ROOT, no pytest fixture import or product execution",
        "conftest_sha256": sha(conftest.read_bytes()),
        "path_assignment_AST": [ast.dump(node, include_attributes=False) for node in root_nodes],
        "required_later_gate": "Actual Linux tests use the real unmodified conftest, scanner and source",
    },
    "lookup_failures": [
        {"chunk": "d388cb", "cause": "Guessed scope_net.py and literal test_* argument absent/invalid", "effect": "READ_ONLY_NO_SOURCE_CHANGE"},
        {"chunk": "b9668a", "cause": "Unneeded guessed scan.py path absent", "effect": "READ_ONLY_NO_SOURCE_CHANGE"},
    ],
    "next": "Root adds only actual owned L12 individual finding grants and bounded invariant controls; unchanged scanner/restricted grants; required Linux gates remain.",
}
(E / "FINDINGS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": result["status"], "findings": findings}, indent=2))
