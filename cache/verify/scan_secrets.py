"""Throwaway verify scan: secret-looking text in every file git would track (cached + untracked,
not ignored). Prints file:line:kind, never the matched value (only length and a 4-char prefix hash
mask). Run: .venv/Scripts/python.exe .cache/verify/scan_secrets.py"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
files = subprocess.run(
    ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
    cwd=ROOT,
    capture_output=True,
    text=True,
    encoding="utf-8",
    check=True,
).stdout.splitlines()

PATTERNS = {
    "pem-private": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "pem-any": re.compile(r"-----BEGIN [A-Z ]+-----"),
    "alnum64": re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{64}(?![A-Za-z0-9])"),
    "base64-88": re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{86}==(?![A-Za-z0-9+/=])"),
    "base64-44": re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])"),
    "sk-key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "aws": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "slack": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "bearer": re.compile(r"\bbearer\s+[A-Za-z0-9._~+/-]{20,}", re.IGNORECASE),
    "signature=hex": re.compile(r"signature=[A-Za-z0-9%+/=]{20,}"),
}
SKIP_SUFFIX = {".lock", ".png", ".ico", ".dll", ".pyc", ".whl", ".zip", ".db"}
hits: list[tuple[str, int, str, int]] = []
scanned = 0
for rel in files:
    p = ROOT / rel
    if p.suffix in SKIP_SUFFIX or not p.is_file():
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    scanned += 1
    for no, line in enumerate(text.splitlines(), 1):
        for kind, rx in PATTERNS.items():
            m = rx.search(line)
            if m:
                hits.append((rel, no, kind, len(m.group(0))))
print(f"scanned {scanned} text files of {len(files)}")
for rel, no, kind, n in hits:
    print(f"{rel}:{no}:{kind}:len={n}")
print(f"hits: {len(hits)}")
sys.exit(0)
