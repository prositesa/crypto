import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health-original-control'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1/original-s1-native-control-v1'
Q.mkdir(parents=True, exist_ok=True)
BASE = '0d6b66a5c39aee231b3f3df851f42fee72a95a8c'
assert not W.exists()
subprocess.run(['git', 'cat-file', '-e', BASE + '^{commit}'], cwd=R, check=True)
subprocess.run(['git', 'worktree', 'add', '-b', 'codex/p5-store-health-original-control', str(W), BASE], cwd=R, check=True)
claim = {
    'grade': 'CLAIM_TESTONLY_ORIGINAL_DEFECT_WITNESS_BEFORE_CODE_NOT_HEALTH_ACCEPTANCE',
    'owner': '/root/e11_takeover / Codex01a187fc / win-naji',
    'release': 'Root explicit collaboration assignment: standalone old0d6 S1 native original acceptance witness, source-free controls before corrected health scope',
    'base': BASE, 'worktree': str(W), 'branch': 'codex/p5-store-health-original-control',
    'only_test': 'tests/unit/store/test_store_s1_original_witness.py',
    'source': 'ALL original product/oldtest bytes remain exact0d6; no health imports/newhelpers/API',
    'fixture': 'Same existing event_cursor.last_seq=-1 with real valid audit FK and unchanged original schema/audit; actual WriterThread reopen should still accept and quick_check exposeCHECKfailure. No new table or migration/authorizer waiver.',
    'limits': 'Deliberate original-defect witness only. PASS does not mean healthy Store or phase acceptance. Root alone official native, then separate corrected health22; no old20 replay; test branch NEVERMERGE.',
    'plans': {name: hashlib.sha256((R / name).read_bytes()).hexdigest() for name in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')},
}
path = Q / 'SOURCE_CLAIM_BEFORE_EDITS_E11.json'
path.write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(path.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
now = ('E11 / e11_takeover / win-naji CURRENT ORIGINAL_S1_WITNESS CLAIM_BEFORE_TEST. '
       f'Claim {sha} / exact original0d6b66a5c39aee231b3f3df851f42fee72a95a8c. '
       'Root explicitly released NEW whole test_store_s1_original_witness.py only on temporary codex/p5-store-health-original-control; product and all oldtests exact. '
       'Actual unchanged-schema/FK/audit event_cursor CHECK violation must be accepted by original WriterThread reopen and then observed by actual quick_check; PASS is an original-defect witness only, NOT health acceptance. '
       'No new health API/import/fixture authority, no migration/authorizer bypass/newtable or product change. Root only native; claim+commit/sync first, source AST/statics/currentPG then original1 before correctedhealth22. '
       'Current health922 and READ supplier trees remain frozen/unmodified. NEVERMERGE this deliberate witness; no old20/44 replay or fullphase claim.')
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + now + '\n', 1)
pos = text.index('## Work board')
end = text.find('\n## ', pos + 4)
if end == -1: end = len(text)
lines = text[pos:end].splitlines()
insert = next(i + 1 for i, line in enumerate(lines) if line.startswith('|') and '---' in line)
lines.insert(insert, '| P5 Store S1 original native causal witness | E11 test-only / Root native / win-naji | CLAIM_BEFORE_TEST ' + sha[:8] + '; original0d6 product exact, NEW1 standalone original-api case UNRUN. Passing means only original defect reproduced; no health/phase acceptance. Separate correctedhealth922 remains frozen. |')
text = text[:pos] + '\n'.join(lines) + '\n' + text[end:]
summary = '- E11 يجهّز شاهدًا فعليًا على المصدر الأصلي قبل إصلاح فحص SQLite، في فرع فحص منفصل دون تغيير المنتج؛ نجاح هذا الشاهد يثبت العيب القديم ولا يعني صحة التخزين. مصدر الإصلاح الحالي ثابت للمراجعة والفحص التالي.\n'
text = text.replace('## ملخص للمستخدم (Arabic summary for the user)\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Claim original S1 native defect witness only'], cwd=W, check=True)
subprocess.run(['git', 'push', '-u', 'origin', 'codex/p5-store-health-original-control'], cwd=W, check=True)
print(json.dumps({'claim_sha256': sha, 'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()}))
