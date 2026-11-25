"""Preserve and correct an unpublished duplicate metadata group, no payload IO."""

import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
p = A / "PAYLOAD-REFERENCE-CURRENT.json"
raw = p.read_bytes()
d = json.loads(raw)
assert "current3" in d and "current170_three" in d
(A / "PAYLOAD-REFERENCE-PREPARATION-R1.json").write_bytes(raw)
d["current170_three"] = d.pop("current3")
assert len(d["original27"]) == 27 and len(d["current170_three"]) == 3
assert d["total_artifact_names"] == 30
p.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
(A / "PREPUBLICATION-CORRECTION.json").write_text(json.dumps({"status": "UNPUBLISHED_METADATA_GROUP_CORRECTED_BEFORE_MANIFEST_OR_EXECUTION", "first_map_sha256": hashlib.sha256(raw).hexdigest(), "cause": "Old reference uses current170_three; first preparation added current3 instead of replacing the old group", "correction": "Use original schema current170_three only; preserve original27 and exact total30", "actual_source_or_payload_or_native": False}, indent=2) + "\n", encoding="utf-8")
