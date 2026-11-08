"""One Root-released current-source SYSTEM/native hardening turn."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-system-startup-recovery"
Q = Path(__file__).resolve().parent
HEAD = "759f8973e9f920387822632539803533bdd7251b"
LABEL = "SYSTEM-FUNCTIONAL-759f8973"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout.decode("utf-8").strip()


pg = json.loads((Q / "PG_FUNCTIONAL_759_RECEIPT.json").read_text(encoding="utf-8"))
assert pg["exit"] == 0 and pg["identity"] == "PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS"
assert git("rev-parse", "HEAD") == pg["before"]["head"] == HEAD
assert not git("status", "--porcelain")
assert sha(R / "_wf/claude-85437152/pregate.py") == pg["before"]["tool_sha256"]
assert sha(Q / "PG_FUNCTIONAL_759.log") == pg["log_sha256"]
assert pg["printed_affected_command"] and "159 affected paths" in (Q / "PG_FUNCTIONAL_759.log").read_text(encoding="utf-8")
assert not (R / ".cache/integration/receipts" / (LABEL + ".json")).exists()
fixture_review = Q / "INDEPENDENT_ROOT_FIXTURE_REVIEW.json"
review_bytes = fixture_review.read_bytes()
assert b"CLOSED0" in review_bytes
source_review = Q.parent / "INDEPENDENT_SYSTEM_ASYNC_REVIEW_E11.json"
assert sha(source_review) == "e1f5ec25a9051ddd4400656f2e213ed535c911186a506226a38ecbc318d0b2ae"
original = json.loads((Q.parent / "SOURCE_PROOF.json").read_text(encoding="utf-8"))
for path, pin in original["product_and_test_files"].items():
    if path.startswith("src/"):
        assert sha(W / path) == pin["after_sha256"], path
fixture = json.loads((Q / "FIXTURE_REPAIR_SOURCE_PROOF_E11.json").read_text(encoding="utf-8"))
test = "tests/unit/service/test_system_startup_recovery.py"
assert sha(W / test) == fixture["test_sha256"]
tree = ast.parse((W / test).read_text(encoding="utf-8"))
for selector in original["literal_selectors"]:
    file, name = selector.split("::")
    assert file == test
    assert sum(isinstance(n, ast.FunctionDef) and n.name == name.split("[")[0] for n in tree.body) == 1
for p in [W / test, *(W / "tests/hardening").rglob("test_*.py")]:
    for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize" and n.args:
            names = ast.literal_eval(n.args[0])
            assert "request" not in ([s.strip() for s in names.split(",")] if isinstance(names, str) else names)
command = [sys.executable, "-I", str(R / "_wf/claude-85437152/run_with_receipt.py"), str(W), LABEL,
           "pytest", "--leg", "A", "--label", LABEL, "--", "-x", test, "tests/hardening"]
preflight = {"head": HEAD, "label": LABEL, "status": "RUNNING_ONE_ROOT_RELEASED_X86_SLOT", "source_review": sha(source_review),
             "fixture_review_sha256": sha(fixture_review), "pregate_receipt_sha256": sha(Q / "PG_FUNCTIONAL_759_RECEIPT.json"),
             "pregate_tool": pg["before"]["tool_sha256"], "effective_base": pg["before"]["merge_base"],
             "printed_all_owner_affected_command": pg["printed_affected_command"], "command": command,
             "limits": "ONE exact7 cases+H1-H5, -x original first; no whole159/full/ARM/startup/default/phase acceptance. No source/HEAD mutations during run."}
(Q / "CURRENT_NATIVE_DISPATCH_PREFLIGHT_E11.json").write_bytes((json.dumps(preflight, indent=2) + "\n").encode("utf-8"))
raise SystemExit(subprocess.run(command, cwd=R).returncode)
