"""One reviewed diagnostic rerun after the prior native job released its slot."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-private-vault-migration-source"
Q = Path(__file__).resolve().parent
HEAD = "6a7b771bcb8ac91d0c642a925f8c6f17a7b59189"
LABEL = "ROOT142-OBS-6a7b"
TEST = "tests/unit/service/test_brain_account_status.py"
NODE = "test_diagnostic_actual_signout_pending_refusal_origin"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout.decode("utf-8").strip()


pg = json.loads((Q / "PG_OBSERVER_6a7b_RECEIPT.json").read_text(encoding="utf-8"))
review = json.loads((Q / "ROOT_OBSERVER_REVIEW_6A7B.json").read_text(encoding="utf-8"))
proof = json.loads((Q / "OBSERVER_NOISE_SOURCE_PROOF_E11.json").read_text(encoding="utf-8"))
assert git("rev-parse", "HEAD") == review["source"] == pg["before"]["head"] == HEAD
assert not git("status", "--porcelain")
assert review["status"] == "CLOSED0_OBSERVER_EVENT_FILTER_ONLY" and not review["findings"]
assert pg["exit"] == 0 and pg["identity"] == "PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS"
assert sha(R / "_wf/claude-85437152/pregate.py") == pg["before"]["tool_sha256"]
assert sha(Q / "PG_OBSERVER_6a7b.log") == pg["log_sha256"]
assert sha(W / TEST) == proof["test_sha256"]
assert sha(Q / "OBSERVER_NOISE_SOURCE_PROOF_E11.json") == "9fd4991e0fafc1af9c76824612f0f393c5c71897159f88deba5d44dba10097f0"
assert sha(Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json") == proof["fixed_original13_code_map_sha256"]
for row in json.loads((Q / "DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json").read_text(encoding="utf-8")).values():
    assert sha(W / row["path"]) == row["file_sha256"]
tree = ast.parse((W / TEST).read_text(encoding="utf-8"))
assert sum(isinstance(n, ast.FunctionDef) and n.name == NODE for n in tree.body) == 1
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize" and n.args:
        names = ast.literal_eval(n.args[0])
        assert "request" not in ([s.strip() for s in names.split(",")] if isinstance(names, str) else names)
assert not (R / ".cache/integration/receipts" / (LABEL + ".json")).exists()
command = [sys.executable, "-I", str(R / "_wf/claude-85437152/run_with_receipt.py"), str(W), LABEL,
           "pytest", "--leg", "A", "--label", LABEL, "--", TEST + "::" + NODE]
preflight = {"status": "RUNNING_ONE_ROOT_RELEASED_SLOT_AFTER_SYSTEM_TERMINAL", "head": HEAD,
             "command": command, "review_sha256": sha(Q / "ROOT_OBSERVER_REVIEW_6A7B.json"),
             "current_pg_sha256": sha(Q / "PG_OBSERVER_6a7b_RECEIPT.json"),
             "printed_all_owner_affected_command": pg["printed_affected_command"],
             "scope": "ONLY original-case diagnostic once; no4PASS/73/385 replay, no product fix; previousoverflow remainsUNKNOWN; cause only if no overflow + actual fixed-frame events identify predicate."}
(Q / "OBSERVER_ONLY_NATIVE_PREFLIGHT_E11.json").write_bytes((json.dumps(preflight, indent=2) + "\n").encode("utf-8"))
raise SystemExit(subprocess.run(command, cwd=R).returncode)
