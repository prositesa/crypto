"""Which test files import (transitively) a module PR31 changes, and which folders hold them.

Usage: python closure.py <changed-files-list> (run from the worktree root). The changed list is
``git diff --name-only origin/main..HEAD``. Prints the affected test folders with file counts and
writes the full mapping as JSON to stdout's last line.
"""

import ast
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path.cwd()
PRUNE = {"__pycache__", ".venv", ".cache", "_wf"}


def module_of(path: pathlib.Path) -> str:
    rel = path.relative_to(ROOT)
    parts = list(rel.parts)
    if parts[0] == "src":
        parts = parts[1:]
    parts[-1] = parts[-1][:-3]
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


files = [
    p
    for top in ("src", "tests", "scripts")
    for p in (ROOT / top).rglob("*.py")
    if PRUNE.isdisjoint(p.relative_to(ROOT).parts)
]
by_module = {module_of(p): p for p in files}
imports: dict[str, set[str]] = {}
for path in files:
    mod = module_of(path)
    found: set[str] = set()
    tree = ast.parse(path.read_bytes())
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        for name in names:
            while name:
                if name in by_module:
                    found.add(name)
                    break
                name = name.rpartition(".")[0]
    # a package's __init__ runs when any submodule is imported
    for name in list(found):
        parent = name.rpartition(".")[0]
        while parent:
            if parent in by_module:
                found.add(parent)
            parent = parent.rpartition(".")[0]
    imports[mod] = found

changed_paths = [ln.strip() for ln in open(sys.argv[1], encoding="utf-8") if ln.strip()]
changed = {module_of(ROOT / p) for p in changed_paths if p.endswith(".py") and (ROOT / p).exists()}

closure_hits: dict[str, list[str]] = {}
for mod, path in by_module.items():
    rel = path.relative_to(ROOT).as_posix()
    if not rel.startswith("tests/") or not path.name.startswith("test_"):
        continue
    seen = {mod}
    stack = [mod]
    while stack:
        current = stack.pop()
        for nxt in imports.get(current, ()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    hit = sorted(seen & changed)
    if hit:
        closure_hits[rel] = hit
folders = collections.Counter(str(pathlib.PurePosixPath(r).parent) for r in closure_hits)
for folder, n in sorted(folders.items()):
    print(folder, n)
print("changed modules:", len(changed), "affected test files:", len(closure_hits))
print(json.dumps(closure_hits))
