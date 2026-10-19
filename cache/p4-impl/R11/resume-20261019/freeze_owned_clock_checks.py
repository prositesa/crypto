"""Freeze reviewed actual owned-clock source/tests/all canonical paths before runtime."""
import argparse
import ast
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
FILES = {
    "memory": "src/trader/risk/memory_store.py",
    "clock_source": "src/trader/risk/clock_source.py",
    "owned_test": "tests/unit/risk/test_owned_clock_source.py",
    "memory_test": "tests/unit/risk/test_memory_store.py",
    "cash_test": "tests/unit/risk/test_cash_memory.py",
    "capture_test": "tests/unit/risk/test_memory_publication_capture.py",
}
NEW = {FILES["clock_source"], FILES["owned_test"]}
ARCH = "tests/architecture/test_tripwires.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2); stream.write("\n")


parser = argparse.ArgumentParser()
for option in FILES:
    parser.add_argument("--" + option.replace("_", "-"), required=True)
args = vars(parser.parse_args())
expected = {}
for option, name in FILES.items():
    digest = args[option]
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert sha(ROOT / name) == digest, name
    ast.parse((ROOT / name).read_bytes())
    expected[name] = digest
expected[ARCH] = "17e2686dcf439649e7b489f9fb51f018e0b2ab47b73a52c1f8c043177ea2caa9"
assert sha(ROOT / ARCH) == expected[ARCH]
before = json.loads((HERE / "owned-clock-controller-root-baseline/tracked-before.json").read_bytes())
assert len(before) == 919 and NEW.isdisjoint(before)
current = {}
for name in sorted(set(before) | NEW):
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    current[name] = sha(path)
assert len(current) == 921
changed = {name for name, digest in before.items() if current[name] != digest}
assert changed == set(FILES.values()) - NEW, changed
assert current["src/trader_domain/clock.py"] == "4991e63c6277ee19d5a5f71933912b364fe5d3057e9bfcdad61e5fda6ea5d7a0"
assert all(current[name] == digest for name, digest in expected.items())
write("owned-clock-canonical-freeze.json", current)
write("owned-clock-linux-pins.json", expected)
review = {
    "utc": datetime.now(UTC).isoformat(),
    "scope": "Root FULL new source/test and eight old fixture constructor/config-helper deltas reviewed; no runtime yet",
    "expected": expected, "canonical": len(current),
    "baseline919_only_exact_memory_and3fixture_changes": True,
    "new_paths": sorted(NEW), "whole_clock_file_all69functions_unchanged": True,
    "canonical_freeze_before_first_windows": sha(HERE / "owned-clock-canonical-freeze.json"),
    "windows_plan": "Newownedmodule+oldmemory54selected+cash23+capture18; exactoldknownProactordebt1actuallydeselected/recorded, no PASScredit",
    "linux_plan": "Same+exactolddebt=all55memory+3architecture; exactactualXMLcollections/origins/pins/ownedcleanup/all921freeze verified by separate reader",
    "limits": "Internal ownedclock/controller prerequisite only; no actualruntime allwriterclosure/currentENTRY/finalnativeclock/complete69/preludes/virtualledger/qualityUTC/durability/fullR11",
    "phase_acceptance": False,
}
write("owned-clock-root-test-review.json", review)
print(json.dumps({"root_test_review_sha256": sha(HERE / "owned-clock-root-test-review.json"), "pins": len(expected), "canonical": len(current), "expected": expected}))
