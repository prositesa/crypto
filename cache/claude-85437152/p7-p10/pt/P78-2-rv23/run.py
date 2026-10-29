"""Run pytest on a scratch copy, or apply mutants one by one and record KILLED/SURVIVED.

usage: run.py <copy-root> base <pytest args...>
       run.py <copy-root> mut <mutants.json> <out.json>
mutants.json: [{"id", "file", "old", "new", "tests": [...]}]; "old" must occur exactly once.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/mut/P4-23/shim"
BASETEMP = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-2-rv23"


def pytest(root: Path, args: list[str], tag: str) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMP"] = env["TEMP"] = f"{BASETEMP}/tmp"
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={BASETEMP}/{tag}", *args]
    try:
        proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 240 s"
    return proc.returncode, proc.stdout[-3000:] + proc.stderr[-1500:]


def linux(root: Path, args: list[str], tag: str) -> tuple[int, str]:
    cmd = ["C:/Python314/python.exe", "-I", str(root / "scripts" / "linux_gate.py"), "pytest", "--leg", "B", "--", *args, "-q", "-p", "no:cacheprovider"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 900 s"
    out = proc.stdout + proc.stderr
    keep = [line for line in out.splitlines() if line.startswith(("FAILED", "ERROR", "LINUX-GATE-RESULT", "RED", "GREEN", "  - ")) or " passed" in line]
    return proc.returncode, chr(10).join(keep)[-4000:]


def main() -> int:
    root = Path(sys.argv[1])
    mode = sys.argv[2]
    if mode == "lmut":
        global pytest
        pytest = linux
    if mode in ("base", "lbase"):
        if mode == "lbase":
            code, out = linux(root, sys.argv[3:], "base")
            print(out)
            print("EXIT", code)
            return 0
        code, out = pytest(root, sys.argv[3:], "base")
        print(out)
        print("EXIT", code)
        return 0
    mutants = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    out_path = Path(sys.argv[4])
    only = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else None
    results = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for m in mutants:
        if only is not None and m["id"] not in only:
            continue
        path = root / m["file"]
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        count = text.count(m["old"])
        if count != 1:
            results[m["id"]] = {"status": "NOT_APPLIED", "count": count}
            print(m["id"], "NOT_APPLIED", count, flush=True)
            continue
        path.write_bytes(text.replace(m["old"], m["new"]).encode("utf-8"))
        try:
            code, out = pytest(root, m["tests"], m["id"])
        finally:
            path.write_bytes(original)
        restored = hashlib.sha256(path.read_bytes()).hexdigest()
        assert restored == digest, m["id"]
        status = "KILLED" if code != 0 else "SURVIVED"
        tail = [line for line in out.splitlines() if line.startswith(("FAILED", "ERROR")) or " passed" in line or " failed" in line or 'outcomes' in line]
        results[m["id"]] = {"status": status, "exit": code, "file": m["file"], "restored_sha256": restored, "evidence": tail[:6], "desc": m.get("desc", "")}
        print(m["id"], status, code, tail[:2], flush=True)
        out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
