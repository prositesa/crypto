from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
OLD = OUT.parent / 'caller-current-82'
BASE = 'c3ce67b4399faca2453dde6c544c482359682095'
P6 = 'e9f4821e4ac92dca2b56e7210bcab0f3e0d957b9'
PATCH = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-h3-gate-read-adoption-01a20b61/v1/source5.patch')

assert hashlib.sha256(PATCH.read_bytes()).hexdigest() == '49532fa59a2e78156fe094afe23bd02eb0c91e5b9edf5d46b2c0ae042cea3650'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def definition(raw, name):
    lines = raw.decode().splitlines(keepends=True)
    tree = ast.parse(raw)
    node = next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name)
    start = min([node.lineno, *[n.lineno for n in node.decorator_list]]) - 1
    return ''.join(lines[start:node.end_lineno])

before = ['scripts/linux_gate.py', 'scripts/linux_si9_root_control.py', 'tests/unit/scaffold/test_linux_si9_root_control.py']
for name in before:
    raw = git('show', BASE + ':' + name)
    dest = OUT / 'before' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    assert not dest.exists() or dest.read_bytes() == raw
    dest.write_bytes(raw)
    target = OUT / 'candidate' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if name.startswith('scripts/'):
        assert raw == (OLD / 'before' / name).read_bytes()
        target.write_bytes((OLD / 'candidate' / name).read_bytes())
    else:
        target.write_bytes(raw)
helper = 'tests/unit/service/paper_gate_native_controls.py'
dest = OUT / 'candidate' / helper
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_bytes((OLD / 'candidate' / helper).read_bytes())

references = [*before, 'scripts/linux_trade_portal_data.py', 'scripts/linux_trade_portal_control.py', 'tests/unit/scaffold/test_linux_gate_precondition.py']
refs = {}
for name in references:
    raw = git('show', P6 + ':' + name)
    dest = OUT / 'source-basis' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    refs[name] = raw

# Contextual reuse of exact existing own-FD repair, not a P6 whole-source copy.
control = OUT / 'candidate/scripts/linux_si9_root_control.py'
raw = control.read_bytes()
s = raw.decode()
old_cohort = definition(raw, '_role_gate_cohort')
new_cohort = definition(refs['scripts/linux_si9_root_control.py'], '_role_gate_cohort')
copy = definition(refs['scripts/linux_si9_root_control.py'], '_role_gate_copy')
s = s.replace(old_cohort, new_cohort + '\n\n\n' + copy, 1)
control.write_text(s, encoding='utf-8', newline='\n')
test = OUT / 'candidate/tests/unit/scaffold/test_linux_si9_root_control.py'
s = test.read_text(encoding='utf-8')
assert 'import stat\n' not in s
s = s.replace('import signal\n', 'import signal\nimport stat\n', 1)
s += '\n\n' + definition(refs['tests/unit/scaffold/test_linux_si9_root_control.py'], 'test_gate_cohort_actual_owned_fd_handoff_and_primary_survive_close_failure')
test.write_text(s, encoding='utf-8', newline='\n')

refrows = {name: hashlib.sha256(raw).hexdigest() for name, raw in refs.items()}
(OUT / 'context-progress.json').write_text(json.dumps({'base': BASE, 'P6_tested': P6, 'source5_patch_sha256': hashlib.sha256(PATCH.read_bytes()).hexdigest(), 'source_basis_only_not_adopted': refrows, 'actual_candidates': ['scripts/linux_gate.py', 'scripts/linux_si9_root_control.py', helper, 'tests/unit/scaffold/test_linux_si9_root_control.py'], 'pending': 'DATA helper + UID/precondition exact dependency decision; missing test_linux_gate_precondition.py cannot absorb expectation-only hunks.'}, indent=2) + '\n', encoding='utf-8')
print('Contextual four independent candidates prepared; dependency source preserved read-only in own CACHE basis.')
