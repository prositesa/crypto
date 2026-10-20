"""Freeze the reviewed finite component and unchanged canonical inputs, without tests."""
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
ROOT_STATIC = HERE / "market-source-root-statics-6b037a2debdf43f5a39d94fbf0f033da/result.json"
ROOT_STATIC_SHA = "72a13079ac94f885891e26eb5415ebc9c350be0898296ba0d0a6eab62a2d822a"
BASELINE_SHA = "04a13c68fa4c9a44bba343024ba47cad5f7e92bf3a1b055b8773043dd495d265"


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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producer-freeze", required=True)
    parser.add_argument("--test-freeze", required=True)
    parser.add_argument("--review", action="append", required=True)
    args = parser.parse_args()
    producer_name, producer, producer_artifact = read_pinned(args.producer_freeze)
    test_name, tests, test_artifact = read_pinned(args.test_freeze)
    reviews = [read_pinned(value)[2] for value in args.review]
    adoption = json.loads((HERE / "market-source-root-adoption.json").read_bytes())
    scope = adoption["scope"]
    source_paths, test_paths = set(scope["source_paths"]), set(scope["test_paths"])
    assert len(source_paths) == 15 and len(test_paths) == 16
    new = set(scope["new_paths"])
    assert len(new) == 7
    baseline_bytes = (HERE / "market-source-root-baseline/tracked-before.json").read_bytes()
    assert sha(baseline_bytes) == BASELINE_SHA
    baseline = json.loads(baseline_bytes)
    assert len(baseline) == 926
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
    allowed = source_paths | test_paths | {"docs/HANDOFF.md"}
    changed = {name for name in baseline if inventory[name] != baseline[name]["sha256"]}
    assert changed <= allowed, sorted(changed - allowed)
    assert sha(ROOT_STATIC.read_bytes()) == ROOT_STATIC_SHA
    root_static = json.loads(ROOT_STATIC.read_bytes())
    assert root_static["all_passed"] and root_static["source_unchanged"]
    root_pins = root_static["paths"]
    producer_pins = producer["source_pins"]
    test_pins = {name: row["sha256"] for name, row in tests["files"].items()}
    assert len(root_pins) == 3 and len(producer_pins) == 12
    assert not (set(root_pins) & set(producer_pins))
    source_pins = root_pins | producer_pins
    assert set(source_pins) == source_paths and set(test_pins) == test_paths
    for name, digest in (source_pins | test_pins).items():
        assert inventory[name] == digest, ("reviewed source/test changed", name)
    wrapper_pins = {
        "linux": "4b55edde8d5ffa6b77b133928c58595ba6ae3ba7e54791a5575e840ea3f08de0",
        "windows": "3945651cd7a9150b5a51b4b215bc410f31ad08d377ee87f7c3eb0d1888a902f8",
    }
    runner_sets: dict[str, tuple[str, ...]] = {}
    for leg, digest in wrapper_pins.items():
        raw = (HERE / f"check_market_source_{leg}.py").read_bytes()
        assert sha(raw) == digest
        files = assignment(raw, "PINNED_FILES" if leg == "linux" else "FILES")
        assert type(files) is tuple and len(set(files)) == len(files)
        assert set(files) <= set(inventory)
        runner_sets[leg] = files
    assert len(runner_sets["linux"]) == 124 and len(runner_sets["windows"]) == 50
    folder = HERE / ("market-source-runtime-freeze-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    for name in sorted(source_paths | test_paths):
        target = folder / "reviewed" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = (ROOT / name).read_bytes()
        assert sha(raw) == inventory[name]
        target.write_bytes(raw)
    for leg, files in runner_sets.items():
        write_new(folder / f"{leg}-pins.json", {name: inventory[name] for name in files})
    receipt = {
        "utc": datetime.now(UTC).isoformat(),
        "status": "ROOT_REVIEWED_FINITE_COMPONENT_FROZEN_FOR_FIRST_FOCUSED_RUNTIME",
        "helper_sha256": sha(Path(__file__).read_bytes()),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "producer_freeze": producer_artifact,
        "test_freeze": test_artifact,
        "review_artifacts": reviews,
        "root_static": {"path": str(ROOT_STATIC), "sha256": ROOT_STATIC_SHA},
        "producer_name": producer_name,
        "test_name": test_name,
        "source_pins": source_pins,
        "test_pins": test_pins,
        "canonical_hashes_before": inventory,
        "tracked_baseline_count": len(baseline),
        "canonical_count": len(inventory),
        "unchanged_outside_claim": len(set(baseline) - allowed),
        "changed_baseline_paths": sorted(changed),
        "wrapper_pins": wrapper_pins,
        "runtime_tests": False,
        "router_deploy": False,
        "phase_acceptance": False,
        "limits": "Only native market value/control component and finite affected regression scope; not all69, temporal certificates, ENTRY, persistence, live trading or fullR11 acceptance.",
    }
    write_new(folder / "receipt.json", receipt)
    print(json.dumps({"freeze": str(folder), "canonical": 933, "unchanged_outside_claim": receipt["unchanged_outside_claim"]}))


if __name__ == "__main__":
    main()
