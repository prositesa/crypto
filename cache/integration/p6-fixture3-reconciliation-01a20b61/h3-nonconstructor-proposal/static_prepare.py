"""Static checks use the actual tracked target path, never the CACHE filename."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-fixture3-01a20b61")
CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
RELATIVE = "tests/hardening/h3/test_write_paths.py"
raw = (AREA / "test_write_paths.py").read_bytes()
ruff = CANON / ".venv/Scripts/ruff.exe"
rows = []
commands = (
    ("ruff", [str(ruff), "check", "--no-cache", "--stdin-filename", RELATIVE, "-"], raw),
    ("format", [str(ruff), "format", "--check", "--stdin-filename", RELATIVE, "-"], raw),
    ("apply", ["git", "apply", "--check", str(AREA / "H3-NONCONSTRUCTOR.patch")], None),
)
for name, command, data in commands:
    result = subprocess.run(command, input=data, capture_output=True, cwd=ROOT, check=False)
    (AREA / f"{name}.stdout.txt").write_bytes(result.stdout)
    (AREA / f"{name}.stderr.txt").write_bytes(result.stderr)
    rows.append({"name": name, "exit": result.returncode, "command": command})
report = {"status": "CACHE_STATIC_ONLY_RUNTIME_UNRUN", "candidate_sha256": hashlib.sha256(raw).hexdigest(), "rows": rows, "tracked_source_sha256": hashlib.sha256((ROOT / RELATIVE).read_bytes()).hexdigest(), "initial_harness_correction": "Direct lint of CACHE path produced118 unrelated per-file/package-context errors; no candidate source result. Corrected wrapper fixes --stdin-filename to the real tracked path, exact binary input; no autofix or ignored rule."}
(AREA / "STATIC.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report))
raise SystemExit(0 if all(row["exit"] == 0 for row in rows) else 1)
