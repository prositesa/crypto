"""CACHE-only one-digest proposal; never imports/executes shared pre-gate or controls."""

import ast
import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
PATH = "_wf/claude-85437152/pregate.py"
EXPECTED = "43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247"
OLD = "72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b"
NEW = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"
raw = (ROOT / PATH).read_bytes()
assert hashlib.sha256(raw).hexdigest() == EXPECTED
needle = ('ARCHIVED_PIN_CONSUMER_SHA = "' + OLD + '"').encode()
replacement = ('ARCHIVED_PIN_CONSUMER_SHA = "' + NEW + '"').encode()
assert raw.count(needle) == raw.count(OLD.encode()) == 1
candidate = raw.replace(needle, replacement)
assert candidate.replace(replacement, needle) == raw
old_ast, new_ast = ast.parse(raw), ast.parse(candidate)
normalized = copy.deepcopy(new_ast)
changed = next(node for node in normalized.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "ARCHIVED_PIN_CONSUMER_SHA" for target in node.targets))
assert ast.literal_eval(changed.value) == NEW
changed.value = ast.Constant(value=OLD)
assert ast.dump(normalized, include_attributes=False) == ast.dump(old_ast, include_attributes=False)
for name, data in (("pregate-before.py", raw), ("pregate-after.py", candidate)):
    (OUT / name).write_bytes(data)
driver = ROOT / "_wf/codex-01a20b61/check_historical_pin_tool_v3.py"
driver_raw = driver.read_bytes()
driver_ast = ast.parse(driver_raw)
calls = [node.value for node in driver_ast.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "scan_case"]
assert len(calls) == 11
controls = []
for call in calls:
    values = {keyword.arg: ast.literal_eval(keyword.value) for keyword in call.keywords if keyword.arg in {"failures", "notes", "reads"}}
    controls.append({"name": ast.literal_eval(call.args[0]), "source_line": call.lineno, "expected_stale_failures": values.get("failures", 0), "expected_archival_notes": values.get("notes", 2), "expected_history_reads": values.get("reads", 2), "expected_raw_scan_reads": 1})
def git(*args, env=None, data=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=data, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout
common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
environment = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", "--empty", env=environment)
before_blob = git("hash-object", "-w", "--stdin", env=environment, data=raw).decode().strip()
git("update-index", "--add", "--cacheinfo", "100644," + before_blob + "," + PATH, env=environment)
old_tree = git("write-tree", env=environment).decode().strip()
after_blob = git("hash-object", "-w", "--stdin", env=environment, data=candidate).decode().strip()
git("update-index", "--cacheinfo", "100644," + after_blob + "," + PATH, env=environment)
patch = git("diff", "--cached", "--full-index", old_tree, "--", env=environment)
inverse = git("diff", "--cached", "--full-index", "-R", old_tree, "--", env=environment)
(OUT / "FINITE_CONSUMER_4D686.full-index.patch").write_bytes(patch)
(OUT / "FINITE_CONSUMER_4D686.inverse.patch").write_bytes(inverse)
checking = dict(environment, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", old_tree, env=checking)
git("apply", "--cached", "--check", "-", env=checking, data=patch)
git("apply", "--cached", "-", env=checking, data=patch)
assert git("rev-parse", ":" + PATH, env=checking).decode().strip() == after_blob
git("apply", "--cached", "--check", "-", env=checking, data=inverse)
git("apply", "--cached", "-", env=checking, data=inverse)
assert git("write-tree", env=checking).decode().strip() == old_tree
proof = {"format": "p7.future-finite-consumer-policy-preparation.v1", "status": "CACHE_ONLY_NOT_APPROVED_NOT_INSTALLED", "path": PATH, "before_sha256": EXPECTED, "candidate_sha256": hashlib.sha256(candidate).hexdigest(), "before_blob": before_blob, "candidate_blob": after_blob, "patch_sha256": hashlib.sha256(patch).hexdigest(), "inverse_sha256": hashlib.sha256(inverse).hexdigest(), "old_consumer_sha256": OLD, "proposed_consumer_sha256": NEW, "only_one_digest_changed_raw_inverse_exact": True, "all_other_AST_and_bytes_held": True, "predicates_history80573_8bcc_once_per_job_and_current_guards_held": True, "private_index_apply_blob_inverse": "PASS_STATIC_ONLY", "existing_C11_driver": str(driver), "existing_C11_driver_sha256": hashlib.sha256(driver_raw).hexdigest(), "existing_C11_cases": controls, "old_cc65_negative_supported_by_existing_scan_case_raw_argument": True, "old_cc65_expected": {"stale_failures": 2, "archival_notes": 0, "history_reads": 0, "raw_scan_reads": 1}, "new_consumer_actual_source_approved": False, "prerequisite": "Actual adopted4D686 source must receive same privileged review CLOSED0 before any shared tool rebind; tool owner then controls/review and official qualification", "actual_shared_tool_modified": False, "controls_or_tests_or_review_executed": False, "source_custody_adoption_or_SSH": False}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"candidate_tool_sha256": proof["candidate_sha256"], "patch_sha256": proof["patch_sha256"], "inverse_sha256": proof["inverse_sha256"], "proof_sha256": hashlib.sha256((OUT / "PROOF.json").read_bytes()).hexdigest(), "existing_control_cases": len(controls), "actual_tool_unchanged_sha256": hashlib.sha256((ROOT / PATH).read_bytes()).hexdigest()}, indent=2))
