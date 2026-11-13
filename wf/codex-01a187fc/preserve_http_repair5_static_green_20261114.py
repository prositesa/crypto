from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'author-v1/integrated-four-repair-v1/checkpoint-002-final-repair5'
E = B / 'repair5-static-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == 'cdf329b86969778752c7613dd7868044b718c4e882a2b144f81d8a71a6aaee35'
q = json.loads(raw)
assert q['functions'] == 25 and q['literal_cases'] == 50 and q['new_cases'] == 19
assert sha((C / q['static_relative_path']).read_bytes()) == q['static_sha256']
assert sha((C / 'SOURCE_PROOF.json').read_bytes()) == q['proof_sha256']
sources = {n: (C / 'SOURCE' / n).read_bytes() for n in q['sources']}
assert len(sources) == 5 and all(sha(data) == q['sources'][n]['sha256'] and (W / n).read_bytes() == data for n, data in sources.items())
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME CLAIM Draft195 currentREPAIR5 FROZENcdf329b8 PRESERVED: security4cbbb1b4/app04cab917/init2cf5696a/httpTest758ce295/appTestcd043139. Exactstatic5PASSbda40cd3/proofe5ed9c7e/wholeinverse3329/selectorsb427/shared2fb3, 25functions50cases=old31+new19 ALLUNRUN. Original15testbodies ASTexact, dualraiseshelperinline restoresoldtestAST/alloldassertions+payloadsheld; CP4securityentirebyteprefixfixed, additivefiniteproducerdeclarations only; old91/domain/source9/effective6/current2b73 held. '
    'Current source addresses priorintegratedOPEN4faad: realadmittedHTTPtask ownership/retirement, retainedoriginalRuntimejoins/cleanup, directpairmetadata/body/ownedJSONorigins, ownRuntime sourceHOLDsafeheaders/refusal. One SAME5 integrateddelta review p6_acceptance_audit ACTIVEagainstexactcdf, not authorC0; selectedfallback mutableheader/bodyoperand concern underverification before disposition. No runtime cure/native proof/readiness implied. HistoricalCP4a174/static007RuffRED1/allpreparation/staticfailures and initialpartialWIPs preserved; old31notrelaxed. '
    'NEXT exact independentdelta disposition thenonlyverifiedrepairifneeded, finalsourcefreeze/static/review; ordinaryPortal194 currentcap+Current37fixturejoin/explicitinputqualification, Root finitearchitectureonlyactualfindings/currentPG ->genuineASGIhealthy1 before remaining49. Current source8e57 requiredfixture23 actualPASS2049/all2513held, originalnormal54ce905 staysRED23/11764; Portalnormal64 awaitsordinarycaller4join/newqualification. No passing11764replay or newcontrol substitute forwholegates. '
    'Source5HOLD/parentGitHF/index/Rootarchitecture2, no newroute/framework/package/P17rewrite/defaultlistener/authDTO or Rootgrant. Mandatoryproduction nativeUID1002/Pair1003/Core1001/cohort/defaultIMAGE/TLS/errorlogtraceback+cause redaction/SSE/localArabicassets/otherB11reads+writes/wholegates/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. Nativefactorypositive not supplied byordinaryUIDresourcefixtures. Realprovider signins/Kimirenewal/canaries/captures/probes BLOCKEDuntilP7P8acceptance/no earlyask/fakeGREEN. Source/docs ordinarypushed, latestoriginalsync7331LOCK_HELD/e03c/cachememorymirrorUNCONFIRMED/no break. No P5app/IMAGE/.3/paid/LIVE/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / author5HOLD +integrateddeltaACTIVE +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Currentrepair5cdf329/static5PASSbda40/old31+new19=50UNRUN PRESERVED. Fourpriorfindingsaddressedbysource; delta reviewpending/fallbackoperand concern underreview/noC0. NEXT exactdisposition/finalfixifneeded ->ordinaryupstreamjoin/architecture/PG/healthy1. Native/defaultTLS/errorlogging/SSE/fullB11/assets/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ أول تنفيذ لإصلاح ملاحظات ربط المتصفح الأربع')]
assert len(ids) == 1
lines[ids[0]] = '- حُفظ إصلاح ربط المتصفح واجتازت ملفاته الخمسة الفحوص الثابتة، مع حفظ ضوابطه السابقة وإضافة١٩ حالة. مراجعة الإصلاح مستمرة، والحالات٥٠ لم تُشغّل بعد؛ لا قبول تشغيلي أو إغلاق للمرحلة٦.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
changed = [n for n, data in sources.items() if subprocess.check_output(['git', 'show', 'HEAD:' + n], cwd=W) != data]
subprocess.run(['git', 'add', '--', *sources, 'docs/HANDOFF.md'], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(changed + ['docs/HANDOFF.md'])
subprocess.run(['git', 'commit', '-m', 'fix(p6): retain HTTP owners requests and direct pairing sources'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert all(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W) == data for n, data in sources.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'source5': q['sources'], 'checkpoint': sha(raw), 'static5_PASS': q['static_sha256'], 'independent_review_PENDING': True, 'runtime50_UNRUN': True, 'source_author_HOLD': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_REPAIR5_STATIC_GREEN_PRESERVED', head)
