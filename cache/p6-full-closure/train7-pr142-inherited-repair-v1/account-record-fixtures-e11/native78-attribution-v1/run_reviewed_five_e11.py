"""One Root-released native turn: four failed cases and one original-case observer."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-private-vault-migration-source"
Q = Path(__file__).resolve().parent
HEAD = "3b4bf09ff9fbe01a345848ddfd4907bfe3489a72"
LABEL = "ROOT142-FIXTURE5-3b4b"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout.decode("utf-8").strip()


pg = json.loads((Q / "PG_NATIVE78_3b4b_RECEIPT.json").read_text(encoding="utf-8"))
review = json.loads((Q / "ROOT_REVIEW_3B4B.json").read_text(encoding="utf-8"))
freeze = json.loads((Q / "SOURCE_FREEZE_E11.json").read_text(encoding="utf-8"))
proof = json.loads((Q / "SOURCE_PROOF_E11.json").read_text(encoding="utf-8"))
assert review["source"] == freeze["head"] == pg["before"]["head"] == git("rev-parse", "HEAD") == HEAD
assert not review["findings"] and review["status"] == "CLOSED0_FIXTURE_AND_OBSERVER_SOURCE_PREPARATION"
assert not git("status", "--porcelain")
assert pg["exit"] == 0 and pg["identity"] == "PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS"
assert sha(R / "_wf/claude-85437152/pregate.py") == pg["before"]["tool_sha256"]
assert sha(Q / "PG_NATIVE78_3b4b.log") == pg["log_sha256"]
assert sha(Q / "SOURCE_PROOF_E11.json") == freeze["source_proof_sha256"] == "f203016e7b61dad17cc2f9e78ec4790ad18fe258c0c61c30d9ecd90a9c54a89c"
assert sha(Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json") == "547338a13f5e54eb811a82c48d1e758758cc15cd39b9d8f27443e7adeac04ef9"
for path, digest in proof["source_files"].items():
    assert sha(W / path) == digest, path
for row in json.loads((Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json").read_text(encoding="utf-8")).values():
    assert sha(W / row["path"]) == row["file_sha256"], row["path"]
selectors = freeze["native_selectors"]
assert len(selectors) == len(set(selectors)) == 5
assert selectors[-1].endswith("::test_diagnostic_actual_signout_pending_refusal_origin")
assert not any("::test_actual_lifecycle_retires_only_its_pending_status_intent" in s for s in selectors)
for selector in selectors:
    file, name = selector.split("::")
    tree = ast.parse((W / file).read_text(encoding="utf-8"))
    assert sum(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body) == 1
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize" and n.args:
            names = ast.literal_eval(n.args[0])
            assert "request" not in ([s.strip() for s in names.split(",")] if isinstance(names, str) else names)
assert not (R / ".cache/integration/receipts" / (LABEL + ".json")).exists()
command = [sys.executable, "-I", str(R / "_wf/claude-85437152/run_with_receipt.py"), str(W), LABEL,
           "pytest", "--leg", "A", "--label", LABEL, "--", *selectors]
preflight = {"status": "RUNNING_ONE_ROOT_RELEASED_X86_SLOT", "head": HEAD, "label": LABEL,
             "review_sha256": sha(Q / "ROOT_REVIEW_3B4B.json"), "pregate_sha256": sha(Q / "PG_NATIVE78_3b4b_RECEIPT.json"),
             "current_tool": pg["before"]["tool_sha256"], "effective_base": pg["before"]["merge_base"],
             "printed_all_owner_affected_command": pg["printed_affected_command"], "command": command,
             "limits": "No -x before observer; no original fifth duplicate; no replay73+385; diagnostic only, original exception re-raised. No source/HEAD changes or product fix/whole phase/merge acceptance."}
(Q / "OFFICIAL_FIVE_PREFLIGHT_E11.json").write_bytes((json.dumps(preflight, indent=2) + "\n").encode("utf-8"))
raise SystemExit(subprocess.run(command, cwd=R).returncode)
