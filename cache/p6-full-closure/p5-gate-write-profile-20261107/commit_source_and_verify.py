from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-native-gate-write-profile'
BASE = 'a74eb7203aa731a18ab6bff031a74eb96b8559dd'
NAME = 'src/trader/sys/service/sbox_channel.py'
TEST = 'tests/unit/service/test_sbox_write_profile.py'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=WORK)

before = ast.parse(git('show', BASE + ':' + NAME).decode('utf-8'))
after = ast.parse((WORK / NAME).read_text(encoding='utf-8'))
new = [n for n in after.body if isinstance(n, ast.ClassDef) and n.name == 'NativeGateWriteProfile']
assert len(new) == 1
after.body.remove(new[0])
imports = [n for n in after.body if isinstance(n, ast.ImportFrom) and n.module == 'trader.config.keys']
assert len(imports) == 1
assert [n.name for n in imports[0].names] == ['EXEC_GATE_READ_TIMEOUT_MS', 'EXEC_GATE_WRITE_TIMEOUT_MS']
imports[0].names = imports[0].names[:1]
assert ast.dump(after) == ast.dump(before)
for row in json.loads((Q / 'FINAL_SOURCE_CHECKS.json').read_text(encoding='utf-8')):
    assert row['exit'] == 0
test = ast.parse((WORK / TEST).read_text(encoding='utf-8'))
cases = 0
functions = 0
for node in test.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    functions += 1
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            names = ast.literal_eval(decorator.args[0])
            names = names.replace(' ', '').split(',') if isinstance(names, str) else names
            assert 'request' not in names
            count *= len(ast.literal_eval(decorator.args[1]))
    cases += count
assert (functions, cases) == (8, 18)
proof = {
    'base': BASE,
    'old_whole_source_inverse_AST': 'EXACT after removing only new class + one key import',
    'old_named_functions_and_classes': 'ALL EXACT; no move, rename or split; no H1-H5 target changed',
    'new_module': TEST, 'literal_functions': functions, 'literal_cases': cases, 'reserved_request': 'ABSENT',
    'source_sha256': hashlib.sha256((WORK / NAME).read_bytes()).hexdigest(),
    'test_sha256': hashlib.sha256((WORK / TEST).read_bytes()).hexdigest(),
    'effective_plan': {'path': '.cache/p5-design/PLAN.md', 'sha256': hashlib.sha256((ROOT / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest(), 'expected': 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'},
    'protected': {}, 'phase_accepted': False,
}
assert proof['effective_plan']['sha256'] == proof['effective_plan']['expected']
for name in ['src/trader/adapters/base/sbox_client.py', 'src/trader/adapters/base/license.py', 'src/trader/adapters/binance/license.py', 'tests/unit/transport/test_sbox_client.py', 'tests/unit/service/test_sbox_channel.py', 'deploy/router/supervisor_image.py']:
    data = git('show', BASE + ':' + name)
    assert data == (WORK / name).read_bytes(), name
    proof['protected'][name] = hashlib.sha256(data).hexdigest()
(Q / 'SOURCE_INVERSE_AND_SELECTOR_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
body = ('Root authored the precisely claimed separate NativeGateWriteProfile DATA view, sharing original metadata/Settings/Clock and native worker; all original module AST is exact after removing only new class +one key import. '
        'Actual registered write connect timeout and caller deadline are preserved; original metadata observation keeps its stricter read bound and late-result/reap rules. Policy/read purposes/parser/NativeReadOpener, SignedVenueClient, software lock and IMAGE bytes are exact. '
        'New whole module has8 literal functions/18 cases: same owner, original client closed without software lock, absent/malformed metadata, write/read budgets, expired cutoff, cancellation/physical reap and owner change/expiry. '
        'Ruff/format/strict mypy2 GREEN; initial draft composite assertion and mypy property narrowing findings preserved and corrected before native, no rule waiver. '
        'New18 are UNRUN; first frozen Linux B follows; original passes are not replayed. Nonauthor UID review pending before samePR134 handback. Actual phase/slot/factory producers and full gates/acceptance remain OPEN. Evidence .cache/p6-full-closure/p5-gate-write-profile-20261107.')
path = WORK / 'docs/HANDOFF.md'
prior = path.read_bytes()
text = prior.decode('utf-8')
lines = text.splitlines()
current = [i for i, line in enumerate(lines) if line.startswith('- **P5 closed native gate-write profile CURRENT:**')]
board = [i for i, line in enumerate(lines) if line.startswith('| P5 closed native gate-write profile |')]
assert len(current) == len(board) == 1
lines[current[0]] = '- **P5 closed native gate-write profile CURRENT:** ' + body
lines[board[0]] = '| P5 closed native gate-write profile | Root source / UID review / win-naji | ' + body + ' |'
text = '\n'.join(lines) + '\n'
anchor = '## Summary for the user\n\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '- مصدر معلومات اتصال الكتابة مكتوب فوق الناقل الأصلي، دون توسيع الصلاحيات؛ الفحص الثابت ناجح والفحص الأصلي الجديد١٨ والمراجعة لم ينتهيا بعد.\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=WORK, check=True)
subprocess.run(['git', 'add', '--', NAME, TEST, 'docs/HANDOFF.md'], cwd=WORK, check=True)
subprocess.run(['git', 'commit', '-m', 'feat: derive write transport profile from original owned metadata'], cwd=WORK, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-gate-write-profile'], cwd=WORK, check=True)
assert git('ls-remote', 'origin', 'refs/heads/codex/p5-native-gate-write-profile').decode().split()[0] == head
assert set(git('diff', '--name-only', BASE, head).decode().splitlines()) == {NAME, TEST, 'docs/HANDOFF.md'}
(Q / 'SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'base': BASE, 'cases': cases, 'proof_sha256': hashlib.sha256((Q / 'SOURCE_INVERSE_AND_SELECTOR_PROOF.json').read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
(Q / 'SELECTORS.txt').write_text(TEST + '\n', encoding='utf-8')
caller = (ROOT / '.cache/p6-full-closure/p5-native-authority-status-20261107/run_once.py').read_text(encoding='utf-8')
changes = {
    "WORK=ROOT/'.claude/worktrees/p5-status-native-verification'": "WORK=ROOT/'.claude/worktrees/p5-native-gate-write-profile'",
    "FROZEN=Q/'frozen-d135'": "FROZEN=Q/'frozen-source'",
    "HEAD='d1358632b9283aeb5984873aaa608b0dd789bdc2'": "HEAD='" + head + "'",
    "LABEL='P5-NATIVE-AUTHORITY-STATUS-D135-B'": "LABEL='P5-NATIVE-WRITE-PROFILE-" + head[:9].upper() + "-B'",
    "'minimum_test_functions':15": "'minimum_test_functions':8",
    "report['outcomes']['passed']>=15": "report['outcomes']['passed']==18",
}
for old, value in changes.items():
    assert old in caller
    caller = caller.replace(old, value)
ast.parse(caller)
assert not (Q / 'run_once.py').exists()
(Q / 'run_once.py').write_text(caller, encoding='utf-8', newline='\n')
print(json.dumps({'source': head, 'new_cases_only': cases, 'caller_sha256': hashlib.sha256((Q / 'run_once.py').read_bytes()).hexdigest()}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(ROOT / '.cache/p6-full-closure/frozen_native.py'), 'freeze', str(WORK), str(Q / 'frozen-source')], cwd=ROOT, check=True)
subprocess.run([sys.executable, '-I', '-B', str(Q / 'run_once.py')], cwd=ROOT, check=True)
