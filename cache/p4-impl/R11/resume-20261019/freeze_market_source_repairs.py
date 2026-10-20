"""Freeze only the reviewed test repair scope; no tests or product imports."""
from __future__ import annotations

import argparse
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ROOT_STATIC = "market-source-root-statics-6b037a2debdf43f5a39d94fbf0f033da/result.json"
ROOT_STATIC_SHA = "72a13079ac94f885891e26eb5415ebc9c350be0898296ba0d0a6eab62a2d822a"
PRODUCER = "market-source-runner-identity-repair/receipt.json"
PRODUCER_SHA = "0ef7ee636e035bb639df718a505af16724688e7ecb5507f831e3073f90e26c1b"
FIRST_FREEZE = "market-source-runtime-freeze-2615af67de1243f49b993cf5438f5403/receipt.json"
FIRST_FREEZE_SHA = "885752f6902c5566ac80abd3a149ac9661259f562f2ca26f1ce99f84861907d3"
FIRST_ADOPTION = "market-source-root-adoption.json"
FIRST_ADOPTION_SHA = "a9422c164a08b4d9b4d9b4b056b7db2007a1068da26a1306f51395a374b29561"
BASELINE_SHA = "04a13c68fa4c9a44bba343024ba47cad5f7e92bf3a1b055b8773043dd495d265"
ORIGINAL_HELPER_SHA = "e68000d5240bcbf2f43a110799b2a29952f2b9cf1f861216a2c4cefa53a25f5a"
REPAIR_TESTS = (
    "tests/unit/risk/test_market_source.py",
    "tests/unit/marketdata/test_owned_source_values.py",
    "tests/unit/risk/test_owned_clock_source.py",
)
WRAPPER_PINS = {
    "windows": "f63a73aa6eecf9213f95e191e651bddd0fea51e96508218f0eee5b3d50405c22",
    "linux": "3c79e6239909eced0dd80a92ad2341f77741476aa20b488239398120f2d1f3b7",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def read_pinned(argument: str) -> tuple[str, dict[str, object], dict[str, str]]:
    name, digest = argument.rsplit("=", 1)
    assert re.fullmatch("[0-9a-f]{64}", digest)
    path = (HERE / name).resolve(strict=True)
    assert path.is_relative_to(HERE) and path.is_file() and not path.is_symlink()
    assert not path.is_junction()
    raw = path.read_bytes()
    assert sha(raw) == digest, name
    value = json.loads(raw)
    assert type(value) is dict
    return name, value, {"path": str(path), "sha256": digest}


def assignment(raw: bytes, name: str) -> object:
    for node in ast.parse(raw).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(name)


def canonical_inventory(new: set[str], baseline: dict[str, object]) -> dict[str, str]:
    tracked_raw = subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "ls-files", "-z"], cwd=ROOT
    )
    tracked = {name for name in tracked_raw.decode("utf-8").split("\0") if name}
    assert tracked - new == set(baseline), "canonical tracked scope changed"
    inventory: dict[str, str] = {}
    for name in sorted(tracked | new):
        path = ROOT / name
        assert path.is_file() and not path.is_symlink() and not path.is_junction(), name
        inventory[name] = sha(path.read_bytes())
    assert len(inventory) == 933
    return inventory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adoption", required=True)
    parser.add_argument("--test-freeze", required=True)
    parser.add_argument("--review", action="append", required=True)
    args = parser.parse_args()
    adoption_name, adoption, adoption_artifact = read_pinned(args.adoption)
    assert adoption_name == "market-source-first-runtime-repair-adoption.json"
    test_name, tests, test_artifact = read_pinned(args.test_freeze)
    reviews = [read_pinned(value)[2] for value in args.review]
    _, first, first_artifact = read_pinned(FIRST_FREEZE + "=" + FIRST_FREEZE_SHA)
    _, original, original_artifact = read_pinned(FIRST_ADOPTION + "=" + FIRST_ADOPTION_SHA)
    _, producer, producer_artifact = read_pinned(PRODUCER + "=" + PRODUCER_SHA)
    _, root_static, root_artifact = read_pinned(ROOT_STATIC + "=" + ROOT_STATIC_SHA)
    assert sha((HERE / "freeze_market_source_runtime.py").read_bytes()) == ORIGINAL_HELPER_SHA

    scope = adoption["scope"]
    source_paths, test_paths = set(scope["source_paths"]), set(scope["test_paths"])
    new = set(scope["new_paths"])
    assert len(source_paths) == 15 and len(test_paths) == 17 and len(new) == 7
    assert len(scope["source_paths"]) == 15 and len(scope["test_paths"]) == 17
    assert len(scope["new_paths"]) == 7
    assert source_paths == set(first["source_pins"]) == set(original["scope"]["source_paths"])
    assert test_paths == set(first["test_pins"]) | {REPAIR_TESTS[2]}
    assert new == set(original["scope"]["new_paths"])
    assert not source_paths & test_paths
    assert new <= source_paths | test_paths

    baseline_bytes = (HERE / "market-source-root-baseline/tracked-before.json").read_bytes()
    assert sha(baseline_bytes) == BASELINE_SHA
    baseline = json.loads(baseline_bytes)
    assert type(baseline) is dict and len(baseline) == 926
    inventory = canonical_inventory(new, baseline)
    original_inventory = first["canonical_hashes_before"]
    assert len(original_inventory) == 933 and set(original_inventory) == set(inventory)
    allowed = source_paths | test_paths | {"docs/HANDOFF.md"}
    protected = set(baseline) - allowed
    assert len(protected) == 900
    changed_baseline = {name for name in baseline if inventory[name] != baseline[name]["sha256"]}
    assert changed_baseline <= allowed, sorted(changed_baseline - allowed)
    changed_since_first = {name for name in inventory if inventory[name] != original_inventory[name]}
    allowed_repair_changes = set(REPAIR_TESTS) | {"docs/HANDOFF.md"}
    assert changed_since_first <= allowed_repair_changes, sorted(changed_since_first - allowed_repair_changes)

    assert root_static["all_passed"] and root_static["source_unchanged"]
    root_pins, producer_pins = root_static["paths"], producer["source_pins"]
    assert len(root_pins) == 3 and len(producer_pins) == 12
    assert not set(root_pins) & set(producer_pins)
    assert producer["checks"] and all(row["exit"] == 0 for row in producer["checks"])
    source_pins = root_pins | producer_pins
    assert source_pins == first["source_pins"], "production changed from the first runtime"
    test_pins = {name: row["sha256"] for name, row in tests["files"].items()}
    assert set(source_pins) == source_paths and set(test_pins) == test_paths
    for name, digest in (source_pins | test_pins).items():
        assert type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest)
        assert inventory[name] == digest, ("reviewed source/test changed", name)

    runner_sets: dict[str, tuple[str, ...]] = {}
    for leg, digest in WRAPPER_PINS.items():
        raw = (HERE / f"check_market_source_repair_{leg}.py").read_bytes()
        assert sha(raw) == digest
        files = assignment(raw, "PINNED_FILES" if leg == "linux" else "FILES")
        production = assignment(raw, "PRODUCTION")
        auxiliary = assignment(raw, "AUXILIARY")
        assert type(files) is tuple and len(set(files)) == len(files)
        assert type(production) is dict and len(production) == (24 if leg == "linux" else 23)
        assert type(auxiliary) is dict and len(auxiliary) == 4
        assert assignment(raw, "TESTS") == REPAIR_TESTS
        assert set(files) == set(production.values()) | set(auxiliary.values()) | set(REPAIR_TESTS)
        assert len(files) == (31 if leg == "linux" else 30) and set(files) <= set(inventory)
        runner_sets[leg] = files

    folder = HERE / ("market-source-repair-freeze-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    for name in sorted(source_paths | test_paths):
        target = folder / "reviewed" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = (ROOT / name).read_bytes()
        assert sha(raw) == inventory[name]
        with target.open("xb") as stream:
            stream.write(raw)
        assert sha(target.read_bytes()) == inventory[name]
    for leg, files in runner_sets.items():
        write_new(folder / f"{leg}-pins.json", {name: inventory[name] for name in files})
    after = canonical_inventory(new, baseline)
    assert after == inventory, "canonical inputs changed during the freeze"
    receipt = {
        "utc": datetime.now(UTC).isoformat(),
        "status": "ROOT_REVIEWED_THREE_MODULE_TEST_REPAIR_FROZEN_RUNTIME_PENDING",
        "helper_sha256": sha(Path(__file__).read_bytes()),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "repair_adoption": adoption_artifact,
        "first_adoption": original_artifact,
        "first_runtime_freeze": first_artifact,
        "original_freezer_sha256": ORIGINAL_HELPER_SHA,
        "producer_freeze": producer_artifact,
        "root_static": root_artifact,
        "test_freeze": test_artifact,
        "test_name": test_name,
        "review_artifacts": reviews,
        "source_pins": source_pins,
        "test_pins": test_pins,
        "source15_exact_first_runtime": source_pins == first["source_pins"],
        "canonical_hashes_before": inventory,
        "canonical_hashes_after": after,
        "canonical_unchanged_during_freeze": after == inventory,
        "tracked_baseline_count": len(baseline),
        "canonical_count": len(inventory),
        "unchanged_outside_claim": len(protected),
        "changed_baseline_paths": sorted(changed_baseline),
        "changed_since_first_runtime_freeze": sorted(changed_since_first),
        "allowed_changes_since_first_runtime_freeze": sorted(allowed_repair_changes),
        "reviewed_archive_count": len(source_paths | test_paths),
        "wrapper_pins": WRAPPER_PINS,
        "external_pin_counts": {leg: len(files) for leg, files in runner_sets.items()},
        "runtime_test_modules": REPAIR_TESTS,
        "expected_deselection": [],
        "runtime_tests": False,
        "router_deploy": False,
        "phase_acceptance": False,
        "limits": "Test-only repairs and complete sibling modules; first RED retained. No all69, temporal certificate, ENTRY, persistence, live trading or full R11 acceptance.",
    }
    write_new(folder / "receipt.json", receipt)
    print(json.dumps({"freeze": str(folder), "canonical": 933, "reviewed": 32,
                      "unchanged_outside_claim": len(protected), "external_pins": receipt["external_pin_counts"]}))


if __name__ == "__main__":
    main()
