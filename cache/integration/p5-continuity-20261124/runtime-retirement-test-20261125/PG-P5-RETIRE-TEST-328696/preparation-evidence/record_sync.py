"""Run the normal sync unchanged and retain its original terminal result."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
if Path.cwd().resolve() != ROOT:
    raise RuntimeError("Owned sync helper cwd differs")
OUT = Path(__file__).resolve().parent / sys.argv[1]
OUT.mkdir(exist_ok=False)
args = ["C:/Python314/python.exe", "-I", "scripts/sync_state.py", "sync"]
started = datetime.now(timezone.utc).isoformat()
with (OUT / "stdout.txt").open("wb") as stdout, (OUT / "stderr.txt").open("wb") as stderr:
    proc = subprocess.run(args, cwd=ROOT, stdout=stdout, stderr=stderr)
result = {"args": args, "cwd": str(ROOT), "started": started, "finished": datetime.now(timezone.utc).isoformat(), "exit": proc.returncode}
(OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
print((OUT / "stdout.txt").read_text(encoding="utf-8", errors="replace"))
print((OUT / "stderr.txt").read_text(encoding="utf-8", errors="replace"))
raise SystemExit(proc.returncode)
