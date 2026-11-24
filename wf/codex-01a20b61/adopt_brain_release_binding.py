"""Adopt the six-path original brain CLI-only binding and run static tools."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
PACK = CANON / ".cache/p7-claude-provider/continuation-20261124/brain-role-acceptance"
OUT = CANON / ".cache/integration/p6-version-simplify-01a20b61/brain-release-binding-adoption-v1"
CLAIM = "d9d401947739415202b27539e66bf7dbb93bafb3"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout
if OUT.exists() or git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain"):
    raise RuntimeError("Require exact clean new claim")
manifest = PACK / "SOURCE_PACKAGE.json"
if sha(manifest.read_bytes()) != "5c21dc83feeb79547c217a248e9f916865e2b60c3fd935f9c8a41355fc907f49":
    raise RuntimeError("Source packet changed")
data = json.loads(manifest.read_bytes())
patch = PACK / "brain-role-cli-only.full-index.patch"
if sha(patch.read_bytes()) != "2b9fe6b6792811b7d0a422df6fa34eefa74a13d70177e8b18e643d6724b4aa20":
    raise RuntimeError("Source patch changed")
paths = [row["path"] for row in data["paths"]]
if len(paths) != 6 or set(paths) != {"deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "tests/unit/deploy/test_cli_release_transport.py", "tests/unit/deploy/test_brain_helper_barrier.py", "tests/unit/deploy/test_brain_runtime_policy.py", "tests/unit/deploy/test_brain_clock_daemon_relay.py"}:
    raise RuntimeError("Unexpected source scope")
for row in data["paths"]:
    if sha((REPO / row["path"]).read_bytes()) != row["base_sha256"] or sha((PACK / "candidate" / row["path"]).read_bytes()) != row["target_sha256"]:
        raise RuntimeError("Actual base or candidate moved")
git("apply", "--check", "--whitespace=error-all", str(patch))
OUT.mkdir()
git("apply", "--whitespace=error-all", str(patch))
git("apply", "--reverse", "--check", str(patch))
rows = {}
for row in data["paths"]:
    actual = sha((REPO / row["path"]).read_bytes())
    if actual != row["target_sha256"]:
        raise RuntimeError("Applied bytes differ from exact packet")
    rows[row["path"]] = {"before": row["base_sha256"], "after": actual}
if set(git("diff", "--name-only").decode().splitlines()) != set(paths):
    raise RuntimeError("Preserve unexpected source edits")
proof = {"status": "ACTUAL_SOURCE_PATCHED_STATIC_PENDING_RUNTIME_UNRUN", "claim": CLAIM, "rows": rows,
         "native55_inputs_changed": False, "windows_product_tests_run": False, "p7_execution_owner": True}
(OUT / "patch-applied.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
reports = []
for op in ("check", "format"):
    command = [str(CANON / ".venv/Scripts/ruff.exe"), op, "--no-cache"]
    if op == "format":
        command.append("--check")
    result = subprocess.run([*command, *paths], cwd=REPO, capture_output=True, timeout=120)
    (OUT / f"ruff-{op}.stdout.txt").write_bytes(result.stdout)
    (OUT / f"ruff-{op}.stderr.txt").write_bytes(result.stderr)
    reports.append({"tool": op, "exit": result.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
result = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(result.stdout)
(OUT / "mypy.stderr.txt").write_bytes(result.stderr)
reports.append({"tool": "mypy", "exit": result.returncode})
proof["reports"] = reports
(OUT / "static-result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for item in OUT.glob("*.txt"):
    content = item.read_text(encoding="utf-8", errors="replace")
    if content:
        print(item.name + "\n" + content[-4500:])
raise SystemExit(int(any(row["exit"] for row in reports)))
