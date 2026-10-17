"""Manifest of the tree for the Step 1b report (throwaway, .cache)."""

import collections
import pathlib
import xml.etree.ElementTree as ET

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")


def loc(p: pathlib.Path) -> int:
    return len(p.read_text(encoding="utf-8").splitlines())


print("== src packages (py files / lines)")
for pkg in sorted((ROOT / "src").iterdir()):
    if pkg.is_dir() and pkg.name != "__pycache__":
        files = [f for f in pkg.rglob("*.py") if "__pycache__" not in f.parts]
        total = sum(loc(f) for f in files)
        nonempty = [f for f in files if f.name != "__init__.py" or loc(f) > 12]
        print(f"{pkg.name:16s} files={len(files):3d} lines={total:5d}")
for sub in ("trader/config", "trader/store", "trader_domain"):
    d = ROOT / "src" / sub
    print(f"-- {sub}")
    for f in sorted(d.glob("*.py")):
        print(f"   {f.name:22s} {loc(f):4d}")
print("== empty/docstring-only later-phase packages")
import ast

for f in sorted((ROOT / "src").rglob("*.py")):
    if "__pycache__" in f.parts:
        continue
    rel = f.relative_to(ROOT / "src").as_posix()
    if rel.startswith(("trader/config/", "trader/store/", "trader_domain/")):
        continue
    tree = ast.parse(f.read_text(encoding="utf-8"))
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    if body:
        print("   NON-DOCSTRING CONTENT:", rel, [type(n).__name__ for n in body][:5])
count = sum(1 for f in (ROOT / "src").rglob("*.py") if "__pycache__" not in f.parts)
print("   total .py under src:", count)

print("== tests per file (from junit-utf8-unset.xml)")
root = ET.parse(ROOT / ".cache/reporter/junit-utf8-unset.xml").getroot()
per = collections.Counter()
skipped = collections.Counter()
for tc in root.iter("testcase"):
    cls = tc.get("classname", "")
    mod = ".".join(p for p in cls.split(".") if p.startswith(("test_", "tests")) or p in ("unit", "architecture", "store", "config", "scaffold", "boundary", "domain"))
    file_ = "/".join(cls.split(".")[:-1]) if cls.split(".")[-1][:1].isupper() else "/".join(cls.split("."))
    per[file_] += 1
    if any(ch.tag == "skipped" for ch in tc):
        skipped[file_] += 1
for k in sorted(per):
    print(f"   {k:70s} {per[k]:5d}" + (f"  (skipped {skipped[k]})" if skipped[k] else ""))
print("   total:", sum(per.values()))

print("== other deliverables")
for rel in [
    "pyproject.toml", "requirements.lock", "requirements-dev.lock", ".gitignore", ".gitattributes",
    ".editorconfig", "bootstrap.example.toml", "config/settings/defaults.export.toml",
    "scripts/lock.py", "scripts/vp08_import_check.py", "tools/README.md", "deps/README.md",
    "deps/lock-manifest.json", "deps/release-ages.json", "deps/release-policy.json",
]:
    p = ROOT / rel
    print(f"   {rel:42s} {'present' if p.exists() else 'MISSING':8s} {loc(p) if p.exists() else 0:5d} lines")
print("   deps/locks:", sorted(p.name for p in (ROOT / "deps/locks").iterdir()))
print("   docs/evidence/step-1b:", sorted(p.name for p in (ROOT / "docs/evidence/step-1b").iterdir()))
print("   tests/ dirs with only __init__.py:", [d.name for d in sorted((ROOT / "tests").iterdir()) if d.is_dir() and d.name != "__pycache__" and [f.name for f in d.glob("*") if f.name != "__pycache__"] == ["__init__.py"]])
