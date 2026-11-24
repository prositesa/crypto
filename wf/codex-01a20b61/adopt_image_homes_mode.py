"""Apply the measured fixed IMAGE homes-file mode to the current joined source."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-phase-join-01a20b61"
P = C / ".cache/p7-claude-provider/continuation-20261124/cli-image-mode-causal/mode-repair"
O = C / ".cache/integration/p6-version-simplify-01a20b61/image-homes-mode-adoption-v1"
CLAIM = "7d1c5a55c670b3092b1f8d0a6ffc86f82388e922"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*a):
    return subprocess.run(["git", "-C", str(W), *a], check=True, capture_output=True).stdout
if O.exists() or git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain"):
    raise RuntimeError("Require exact clean mode claim")
m = P / "source-package.json"
if sha(m.read_bytes()) != "ae8c950e94ad1927a41a563bfaaf6142046bea0d2dca2d68e876bdda45ddb0e6":
    raise RuntimeError("Pinned mode packet changed")
d = json.loads(m.read_bytes())
patch = P / "cli-image-homes-mode-4177.full-index.patch"
if sha(patch.read_bytes()) != "e381e7e1f8c312b101b38a90f52a54743f87029f6aae2a7f46d79de550c72697":
    raise RuntimeError("Pinned mode patch changed")
paths = [r["path"] for r in d["paths"]]
if set(paths) != {"deploy/router/supervisor_image.py", "tests/unit/deploy/test_cli_image_file_modes.py"}:
    raise RuntimeError("Unexpected source scope")
for r in d["paths"]:
    p = W / r["path"]
    if r["base_sha256"] is None:
        if p.exists():
            raise RuntimeError("Preserve existing mode control")
    elif sha(p.read_bytes()) != r["base_sha256"]:
        raise RuntimeError("Current IMAGE source changed")
git("apply", "--check", "--whitespace=error-all", str(patch))
O.mkdir()
git("apply", "--whitespace=error-all", str(patch))
git("apply", "--reverse", "--check", str(patch))
rows = {}
for r in d["paths"]:
    actual = sha((W / r["path"]).read_bytes())
    if actual != r["target_sha256"]:
        raise RuntimeError("Actual mode patch differs")
    rows[r["path"]] = {"before": r["base_sha256"], "after": actual}
if set(git("diff", "--name-only").decode().splitlines()) | set(git("ls-files", "--others", "--exclude-standard").decode().splitlines()) != set(paths):
    raise RuntimeError("Preserve unexpected source changes")
result = {"claim": CLAIM, "rows": rows, "status": "ACTUAL_IMAGE_MODE_PATCHED_STATIC_PENDING_RUNTIME_UNRUN", "first_causal_archive": "a2687dc2bd3d302f2c1cf11c4b998ae11ebc20a00608f82c5b4543ce5eaf8947", "windows_product_tests_run": False}
(O / "patch-applied.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
reports = []
for op in ("check", "format"):
    a = [str(C / ".venv/Scripts/ruff.exe"), op, "--no-cache"]
    if op == "format":
        a.append("--check")
    r = subprocess.run([*a, *paths], cwd=W, capture_output=True, timeout=120)
    (O / f"ruff-{op}.stdout.txt").write_bytes(r.stdout)
    (O / f"ruff-{op}.stderr.txt").write_bytes(r.stderr)
    reports.append({"tool": op, "exit": r.returncode})
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(O / "mypy-cache")
r = subprocess.run([str(C / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *paths], cwd=W, env=env, capture_output=True, timeout=300)
(O / "mypy.stdout.txt").write_bytes(r.stdout)
(O / "mypy.stderr.txt").write_bytes(r.stderr)
reports.append({"tool": "mypy", "exit": r.returncode})
result["reports"] = reports
(O / "static-result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps(result))
for p in O.glob("*.txt"):
    raw = p.read_text(encoding="utf-8", errors="replace")
    if raw:
        print(p.name + "\n" + raw[-4000:])
raise SystemExit(int(any(r["exit"] for r in reports)))
