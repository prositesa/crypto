"""Run the full static predicate for the current joined repaired source."""

import json
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "1b840f3e65ce0aea406ccbe8e527936cc9a8e796"
O = C / ".cache/integration/p6-core-trade-adapter-01a20b61/joined-1b84-pregate-v1"
if O.exists():
    raise RuntimeError("Preserve prior predicate")
for a, expected in ((["rev-parse", "HEAD"], HEAD.encode()), (["status", "--porcelain", "--", ".", ":(exclude)**/bootstrap*.toml"], b"")):
    out = subprocess.run(["git", "-C", str(W), *a], check=True, capture_output=True).stdout.strip()
    if out != expected:
        raise RuntimeError("Require exact clean joined source")
O.mkdir()
argv = [sys.executable, "-I", str(C / "_wf/claude-85437152/pregate.py"), str(W), "--base", "8a9fbaa6362605822bbd039cea93d5e175074291"]
with (O / "stdout.txt").open("xb") as stdout, (O / "stderr.txt").open("xb") as stderr:
    p = subprocess.Popen(argv, cwd=C, stdout=stdout, stderr=stderr)
    (O / "process.json").write_bytes((json.dumps({"pid": p.pid, "terminal": False, "head": HEAD, "argv": argv}) + "\n").encode())
    code = p.wait()
end_head = subprocess.run(["git", "-C", str(W), "rev-parse", "HEAD"], check=True, capture_output=True).stdout.decode().strip()
end_status = subprocess.run(["git", "-C", str(W), "status", "--porcelain", "--", ".", ":(exclude)**/bootstrap*.toml"], check=True, capture_output=True).stdout
source_unchanged = end_head == HEAD and not end_status
result = {"pid": p.pid, "terminal": True, "exit": code if source_unchanged else 3, "head": HEAD, "end_head": end_head, "source_unchanged": source_unchanged, "static_only": True, "runtime_launched": False}
(O / "process.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result))
if code:
    print((O / "stdout.txt").read_text(encoding="utf-8", errors="replace")[-13000:])
    print((O / "stderr.txt").read_text(encoding="utf-8", errors="replace")[-3000:])
raise SystemExit(result["exit"])
