from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/async-primitives-producer-v1'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()
old = json.loads((Q / 'DEFAULT_PREGATE_IDENTITY_UNQUALIFIED.json').read_text(encoding='utf-8'))
review = json.loads((Q / 'INDEPENDENT_SYSTEM_ASYNC_REVIEW_E11.json').read_text(encoding='utf-8'))
head = git('rev-parse', 'HEAD')
assert head == old['after']['head'] == 'ad51c67390fad387d4077fd3e8e5b91029a3ffbd'
assert not git('status', '--porcelain')
assert old['grade'] == 'WHOLE_PREGATE_IDENTITY_UNQUALIFIED'
assert git('diff', '--name-only', old['before']['head'], head).splitlines() == ['docs/HANDOFF.md']
assert review['status'] == 'CLOSED0_SOURCE_ONLY' and not review['findings']
assert sha(Q / 'INDEPENDENT_SYSTEM_ASYNC_REVIEW_E11.json') == 'e1f5ec25a9051ddd4400656f2e213ed535c911186a506226a38ecbc318d0b2ae'
assert sha(Q / 'DEFAULT_PREGATE.log') == old['log_sha256']
assert 'PREGATE GREEN (static)' in (Q / 'DEFAULT_PREGATE.log').read_text(encoding='utf-8')
assert sha(R / '_wf/claude-85437152/pregate.py') == old['before']['tool_sha256'] == old['after']['tool_sha256']
for name, digest in review['current_effective_inputs'].items():
    assert sha(R / name) == digest, name
proof = json.loads((Q / 'SOURCE_PROOF.json').read_text(encoding='utf-8'))
for name, pins in proof['product_and_test_files'].items():
    assert sha(W / name) == pins['after_sha256'], name
test = 'tests/unit/service/test_system_startup_recovery.py'
tree = ast.parse((W / test).read_text(encoding='utf-8'))
for selector in (Q / 'LITERAL_NATIVE_SELECTORS.txt').read_text(encoding='utf-8').splitlines():
    file, name = selector.split('::')
    assert file == test
    assert sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name.split('[')[0] for n in tree.body) == 1
for p in [W / test, *(W / 'tests/hardening').rglob('test_*.py')]:
    for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' and n.args:
            names = ast.literal_eval(n.args[0])
            assert 'request' not in ([s.strip() for s in names.split(',')] if isinstance(names, str) else names)
qualification = {
    'grade': 'NARROW_DOC_ONLY_CARRIER_REUSE_OF_UNCHANGED_STATIC_CODE_CHECKS',
    'source': head,
    'original_receipt': 'WHOLE_PREGATE_IDENTITY_UNQUALIFIED retained unchanged',
    'proof': 'Only HANDOFF reviewer claim changed; every code/test/config/data/AGENTS input and original pregate tool identical; current effective plans independently exact.',
    'static_scope': '159 affected paths; static preparation reused, not native acceptance',
    'review': review['status'],
    'selectors': [test, 'tests/hardening'],
    'native_status': 'RUNNING; fail fast -x, original causal first; no gate/phase/default startup approval',
}
(Q / 'ROOT_DOC_CARRIER_NATIVE_QUALIFICATION.json').write_text(json.dumps(qualification, indent=2) + '\n', encoding='utf-8')
label = 'SYSTEM-ASYNC-ad51'
result = subprocess.run([sys.executable, '-I', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), label, 'pytest', '--leg', 'A', '--label', label, '--', '-x', test, 'tests/hardening'], cwd=R)
raise SystemExit(result.returncode)
