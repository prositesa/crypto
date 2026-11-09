import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
lease_path = Q / 'ROOT_STORE_HEALTH_SOURCE_LEASE.json'
lease_sha = hashlib.sha256(lease_path.read_bytes()).hexdigest()
assert lease_sha == '314e925f6cc2677be434cff83ab8f47bd9915ec3a00c5b3c9d138c2f15e6a53c'
lease = json.loads(lease_path.read_text(encoding='utf-8'))
base = lease['base']
assert not W.exists()
subprocess.run(['git', 'cat-file', '-e', base + '^{commit}'], cwd=R, check=True)
subprocess.run(['git', 'worktree', 'add', '-b', 'codex/p5-store-health', str(W), base], cwd=R, check=True)
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
claim = {
    'grade': 'CLAIM_BEFORE_SOURCE',
    'owner': '/root/e11_takeover / Codex01a187fc / win-naji',
    'lease_sha256': lease_sha,
    'base': base,
    'worktree': str(W), 'branch': 'codex/p5-store-health',
    'source_before': {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in lease['source_nodes']},
    'plans': {name: hashlib.sha256((R / name).read_bytes()).hexdigest() for name in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')},
    'constraints': lease['precise_constraints'],
    'native': 'ALL_NEW_UNRUN_ROOT_DISPATCH_ONLY',
    'READ_dcd': 'FROZEN_RUNNING_NATIVE7_IN_OTHER_TREE_NO_EDITS',
    'preparation': 'Unquoted PowerShell ^{commit} read-only git cat-file failed before any mutation; corrected fixed subprocess argv here, no source/path missing inference',
}
claim_path = Q / 'SOURCE_CLAIM_BEFORE_EDITS_E11.json'
claim_path.write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(claim_path.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
now = (
    'E11 / e11_takeover / win-naji CURRENT STORE_HEALTH CLAIM_BEFORE_CODE. '
    f'Root source lease {lease_sha} / ignored claim {sha}, base {base}. '
    'Temporary codex/p5-store-health has exact seven-file named nodes plus NEW2whole native tests. '
    'Actual S1 quick_check before migration, fixed audit INSERT/physical COMMIT outcome metadata, truthful partial OperatingFacts from same Store/Clock/Core owner; no pending/rollback/prefix/caller health grant. '
    'Known integrity/chain failure recovers only actual close/reopen+quick_check+verify+existing committed startup grade; no new probe loop. '
    'Original SQL/hash/math/schema/waits/authorizer/Row invariants retained, Core loop metadata only, AI HO9 and malformed remain unknown. '
    'READ dcd/source and Root Operating0d6 untouched/frozen; UID JOURNAL separate-node branch/ClaudeSI9 disjoint. '
    'Claim commit/push/normal sync BEFORE source, then exact inverses/statics/currentPG/ONEreview/Rootnative. Native all new UNRUN; no default/ENTRY/phase acceptance.'
)
assert 'CURRENT STORE_HEALTH ' not in text
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + now + '\n', 1)
heading = '## Work board'
pos = text.index(heading)
next_heading = text.find('\n## ', pos + len(heading))
end = len(text) if next_heading == -1 else next_heading
segment = text[pos:end]
row = (
    '| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | '
    f'CLAIM_BEFORE_CODE {sha[:8]}; lease314e925f/base0d6 exact7files+NEW2wholetests. '
    'Actual S1/integrity/audit committed-write/reopen recovery + metadata-only genuine Store consumer. '
    'No new source yet, native allUNRUN; currentPG/ONEreview/Rootnative next, AAL/malformed/default/full5/6 OPEN. |'
)
assert '| P5 native Store integrity and audit operating facts |' not in segment
lines = segment.splitlines()
insert = next(i + 1 for i, line in enumerate(lines) if line.startswith('|') and '---' in line)
lines.insert(insert, row)
text = text[:pos] + '\n'.join(lines) + '\n' + text[end:]
summary = '- E11 يستلم مصدر صحة التخزين: فحص SQLite عند البدء ونتيجة كتابة التدقيق بعد الحفظ الفعلي، دون افتراض نجاح افتراضي. إصلاح قراءة البيانات السابق ثابت للفحص المنسّق؛ المنتج الجديد والقبول الفعلي لم يكتملَا بعد.\n'
text = text.replace('## ملخص للمستخدم (Arabic summary for the user)\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Claim native Store integrity and audit health producer'], cwd=W, check=True)
subprocess.run(['git', 'push', '-u', 'origin', 'codex/p5-store-health'], cwd=W, check=True)
print(json.dumps({'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip(), 'claim': str(claim_path), 'claim_sha256': sha}))
