"""Adopt the exact measured note-bearing fixture repair without touching its installer."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-version-01a20b61"
P = C / ".cache/p7-claude-provider/continuation-20261124/native55-execution/repair-notes-81dd"
O = C / ".cache/integration/p6-version-simplify-01a20b61/native55-notes-adoption-v1"
CLAIM = "a127544971bfac92a24a8457acfe15fcc158e2f0"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
if O.exists() or git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain"):
    raise RuntimeError("Require exact clean note-repair claim")
m = P / "repair-manifest.json"
if sha(m.read_bytes()) != "d994d43fd143e9bc666e29042de69210c221828435fcb197dd0142b87768b1e8":
    raise RuntimeError("Pinned source packet changed")
d = json.loads(m.read_bytes())
patch = P / "native55-notes-81dd.full-index.patch"
if sha(patch.read_bytes()) != "3388451e26a067d63b1456c584f1d84892f1be5b308744c1308d72ecdc3237ef":
    raise RuntimeError("Pinned source patch changed")
paths = [row["path"] for row in d["files"]]
if set(paths) != {"tests/unit/deploy/test_brain_cli_install.py", "scripts/linux_cli_install_control.py", "tests/unit/scaffold/test_linux_cli_install_control.py"}:
    raise RuntimeError("Unexpected note-repair source scope")
for row in d["files"]:
    if sha((W / row["path"]).read_bytes()) != row["base_sha256"] or sha(Path(row["candidate"]).read_bytes()) != row["candidate_sha256"]:
        raise RuntimeError("Actual source or candidate differs")
git("apply", "--check", "--whitespace=error-all", str(patch))
O.mkdir()
git("apply", "--whitespace=error-all", str(patch))
git("apply", "--reverse", "--check", str(patch))
rows = {}
for row in d["files"]:
    actual = sha((W / row["path"]).read_bytes())
    if actual != row["candidate_sha256"]:
        raise RuntimeError("Actual repair differs from exact proposal")
    rows[row["path"]] = {"before": row["base_sha256"], "after": actual}
if set(git("diff", "--name-only").decode().splitlines()) != set(paths):
    raise RuntimeError("Preserve unexpected source changes")
proof = {"status": "ACTUAL_NOTES_REPAIR_STATIC_PENDING_LINUX_UNRUN", "claim": CLAIM, "rows": rows,
         "production_installer_unchanged": True, "native55_controls_55_preserved": True,
         "native_test2_namespace_held": True, "p7_execution_and_official_disposition_owner": True,
         "windows_product_tests_run": False}
(O / "patch-applied.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
reports = []
for op in ("check", "format"):
    argv = [str(C / ".venv/Scripts/ruff.exe"), op, "--no-cache"]
    if op == "format":
        argv.append("--check")
    r = subprocess.run([*argv, *paths], cwd=W, capture_output=True, timeout=120)
    (O / f"ruff-{op}.stdout.txt").write_bytes(r.stdout)
    (O / f"ruff-{op}.stderr.txt").write_bytes(r.stderr)
    reports.append({"tool": op, "exit": r.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(O / "mypy-cache")
r = subprocess.run([str(C / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths], cwd=W, env=env, capture_output=True, timeout=300)
(O / "mypy.stdout.txt").write_bytes(r.stdout)
(O / "mypy.stderr.txt").write_bytes(r.stderr)
reports.append({"tool": "mypy", "exit": r.returncode})
proof["reports"] = reports
(O / "static-result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for f in O.glob("*.txt"):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if raw:
        print(f.name + "\n" + raw[-4000:])
raise SystemExit(int(any(row["exit"] for row in reports)))
