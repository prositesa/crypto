"""Scratch measurement (self-improvement design, build-test lane): import-graph test selection.

Reads src/ and tests/ with ast only (nothing imported, nothing executed). For every test file it
computes the transitive closure of project modules it imports; for every src module it counts the
test files (and 'def test_' functions) whose closure contains it. Prints a JSON summary.

Run: python -I .cache/si-design/build-test/import_select.py <repo-root>
"""

import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
SRC = ROOT / "src"
TESTS = ROOT / "tests"
PACKAGES = ("trader", "trader_domain", "trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab")


def module_name(path: Path) -> str:
    if path.is_relative_to(SRC):
        rel = path.relative_to(SRC)
    else:
        rel = path.relative_to(ROOT)
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


files: dict[str, Path] = {}
for base in (SRC, TESTS):
    for p in base.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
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
dynamic: list[str] = []
for mod, path in files.items():
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        continue
    is_pkg = path.name == "__init__.py"
    for node in ast.walk(tree):
        targets: list[str] = []
        if isinstance(node, ast.Import):
            targets = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = mod.split(".")
                if not is_pkg:
                    base = base[:-1]
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                prefix = ".".join(base)
                head = f"{prefix}.{node.module}" if node.module else prefix
            else:
                head = node.module or ""
            targets = [head] + [f"{head}.{a.name}" for a in node.names]
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name in ("import_module", "__import__"):
                dynamic.append(mod)
        for t in targets:
            r = resolve(t)
            if r and r != mod:
                edges[mod].add(r)
        # a package import also loads the package __init__ chain
    for t in list(edges[mod]):
        parts = t.split(".")
        for i in range(1, len(parts)):
            r = resolve(".".join(parts[:i]))
            if r:
                edges[mod].add(r)


def closure(start: str) -> set[str]:
    seen = {start}
    stack = [start]
    while stack:
        m = stack.pop()
        for n in edges.get(m, ()):
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


test_files = {m: p for m, p in files.items() if p.is_relative_to(TESTS) and p.name.startswith("test_")}
test_defs = {}
for m, p in test_files.items():
    text = p.read_text(encoding="utf-8")
    test_defs[m] = sum(1 for line in text.splitlines() if line.lstrip().startswith(("def test_", "async def test_")))
total_defs = sum(test_defs.values())

reach: dict[str, set[str]] = defaultdict(set)  # src module -> test files
for t in test_files:
    for m in closure(t):
        if files[m].is_relative_to(SRC):
            reach[m].add(t)

src_mods = sorted(m for m, p in files.items() if p.is_relative_to(SRC))
rows = []
for m in src_mods:
    tf = reach.get(m, set())
    rows.append((m, len(tf), sum(test_defs[t] for t in tf)))


def group(prefix: str) -> dict[str, float]:
    sel = [r for r in rows if r[0] == prefix or r[0].startswith(prefix + ".")]
    if not sel:
        return {}
    shares = sorted(r[2] / total_defs for r in sel)
    return {
        "modules": len(sel),
        "median_def_share": round(shares[len(shares) // 2], 3),
        "max_def_share": round(shares[-1], 3),
        "min_def_share": round(shares[0], 3),
    }


out = {
    "src_modules": len(src_mods),
    "test_files": len(test_files),
    "test_defs": total_defs,
    "modules_with_no_test_reach": [r[0] for r in rows if r[1] == 0][:40],
    "count_no_test_reach": sum(1 for r in rows if r[1] == 0),
    "dynamic_import_sites": sorted(set(dynamic)),
    "top_reach": sorted(rows, key=lambda r: -r[2])[:15],
    "groups": {
        g: group(g)
        for g in (
            "trader_domain", "trader.risk", "trader.execution", "trader.recon", "trader.admin",
            "trader.adapters", "trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx",
            "trader.marketdata", "trader.config", "trader.store", "trader.sys", "trader.learn",
            "trader.intel", "trader.agent", "trader.tools", "trader_lab", "trader_dash", "trader_ctl",
            "trader_harness", "trader_shim",
        )
    },
    "sample": {m: (n, d) for m, n, d in rows if m in (
        "trader_domain.clock", "trader_domain.canonical_json", "trader_domain.market_models",
        "trader_domain.risk_limits", "trader.marketdata.state", "trader.marketdata.book_sync",
        "trader.config.registry", "trader.config.keys", "trader.store.volume",
        "trader.adapters.binance.parse_market_rest", "trader_domain.order_book",
    )},
}
print(json.dumps(out, indent=1))
