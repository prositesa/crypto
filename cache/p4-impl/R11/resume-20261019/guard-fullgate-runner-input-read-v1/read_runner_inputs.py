"""Read existing gate snapshots only; no product imports, tests or container file writes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p4-impl/R11/resume-20261019"
FREEZE = CACHE / "guard-combined-final-fullgate-running-freeze-v1.json"
FREEZE_SHA = "7df74873fbb68596000d859a9b60cf7d4c0d004fe3d017b3fb8b85fb346a4ade"
HEAD = "dc7ac66c24f1238d181e81b265cd06bfb667ed39"
LABEL = "USER-RISK-DISSENT"
INNER = r'''
import hashlib,json,pathlib,stat,sys
payload=json.load(sys.stdin)
expected=payload["files"]
assert len(expected)==948
actual={}
mismatches=[]
for name,wanted in sorted(expected.items()):
    relative=pathlib.PurePosixPath(name)
    assert not relative.is_absolute() and ".." not in relative.parts
    path=pathlib.Path("/work") / relative
    try:
        assert stat.S_ISREG(path.lstat().st_mode)
        raw=path.read_bytes()
        got={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        actual[name]=got
        if got!=wanted:mismatches.append({"path":name,"expected":wanted,"actual":got})
    except Exception as error:
        mismatches.append({"path":name,"errorType":type(error).__name__})
def digest_map(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
print(json.dumps({"expectedCount":len(expected),"readCount":len(actual),"allExact":not mismatches,"mismatches":mismatches,"expectedCombinedSha256":digest_map(expected),"actualCombinedSha256":digest_map(actual)},sort_keys=True))
'''
INSPECT = ('{"id":{{json .Id}},"name":{{json .Name}},"labels":{{json .Config.Labels}},'
           '"command":{{json .Config.Cmd}},"status":{{json .State.Status}},'
           '"startedAt":{{json .State.StartedAt}},"mounts":{{json .Mounts}}}')


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def command(args: list[str], data: bytes | None = None) -> bytes:
    done = subprocess.run(args, input=data, capture_output=True, cwd=ROOT, timeout=60, check=False)
    if done.returncode:
        raise RuntimeError(f"{args[0]} {args[1]} exit {done.returncode}: " + done.stderr.decode(errors="replace")[:2000])
    return done.stdout


def inspect(ident: str, freeze_at: datetime) -> dict[str, object]:
    meta = json.loads(command(["docker", "inspect", "--format", INSPECT, ident]))
    assert meta["id"] == ident and meta["status"] == "running"
    assert meta["name"] in {"/trader-linux-slot-0", "/trader-linux-slot-1", "/trader-linux-slot-2"}
    labels = meta["labels"]
    assert labels["trader.linux-gate"] == "1" and labels["trader.linux-gate.label"] == LABEL
    step = labels["trader.linux-gate.step"]
    assert step in {"tools", "pytest-A", "pytest-B"}
    expected_command = ["/opt/venv/bin/python", "-I", "/src/scripts/linux_gate.py", "inner"]
    expected_command += ["tools", "--"] if step == "tools" else [f"--leg={step[-1]}", "pytest", "--"]
    assert meta["command"] == expected_command
    assert datetime.fromisoformat(meta["startedAt"].replace("Z", "+00:00")) < freeze_at
    source_mounts = [mount for mount in meta["mounts"] if mount["Destination"] == "/src"]
    assert len(source_mounts) == 1
    source_mount = source_mounts[0]
    assert source_mount["Type"] == "bind" and source_mount["RW"] is False
    allowed_sources = {str(ROOT).replace("\\", "/").lower(), "/host_mnt/c/users/nsdaa/crypto"}
    assert source_mount["Source"].replace("\\", "/").rstrip("/").lower() in allowed_sources
    assert not any(mount["Destination"] == "/work" for mount in meta["mounts"])
    return meta


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    assert output.is_relative_to(CACHE.resolve()) and not output.exists() and output.parent.is_dir()
    receipt: dict[str, object] = {"schema": "existing-gate-runner-input-read-v1", "startedAt": datetime.now(timezone.utc).isoformat(), "label": LABEL, "run": "run-0006", "head": HEAD, "containers": [], "status": "UNRESOLVED", "prelaunchFreezeClaim": False, "wholeR11Accepted": False}
    exit_code = 1
    try:
        raw = FREEZE.read_bytes()
        assert digest(raw) == FREEZE_SHA
        freeze = json.loads(raw)
        assert freeze["head"] == freeze["originMain"] == HEAD and freeze["count"] == len(freeze["files"]) == 948
        assert freeze["gateLabel"] == LABEL and freeze["gateRun"] == "run-0006"
        current_head = command(["git", "rev-parse", "HEAD"]).decode().strip()
        origin = command(["git", "rev-parse", "refs/remotes/origin/main"]).decode().strip()
        assert current_head == origin == HEAD
        assert not command(["git", "status", "--porcelain", "--untracked-files=no"]).strip()
        tracked = set(command(["git", "ls-files", "-z"]).decode().rstrip("\0").split("\0"))
        assert tracked == set(freeze["files"])
        for name, expected in freeze["files"].items():
            local = (ROOT / name).read_bytes()
            assert {"bytes": len(local), "sha256": digest(local)} == expected, name
        receipt["host948ExactCleanCommittedHead"] = True
        ids = command(["docker", "ps", "--no-trunc", "--filter", "status=running", "--filter", f"label=trader.linux-gate.label={LABEL}", "--format", "{{.ID}}"]).decode().splitlines()
        assert 1 <= len(ids) <= 3 and len(ids) == len(set(ids))
        assert all(re.fullmatch(r"[0-9a-f]{64}", ident) for ident in ids)
        freeze_at = datetime.fromisoformat(freeze["at"].replace("Z", "+00:00"))
        payload = json.dumps({"files": freeze["files"]}, sort_keys=True).encode()
        seen: set[str] = set()
        for ident in ids:
            before = inspect(ident, freeze_at)
            step = before["labels"]["trader.linux-gate.step"]
            assert step not in seen
            seen.add(step)
            result = json.loads(command(["docker", "exec", "-i", ident, "/opt/venv/bin/python", "-I", "-c", INNER], payload))
            after = inspect(ident, freeze_at)
            assert before == after
            receipt["containers"].append({"metadata": before, "readback": result, "sameContainerMetadataBeforeAfter": True})
            assert result["expectedCount"] == result["readCount"] == 948 and result["allExact"]
            assert result["expectedCombinedSha256"] == result["actualCombinedSha256"]
        assert {"pytest-A", "pytest-B"} <= seen
        assert FREEZE.read_bytes() == raw
        receipt["freeze"] = {"path": str(FREEZE), "sha256": FREEZE_SHA, "at": freeze["at"], "timing": freeze["timing"]}
        receipt["missingSteps"] = sorted({"tools", "pytest-A", "pytest-B"} - seen)
        receipt["allThreeRunnerSnapshotsProven"] = len(seen) == 3
        receipt["status"] = "AVAILABLE_RUNNER_SNAPSHOTS_EXACT"
        receipt["limitation"] = "This reads existing /work files during the run, not a prelaunch hash manifest. An already removed tools container cannot be recovered by this readback. No tool result or final gate acceptance is minted."
        exit_code = 0
    except Exception as error:
        receipt["status"] = "RED_UNRESOLVED"
        receipt["error"] = {"type": type(error).__name__, "message": str(error)}
    receipt["finishedAt"] = datetime.now(timezone.utc).isoformat()
    encoded = (json.dumps(receipt, indent=2) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(encoded)
    print(json.dumps({"status": receipt["status"], "receipt": str(output), "sha256": digest(encoded), "containersRead": len(receipt["containers"]), "missingSteps": receipt.get("missingSteps"), "allThreeRunnerSnapshotsProven": receipt.get("allThreeRunnerSnapshotsProven", False)}))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
