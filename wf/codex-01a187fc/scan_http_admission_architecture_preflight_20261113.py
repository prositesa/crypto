"""Host AST inventory of original frozen HTTP findings; never a gate."""
from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import importlib
import json
import subprocess
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-request-admission"
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
assert not E.exists()
E.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
source_commit = "0c8fe2b8d7433f820b4f48f3f1bb004495199514"
packet = json.loads((R / ".cache/p6-full-closure/early-portal-20261113/http-admission-author-v1/checkpoint-003-final-source-static/CHECKPOINT.json").read_bytes())
sources = {}
for name in ("src/trader_domain/portal_http_prelude.py", "src/trader_dash/security.py"):
    raw = subprocess.check_output(["git", "show", source_commit + ":" + name], cwd=R)
    assert sha(raw) == packet["files"][name]["sha256"]
    sources[name] = raw.decode("utf-8")
names = ["tests/__init__.py", "tests/architecture/__init__.py", "tests/architecture/rules/__init__.py",
         "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py", "tests/architecture/rules/sources.py"]
rules = {name: sha((W / name).read_bytes()) for name in names}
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
for name, source in sources.items():
    findings.extend(asdict(row) for row in scanner.scan_scope_law(ast.parse(source), name))
assert rules == {name: sha((W / name).read_bytes()) for name in rules}
result = {
    "status": "HOST_AST_FINDINGS_ONLY_NOT_LINUX_GATE_OR_ACCEPTANCE",
    "source_commit": source_commit,
    "source_qualification": "Original HTTP policy source5141 HISTORICAL_UNQUALIFIED; source under repair, frozen blobs used only for narrow architecture planning",
    "source": {name: sha(source.encode("utf-8")) for name, source in sources.items()},
    "scanner_helpers": rules, "findings": findings,
    "no_product_or_pytest_imports": True, "no_source_or_scanner_changes": True,
    "host_metadata_adapter": "Original two conftest path assignments only; actual Linux gates use original full conftest/scanner/source",
    "read_only_path_refusal": {"chunk": "8ecdc1", "cause": "Wrong rules directory inferred from summary; corrected by actual rg --files cc5455 before any edit", "effect": "NO_SOURCE_CHANGE"},
    "next": "Qualify corrected frozen HTTP source before exact Root-owned policy-data grant/context controls; unchanged scanner and all restricted grants",
}
(E / "FINDINGS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": result["status"], "findings": findings}, indent=2))
