"""Preserve check adapters; derive only one-file/static and 19-mutant pure-AST inputs."""
from pathlib import Path
import ast
import hashlib
import io
import json
import subprocess
import tokenize

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1'
D = R / '_wf/codex-01a187fc'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
preparation = E / 'checks-preparation-v1'
assert not preparation.exists()
preparation.mkdir()
source = W / 'tests/architecture/test_tripwires.py'
raw = source.read_bytes()
(preparation / 'BEFORE_FORMAT.py').write_bytes(raw)
ruff = subprocess.run([str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', '--fix', str(source)], cwd=W, capture_output=True)
(preparation / 'ruff-fix.stdout.log').write_bytes(ruff.stdout)
(preparation / 'ruff-fix.stderr.log').write_bytes(ruff.stderr)
text = source.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
repairs = []
for token in tokenize.generate_tokens(io.StringIO(text).readline):
    if token.type != tokenize.STRING or token.start[0] != token.end[0]:
        continue
    index = token.start[0] - 1
    line = lines[index]
    if len(line.rstrip('\n')) <= 100:
        continue
    prefix, suffix = line[:token.start[1]], line[token.end[1]:].rstrip('\n')
    if prefix.strip() or suffix.strip() not in {'', ','}:
        continue
    value = ast.literal_eval(token.string)
    assert isinstance(value, str)
    remaining, pieces = value, []
    while len(remaining) > 68:
        end = remaining.rfind(' ', 0, 68)
        if end <= 0:
            break
        pieces.append(remaining[:end + 1])
        remaining = remaining[end + 1:]
    pieces.append(remaining)
    assert ''.join(pieces) == value
    repairs.append((index, '\n'.join(prefix + repr(piece) for piece in pieces) + suffix + '\n'))
for index, replacement in reversed(repairs):
    lines[index] = replacement
text = ''.join(lines)
ast.parse(text)
newline = '\r\n' if b'\r\n' in raw else '\n'
source.write_bytes(text.replace('\n', newline).encode('utf-8'))
derivatives = [
    ('portal_architecture_static2_20261113.py', 'portal_architecture_repair_static1_20261113.py', [
        ("root-architecture-client-v1'", "root-architecture-client-v1/review-repair-v1'"),
        ("names = ['tests/architecture/rules/scope_portal.py', 'tests/architecture/test_tripwires.py']", "names = ['tests/architecture/test_tripwires.py']"),
    ]),
    ('portal_core_architecture_ast_controls_linux_20261113.py', 'portal_core_architecture_repair_ast_controls_linux_20261113.py', [
        ('len(set(faults)) == 16', 'len(set(faults)) == 19'),
    ]),
    ('run_portal_core_architecture_ast_controls_20261113.py', 'run_portal_core_architecture_repair_ast_controls_20261113.py', [
        ("root-architecture-client-v1'", "root-architecture-client-v1/review-repair-v1'"),
        ('portal_core_architecture_ast_controls_linux_20261113.py', 'portal_core_architecture_repair_ast_controls_linux_20261113.py'),
        ('static-002/RESULT.json', 'static-001/RESULT.json'),
        ('p6-portal-core-', 'p6-portal-core-review-'),
    ]),
]
metadata = []
for before_name, after_name, edits in derivatives:
    before = (D / before_name).read_bytes()
    text = before.decode('utf-8')
    for old, new in edits:
        assert text.count(old) == 1, (before_name, old)
        text = text.replace(old, new, 1)
    ast.parse(text)
    inverse = text
    for old, new in reversed(edits):
        assert inverse.count(new) == 1
        inverse = inverse.replace(new, old, 1)
    assert inverse.encode('utf-8') == before
    target = D / after_name
    assert not target.exists()
    target.write_text(text, encoding='utf-8', newline='')
    assert target.read_bytes() == text.encode('utf-8')
    metadata.append({'predecessor': before_name, 'predecessor_sha256': sha(before), 'derived': after_name,
                     'derived_sha256': sha(target.read_bytes()), 'edits': edits, 'whole_byte_inverse_exact': inverse.encode('utf-8') == before})
(preparation / 'RESULT.json').write_text(json.dumps({'format_preparation_ruff_fix_exit': ruff.returncode, 'split_literal_lines': len(repairs), 'adapters': metadata}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'split_literal_lines': len(repairs), 'ruff_fix_exit_preserved': ruff.returncode, 'check_preparation_sha256': sha((preparation / 'RESULT.json').read_bytes())}))
