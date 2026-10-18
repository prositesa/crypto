import sys
from pathlib import Path

def apply(path, pairs):
    p = Path(path)
    s = p.read_bytes().decode("utf-8")
    for old, new, count in pairs:
        n = s.count(old)
        if n != count:
            raise SystemExit(f"{old[:60]!r} occurs {n} times, expected {count}")
        s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))
