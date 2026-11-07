from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-durable-metadata-frame'
B = 'codex/p5-durable-metadata-frame'
BASE = 'fee53cbdf081717658fb4c3144a3c13b594e0a12'
P = 'src/trader/risk/durable_repository.py'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/durable-metadata-frame-v1'
plan_hash = hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest()
assert plan_hash == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
raw = subprocess.check_output(['git', 'show', BASE + ':' + P], cwd=R)
assert hashlib.sha256(raw).hexdigest() == '953a1d4fdc61bd99b4c62ff1b3222704a8ab2a57f5b55f87ce28203f5ffbd619'
assert not W.exists()
assert subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/' + B], cwd=R).returncode == 1
subprocess.run(['git', 'worktree', 'add', '-b', B, str(W), BASE], cwd=R, check=True)
claim = ('CLAIM BEFORE SOURCE: Root01a187fc / win-naji, explicit P6 handover fee53cbdf081717658fb4c3144a3c13b594e0a12, durable_repository.py sha953a1d4fdc61bd99b4c62ff1b3222704a8ab2a57f5b55f87ce28203f5ffbd619. Own ONLY src/trader/risk/durable_repository.py and NEW whole tests/unit/risk/test_durable_metadata_frame.py; no existing test/Store/Source lease assumed. P6 retains recon_runtime/risk_publication reception, postCOMMIT physical lease and account publication; E11 OMS separate. Effective P5 plan a370c679 E4/E13/E17, AM5 SQL-only Core separation unchanged. Fix actual _capture_root/read/financial_digest blocking on _publication while an original FULL writer is held: coherent last-finalized immutable metadata frame under one short noIO lock, while original write lock/CAS/actual Store/head/native custody/financial math stay authoritative. Root/digest publish together only after true successful physical finalization; detached reads never grant stale commit authority. Reuse existing PR87 try_read_states/nonblocking diagnostic lessons and saved evidence, do not overwrite its later producer path or replay its passes. No moved original product algorithm, copied ledger, unlocked mutable root, fake readiness or hidden pending proof. Add real-clock/production-size/held actual Writer controls and refusal/current-frame checks; native checks QUEUED until Claude TRAIN6E explicit terminal/release, no extra Docker jobs now. Current source/review/native/full gates/MAIN/phase acceptance OPEN; next inspect ALL native root/digest writes and original controller paths before implementation.')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
i = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
lines.insert(i + 2, '- **ROOT durable metadata-frame CURRENT:** ' + claim)
i = next(i for i, x in enumerate(lines) if x.startswith('| E13/E17 native reconciliation runtime |'))
lines.insert(i + 1, '| Native durable metadata frame and read liveness | Root01a187fc / win-naji; P6 consumer | ' + claim + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('## Summary for the user') or x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- حُجز إصلاح قراءة الجذر المالي دون انتظار كاتب قاعدة البيانات لدى Root؛ اختبارات جديدة مؤجلة حتى تنتهي دفعة كلاودي، وشروط الحفظ الفعلي والصلاحية تبقى كما هي.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [
    ['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'],
    ['git', 'commit', '-m', 'docs: claim durable financial metadata read liveness'],
    ['git', 'push', '-u', 'origin', B],
]:
    subprocess.run(args, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
Q.mkdir(exist_ok=False)
(Q / 'CLAIM.json').write_text(json.dumps({'claim_head': head, 'base': BASE, 'branch': B, 'worktree': str(W), 'plan_sha256': plan_hash, 'source_sha256': hashlib.sha256(raw).hexdigest(), 'claim': claim}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'claim_head': head, 'worktree': str(W), 'branch': B}))
