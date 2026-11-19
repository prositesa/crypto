"""Classify DIAG3 loop-thread samples, resolving each src frame line to its enclosing qualname at REV."""
import ast, re, subprocess, sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

log_path, repo, rev = sys.argv[1], sys.argv[2], sys.argv[3]
log = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()

@lru_cache(None)
def spans(path):
    r = subprocess.run(["git", "-C", repo, "show", f"{rev}:{path}"], capture_output=True, text=True, encoding="utf-8",
                       env={"GIT_OPTIONAL_LOCKS": "0", "PATH": __import__("os").environ["PATH"]})
    if r.returncode:
        return []
    out = []
    def walk(node, prefix):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = f"{prefix}.{ch.name}" if prefix else ch.name
                out.append((ch.lineno, ch.end_lineno, q))
                walk(ch, q)
            else:
                walk(ch, prefix)
    walk(ast.parse(r.stdout), "")
    return out

def qual(frame):
    m = re.search(r'(src/[\w/]+\.py)", line (\d+|\?\?\?) in (\S+)', frame)
    if not m:
        return None
    path, line, name = m.group(1), m.group(2), m.group(3)
    if line == "???":
        return f"{path.split('/')[-2]}/{path.split('/')[-1]}:{name}(line?)"
    n = int(line)
    best = None
    for a, b, q in spans(path):
        if a <= n <= b and (best is None or a >= best[0]):
            best = (a, q)
    return f"{path.split('/')[-2]}/{path.split('/')[-1]}:{best[1] if best else name}"

samples, seen = [], set()
for l in log:
    m = re.match(r"DIAG3_SAMPLE (\d+) (\w+) ?(.*)$", l)
    if m and int(m.group(1)) not in seen:
        seen.add(int(m.group(1)))
        samples.append((int(m.group(1)), [f for f in m.group(3).split(" <- ") if f]))

def fam(frames, quals):
    text = " ".join(frames) + " " + " ".join(q for q in quals if q)
    if not frames:
        return "empty"
    if re.search(r"quality_publication|market_quality|_quality_operations|require_quality|_quality_copy_check_role|copy_symbol_verdict", text):
        return "quality-pass-copy"
    if re.search(r"[Ss]eries|candle_series|candle_store", text):
        return "series-copy"
    if re.search(r"Instrument|_instrument", text):
        return "instrument-copy"
    if re.search(r"market_source\.py.*in (_typed|_clone|clone|_model_fields|_checked_fields|copy_row|<genexpr>)", text) or "get_args" in text:
        return "market_source-typed-copy(context-truncated)"
    if "pydantic" in text:
        return "pydantic"
    return "other"

c = Counter()
for idx, frames in samples:
    quals = [qual(f) for f in frames]
    f = fam(frames, quals)
    c[f] += 1
    leaf = frames[0].replace('"', "") if frames else "(none)"
    leaf = re.sub(r"/data/test-venv/[0-9a-f]+/lib/python3\.14/site-packages/", "site:", leaf).replace("/usr/local/lib/python3.14/", "std:")
    named = [q for q in quals if q]
    print(f"S{idx:02d} {f:44s} n={len(frames):2d} leaf={leaf[:90]}")
    if named:
        print("      chain(leaf->out):", " < ".join(dict.fromkeys(named))[:600])
print("FAMILIES", dict(c.most_common()))
