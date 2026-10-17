"""Throwaway mutation runner for the tests-area review round. Works on a COPY of the tree only."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-tests")
BASE = ROOT / "base"
MUT = ROOT / "mut"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"


def fresh() -> None:
    if MUT.exists():
        shutil.rmtree(MUT)
    shutil.copytree(BASE, MUT, ignore=shutil.ignore_patterns("__pycache__"))


BASELINE_FAILS: set[str] = set()


def baseline(paths):
    """Run the union of all test paths on the unmutated copy; remember what already fails."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(MUT / "src")
    env.pop("PYTHONUTF8", None)
    env.pop("RUN_REQUIRE_CREDMAN", None)
    cmd = [PY, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--no-header", "-rf", *paths]
    proc = subprocess.run(cmd, cwd=MUT, env=env, capture_output=True, text=True,
                          timeout=1800, encoding="utf-8", errors="replace")
    for line in proc.stdout.splitlines():
        if line.startswith("FAILED ") or line.startswith("ERROR "):
            BASELINE_FAILS.add(line.split(" ", 1)[1].split(" - ")[0].strip())
    print("baseline:", proc.stdout.strip().splitlines()[-1], "| preexisting failures:", len(BASELINE_FAILS), flush=True)


def run_tests(paths, timeout, extra_env, pythonpath_extra):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    parts = [str(MUT / "src")] + list(pythonpath_extra)
    env["PYTHONPATH"] = os.pathsep.join(parts)
    env.pop("PYTHONUTF8", None)
    env.pop("RUN_REQUIRE_CREDMAN", None)
    env.update(extra_env)
    deselect = []
    for failing in sorted(BASELINE_FAILS):
        if any(failing.replace("\\", "/").startswith(path.replace("\\", "/").rstrip("/")) for path in paths):
            deselect += ["--deselect", failing]
    cmd = [PY, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", "--no-header", *deselect, *paths]
    try:
        proc = subprocess.run(cmd, cwd=MUT, env=env, capture_output=True, text=True,
                              timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    tail = (proc.stdout or "")[-700:]
    return ("SURVIVED" if proc.returncode == 0 else "KILLED"), tail


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    only = set(a for a in sys.argv[2:] if not a.startswith("--"))
    fresh()
    if "--nobaseline" not in sys.argv:
        union = sorted({t for m in spec for t in m["tests"]})
        baseline(union)
    results = []
    for m in spec:
        if only and m["id"] not in only:
            continue
        files = m.get("edits") or [dict(file=m["file"], old=m["old"], new=m["new"])]
        originals = {}
        bad = False
        for e in files:
            target = MUT / e["file"]
            original = target.read_text(encoding="utf-8")
            originals[target] = original
            if original.count(e["old"]) != 1:
                print(m["id"], "BADPATTERN", original.count(e["old"]), e["file"], flush=True)
                bad = True
        if bad:
            results.append((m["id"], "BADPATTERN", ""))
            continue
        shadow = []
        if m.get("shadow"):
            d = MUT / "shadow"
            d.mkdir(exist_ok=True)
            for name, text in m["shadow"].items():
                (d / name).write_text(text, encoding="utf-8")
            shadow = [str(d)]
        for e in files:
            target = MUT / e["file"]
            current = target.read_text(encoding="utf-8")
            target.write_text(current.replace(e["old"], e["new"]), encoding="utf-8", newline="")
        t0 = time.time()
        verdict, tail = run_tests(m["tests"], m.get("timeout", 900), m.get("env", {}), shadow)
        dt = time.time() - t0
        for target, original in originals.items():
            target.write_text(original, encoding="utf-8", newline="")
        if m.get("shadow"):
            shutil.rmtree(MUT / "shadow", ignore_errors=True)
        last = tail.strip().splitlines()[-1] if tail.strip() else ""
        results.append((m["id"], verdict, last))
        print(m["id"], verdict, f"{dt:.0f}s", last[:170], flush=True)
    Path(ROOT / "mut_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
