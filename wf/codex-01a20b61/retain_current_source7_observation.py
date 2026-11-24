"""Reuse a current archived real observation without relabeling the historical refusal."""
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
A = C / ".cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1"
old = json.loads((C / ".cache/integration/p6-journal-read-01a20b61/control-io-debt.json").read_bytes())
summary = json.loads((A / "summary.json").read_bytes())
log = (A / "pytest-B.log").read_text(encoding="utf-8")
tag = "PREFIX16M-OBSERVATION "
assert log.count(tag) == 1
metrics = json.JSONDecoder().raw_decode(log.split(tag, 1)[1])[0]
assert metrics["structural_observation_complete"] is True
assert metrics["stop_durable_note_returned"] is True
assert metrics["captured_product_timeout_ms"] == 500
assert metrics["stop_original_note_io_ns"] < 500_000_000
assert "stop_error" not in metrics and "observation_error" not in metrics
report = summary["steps"]["pytest-B"]["report"]
assert not any(row["id"] == old["failure"]["id"] for row in report["failures"])
assert report["deselected"] == 0
identities = {}
for path, old_pin in old["control_paths_byte_identical_to_base"].items():
    raw = subprocess.check_output(["git", "-C", str(C), "show", summary["head"] + ":" + path])
    pin = hashlib.sha256(raw).hexdigest()
    identities[path] = {"old_sha256": old_pin, "current_sha256": pin, "same_bytes": pin == old_pin}
record = {
    "status": "CURRENT_ORIGINAL_CONTROL_OBSERVATION_POSITIVE_HISTORICAL_REFUSAL_PRESERVED",
    "head": summary["head"], "archive_sha256": "a7d711a687e0c3972baac3bd4501970ad434ef4b0ac96d96a460850546dea8b1",
    "actual_test": old["failure"]["id"], "metrics": metrics, "path_identities": identities,
    "old_debt_source": old["source"], "old_debt_relabelled": False,
    "measured_source_performance_repair": False, "old_failure_unique_cause": "UNKNOWN; no causal source fix claimed",
    "whole_B": "RED90_PASSED5455_SKIP1", "phase_acceptance": False,
    "reuse": "Do not rerun this unchanged passed control merely because its historical report was RED.",
}
destination = A / "SOURCE7-CURRENT-CONTROL-OBSERVATION.json"
assert not destination.exists()
destination.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"head": record["head"], "stop_original_note_io_ns": metrics["stop_original_note_io_ns"],
                  "stop_mutex_wait_ns": metrics["stop_mutex_wait_ns"], "stop_total_ns": metrics["stop_total_ns"],
                  "all_three_paths_held": all(row["same_bytes"] for row in identities.values()),
                  "record_sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}))
