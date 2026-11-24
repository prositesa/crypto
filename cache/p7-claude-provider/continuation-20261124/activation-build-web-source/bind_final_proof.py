"""Bind the already completed final static check to its unchanged exact source bytes."""
from pathlib import Path
import hashlib
import json

AREA = Path(__file__).parent
manifest = json.loads((AREA / "FINAL_PACKAGE.json").read_text())
proof = json.loads((AREA / "FINAL_STATIC_PROOF.json").read_text())
snapshot = AREA / "static-source-4177-setup-final"
assert hashlib.sha256((AREA / manifest["patch"]).read_bytes()).hexdigest() == manifest["patch_sha256"]
assert hashlib.sha256((AREA / manifest["gate_adapter_patch"]).read_bytes()).hexdigest() == manifest["gate_adapter_sha256"]
for row in manifest["paths"]:
    assert hashlib.sha256((AREA / "candidate" / row["path"]).read_bytes()).hexdigest() == row["target_sha256"]
    assert hashlib.sha256((snapshot / row["path"]).read_bytes()).hexdigest() == row["target_sha256"]
gate = json.loads((AREA / "LINUX_GATE_CONSUMER_DELTA.json").read_text())
assert hashlib.sha256((snapshot / "scripts/linux_gate.py").read_bytes()).hexdigest() == gate["proposed_only_source_sha256"]
proof.update(patch_sha256=manifest["patch_sha256"], gate_adapter_sha256=manifest["gate_adapter_sha256"], source_projection=str(snapshot), source_rows=manifest["paths"])
proof["checks"].append({"kind": "final-artifact-byte-binding", "all_fourteen_candidate_and_checked_projection_hashes_match": True, "checked_gate_adapter_hash_matches": True, "runtime_reexecution": False})
(AREA / "FINAL_STATIC_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"patch_sha256": manifest["patch_sha256"], "adapter_sha256": manifest["gate_adapter_sha256"], "manifest_sha256": hashlib.sha256((AREA / "FINAL_PACKAGE.json").read_bytes()).hexdigest(), "static_proof_sha256": hashlib.sha256((AREA / "FINAL_STATIC_PROOF.json").read_bytes()).hexdigest(), "mypy": [row["stdout"] for row in proof["checks"] if row["kind"] == "strict-mypy-exact-base-applied-cache-projection"]}, indent=2))
