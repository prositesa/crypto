"""Create late HANDOFF-only finite-to-full bookkeeping after the actual committed freeze.

Cache output only. Never modify HANDOFF, memory, product files or raw proof artifacts.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
HANDOFF = "docs/HANDOFF.md"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_ref(row):
    path = Path(row["path"])
    if not path.is_absolute():
        path = ROOT / path
    assert path.is_relative_to(ROOT)
    assert path.resolve(strict=True) == path.absolute()
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    raw = path.read_bytes()
    assert sha(raw) == row["sha256"]
    if "bytes" in row:
        assert len(raw) == row["bytes"]
    return path, raw, json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--checkpoint-sha", required=True)
    parser.add_argument("--full-freeze", required=True)
    parser.add_argument("--full-freeze-sha", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    cp_path, cp_raw, checkpoint = read_ref({"path": args.checkpoint, "sha256": args.checkpoint_sha})
    full_path, full_raw, full = read_ref({"path": args.full_freeze, "sha256": args.full_freeze_sha})
    assert checkpoint["schema"] == "same-r11-risk-projection-finite-checkpoint-v1"
    assert (
        checkpoint["featureAccepted"]
        is checkpoint["wholeR11Accepted"]
        is checkpoint["entryAccepted"]
        is False
    )
    assert checkpoint["sourceFiveUnchanged"] is checkpoint["all944NonHandoffUnchanged"] is True
    _, _, actual = read_ref(checkpoint["actualFreeze"])
    assert len(actual["files"]) == len(full["files"]) == 945
    assert set(actual["files"]) == set(full["files"])
    assert {name for name in full["files"] if full["files"][name] != actual["files"][name]} <= {
        HANDOFF
    }
    assert full["files"][HANDOFF]["sha256"] == checkpoint["afterHandoffSha256"]
    runs = {}
    for leg in ("windows", "linux"):
        _, _, run = read_ref(checkpoint[leg]["runFreeze"])
        _, _, proof = read_ref(checkpoint[leg]["proof"])
        assert run["files"] == actual["files"]
        assert proof["complete"] is True and proof["pytest_exit"] == 0
        assert (
            proof["source_after"]
            == proof["runtime_after"]
            == {name: row["sha256"] for name, row in run["files"].items()}
        )
        runs[leg] = run
    for name, meta in full["files"].items():
        path = ROOT / name
        assert path.resolve(strict=True) == path.absolute()
        assert path.is_file() and not path.is_symlink() and not path.is_junction()
        raw = path.read_bytes()
        assert {"bytes": len(raw), "sha256": sha(raw)} == meta, name
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    assert head == full["head"]
    assert not subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "status", "--porcelain"], cwd=ROOT
    )
    value = {
        "schema": "same-r11-risk-projection-finite-handoff-bookkeeping-v1",
        "path": HANDOFF,
        "full_freeze_sha256": args.full_freeze_sha,
        "windows_proof_sha256": checkpoint["windows"]["proof"]["sha256"],
        "linux_proof_sha256": checkpoint["linux"]["proof"]["sha256"],
        "windows_run_freeze_sha256": checkpoint["windows"]["runFreeze"]["sha256"],
        "linux_run_freeze_sha256": checkpoint["linux"]["runFreeze"]["sha256"],
        "windows_before_sha256": runs["windows"]["files"][HANDOFF]["sha256"],
        "linux_before_sha256": runs["linux"]["files"][HANDOFF]["sha256"],
        "after_sha256": full["files"][HANDOFF]["sha256"],
        "checkpoint_sha256": args.checkpoint_sha,
        "oldArtifactsRelabeled": False,
    }
    assert cp_path.read_bytes() == cp_raw and full_path.read_bytes() == full_raw
    output = Path(args.out)
    if not output.is_absolute():
        output = ROOT / output
    assert output.is_relative_to(ROOT / ".cache")
    assert output.parent.resolve(strict=True) == output.parent.absolute()
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
    print(
        json.dumps(
            {
                "path": str(output),
                "sha256": sha(output.read_bytes()),
                "schema": value["schema"],
                "sharedFilesWritten": False,
            }
        )
    )


if __name__ == "__main__":
    main()
