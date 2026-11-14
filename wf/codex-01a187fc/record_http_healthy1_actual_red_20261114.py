from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
A = B / 'healthy1-actual-v1/DIAG-P6-HTTP-HEALTHY1-A/ROOT_ACTUAL_RESULT.json'
E = B / 'healthy1-red-record-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
actual_raw = A.read_bytes()
assert sha(actual_raw) == '865ace168521a43cdaf2a714caf757a6cbe1c6fd5bc8e424f5d933817f31e66a'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == '8a2ca1ee6e970ea9b0951dcdd6e9ab0646645e97'
assert not git('status', '--porcelain')
preserved = json.loads((B / 'framework-architecture2-preservation-v1/RESULT.json').read_bytes())
assert all(sha((W / n).read_bytes()) == pin for n, pin in preserved['source7'].items())
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
parts = text.replace('\r\n', '\n').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 source7' in p]
assert len(ids) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[ids[0]] = (
    f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 source7 HOLD. '
    'ACTUAL FIRST HTTP healthy1 is RED1FAIL/0PASS/CLEAN on5f2b8393/T67c32a0b/count2542, '
    'DIAG-P6-HTTP-HEALTHY1-A ROOT865ace168521a43cdaf2a714caf757a6cbe1c6fd5bc8e424f5d933817f31e66a; '
    'no skips/deselection, pytest5.34s/step7.2s, all2542 raw+Git metadata exactly held. '
    'Measured failure is before HTTP dispatch: fixture http_data189 compose_http_app -> _sources149 '
    '-> _Operation(owner=PortalCoreClient,name=read).original118 rejects code/global source hold. '
    'Exact differing binding/cause is NOT measured yet. Same author-lease team p6_safebox_failure '
    'owns READONLY diagnosis only; no source edit or guard/role/seal weakening authorised by this failure. '
    'Remaining HTTP51 and new architecture22 stay UNRUN/HOLD, no dependent run or healthy replay until '
    'concrete diagnosis and before-edit repair claim. Prior source5 C02ad647 and architecture2 '
    'CP55cbb/static917f/source delta C0 retained as source-only, not runtime acceptance. '
    'Original default PG GREEN66/all2542 aef3a78b preserved; product7/effective6/MF/packages unchanged. '
    'Portal194 separate source0ab/Td382 actual NORMAL64-A GREEN12536PASS/CLEAN6b5b311a/2827.9s '
    'is not this HTTP52 result; source-specific FIRST B runs under Gate exclusive PortalW ownership. '
    'Old startupNORMAL54 ce905 remains historicalRED despite repaired23PASS2049, no failed result overwritten. '
    'NEXT diagnose exact closure/fixture difference, preserve cause and minimal reviewed repair, then only '
    'failed/uncollected scope. Native UID1002/1003/Core1001 cohort/defaultIMAGE/TLS/provision/official '
    'errorlogger traceback+cause redaction/SSE/Arabicassets/owned early L12-B11 consumers/VERSION/full '
    'authoritative legs/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. '
    'P9 producers/P17 extension debt remains explicitly owned; real signins/Kimi/captures/canaries/probes '
    'BLOCKED until P7P8 acceptance. Selected GitHub references retained/no freeze/newpackage adoption. '
    'Original sync7331 LOCK_HELD/e03c/cache-memory mirror UNCONFIRMED; no P5 app/IMAGE/.3/paid/LIVE/'
    'RouterOS/production deployment action.'
)
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source7HOLD +SBox READONLY diagnosis +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | ACTUAL firsthealthy1 RED1FAIL/0PASS/CLEAN865ace16 on5f2b/2542 beforeHTTP at original Core.read source-binding check. Exact changed binding unresolved; no edit/guard waiver. HTTP51+architecture22 UNRUN/HOLD. PG66GREEN aef3 retained/source reviews sourceONLY. NEXT exact diagnosis +before-edit bounded repair; native/defaultTLS/logger/SSE/early consumers/VERSION/gates/release/full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- نجح الفحص السابق للتشغيل لربط المتصفح على المصدر المحفوظ كله.')]
assert len(ids) == 1
lines[ids[0]] = '- فشل أول اختبار سليم لربط المتصفح أثناء التهيئة قبل إرسالHTTP؛ حارس المصدر رفض ربط القراءة الأصلي، واختلافه الدقيق قيد التشخيص. حُفظت النتيجة والمصدر ونظافة الموارد؛ بقية الحالات٥١ وضوابط المعمارية٢٢ لم تُشغّل. الفحص السابق ناجح، وقبول التشغيل والمرحلة٦ باقيان.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): preserve first HTTP healthy failure and stop dependent scope'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({
    'record_head': head, 'executed_source_head': '5f2b8393a3ebdb3b74294e79c8968a8022a2cb80',
    'actual_result_sha256': sha(actual_raw), 'actual': '1FAIL_0PASS_CLEAN',
    'differing_binding_UNRESOLVED': True, 'source7_held': preserved['source7'],
    'HTTP51_architecture22_UNRUN_HOLD': True, 'phase6_OPEN': True,
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_HEALTHY1_ACTUAL_RED_RECORDED', head)
