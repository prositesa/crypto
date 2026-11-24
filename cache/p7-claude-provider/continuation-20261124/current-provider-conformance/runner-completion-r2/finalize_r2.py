"""Preserve bounded R1 and add the separately authorized original runner-file result."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
AREA = OUT.parent
LABEL = "DIAG-P7-RUNNER-4C23-20261124"
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


old_manifest = AREA / "MANIFEST.json"
old_evidence = AREA / "CURRENT_PROVIDER_EVIDENCE.json"
assert sha(old_manifest.read_bytes()) == "3d9b7bef3c8e8604cdde1a1dd2f57d8e412ea278a032fb7238f80f36bb50fe84"
assert sha(old_evidence.read_bytes()) == "8152b0e8c2ea89a777f310c5995e0150f39dbd6386bf31bc40eb8ab826642b86"
prior = json.loads(old_evidence.read_bytes())
path = AREA / LABEL / "result.json"
result = json.loads(path.read_bytes())
assert result["head"] == HEAD and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["worktree_removed"] is True and not Path(result["frozen"]).exists()
assert result["Root_B17_nonoverlap"]["selected_file_overlap"] is False
receipt_path = Path(result["receipt"])
receipt = json.loads(receipt_path.read_bytes())
assert receipt["state"] == "TERMINAL" and receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
assert receipt["before"]["head"] == receipt["after"]["head"] == HEAD
pre_path = AREA / "RUNNER_PREPARATION.json"
pre = json.loads(pre_path.read_bytes())
report = result["summary_body"]["steps"]["pytest-B"]["report"]
runner = {"label": LABEL, "head": HEAD, "status": result["status"], "exit": result["exit"], "selection": result["selectors"], "expected_declared_cases": pre["expected_declared_param_cases"], "expected_functions": pre["expected_test_functions"], "outcomes": report["outcomes"], "deselected": report["deselected"], "failures": report["failures"], "skips": report["skips"], "pytest_step_seconds": result["summary_body"]["steps"]["pytest-B"]["seconds"], "machine": result["summary_body"]["machine"], "python": result["summary_body"]["python"], "result": str(path), "result_sha256": sha(path.read_bytes()), "receipt": str(receipt_path), "receipt_sha256": sha(receipt_path.read_bytes()), "archive": result["archive"], "archive_sha256": result["archive_sha256"], "archive_verification": "Original q.archive_logs CRC/exact-byte/source readback; reused, no duplicate CRC", "identity": result["identity"], "owned_frozen_removed": True, "qualification": "DIAGNOSTIC_NOT_QUALIFYING", "coverage": "Local B6 coordinator with explicit FakePort/ManualClock only. Local admission, typed/wire correlation, secret/prompt/env refusals, abstention/no retry/account switch, elapsed/wall clock step and in-flight release. No CLI/backend implementation or full S01-S26 execution."}
current = [*prior["current_diagnostics"], runner]
summary = {"format": "p7.current-provider-conformance-evidence.v2", "source_head": HEAD, "supersedes_summary_only": {"path": str(old_manifest), "sha256": sha(old_manifest.read_bytes()), "preserved_immutable": True, "reason": "Add newly separately authorized original runner-file diagnostic; do not overwrite prior artifacts"}, "current_diagnostics": current, "historical_qualified_exact_scope": prior["historical_qualified_exact_scope"], "historical_reuse_record": prior["historical_reuse_record"], "changed_runner_inputs_before_launch": pre["changed_imported_inputs"], "captured_contract": prior["captured_contract"], "bounded_outcome": "Current original corpus/provenance/parser/Claude-prep plus local coordinator-file controls and one Core/kernel-UID fake-runner loopback control", "not_established": ["full S01-S26 composed runner/attestd/IMAGE native path", "real official vendor/account/sign-in/canary", "Root OS/cross-container native acceptance", "qualifying B/requiredA or formal Phase7 gate", "release/deploy/phase acceptance"], "source_fixes_PR204_active_docs_HFmain_SSH_native_providerexec_paid_calls": False, "phase_accepted": False}
(OUT / "CURRENT_PROVIDER_EVIDENCE.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
lines = ["# Current provider evidence: runner completion R2", "", "Source " + HEAD + ". Every current check below is DIAGNOSTIC_NOT_QUALIFYING, source clean/unchanged, archived and owned frozen source removed.", ""]
for row in current:
    lines += ["* " + row["label"] + ": " + row["status"] + "; " + json.dumps(row["outcomes"]) + "; archive SHA256 " + row["archive_sha256"] + "."]
lines += ["", "The original runner file declares17 functions/43 parameter cases. It uses FakePort and ManualClock, never a real backend, provider/account call, process/network implementation or Root. Expected cases were counted statically before launch; actual results remain those above. The first two GREEN diagnostics were not replayed.", "", "The runner file was not selected by current493 corpus/prep, the loopback node or Root B17. Actual imported market_models and venues bytes differed from the latest historical E45 GREEN, so the separately authorized original one-file check was justified. At most one owned x86 Docker job ran at a time; each predecessor had official archive/cleanup before the next launch.", "", "R1 manifest3d9b7bef and evidence8152b0e8 remain immutable. Historical qualified98632 B13100/A3428 and laterE45 B9821 remain preserved with their actual scopes. Current component checks do not upgrade historical outcomes or create a formal passed phase row.", "", "Current B5 corpus/provenance and Claude prep, local B6 coordinator and one Core fake-runner loopback are now bounded evidence. Full S01-S26 through actual runner/attestd/IMAGE, real account/canary, Root/native/cross-container acceptance, current whole qualifying gates, release/deploy, formal exits and user approval remain OPEN. No source, active docs/HANDOFF/PR or phase_gate result was changed."]
(OUT / "RESULT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
manifest = {"format": "p7.current-provider-conformance-final.v2", "source_head": HEAD, "files": {name: sha((OUT / name).read_bytes()) for name in ("CURRENT_PROVIDER_EVIDENCE.json", "RESULT.md")}, "prior_manifest_sha256": sha(old_manifest.read_bytes()), "runner_preparation_sha256": sha(pre_path.read_bytes()), "current_archives": {row["label"]: row["archive_sha256"] for row in current}, "source_modifications": False, "phase_accepted": False}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), **manifest}, indent=2))
