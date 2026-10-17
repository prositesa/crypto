"""Apply one mutant at a time to the COPY under .cache/review-kv/mut and run a test subset."""
import json, subprocess, sys, os, time, pathlib

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/review-kv/mut")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SUBSET = ["tests/unit/ctl", "tests/unit/config", "tests/unit/exchange_core", "tests/unit/vault", "tests/architecture"]

MUTANTS = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
only = set(sys.argv[2:])
results = []
for m in MUTANTS:
    if only and m["id"] not in only:
        continue
    path = ROOT / m["file"]
    original = path.read_text(encoding="utf-8")
    assert original.count(m["old"]) == m.get("count", 1), (m["id"], original.count(m["old"]))
    path.write_text(original.replace(m["old"], m["new"]), encoding="utf-8", newline="")
    env = dict(os.environ); env.pop("PYTHONUTF8", None)
    env["PYTHONPATH"] = f"{ROOT}/src;{ROOT}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t = time.time()
    try:
        p = subprocess.run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *(m.get("tests") or SUBSET)],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=1500)
        out = p.stdout[-600:]
        status = "KILLED" if p.returncode != 0 else "SURVIVED"
        first = [l for l in p.stdout.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")][:2]
    finally:
        path.write_text(original, encoding="utf-8", newline="")
    results.append((m["id"], status, round(time.time() - t), first))
    print(m["id"], status, round(time.time() - t), "s", first, flush=True)
