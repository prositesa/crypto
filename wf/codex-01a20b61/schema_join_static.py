"""Read-only P5-context static preparation for the immutable P6 r3 packet."""

import hashlib
import json
import os
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
PACKET = CANON / ".cache/integration/p6-schema-export-01a20b61/r3"
OUT = CANON / ".cache/integration/p6-schema-export-01a20b61/p5-joined-static-r3"
OUT.mkdir(exist_ok=False)
inputs = json.loads((PACKET / "source-inputs.json").read_text(encoding="utf-8"))


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(P5), *args], capture_output=True, check=True
    ).stdout


head = git("rev-parse", "HEAD").decode().strip()
if head != inputs["bases"]["p5"]:
    raise RuntimeError("P5 context moved; prepare a fresh packet before static claims")
selected: dict[str, Path] = {}
for label in ("canary-target", "p5-target"):
    for name, row in inputs["files"][label].items():
        path = PACKET / label / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["r3_sha256"]:
            raise RuntimeError(f"Immutable packet mismatch: {label}/{name}")
        selected[name] = path
argv = [str(CANON / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental"]
for name, path in sorted(selected.items()):
    argv.extend(("--shadow-file", name, str(path)))
argv.extend(sorted(selected))
env = dict(os.environ)
env["MYPY_CACHE_DIR"] = str(OUT / "mypy-cache")
run = subprocess.run(argv, cwd=P5, env=env, capture_output=True, timeout=300)
(OUT / "mypy.stdout.txt").write_bytes(run.stdout)
(OUT / "mypy.stderr.txt").write_bytes(run.stderr)
after = git("rev-parse", "HEAD").decode().strip()
proof = {
    "status": "STATIC_ONLY_RUNTIME_UNRUN",
    "exit": run.returncode,
    "source_context": head,
    "source_context_after": after,
    "source_unchanged": head == after,
    "tracked_source_edited": False,
    "windows_product_tests_run": False,
    "files": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in sorted(selected.items())},
    "argv": argv,
}
(OUT / "result.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: proof[key] for key in ("status", "exit", "source_context", "source_unchanged")}))
print(run.stdout.decode("utf-8", errors="replace")[-7000:])
raise SystemExit(run.returncode)
