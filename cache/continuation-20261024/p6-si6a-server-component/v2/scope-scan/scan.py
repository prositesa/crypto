"""Direct read-only invocation of the existing scope-law scanner, never pytest."""

import ast
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORKTREE = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-si6a-server-component/v2/scope-scan"
READY = OUT.parent / "source-ready.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


sys.dont_write_bytecode = True
ready = json.loads(READY.read_text(encoding="utf-8"))
expected = ready["owned4_pins"]
before = {relative: sha(WORKTREE / relative) for relative in expected}
assert before == expected
sys.path.insert(0, str(WORKTREE))
from tests.architecture.rules.scope import scan_scope_law  # noqa: E402

assert not any(name == "trader_safebox" or name.startswith("trader_safebox.") for name in sys.modules)
paths = [
    "src/trader_safebox/attestd/server.py",
    "src/trader_safebox/attestd/slots.py",
]
results = []
for relative in paths:
    source = (WORKTREE / relative).read_bytes()
    findings = scan_scope_law(ast.parse(source, filename=relative), relative)
    results.append({"path": relative, "sha256": hashlib.sha256(source).hexdigest(), "findings": [asdict(item) for item in findings]})
origins = {}
for name, module in tuple(sys.modules.items()):
    origin = getattr(module, "__file__", None)
    if name.startswith("tests.") and origin:
        resolved = Path(origin).resolve()
        assert resolved.is_relative_to(WORKTREE)
        origins[name] = {"path": str(resolved), "sha256": sha(resolved)}
assert not any(name.startswith(("trader.", "trader_domain", "trader_harness", "trader_safebox")) for name in sys.modules)
after = {relative: sha(WORKTREE / relative) for relative in expected}
assert before == after
patch = OUT.parent / "bounded-close.patch"
receipt = {
    "status": "DIRECT_SCOPE_SCAN_COMPLETE_SOURCE4_UNCHANGED",
    "scanner": "tests.architecture.rules.scope.scan_scope_law(ast.Module, label: str) -> list[Violation]",
    "scanner_origins": origins,
    "interpreter": sys.executable,
    "python": sys.version,
    "source_ready": {"path": str(READY), "sha256": sha(READY)},
    "source4_before": before,
    "source4_after": after,
    "results": results,
    "finding_count": sum(len(item["findings"]) for item in results),
    "repair_patch": {"path": str(patch), "sha256": sha(patch)},
    "pytest_invocations": 0,
    "production_module_imports": [],
    "source_or_grants_or_metadata_edits": 0,
    "acceptance": "Raw scanner findings only; no grant application or capability approval.",
}
destination = OUT / "receipt.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(destination), "sha256": sha(destination), "results": results, "repair_patch": receipt["repair_patch"]}, indent=2))
