"""Measure the existing uncertain durable STOP case on its dedicated native target."""

from datetime import UTC, datetime
import ast
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/p6-closure-01a20b61"
HEAD = "b7f996ed01e01db708905755690ba29aa445e77b"
LABEL = "DIAG-P6-CONTROL-IO-TEST-B"
FROZEN = CANON / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-control-io-test-01a20b61-never-merge"
AREA = CANON / ".cache/integration/p6-journal-read-01a20b61/native-control-io-v1"
TEST = "tests/unit/service/test_control_runtime.py"
NODE = "test_real_system_clock_default_16mib_prefix_and_stop_observation"


def git(*args, cwd=CANON):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True).stdout


def observation(leaf):
    code = (
        "import datetime,json,os,pathlib; "
        "p=pathlib.Path('/proc'); "
        "print(json.dumps({'utc':datetime.datetime.now(datetime.UTC).isoformat(),"
        "'cpus':os.cpu_count(),'loadavg':(p/'loadavg').read_text(encoding='ascii').strip(),"
        "'memory':{a.split(':',1)[0]:a.split(':',1)[1].strip() for a in "
        "(p/'meminfo').read_text(encoding='ascii').splitlines() if a.split(':',1)[0] "
        "in ('MemTotal','MemAvailable','SwapTotal','SwapFree')}}))"
    )
    ssh = Path(os.environ["SystemRoot"]) / "System32/OpenSSH/ssh.exe"
    result = subprocess.run([
        str(ssh), "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o",
        "StrictHostKeyChecking=accept-new", "--", "root@172.31.0.3",
        "python3 -I -c " + shlex.quote(code),
    ], timeout=30, capture_output=True)
    value = {"local_utc": datetime.now(UTC).isoformat(), "target": "test", "ssh_exit": result.returncode}
    if result.returncode == 0:
        value["host"] = json.loads(result.stdout)
    else:
        value["stderr"] = result.stderr.decode(errors="replace")
    (AREA / leaf).write_bytes((json.dumps(value, indent=2) + "\n").encode())
    if result.returncode:
        raise RuntimeError("Fresh load observation failed before/after native case")


if AREA.exists() or FROZEN.exists():
    raise RuntimeError("Preserve prior native observation")
if git("rev-parse", "HEAD", cwd=SOURCE).decode().strip() != HEAD or git("status", "--porcelain", cwd=SOURCE):
    raise RuntimeError("Current exact clean source changed")
debt = json.loads((CANON / ".cache/integration/p6-journal-read-01a20b61/control-io-debt.json").read_bytes())
proof = {}
for path, expected in debt["control_paths_byte_identical_to_base"].items():
    actual = hashlib.sha256(git("show", HEAD + ":" + path)).hexdigest()
    if actual != expected:
        raise RuntimeError("Control input changed: " + path)
    proof[path] = actual
tree = ast.parse(git("show", HEAD + ":" + TEST).decode())
if len([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == NODE]) != 1:
    raise RuntimeError("Exact existing native observation selector absent")
AREA.mkdir()
observation("load-before.json")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
saved_tracking_ref = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", saved_tracking_ref).decode().strip() != HEAD:
    raise RuntimeError("The saved remote tracking reference is not the exact source")
git("worktree", "add", "--detach", str(FROZEN), HEAD)
reason = f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal"
git("worktree", "lock", "--reason", reason, str(FROZEN))
if git("status", "--porcelain", cwd=FROZEN) or git("rev-parse", "--abbrev-ref", "HEAD", cwd=FROZEN).strip() != b"HEAD":
    raise RuntimeError("Native frozen boundary failed")
reason = (
    "Real router NVMe/CPU and concurrent prefix-reader STOP durability timing is unresolved: "
    "unchanged x86 case measured 133646373ns on first run and 731222965ns/500ms refusal on second. "
    "One existing native observation with actual load; retain original deadline and actual refusal."
)
data = {"label": LABEL, "head": HEAD, "frozen": str(FROZEN), "saved_ref": saved_tracking_ref,
        "grade": "DIAGNOSTIC_NOT_QUALIFYING", "target": "test", "native_jobs": 1,
        "router_reason": reason, "unchanged_actual_control_inputs": proof,
        "selector": TEST + "::" + NODE, "source_edited": False, "phase_accepted": False}
(AREA / "preparation.json").write_bytes((json.dumps(data, indent=2) + "\n").encode())
print(json.dumps(data), flush=True)
run = subprocess.run([
    sys.executable, "-I", str(CANON / "_wf/claude-85437152/qualify.py"), str(FROZEN), LABEL,
    "--leg", "B", "--target", "test", "--diagnostic", "--router-reason", reason,
    "--", TEST + "::" + NODE,
], cwd=CANON)
observation("load-after.json")
(AREA / "terminal.json").write_bytes((json.dumps({"exit": run.returncode, "utc": datetime.now(UTC).isoformat()}) + "\n").encode())
raise SystemExit(run.returncode)
