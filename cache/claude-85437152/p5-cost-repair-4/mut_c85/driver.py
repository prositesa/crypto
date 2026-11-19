"""Iteration-only mutation driver (never committed): each mutant must turn its control RED."""
import json, os, shutil, subprocess, sys
from pathlib import Path

SRC = "src/trader_domain/market_source.py"
mutants = json.loads(Path("mut_c85/mutants.json").read_text(encoding="utf-8"))
work = Path("/tmp/mut")
if work.exists():
    shutil.rmtree(work)
shutil.copytree(Path.cwd(), work, ignore=shutil.ignore_patterns(".cache", "__pycache__", ".git"))
env = {**os.environ, "PYTHONPATH": f"{work / 'src'}:{work}", "PYTHONDONTWRITEBYTECODE": "1"}
results = []

def run(tests):
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *tests],
                          cwd=work, env=env, capture_output=True, text=True, timeout=900)
    tail = [line for line in done.stdout.splitlines() if " passed" in line or " failed" in line or "error" in line.lower()][-1:]
    return done.returncode, tail

for mutant in mutants:
    name, old, new, tests = mutant["name"], mutant["old"], mutant["new"], mutant["tests"]
    target = work / mutant.get("file", SRC)
    original = target.read_text(encoding="utf-8")
    if name != "BASELINE":
        count = original.count(old)
        if count != 1:
            results.append((name, "ANCHOR_COUNT", count))
            continue
        target.write_text(original.replace(old, new), encoding="utf-8")
    try:
        code, tail = run(tests)
    finally:
        target.write_text(original, encoding="utf-8")
    verdict = ("GREEN" if code == 0 else "RED")
    results.append((name, verdict, code, tail))
    print("MUTANT", name, verdict, code, tail, flush=True)
print("MUTATION_RESULTS", json.dumps(results), flush=True)
