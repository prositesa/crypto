from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/replay-checkpoints-v1'
OLD = 'edff98b076390fd0ae9d171d79e640711d96d564'
NEW = '2b470b1a7269ea57a0707363390a47d8f4738a00'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, env=env, check=True, capture_output=True).stdout

def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

def put(p, data):
    with io(p).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

assert git(W, 'rev-parse', 'HEAD').decode().strip() == NEW
assert not git(W, 'status', '--porcelain')
raw = io(B / 'DIAG-REPLAY-CHECKPOINTS-2B47-A/ROOT_ACTUAL_RESULT.json').read_bytes()
result = json.loads(raw)
assert result['head'] == NEW and result['exit'] == 0
assert result['outcomes'] == {'passed': 3}
assert result['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
prior_raw = io(B / 'DIAG-REPLAY-CHECKPOINTS-EDFF-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert sha(prior_raw) == '0ece6f4aac24f2c78b007cc45696c6d33eebcf8bb6f55fc9fb2401aed06d7f86'
prior = json.loads(prior_raw)
assert prior['head'] == OLD and prior['outcomes']['passed'] == 1
product = 'src/trader/store/repos/paper.py'
old_product = git(W, 'show', f'{OLD}:{product}')
new_product = git(W, 'show', f'{NEW}:{product}')
assert old_product == new_product
test = 'tests/unit/store/test_paper_primary_effect_index.py'
name = 'test_unbound_replay_budget_stops_before_the_next_original_event'
def function(head):
    module = ast.parse(git(W, 'show', f'{head}:{test}').decode('utf-8'))
    found = [n for n in module.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1
    return ast.dump(found[0], include_attributes=False)
before, after = function(OLD), function(NEW)
assert before == after
stamp = datetime.now(timezone.utc).isoformat()
put(B / 'ROOT_REPLAY_CONTROL_REUSE.json', {
    'utc': stamp, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
    'first_control': {'head': OLD, 'actual_result_sha256': sha(prior_raw), 'test': name, 'passed': 1},
    'repaired_three': {'head': NEW, 'actual_result_sha256': sha(raw), 'passed': 3},
    'product_byte_identical': True, 'product_sha256': sha(new_product),
    'first_control_ast_identical': True, 'ast_sha256': sha(after.encode('utf-8')),
    'not_claimed': ['Four tests run on the same head', 'Native ARM qualification', 'R6 S4 or phase acceptance'],
})
put(B / 'DIAG-REPLAY-CHECKPOINTS-2B47-A/ROOT_CONTAINER_ABSENCE.json', {
    'utc_recorded': stamp, 'observation': 'Actual exec chunk a89d53, exit0, empty stdout',
    'argv': ['docker', 'ps', '-a', '--filter', 'label=trader.linux-gate.label=DIAG-REPLAY-CHECKPOINTS-2B47-A', '--format', '{{.ID}} {{.Status}}'],
    'scope': 'Exact-label absence only; no removal performed',
})
note = f'ANSWER {stamp} TO ROOT: PRIMARY2b470b1 replay rebuild controls TERMINAL Linux A3PASS/CLEAN, actual result{sha(raw)}. Original edff unbound-event1PASS reused with exact product bytes5909ca76 and identical test AST; explicit ROOT_REPLAY_CONTROL_REUSE.json records different source heads. Original edff3 fixture failures preserved, strict fixture-only repair; no deadline/validator relaxation. Exact-label Docker absence observed. Draft PR181 remains OPEN/not ready. Remaining S4 selectors/census/cost/ARM, R6 producers/default, integrated review/whole gates/merge/deploy/full5/6 OPEN.'
old_phrases = ('Strict DATA fixture repair2b470b1 current original defaultPG', 'Actual replay checkpoint diagnostic on edff', 'PRIMARYedff current original defaultPG', 'PRIMARY RAM replay checkpoint source edff', 'SoleRoot claims R6 S4 original replay CPU checkpoints')
for root in (W, R):
    h = root / 'docs/HANDOFF.md'
    original = h.read_bytes()
    text = original.decode('utf-8').replace('\r\n', '\n')
    lines = [line for line in text.splitlines() if not (line.startswith('ANSWER ') and any(p in line for p in old_phrases)) and not line.startswith('SOURCE current: four original RAM replay checkpoints')]
    text = '\n'.join(lines) + '\n'
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
    replacements = {
        '| P5 native PAPER PRIMARY effect receiver/completion |': '| P5 native PAPER PRIMARY effect receiver/completion | SoleRoot01a187fc / win-naji; Draft PR181 | 2b470b1 PG207 GREEN; rebuilt RAM controls3PASS/CLEAN plus exact-proved edff1PASS reuse. 04ac history1 and0ea native21/H5 retained. | Remaining S4 selectors/census/cost/ARM; R6 reception/V2/source/lifecycle/default and integrated acceptance OPEN. |',
        '| Phase 5 full closure |': '| Phase 5 full closure | SoleRoot01a187fc / win-naji | OPEN. PRIMARY RAM controls3PASS plus exact-proved prior1; history1/native21/H5 and earlier5/39/20 retained. Original failures preserved. | R6 producers/default/additions, native HTTP recovery/cleanup, full gates/review/verified merges/deployment/acceptance remain. |',
    }
    for prefix, replacement in replacements.items():
        matches = [line for line in text.splitlines() if line.startswith(prefix)]
        assert len(matches) <= 1
        if matches:
            text = text.replace(matches[0], replacement, 1)
    if root == R:
        old = '- نجح ضابط الاستعادة المعدّل على Linux بساعة حقيقية: يرفض القراءة المنتهية ثم يعيد بناء الحالة كاملة. وانتهت قراءة هوية حاوية الاختبار على الراوتر بنجاح بعد انتظار قفل المزامنة؛ لم يبدأ تثبيت مكتبات أو تشغيل الخزنة. الباقي ربط التشغيل والفحوص والقبول الكامل.'
        assert text.count(old) == 1
        text = text.replace(old, '- نجحت ضوابط مهلة الاستعادة الثلاثة على Linux بعد إصلاح بيانات الاختبار، مع إعادة استخدام الضابط الأول الناجح لأن كوده لم يتغير. النتائج محفوظة في مسودة١٨١؛ ربط التشغيل والراوتر والفحوص والقبول الكامل باقي. قراءة هوية الحاوية نجحت، وتأكيد image-id الحالي مطلوب قبل صيانة المكتبة.')
    assert not git(root, 'diff', '--cached', '--name-only')
    assert h.read_bytes() == original
    h.write_bytes(text.encode('utf-8'))
    git(root, 'diff', '--check', '--', 'docs/HANDOFF.md')
    git(root, 'add', '--', 'docs/HANDOFF.md')
    git(root, 'commit', '-m', 'Record replay budget controls and exact prior-pass reuse')
    head = git(root, 'rev-parse', 'HEAD').decode().strip()
    branch = git(root, 'branch', '--show-current').decode().strip()
    git(root, 'push', 'origin', branch)
    assert git(root, 'ls-remote', 'origin', 'refs/heads/' + branch).decode().split()[0] == head
    print(branch, head, flush=True)
print('actual_result_sha256', sha(raw), flush=True)
