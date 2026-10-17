"""Mutation runner of task T19: each mutant is one textual edit of one file of a COPY of the tree.

The copy lives in .cache/t19/work (robocopy of the project without .git, .venv, .cache and _wf). A
mutant: read the file as bytes, replace exactly one occurrence, run the named pytest targets with -x,
restore the original bytes in a ``finally`` and append the verdict to results.jsonl. The process tree
of a run that exceeds the timeout is killed with taskkill /T. Nothing here touches the real tree.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache" / "t19"
WORK = HERE / "work"
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
RESULTS = HERE / "results.jsonl"
TIMEOUT_S = 300


def sync() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    cmd = [
        "robocopy", str(ROOT), str(WORK), "/MIR", "/XD", ".git", ".venv", ".cache", "_wf",
        "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".hypothesis",
        "/XF", "*.pyc", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/R:1", "/W:1",
    ]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    if done.returncode >= 8:  # robocopy: 0 to 7 are success codes
        raise SystemExit(f"robocopy failed: {done.returncode}\n{done.stdout[-500:]}")


def run_pytest(targets, extra=(), timeout=TIMEOUT_S):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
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
        return 124, "TIMEOUT\n" + (out or "")[-1500:]
    return proc.returncode, out


def classify(code, out):
    failed = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
    first = failed[0][:260] if failed else ""
    if code == 0:
        return "SURVIVED", ""
    if code == 124:
        return "TIMEOUT", first
    if code == 1:
        return "KILLED", first
    return f"EXIT{code}", first or out[-500:]


def mutate(mutant):
    path = WORK / mutant["file"]
    original = path.read_bytes()
    text = original.decode("utf-8")
    old, new = mutant["old"], mutant["new"]
    if text.count(old) != 1:
        return {"id": mutant["id"], "verdict": "BAD_EDIT", "detail": f"{text.count(old)} matches"}
    started = time.time()
    try:
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        code, out = run_pytest(mutant["targets"])
    finally:
        path.write_bytes(original)
    verdict, first = classify(code, out)
    return {
        "id": mutant["id"], "desc": mutant["desc"], "verdict": verdict, "first_failure": first,
        "secs": round(time.time() - started, 1),
    }


def main(argv):
    sys.path.insert(0, str(HERE))
    from mutants import MUTANTS  # noqa: PLC0415

    wanted = set(argv[1:])
    sync()
    # the baseline: every target must pass on the unmutated copy
    targets = sorted({t for m in MUTANTS for t in m["targets"] if not wanted or m["id"] in wanted})
    code, out = run_pytest(targets, timeout=1500)
    if code != 0:
        print("BASELINE FAILS\n" + out[-2500:])
        return 1
    print("baseline green:", len(targets), "targets")
    for mutant in MUTANTS:
        if wanted and mutant["id"] not in wanted:
            continue
        result = mutate(mutant)
        with RESULTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(result) + "\n")
        print(f"{result['id']:6} {result['verdict']:9} {result.get('desc', '')} -> {result.get('first_failure', result.get('detail', ''))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
