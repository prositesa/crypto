"""Throwaway mutation runner for the Phase 2 review. Works on a COPY of the tree only."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf")
BASE = ROOT / "base"
MUT = ROOT / "mut"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"


def fresh() -> None:
    if MUT.exists():
        shutil.rmtree(MUT)
    shutil.copytree(BASE, MUT, ignore=shutil.ignore_patterns("__pycache__"))


def run_tests(paths: list[str], timeout: int) -> tuple[str, str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(MUT / "src")
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", "--no-header", *paths]
    try:
        proc = subprocess.run(cmd, cwd=MUT, env=env, capture_output=True, text=True,
                              timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    tail = (proc.stdout or "")[-600:]
    if proc.returncode == 0:
        return "SURVIVED", tail
    return "KILLED", tail


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    only = set(sys.argv[2:])
    fresh()
    results = []
    for m in spec:
        if only and m["id"] not in only:
            continue
        target = MUT / m["file"]
        original = target.read_text(encoding="utf-8")
        if original.count(m["old"]) != 1 and not m.get("all"):
            results.append((m["id"], "BADPATTERN", f"count={original.count(m['old'])}"))
            print(m["id"], "BADPATTERN", original.count(m["old"]), flush=True)
            continue
        mutated = original.replace(m["old"], m["new"])
        target.write_text(mutated, encoding="utf-8", newline="")
        t0 = time.time()
        verdict, tail = run_tests(m["tests"], m.get("timeout", 900))
        dt = time.time() - t0
        target.write_text(original, encoding="utf-8", newline="")
        results.append((m["id"], verdict, tail.strip().splitlines()[-1] if tail.strip() else ""))
        print(m["id"], verdict, f"{dt:.0f}s", results[-1][2][:160], flush=True)
    Path(ROOT / "mut_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
