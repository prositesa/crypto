from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-healthz-author-v1'
paths = ['src/trader_domain/health_wire.py', 'src/trader_dash/core.py', 'src/trader_dash/security.py', 'src/trader_dash/app.py']
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*args):
    p = subprocess.run(['git', *args], cwd=W, capture_output=True, check=True)
    return p.stdout.decode('utf-8').strip()
assert git('branch', '--show-current') == 'codex/p6-public-core-healthz'
assert git('diff', '--cached', '--name-only') == ''
head = git('rev-parse', 'HEAD')
assert head == '6068d2f97fd3e26368dbe3915db5445a28b806ae'
out = E / 'source4-review-snapshot-v1'
assert not out.exists()
static = E / 'static-app-core-security-002/RESULT.json'
s = json.loads(static.read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in s['checks'].values())
raw = {p: (W / p).read_bytes() for p in paths}
assert {p: sha(b) for p, b in raw.items()} == s['sources']
for p, b in raw.items():
    dest = out / p
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b)
data = {'status': 'PARTIAL_SOURCE4_STATIC_PASS_NOT_FINAL9_NOT_RUNTIME', 'before_head': head,
        'source_paths': s['sources'], 'static_path': str(static), 'static_sha256': sha(static.read_bytes()),
        'no_runtime': True, 'newtest_sublease': 'healthz-newtest-sublease-v1/fe9895eb',
        'fixed_old_healthwire_prefix': raw[paths[0]].startswith((E / 'before' / paths[0]).read_bytes()),
        'all_before_after_exact': raw == {p: (W / p).read_bytes() for p in paths}}
assert data['fixed_old_healthwire_prefix'] and data['all_before_after_exact']
(out / 'CHECKPOINT.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
lines = text.splitlines(keepends=True)
now = [i for i, line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ9 ' in line]
row = [i for i, line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(now) == len(row) == 1
stamp = datetime.datetime.now(datetime.UTC).isoformat()
lines[now[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHEALTHZ9 SOURCE4_WIP_STATIC_PASS_RUNTIME_UNRUN; '
 'SBox owns HealthW source9/GitHF/Draft198 under210960+d057+972; newtest ONLY sibling p6_disable_role_review underfe9895eb/main062d805c, not staged bySBox untilfrozenreturn. '
 'Producerhealth_wire appendix preserves WHOLEoldprefix; Corehealth/securitypublicwatchdog/appGET-HEADhealthz coherentWIP, fresh originalHealthRequest/reply, empty200iffRUNNING else503, originalHost/method/no-store/nativeowner/lifetime/firsterror. '
 'Snapshot source4-review-snapshot-v1/CHECKPOINT.json at public-healthz-author-v1; exact4 Ruff/format/strictMypy PASSb84d5aea, partialNOTfinal9C0. '
 'Initialstaticfailures preserved; no productimports/pytest/Docker/native/currentPG, newtest/runtimeUNRUN; finite3/architecture/newcontrols stillWIP. '
 'Oldread/disable schemas/business and safe-response helper held, MF321 unchanged/noMFedit; TESTONLYroleDATA notnativeUIDcredit. '
 'Originalsync57150LOCKHELD1 nooverride/mirrorcredit. NEXT finishotherclaimedsource/newtest/static/inverses/CP thenHOLD. '
 'Publicliveness notREADY; pairedhealthRootfacts/default/TLS/cohort/otherconsumers/wholegates/IR/merge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8.\n')
lines[row[0]] = ('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox source9 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'Coherent source4 WIP + exact4 static PASSb84d5aea; immutable snapshot source4-review-snapshot-v1. Remaining finite3/arch/newtest UNRUN; sibling owns onlynewtest fe9895eb. No native/runtime/full6 credit; originalclaims/amendments and oldschema/business held. NEXT complete9/static/proof/CP thenHOLD. |\n')
text = ''.join(lines)
old = 'بدأ مصدر فحص الصحة العام مع تعريف أصل نماذجه والـcodecs، وحُجز تصحيح توقع اختبار استعادة الدور من عمليتين إلى ثلاث فقط؛ الفحص العام لا يتطلب تسجيل دخول ولا يثبت جاهزية التداول، والتشغيل لم يبدأ.'
new = 'اكتمل مصدر أولي مترابط لفحص الصحة العام واجتاز فحص أربعة ملفات ثابتًا؛ ربط الأدوار والحراس المعمارية والاختبارات الجديدة باقية، والتشغيل لم يبدأ. الفحص العام لا يتطلب تسجيل دخول ولا يثبت جاهزية التداول.'
assert text.count(old) == 1
text = text.replace(old, new)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='')
git('add', '--', *paths, 'docs/HANDOFF.md')
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(paths + ['docs/HANDOFF.md'])
git('commit', '-m', 'wip(portal): retain original public Core health source chain')
git('push', 'origin', 'HEAD:refs/heads/codex/p6-public-core-healthz')
after = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-public-core-healthz').split()[0] == after
result = {'head': after, 'tree': git('rev-parse', 'HEAD^{tree}'), 'tracked_count': len(git('ls-tree', '-r', '--name-only', 'HEAD').splitlines()),
          'snapshot': str(out / 'CHECKPOINT.json'), 'snapshot_sha256': sha((out / 'CHECKPOINT.json').read_bytes()),
          'source_paths': data['source_paths'], 'remaining_unstaged': git('status', '--porcelain'), 'push_verified': True}
(E / 'SOURCE4_WIP_PUBLISHED.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
