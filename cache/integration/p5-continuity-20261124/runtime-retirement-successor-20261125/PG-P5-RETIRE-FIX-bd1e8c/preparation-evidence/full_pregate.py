"""Official full static pre-gate on one exact owned frozen source; no runtime launch."""

from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Owned pre-gate helper cwd differs from its derived worker")
CANON = Path("C:/Users/NSDAA/CRYPTO")
HEAD = sys.argv[1]
BASE = "83db567c7114f0ddf8d658543e190df3e8c0b139"
LABEL = "PG-P5-RETIRE-FIX-" + HEAD[:6]
PARENT = CANON / ".cache/integration/frozen"
FROZEN = PARENT / LABEL
OUT = CANON / ".cache/integration/p5-continuity-20261124/runtime-retirement-successor-20261125" / LABEL
sys.path.insert(0, str(CANON / "_wf/claude-85437152"))
spec = importlib.util.spec_from_file_location("owned_retirement_successor_workflow", CANON / "_wf/claude-85437152/qualify.py")
workflow = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = workflow
spec.loader.exec_module(workflow)


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


source = workflow.receipt.ident(ROOT)
assert source["head"] == HEAD and not source["status_porcelain"]
assert FROZEN.resolve().parent == PARENT.resolve() and not FROZEN.exists()
OUT.mkdir(parents=True, exist_ok=False)
proc = subprocess.run(["git", "worktree", "add", "--detach", str(FROZEN), HEAD], cwd=ROOT, capture_output=True)
(OUT / "worktree-add.stdout.txt").write_bytes(proc.stdout)
(OUT / "worktree-add.stderr.txt").write_bytes(proc.stderr)
assert proc.returncode == 0
before = workflow.receipt.ident(FROZEN)
assert before["head"] == HEAD and before["detached"] and not before["status_porcelain"]
tools = [CANON / "_wf/claude-85437152" / name for name in ("pregate.py", "qualify.py", "run_with_receipt.py")]
args = ["C:/Python314/python.exe", "-I", str(tools[0]), str(FROZEN), "--base", BASE]
save("plan.json", {"scope": "FULL_STATIC_PREPARATION_NOT_RUNTIME_QUALIFICATION", "head": HEAD, "base": BASE, "label": LABEL, "source": str(ROOT), "frozen": str(FROZEN), "before": before, "args": args, "tools": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in tools}, "runtime_or_linux_leg_launched": False})
task = ROOT / ".cache/runtime-retirement-fix-20261125"
evidence = OUT / "preparation-evidence"
shutil.copytree(task, evidence)
for path in task.rglob("*"):
    if path.is_file():
        assert path.read_bytes() == (evidence / path.relative_to(task)).read_bytes()
started = datetime.now(timezone.utc).isoformat()
proc = subprocess.run(args, cwd=FROZEN, capture_output=True)
(OUT / "stdout.txt").write_bytes(proc.stdout)
(OUT / "stderr.txt").write_bytes(proc.stderr)
after = workflow.receipt.ident(FROZEN)
save("result.json", {"scope": "FULL_STATIC_PREPARATION_NOT_RUNTIME_QUALIFICATION", "head": HEAD, "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(), "args": args, "exit": proc.returncode, "before": before, "after": after, "runtime_or_linux_leg_launched": False})
for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
    if line.startswith("MYPY-COMPLETE-REPORT "):
        report = Path(line.removeprefix("MYPY-COMPLETE-REPORT ")).resolve()
        assert report.parent == (CANON / ".cache/integration/pregate-reports").resolve() and report.name.startswith("mypy-" + HEAD[:10] + "-")
        shutil.copytree(report, OUT / "official-mypy-report")
assert workflow.receipt.unchanged(before, after) and not after["status_porcelain"]
archive, digest = workflow.archive_logs(OUT, FROZEN, LABEL)
save("archive.json", {"path": str(archive), "sha256": digest})
workflow.cleanup(FROZEN, PARENT, ROOT, before)
assert not FROZEN.exists()
save("cleanup.json", {"frozen": str(FROZEN), "removed": True, "terminal_pre_gate_exit": proc.returncode, "runtime_or_linux_leg_launched": False})
print(proc.stdout.decode("utf-8", errors="replace"))
print(proc.stderr.decode("utf-8", errors="replace"))
print(json.dumps({"exit": proc.returncode, "archive": str(archive), "sha256": digest, "frozen_removed": True, "runtime_or_linux_leg_launched": False}))
raise SystemExit(proc.returncode)
