from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
E = R / '.cache/claude-85437152/p5-primary-receiver/r6-complete-enumerator-budget-v1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/engine-budget-v1'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def put(p, value):
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    with io(p).open('xb') as f:
        f.write(raw)
    assert io(p).read_bytes() == raw
    return sha(raw)
names = ['src/trader/store/repos/paper_risk.py', 'tests/unit/service/test_native_paper_primary_effect_receiver.py']
current = (W / names[0]).read_text(encoding='utf-8')
before = (E / (names[0].replace('/', '__') + '.BEFORE')).read_text(encoding='utf-8')
inverse = current.replace('    def primary_effects_pending(  # noqa: C901, PLR0912 -- Keep original complete verification and its five bounded loops in the same reader.\n', '    def primary_effects_pending(\n', 1)
old = '        listed = {debt.publication_id: debt for debt in debts}\n        for publication_id, (_row, done) in completed.items():\n'
new = '        listed: dict[str, PaperPrimaryEffectDebt] = {}\n        for listed_debt in debts:\n            writer.check_read_budget()\n            listed[listed_debt.publication_id] = listed_debt\n        for publication_id, (_row, done) in completed.items():\n            writer.check_read_budget()\n'
assert inverse.count(new) == 1
inverse = inverse.replace(new, old, 1)
new_return = '        pending: list[PaperPrimaryEffectDebt] = []\n        for pending_debt in debts:\n            writer.check_read_budget()\n            if pending_debt.publication_id not in completed:\n                pending.append(pending_debt)\n        return tuple(pending)\n'
assert inverse.count(new_return) == 1
inverse = inverse.replace(new_return, '        return tuple(debt for debt in debts if debt.publication_id not in completed)\n', 1)
start = inverse.index('    def primary_effects_pending(')
end = inverse.index('    def complete_primary_effect_pending(', start)
segment = inverse[start:end]
assert segment.count('        for row in rows:\n            writer.check_read_budget()\n') == 2
inverse = inverse[:start] + segment.replace('        for row in rows:\n            writer.check_read_budget()\n', '        for row in rows:\n') + inverse[end:]
assert inverse == before

old_test = ast.parse((E / (names[1].replace('/', '__') + '.BEFORE')).read_text(encoding='utf-8'))
new_test = ast.parse((W / names[1]).read_text(encoding='utf-8'))
class RemoveAddedCalls(ast.NodeTransformer):
    count = 0
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == '_assert_enumerator_budget_cut':
            self.count += 1
            return None
        return self.generic_visit(node)
transform = RemoveAddedCalls()
stripped = transform.visit(new_test)
assert transform.count == 5
kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
old_defs = {n.name: ast.dump(n, include_attributes=False) for n in old_test.body if isinstance(n, kinds)}
new_defs = {n.name: ast.dump(n, include_attributes=False) for n in stripped.body if isinstance(n, kinds)}
assert all(new_defs.get(k) == v for k, v in old_defs.items())
engine_raw = io(B / 'DIAG-ENGINE-5CA2-A/ROOT_ACTUAL_RESULT.json').read_bytes()
engine = json.loads(engine_raw)
assert sha(engine_raw) == '89130f51e53f293f2c37943d35d44353d4bbe764dc7b8a8f002341d2802c092b'
assert engine['exit'] == 0 and engine['outcomes'] == {'passed': 1} and engine['included_RAW_and_all_metadata_before_after_exact']
stamp = datetime.now(timezone.utc).isoformat()
put(E / 'STATIC_RESULT.json', {'utc': stamp, 'product_exact_inverse': True, 'original_test_AST_inverse': True, 'initial_static_failures': [{'chunk': '80e72d', 'exit': 1, 'causes': ['Three extra explicit loops exceeded original complexity/branch limit; method-local justified exemption only', 'Composite test assert split']}, {'chunk': 'ff1f94', 'exit': 1, 'cause': 'Expanded comprehension reused nullable lookup local; dedicated listed_debt/pending_debt names fixed it'}], 'checks': [{'tool': 'ruff check', 'chunk': 'efb34e', 'exit': 0}, {'tool': 'mypy two files', 'chunk': '1d05cb', 'exit': 0}, {'tool': 'ruff format --check', 'chunk': 'd93373', 'exit': 0}], 'files': {n: sha((W / n).read_bytes()) for n in names}, 'status': 'STATIC_PASS_CURRENT_PG_AND_CHANGED_CONTROL_UNRUN'})
put(B / 'EXACT_LABEL_ABSENCE.json', {'utc': stamp, 'source': 'scripts/linux_gate.py LABEL_KEY and _labels actually read, chunk473bb7', 'filter': 'label=trader.linux-gate.label=DIAG-ENGINE-5CA2-A', 'actual_exec_chunk': 'd2b3f6', 'exit': 0, 'stdout': '', 'status': 'NO_MATCHING_CONTAINER', 'discarded_wrong_key_query': '112c94 used trader.gate.label, carries NO absence credit'})
put(B / 'PREPARATION_FAILURE.json', {'original_exec_chunk': 'fcf24b', 'status': 'LOCAL_PREPARATION_ASSERTION_NO_RUNTIME', 'cause': 'Canonical task row absent on older task branch', 'remedy': 'Measured existing branch work-board anchor; inserted one current task row, preserved exact partial preparation bytes', 'resumed_commits': ['b41eaa684645d7ea90bd43304d449ab847323459', '662287b191cbd935b7a5a87405084888ba890eff']})
rule = '2026-11-13 comprehension expansion: A comprehension loop variable has its own scope; an explicit loop variable does not. Use a new name when the surrounding function later assigns an optional lookup to the old name. Keep the original predicates and order and prove the inverse, then type-check before a runtime release. Docker cleanup evidence must derive the label key from the original runner source; an empty query with a guessed key proves nothing.'
for name in ('AGENTS.md', 'docs/spec/mistakes-ledger.md'):
    p = W / name
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    assert rule not in text and p.read_bytes() == raw
    p.write_bytes((text + '\n\n' + rule + '\n').encode('utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout
note = f'ANSWER {stamp} TO ROOT: PRIMARY5ca2 empty-engine genuine GR1 diagnostic TERMINAL Linux A1PASS/CLEAN, actual89130f51e53f293f2c37943d35d44353d4bbe764dc7b8a8f002341d2802c092b,13.2s; originalPG0/207 and exact-label physical absence confirmed. Original checkpoints cut/retry with unchanged audit/publication. COMPLETE enumerator now adds five budget loops and five causal direct-caller controls in existing scenario; exact product/test inverse and Ruff/format/Mypy2 PASS after retained static-only issues. Synthetic completion DATA remains unqualified. Current originalPG/runtime next. Source2394/native20/ancestry4/replay3+1/native21/H5 retained; R6/default/whole5/6 still OPEN.'
def handoff(root):
    p = root / 'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    text = '\n'.join(line for line in text.splitlines() if not (line.startswith('ANSWER ') and 'PRIMARY5ca2 current original PG GREEN0/207' in line)) + '\n'
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    prefix = '| P5 native PAPER PRIMARY effect receiver/completion |'
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1
    text = text.replace(rows[0], prefix + ' SoleRoot01a187fc / win-naji; Draft PR181 | Empty-engine genuine1 PASS/CLEAN; COMPLETE enumerator five checkpoints/control source STATIC PASS, currentPG/runtime next. Remaining S4/R6/whole5/6 OPEN. |', 1)
    summary = '## ملخص للمستخدم (Arabic summary for the user)\n'
    assert text.count(summary) == 1
    at = text.index('\n- ', text.index(summary))
    end = text.index('\n', at + 1)
    text = text[:at] + '\n- نجح فحص بدء التشغيل بعد إصلاح مهلة قراءة الحساب الفارغ. واكتملت على المصدر خمس نقاط فحص للمهلة داخل قراءة سجل الأوامر؛ فحوص الكود ناجحة وتشغيل الضوابط التالية باقٍ. ٥ و٦ ما زالتا مفتوحتين.' + text[end:]
    assert p.read_bytes() == raw
    p.write_bytes(text.encode('utf-8'))
handoff(W)
paths = names + ['AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md']
assert not git(W, 'diff', '--cached', '--name-only')
git(W, 'diff', '--check', '--', *paths)
git(W, 'add', '--', *paths)
git(W, 'commit', '-m', 'Bound complete PRIMARY debt enumeration and preserve exact retry')
head = git(W, 'rev-parse', 'HEAD').decode().strip()
tree = git(W, 'rev-parse', 'HEAD^{tree}').decode().strip()
branch = git(W, 'branch', '--show-current').decode().strip()
git(W, 'push', 'origin', branch)
assert git(W, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
put(E / 'SOURCE_COMMIT.json', {'utc': stamp, 'head': head, 'tree': tree, 'branch': branch, 'status': 'STATIC_PASS_CURRENT_PG_AND_CHANGED_CONTROL_UNRUN'})
handoff(R)
assert not git(R, 'diff', '--cached', '--name-only')
git(R, 'diff', '--check', '--', 'docs/HANDOFF.md')
git(R, 'add', '--', 'docs/HANDOFF.md')
git(R, 'commit', '-m', 'Record actual engine control and current original enumeration work')
main = git(R, 'rev-parse', 'HEAD').decode().strip()
git(R, 'push', 'origin', 'main')
assert git(R, 'ls-remote', 'origin', 'refs/heads/main').decode().split()[0] == main
print(json.dumps({'head': head, 'tree': tree, 'main': main}), flush=True)
