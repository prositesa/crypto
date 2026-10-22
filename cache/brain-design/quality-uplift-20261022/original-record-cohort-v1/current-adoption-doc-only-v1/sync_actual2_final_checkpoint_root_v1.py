"""Capture one ordinary synchronizer attempt; never break its lock."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
attempt = int(sys.argv[1])
assert attempt in (1, 2, 3) and ROOT.name == "CRYPTO"
base = HERE / ("actual2-final-checkpoint-sync-attempt" + str(attempt))
result_path = base.with_suffix(".json")
assert not result_path.exists()
command = ["C:/Python314/python.exe", "-I", "scripts/sync_state.py", "sync"]
before_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=600, check=False)
stdout_path, stderr_path = Path(str(base) + ".stdout.txt"), Path(str(base) + ".stderr.txt")
assert not stdout_path.exists() and not stderr_path.exists()
stdout_path.write_bytes(done.stdout)
stderr_path.write_bytes(done.stderr)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
result = {"command": command, "exit": done.returncode, "head_before": before_head,
          "stdout_sha256": sha(stdout_path), "stderr_sha256": sha(stderr_path),
          "lock_broken_or_holder_stopped": False}
result_path.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"result": str(result_path), "sha256": sha(result_path), "exit": done.returncode}))
print(done.stdout.decode("utf-8", errors="replace"))
print(done.stderr.decode("utf-8", errors="replace"))
raise SystemExit(done.returncode)
