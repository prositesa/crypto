import hashlib
from pathlib import Path

h = hashlib.sha256()
for root in ("src", "tests", "scripts", "tools", "pyproject.toml", "config"):
    p = Path(root)
    files = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    for f in files:
        h.update(f.as_posix().encode())
        h.update(f.read_bytes())
print(h.hexdigest()[:16])
