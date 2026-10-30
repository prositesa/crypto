"""Refresh MANIFEST sha256 rows of changed safe-box files and add rows for new ones (FILE)."""

import hashlib
import re
import subprocess
from pathlib import Path

MANIFEST = Path("src/trader_safebox/data/MANIFEST.toml")
text = MANIFEST.read_text(encoding="utf-8")
row = re.compile(r'\[\[file\]\]\npath = "([^"]+)"\nkind = "([A-Z]+)"\n(bound = "[^"]+"\n)?sha256 = "([0-9a-f]{64})"\n')
listed = {m.group(1) for m in row.finditer(text)}


def sha(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def refresh(match: re.Match[str]) -> str:
    path, kind, bound, old = match.group(1), match.group(2), match.group(3) or "", match.group(4)
    new = sha(path) if Path(path).is_file() else old
    if new != old:
        print("updated", path)
    return f'[[file]]\npath = "{path}"\nkind = "{kind}"\n{bound}sha256 = "{new}"\n'


text = row.sub(refresh, text)
untracked = subprocess.run(
    ["git", "ls-files", "--others", "--exclude-standard", "src/trader_safebox", "tests/safebox"],
    capture_output=True, text=True, check=True,
).stdout.split()
new_rows = ""
for path in sorted(untracked):
    if path not in listed and not path.endswith(".pyc"):
        print("added", path)
        new_rows += f'\n[[file]]\npath = "{path}"\nkind = "FILE"\nsha256 = "{sha(path)}"\n'
MANIFEST.write_text(text.rstrip("\n") + "\n" + new_rows, encoding="utf-8", newline="\n")
