"""Bounded inventory of retained Linux-vault source receipts; does not run cached tools."""

import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/si-design/linux-vault-key-20261021"
paths = [
    ROOT / ".cache/si-impl/SI3/candidate/results.json",
    ROOT / ".cache/si-impl/SI3/candidate/provenance.json",
    BASE / "atomic-writer-v1/runtime53-four-union-completed-root-audit.json",
    BASE / "atomic-writer-v1/fresh-runtime-union-packet-01a16039.json",
    BASE / "atomic-writer-v1/causal10-completed-independent-peer-r11-v1.json",
    BASE / "atomic-writer-v1/final-source-static-independent-peer-r11-v1.json",
    BASE / "held-transaction-owner-next-contract-worker-01a16039-v1.json",
    BASE / "native-duration-prerequisite-v1/runtime-red-completed-packet-linux-01a16039.json",
]


def compact(value, depth=0):
    if depth > 2:
        return {"kind": type(value).__name__, "length": len(value)} if isinstance(value, (dict, list)) else value
    if isinstance(value, dict):
        return {key: compact(item, depth+1) for key, item in value.items() if key in {"status", "verdict", "next", "NEXT", "scope", "claim", "source", "source_pin", "source_pins", "source_test_pins", "source_sha256", "filevault_sha256", "summary", "checks", "results", "review", "findings", "issues", "blockers", "limitations", "limitations_remaining", "remaining", "evidence", "runtime", "counts", "union", "acceptance", "readiness", "external_pins", "actual", "production_duration_source_composition_gap", "owned", "mode", "layers", "candidate"} or "status" in key or "next" in key or "source" in key or "test" in key or "scope" in key or "summary" in key or "count" in key or "debt" in key or "block" in key or "finding" in key}
    if isinstance(value, list):
        return [compact(item, depth+1) for item in value[:12]] + ([{"more": len(value)-12}] if len(value) > 12 else [])
    return value


for path in paths:
    if not path.is_file():
        print(json.dumps({"path": str(path), "missing": True}))
        continue
    data = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps({"path": str(path.relative_to(ROOT)), "keys": list(data) if isinstance(data, dict) else None, "selected": compact(data)}, ensure_ascii=True))
