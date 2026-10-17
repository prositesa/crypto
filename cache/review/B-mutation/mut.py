"""Mutation runner for the B-mutation review (tasks T8-T14).

Works ONLY on the copy under .cache/review/B-mutation/work. Each mutant: read the file as bytes,
replace exactly one occurrence (or the nth) of ``old`` by ``new``, run the pytest targets with -x,
restore the original bytes in a ``finally``, append the result to results.jsonl. The process tree
of a pytest run that exceeds the timeout is killed with taskkill /T.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/B-mutation")
WORK = ROOT / os.environ.get("B_WORK", "work")
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
RESULTS = ROOT / "results.jsonl"
DEFAULT_TIMEOUT_S = 240


def run_pytest(targets, timeout=DEFAULT_TIMEOUT_S, utf8=None, extra=()):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    if utf8 is not None:
        env["PYTHONUTF8"] = utf8
    cmd = [PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--no-header", *extra, *targets]
    proc = subprocess.Popen(  # noqa: S603
        cmd, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)  # noqa: S603,S607
        try:
            out, _ = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            out = ""
        return 124, "TIMEOUT\n" + (out or "")[-2000:]
    return proc.returncode, out


def classify(code, out):
    failed = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
    first = failed[0][:300] if failed else ""
    if code == 0:
        return "SURVIVED", ""
    if code == 124:
        return "TIMEOUT", first or out[:200]
    if code == 1:
        return "KILLED", first
    return f"EXIT{code}", first or out[-600:]


def apply(mutant):
    path = WORK / mutant["file"]
    raw = path.read_bytes()
    original = raw.decode("utf-8")
    old, new = mutant["old"], mutant["new"]
    count = original.count(old)
    nth = mutant.get("nth")
    if nth is None:
        if count != 1:
            raise ValueError(f"old text occurs {count} times")
        mutated = original.replace(old, new, 1)
    else:
        if count < nth:
            raise ValueError(f"old text occurs {count} < nth {nth}")
        index = -1
        for _ in range(nth):
            index = original.index(old, index + 1)
        mutated = original[:index] + new + original[index + len(old):]
    if mutated == original:
        raise ValueError("mutation changes nothing")
    path.write_bytes(mutated.encode("utf-8"))
    return raw


def line_of(mutant):
    text = (WORK / mutant["file"]).read_text(encoding="utf-8")
    index = text.find(mutant["old"])
    return text.count("\n", 0, index) + 1


def run_mutants(mutants, only=None):
    seen = set()
    for m in mutants:
        if m["id"] in seen:
            raise SystemExit(f"duplicate id {m['id']}")
        seen.add(m["id"])
    for m in mutants:
        if only and m["id"] not in only:
            continue
        path = WORK / m["file"]
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        try:
            line = line_of(m)
            raw = apply(m)
        except ValueError as exc:
            print(f"{m['id']:6} BADMUTANT {exc}", flush=True)
            with RESULTS.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"id": m["id"], "area": m.get("area", ""), "file": m["file"], "line": 0, "what": m.get("what", ""), "verdict": "BADMUTANT", "first_failure": str(exc), "seconds": 0}) + "\n")
            continue
        started = time.monotonic()
        try:
            code, out = run_pytest(m["tests"], timeout=m.get("timeout", DEFAULT_TIMEOUT_S))
        finally:
            path.write_bytes(raw)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before
        verdict, first = classify(code, out)
        rec = {
            "id": m["id"], "area": m.get("area", ""), "file": m["file"], "line": line,
            "what": m.get("what", ""), "verdict": verdict, "first_failure": first,
            "seconds": round(time.monotonic() - started, 1),
        }
        with RESULTS.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(f"{rec['id']:6} {verdict:9} {rec['seconds']:6}s L{line:<5} {first[:140]}", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    mod = __import__(sys.argv[1])
    wanted = set(sys.argv[2:]) or None
    run_mutants(mod.MUTANTS, wanted)
