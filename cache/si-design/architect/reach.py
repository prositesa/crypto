"""Read-only AST scan: import graph of src, reverse reach, and test selection fractions.

Run: python -I -B .cache/si-design/architect/reach.py <repo_root>
Imports nothing from the project; parses files only; writes JSON to stdout.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
SRC = ROOT / "src"
TESTS = ROOT / "tests"
TOP = ("trader", "trader_domain", "trader_dash", "trader_harness", "trader_lab", "trader_ctl", "trader_shim")


def mod_name(path: Path, base: Path) -> str:
    rel = path.relative_to(base).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def imports_of(path: Path, modname: str, is_pkg: bool) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return set()
    out: set[str] = set()
    pkg = modname if is_pkg else modname.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                if node.level > 1:
                    base = base[: len(base) - (node.level - 1)]
                prefix = ".".join(base)
                m = f"{prefix}.{node.module}" if node.module else prefix
            else:
                m = node.module or ""
            out.add(m)
            for a in node.names:
                out.add(f"{m}.{a.name}")
    return out


src_mods: dict[str, Path] = {}
for p in SRC.rglob("*.py"):
    if "__pycache__" in p.parts:
        continue
    src_mods[mod_name(p, SRC)] = p


def resolve(names: set[str]) -> set[str]:
    hits: set[str] = set()
    for n in names:
        if not n.startswith(TOP):
            continue
        cand = n
        while cand:
            if cand in src_mods:
                hits.add(cand)
                break
            cand = cand.rpartition(".")[0]
    return hits


graph: dict[str, set[str]] = {}
for m, p in src_mods.items():
    graph[m] = resolve(imports_of(p, m, p.name == "__init__.py")) - {m}
    # a module import also loads its parent packages
    parts = m.split(".")
    for i in range(1, len(parts)):
        parent = ".".join(parts[:i])
        if parent in src_mods:
            graph[m].add(parent)

rev: dict[str, set[str]] = {m: set() for m in src_mods}
for m, deps in graph.items():
    for d in deps:
        rev[d].add(m)


def reach_up(changed: set[str]) -> set[str]:
    seen = set(changed)
    stack = list(changed)
    while stack:
        x = stack.pop()
        for y in rev.get(x, ()):  # modules that import x
            if y not in seen:
                seen.add(y)
                stack.append(y)
    return seen


def closure_down(start: set[str]) -> set[str]:
    seen = set(start)
    stack = list(start)
    while stack:
        x = stack.pop()
        for y in graph.get(x, ()):
            if y not in seen:
                seen.add(y)
                stack.append(y)
    return seen


# tests: direct src imports plus imports through test helper modules
test_files = [p for p in TESTS.rglob("*.py") if "__pycache__" not in p.parts]
test_mods = {mod_name(p, ROOT): p for p in test_files}
t_direct: dict[str, set[str]] = {}
t_local: dict[str, set[str]] = {}
for m, p in test_mods.items():
    names = imports_of(p, m, p.name == "__init__.py")
    t_direct[m] = resolve(names)
    t_local[m] = {n for n in names if n in test_mods or n.rpartition(".")[0] in test_mods}
    t_local[m] = {n if n in test_mods else n.rpartition(".")[0] for n in t_local[m]}


def test_src_closure(m: str, seen: set[str] | None = None) -> set[str]:
    seen = seen or set()
    if m in seen:
        return set()
    seen.add(m)
    out = set(t_direct.get(m, set()))
    for loc in t_local.get(m, set()):
        out |= test_src_closure(loc, seen)
    return out


test_cases = {m: p for m, p in test_mods.items() if p.name.startswith("test_")}
t_closure = {m: closure_down(test_src_closure(m)) for m in test_cases}
loc = {m: sum(1 for _ in p.open(encoding="utf-8", errors="replace")) for m, p in test_cases.items()}
total_loc = sum(loc.values())

samples = {
    "trader_domain.risk_codes": {"trader_domain.risk_codes"},
    "trader_domain.contract_family": {"trader_domain.contract_family"},
    "trader.marketdata.state": {"trader.marketdata.state"},
    "trader.adapters.binance.market_client": {"trader.adapters.binance.market_client"},
    "trader.config.keys": {"trader.config.keys"},
    "trader.admin.vault (all)": {m for m in src_mods if m.startswith("trader.admin.vault")},
    "trader_dash (all)": {m for m in src_mods if m.startswith("trader_dash")},
}
res = {}
for name, ch in samples.items():
    ch = {c for c in ch if c in src_mods}
    if not ch:
        res[name] = "absent"
        continue
    up = reach_up(ch)
    sel = [m for m in test_cases if t_closure[m] & up]
    res[name] = {
        "affected_src_modules": len(up),
        "selected_test_files": len(sel),
        "of_test_files": len(test_cases),
        "selected_test_loc_share": round(sum(loc[m] for m in sel) / total_loc, 3),
    }

fan_in = sorted(((len(reach_up({m})) - 1, m) for m in src_mods), reverse=True)[:12]
print(json.dumps({
    "src_modules": len(src_mods),
    "test_case_files": len(test_cases),
    "test_loc": total_loc,
    "samples": res,
    "largest_reverse_reach": fan_in,
    "vault_closure": sorted(closure_down({m for m in src_mods if m.startswith("trader.admin.vault")})),
    "signing_closure": sorted(closure_down({m for m in src_mods if m.endswith("signing")})),
}, indent=1))
