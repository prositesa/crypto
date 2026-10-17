"""Scratch: run a script in the sandbox with one named mutation applied."""
import os, subprocess, sys
sys.path.insert(0, ".cache/t18")
import mutate
name, script = sys.argv[1], sys.argv[2]
edits, _ = mutate.MUTATIONS[name]
originals = {}
try:
    for rel, old, new in edits:
        path = mutate.ROOT / rel
        originals.setdefault(rel, path.read_bytes())
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, (rel, text.count(old))
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    r = subprocess.run([str(mutate.PY), script], cwd=mutate.ROOT, env={**os.environ, "PYTHONPATH": str(mutate.ROOT / "src"), "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8")
    print(r.stdout[-3000:], r.stderr[-2000:])
finally:
    for rel, data in originals.items():
        (mutate.ROOT / rel).write_bytes(data)
