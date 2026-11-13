from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'author-v1/checkpoint-004-current5-frozen'
E = B / 'current5-frozen-wip-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == 'a174227d3ecd067b263f28f25f76ae85902a100f3708dcf9ef55e61299fb4608'
q = json.loads(raw)
assert 'RUFF_RED1' in q['status'] and q['functions'] == 16 and q['literal_cases'] == 31
sources = {n: (C / 'SOURCE' / n).read_bytes() for n in q['sources']}
assert len(sources) == 5
assert all(sha(data) == q['sources'][n]['sha256'] and (W / n).read_bytes() == data for n, data in sources.items())
assert sha((C / q['static_relative_path']).read_bytes()) == q['static_sha256']
assert sha((C / 'SOURCE_PROOF.json').read_bytes()) == q['proof_sha256']
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME CLAIM Draft195/codex/p6-portal-http-runtime current5 FROZENa174227d PRESERVED as deliberateWIP/NOTREADY: securityea945dee/app24a12c7b/init2cf5696a/httpTestb57cf6a3/appTest52e6c068. Current static00773a94353=Mypy5+format5PASS/RuffRED1(newdual-failure test outerraises multi-statement fixturelifecycle), all16functions31casesUNRUN. Earlier static004/006PASS and WIP2/5f82/b767 are HISTORICALinput snapshots; current lintRED and reviewOPEN cannot be upgraded by those. Static001-007 originalfailures/source histories retained in immutableCP4/STATIC_HISTORY/RULE_LEDGER_TEXT. '
    'One independent integrated source5 review under p6_acceptance_audit confirms four finalsource concerns: missing fullHTTP-task retirement at close/body/send, mutableRuntime ownerjoins, initialpair direct_metadata/_read_body delegates omitted, Runtime sourceHOLD boundary bypassing ownsecurityheader/errorpath. Await final batch artifact/causaldisposition; sourceauthorHOLD, no fixes/C0/runtimecure inferred. Future Root officialUvicorn errortraceback/cause redaction is separate mandatory enablementdebt, access_logFalse alone insufficient. '
    'Only claimed5 sourcefiles changed; oldSecuritymethodbytes/moduleASTinverse/sourceproof1b8e/fixedsource9/domain/old91/effective6/current2b73 held beforeafter. Initialgoal same existingL12/B11+AM6/FN2 underqualifieddf1898ee/beforeeditdced: actualbrowser existingpairPOST +ONE protectedGET with samecustody/Security/Pair/Core and currentdevice throughphysicalsend/noGETstatechange. No newroute/framework/package/P17rewrite/defaultlistener/Rootgrant/authsource. '
    'NEXT Root preservebatchOPEN4 and exactbeforeeditrepairclaim, release only lint1+verifiedfourcausalrepairs/controls within5, then finalstatic/inverse/checkpoint/delta integratedreview. Afterqualifiedsource, ordinaryjoin Portal7a08 fixedcap/Currentfixture+MF, explicitinputqualification/newPG ->firstactualnativeASGIhealthy1 then remaining/newaffected; Rootarchitecture2 serializedonlyactualfindings. ProductionUID1002/Pair1003 positivecohort/defaultTLS/provision/launch/SSE/fullB11otherreads+writes/Arabiclocalassets/release/finalgates/verifiedmerge/deploy/full6 OPEN. Samecanonicalcache/sharedmemory, realprovider signins/Kimirenewal/captures/canaries/probes BLOCKEDuntilP7P8acceptance. ParentGitHF/index; originalsync85499LOCK_HELD/no break/ignoredcachememorymirrorUNCONFIRMED; trackedsource/docs ordinarypushed. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deployment action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author5HOLD +independentbatchreview +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Current5a174 PRESERVED WIP/NOTREADY; static007Mypy5+format5PASS/RuffRED1,31UNRUN, independentOPEN4 exactlifetime/joins/directdelegates/sourceHOLD. NEXT verifiedbatchrepairclaim/lint1+causal4controls/static/review ->ordinaryupstreamjoin/PG/healthy1. Native/defaultTLS/SSE/fullB11/UI/full6OPEN/noautoMerge. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ التنفيذ غير المكتمل لربط المتصفح واختباراته')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ ربط المتصفح واختباراته في مسودة١٩٥ بوصفه غير جاهز: فحص الأنواع والتنسيق ناجح، وبقي فحص تنسيق اختباري وأربع ملاحظات مراجعة في دورة الحياة وتثبيت المالك والرفض الآمن. تُحفظ أسبابها وتُصلح قبل التشغيل؛ الحالات٣١ والقبول الكامل باقيان.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
changed_sources = [n for n, data in sources.items() if subprocess.check_output(['git', 'show', 'HEAD:' + n], cwd=W) != data]
names = [*sources, 'docs/HANDOFF.md']
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(changed_sources + ['docs/HANDOFF.md'])
subprocess.run(['git', 'commit', '-m', 'WIP(p6): preserve frozen HTTP controls with lint and review debt explicit'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
for name, data in sources.items():
    assert subprocess.check_output(['git', 'show', head + ':' + name], cwd=W) == data
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'source5': q['sources'], 'checkpoint': sha(raw), 'deliberate_WIP_notready': True, 'current_static_RuffRED1': q['static_sha256'], 'integrated_review_OPEN4': True, 'runtime_cases31_UNRUN': True, 'source_author_HOLD': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('CURRENT_HTTP5_REVIEW_OPEN_PRESERVED', head)
