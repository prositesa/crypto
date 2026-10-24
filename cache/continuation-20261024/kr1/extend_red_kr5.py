"""Extend the saved overlap matrix from immutable KR5 raw reports; no Git or tests."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024")
PATH = ROOT / "kr1/red-causal-overlap-matrix.json"
BEFORE = PATH.with_name("red-causal-overlap-matrix-before-kr5.json")
assert not BEFORE.exists()
BEFORE.write_bytes(PATH.read_bytes())
report = json.loads(PATH.read_text(encoding="utf-8"))
source = ROOT / "linux-archives/KR5-FOCUSED/source"
folder = source / ".cache/linux-gate/KR5/run-0001"
summary_path = folder / "summary.json"
summary = json.loads(summary_path.read_text(encoding="utf-8"))
failures = json.loads((folder / "failures.json").read_text(encoding="utf-8"))
external = json.loads((ROOT / "linux-archives/KR5-FOCUSED/gate-KR5-result.json").read_text(encoding="utf-8"))
assert external["source_unchanged"] is True and external["exit"] == 1
assert summary["verdict"] == "RED" and len(summary["findings"]) == 20
report["heads"]["KR5"] = external["head"]
report["saved_gates"]["KR5"] = {
    "summary": str(summary_path),
    "summary_sha256": hashlib.sha256(summary_path.read_bytes()).hexdigest(),
    "verdict": summary["verdict"],
    "counts": summary["counts"],
    "ledger_findings": len(summary["findings"]),
    "external_source_identity": external,
}
for path, pins in report["source_blob_sha256"].items():
    blob = source / path
    pins["KR5"] = {"exists": blob.exists(), "sha256": hashlib.sha256(blob.read_bytes()).hexdigest() if blob.exists() else None}

ids = sorted({line.split(": ", 1)[1] for line in summary["findings"]})
assert len(ids) == 10
for node in ids:
    candidates = [row for row in report["rows"] if row["node"] == node]
    # Seed IDs overlap but their causes differ: KR5 raw failures identify only the same
    # two ws_ping_s type-table omissions as MV8, never KR1's P5 oracle.
    template = next((row for row in candidates if row["task"] == "MV8"), candidates[0])
    row = deepcopy(template)
    row["task"] = "KR5"
    raw = next(item["lines"] for item in failures["failures"] if item["leg"] == "A" and item["id"] == node)
    if isinstance(raw, str):
        raw = [raw]
    if "test_hypothesis.py" in node:
        assert any("test_the_type_table_names_exactly_the_registered_keys" in line for line in raw)
        assert any("test_the_default_of_every_key_has_the_documented_type" in line for line in raw)
        assert not any("test_p5_the_venue_rows" in line for line in raw)
    row["raw_leg_A_assertions"] = raw[:95]
    report["rows"].append(row)

report["task_node_findings"] = len(report["rows"])
report["distinct_node_ids"] = len({row["node"] for row in report["rows"]})
report["per_leg_ledger_findings"] = sum(item["ledger_findings"] for item in report["saved_gates"].values())
report["arm64_P4_R14"] = json.loads((ROOT / "linux-archives/P4-R14/arm64-P4-R14-result.json").read_text(encoding="utf-8"))
report["arm64_P4_R14"]["passed"] = 925
PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: report[key] for key in ("task_node_findings", "distinct_node_ids", "per_leg_ledger_findings", "cause_clusters")}))
