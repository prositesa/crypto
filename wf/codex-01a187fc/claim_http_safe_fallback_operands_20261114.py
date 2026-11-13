from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'safe-operands-repair-claim-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == '2a84bc19ea81c828e1454ce0bfce37f262e676ab'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
rp = B / 'integrated-review-v1/HTTP5_REPAIR_DELTA_SOURCE_REVIEW_V1.json'
assert sha(rp.read_bytes()) == 'bd12481c584cfd49835046924a92d01d8ca211dc1a8630dfb6778bc282c17d23'
review = json.loads(rp.read_text(encoding='utf-8'))
assert review['open_source_findings'] == 1
cp = B / 'author-v1/integrated-four-repair-v1/checkpoint-002-final-repair5/CHECKPOINT.json'
q = json.loads(cp.read_text(encoding='utf-8'))
assert sha(cp.read_bytes()) == 'cdf329b86969778752c7613dd7868044b718c4e882a2b144f81d8a71a6aaee35'
assert all(sha((W / n).read_bytes()) == row['sha256'] for n, row in q['sources'].items())
paths = ['src/trader_dash/app.py', 'tests/unit/dash/test_app.py']
E.mkdir()
for name in paths:
    dest = E / 'BEFORE' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes((W / name).read_bytes())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
claim = {'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; sameauthor /root/p6_transport_continuation; independentp6_acceptance_audit; parentRoot Git/index/HF', 'base': '2a84bc19ea81c828e1454ce0bfce37f262e676ab', 'review': sha(rp.read_bytes()), 'exact2_before': {n: q['sources'][n]['sha256'] for n in paths}, 'finding': review['remaining_finding'],
    'scope': 'Only selected Runtime safe refusal operands and exact two causal cases. Retain original immutable response header/body operands in trusted fallback capsule, pass/consume these retained values rather than mutable module bindings. Never reaccept changed globals, suppress primary, omit fixed API headers or double-send. No all-heap scan/ABI/route/auth/UID/default/logging policy change.',
    'controls': 'Extend genuine Runtime source-HOLD actual ASGI cases with changed _SAFE_HEADERS and same-length publicDATA _SAFE_BODY. Capture actual start/body/events/Corecalls/state before final oracle; restore source and genuine healthy path/physical cleanup. Do not let wrong content-length mask body witness. Original50testcase payloads/assertions unchanged, add2cases only as justified.',
    'fixed': 'Security/init/test_http_reads source3 exactCDF pins; oldSecurityprefix/body/domain/old91/source9/declaringorigins/Task+joins+parser repairs and original50controls fixed. ActualRole1002/1003 and Rootlauncherexc_info redaction remain enablement debt, no fakepositive or primary suppression.',
    'next': 'Exactstatic2 plus qualifiedremaining3reuse only ifinputsheld; full5source/inverse/census/checkpoint ->HOLD ->Root preserve+independentfinaldelta ->ordinaryupstreamjoin/architecturequalification/currentPG/actualhealthy1; fullphase/native/release/merge OPEN.'}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
parts[ids[0]] += ' DELTAREVIEWbd12481c finalsource5 closesHTTP5-01/02/03+lint1 SOURCEONLY, Runtime metadata-beforebusy verified; OPEN1HTTP5-04-SAFE-OPERANDS remains: guarddetectschangedSAFE_HEADERS/BODY, fallbackchecksfunctioncodebutreadsreplacedoperands. ThisisnotruntimeexecutedRED. BEFOREEDIT CLAIM ' + stamp + ' sameauthorSOURCE2app.py/test_app.py under safe-operands-repair-claim-v1; retain/passimmutableoriginalheaders/body inactualfallback plus2causalASGIcases(lengthmatchingbody), source3/old50payloadassertionsfixed/no newroute/policy/heapscan. Source5staticbdaPASS/50UNRUN priorcdf preserved2a84, finalC0withhelduntilselecteddelta. RootGitHF/index; exactstatic2/reuse3qualified/fullinverse/checkpoint->HOLD, Rootfinalreview/join/PG/healthy1. OldfaadOPEN4 nowhistoricaloriginalsourcefinding, futureRootUvicornredaction/nativecohort/defaultTLS/SSE/otherB11/full6 remainOPEN.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author2REPAIR +independentdelta +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Currentcdf5/staticbdaPASS/50UNRUN preserved2a84. Deltabd124SOURCEclosed3+lint, OPEN1safe-fallbackoperands. BEFOREEDITsource2claim retainoriginalimmutablebody/headers+2causalASGIcases, others3/old50fixed. NEXT static/inverse/freeze/finalIR/join/PG/healthy1; native/defaultTLS/errorlogging/SSE/fullB11/assets/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ إصلاح ربط المتصفح واجتازت ملفاته الخمسة')]
assert len(ids) == 1
lines[ids[0]] = '- أغلقت مراجعة المصدر ثلاث ملاحظات في ربط المتصفح، وبقي تثبيت جسم وترويسات رد الرفض عند تغير المصدر. حُجز إصلاحه وضابطاه في ملفين فقط؛ الحالات٥٠ والتشغيل الأصلي والقبول الكامل باقيان.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim retained HTTP refusal operands and causal controls'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source2_release_now': True, 'source_edited': False, 'source_only_remaining1': sha(rp.read_bytes()), 'native_runtime_acceptance': False}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_SAFE_OPERANDS_REPAIR_CLAIM_PUSHED', head)
