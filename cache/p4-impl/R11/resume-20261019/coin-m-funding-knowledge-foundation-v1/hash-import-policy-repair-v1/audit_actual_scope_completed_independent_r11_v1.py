"""Completed normal-CLI source/raw/union audit. No product imports or tests."""
import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

H = Path(__file__).resolve().parent
ROOT = H.parents[5]
assert ROOT.name == "CRYPTO"
F = H.parent
REL = "tests/unit/binance_read/test_scope_law.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *a], cwd=ROOT).decode().strip()
FP = H / "actual-scope-before-root-v1.json"
HP = H / "actual-scope-host-result-root-v1.json"
assert sha(FP) == "40bf7a204840e2471f447e957fe7d7ab02a7ffd3f9d6b9789d686cfb47f36a98"
assert sha(HP) == "fa9e24cd40f774b511c83c72c1d9b286d9746465d9e9242c31a2ce34e41ecf99"
freeze, host = read(FP), read(HP)
assert host["exit"] == 0 and host["source982_SAME2_whole983_HEAD_origin_status_exact"] is True
assert host["freeze_sha256"] == sha(FP) and host["command"] == freeze["command"]
pins = freeze["expected982_pins"]
assert len(pins) == 982 and len(freeze["same2_pins"]) == 2
assert set(freeze["hash_only_extras"]) == {".claude/settings.local.json"}
observer = F.parent / "native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(observer) == "e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory = runpy.run_path(str(observer), run_name="metadata_only")["inventory"]


def stable():
    assert all(sha(ROOT / p) == value for p, value in pins.items())
    assert all(sha(Path(p)) == value for p, value in freeze["same2_pins"].items())
    assert all(sha(ROOT / p) == value for p, value in freeze["hash_only_extras"].items())
    assert inventory() == set(pins) | set(freeze["hash_only_extras"])
    assert len(inventory()) == 983
    assert set(git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()) == set(pins)
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["head"] == "9115f5052b7eb2e2e92ac734791934b1d320d35d"
    assert git("branch", "--show-current") == "main"
    assert git("status", "--porcelain") == freeze["status"] == "M " + REL
    assert git("diff", "--name-only") == REL
    assert not git("diff", "--cached", "--name-only")


stable()
for p, value in freeze["source_review_pins"].items():
    assert sha(H / p) == value
claim = F / "hash-policy-one-actual-pre-adoption-claim-root-v1.json"
assert sha(claim) == freeze["claim_sha256"] == "64af59908add2b573f4e92abd5193d51f4c54f3c6a6e805b78a42844ea5fff6d"
packet = read(H / "source-static-packet-linux-01a16039-v1.json")
assert pins[REL] == sha(H / "candidate" / REL) == sha(H / "frozen-candidate" / REL) == packet["candidate_sha256"] == "ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72"
assert sha(H / "preimage" / REL) == packet["original_sha256"]
old_tree = ast.parse((H / "preimage" / REL).read_bytes())
new_tree = ast.parse((ROOT / REL).read_bytes())
old_names = {n.name for n in old_tree.body if isinstance(n, ast.FunctionDef)}
new_names = {n.name for n in new_tree.body if isinstance(n, ast.FunctionDef)} - old_names
assert len(new_names) == 6
restored = copy.deepcopy(new_tree)
restored.body = [n for n in restored.body if not (isinstance(n, ast.FunctionDef) and n.name in new_names)]
function = next(n for n in restored.body if isinstance(n, ast.FunctionDef) and n.name == "test_the_package_imports_nothing_outside_its_allow_list")
comparison = function.body[-1].test
assert ast.dump(comparison.comparators[0], include_attributes=False) == ast.dump(ast.parse("allowed_import_roots_for_source(path, source)", mode="eval").body, include_attributes=False)
comparison.comparators[0] = ast.Name(id="ALLOWED_IMPORT_ROOTS", ctx=ast.Load())
assert ast.dump(restored, include_attributes=False) == ast.dump(old_tree, include_attributes=False)
assert sha(ROOT / "scripts/linux_gate.py") == "314d7a54d0ac41793e4ded2a8e54b7527b389dfec9262c6a77f9f51da75fc4b8"
assert sha(ROOT / "scripts/linux_ledger.json") == freeze["ledger_sha256"] == "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
run = ROOT / ".cache/linux-gate/R11-FUNDING-HASH-POLICY/run-0001"
raw_path = run / "pytest-B.log"
raw = raw_path.read_text(encoding="utf-8")
payloads = [json.loads(line.split(" ", 1)[1]) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(payloads) == 1
result = payloads[0]
summary = read(run / "summary.json")
assert all(summary[k] == v for k, v in result.items())
assert summary["label"] == freeze["label"] == "R11-FUNDING-HASH-POLICY" and summary["head"] == freeze["head"]
assert summary["verdict"] == "GREEN" and summary["findings"] == []
assert "image" not in summary and "run" not in summary
assert result["python"] == "3.14.8" and result["machine"] == "x86_64"
steps = result["steps"]
assert set(steps) == {"snapshot", "install", "pytest-B"}
assert all(row["exit"] == 0 for row in steps.values())
assert steps["snapshot"]["files"] == 983 and steps["snapshot"]["skipped"] == 0
report = steps["pytest-B"]["report"]
assert report == {"exit_status": 0, "outcomes": {"passed": 167}, "deselected": 0, "failures": [], "skips": {}}
passed = re.findall(r"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED\s+\[\s*\d+%\]", raw, re.MULTILINE)
assert len(passed) == len(set(passed)) == 167
assert all(n.startswith(REL + "::") for n in passed)
assert not re.findall(r"^tests/.+? (?:FAILED|ERROR|SKIPPED|XFAILED|XPASSED)\s+\[", raw, re.MULTILINE)
assert "collecting ... collected 167 items" in raw and "167 passed in " in raw
assert "rootdir: /work" in raw and "configfile: pyproject.toml" in raw and "pytest-9.1.1" in raw and "hypothesis-6.168.5" in raw
assert freeze["command"] == ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--label", freeze["label"], "--leg", "B", "--", "--tb=line", "-vv", REL]
headers = [line for line in raw.splitlines() if line.startswith("===== ")]
assert headers == ["===== snapshot", "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work", "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line -vv " + REL]
assert (H / "actual-scope-host.stderr.txt").read_bytes() == b""
stdout = (H / "actual-scope-host.stdout.txt").read_text(encoding="utf-8")
assert [json.loads(line.split(" ", 1)[1]) for line in stdout.splitlines() if line.startswith("LINUX-GATE-RESULT ")] == payloads
assert "GREEN R11-FUNDING-HASH-POLICY" in stdout
counts = Counter(n.split("::", 1)[1].split("[", 1)[0] for n in passed)
new_counts = packet["new_test_families_forecast_not_executed"]
assert {n: counts[n] for n in new_counts} == new_counts and sum(counts[n] for n in new_counts) == 18
assert counts["test_the_actual_client_uses_the_one_exact_digest_grant_and_no_other_root"] == 1
assert counts["test_the_digest_grant_rejects_every_wider_import_form"] == 12
assert counts["test_the_digest_grant_is_not_a_package_or_basename_exception"] == 2
assert counts["test_the_exact_digest_grant_does_not_hide_an_unrelated_forbidden_import"] == 1

# Reuse only disjoint, unchanged non-scope cases from the closed original RED epoch.
prior_peer_path = F / "actual-focus-RED-independent-completed-peer-r11-v1.json"
assert sha(prior_peer_path) == "e6f842d1afef5bf25c0213cbb3e575d24b75da576d8c2168b83dba74e6a6698e"
prior_peer = read(prior_peer_path)
prior_freeze = read(F / "actual-focus-before-root-v1.json")
assert sha(F / "actual-focus-before-root-v1.json") == "69b1c6dbd461662b091672fbcae65c62cb967c65cb9ad94db257ff7ece0fbaab"
assert set(prior_freeze["expected982_pins"]) == set(pins)
deltas = [p for p, value in prior_freeze["expected982_pins"].items() if pins[p] != value]
assert set(deltas) == {"docs/HANDOFF.md", REL}
assert all(pins[p] == value for p, value in read(F / "source-static-packet-v4.json")["candidate_pins"].items())
prior_run = ROOT / ".cache/linux-gate/R11-FUNDING-KNOWLEDGE-FOCUS-B/run-0001"
assert sha(prior_run / "pytest-B.log") == prior_peer["raw_pins"]["pytest-B.log"]
assert sha(prior_run / "summary.json") == prior_peer["raw_pins"]["summary.json"]
prior_raw = (prior_run / "pytest-B.log").read_text(encoding="utf-8")
prior_passed = re.findall(r"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED\s+\[\s*\d+%\]", prior_raw, re.MULTILINE)
prior_failed = re.findall(r"^(tests/[^\r\n]+?::[^\r\n]+?) FAILED\s+\[\s*\d+%\]", prior_raw, re.MULTILINE)
assert prior_passed == prior_peer["observed_successful_unique_vv_IDs"] and len(prior_passed) == len(set(prior_passed)) == 3368
assert prior_failed == prior_peer["observed_failed_vv_IDs"] and len(prior_failed) == 1
old_scope_passed = [n for n in prior_passed if n.startswith(REL + "::")]
old_scope_all = set(old_scope_passed + prior_failed)
assert len(old_scope_passed) == 148 and len(old_scope_all) == 149
fresh_old = {n for n in passed if n.split("::", 1)[1].split("[", 1)[0] not in new_counts}
assert fresh_old == old_scope_all and len(fresh_old) == 149
reused = [n for n in prior_passed if not n.startswith(REL + "::")]
assert len(reused) == len(set(reused)) == 3220
assert not (set(reused) & set(passed))
union = set(reused) | set(passed)
assert len(union) == 3387
assert not any(n.startswith(REL + "::") for n in reused)
stable()
out = {
    "status": "INDEPENDENT_COMPLETED_ACTUAL_SCOPE167_GREEN_AND_DISJOINT_UNION3387",
    "fresh_scope167_pass": True,
    "observed_fresh_scope_cases": 167,
    "observed_fresh_original149_IDset_exact_prior_scope148pass_plus1fail": True,
    "observed_new_case_families": {n: counts[n] for n in new_counts},
    "observed_new_cases": 18,
    "fresh_unique_vv_IDs": passed,
    "all_family_counts": dict(counts),
    "normal_report": report,
    "host_sha256": sha(HP),
    "freeze_sha256": sha(FP),
    "actual982_SAME2_whole983_hashonly_HEAD_origin_status_exact_before_after": True,
    "current_candidate_equals_paired_source_review": True,
    "whole_original_inverse_AST_only_one_assert_RHS_and_declared_new6functions": True,
    "source_epoch_delta_vs_prior_focus": deltas,
    "production9_and_other980tracked_paths_vs_prior_focus_exact": True,
    "prior_RED_peer_sha256": sha(prior_peer_path),
    "prior_RED_original_preserved": True,
    "reused_other_passed_count": len(reused),
    "reused_other_successful_unique_IDs": reused,
    "fresh_and_reused_IDsets_disjoint": True,
    "combined_unique_passed_ID_count": len(union),
    "union3387_is_single_final_run": False,
    "union_source_epoch_limit": "3220 unchanged non-scope cases retain original closed3368PASS+1FAIL epoch. Fresh167 replaces all old149 scope cases and adds18. This is an explicit disjoint union across source epochs, never a single3387 run.",
    "normal_hook_evidence_limit": "Original PytestRecorder reports passed CALL counts and failures/errors/skips/deselect. No full successful setup/call/teardown ID map exists; zero recorded errors is not invented3phase-ID evidence.",
    "normal_runner_config_conftest": "Original full snapshot983/config/conftest and normal scripts.linux_gate recorder pinned/observed; rootdir/work, strict existing normal runner, fullmodule selector, no stub/projection/maxfail.",
    "image_evidence_limit": "Normal summary schema has no image/run field and does not independently attest daemon UID/env. Original unchanged normal runner/ledger and dependency hashes remain protected by source freeze; no fabricated schema attestation.",
    "raw_pins": {"pytest-B.log": sha(raw_path), "summary.json": sha(run / "summary.json"), "host.stdout": sha(H / "actual-scope-host.stdout.txt"), "host.stderr": sha(H / "actual-scope-host.stderr.txt")},
    "no_test_product_import_collection_runtime_git_sync_HF_memory_source_edit_by_peer": True,
    "whole_or_full_R11_acceptance": False,
    "findings": [],
    "peer_helper_sha256": sha(Path(__file__)),
}
target = H / "actual-scope-independent-completed-peer-r11-v1.json"
assert not target.exists()
target.write_bytes((json.dumps(out, indent=2) + "\n").encode())
print(json.dumps({"output": str(target), "sha256": sha(target), "fresh": 167, "reused": 3220, "disjoint_union": 3387}))
