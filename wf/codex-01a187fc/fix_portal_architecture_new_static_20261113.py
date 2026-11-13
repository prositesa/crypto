"""New appended architecture controls only: lint formatting and local AST narrowing."""
from pathlib import Path
import ast
import io
import json
import subprocess
import tokenize

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
N = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1/new-static-repair-v1'
p = W / 'tests/architecture/test_tripwires.py'
assert not N.exists()
N.mkdir()
raw = p.read_bytes()
(N / 'BEFORE.py').write_bytes(raw)
result = subprocess.run([str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', '--fix', str(p)], cwd=W, capture_output=True)
(N / 'ruff-fix.stdout.log').write_bytes(result.stdout)
(N / 'ruff-fix.stderr.log').write_bytes(result.stderr)
(N / 'ruff-fix.RESULT.json').write_text(json.dumps({'exit': result.returncode}) + '\n', encoding='utf-8')
text = p.read_text(encoding='utf-8')
old = '        assert values[name] is not None\n        assert ast.literal_eval(values[name]) == expected\n'
assert text.count(old) == 1
text = text.replace(old, '        value = values[name]\n        assert value is not None\n        assert ast.literal_eval(value) == expected\n', 1)
lines = text.splitlines(keepends=True)
repairs = []
for token in tokenize.generate_tokens(io.StringIO(text).readline):
    if token.type != tokenize.STRING or token.start[0] != token.end[0]:
        continue
    index = token.start[0] - 1
    line = lines[index]
    if len(line.rstrip('\n')) <= 100:
        continue
    prefix = line[:token.start[1]]
    suffix = line[token.end[1]:].rstrip('\n')
    if prefix.strip() or suffix.strip() not in {'', ','}:
        continue
    value = ast.literal_eval(token.string)
    assert isinstance(value, str)
    remaining = value
    pieces = []
    while len(remaining) > 68:
        end = remaining.rfind(' ', 0, 68)
        if end <= 0:
            break
        pieces.append(remaining[:end + 1])
        remaining = remaining[end + 1:]
    pieces.append(remaining)
    assert ''.join(pieces) == value
    replacement = '\n'.join(prefix + repr(piece) for piece in pieces) + suffix + '\n'
    repairs.append((index, replacement))
for index, replacement in reversed(repairs):
    lines[index] = replacement
updated = ''.join(lines)
ast.parse(updated)
newline = '\r\n' if b'\r\n' in raw else '\n'
p.write_bytes(updated.replace('\n', newline).encode('utf-8'))
(N / 'AFTER.py').write_bytes(p.read_bytes())
print(json.dumps({'split_literal_lines': len(repairs), 'ruff_fix_exit_preserved': result.returncode, 'source_only_new_defs': True}))
