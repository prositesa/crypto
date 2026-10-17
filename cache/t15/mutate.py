import json
import os
import re
import subprocess
import sys
import time

ROOT = "C:/Users/NSDAA/CRYPTO"
PY = ROOT + "/.venv/Scripts/python.exe"
SRC = "src/trader/sys/marketcheck/"

MUTANTS = json.load(open(sys.argv[1], encoding="utf-8"))
ONLY = set(sys.argv[2:])
results = []
for m in MUTANTS:
    if ONLY and m["id"] not in ONLY:
        continue
    path = ROOT + "/" + SRC + m["file"]
    original = open(path, encoding="utf-8").read()
    if m["old"] not in original:
        results.append((m["id"], "NOT APPLIED", m["desc"]))
        continue
    mutated = original.replace(m["old"], m["new"], 1)
    open(path, "w", encoding="utf-8", newline="\n").write(mutated)
    try:
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        try:
            proc = subprocess.run(
                [PY, "-m", "pytest", "tests/unit/marketcheck", "-x", "-q", "--tb=no",
                 "-p", "no:cacheprovider", "-rf"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=120,
            )
        except subprocess.TimeoutExpired:
            results.append((m["id"], "HUNG", "", m["desc"]))
            continue
        out = proc.stdout
        failed = re.findall(r"^FAILED (\S+)", out, re.M)
        if failed:
            results.append((m["id"], "KILLED", failed[0].replace("tests/unit/marketcheck/", ""), m["desc"]))
        elif proc.returncode != 0:
            results.append((m["id"], "ERROR", out[-300:].replace("\n", " "), m["desc"]))
        else:
            results.append((m["id"], "SURVIVED", "", m["desc"]))
    finally:
        open(path, "w", encoding="utf-8", newline="\n").write(original)
for r in results:
    print(" | ".join(str(x) for x in r))
