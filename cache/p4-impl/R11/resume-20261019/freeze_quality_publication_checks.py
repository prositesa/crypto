"""Pin reviewed final sources/tests for the FIRST actual focused runtime only."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
known = {
    "src/trader_domain/quality_publication.py": "1626e31e71c9b94e3b6a816c6db2a580d1ab48b9b90a92f06d649f1819beca66",
    "src/trader/marketdata/publisher.py": "eb5575f1b5e1ab19cbe1d01de63c97b9e884cee7da3f6651d6f10f51d1abfcc7",
    "src/trader/marketdata/state.py": "adb14e67894757f4fac5c829625966ab1a8e7722d33a1a8ff89d86254b643eea",
    "tests/unit/marketdata/test_quality_publication.py": "9de54b910552df673c6b64165b47e0081a86269e28e3b2438d2634ebcce39d84",
}
adoption = json.loads((HERE / "quality-publication-root-adoption.json").read_bytes())
known.update(adoption["old7_test_modules_frozen_before_code"])
arch = "tests/architecture/test_tripwires.py"
known[arch] = hashlib.sha256((ROOT / arch).read_bytes()).hexdigest()
assert len(known) == 12
assert all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest for name, digest in known.items())
root_source = HERE / "quality-publication-root-source-review.json"
assert hashlib.sha256(root_source.read_bytes()).hexdigest() == "462cbc959c56184528af2f4afff66d1e14b8f04e557377aa4e0f4d7f907a53c1"
for name, pin in (
    ("quality-publication-statics-final.json", "14f7741cff20dd6bb6bc0364532e1cc05eebaa7258ed4b95fee469d3c6376456"),
    ("quality-publication-test-statics-ready-20261019T231144871088Z.json", "7f744ed4c33df6c52e41c8e5f9a9ba1949d6b2be484570616586d6ce991d4ad8"),
):
    assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == pin
with (HERE / "quality-publication-linux-pins.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(known, stream, indent=2)
    stream.write("\n")
proof = {
    "utc": datetime.now(UTC).isoformat(),
    "root_test_read": "Complete first9d43 27639B module and ENTIRE final9de54b 31888B delta read; 29 functions, native source/model hooks, actual original aggregates and compatible old interfaces checked",
    "root_source_review_sha256": hashlib.sha256(root_source.read_bytes()).hexdigest(),
    "source_test_pins": known,
    "test_statics": "Ruff/format/strictmypy actualexit0; test mypy used its normal cache (do not claim --no-incremental); source strictmypy explicitly --no-incremental exit0",
    "pre_runtime_corrections": ["Pydantic Listing construction", "actual stale admission inclSETTLING", "actual model_validate copy hooks", "native shape-before-reconstruction", "fixed five-read view", "stored/PassResult objectidentity", "genuine Decimal representation", "old since/nullable receipt preservation"],
    "actual_runtime_yet": False,
    "phase_acceptance": False,
    "source_owner_or_entry_authority": False,
}
out = HERE / "quality-publication-root-test-review.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(proof, stream, indent=2)
    stream.write("\n")
print(json.dumps({"pins": 12, "root_test_review": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}))
