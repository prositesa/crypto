"""Adopt the exact ready P7 three-path selected-target packet and check static tools."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
PACKAGE = CANON / ".cache/p7-claude-provider/continuation-20261124/native55-execution/repair-target-6680"
OUT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-target-adoption-v1"
CLAIM = "dd9b7cb2d4a7fb4f038863bd0776260b96bf0982"
if OUT.exists():
    raise RuntimeError("Preserve previous selected-target adoption")
manifest = PACKAGE / "repair-manifest.json"
if hashlib.sha256(manifest.read_bytes()).hexdigest() != "754c92af1ceed821a0f73a061957507f48e9837a74053496153080d9112b7a82":
    raise RuntimeError("P7 ready package changed")
data = json.loads(manifest.read_bytes())
patch = Path(data["patch"])
if patch.parent.resolve() != PACKAGE.resolve() or hashlib.sha256(patch.read_bytes()).hexdigest() != "b17ff61a0167524a03ed0d6d28176247b1eb76ea1e7d37922a5ed041a13d0599":
    raise RuntimeError("Unexpected selected-target patch")


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


if git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain"):
    raise RuntimeError("Only the exact clean ownership claim may adopt")
expected = {"scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_precondition.py", "tests/unit/scaffold/test_linux_gate_retire.py"}
if {row["path"] for row in data["files"]} != expected:
    raise RuntimeError("Unexpected source packet scope")
for row in data["files"]:
    if hashlib.sha256((REPO / row["path"]).read_bytes()).hexdigest() != row["base_sha256"]:
        raise RuntimeError("Actual source differs from exact P7 base")
    candidate = Path(row["candidate"])
    if not candidate.resolve().is_relative_to(PACKAGE.resolve()) or hashlib.sha256(candidate.read_bytes()).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Candidate source bytes differ")
git("apply", "--check", "--whitespace=error-all", str(patch))
OUT.mkdir()
git("apply", "--whitespace=error-all", str(patch))
git("apply", "--reverse", "--check", "--whitespace=error-all", str(patch))
rows = {}
for row in data["files"]:
    digest = hashlib.sha256((REPO / row["path"]).read_bytes()).hexdigest()
    if digest != row["candidate_sha256"]:
        raise RuntimeError("Actual applied bytes differ from ready candidate")
    rows[row["path"]] = {"before_sha256": row["base_sha256"], "after_sha256": digest, "p7_byte_exact": True}
if set(git("diff", "--name-only").decode().splitlines()) != expected:
    raise RuntimeError("Preserve unexpected source edits")
(OUT / "patch-applied.json").write_bytes((json.dumps({"status": "APPLIED_STATIC_PENDING_RUNTIME_UNRUN", "claim": CLAIM, "rows": rows, "patch_sha256": data["patch_sha256"]}, indent=2) + "\n").encode())
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache"]
    if operation == "format":
        argv.append("--check")
    run = subprocess.run([*argv, *rows], cwd=REPO, capture_output=True, timeout=120)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *rows], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"status": "ACTUAL_SOURCE_STATIC_ONLY_RUNTIME_UNRUN", "claim": CLAIM, "rows": rows, "reports": reports,
         "protection": "Exact closed selected endpoint+hostname; no production/alias admission; unchanged real OS/deadline/FD/cleanup guards", "p7_execution_owner": True, "windows_product_tests_run": False}
(OUT / "result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
for file in OUT.glob("*.txt"):
    content = file.read_text(encoding="utf-8", errors="replace")
    if content:
        print(file.name + "\n" + content[-5000:])
raise SystemExit(1 if any(row["exit"] for row in reports) else 0)
