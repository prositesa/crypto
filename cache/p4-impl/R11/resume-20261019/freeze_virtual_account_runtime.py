"""Freeze reviewed SAME-R11 genesis inputs; no product imports or tests."""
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
ARTIFACTS = {
    "adoption": ("virtual-account-root-adoption.json", "a81b882ff8d8bfb0ed885401f2a8be8a4dbcd033bea2e3cec600968df29e7f09"),
    "root_static": ("virtual-account-root-statics-db222c4d9d1e4fa3be6b1caf27e77f6d/result.json", "1f21ce057310947470e96c459df5dfd64dd77869097447a45c9c390ca32a68e5"),
    "producer_static": ("virtual-account-owned-freeze-967ce8be11f84e69a62f32dd5454375b/receipt.json", "e3d17e90b4d7d6996ce90440aa0f66869815c7c9e0cf9bdcac6d17f4efa76ec8"),
    "memory_preservation": ("virtual-account-memory-preservation.json", "fab73842fbb07b710eace030a8d9c7d3d7f9da30b546c69ff51681ce25ebbe8b"),
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def regular(path: Path) -> None:
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), str(path)


def read_pinned(argument: str) -> tuple[dict, dict]:
    name, digest = argument.rsplit("=", 1)
    assert re.fullmatch(r"[0-9a-f]{64}", digest), name
    path = (HERE / name).resolve(strict=True)
    assert path.is_relative_to(HERE)
    regular(path)
    raw = path.read_bytes()
    assert sha(raw) == digest, name
    value = json.loads(raw)
    assert type(value) is dict, name
    return value, {"path": str(path), "sha256": digest}


def assignment(raw: bytes, name: str) -> object:
    rows = [node for node in ast.parse(raw).body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    assert len(rows) == 1, name
    return ast.literal_eval(rows[0].value)


def inventory(baseline: set[str], new: set[str]) -> dict[str, str]:
    command = ["git", "-c", "core.fsmonitor=false", "ls-files", "-z"]
    tracked = {name for name in subprocess.check_output(command, cwd=ROOT).decode().split("\0") if name}
    assert tracked - new == baseline and tracked <= baseline | new
    untracked = {name for name in subprocess.check_output(command[:-1] + ["--others", "--exclude-standard", "-z"], cwd=ROOT).decode().split("\0") if name}
    assert untracked <= new, sorted(untracked - new)
    result = {}
    for name in sorted(baseline | new):
        path = ROOT / name
        regular(path)
        result[name] = sha(path.read_bytes())
    assert len(result) == 940
    return result


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-readiness", required=True, help="cache relative path=SHA256")
    parser.add_argument("--review", action="append", required=True, help="root-read source and runner reviews, path=SHA256")
    parser.add_argument("--wrapper-sha", action="append", required=True, help="windows=SHA256 and linux=SHA256")
    args = parser.parse_args()
    assert len(args.review) >= 2
    held = {key: read_pinned(name + "=" + digest) for key, (name, digest) in ARTIFACTS.items()}
    adopted, adoption_artifact = held["adoption"]
    scope = adopted["scope"]
    sources, tests, new = (set(scope[key]) for key in ("source_paths", "test_paths", "new_paths"))
    assert len(sources) == 5 and len(tests) == 4 and len(new) == 7
    assert not sources & tests and new <= sources | tests
    baseline = adopted["before_hashes"]
    assert len(baseline) == 933 and not set(baseline) & new
    current = inventory(set(baseline), new)
    allowed = sources | tests | {"docs/HANDOFF.md"}
    protected = set(baseline) - allowed
    assert len(protected) == 930
    changed = {name for name, digest in baseline.items() if current[name] != digest}
    assert changed <= allowed, sorted(changed - allowed)
    assert sources & set(baseline) == {"src/trader/risk/memory_store.py", "src/trader/admin/ctl/clock_service.py"}

    root_static = held["root_static"][0]
    producer = held["producer_static"][0]
    assert root_static["all_passed"] and root_static["source_unchanged"]
    assert producer["all_passed"] and producer["source_unchanged"]
    assert all(row["exit"] == 0 for row in root_static["checks"] + producer["checks"])
    root_pins, producer_pins = root_static["paths"], producer["source_pins"]
    assert len(root_pins) == 2 and len(producer_pins) == 3 and not set(root_pins) & set(producer_pins)
    source_pins = root_pins | producer_pins
    assert set(source_pins) == sources
    readiness, test_artifact = read_pinned(args.test_readiness)
    test_pins = {name: value["sha256"] for name, value in readiness["files"].items()}
    assert set(test_pins) == tests and readiness["source_dependencies"] == source_pins
    final_static, final_static_artifact = read_pinned(
        Path(readiness["statics_receipt"]["path"]).relative_to(Path(".cache/p4-impl/R11/resume-20261019")).as_posix()
        + "=" + readiness["statics_receipt"]["sha256"]
    )
    assert final_static["status"] == "PASS" and final_static["all_watched_unchanged"]
    assert final_static["before"] == final_static["after"] == source_pins | test_pins
    assert all(row["exit_code"] == 0 for row in final_static["commands"].values())
    assert all(current[name] == digest for name, digest in (source_pins | test_pins).items())
    preservation = held["memory_preservation"][0]
    assert preservation["current_sha256"] == source_pins["src/trader/risk/memory_store.py"]
    assert preservation["entire_old_module_AST_exact_after_declared_reversal"]
    assert preservation["actual_old_financial_publication_and_duplicate_recovery_tail_byte_exact"]
    assert producer["clock_forward_preservation"]["entire_old_module_ast_exact_after_reversal"]
    assert producer["clock_forward_preservation"]["all_other_function_bytes_exact"]
    reviews = [read_pinned(value)[1] for value in args.review]
    wrapper_pins = dict(value.split("=", 1) for value in args.wrapper_sha)
    assert len(args.wrapper_sha) == 2 and set(wrapper_pins) == {"windows", "linux"}
    runner_sets, selector_sets = {}, {}
    for leg, digest in wrapper_pins.items():
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
        path = HERE / f"check_virtual_account_{leg}.py"
        regular(path)
        raw = path.read_bytes()
        assert sha(raw) == digest, leg
        production, auxiliary = assignment(raw, "PRODUCTION"), assignment(raw, "AUXILIARY")
        selectors, modules = assignment(raw, "TESTS"), assignment(raw, "TEST_MODULES")
        files = assignment(raw, "PINNED_FILES" if leg == "linux" else "FILES")
        assert type(production) is dict and type(auxiliary) is dict
        assert type(selectors) is tuple and type(modules) is tuple and type(files) is tuple
        assert len(set(selectors)) == len(selectors) and len(set(files)) == len(files)
        assert set(modules) == {name.split("::", 1)[0] for name in selectors}
        assert set(files) == set(production.values()) | set(auxiliary.values()) | set(modules)
        assert set(files) <= set(current)
        runner_sets[leg], selector_sets[leg] = files, selectors

    folder = HERE / ("virtual-account-runtime-freeze-" + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    for name in sorted(sources | tests):
        raw = (ROOT / name).read_bytes()
        assert sha(raw) == current[name]
        target = folder / "reviewed" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
        assert sha(target.read_bytes()) == current[name]
    for leg, files in runner_sets.items():
        write_new(folder / f"{leg}-pins.json", {name: current[name] for name in files})
    write_new(folder / "canonical-inputs.json", current)
    after = inventory(set(baseline), new)
    assert after == current, "canonical inputs changed during freeze"
    report = {"utc": datetime.now(UTC).isoformat(),
              "status": "ROOT_REVIEWED_FINITE_GENESIS_FROZEN_FOR_FIRST_RUNTIME",
              "helper_sha256": sha(Path(__file__).read_bytes()),
              "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "adoption": adoption_artifact, "test_readiness": test_artifact,
              "test_static": final_static_artifact,
              "source_artifacts": {key: artifact for key, (_, artifact) in held.items()},
              "review_artifacts": reviews, "source_pins": source_pins, "test_pins": test_pins,
              "canonical_hashes_before": current, "canonical_hashes_after": after,
              "canonical_count": 940, "tracked_baseline_count": 933,
              "unchanged_outside_claim": len(protected), "changed_baseline_paths": sorted(changed),
              "canonical_unchanged_during_freeze": after == current,
              "wrapper_pins": wrapper_pins, "runtime_selectors": selector_sets,
              "runtime_tests": False, "router_deploy": False, "phase_acceptance": False,
              "limits": "Flat ephemeral genesis only; no guard/history transitions, complete69/preludes/compiler/ENTRY, durable restoration, live trading or fullR11 acceptance."}
    write_new(folder / "receipt.json", report)
    print(json.dumps({"freeze": str(folder), "canonical": 940,
                      "protected": len(protected), "receipt_sha256": sha((folder / "receipt.json").read_bytes())}))


if __name__ == "__main__":
    main()
