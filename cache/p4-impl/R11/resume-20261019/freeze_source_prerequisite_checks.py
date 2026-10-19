"""Freeze reviewed source/test bytes and every canonical input BEFORE first runtime."""
import argparse
import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SOURCES = {
    "src/trader_domain/clock.py": "4991e63c6277ee19d5a5f71933912b364fe5d3057e9bfcdad61e5fda6ea5d7a0",
    "src/trader/risk/memory_store.py": "e08e883a20f46c59265c6a7e3a74f5297f6fd8f52d2b49a912e9f423f150b1e1",
}
NEW = ("tests/unit/clock/test_probe_candidates.py", "tests/unit/risk/test_memory_publication_capture.py")
OLD = ("tests/unit/risk/test_memory_store.py", "tests/architecture/test_tripwires.py")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2); stream.write("\n")


parser = argparse.ArgumentParser()
parser.add_argument("--probe", required=True)
parser.add_argument("--capture", required=True)
args = parser.parse_args()
expected = dict(SOURCES)
expected.update(zip(NEW, (args.probe, args.capture), strict=True))
for name, digest in expected.items():
    assert sha(ROOT / name) == digest, name
    ast.parse((ROOT / name).read_bytes())
assert sha(ROOT / OLD[0]) == "4fab804fc3bdb62b527de5609a019b09460d8bffc1e75d7ce3c72a0aed90c541"
expected.update({name: sha(ROOT / name) for name in OLD})
before = json.loads((HERE / "source-prerequisite-root-baseline/tracked-before.json").read_bytes())
assert len(before) == 917 and set(NEW).isdisjoint(before)
current = {}
for name in sorted(set(before) | set(NEW)):
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    current[name] = sha(path)
assert len(current) == 919
assert {name for name, digest in before.items() if current[name] != digest} == set(SOURCES)
assert all(current[name] == value for name, value in expected.items())
write("source-prerequisite-canonical-freeze.json", current)
write("source-prerequisite-linux-pins.json", expected)
review = {
    "utc": datetime.now(UTC).isoformat(), "scope": "Root FULL genuine first tests read plus final delta; no runtime yet",
    "expected": expected, "all917_baseline_other_than_exact2source_changes_unchanged": True,
    "canonical919_freeze_before_first_windows_execution": sha(HERE / "source-prerequisite-canonical-freeze.json"),
    "proofs": "Independent native midpoint/quantization+legacy parity/errors and real await suspend/cancel/external mutation. SAME actual publication Lock+controlled gates, actual winner/current/historical root, off-lock real hooks/reentry, genuine CAS duplicate/Stale and full winner graph conservation, minimal actual safety/no fake cash/approval.",
    "windows": "New2 modules+oldmemory54selected, exact1known Proactor startup debt deselected and recorded; no invented successful case.",
    "linux": "Same plus exactolddebtcase=all55oldmemory, plus3actualarchitecture controls; no other suite rerun.",
    "source_owner_entry_authority": False, "phase_acceptance": False,
}
write("source-prerequisite-root-test-review.json", review)
print(json.dumps({"root_test_review_sha256": sha(HERE / "source-prerequisite-root-test-review.json"), "pins": len(expected), "canonical": len(current), "expected": expected}))
