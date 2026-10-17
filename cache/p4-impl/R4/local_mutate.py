"""Scratch smoke: apply each R4 mutation, run the two test files in the laptop .venv, restore."""
import json, subprocess, hashlib, sys
from pathlib import Path
table = json.loads(Path(".cache/p4-impl/R4/mutations.json").read_text(encoding="utf-8"))
wanted = set(sys.argv[1:])
for m in table:
    if wanted and m["id"] not in wanted: continue
    p = Path(m["path"]); original = p.read_bytes()
    p.write_bytes(original.replace(m["old"].encode(), m["new"].encode()))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *m["tests"]], capture_output=True, text=True)
    finally:
        p.write_bytes(original)
    assert hashlib.sha256(p.read_bytes()).digest() == hashlib.sha256(original).digest()
    last = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or "passed" in l or "failed" in l][-2:]
    print(m["id"], "KILLED" if r.returncode else "SURVIVED", "|", " ; ".join(last)[:220], flush=True)
