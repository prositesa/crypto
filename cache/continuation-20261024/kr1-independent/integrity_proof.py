"""Repair aggregate manifest proof without repeating valid named mutation executions.

The first runner accidentally excluded .cache in the absolute ancestor path. Original
aggregate fields were vacuous; preserve that exact report and replace them with independent
ZIP-member hashes, every restored execution file, active checkout bytes, HEAD and all 21
per-process import receipts. Per-mutant target restore assertions were non-vacuous already.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

import verify

folder = Path(__file__).resolve().parent
latest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
report_path = Path(latest["report"])
campaign = report_path.parent
result = json.loads(report_path.read_text(encoding="utf-8"))
original = campaign / "result-before-manifest-repair.json"
assert not original.exists(), "Preserve the first report exactly, never replace it."
original.write_bytes(report_path.read_bytes())
archive = campaign / "baseline.zip"
assert hashlib.sha256(archive.read_bytes()).hexdigest() == result["archive_sha256"]
with zipfile.ZipFile(archive) as bundle:
    expected = {info.filename: hashlib.sha256(bundle.read(info)).hexdigest()
                for info in bundle.infolist() if not info.is_dir()}
assert len(expected) > 1000
baseline_pins = verify.file_pins(campaign / "baseline")
execution_pins = verify.file_pins(campaign / "execution-copy")
assert baseline_pins == expected
assert execution_pins == expected
active = {relative: hashlib.sha256((verify.BRANCH / relative).read_bytes()).hexdigest()
          for relative in expected}
assert active == expected
head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=verify.BRANCH,
                      text=True, capture_output=True, check=True).stdout.strip()
assert head == result["head"]
status = subprocess.run(["git", "status", "--porcelain"], cwd=verify.BRANCH,
                        text=True, capture_output=True, check=True).stdout.strip()
assert status == ""
baseline_imports = json.loads((campaign / "baseline-imports.json").read_text(encoding="utf-8"))
modules = {"trader_domain.settlement": "src/trader_domain/settlement.py",
           "trader_domain.risk_money": "src/trader_domain/risk_money.py",
           "trader_domain.risk_inputs": "src/trader_domain/risk_inputs.py",
           "trader_domain.venue_liquidation": "src/trader_domain/venue_liquidation.py",
           "trader.config.consistency": "src/trader/config/consistency.py",
           "tests.architecture.test_risk_static": "tests/architecture/test_risk_static.py"}
for name, relative in modules.items():
    assert baseline_imports[name]["sha256"] == expected[relative]
    assert Path(baseline_imports[name]["path"]).resolve() == (campaign / "execution-copy" / relative).resolve()
cases, adaptations = verify.final_cases(verify.cases_from_author(), campaign / "baseline")
assert adaptations == result["payload_adaptations"]
trial_proofs = []
for row, payload in zip(result["mutations"], cases, strict=True):
    name, relative, function, before, after, test = payload
    assert row["id"] == name and row["node"] == test
    source = (campaign / "baseline" / relative).read_text(encoding="utf-8")
    changed = verify.scoped_mutation(source, function, before, after)
    mutated_hash = hashlib.sha256(changed.encode("utf-8")).hexdigest()
    assert mutated_hash == row["mutated_source_sha256"]
    matched = False
    for module, source_path in modules.items():
        imported = row["import_pins"][module]
        assert Path(imported["path"]).resolve() == (campaign / "execution-copy" / source_path).resolve()
        assert imported["sha256"] == (mutated_hash if source_path == relative else expected[source_path])
        matched |= source_path == relative
    assert matched
    trial_proofs.append({"id": name, "expected_mutated_sha256": mutated_hash,
                         "per_process_imports_exact": True,
                         "original_nonvacuous_target_restore_assertion": True})
proof = {"status": "EXACT_ARCHIVE_BASELINE_EXECUTION_ACTIVE_IDENTITY_PROVEN",
         "defect": "Original whole-manifest helper excluded absolute .cache ancestor and returned an empty map; its aggregate booleans alone were invalid.",
         "original_report": str(original),
         "repair": "Hash every Git ZIP file member independently, then compare baseline, restored execution copy, active checkout and per-trial import/mutation hashes. No repeated pytest executions.",
         "head": head, "active_git_status_clean": status == "", "zip_source_files": len(expected),
         "zip_sha256": result["archive_sha256"],
         "archive_baseline_unchanged": baseline_pins == expected,
         "execution_copy_fully_restored": execution_pins == expected,
         "active_checkout_equals_frozen_commit": active == expected,
         "active_initial_proof": "Runner required clean git status and exact HEAD before freezing archive; final HEAD/status and every tracked archived byte still match.",
         "baseline_imports_exact": True, "trial_proofs": trial_proofs,
         "named_executions_repeated": 0}
proof_path = campaign / "integrity-proof.json"
proof_path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
result["immutable_snapshot_pins"] = expected
result["active_worktree_unchanged"] = active == expected
result["baseline_unchanged"] = baseline_pins == expected
result["execution_copy_fully_restored"] = execution_pins == expected
result["aggregate_manifest_original_defect"] = str(original)
result["aggregate_manifest_corrected_proof"] = str(proof_path)
report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": proof["status"], "files": len(expected), "trials": len(trial_proofs),
                  "baseline_passed": result["baseline_cases_passed"], "named_functions": len(result["baseline_named_functions"]),
                  "head_unchanged": True, "tests_repeated": 0, "proof": str(proof_path)}))
