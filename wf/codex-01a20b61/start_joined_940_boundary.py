"""One current joined Core/projection/Hub/Portal diagnostic plus full static boundary."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("static", "diagnostic"))
args = parser.parse_args()
C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "9407363d28e64038458d272791fecbd93140ddac"
AREA = C / ".cache/integration/p6-core-trade-adapter-01a20b61/joined-940-boundary-v1"
LABEL = "DIAG-P6-JOIN-940-B"
FROZEN = C / ".cache/integration/frozen" / LABEL
REF = "codex/diag-p6-join-940-01a20b61-never-merge"

def git(*values, cwd=W):
    return subprocess.run(["git", "-C", str(cwd), *values], check=True, capture_output=True).stdout
if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain"):
    raise RuntimeError("Require exact clean current joined source")
AREA.mkdir(exist_ok=True)
if args.mode == "static":
    out = AREA / "static"
    out.mkdir()
    command = [sys.executable, "-I", str(C / "_wf/claude-85437152/pregate.py"), str(W), "--base", "8a9fbaa6362605822bbd039cea93d5e175074291"]
    with (out / "stdout.txt").open("xb") as stdout, (out / "stderr.txt").open("xb") as stderr:
        p = subprocess.Popen(command, cwd=C, stdout=stdout, stderr=stderr)
        (out / "process.json").write_bytes((json.dumps({"pid": p.pid, "terminal": False, "source": HEAD}) + "\n").encode())
        code = p.wait()
    result = {"pid": p.pid, "terminal": True, "exit": code, "source": HEAD, "static_only": True}
    (out / "process.json").write_bytes((json.dumps(result) + "\n").encode())
    print(json.dumps(result))
    if code:
        print((out / "stdout.txt").read_text(encoding="utf-8", errors="replace")[-10000:])
        print((out / "stderr.txt").read_text(encoding="utf-8", errors="replace")[-4000:])
    raise SystemExit(code)
selectors = [
    "tests/unit/service/test_trade_core_dispatch.py",
    "tests/unit/service/test_brain_portal_view.py",
    "tests/unit/marketdata/test_trade_display_owner.py::test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks",
    "tests/unit/dash/test_server.py",
    "tests/unit/dash/test_http_trade.py",
    "tests/unit/dash/test_http_market_stream.py",
]
if FROZEN.exists() or (AREA / "diagnostic-preparation.json").exists():
    raise RuntimeError("Preserve prior diagnostic attempt")
git("push", "origin", f"{HEAD}:refs/heads/{REF}")
tracking = f"refs/remotes/origin/{REF}"
if git("rev-parse", "--verify", tracking).decode().strip() != HEAD:
    raise RuntimeError("Saved immutable source not proved")
git("worktree", "add", "--detach", str(FROZEN), HEAD)
reason = f"Codex01a20b61 owned {LABEL}; diagnostic only; archive before removal"
git("worktree", "lock", "--reason", reason, str(FROZEN))
if git("status", "--porcelain", cwd=FROZEN) or git("rev-parse", "--abbrev-ref", "HEAD", cwd=FROZEN).strip() != b"HEAD":
    raise RuntimeError("Frozen source not exact clean detached")
proof = {"label": LABEL, "source": HEAD, "frozen": str(FROZEN), "saved_tracking_ref": tracking,
         "selectors": selectors, "target": "x86", "native_jobs": 0, "grade": "DIAGNOSTIC_NOT_QUALIFYING",
         "limits": "Unit dispatcher below peer admission plus real UID1000 denial; actualHub separately and Portal controlled-channel/TLS controls. This is not whole real allowed-UID Core+Hub+Portal/default acceptance."}
(AREA / "diagnostic-preparation.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof), flush=True)
run = subprocess.run([sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"), str(FROZEN), LABEL, "--leg", "B", "--diagnostic", "--", *selectors], cwd=C)
raise SystemExit(run.returncode)
