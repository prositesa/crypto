"""Throwaway: classify secret-pattern hits without printing a matched value."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", check=True).stdout.splitlines()
A64 = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{64}(?![A-Za-z0-9])")
PEMBLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*\n?\s*[A-Za-z0-9+/=]{20,}")
HEX = re.compile(r"^[0-9a-fA-F]{64}$")
non_hex = 0
for rel in files:
    p = ROOT / rel
    if rel.startswith(".cache/") or p.suffix in {".lock", ".png", ".ico", ".dll", ".pyc", ".whl", ".zip", ".db"} or not p.is_file():
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if PEMBLOCK.search(text):
        print("PEM PRIVATE BLOCK WITH BODY:", rel)
    for no, line in enumerate(text.splitlines(), 1):
        for m in A64.finditer(line):
            if not HEX.match(m.group(0)):
                non_hex += 1
                ctx = line.strip().replace(m.group(0), "<64alnum>")[:110]
                print(f"NONHEX64 {rel}:{no}: {ctx}")
print("non-hex 64-char runs:", non_hex)
