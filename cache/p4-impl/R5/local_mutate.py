"""Scratch smoke: apply each R5 mutation, run its tests in the laptop .venv, restore (not acceptance)."""
import json, subprocess, hashlib, sys
from pathlib import Path
table = json.loads(Path(".cache/p4-impl/R5/mutations.json").read_text(encoding="utf-8"))
wanted = set(sys.argv[1:])
for m in table:
    if wanted and m["id"] not in wanted: continue
    p = Path(m["path"]); original = p.read_bytes()
    p.write_bytes(original.replace(m["old"].encode(), m["new"].encode()))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *m["tests"]], capture_output=True, text=True)
    finally:
        p.write_bytes(original)
    assert hashlib.sha256(p.read_bytes()).digest() == hashlib.sha256(original).digest()
    last = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or l.startswith("ERROR")][:2]
    print(m["id"], "KILLED" if r.returncode else "SURVIVED", "|", " ; ".join(last)[:200], flush=True)
