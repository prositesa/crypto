"""Root finite API adoption and recovery baseline, no product imports or tests."""
import argparse
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--review", required=True)
parser.add_argument("--sha256", required=True)
args = parser.parse_args()
api_bytes = (HERE / "owned-clock-controller-api.json").read_bytes()
assert hashlib.sha256(api_bytes).hexdigest() == "daacf6c64700208ad0019624b58750bf199bbec9767486c09a65f0834f4ea6db"
assert hashlib.sha256((HERE / "owned-clock-controller-api.md").read_bytes()).hexdigest() == "0ed320d5273033d7919863191e59cd487afdd2e983ba77220163fe7bbedf0cb6"
review = (HERE / args.review).resolve(strict=True)
assert review.parent == HERE and review.suffix == ".json" and not review.is_symlink()
assert hashlib.sha256(review.read_bytes()).hexdigest() == args.sha256
api = json.loads(api_bytes)
assert hashlib.sha256((HERE / "owned-clock-controller-test-plan.json").read_bytes()).hexdigest() == "178aa777ab2268c9150948cb1c8a9af7e2357e6dad85070752b8b79ef255ff3c"
assert hashlib.sha256((HERE / "owned-clock-controller-test-plan.md").read_bytes()).hexdigest() == "352f8e04e5b6bab461b7ac606829ad67991c1910fbfa249853994fd9a550e609"
for name, pin in api["source_pins"].items():
    value = (ROOT / name).read_bytes()
    assert (hashlib.sha256(value).hexdigest(), len(value)) == (pin["sha256"], pin["bytes"]), name
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
assert head.startswith("0b601993"), head
assert subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT) == b""
for name in ("src/trader/risk/clock_source.py", "tests/unit/risk/test_owned_clock_source.py"):
    assert not (ROOT / name).exists(), name
base = HERE / "owned-clock-controller-root-baseline"
base.mkdir(exist_ok=False)
names = ("src/trader/risk/memory_store.py", "src/trader_domain/clock.py",
         "tests/unit/risk/test_memory_store.py", "tests/unit/risk/test_cash_memory.py",
         "tests/unit/risk/test_memory_publication_capture.py")
saved = {}
for name in names:
    value = (ROOT / name).read_bytes()
    target = base / Path(name).name
    with target.open("xb") as stream:
        stream.write(value)
    saved[name] = {"sha256": hashlib.sha256(value).hexdigest(), "bytes": len(value), "path": target.relative_to(ROOT).as_posix()}
clock = ast.parse((ROOT / "src/trader_domain/clock.py").read_bytes())
assert len([node for node in ast.walk(clock) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]) == 69
paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
paths = [name for name in paths if name]
assert len(paths) == 919
inventory = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
with (base / "tracked-before.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(inventory, stream, indent=2); stream.write("\n")
result = {
    "status": "ROOT_ADOPTED_AFTER_CLAIM_COMMIT_AND_COMPLETED_SYNC_BEFORE_AUTHOR_EDITS",
    "utc": datetime.now(UTC).isoformat(), "claim_commit": head,
    "api_sha256": hashlib.sha256(api_bytes).hexdigest(), "independent_review": {"path": args.review, "sha256": args.sha256},
    "verified_pins": len(api["source_pins"]), "saved_baselines": saved, "canonical_count": len(paths), "clock_functions_frozen": 69,
    "root_full_test_plan_read": "178aa777/352f8e04 allOC01-15; exactnewpath is claimed test_owned_clock_source.py, superseding only tentativeplan name",
    "source_owner": "/root/router_tests: memory_store.py +NEW clock_source.py ONLY",
    "test_owner": "/root/recorder_review: NEW test_owned_clock_source.py +explicit8constructor/config-helper migrations in oldmemory/cashmemory/capture ONLY",
    "semantics": "STRICT WHOLErootcandidateCAS/no rebase/retry; onlyinvalidation boundedLATESTroot shell/nondroppable; allactualsource/copy/projection/returngraphworkofflock; requiredfixedconfig/originalfull7policyfields/nativechecks BEFOREreconstruction; no imported external estimator/sample/history.",
    "focused_plan": "Newownedclockmodule +affected oldmemory55/cashmemory23/capture18 +3Linuxarchitecture; exactoldWindowsProactordebt excludedandrecorded, Linuxcovered. Existingprobe26/clockplan/quality/StageA/purecash catalogues not rerun without changed dependency.",
    "limits": "Internal source producer prerequisite only; current financial path remains captured-budget component, no actualruntime allwriter closure/ENTRY/nativefinalclock/full69/preludes/virtualledger/qualityUTC/durability/fullR11 acceptance.",
    "runtime_calls": 0, "tests_run": 0,
}
out = HERE / "owned-clock-controller-root-adoption.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"artifact": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "pins": len(api["source_pins"]), "canonical": len(paths)}))
