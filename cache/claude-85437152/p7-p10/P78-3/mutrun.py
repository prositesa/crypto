"""P78-3: apply mutants one by one on a scratch copy and record KILLED/SURVIVED (restored byte-exact).

usage: mutrun.py <copy-root> win|linux <mutants.json> <out.json> [id,id,...]
mutants.json: [{"id", "file", "edits": [[old, new], ...], "tests": [...], "desc"}];
every "old" must occur exactly once in the file at the moment it is applied.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = (
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/mut/P4-23/shim"
)
BASETEMP = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3-mut"
WINDOWS_ONLY_SKIP = "not owned_s09 and not controlled_non_events and not s09-documented"
"""Grok S09 owned-pipe cases fail on Windows before any mutant (no owned execution there)."""


def windows(root: Path, tests: list[str], tag: str) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMP"] = env["TEMP"] = f"{BASETEMP}/tmp"
    Path(f"{BASETEMP}/tmp").mkdir(parents=True, exist_ok=True)
    cmd = [PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--basetemp={BASETEMP}/{tag}",
           "-k", WINDOWS_ONLY_SKIP, *tests]
    try:
        proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 600 s"
    return proc.returncode, proc.stdout[-4000:] + proc.stderr[-1500:]


def linux(root: Path, tests: list[str], tag: str) -> tuple[int, str]:
    del tag
    cmd = ["C:/Python314/python.exe", "-I", str(root / "scripts" / "linux_gate.py"), "pytest",
           "--leg", "B", "--", *tests, "-q", "-x", "-p", "no:cacheprovider"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=1200)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 1200 s"
    out = proc.stdout + proc.stderr
    keep = [line for line in out.splitlines()
            if line.startswith(("FAILED", "ERROR", "GREEN", "RED")) or " passed" in line]
    return proc.returncode, "\n".join(keep)[-4000:]


def main() -> int:
    root = Path(sys.argv[1])
    run = windows if sys.argv[2] == "win" else linux
    mutants = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    out_path = Path(sys.argv[4])
    only = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else None
    results = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for mutant in mutants:
        if only is not None and mutant["id"] not in only:
            continue
        path = root / mutant["file"]
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        counts = []
        for old, new in mutant["edits"]:
            counts.append(text.count(old))
            text = text.replace(old, new, 1)
        if counts != [1] * len(counts):
            results[mutant["id"]] = {"status": "NOT_APPLIED", "counts": counts}
            print(mutant["id"], "NOT_APPLIED", counts, flush=True)
            out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
            continue
        path.write_bytes(text.encode("utf-8"))
        try:
            code, out = run(root, mutant["tests"], mutant["id"])
        finally:
            path.write_bytes(original)
        restored = hashlib.sha256(path.read_bytes()).hexdigest()
        assert restored == digest, mutant["id"]
        status = "KILLED" if code != 0 else "SURVIVED"
        if "RED infrastructure" in out or "TIMEOUT after" in out:
            status = "INFRA"  # the run never reached the tests: no verdict, run it again
        evidence = [line for line in out.splitlines()
                    if line.startswith(("FAILED", "ERROR")) or " passed" in line or " failed" in line]
        results[mutant["id"]] = {
            "status": status,
            "exit": code,
            "file": mutant["file"],
            "desc": mutant.get("desc", ""),
            "tests": mutant["tests"],
            "runner": sys.argv[2],
            "original_sha256": digest,
            "restored_sha256": restored,
            "evidence": evidence[:6],
        }
        print(mutant["id"], status, code, evidence[:2], flush=True)
        out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
