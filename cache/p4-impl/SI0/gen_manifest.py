"""Scratch (SI0): write src/trader_safebox/data/MANIFEST.toml from the tree."""
import hashlib, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TREES = ("src/trader_safebox", "tests/safebox", "tests/invariants")
SKIP = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
HEADER = re.compile(r"^# FROZEN: (?:(?P<invariant>invariant)|pin (?P<bound>\S+))$")

files = set()
for tree in TREES:
    for p in (ROOT / tree).rglob("*"):
        rel = p.relative_to(ROOT)
        if p.is_file() and SKIP.isdisjoint(rel.parts) and p.suffix != ".pyc":
            files.add(rel.as_posix())
files.add("deps/locks/safebox.lock")
files.discard(MANIFEST)
out = [
    "# MANIFEST of the safe box (.cache/si-design/PLAN.md 4.3, 4.9 TW1; section 5.1 law 5).",
    "# The sha256 of every safe-box file (src/trader_safebox, tests/safebox, tests/invariants and",
    "# deps/locks/safebox.lock; this file excepted), the kind of every frozen test file (FILE,",
    "# INVARIANT, or PIN with its bound data), and every row of deps/locks/safebox.lock. A task that",
    "# changes a safe-box file updates its row in the same task; changing a frozen file's kind is",
    "# LOCKED (4.9). Checked by tests/safebox/frozen/test_boundary.py (INVARIANT).",
    "",
    "format = 1",
    "",
]
for rel in sorted(files):
    data = (ROOT / rel).read_bytes()
    kind, bound = "FILE", None
    if rel.endswith(".py"):
        first = data.split(b"\n", 1)[0].decode("utf-8")
        m = HEADER.fullmatch(first)
        if m:
            kind, bound = ("INVARIANT", None) if m["invariant"] else ("PIN", m["bound"])
    out += ["[[file]]", f'path = "{rel}"', f'kind = "{kind}"']
    if bound:
        out.append(f'bound = "{bound}"')
    out += [f'sha256 = "{hashlib.sha256(data).hexdigest()}"', ""]
logical = re.sub(r"\\\n\s*", " ", (ROOT / "deps/locks/safebox.lock").read_text(encoding="utf-8"))
for line in logical.splitlines():
    m = re.fullmatch(r"(?P<name>[A-Za-z0-9._-]+)==(?P<version>\S+)(?P<rest>.*)", line)
    if m:
        hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", m["rest"])
        out += ["[[lock]]", f'name = "{m["name"].lower()}"', f'version = "{m["version"]}"',
                "sha256 = [" + ", ".join(f'"{h}"' for h in hashes) + "]", ""]
(ROOT / MANIFEST).write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
print(len(files), "files")
