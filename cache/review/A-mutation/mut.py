"""Mutation harness for the review of tasks T1-T7.

Works ONLY on the copy under .cache/review/A-mutation/work. Every mutant: read the file, replace
exactly one occurrence of ``old`` by ``new``, run the named pytest targets (``-x``), restore the
file in a ``finally``. Results are appended to results.jsonl.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/A-mutation")
WORK = ROOT / "work"
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
RESULTS = ROOT / "results.jsonl"
TIMEOUT_S = 420


def run_pytest(targets: list[str], utf8: str | None = None) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    if utf8 is not None:
        env["PYTHONUTF8"] = utf8
    cmd = [PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--no-header", *targets]
    try:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=WORK,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        return 124, "TIMEOUT\n" + out[-2000:]
    return proc.returncode, proc.stdout + proc.stderr


def classify(code: int, out: str) -> tuple[str, str]:
    failed = [line for line in out.splitlines() if line.startswith(("FAILED", "ERROR"))]
    first = failed[0][:300] if failed else ""
    if code == 0:
        return "SURVIVED", ""
    if code == 124:
        return "TIMEOUT", first
    if code == 1:
        return "KILLED", first
    return f"EXIT{code}", first or out[-600:]


def apply(mutant: dict) -> str:
    path = WORK / mutant["file"]
    original = path.read_text(encoding="utf-8")
    old, new = mutant["old"], mutant["new"]
    count = original.count(old)
    nth = mutant.get("nth")
    if nth is None:
        if count != 1:
            raise SystemExit(f"{mutant['id']}: old text occurs {count} times in {mutant['file']}")
        mutated = original.replace(old, new, 1)
    else:
        if count < nth:
            raise SystemExit(f"{mutant['id']}: old text occurs {count} < nth {nth}")
        index = -1
        for _ in range(nth):
            index = original.index(old, index + 1)
        mutated = original[:index] + new + original[index + len(old) :]
    if mutated == original:
        raise SystemExit(f"{mutant['id']}: mutation changes nothing")
    path.write_text(mutated, encoding="utf-8", newline="")
    return original


def run_mutants(mutants: list[dict], only: set[str] | None = None) -> None:
    seen: set[str] = set()
    for mutant in mutants:
        if mutant["id"] in seen:
            raise SystemExit(f"duplicate id {mutant['id']}")
        seen.add(mutant["id"])
    for mutant in mutants:
        if only and mutant["id"] not in only:
            continue
        path = WORK / mutant["file"]
        original = apply(mutant)
        started = time.monotonic()
        try:
            code, out = run_pytest(mutant["tests"])
        finally:
            path.write_text(original, encoding="utf-8", newline="")
        verdict, first = classify(code, out)
        record = {
            "id": mutant["id"],
            "area": mutant.get("area", ""),
            "file": mutant["file"],
            "what": mutant.get("what", ""),
            "verdict": verdict,
            "first_failure": first,
            "seconds": round(time.monotonic() - started, 1),
        }
        with RESULTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        print(f"{record['id']:8} {verdict:9} {record['seconds']:6}s  {first[:150]}", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    module = __import__(sys.argv[1])
    wanted = set(sys.argv[2:]) or None
    run_mutants(module.MUTANTS, wanted)
