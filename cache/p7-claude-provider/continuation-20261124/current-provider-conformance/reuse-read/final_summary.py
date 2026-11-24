"""Compact the completed read-only evidence; no new search or runtime."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
raw = (OUT / "REUSE_DISPOSITION.json").read_bytes()
record = json.loads(raw)
targets = (
    "tests/unit/brain/test_fixture_conformance.py",
    "tests/unit/brain/test_prep_claude.py",
    "tests/unit/brain/test_runner.py",
    "tests/integration/brain/test_core_runner_loopback.py",
)
historical = []
for row in record["actual_qualified_records"]:
    covered = [target for target in targets if any(target == path or target.startswith(path.rstrip("/") + "/") for path in row["required"])]
    historical.append({key: row[key] for key in ("label", "head", "leg", "result", "result_sha256", "receipt_sha256", "archive", "archive_sha256", "status", "identity", "worktree_removed", "pytest_passed_line_fields", "receipt_matches_archived_actual_bytes", "scope_matches_actual_archived_pregate") } | {"covered_requested_tests": covered})
summary = {
    "format": "p7.provider-historical-green-reuse-summary.v1",
    "current_source": record["current_head"],
    "historical_qualified": historical,
    "unchanged_direct_inputs": record["raw_unchanged_inputs_reusable_at_their_original_scope"],
    "current_closure_disposition": {
        target: {
            "static_import_modules": body["conservative_python_closure_count"],
            "changed_since_later_e45": [row["path"] for row in body["changes_since_later_GREEN_e45"]],
            "qualified_current_runtime_reuse": False,
            "limit": "Conservative all-import closure, including TYPE_CHECKING/lazy imports: shows nonidentical inputs, not that each difference executes or causes failure",
        }
        for target, body in record["current_runtime_closure"].items()
    },
    "conclusion": "Historical B13100/A3428 and later B9821 remain GREEN only at original scope. The corpus inventory and selected parser/prep/runner/test bytes are unchanged, preserving the existing CAPTURED input contract without reading raw captures or credentials. Actual import/config closure differs, so unchanged test bodies alone cannot mark all current corpus/runner acceptance GREEN. Parent owns its one current loopback DIAG and combines that separately; no second job is requested or dispatched here.",
    "supporting_record": {"path": str(OUT / "REUSE_DISPOSITION.json"), "sha256": hashlib.sha256(raw).hexdigest()},
    "raw_capture_or_credential_reads": False,
    "runtime_tests_Docker_SSH_or_source_changes": False,
    "full_phase_or_OS_Root_acceptance": False,
}
(OUT / "SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"summary_sha256": hashlib.sha256((OUT / "SUMMARY.json").read_bytes()).hexdigest(), "supporting_sha256": hashlib.sha256(raw).hexdigest(), "historical_labels": [row["label"] for row in historical]}, indent=2))
