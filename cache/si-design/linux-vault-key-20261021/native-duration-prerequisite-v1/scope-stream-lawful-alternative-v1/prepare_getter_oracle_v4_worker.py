"""Preserve completed RED and prepare the single new-test oracle correction only."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
LOGICAL = "tests/unit/boundary/test_scope_rule.py"
RULE = "tests/architecture/rules/scope.py"
CASE = "test_native_empty_bypass_retains_getter_donation_before_predicate"
RUN = ROOT / ".cache/linux-gate/R11-SCOPE-NATIVE-EMPTY-FOCUS/run-0001"
V4 = HERE / "getter-oracle-v4"
V4.mkdir(exist_ok=False)


def pin(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def save(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


summary_path = RUN / "summary.json"
raw_path = RUN / "pytest-B.log"
summary = json.loads(summary_path.read_bytes())
raw = raw_path.read_bytes()
markers = [line for line in raw.decode("utf-8").splitlines() if line.startswith("LINUX-GATE-RESULT ")]
if not markers:
    raise RuntimeError("completed focus has no result")
result = json.loads(markers[-1].removeprefix("LINUX-GATE-RESULT "))
if any(summary.get(key) != value for key, value in result.items()):
    raise RuntimeError("summary/raw result mismatch")
report = result["steps"]["pytest-B"]["report"]
failure = report["failures"]
if summary["verdict"] != "RED" or report["exit_status"] != 1 or report["outcomes"] != {"failed": 1, "passed": 831} or report["deselected"] or report["skips"] or len(failure) != 1 or failure[0]["id"] != LOGICAL + "::" + CASE:
    raise RuntimeError("unexpected completed RED")

v3 = HERE / "candidate" / LOGICAL
v3_raw = v3.read_bytes()
if hashlib.sha256(v3_raw).hexdigest() != "67290397aab868d489d84a9190519ce4cf42ee8b47d1e756a9d81d939655fc16":
    raise RuntimeError("frozen v3 test drift")
preserved = V4 / "preimage-v3" / LOGICAL
save(preserved, v3_raw)
old = '    assert current_events == old_events == ["id-getter", ("search", "listen_key")]'
comment = '    # Three ast.walk passes read Name.id; _identifiers performs the fourth read.\n'
new = '    assert current_events == old_events == ["id-getter"] * 4 + [("search", "listen_key")]'
text = v3_raw.decode("utf-8")
if text.count(old) != 1:
    raise RuntimeError("single oracle patch anchor mismatch")
v4_raw = text.replace(old, comment + new).encode()
if v4_raw.decode().replace(comment + new, old).encode() != v3_raw:
    raise RuntimeError("whole raw inverse failed")
candidate = V4 / "candidate" / LOGICAL
save(candidate, v4_raw)
old_tree, new_tree = ast.parse(v3_raw), ast.parse(v4_raw)
old_function = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == CASE)
new_function = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == CASE)
old_assert = next(n for n in ast.walk(old_function) if isinstance(n, ast.Assert) and ast.get_source_segment(text, n) == old.strip())
new_assert = next(n for n in ast.walk(new_function) if isinstance(n, ast.Assert) and ast.get_source_segment(v4_raw.decode(), n) == new.strip())
if not isinstance(old_assert.test, ast.Compare) or not isinstance(new_assert.test, ast.Compare):
    raise RuntimeError("assertion shape mismatch")
new_assert.test.comparators[-1] = old_assert.test.comparators[-1]
if ast.dump(new_tree) != ast.dump(old_tree):
    raise RuntimeError("whole module inverse AST mismatch")

diagnosis = {
    "status": "COMPLETED_FOCUS_RED_PRESERVED_NEW_TEST_ORACLE_ONLY",
    "author_disclosure": "Candidate/source-test author; this is a source-pinned diagnosis, not the different execution peer.",
    "completed_evidence": [pin(summary_path), pin(raw_path)],
    "head": summary["head"], "outcomes": report["outcomes"], "deselected": report["deselected"], "skips": report["skips"],
    "failure": failure[0],
    "observed_first_oracle": "current == old passed. The failing chained extra expectation is one getter; actual reference/candidate trace is four id-getter events followed by the one search event.",
    "source_explanation": "_docstring_ids, folded_children and the main loop each use one ast.walk. Walking a Name reads its id field through ast.iter_fields even though the string is not a child AST. The unchanged _identifiers getattr reads id once again before predicate evaluation. No product getter increase was observed between reference and candidate.",
    "limits": "Normal report counts and failure/raw are checked; no all-passed-ID/three-phase/XML proof or timeout/performance-cause claim. Original run stays RED831/1. No rerun performed here.",
}
diagnosis_path = V4 / "completed-RED-source-diagnosis-worker-v4.json"
save(diagnosis_path, (json.dumps(diagnosis, indent=2) + "\n").encode())

statics = V4 / "statics-run0001"
statics.mkdir()
commands = [
    ("ruff-all", [str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--no-cache", "--stdin-filename", LOGICAL, "-"], v4_raw),
    ("ruff-format", [str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--check", "--stdin-filename", LOGICAL, "-"], v4_raw),
    ("strict-mypy", [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--no-incremental", "--cache-dir", str(statics / "mypy-cache"), "--follow-imports=silent", "--shadow-file", LOGICAL, str(candidate), LOGICAL], None),
]
records = []
for name, command, data in commands:
    done = subprocess.run(command, input=data, capture_output=True, check=False)
    for suffix, output in (("stdout", done.stdout), ("stderr", done.stderr)):
        save(statics / f"{name}.{suffix}.txt", output)
    records.append({"name": name, "command": command, "exit_code": done.returncode, "input_sha256": hashlib.sha256(data).hexdigest() if data is not None else None, "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(done.stderr).hexdigest()})
receipt_path = statics / "receipt.json"
save(receipt_path, (json.dumps({"checks": records, "candidate": pin(candidate), "product_imports_or_functional_jobs": 0, "strict_scope": "one selected test module, imported module diagnostics silent"}, indent=2) + "\n").encode())
if any(record["exit_code"] != 0 for record in records):
    print(json.dumps({"status": "STATIC_RED_PRESERVED", "receipt": pin(receipt_path)}))
    raise SystemExit(1)

proof = {
    "status": "CACHE_TEST_ORACLE_V4_SOURCE_STATIC_CLEAR_FUNCTIONAL_UNEXECUTED",
    "candidate": pin(candidate), "v3_preimage": pin(preserved), "production_rule_unchanged": pin(HERE / "candidate" / RULE),
    "completed_RED_diagnosis": pin(diagnosis_path), "completed_RED_kept_RED": True,
    "source_delta": "Only new getter-test expected trace constant becomes four getters plus search; one explanatory comment. Both current==old and current_events==old_events comparisons, final finding assertion and all other assertions remain.",
    "whole_file_raw_inverse_exact": True, "whole_module_AST_inverse_exact_after_replacing_only_last_comparator_of_one_assert": True,
    "other_source_functions_tests_decorators_assertions_unchanged": True,
    "source5_and_prior_static_runtime_not_recredited": True,
    "statics": pin(receipt_path), "functional_executions": 0,
    "next_review_only": "Root/different peer review, then root may adopt this test alone under the existing claim and release one normal failed-case B run. Root owns the later whole gate. No831 rerun or automatic832PASS claim.",
}
proof_path = V4 / "source-static-inverse-proof-worker-v4.json"
save(proof_path, (json.dumps(proof, indent=2) + "\n").encode())
evidence = [candidate, preserved, summary_path, raw_path, diagnosis_path, proof_path, receipt_path, HERE / "final-source-static-packet-worker-v3.json", HERE / "root-source-review-v3.json", HERE / "independent-source-peer-r11-v3.json", Path(__file__).resolve()]
evidence += [path for path in statics.glob("*.txt")]
manifest = V4 / "evidence-pins-worker-v4.json"
save(manifest, (json.dumps({"pins": [pin(path) for path in evidence]}, indent=2) + "\n").encode())
packet = {"status": proof["status"], "candidate_test": pin(candidate), "production_rule": proof["production_rule_unchanged"], "proof": pin(proof_path), "evidence_manifest": pin(manifest), "evidence_count": len(evidence), "new_functional_runtime": False, "actual_shared_or_git_writes": False}
packet_path = V4 / "source-static-packet-worker-v4.json"
save(packet_path, (json.dumps(packet, indent=2) + "\n").encode())
print(json.dumps({"packet": pin(packet_path), "candidate": pin(candidate), "all3statics0": True}))
