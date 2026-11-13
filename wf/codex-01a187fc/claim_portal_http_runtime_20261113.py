"""Claim the existing L12/B11 browser consumer in an isolated dependent branch."""
from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-http-runtime-next-v1/QUALIFICATION.json'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(Q.read_bytes()) == 'df1898ee102e7a0c4f6c05144ac4d5929f56ff813062f66273102acfdc417365'
q = json.loads(Q.read_text(encoding='utf-8'))
P = R / '.claude/worktrees/p6-portal-core-ipc'
W = R / '.claude/worktrees/p6-portal-http-runtime'
branch = 'codex/p6-portal-http-runtime'
base = '727b845ca9630b8711df5326fd2049276760b7b8'
row = '| P6 actual browser HTTP pairing and private read |'
assert not W.exists()
assert row not in (R / 'docs/HANDOFF.md').read_text(encoding='utf-8')
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=P).decode().strip() == base
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=P).strip()
assert subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/' + branch], cwd=R).returncode == 1
for name, pin in q['sourcepins_before']['sourcepins'].items():
    assert sha((P / name).read_bytes()) == pin, name
for name, pins in q['sourcepins_before']['effective6'].items():
    assert sha((R / name).read_bytes()) == pins['sha256'], name
names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', base], cwd=R).decode('utf-8').splitlines()
assert len(names) == 2539 and 'deploy/router/bootstrap.toml' not in names
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', branch, str(W), base], cwd=R, check=True)
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
E = B / 'portal-http-runtime-next-v1/implementation-claim-v1'
assert not E.exists()
E.mkdir()
paths = q['minimal_scope_recommendation']['future_author5']
assert len(paths) == len(set(paths)) == 5
before = {}
for name in paths:
    p = W / name
    before[name] = sha(p.read_bytes()) if p.exists() else None
    if p.exists():
        dest = E / 'BEFORE' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {
    'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; author5 /root/p6_transport_continuation',
    'branch': branch, 'worktree': str(W), 'base': base,
    'goal': q['goal'], 'effective_scope': q['reused_scope'],
    'qualification_sha256': sha(Q.read_bytes()), 'exact_author5': paths, 'before': before,
    'root_architecture2': q['minimal_scope_recommendation']['root_architecture2_serialized'],
    'contract': {k: q[k] for k in ('paired_read_contract', 'http_contract', 'factory_lifetime_contract', 'subject_first_controls', 'blocking_enablement_dependencies')},
    'fixed_source_inputs': q['sourcepins_before'],
    'ownership': 'Author5 only in this isolated dependent branch; parentRoot exclusive Git/index/HF. Root architecture2 reserved, source HOLD until explicit later claim. Original Portal9 and CurrentSTATUS33 have separate source/test leases. No concurrent edits.',
    'acceptance': 'No source/gate/native/merge/default/HTTPS/SSE/release/fullPhase6 completion implied. Actual Linux healthy-first, affected and native cohort and final gates remain. No P17 migration/new framework/packages/Root permission or real accounts before P7/P8 acceptance.',
    'sync': 'Original sync/status LOCK_HELD; do not break. Tracked branch ordinary push; ignored evidence/shared-memory mirror UNCONFIRMED.',
}
(E / 'CLAIM.json').write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
t = raw.decode('utf-8')
assert row not in t
marker = '## Now (current entries only)\n'
assert t.count(marker) == 1
now = f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME CLAIM BEFORE SOURCE, RootCodex01a1d35d-6f16/win-naji/{branch}/base727b845. Existing Phase6 L12/B11 +AM6/FN2/currentanswers2b73; qualificationdf1898ee and implementation-claim-v1/CLAIM.json. Exactly author5 security.py additive paired_read, NEWapp.py, truthful__init__.py, NEWtest_http_reads.py/test_app.py. ONE actual protected GET/api/v1/brains/provider plus existing initial_pair POST/api/v1/devices/pair needed to deliver original cookie; same original custody/Security/Pair/Core, read-only no seen/refresh/CSRF fabrication, current device through actual ASGI send. Original write/bootstrap/rotation/revocation/kernel/old91 bytefixed; original Core9 and projection/CurrentSTATUS product pins fixed. Mandatory core_path DATA; no guessed listener/default/auth, native1002/1003 cohort remains genuine separate acceptance. Native launch/TLS8443/default/IMAGE/static/SSE/generalwrites/VERSION/finalgates/merge/deploy/full6 OPEN; no P17 rewrite/newframework/package/provider sign-in/paid/LIVE/RouterOS act. ParentRoot GitHF/index exclusive, author5 only after release; Root architecture2 reserved HOLD. Dependencies inherited ordinary from PR194, whose source9 C0/actualhealthy1 are bounded reused facts, not this task acceptance. Current3 failed fixture repair and PortalNEW74 use separate frozen sources, no edits to their trees. Source/docs ordinary pushed; originalsyncLOCK_HELD/cachememorymirrorUNCONFIRMED.'
t = t.replace(marker, marker + '\n' + now + '\n', 1)
lines = t.splitlines()
index = next(i for i, s in enumerate(lines) if s.startswith('| P6 private portal Core IPC consumer |'))
lines.insert(index + 1, row + f' RootCodex01a1d35d-6f16 / p6_transport_continuation author5 +Root / win-naji; {branch} | CLAIMED BEFORE SOURCE; qualifieddf1898ee/effective6/current2b73. Author5 only, Root architecture2 HOLD; no gate/native/HTTPS/default/fullPhase6 acceptance. NEXT actual original ASGI paired-read and existing bootstrap, healthy-first controls/static/source checkpoint. |')
index = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines.insert(index + 2, '- حُجز ربط القراءة المحمية والاقتران الموجود بطلبات المتصفح الفعلية في فرع مستقل، بخمسة ملفات محددة. تصحيح الحالات الثلاث وفحص ضوابط الاتصال مستمران على نسختيهما المنفصلتين؛ HTTPS والتحديثات المباشرة والتشغيل الافتراضي والقبول الكامل باقية.')
assert hf.read_bytes() == raw
hf.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim browser pairing and private HTTP read runtime'], cwd=W, check=True)
subprocess.run(['git', 'push', '-u', 'origin', branch], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
remote = subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/' + branch], cwd=R).decode().split()[0]
assert head == remote
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'remote_verified': True, 'source5_release_now': True, 'source_edited': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_HTTP_RUNTIME_CLAIM_PUSHED', head)
