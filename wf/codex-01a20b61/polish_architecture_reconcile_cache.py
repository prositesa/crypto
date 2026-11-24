from __future__ import annotations
import ast
from pathlib import Path
import subprocess

OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/candidate-v1/source')
ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
path = OUT / 'tests/architecture/rules/encoding.py'
s = path.read_text(encoding='utf-8').replace('Flag every text open or subprocess decode in ``tree`` that does not name UTF-8 or strict ASCII.', 'Flag text opens and subprocess decodes without UTF-8 or strict ASCII.')
path.write_text(s, encoding='utf-8', newline='\n')
path = OUT / 'tests/architecture/test_tripwires.py'
s = path.read_text(encoding='utf-8')
start = s.index('    _portal_core_statements(tree.body, "_TLS_INPUT_MODE: Final = 0o400")', s.index('def _assert_portal_listener_context('))
end = s.index('    build = _portal_core_function(tree, "build_server")', start)
block = s[start:end]
helper = 'def _assert_inherited_portal_tls(tree: ast.Module, inherited: ast.FunctionDef) -> None:\n' + block + '\n\n'
s = s[:start] + '    _assert_inherited_portal_tls(tree, inherited)\n' + s[end:]
start = s.index('def _assert_portal_listener_context(')
s = s[:start] + helper + s[start:]
s = s.replace('"_TLS_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK",', '"_TLS_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | "\n        "fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK",')
s = s.replace('"and not flags & os.O_PATH and fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS))",', '"and not flags & os.O_PATH "\n        "and fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS))",')
s = s.replace('"_require(condition=sys.platform == \'linux\' and os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3)",', '"_require(condition=sys.platform == \'linux\' "\n        "and os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3)",')
path.write_text(s, encoding='utf-8', newline='\n')
path = OUT / 'tests/unit/boundary/test_type_checking_stub_rule.py'
s = path.read_text(encoding='utf-8')
tree = ast.parse(s)
lines = s.splitlines(True)
for line in range(len(lines)-1,-1,-1):
    if len(lines[line].rstrip()) > 100:
        raw = lines[line]
        # Only fixture source strings are long. Split one literal at its escaped line boundary.
        marker = raw.find('\\nif ')
        if marker != -1:
            split = marker + 2
            lines[line] = raw[:split] + '"\n' + raw[:len(raw)-len(raw.lstrip())] + '"' + raw[split:]
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
for path in sorted(OUT.rglob('*.py')):
    rel = path.relative_to(OUT).as_posix()
    fix = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', '--fix', '--stdin-filename', rel, '-'], input=path.read_bytes(), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # ruff's stdin fix returns the changed source on stdout, independently of remaining style status.
    if fix.stdout:
        ast.parse(fix.stdout)
        path.write_bytes(fix.stdout)
    fmt = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--stdin-filename', rel, '-'], input=path.read_bytes(), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    ast.parse(fmt.stdout)
    path.write_bytes(fmt.stdout)
print('CACHE style corrections and helper split complete; runtime UNRUN')
