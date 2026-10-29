"""P78-3 r2 (from the review harness): apply each mutant alone on the scratch copy, run tests, restore byte-exact.

usage: rvrun.py <copy-root> win|linux <mutants.json> <out.json> [id,id,...]
A mutant is KILLED only when pytest reports at least one failed test (a FAILED line);
a run that fails without a FAILED line (collection or usage error) is ERROR, not a kill.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = (
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/mut/P4-23/shim"
)
BASETEMP = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3-r2-mut"
WINDOWS_ONLY_SKIP = "not owned_s09 and not controlled_non_events and not s09-documented"


def windows(root: Path, tests: list[str], tag: str) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMP"] = env["TEMP"] = f"{BASETEMP}/tmp"
    Path(f"{BASETEMP}/tmp").mkdir(parents=True, exist_ok=True)
    cmd = [PY, "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider",
           f"--basetemp={BASETEMP}/{tag}", "-k", WINDOWS_ONLY_SKIP, *tests]
    try:
        proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 900 s"
    return proc.returncode, proc.stdout + proc.stderr


def linux(root: Path, tests: list[str], tag: str) -> tuple[int, str]:
    del tag
    cmd = ["C:/Python314/python.exe", "-I", str(root / "scripts" / "linux_gate.py"), "pytest",
           "--leg", "B", "--", *tests, "-q", "-rf", "-p", "no:cacheprovider"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=1800)
    except subprocess.TimeoutExpired:
        return -9, "TIMEOUT after 1800 s"
    return proc.returncode, proc.stdout + proc.stderr


SUMMARY = re.compile(r"\d+ (failed|passed)\b")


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
        lines = out.splitlines()
        failed = [line for line in lines if line.startswith("FAILED")]
        errors = [line for line in lines if line.startswith("ERROR")]
        summary = [line for line in lines if SUMMARY.search(line)]
        if "RED infrastructure" in out or "TIMEOUT after" in out:
            status = "INFRA"
        elif code == 0:
            status = "SURVIVED"
        elif failed:
            status = "KILLED"
        else:
            status = "ERROR"
        results[mutant["id"]] = {
            "status": status,
            "exit": code,
            "file": mutant["file"],
            "desc": mutant.get("desc", ""),
            "tests": mutant["tests"],
            "runner": sys.argv[2],
            "original_sha256": digest,
            "restored_sha256": restored,
            "failed_tests": failed[:8],
            "failed_count": len(failed),
            "errors": errors[:4],
            "summary": summary[-1:] if summary else lines[-3:],
        }
        print(mutant["id"], status, code, len(failed), (failed[:1] or errors[:1] or summary[-1:]),
              flush=True)
        out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
