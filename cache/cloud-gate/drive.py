"""Run the three gate jobs in parallel (namespaces instead of Docker) and judge them with the
gate's own observe()/compare() against scripts/linux_ledger.json. usage: drive.py LABEL"""
import json, subprocess, sys, pathlib, concurrent.futures as cf
sys.path.insert(0, "/home/user/crypto")
from scripts import linux_gate as g  # noqa: E402

import argparse, fcntl, os
cli = argparse.ArgumentParser(); cli.add_argument("label"); cli.add_argument("--src", default="/home/user/crypto")
opts = cli.parse_args(); label = opts.label; src = os.path.abspath(opts.src)
# One full gate at a time on this 4-core box (the laptop gate had slots for the same reason).
lockf = open("/home/user/gate/gate.lock", "w"); fcntl.flock(lockf, fcntl.LOCK_EX)
out = pathlib.Path(f"/home/user/gate/runs/{label}"); out.mkdir(parents=True, exist_ok=True)
jobs = {"tools": ["tools"], "pytest-A": ["--leg=A", "pytest"], "pytest-B": ["--leg=B", "pytest"]}

def run(name):
    log = out / f"{name}.log"
    with log.open("w") as fh:
        done = subprocess.run(["/home/user/gate/job.sh", f"{label}-{name}", "--", *jobs[name], "--"],
                              stdout=fh, stderr=subprocess.STDOUT, timeout=5400,
                              env={**os.environ, "GATE_SRC": src})
    return name, done.returncode, g.find_result(log.read_text(errors="replace"))

with cf.ThreadPoolExecutor(3) as pool:
    outcomes = list(pool.map(run, jobs))
results = {}
for name, code, result in outcomes:
    print(f"{name}: exit {code}, result {'yes' if result else 'NO'}")
    if result: results[name] = result
ledger, problems = g.load_ledger(g.LEDGER_PATH)
observed = g.observe(results)
findings, notes = g.compare(ledger, observed, label)
findings = problems + findings
counts = g._counts(results)
head = subprocess.run(["git", "-C", src, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", src, "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip() != ""
summary = {"label": label, "src": src, "head": head, "dirty_tree": dirty, "counts": counts, "findings": findings, "notes": notes,
           "verdict": "RED" if findings else "GREEN"}
(out / "summary.json").write_text(json.dumps(summary, indent=1))
(out / "failures.json").write_text(json.dumps(g.failure_evidence(observed), indent=1))
for n in notes: print("  note:", n)
for f in findings: print("  -", f)
print(summary["verdict"], label, json.dumps(counts))
