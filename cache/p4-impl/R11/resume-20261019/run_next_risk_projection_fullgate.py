"""Run the existing authoritative gate on one explicit clean committed945 freeze."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LABEL = "R11-PAPER-RISK-PROJECTION"
PREFIX = HERE / "next-risk-projection-fullgate-run1"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=ROOT).decode().strip()

def exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)

def main():
    assert len(sys.argv) == 3
    freeze_path = Path(sys.argv[1]).resolve(strict=True)
    assert freeze_path.is_relative_to(HERE)
    raw = freeze_path.read_bytes()
    assert digest(raw) == sys.argv[2]
    freeze = json.loads(raw)
    assert len(freeze["files"]) == 945
    assert git("rev-parse", "HEAD") == git("rev-parse", "origin/main") == freeze["head"]
    assert not git("status", "--porcelain")
    assert set(git("ls-files").splitlines()) == set(freeze["files"])
    def inventory():
        for name, pin in freeze["files"].items():
            actual = (ROOT / name).read_bytes()
            assert {"bytes": len(actual), "sha256": digest(actual)} == pin, name
    inventory()
    assert not (ROOT / ".cache/linux-gate" / LABEL).exists(), "new label only"
    output_paths = {name: Path(str(PREFIX) + suffix) for name, suffix in (
        ("invocation", "-invocation.json"), ("stdout", ".stdout"),
        ("stderr", ".stderr"), ("result", "-outer-result.json"))}
    assert not any(path.exists() for path in output_paths.values())
    command = ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "gate", "--label", LABEL]
    start = {"schema": "actual-authoritative-gate-invocation-v1", "at": datetime.now(timezone.utc).isoformat(), "head": freeze["head"], "freeze": str(freeze_path), "freeze_sha256": sys.argv[2], "command": command, "runner_sha256": digest(Path(__file__).read_bytes())}
    exclusive(output_paths["invocation"], (json.dumps(start, indent=2) + "\n").encode())
    print("START " + LABEL + " " + start["at"], flush=True)
    done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=5400)
    exclusive(output_paths["stdout"], done.stdout)
    exclusive(output_paths["stderr"], done.stderr)
    inventory()
    assert freeze_path.read_bytes() == raw
    assert git("rev-parse", "HEAD") == freeze["head"]
    assert not git("status", "--porcelain")
    result = {"schema": "actual-authoritative-gate-outer-result-v1", "at": datetime.now(timezone.utc).isoformat(), "head": freeze["head"], "freeze_sha256": sys.argv[2], "exit_code": done.returncode, "command": command, "all945BeforeAfterExact": True, "output": done.stdout.decode("utf-8", errors="strict"), "stdout": {"path": str(output_paths["stdout"]), "sha256": digest(done.stdout), "bytes": len(done.stdout)}, "stderr": {"path": str(output_paths["stderr"]), "sha256": digest(done.stderr), "bytes": len(done.stderr)}}
    exclusive(output_paths["result"], (json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps({key: value for key, value in result.items() if key != "output"}))
    print(result["output"][-6500:])
    if done.stderr:
        print(done.stderr.decode("utf-8", errors="replace")[-2500:], file=sys.stderr)
    return done.returncode

if __name__ == "__main__":
    raise SystemExit(main())
