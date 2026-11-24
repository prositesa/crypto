"""Static verification of actual released joined source; no product imports or tests."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
OUT = CANON / ".cache/integration/p6-schema-export-01a20b61/registered-static-v1"
OUT.mkdir(exist_ok=False)


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


relative = "src/trader/store/migrate.py"
old = git("show", "09a9429803a963fb295e61da193b30ff48e12dcb:" + relative)
actual = (REPO / relative).read_bytes()
inverse = actual.replace(b'    "market.db": ((5, "0005_market.sql"),),\n', b"", 1).replace(b'    MARKET = "market.db"\n', b"", 1)
if inverse != old or b'(5, "0005_order_machine.sql"),' not in actual:
    raise RuntimeError("Two additive registrations did not preserve all existing registry bytes")
base = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"
changed = git("diff", "--name-only", base).decode().splitlines()
selected = [name for name in changed if name.endswith(".py")]
reports = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache"]
    if operation == "format":
        argv.append("--check")
    run = subprocess.run([*argv, *selected], cwd=REPO, capture_output=True, timeout=120)
    (OUT / f"ruff-{operation}.stdout.txt").write_bytes(run.stdout)
    (OUT / f"ruff-{operation}.stderr.txt").write_bytes(run.stderr)
    reports.append({"name": operation, "exit": run.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run([str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *selected], cwd=REPO, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
reports.append({"name": "mypy", "exit": run.returncode})
proof = {"grade": "ACTUAL_JOIN_STATIC_ONLY_RUNTIME_UNRUN", "claim_head": git("rev-parse", "HEAD").decode().strip(), "base": base, "migrate_before_sha256": hashlib.sha256(old).hexdigest(), "migrate_after_sha256": hashlib.sha256(actual).hexdigest(), "inverse_exact_original": True, "core0005_preserved": True, "reports": reports, "files": {name: hashlib.sha256((REPO / name).read_bytes()).hexdigest() for name in selected}, "windows_product_tests_run": False}
(OUT / "result.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps({key: proof[key] for key in ("grade", "inverse_exact_original", "core0005_preserved", "reports")}))
for path in OUT.glob("*.txt"):
    content = path.read_text(encoding="utf-8", errors="replace")
    if content:
        print(path.name + "\n" + content[-6000:])
raise SystemExit(1 if any(row["exit"] for row in reports) else 0)
