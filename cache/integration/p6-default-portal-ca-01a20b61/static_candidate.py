"""Static-only Source3a Python projection; no product imports or runtime tests."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
BASE = "3a1850653ae8427754d727727fb45229eefcfbbb"
PROJECTION = O / "static-projection"
LOGS = O / "static-v4"
PATHS = (
    "src/trader_safebox/gate/portal.py",
    "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py",
    "tests/unit/safebox/test_default_portal_ca.py",
    "src/trader_dash/server.py",
    "tests/unit/dash/test_server_inherited_tls.py",
)


def main() -> None:
    PROJECTION.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    paths = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", BASE, "--", "src", "tests", "deploy", "scripts"],
        cwd=C, capture_output=True, check=True,
    ).stdout.decode().splitlines()
    paths = [p for p in paths if p.endswith((".py", "/py.typed"))] + ["pyproject.toml"]
    # Closed suffix selection: no protected bootstrap*.toml is requested or read.
    data = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(f"{BASE}:{p}\n" for p in paths).encode(),
        cwd=C, capture_output=True, check=True,
    ).stdout
    cursor = 0
    for path in paths:
        end = data.index(b"\n", cursor)
        size = int(data[cursor:end].split()[-1])
        raw = data[end + 1:end + 1 + size]
        cursor = end + 1 + size + 1
        target = PROJECTION / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    if cursor != len(data):
        raise RuntimeError("projection batch framing refused")
    for path in PATHS:
        raw = (O / "candidate" / path).read_bytes()
        ast.parse(raw, filename=path)
        (PROJECTION / path).parent.mkdir(parents=True, exist_ok=True)
        (PROJECTION / path).write_bytes(raw)
    results = {}
    commands = (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", *PATHS]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *PATHS]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", *PATHS]),
    )
    for name, command in commands:
        completed = subprocess.run(
            command, cwd=PROJECTION, capture_output=True, timeout=300,
            env={**os.environ, "MYPY_CACHE_DIR": str(LOGS / "mypy-cache")},
        )
        results[name] = completed.returncode
        (LOGS / (name + ".stdout.txt")).write_bytes(completed.stdout)
        (LOGS / (name + ".stderr.txt")).write_bytes(completed.stderr)
        print(name, completed.returncode)
        if completed.returncode:
            print(completed.stdout.decode(errors="replace")[-10000:])
            print(completed.stderr.decode(errors="replace")[-2000:])
    result = {
        "base": BASE, "status": "STATIC_ONLY_NO_PRODUCT_RUNTIME",
        "results": results, "files": {
            p: hashlib.sha256((O / "candidate" / p).read_bytes()).hexdigest() for p in PATHS
        }, "projection_files": len(paths), "tracked_writes": 0,
        "windows_product_tests": 0, "Linux_causal_tests": "UNRUN",
    }
    (LOGS / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if any(results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
