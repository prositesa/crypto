from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'integrated-four-repair-claim-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == 'c9438790227642b9721d24dac95f71dd5d11deaf'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
rp = B / 'integrated-review-v1/INDEPENDENT_HTTP5_SOURCE_REVIEW_V1.json'
assert sha(rp.read_bytes()) == 'faad44a1c594df4822709da92e7f1849c5f1bfc3ee14f7f77ca5d435a378e7ba'
review = json.loads(rp.read_text(encoding='utf-8'))
assert len(review['findings']) == 4 and review['open_source_findings'] == 4
cp = B / 'author-v1/checkpoint-004-current5-frozen/CHECKPOINT.json'
assert sha(cp.read_bytes()) == 'a174227d3ecd067b263f28f25f76ae85902a100f3708dcf9ef55e61299fb4608'
q = json.loads(cp.read_text(encoding='utf-8'))
assert all(sha((W / n).read_bytes()) == v['sha256'] for n, v in q['sources'].items())
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
E.mkdir()
for name in q['sources']:
    dest = E / 'BEFORE' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes((W / name).read_bytes())
claim = {'utc': stamp, 'owner': 'RootCodex01a1d35d-6f16/win-naji; sameauthor5 /root/p6_transport_continuation; independent p6_acceptance_audit; parentRoot exclusive Git/index/HF',
         'base': 'c9438790227642b9721d24dac95f71dd5d11deaf', 'checkpoint': sha(cp.read_bytes()), 'independent_review': sha(rp.read_bytes()),
         'exact_paths5': q['sources'], 'verified_source_findings': review['findings'],
         'lint1': 'Only existing new dual-failure test scope: pytest.raises surrounds one meaningful subject call; move unchanged setup/lifecycle into an explicit original coroutine helper. Preserve original primary identity, distinct A/B cleanup/task facts, all payloads/assertions. No broadening or waiver.',
         'source_scope': 'Same original task only, no new routes/interfaces/framework/defaults/Root permission. Runtime tracks actual HTTP operation before first await and until actual response send completes, closes admission/cancels+joins original consumers before custodyclose. Retain original constructed same-custody owner joins and cleanup original retained owners under substitution. Add finite declaration-origin guards for direct initialpair metadata/readbody/selected actual JSON helpers without changing old method bodies/domain grammar. Own Runtime source-HOLD bounded header/refusal boundary independent of replaced delegates; preserve primary/secondary and no retransmit started response.',
         'controls': 'Exact genuine ASGI/native Core/custody/resource compositions, ordinaryUID DATA distinguished from physicalRole positive. Paused body+send close, genuine foreign-book/cleanup-pointer substitution with restored healthy, original-forwarding metadata/readbody and same-function JSON body donor with genuine issuedcode/malformed input, real Runtime early-sourceHOLD response headers/event. Capture actual effects before final oracle; do not short-circuit cleanup on expected failure. No fake paired flags, callback authorizers, relaxed payloads or alternate production book.',
         'fixed': 'All oldSecuritymethodbytes and old91/domain/kernel/write/bootstrap/rotate/revoke/Source9 bytes and P5 app/IMAGE/.3 untouched; additive finite producer declarations in same security file allowed. Existing captured initial31 source and all failures retained. No new unboundedqueue/poller/timeout/providerrequest/authority DTO.',
         'enablement_debt': review['separate_enablement_debt'],
         'next': 'Author5 causalcontrols/exactstatic5/inverse/fixedinputs/census/immutablecheckpoint ->HOLD; Root preserve+independent integrated delta closes4 only with proof ->ordinary upstreamjoin/architecturequalification/currentPG/actualhealthy1+remaining. No currentruntime c0/phaseacceptance inferred.'}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, p in enumerate(parts) if p.startswith('ANSWER ') and 'PORTALHTTPRUNTIME CLAIM' in p]
assert len(ids) == 1
parts[ids[0]] += ' VERIFIED INTEGRATEDBATCH SOURCE_OPEN4 faad44a1 finalized onexactCPa174/current5pins, no runtimewitness/C0 implied. REPAIRCLAIM BEFOREEDIT ' + stamp + ': sameauthor5 only allfour narrowremedies/causalcontrols underintegrated-four-repair-claim-v1/CLAIM.json, plusRuff1 dual-failure single-subject wrapper; sourcecopyBEFORE5 preserved. Retain actual body/send HTTPtask throughretirement beforecustodyclose; sealoriginalRuntime joins/cleanupretainedoriginals; guarddirectmetadata/readbody/finiteownedJSON declaringorigins beforepair whileoldmethodbodiesfixed; source-safe Runtimeerror/headers beforefirstphysicalsend. Preserve alloldpayload/assertions/primary+secondary/nativeRoledebt/noauthDTO/no broadheapguards/waivers. FutureRootUvicorntracebackredactionenablementdebt explicit, not solvedbyaccess_logFalse or suppressingprimary. Nextauthorstatic/inverse/census/freeze thenoneintegrateddelta/Rootjoin/PG/healthy1; 31oldnewcasesUNRUN/allpriorfailuresretained, full6OPEN.'
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 actual browser HTTP pairing and private read |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / sameauthor5REPAIR +independentbatch +Root / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | SourceCPa174 WIP/RuffRED1/Mypy5+format5PASS/31UNRUN; integratedOPEN4faad44 verified. BEFOREEDIT repairclaim allfour causal source5+lintsinglecall, originaloldmethods/domain/91/source9fixed; no runtimeC0. NEXT static/proofs/causalcontrols/freeze+integrateddelta/join/PG/healthy1. Native/defaultTLS/SSE/fullB11/UI/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- حُفظ ربط المتصفح واختباراته في مسودة١٩٥')]
assert len(ids) == 1
lines[ids[0]] = '- اكتملت مراجعة ربط المتصفح بأربع ملاحظات محددة؛ حُجز إصلاحها واختبار كل حالة في الملفات الخمسة نفسها، مع حفظ النسخة الأصلية وإخفاق فحص الاختبار. تبقى نتائج التشغيل والتأهيل الأصلي وبقية واجهة المرحلة٦ وقبولها الكامل.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=W, check=True)
assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip() == b'docs/HANDOFF.md'
subprocess.run(['git', 'commit', '-m', 'docs(p6): claim integrated HTTP lifetime custody and refusal repairs'], cwd=W, check=True)
subprocess.run(['git', 'push', 'origin', 'codex/p6-portal-http-runtime'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-portal-http-runtime'], cwd=R).decode().split()[0] == head
(E / 'RESULT.json').write_text(json.dumps({'claim_commit': head, 'source_edited': False, 'same_author5_repair_release_now': True, 'review_OPEN4': sha(rp.read_bytes()), 'Root_GitHF_exclusive': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('HTTP_INTEGRATED_FOUR_REPAIR_CLAIM_PUSHED', head)
