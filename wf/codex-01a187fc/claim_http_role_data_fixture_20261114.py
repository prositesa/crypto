from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'role-data-fixture-claim-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
dp = B / 'healthy1-actual-v1/READONLY_DIAGNOSIS.json'
assert sha(dp.read_bytes()) == 'b0e12caaa6d4cf59703177bfcb9c14bec22d3ac17e843d3a3c47e5d67acd9a3b'
name = 'tests/unit/dash/test_http_reads.py'
before = (W / name).read_bytes()
assert sha(before) == '758ce29583fe051f125535ff7f97870513d29b54b7cc69cd4511d3ef49763f8c'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()

assert git('rev-parse', 'HEAD') == '0152cd1e1e22ef1b7be7a1289eed56ffb61173fc'
assert not git('status', '--porcelain')
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {
    'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; delegated /root/p6_safebox_failure fixture1; parent Root Git/index/HANDOFF',
    'base': git('rev-parse', 'HEAD'), 'only_path': name, 'before_sha256': sha(before),
    'actual_failure': '865ace168521a43cdaf2a714caf757a6cbe1c6fd5bc8e424f5d933817f31e66a',
    'diagnosis': sha(dp.read_bytes()),
    'measured': 'original read operation source check rejects before HTTP; exact key not emitted by raw failure',
    'source_cause': 'module-load read seal includes original Core._PORTAL_UID1002; existing test_core.portal_case changes that role expectation to actual geteuid as DATA before compose',
    'scope': 'TESTONLY ASGI fixture companion derives from retained validated canonical ORIGINAL app._SOURCES tuple. Change only read operation _PORTAL_UID expected DATA entry, preserving same owner/name/raw/function/code and every other binding object identity. Verify DATA has exact int type and actual measured euid equality. No arbitrary current-global recapture, Operation.of, reload, late import or new product seam.',
    'ordering': 'Check original/current parent app._sources before portal_case changes DATA. Nested two http_data cases derive from canonical original, retain prior tuple, and restore prior tuple and original role scopes in proper order. Recheck restored source after Core context exit; retain first failure and cleanup debt.',
    'fixed': 'All52 business test bodies/assertions/payloads/parameters, shared test_core fixture, all production source6, architecture2/guards/role constants/cohort/package/MF/effective6 unchanged. Only local helpers/imports/http_data setup change. Current firsthealthy1 remains RED until rerun; remaining51+architecture22 HOLD.',
    'credit': 'Explicit adapted ROLE DATA resource/ASGI fixture only. Does not establish pristine production closure or native UID1001/1002/1003 acceptance. Native isolated actors and deployment remain mandatory separate debt; no guard or role permission removed in product.',
    'next': 'Exact1 Ruff/format/strictMypy, whole-byte inverse and all52 test/nested helper AST proof, source checkpoint HOLD; Root independent delta review/preserve/current original PG then only failed healthy1 before uncollected scope.',
}
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
lines = text.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PORTALHTTPRUNTIME Draft195 source7 HOLD' in line]
assert len(ids) == 1
lines[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME Draft195 actual firsthealthy1 remainsRED1FAIL/0PASS/CLEAN865ace16 on5f2b/T67c/all2542. '
    'READONLY diagnosis b0e12caa: raw rejects read original binding beforeHTTP; source establishes module-load Core.read seal1002 versus existing test_core.portal_case roleDATA geteuid patch. Exact differing key is source-derived, not emitted in raw. '
    'BEFORE EDIT fixture1 claim role-data-fixture-claim-v1/CLAIM.json, delegatedSBox ONLY test_http_reads.py helpers/http_data; parentRoot Git/index/HF. '
    'Explicit TESTONLY adapted ROLE DATA companion derives from validated canonical ORIGINAL tuple, modifies only read._PORTAL_UID expected DATA entry, retains same owner/raw/function/code/all other bindings. DATA exact int equals actual euid; no arbitrary reseal/Operation.of/reload/lateimport/product permission change. Nestedfixture prior tuple/role restoration and first+cleanup failure preservation required. '
    'All52 business bodies/assertions/payloads/parameters/sharedCorefixture/source6/architecture2/MF/effective6 fixed. This fixture never earns pristine production closure/native1001/1002/1003 credit. '
    'NEXT exact1 static/inverse/all52 AST/checkpoint/Root independent delta/preservation/current original PG ->ONLY failedhealthy1; remaining51+architecture22 UNRUN/HOLD. '
    'Prior source5 C02ad647/architectureCP55cbb/static917f/defaultPG66aef3 source-only retained, no runtime cure claimed. '
    'Separate Portal source0ab NORMAL64-A12536PASS/CLEAN6b5b311a recorded/pushed, FIRST B running underGate exclusivePortalW; original startupNORMAL54RED retained. '
    'Native roles/cohort/defaultIMAGE/TLS/provision/errorlogger traceback+cause redaction/SSE/Arabicassets/owned early L12-B11 consumers/VERSION/authoritative gates/integrated acceptance/verifiedmerge/release/deploy/full6 OPEN. Real signins/Kimi/captures/canaries/probes BLOCKEDP7P8. Original sync LOCK_HELD/e03c/cache-memory mirror UNCONFIRMED; source/docs ordinarypushed; no P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy.')
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / SBox fixture1 claimed +RootGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Actual firsthealthy1 RED1FAIL/0PASS/CLEAN865ace16. Source diagnosisb0e12: original read role1002 seal vs lowerUID fixture DATA. BEFOREEDIT localfixture1 finite adaptedROLE-DATA entry only; all52 bodies/product/guards fixed, no native/pristineclosure credit. Remaining51+architecture22 UNRUN/HOLD. NEXT static/inverse/IR/currentPG/failedhealthy1; full6 OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, line in enumerate(lines[:end]) if line.startswith('- فشل أول اختبار سليم لربط المتصفح أثناء التهيئة')]
assert len(ids) == 1
lines[ids[0]] = '- حُدد سبب فشل تهيئة المتصفح من المصدر: تجهيز الاختبار يبدّل توقع الدور الرقمي، فيرفضه ختم القراءة المحفوظ. حُجز إصلاح تجهيز محلي محدود مع بقاء حراس المنتج والأدوار الحقيقية ثابتة؛ لا قبول لتشغيله بعد، وبقية الحالات والمعمارية لم تُشغّل.'
assert hp.read_bytes() == raw and not git('diff', '--cached', '--name-only')
E.mkdir()
(E / 'BEFORE_TEST.py').write_bytes(before)
(E / 'BEFORE_HANDOFF.md').write_bytes(raw)
(E / 'CLAIM.json').write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
hp.write_bytes((nl.join(lines) + nl).encode('utf-8'))
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim bounded ASGI role DATA fixture repair'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime').split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'claim_sha256': sha((E / 'CLAIM.json').read_bytes()), 'source_still_HOLD_pending_parent_release': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_ROLE_DATA_FIXTURE1_CLAIM_PUSHED', head)
