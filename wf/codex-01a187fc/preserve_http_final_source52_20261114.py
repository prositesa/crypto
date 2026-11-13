from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = B / 'author-v1/safe-operands-repair-v1/checkpoint-001-final-source5'
E = B / 'final52-source-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
raw = (C / 'CHECKPOINT.json').read_bytes()
assert sha(raw) == '7320df074d07526a252f8d9ffd76e549796841120761a130fb1b651fdaae2769'
q = json.loads(raw)
assert q['functions'] == 26 and q['literal_cases'] == 52 and q['new_cases'] == 2
assert sha((C / q['static_relative_path']).read_bytes()) == q['static_sha256']
assert sha((C / 'STATIC_QUALIFICATION.json').read_bytes()) == q['static_qualification_sha256']
assert sha((C / 'SOURCE_PROOF.json').read_bytes()) == q['proof_sha256']
sources = {n: (C / 'SOURCE' / n).read_bytes() for n in q['sources']}
assert all(sha(data) == q['sources'][n]['sha256'] and (W / n).read_bytes() == data for n, data in sources.items())
rp = B / 'integrated-review-v1/FINAL_SOURCE_REVIEW.json'
assert sha(rp.read_bytes()) == '2ad647bca0a8991d055473e9e0b393ce486f990784f35b7449bd279b0e27def8'
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
heading = '### 2026-11-14 Codex / Phase6: own the complete HTTP lifetime and safe refusal operands'
assert heading not in lo.decode('utf-8')
entry = ('\n\n' + heading + '\n\nThe first HTTP5 source batchfaad wasOPEN4, source-only/unmeasured: Runtime lacked admitted body/send task ownership, original same-custody owner joins, direct initialpair metadata/body/owned JSON origin guards, and the outer Runtime source-HOLD header boundary. CP4a174 retained Ruff1/Mypy5+format5PASS and31UNRUN; no source/gate/native acceptance was claimed. All original source/static and preparation failures remain in the original shared cache.\n\nRepaircdf/static5bda preserved original security method bytes/domain/old91 and all31 controls, adding19 causal controls; independent bd124 closed three source findings+lint but held one fallback issue. Retaining function/code alone let safe_error consume changed SAFE_BODY/SAFE_HEADERS after the guard detected them. Before-edit claimcb27 restricts the final source2 fix to retained immutable header/body operands passed explicitly, with two actual-ASGI operand-corruption cases and length-matched body. No reaccepting corrupted globals, primary suppression, double send or all-heap scan. Final source52 checkpoint7320 has exactstatic2PASS7c8f and qualifiedunchanged3reuse8c5e; allold50 assertions/payloads/helperAST preserved,26functions52casesUNRUN. ONE integrated source5 review2ad647bc closes the final source issue only, sourceC0/open0, not a runtime cure.\n\nOwn the actual HTTP task before body/send awaits; close admission then cancel/join original consumers/Core cleanup before custodyclose, preserving first+secondary failures. Retain original owner joins and clean up originals under pointer replacement. Guard finite directly delegated initialpair helpers before effects. Safe refusal retains its actual code and immutable operand values. Future official Uvicorn error-log sink must redact exc_info/cause even with access_logFalse; native1002/1003/cohort/defaultTLS/SSE/other sharedB11/assets/gates/release/fullPhase6 remainOPEN. Root ordinary upstreamjoin/inputqualification/architecture/currentPG and actualhealthy1 are next; no production writer/Role/LIVE/paid/deploy action.\n')
assert lp.read_bytes() == lo
lp.write_text(lo.decode('utf-8').rstrip() + entry, encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME CLAIM Draft195 finalsource5 FROZEN7320df07 PRESERVED; security4cbbb1b4/app53d826a6/init2cf5696a/httpTest758ce295/appTestdb879adf. Exactsource2staticPASS7c8f/unchanged3qualifiedreuse8c5e/prior5bda/effective6current2b73 held; proofd687/inverse8d8e/selectors3801/shared6bf7. ONE SAME5 integratedSOURCE_C0/open0 FINAL_SOURCE_REVIEW2ad647bca0a8991d055473e9e0b393ce486f990784f35b7449bd279b0e27def8 closespriorfaad01-04 via bd124 source3+lint and finalselectedsafeoperands2. No authorC0/runtimecredit. '
    'Final52cases26functions=old31+19repair+2safeoperand ALLUNRUN; old50AST/assertions/payloads held/dualtesthelperinverse exact; entireoldSecurityprefix/domain/old91/source9fixed. ActualHTTPtaskretirement/originalownerjoins/finite metadata+bodyJSONdeclaringorigins/ownRuntimeboundedsourceHOLDresponse implemented; safe fallback retains fn/code/originalimmutableheaders/body andconsumesexplicitargs, stillrejects alteredcurrentglobals. Source findings and every static/preparationfailure retained historical, not executedruntimeRED relabeledgreen. '
    'NEXT ordinaryPortaldependency0ab/current37callerfixture4/MF86e3 integration withall5unchanged, explicit package/grant/doc/fixture inputqualification; actualoriginalscanner findings only ->Root finitearchitecture2, newobserved2542count wrapper/currentPG ->FIRSTgenuineASGIhealthy1 exact test_original_paired_http_read_reaches_native_core_without_mutation, thenremaining/newaffected, no paid/model call. Nativefactorypositive1002/1003/Core1001 not suppliedbyordinaryUIDresourcefixtures. ParentGitHF/index/architecture, author5HOLD. '
    'Portal194firstnormal64 RUNNINGunderGateexclusivePortalW on0ab/source9+Current37/all2539; originalCurrent54ce905 remainsRED23F11764P butnewfixture23PASS2049/all2513 qualified/no11764replay. Source52branchhasnotyetinheritedthatnewcallerfixture/cap inputs; no transferacceptance byoldPkg AST. L12/sharedB11basicconsumers remainrequired; exactP9readviewproducer/P17React/fullshellownership underremainingB11qualification, no blanketallB11phase6claim or newmetricsengine. VERSIONfactproposal06171 productivebutdurabletrigger/orphan/nativeReadercohortUNRESOLVED/no sourceclaim. '
    'ActualUID/cohort/defaultIMAGE/HTTPS8443/certfingerprint/errorlogexc_info+cause redaction/SSE/Arabiclocalassets/remainingownedreads+writes/authoritativebothlegs/finaltrain/IRacceptance/verifiedmerge/release/deploy/full6 OPEN. Currentanswers2b73 defersrealprovider signins/Kimirenewal/captures/canaries/probes untilP7P8acceptance/no earlyask/fakeGREEN. Source/docs ordinarypushed; latestoriginalsync7331LOCK_HELD/e03c/ignoredcachememorymirrorUNCONFIRMED/no break. No P5app/IMAGE/.3/Rootgrant/paid/LIVE/RouterOS/deploy action.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / source5HOLD +RootGitHF/architecture / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | Final7320/source2static7c8f+qualified3reuse8c5e/ONEintegrated5SOURCE_C02ad647/open0 PRESERVED;26fn52ALLUNRUN/old50held. NEXTordinaryPortal0abjoin/inputs/originalscanner/finitearchitecture/currentPG/actualhealthy1. Native/defaultTLS/logger/SSE/remainingownedB11/P9producerdependencies/assets/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- أغلقت مراجعة المصدر ثلاث ملاحظات في ربط المتصفح')]
assert len(ids) == 1
lines[ids[0]] = '- أُغلقت المراجعة المصدرية لربط المتصفح كله مع تثبيت رد الرفض، واجتازت الفحوص الثابتة المؤهلة. الحالات٥٢ لم تُشغّل بعد؛ التالي ضم المدخلات الحالية وفحص التشغيل السليم أولًا، ثم البوابات والتأهيل الأصلي.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
changed = [n for n, data in sources.items() if subprocess.check_output(['git', 'show', 'HEAD:' + n], cwd=W) != data]
names = [*sources, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
subprocess.run(['git', 'add', '--', *names], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(changed + ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'])
subprocess.run(['git', 'commit', '-m', 'fix(p6): retain original safe HTTP refusal operands before response send'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
assert all(subprocess.check_output(['git', 'show', head + ':' + n], cwd=W) == data for n, data in sources.items())
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'source5': q['sources'], 'checkpoint': sha(raw), 'independent_same_batch5_SOURCE_C0': sha(rp.read_bytes()), 'runtime52_UNRUN': True, 'source_author_HOLD': True, 'next': 'ordinaryPortaljoin/architecture/currentPG/actualhealthy1'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_FINAL_SOURCE52_PRESERVED', head, tree)
