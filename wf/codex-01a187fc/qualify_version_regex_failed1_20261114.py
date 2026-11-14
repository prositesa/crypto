"""Independent exact one-match-operand repair proof, no test execution."""
import ast
import copy
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-version-durable-status"
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "actual-failed1-qualified-preparation-v1"
E.mkdir(parents=True, exist_ok=False)
cp_path = V / "author-v1/actual-failed1-regex-repair-v1/checkpoint-001-final/CHECKPOINT.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(cp_path.read_bytes()) == "ad72594f7b0faa5a3e42c3f663599ba56eaf95a0a33cee71496d3527c5f18b94"
cp = json.loads(cp_path.read_text(encoding="utf-8"))
for path, pin in cp["sources29"].items():
    assert sha((W / path).read_bytes()) == pin
path = "tests/unit/domain/test_brain_records_installation.py"
old = subprocess.check_output(["git", "show", "3d0c2fac8a08bac672aa61fac272b682c0cc98ac:" + path], cwd=W).decode("utf-8")
tree = ast.parse((W / path).read_text(encoding="utf-8"))
function = next(node for node in tree.body if getattr(node, "name", None) == "test_retained_source_rechecks_strict_native_structure_and_relations")
assert sha(ast.dump(function.decorator_list[0]).encode("utf-8")) == "b9045e427e97a18e93e8dd321d73c7cfb8fafd8a0b76d2c95faf6db03459d541"
calls = [node for node in ast.walk(function) if isinstance(node, ast.Call) and ast.unparse(node.func) == "pytest.raises"]
assert len(calls) == 1 and [ast.unparse(arg) for arg in calls[0].args] == ["ValueError"]
match = next(key for key in calls[0].keywords if key.arg == "match")
assert ast.dump(match.value) == ast.dump(ast.parse('"historical observation publication relation differs" if (section, field, value) == ("row", "measured_mono_ns", 1001) else "installation"', mode="eval").body)
match.value = ast.Constant(value="installation")
assert ast.dump(tree) == ast.dump(ast.parse(old))
selector = path + "::test_retained_source_rechecks_strict_native_structure_and_relations[row-measured_mono_ns-1001]"
selectors = E / "SELECTORS.json"
selectors.write_text(json.dumps([selector], indent=2) + "\n", encoding="utf-8", newline="\n")
result = {
    "at": datetime.now(UTC).isoformat(), "status": "CLOSED0_SOURCE_ONLY_REGEX1",
    "source_head": "630893b1af1e4d9ecbb06c9d4fb40cf43fc5abc4", "tree": "83fad4352f395bc5391ca38bdf88c8a558f50f59", "tracked_count": 2546,
    "source_CP_sha256": sha(cp_path.read_bytes()), "all29pins_match": True, "other28_product_and_controls_fixed": cp["other28fixed"],
    "independent_whole_module_AST_inverse": "Only match operand replaced with original constant reproduces entire original AST; decorator/payload16/ValueError/all other branches exact",
    "specific_failed1_selector_sha256": sha(selectors.read_bytes()), "literal_case": ["row", "measured_mono_ns", 1001], "selected_cases": 1,
    "adapter_sha256": "23020550720bb2fc0fcf0e99bcf69d1d1c203a67cbbce9903f61fc2e037bf63b", "requires_fresh_original_PG": True,
    "old_actual": "e7f468 RED1FAIL152PASS and6f476 healthy1PASS remain source3d/separate; no aggregatewhole154 or originalpositive IDs invented",
    "runtime": "UNRUN", "native8_phase_acceptance": False,
}
assert sha((R / "_wf/codex-01a187fc/run_version_actual_failed1_bounded_20261114.py").read_bytes()) == result["adapter_sha256"]
out = V / "integrated-review-v1/ACTUAL_FAILED1_REGEX_REVIEW.json"
assert not out.exists()
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
(E / "QUALIFICATION.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"review_sha256": sha(out.read_bytes()), "selectors_sha256": sha(selectors.read_bytes()), "status": result["status"]}))
