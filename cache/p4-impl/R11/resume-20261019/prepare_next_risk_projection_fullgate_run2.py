"""Prepare NEW enum-repaired run2 freeze and commands after actual checkpoint commit.

Root-reviewed CACHE ONLY helper: no tests, product imports, gate/other helper execution,
shared-file writes, commit, sync or deployment. Outputs are exclusive new cache files.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ACTUAL_FREEZE = "next-risk-projection-actual-freeze-v4.json"
ACTUAL_FREEZE_SHA = "ac4f9e27003e4e99963a4bfa5ed2bae9158d23d2221ec15fb94ab2522a4117a2"
CHECKPOINT_NAME = "next-risk-projection-enum-finite-checkpoint-v1.json"
FULL_FREEZE_NAME = "next-risk-projection-full-gate-freeze-v2.json"
CANONICAL_NAME = "next-risk-projection-full-gate-canonical945-v2.json"
BOOKKEEPING_NAME = "next-risk-projection-enum-finite-to-full-bookkeeping-v1.json"
PLAN_NAME = "next-risk-projection-fullgate-run2-launch-plan.json"
RUNNER = "run_next_risk_projection_fullgate_run2.py"
RUNNER_SHA = "7380f439840ba9eca70b0c31d6db9fc30f762d643541d824d1db01e41ea3056e"
GENERATOR = "next-risk-projection-finite-checkpoint-helper-v1/record_full_gate_bookkeeping.py"
GENERATOR_SHA = "6d17864cbf86bc019dd61fddcb21b2f0f008f466f6367346e0a82105a67596d0"
HANDOFF = "docs/HANDOFF.md"
OLD_HEAD = "a0a30542766e76af4155418ce32f50b1f6b52d60"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return (
        subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT)
        .decode()
        .strip()
    )


def read(path, expected=None):
    path = Path(path)
    assert path.is_relative_to(ROOT)
    assert path.resolve(strict=True) == path.absolute()
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    raw = path.read_bytes()
    if expected is not None:
        assert sha(raw) == expected
    return raw


def ref(path, raw):
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": len(raw), "sha256": sha(raw)}


def exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
    assert path.read_bytes() == raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head", required=True)
    parser.add_argument("--checkpoint-sha", required=True)
    args = parser.parse_args()
    assert len(args.head) == 40 and all(c in "0123456789abcdef" for c in args.head)
    assert args.head != OLD_HEAD
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == args.head
    assert git("status", "--porcelain") == ""
    actual_raw = read(HERE / ACTUAL_FREEZE, ACTUAL_FREEZE_SHA)
    actual = json.loads(actual_raw)
    checkpoint_raw = read(HERE / CHECKPOINT_NAME, args.checkpoint_sha)
    checkpoint = json.loads(checkpoint_raw)
    assert checkpoint["schema"] == "same-r11-risk-projection-finite-checkpoint-v1"
    assert checkpoint["head"] == OLD_HEAD
    assert checkpoint["actualFreeze"]["sha256"] == ACTUAL_FREEZE_SHA
    assert checkpoint["sourceFiveUnchanged"] is checkpoint["all944NonHandoffUnchanged"] is True
    assert (
        checkpoint["featureAccepted"]
        is checkpoint["wholeR11Accepted"]
        is checkpoint["entryAccepted"]
        is False
    )
    assert set(checkpoint["diagnostics"]) == {"owner", "property", "enum"}
    expected = actual["files"]
    assert actual["count"] == len(expected) == 945
    assert set(git("ls-files", "-z").split("\0")) - {""} == set(expected)
    files = {}
    for name in sorted(expected):
        raw = read(ROOT / name)
        files[name] = {"bytes": len(raw), "sha256": sha(raw)}
    assert {name for name in files if files[name] != expected[name]} == {HANDOFF}
    assert files[HANDOFF]["sha256"] == checkpoint["afterHandoffSha256"]
    assert files[HANDOFF]["sha256"] != expected[HANDOFF]["sha256"]
    runner_raw = read(HERE / RUNNER, RUNNER_SHA)
    generator_raw = read(HERE / GENERATOR, GENERATOR_SHA)
    label = ROOT / ".cache/linux-gate/R11-PAPER-RISK-PROJECTION"
    assert label.is_dir() and not label.is_symlink() and not label.is_junction()
    assert sorted(p.name for p in label.iterdir()) == ["run-0001"]
    output_paths = [
        HERE / name for name in (FULL_FREEZE_NAME, CANONICAL_NAME, BOOKKEEPING_NAME, PLAN_NAME)
    ]
    output_paths += [
        HERE / ("next-risk-projection-fullgate-run2" + suffix)
        for suffix in ("-invocation.json", ".stdout", ".stderr", "-outer-result.json")
    ]
    assert not any(p.exists() for p in output_paths)
    canonical = {name: pin["sha256"] for name, pin in files.items()}
    canonical_raw = (json.dumps(canonical, indent=2) + "\n").encode()
    canonical_ref = ref(HERE / CANONICAL_NAME, canonical_raw)
    freeze = {
        "schema": "same-r11-enum-repaired-risk-projection-full-gate-freeze-v2",
        "head": args.head,
        "count": 945,
        "canonicalFile": canonical_ref["path"],
        "canonical_sha256": canonical_ref["sha256"],
        "finiteCheckpoint_sha256": args.checkpoint_sha,
        "enumActualFreeze_sha256": ACTUAL_FREEZE_SHA,
        "enumAdoption_sha256": actual["enumAdoption_sha256"],
        "knownEnumOriginRed_sha256": actual["knownEnumOriginRed_sha256"],
        "lateHandoffOnlyDiff": [HANDOFF],
        "featureAccepted": False,
        "wholeR11Accepted": False,
        "entryAccepted": False,
        "files": files,
    }
    freeze_raw = (json.dumps(freeze, indent=2) + "\n").encode()
    freeze_ref = ref(HERE / FULL_FREEZE_NAME, freeze_raw)
    checkpoint_ref = ref(HERE / CHECKPOINT_NAME, checkpoint_raw)
    generator_command = [
        "C:/Python314/python.exe",
        "-I",
        str(HERE / GENERATOR),
        "--checkpoint",
        str(HERE / CHECKPOINT_NAME),
        "--checkpoint-sha",
        args.checkpoint_sha,
        "--full-freeze",
        str(HERE / FULL_FREEZE_NAME),
        "--full-freeze-sha",
        freeze_ref["sha256"],
        "--out",
        str(HERE / BOOKKEEPING_NAME),
    ]
    runner_command = [
        "C:/Python314/python.exe",
        "-I",
        str(HERE / RUNNER),
        str(HERE / FULL_FREEZE_NAME),
        freeze_ref["sha256"],
    ]
    plan = {
        "schema": "same-r11-enum-repaired-authoritative-run2-launch-plan-v1",
        "status": "PREPARED_CACHE_ONLY_ROOT_REVIEW_AND_SEPARATE_EXECUTION_REQUIRED",
        "head": args.head,
        "fullFreeze": freeze_ref,
        "canonical": canonical_ref,
        "actualEnumFreeze": ref(HERE / ACTUAL_FREEZE, actual_raw),
        "checkpoint": checkpoint_ref,
        "bookkeepingOutput": (HERE / BOOKKEEPING_NAME).relative_to(ROOT).as_posix(),
        "generator": ref(HERE / GENERATOR, generator_raw),
        "generatorCommand": generator_command,
        "runner": ref(HERE / RUNNER, runner_raw),
        "runnerCommand": runner_command,
        "gateDirectory": ".cache/linux-gate/R11-PAPER-RISK-PROJECTION/run-0002",
        "requiredOrder": [
            "Root reviews newly generated freeze and commands",
            "Root separately executes exact pinned bookkeeping generator",
            "Root reviews actual eight-field bookkeeping and current945 remains exact",
            "Root separately executes pinned exclusive run2 wrapper",
        ],
        "helpersOrGateExecuted": False,
        "sharedFilesWritten": False,
        "wholeR11Accepted": False,
        "entryAccepted": False,
    }
    assert read(HERE / CHECKPOINT_NAME, args.checkpoint_sha) == checkpoint_raw
    assert read(HERE / ACTUAL_FREEZE, ACTUAL_FREEZE_SHA) == actual_raw
    assert git("rev-parse", "HEAD") == args.head and git("status", "--porcelain") == ""
    for name, meta in files.items():
        raw = read(ROOT / name)
        assert {"bytes": len(raw), "sha256": sha(raw)} == meta
    exclusive(HERE / CANONICAL_NAME, canonical_raw)
    exclusive(HERE / FULL_FREEZE_NAME, freeze_raw)
    exclusive(HERE / PLAN_NAME, (json.dumps(plan, indent=2) + "\n").encode())
    print(
        json.dumps(
            {
                "plan": str(HERE / PLAN_NAME),
                "plan_sha256": sha(read(HERE / PLAN_NAME)),
                "fullFreeze": freeze_ref,
                "canonical": canonical_ref,
                "helpersOrGateExecuted": False,
                "sharedFilesWritten": False,
            }
        )
    )


if __name__ == "__main__":
    main()
