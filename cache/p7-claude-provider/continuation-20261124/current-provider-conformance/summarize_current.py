"""Summarize actual original Linux receipts and bounded historical reuse; no tests/imports."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
LABELS = ("DIAG-P7-CORE-RUNNER-4C23-20261124", "DIAG-P7-CLAUDE-CONFORMANCE-4C23-20261124")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


historical_path = OUT / "reuse-read/SUMMARY.json"
historical = json.loads(historical_path.read_bytes())
assert sha(historical_path.read_bytes()) == "6f1f3132dc2acd3c0eebcc5120f05a005628ba1b85dd7fe5b00d913694acd5d5"
current = []
for label in LABELS:
    path = OUT / label / "result.json"
    record = json.loads(path.read_bytes())
    assert record["head"] == HEAD
    assert record["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert record["worktree_removed"] is True
    assert not Path(record["frozen"]).exists()
    assert record["Root_B17_nonoverlap"].get("node_overlap", record["Root_B17_nonoverlap"].get("selected_file_overlap")) is False
    report = record["summary_body"]["steps"]["pytest-B"]["report"]
    receipt_path = Path(record["receipt"])
    receipt = json.loads(receipt_path.read_bytes())
    assert receipt["state"] == "TERMINAL"
    assert receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
    assert receipt["before"]["head"] == receipt["after"]["head"] == HEAD
    current.append({"label": label, "head": HEAD, "status": record["status"], "exit": record["exit"], "selection": record.get("selectors", [record.get("node")]), "outcomes": report["outcomes"], "deselected": report["deselected"], "failures": report["failures"], "skips": report["skips"], "pytest_step_seconds": record["summary_body"]["steps"]["pytest-B"]["seconds"], "machine": record["summary_body"]["machine"], "python": record["summary_body"]["python"], "result": str(path), "result_sha256": sha(path.read_bytes()), "receipt": str(receipt_path), "receipt_sha256": sha(receipt_path.read_bytes()), "archive": record["archive"], "archive_sha256": record["archive_sha256"], "archive_verification": "Original q.archive_logs CRC/readback/source recheck completed; reused without another CRC pass", "identity": record["identity"], "owned_frozen_removed": True, "Root_B17_nonoverlap": record["Root_B17_nonoverlap"], "qualification": "DIAGNOSTIC_NOT_QUALIFYING"})
prior = [{key: row[key] for key in ("label", "head", "leg", "status", "archive_sha256", "covered_requested_tests")} for row in historical["historical_qualified"]]
summary = {"format": "p7.current-provider-conformance-evidence.v1", "source_head": HEAD, "status": "CURRENT_BOUNDED_ORIGINAL_DIAGNOSTICS_COMPLETE", "current_diagnostics": current, "historical_qualified_exact_scope": prior, "historical_reuse_record": {"path": str(historical_path), "sha256": sha(historical_path.read_bytes()), "direct_test_parser_prep_runner_blobs": "11 unchanged source/test inputs from98632 throughE45/current4c23", "fixture_inventory": historical["unchanged_direct_inputs"]["inventories"]["tests/fixtures/brain"], "dependency_locks": historical["unchanged_direct_inputs"]["inventories"]["deps/locks"]}, "why_current_checks_were_needed": "Actual changed imported Core/models/admin/service and market_models/venues/peers inputs; unchanged tests alone did not establish current runtime reuse", "captured_contract": {"owner": "Brain PLAN B5 and original test_fixture_conformance.py", "original_test": "test_every_provider_has_captured_s01_s02_and_s10_or_s11", "required": "CAPTURED S01/S02 and S10 or S11; original S12 synthetic-with-reason rule unchanged", "raw_capture_or_credential_files_read": False, "fixture_edits_or_provenance_replacement": False}, "bounded_outcome": "Current4c23 original B5 corpus/provenance/parsing/conformance and fabricated Claude prep plus one Core/fake-runner kernel-UID loopback control; exact original report counts only", "not_established": ["full S01-S26 composed runner/attestd/IMAGE native path", "real official vendor/account/sign-in/canary", "Root OS/cross-container native acceptance", "current whole test_runner.py qualification solely from historical raw-input reuse", "qualifying B/requiredA or formal Phase7 gate", "release/deploy/phase acceptance"], "source_fixes_PR204_active_docs_HFmain_SSH_native_providerexec_paid_calls": False, "phase_accepted": False}
(OUT / "CURRENT_PROVIDER_EVIDENCE.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
lines = ["# Current Phase7 provider evidence", "", "Actual source: " + HEAD + ". All current checks are DIAGNOSTIC_NOT_QUALIFYING.", ""]
for row in current:
    lines += ["* " + row["label"] + ": " + row["status"] + ", outcomes=" + json.dumps(row["outcomes"]) + "; original pytest step " + str(row["pytest_step_seconds"]) + "s; source clean/unchanged, terminal receipt, archived and owned frozen source removed.", "  Archive SHA256 " + row["archive_sha256"] + "."]
lines += ["", "Both selections were checked against actual Root B17 PREGATE-AFFECTED17 before dispatch and did not overlap. At most one owned Docker job ran at once, after the first job's official cleanup. No source/test fix, SSH, router/native job, vendor ELF, real account or paid call occurred.", "", "Historical qualified98632 B13100/A3428 and laterE45 B9821 remain exact-source evidence. The165 fixture Git blobs and11 direct corpus/parser/prep/runner inputs are unchanged; seven locks are unchanged sinceE45. Changed imported inputs prevented a blanket current-runtime reuse assertion and justified the two original bounded checks. Historical A3428 does not directly cover these requested corpus/prep/runner files.", "", "The original corpus file preserves CAPTURED S01/S02/S10-or-S11 and S12 provenance checks, all registered-provider scenario cells, actual parser/classifier/wire contracts and secret-shape redaction controls. Repo fixtures and local controlled pipe/metadata DATA were used; raw captures and credentials were not read. Claude prep uses fabricated EntryView/lstat data and forbids open/follow/execute; it does not prove real provider custody/login.", "", "The Core control uses an actual Linux kernel peer UID with local fake runner/status/account DATA. It proves one result is consumed once and an unsolicited result is dropped. It does not execute the provider or replace the complete S01-S26 runner/attestd/IMAGE/native path.", "", "Full-phase/native/account/activation/release/deploy, current whole runner qualification, formal gate results and user approval remain OPEN. No phase_gate result was written."]
(OUT / "RESULT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
manifest = {"format": "p7.current-provider-conformance-final.v1", "source_head": HEAD, "files": {name: sha((OUT / name).read_bytes()) for name in ("CURRENT_PROVIDER_EVIDENCE.json", "RESULT.md", "reuse-read/SUMMARY.json", "reuse-read/REUSE_DISPOSITION.json")}, "current_archives": {row["label"]: row["archive_sha256"] for row in current}, "source_modifications": False, "phase_accepted": False}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), **manifest}, indent=2))
