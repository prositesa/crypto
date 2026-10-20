"""Freeze the exact claimed hook delta after root source/test read; no product imports."""
import argparse
import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def write(name, value):
    with (HERE / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
parser = argparse.ArgumentParser()
parser.add_argument("--source-freeze", required=True)
parser.add_argument("--test-freeze", required=True)
parser.add_argument("--test-receipt", required=True)
args = parser.parse_args()
scope = json.loads((HERE / "runtime-clock-hooks-claim-scope.json").read_bytes())
runner = json.loads((HERE / "runtime-clock-hooks-runner-scope.json").read_bytes())
before = json.loads((HERE / "runtime-clock-hooks-root-baseline/tracked-before.json").read_bytes())
assert len(before) == 924
allowed = set(scope["source_paths"]) | set(scope["test_paths"])
assert len(allowed) == 27
new = set(runner["new_files"])
assert len(new) == 2 and new.isdisjoint(before)
current = {}
for name in sorted(set(before) | new):
    path = ROOT / name
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
    current[name] = sha(path)
assert len(current) == 926
source_artifact = HERE / "runtime-clock-hooks-source-freeze.json"
test_artifact = (HERE / args.test_receipt).resolve(strict=True)
assert test_artifact.parent == HERE and not test_artifact.is_symlink()
assert source_artifact.is_file() and not source_artifact.is_symlink()
assert sha(source_artifact) == args.source_freeze
assert sha(test_artifact) == args.test_freeze
for artifact, declared_paths in ((source_artifact, scope["source_paths"]), (test_artifact, scope["test_paths"])):
    declared = json.loads(artifact.read_bytes())["files"]
    assert set(declared) == set(declared_paths), artifact.name
    for name, row in declared.items():
        assert row["sha256"] == current[name], (artifact.name, name)
changes = {name for name, digest in before.items() if current[name] != digest}
assert changes <= allowed, sorted(changes - allowed)
for name in allowed:
    ast.parse((ROOT / name).read_bytes())
assert current["tests/unit/ctl/test_clock_service.py"] == "af664b5b3a4f15abd57198cefac506addda8bf848a99a1cfdb14c9192a687d4a"
modules = (*runner["test_modules"], *sorted({node.split("::")[0] for node in runner["linux_architecture"]}))
pins = {name: current[name] for name in (*runner["production"].values(), *runner["auxiliary"].values(), *modules)}
assert len(pins) == 92
write("runtime-clock-hooks-canonical-freeze.json", current)
write("runtime-clock-hooks-linux-pins.json", pins)
review = {"utc": datetime.now(UTC).isoformat(), "canonical_count": len(current),
          "allowed_paths": sorted(allowed), "changed_existing_paths": sorted(changes),
          "new_paths": sorted(new), "all_other_canonical_inputs_unchanged": True,
          "source_freeze_sha256": args.source_freeze, "test_freeze_sha256": args.test_freeze,
          "source_freeze_artifact": source_artifact.name, "test_freeze_artifact": test_artifact.name,
          "all27_declared_reviewed_file_hashes_exact": True,
          "root_review": "Full actual source delta and complete new/changed tests, old negative targets and semantic preservation inspected; raw static failures retained. Not a runtime verdict.",
          "expected": pins, "phase_acceptance": False}
write("runtime-clock-hooks-root-test-review.json", review)
print(json.dumps({"root_review_sha256": sha(HERE / "runtime-clock-hooks-root-test-review.json"),
                  "pins": len(pins), "canonical": len(current), "changed_existing": len(changes)}))
