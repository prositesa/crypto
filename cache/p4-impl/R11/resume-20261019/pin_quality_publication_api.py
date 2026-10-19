"""Explicit source-only pinning, no product imports/runtime/tests."""
import hashlib
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
paths = (
    "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py",
    "src/trader/marketdata/session.py", "src/trader/marketdata/reconcile.py",
    "src/trader/marketdata/loopmon.py", "src/trader/marketdata/universe.py",
    "src/trader_domain/market_quality.py", "src/trader_domain/market_models.py",
    "src/trader_domain/contract_family.py", "src/trader_domain/risk_inputs.py",
    "src/trader_domain/clock.py", "src/trader_domain/market_ports.py",
    ".cache/p4-impl/R11/resume-20261019/source-read-contract.json",
    ".cache/p4-impl/R11/resume-20261019/actual-source-owner-collector-api.json",
)
def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
target = HERE / "quality-publication-api.json"
raw = target.read_bytes()
value = json.loads(raw)
assert value["source_pins"] == {}
value["source_pins"] = {path: {"sha256": sha((ROOT / path).read_bytes()), "bytes": len((ROOT / path).read_bytes())} for path in paths}
value["strict_aggregate_edge_note"] = "Actual pure aggregate comparison preserves EXCLUDED provisional=False and LISTING_UNKNOWN injected/empty inputs/book_judged=False; do not invent opposite field predicates."
target.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
for name in ("quality-publication-api.json", "quality-publication-api.md"):
    data = (HERE / name).read_bytes()
    print(json.dumps({"path": name, "sha256": sha(data), "bytes": len(data)}))
print(json.dumps({"source_pin_count": len(value["source_pins"]), "runtime": 0, "tests": 0}))
