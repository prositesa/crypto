"""Inspect the real original Linux diagnostic/archive and record its exact kill."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/mut-p6-r8-primary-01a20b61-never-merge"
A = Path(__file__).resolve().parent
LABEL = "MUT-P6-R8-PRIMARY-ORDER-A730-B-20261125"
CODE = "809e4576db30b0d7bd1277a5e6bfd682d21a9610"
P = "tests/unit/deploy/brain_process_controls.py"
ORACLE = "tests/unit/deploy/test_brain_process_control_errors.py"
D = C / ".cache/integration/diagnostics" / LABEL
archive = C / ".cache/integration/run-logs" / (LABEL + ".zip")
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "14dbac71f9613a26d17a160433be2ac62025a095c68bb26e35b2b928950d1237"
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
    summary_names = [n for n in z.namelist() if n.endswith("/summary.json")]
    assert len(summary_names) == 1
    summary = json.loads(z.read(summary_names[0]))
    diagnostic = json.loads(z.read("workflow/diagnostic.json"))
    stdout = z.read("workflow/diagnostic.stdout.txt").decode()
    archived_members = len(z.namelist())
assert diagnostic["head"] == diagnostic["head_after"] == CODE
assert not diagnostic["status_before"] and not diagnostic["status_after"]
assert diagnostic["target"] == "x86" and diagnostic["exit"] == 1
assert summary["head"] == CODE and summary["verdict"] == "RED"
assert summary["machine"] == "x86_64" and summary["python"] == "3.14.8"
report = summary["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"failed": 2, "passed": 9}
assert report["deselected"] == 0 and not report["skips"]
expected = {
    ORACLE + "::test_first_observation_error_survives_mandatory_original_failure[kill_group]": "61179f86f37cfe483c3af5cf63cd33265972d299f8cfb8e3fe43f384175183d0",
    ORACLE + "::test_forwarded_failure_retains_the_primary_existing_cause": "66a57d2885b02a786fcecaa83e8ee60a5e258960e0470d0f97a3733817949278",
}
assert {f["id"]: f["fingerprint"] for f in report["failures"]} == expected
assert ORACLE + ":95: in _require_primary" in stdout
assert "assert actual is primary" in stdout
assert all("AssertionError: assert RuntimeError(" in "\n".join(f["lines"]) and "is OSError(" in "\n".join(f["lines"]) for f in report["failures"])
assert subprocess.check_output(["git", "-C", str(W), "rev-parse", "HEAD"]).decode().strip() == CODE
assert not subprocess.check_output(["git", "-C", str(W), "status", "--porcelain"])
assert hashlib.sha256((W / ORACLE).read_bytes()).hexdigest() == "a76126eb4a5edf67b8a61eb4dbb1de84153cbcf25ad68f56c74f321bbb811d7c"
assert hashlib.sha256((W / P).read_bytes()).hexdigest() == "73dbb78a3b957febda6dea09c99ba5ac76d9e6d8e58b6bf40ed41eb6341224c1"
containers = subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + LABEL, "--format", "{{.ID}}"]).decode().splitlines()
assert not containers
root_head = subprocess.check_output(["git", "-C", str(C), "rev-parse", "codex/p6-phase-join-01a20b61"]).decode().strip()
root_subject = subprocess.check_output(["git", "-C", str(C), "show", root_head + ":" + P])
assert hashlib.sha256(root_subject).hexdigest() == "65680aadedf68762d1d36eab67cb7eb10984ae02b16fff1012041239a0ed1795"
inspection = {"status": "GENUINE_SEMANTIC_MUTANT_KILLED_BY_TWO_UNCHANGED_ORACLES", "label": LABEL, "tested_code_head": CODE, "mutation_owner": "RootProcessObservation._kill_group", "mutation": "Reverse only the real failures argument to the existing aggregator; the later callback error is incorrectly promoted", "outcomes": report["outcomes"], "failure_assertion": ORACLE + ":95 assert actual is primary", "actual_failure_ids_fingerprints": expected, "raw_gate_findings_preserved": summary["findings"], "pytest_report_elapsed_text": "2 failed, 9 passed in 0.23s", "gate_pytest_step_seconds": summary["steps"]["pytest-B"]["seconds"], "actual_machine": summary["machine"], "actual_python": summary["python"], "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "CRC_unique_archived_members": archived_members, "diagnostic_source_clean_unchanged": True, "remaining_owned_containers": containers, "owned_freeze_created": False, "baseline_healthy11_reused_after63_exact_runtime_inputs": True, "official99": "Historical scoped cbb evidence only, not relabelled current a730 qualification", "current_Root_head_at_read": root_head, "current_Root_subject_kept_healthy65680": True, "native_UID1101_temporary_post_reap_and_phase_deploy": "OPEN", "production_integration_of_mutant": False}
(A / "CAUSAL-INSPECTION.json").write_text(json.dumps(inspection, indent=2) + "\n", encoding="utf-8")
(A / "ORIGINAL-ARCHIVE-INSPECTION.json").write_bytes((D / "ROOT-ARCHIVE-INSPECTION.json").read_bytes())
hf = W / "docs/HANDOFF.md"
hf.write_bytes(("- **P6 P2 GENUINE SEMANTIC MUTANT KILLED / NEVER MERGE, 2026-11-25:** Actual tested CODE809e4576 on private mutant branch is terminal Linuxx86/Python3.14.8 2FAIL9PASS/zero skip/deselect, original archive14dbac71 with verified CRC/unique members; official Gate removed every owned container, no freeze was created. Both unchanged oraclea761 cases fail exactly test_brain_process_control_errors.py95 assert actual is primary: mandatory RuntimeError replaces initiating OSError in kill_group and existing-cause cases. All3 original Gate findings/raw RED stay preserved. Healthy11ae6c reused after exact63 runtime-import/config proof; official99c7f6 stays historical scoped evidence, not current a730 qualification. CAUSAL-INSPECTION in p6-r8-primary-mutation-01a20b61/v1; Root subject remains healthy65680 at read. Mutant patch/ref never merges; archive and ordinary owned-worktree cleanup follow. Actual nativeUID1101 temporary/post-reap, whole phase and release/deploy remain OPEN.\n\n").encode() + hf.read_bytes())
print(json.dumps({"status": inspection["status"], "outcomes": report["outcomes"], "archive_CRC_members": archived_members, "assertion": inspection["failure_assertion"], "root_healthy": True}))
