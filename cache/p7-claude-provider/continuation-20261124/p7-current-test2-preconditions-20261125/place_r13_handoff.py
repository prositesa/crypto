from pathlib import Path

roots = [
    Path('C:/Users/NSDAA/CRYPTO'),
    Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124'),
]
prefix = b'- **P7 R13 SOURCE2 RETURNED / INDEPENDENT A COMPLETED, 2026-11-25:**'
for root in roots:
    path = root / 'docs/HANDOFF.md'
    raw = path.read_bytes()
    assert raw.count(prefix) == 1
    offset = raw.index(prefix)
    suffix = raw[offset:]
    rows = suffix.splitlines()
    assert len(rows) == 2 and rows[1] == b''
    entry = rows[0]
    previous = raw[:offset]
    path.write_bytes(entry + b'\n\n' + previous)
    assert path.read_bytes()[len(entry) + 2:] == previous
    print(f'Placed owned R13 entry first; all prior bytes held: {path}')
