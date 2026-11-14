from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'failed1-pass-remaining73-record-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
actual = B / 'healthy1-actual-v1/DIAG-P6-HTTP-ROLE-FAILED1-A/ROOT_ACTUAL_RESULT.json'
assert sha(actual.read_bytes()) == 'cf1ff1389bea235a56633c446b29d39c72dde217e0e5f38b1f6b087e151ad2c4'
pr = json.loads((B / 'role-data-fixture-preservation-v1/RESULT.json').read_bytes())
assert all(sha((W / n).read_bytes()) == pin for n, pin in pr['source7'].items())
prep = B / 'remaining51-architecture22-preparation-v1'
selector_file = prep / 'COMBINED73_SELECTORS.json'
selector_raw = selector_file.read_bytes()
assert sha(selector_raw) == '7c9638096910083ac17479a358a08e5e321eb9077d820c99320522ec4d65b1f2'
selectors = json.loads(selector_raw)
assert type(selectors) is list and len(selectors) == len(set(selectors)) == 29
assert all(type(item) is str for item in selectors)
assert not any('test_original_paired_http_read_reaches_native_core_without_mutation' in item for item in selectors)
assert {s.split('::')[0] for s in selectors} == {'tests/unit/dash/test_http_reads.py', 'tests/unit/dash/test_app.py', 'tests/architecture/test_tripwires.py'}
requalification = {
    'status': 'DERIVED_SELECTOR_SCOPE_REQUALIFIED_PREPARED_ONLY_NOT_PASSED_IDS',
    'head': pr['head'], 'tree': pr['tree'], 'count': 2542, 'source7': pr['source7'],
    'prior_preparation_sha256': sha((prep / 'PREPARATION.json').read_bytes()),
    'selectors_sha256': sha(selector_raw), 'functions': 29, 'literal_cases': 73,
    'components': {'HTTP_remaining': 51, 'new_architecture': 22},
    'qualification': 'Original source52 test business/nested helper ASTs/assertions/parameters/payloads held by fixtureCPadd177 and independent delta; only setup helper changed from758ce to205b. Architecture2 source/counts unchanged. Same literal selector list excludes actual repaired healthy1. Original bounded wrapper revalidates literal selectors/reserved names against frozen source before execution.',
    'actual_first_healthy_pass': 'cf1ff1389bea235a56633c446b29d39c72dde217e0e5f38b1f6b087e151ad2c4',
    'limit': 'No73 runtime result/positive ID list or new combined74 pass claimed; native UID1001/1002/1003 remains OPEN.',
}

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == '6506578135ad9d7ce9a00ebc23eab3c9aefc114c'
assert not git('status', '--porcelain')
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
lines = text.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 fixture1 FROZEN/PRESERVED' in line]
assert len(ids) == 1
lines[ids[0]] = (
    'ANSWER TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 actual repaired firsthealthy1 PASS1/CLEAN '
    'cf1ff1389bea235a56633c446b29d39c72dde217e0e5f38b1f6b087e151ad2c4 on0e5f8f011fe9b928d407eece3c63c8229194c742/'
    'T162ea0da5a208a85695d59c3875e4d3de800d389/count2542, pytest6.29s/step8.3s/no skips/deselection; '
    'all2542 RAW/index/Git metadata exact. Original failedhealthy1 RED865ace on5f2b retained unchanged. '
    'FixtureCPadd177/source205bfe/static84a2/sourceC0 current, all52 business bodies/payloads/parameters and '
    'product6/architecture2 guards held. This is explicit TESTONLY adapted ROLE DATA, never native1001/1002/1003 '
    'or pristine production source-closure acceptance. Current original preGate GREEN66/9a802 on0e5f. '
    'NEXT first uncollected HTTP51+new architecture22 =73 literal cases/29 whole-function selectors via '
    'original845; same plain selector list7c963 requalified to current7 in failed1-pass-remaining73-record-v1/'
    'SELECTOR_REQUALIFICATION.json. Healthy1 excluded; no replay or passed-ID list fabricated. All73 currently '
    'UNRUN, no freshwhole74/wholeHTTP/runtimeTask/phase acceptance. Source7 HOLD; Root Git/index/HF. '
    'Separate Portal0ab NORMAL64-A12536PASS/CLEAN6b5b, FIRST B RUNNING underGate exclusivePortalW. '
    'Native cohort/defaultIMAGE/TLS/provision/errorlog redaction/SSE/Arabicassets/owned early L12-B11 '
    'consumers/VERSION/authoritative gates/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. '
    'Real signins/Kimi/captures/canaries/probes BLOCKEDP7P8; selected GitHub references retained. '
    'Original sync20616 actually RUNNING, terminal/mirror UNCONFIRMED/no lockbreak; source/docs pushed. '
    'No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy.'
)
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source7HOLD +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Actual repaired firsthealthy1 PASS1/CLEANcf1ff on0e5f/2542; originalRED865ace retained. CurrentPG66GREEN9a802. AdaptedROLE DATA only/no native or pristineclosure credit. NEXT uncollected51+architecture22 via requalified selector7c963; healthy excluded, no whole74 claim. Native/default/SSE/assets/VERSION/gates/release/full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- نجح الفحص السابق للتشغيل على مصدر تصحيح تجهيز المتصفح كاملًا،')]
assert len(ids) == 1
lines[ids[0]] = '- نجحت حالة المتصفح الفاشلة بعد تصحيح تجهيزها، مع ثبات المصدر ونظافة الموارد وحفظ الإخفاق الأصلي. التالي الحالات٥١ غير المنفذة وضوابط المعمارية٢٢، دون إعادة الحالة الناجحة. النتيجة تخص تجهيزDATA؛ الأدوار الحقيقية والتشغيل على الراوتر والقبول الكامل باقيان.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'SELECTOR_REQUALIFICATION.json').write_text(json.dumps(requalification, indent=2) + '\n', encoding='utf-8', newline='\n')
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): record repaired HTTP healthy pass and qualify uncollected scope'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
assert not git('status', '--porcelain')
(E / 'RESULT.json').write_text(json.dumps({'record_head': head, 'source_head': pr['head'], 'healthy1_PASS_CLEAN': sha(actual.read_bytes()), 'selector_requalification': sha((E / 'SELECTOR_REQUALIFICATION.json').read_bytes()), 'remaining73_UNRUN': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_REPAIRED_HEALTHY1_PASS_RECORDED', head)
