"""Scratch (safe-box design): AST import closure of the modules that would form the safe box today.
Reads src/ with ast only; nothing imported or executed. Prints project-internal closure and line counts.
Run: python -I closure.py <repo-root> <module> [<module> ...]
"""
import ast, json, sys
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve(); SRC = ROOT / "src"
files = {}
for p in SRC.rglob("*.py"):
    if "__pycache__" in p.parts: continue
    parts = list(p.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__": parts = parts[:-1]
    files[".".join(parts)] = p
def imports(mod):
    tree = ast.parse(files[mod].read_text(encoding="utf-8"))
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names: out.add(a.name)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            out.add(n.module)
            for a in n.names: out.add(n.module + "." + a.name)
    res = set()
    for name in out:
        parts = name.split(".")
        for i in range(len(parts), 0, -1):
            cand = ".".join(parts[:i])
            if cand in files: res.add(cand); break
        else:
            res.add("EXT:" + parts[0])
    return res
seen, ext, todo = set(), set(), list(sys.argv[2:])
while todo:
    m = todo.pop()
    if m in seen: continue
    seen.add(m)
    for d in imports(m):
        if d.startswith("EXT:"): ext.add(d[4:])
        else:
            todo.append(d)
            # also parent packages execute
            parts = d.split(".")
            for i in range(1, len(parts)):
                if ".".join(parts[:i]) in files: todo.append(".".join(parts[:i]))
lines = {m: sum(1 for _ in files[m].open(encoding="utf-8")) for m in seen}
print(json.dumps({"modules": len(seen), "lines": sum(lines.values()),
  "outside_seed_packages": sorted(m for m in seen if not any(m.startswith(s) for s in sys.argv[2:])),
  "third_party_and_stdlib": sorted(ext)}, indent=1))
