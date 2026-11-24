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
EXPECTED = "ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed"
OLD = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"
NEW = "314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157"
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
driver = ROOT / "_wf/codex-01a20b61/check_historical_pin_tool_v4.py"
driver_raw = driver.read_bytes()
driver_ast = ast.parse(driver_raw)
calls = [node.value for node in driver_ast.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "scan_case"]
assert len(calls) == 12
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
(OUT / "FINITE_CONSUMER_314032.full-index.patch").write_bytes(patch)
(OUT / "FINITE_CONSUMER_314032.inverse.patch").write_bytes(inverse)
checking = dict(environment, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", old_tree, env=checking)
git("apply", "--cached", "--check", "-", env=checking, data=patch)
git("apply", "--cached", "-", env=checking, data=patch)
assert git("rev-parse", ":" + PATH, env=checking).decode().strip() == after_blob
git("apply", "--cached", "--check", "-", env=checking, data=inverse)
git("apply", "--cached", "-", env=checking, data=inverse)
assert git("write-tree", env=checking).decode().strip() == old_tree
proof = {"format": "p7.future-finite-consumer-policy-preparation.v1", "status": "CACHE_ONLY_NOT_APPROVED_NOT_INSTALLED", "path": PATH, "before_sha256": EXPECTED, "candidate_sha256": hashlib.sha256(candidate).hexdigest(), "before_blob": before_blob, "candidate_blob": after_blob, "patch_sha256": hashlib.sha256(patch).hexdigest(), "inverse_sha256": hashlib.sha256(inverse).hexdigest(), "old_consumer_sha256": OLD, "proposed_consumer_sha256": NEW, "only_one_digest_changed_raw_inverse_exact": True, "all_other_AST_and_bytes_held": True, "predicates_history80573_8bcc_once_per_job_and_current_guards_held": True, "private_index_apply_blob_inverse": "PASS_STATIC_ONLY", "existing_C12_driver": str(driver), "existing_C12_driver_sha256": hashlib.sha256(driver_raw).hexdigest(), "existing_C12_cases": controls, "old_E367_negative_supported_by_existing_scan_case_raw_argument": True, "old_E367_expected": {"stale_failures": 2, "archival_notes": 0, "history_reads": 0, "raw_scan_reads": 1}, "new_consumer_actual_source_approved": False, "prerequisite": "Actual adoptedDCD source must receive same privileged review CLOSED0 before any shared tool rebind; tool owner then controls/review and official qualification", "actual_shared_tool_modified": False, "controls_or_tests_or_review_executed": False, "source_custody_adoption_or_SSH": False}
report_path = ROOT / ".cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent/ACTUAL-TOOL-CONTROLS.json"
report_raw = report_path.read_bytes()
report = json.loads(report_raw)
assert report["tool_sha256"] == EXPECTED and report["consumer_sha256"] == OLD
assert len(report["cases"]) == 12 and all(row["status"] == "PASS" for row in report["cases"])
proof["existing_C12_result_path"] = str(report_path)
proof["existing_C12_result_sha256"] = hashlib.sha256(report_raw).hexdigest()
proof["existing_C12_result_scope"] = "Previous ee47/4d686 only; not a result for this candidate"
proof["proposed_actual_source_head"] = "dcd66fa6561e22b641e307cc4d10576fff30549a"
proof["old_E367_source_head"] = "e36773bbba3a79642f21e4544bee3b059f586bd0"
proof["source_review_state"] = "PENDING_SAME_PRIVILEGED_ACTUAL_SOURCE_CLOSED0"
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"candidate_tool_sha256": proof["candidate_sha256"], "patch_sha256": proof["patch_sha256"], "inverse_sha256": proof["inverse_sha256"], "proof_sha256": hashlib.sha256((OUT / "PROOF.json").read_bytes()).hexdigest(), "existing_control_cases": len(controls), "actual_tool_unchanged_sha256": hashlib.sha256((ROOT / PATH).read_bytes()).hexdigest()}, indent=2))
