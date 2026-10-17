"""Scratch measurement 2 (self-improvement design, build-test lane): selection share per changed module.

Like import_select.py (ast only, nothing imported or executed), plus:
* edges from string literals of the form "-m", "<project module>" (subprocess targets) and from
  importlib.import_module("<literal>");
* an ALWAYS set: tests/architecture, tests/unit/scaffold and every test file that calls
  import_module or __import__ (their reach cannot be read statically);
* for every src module that holds code (more than a docstring), the share of test functions a
  change to it would select, and the percentiles of that share.

Run: python -I .cache/si-design/build-test/import_select2.py <repo-root>
"""

import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
SRC = ROOT / "src"
TESTS = ROOT / "tests"


def module_name(path: Path) -> str:
    rel = path.relative_to(SRC) if path.is_relative_to(SRC) else path.relative_to(ROOT)
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


files: dict[str, Path] = {}
for base in (SRC, TESTS):
    for p in base.rglob("*.py"):
        if "__pycache__" not in p.parts:
            files[module_name(p)] = p
known = set(files)


def resolve(name: str) -> str | None:
    while name:
        if name in known:
            return name
        if "." not in name:
            return None
        name = name.rsplit(".", 1)[0]
    return None


edges: dict[str, set[str]] = defaultdict(set)
dynamic: set[str] = set()
has_code: dict[str, bool] = {}
for mod, path in files.items():
    tree = ast.parse(path.read_text(encoding="utf-8"))
    body = tree.body
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
        body = body[1:]
    has_code[mod] = bool(body)
    is_pkg = path.name == "__init__.py"
    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = mod.split(".")
                if not is_pkg:
                    base = base[:-1]
                if node.level > 1:
                    base = base[: len(base) - (node.level - 1)]
                prefix = ".".join(base)
                head = f"{prefix}.{node.module}" if node.module else prefix
            else:
                head = node.module or ""
            targets += [head] + [f"{head}.{a.name}" for a in node.names]
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name in ("import_module", "__import__"):
                dynamic.add(mod)
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    targets.append(node.args[0].value)
        elif isinstance(node, (ast.List, ast.Tuple)):
            elts = node.elts
            for a, b in zip(elts, elts[1:]):
                if (
                    isinstance(a, ast.Constant) and a.value == "-m"
                    and isinstance(b, ast.Constant) and isinstance(b.value, str)
                ):
                    targets.append(b.value)
    for t in targets:
        r = resolve(t)
        if r and r != mod:
            edges[mod].add(r)
            parts = r.split(".")
            for i in range(1, len(parts)):
                q = resolve(".".join(parts[:i]))
                if q:
                    edges[mod].add(q)


def closure(start: str) -> set[str]:
    seen = {start}
    stack = [start]
    while stack:
        for n in edges.get(stack.pop(), ()):
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


test_files = {m: p for m, p in files.items() if p.is_relative_to(TESTS) and p.name.startswith("test_")}
defs = {}
for m, p in test_files.items():
    tree = ast.parse(p.read_text(encoding="utf-8"))
    defs[m] = sum(
        1 for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
    )
total = sum(defs.values())
always = {
    m for m in test_files
    if m.startswith(("tests.architecture.", "tests.unit.scaffold.")) or m in dynamic
}
always_defs = sum(defs[m] for m in always)
reach: dict[str, set[str]] = defaultdict(set)
for t in test_files:
    for m in closure(t):
        if files[m].is_relative_to(SRC):
            reach[m].add(t)
rows = []
for m, p in files.items():
    if p.is_relative_to(SRC) and has_code[m]:
        sel = reach.get(m, set()) | always
        rows.append((m, round(sum(defs[t] for t in sel) / total, 3)))
shares = sorted(r[1] for r in rows)


def pct(q: float) -> float:
    return shares[min(len(shares) - 1, int(q * len(shares)))]


buckets = {"<=0.10": 0, "0.10-0.25": 0, "0.25-0.50": 0, "0.50-0.80": 0, ">0.80": 0}
for s in shares:
    key = "<=0.10" if s <= 0.10 else "0.10-0.25" if s <= 0.25 else "0.25-0.50" if s <= 0.50 else "0.50-0.80" if s <= 0.80 else ">0.80"
    buckets[key] += 1
print(json.dumps({
    "test_files": len(test_files),
    "test_defs": total,
    "always_files": len(always),
    "always_def_share": round(always_defs / total, 3),
    "dynamic_import_test_files": sorted(m for m in dynamic if m in test_files),
    "src_modules_with_code": len(rows),
    "selected_share_percentiles": {"p10": pct(0.10), "p25": pct(0.25), "p50": pct(0.50), "p75": pct(0.75), "p90": pct(0.90)},
    "selected_share_buckets": buckets,
    "highest": sorted(rows, key=lambda r: -r[1])[:8],
    "lowest": sorted(rows, key=lambda r: r[1])[:8],
}, indent=1))
