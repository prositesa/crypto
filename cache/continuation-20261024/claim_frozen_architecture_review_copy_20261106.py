from pathlib import Path
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO')
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
line=next(x for x in lines if x.startswith(prefix));status=line.split(':** ',1)[1]
status=status.replace('E11authorV3 fixing. UIDV2 READY829b/12files IRd5c124 confirmsP2 oneClockdeadline-renewal afterspentconnect; UIDauthorV3 fixing;',
 'E11V3 READY35c6e205/FREEZE4ef283/independentdeltaIR9286867b CLOSED0SOURCE; Corelineagefinding source-remediedpendingnative. UIDV3 READY126ffa81/FREEZE8eb164/independentdeltaIRd3805d73 CLOSED0SOURCE; spent-connectdeadlinefinding source-remediedpendingnative;')
old='queue67828 read-onlywait thenoriginalofficialrunneronce; PR48HEADmustremain60ab whilepending.'
assert old in status
status=status.replace(old,
 'queue67828 onlyread-onlyBUSY/zeroTests; Rootclaims ONEtemporarydetachedGit reviewcopy .claude/worktrees/p6-arch-review-60ab on60ab toholdexactnativeinputs whilePR48integrationcontinues. StopONLYownwaitingqueue afterverifyingnoofficialrunnerlaunched, preservewaitreceipts, then sameoriginalnativecommand fromexactregisteredcopy; no testreplay/newbranch/cache/memoryrestore.')
status += ' ScopeBrain independentIR0606f512 CLOSED0SOURCE. Root4offlineschemajudgement independentIR7be5c93a CLOSED0bounded; originalfalse receipts andwarningdebt preserved. Final29metadata packetssource-reviewed; Rootsoleadoption+combinedstatics/grants/manifest/newnativecases stillrequired.'
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: close lookup source deltas and claim immutable native review copy',[
 (prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core14 / UID12 / p6Root3 / Rootserialized4 / win-naji | '+status+' |')],
 '- ROOT أُغلقت ملاحظات حزم الاسترجاع الثلاث مصدرًا بعد الإصلاح والمراجعة المستقلة؛ الفحص الفعلي لم يبدأ بعد. سأثبت نسخة الاختبار المجمّدة حتى نستطيع دمج الإصلاحات التالية دون تغيير ملفات الفحص المنتظر أو إعادة اختبار سابق.',cleanup_root_summaries=True)
(P/'IMMUTABLE_NATIVE_REVIEW_COPY_CLAIM.json').write_text(json.dumps(
 {'main':head,'copy':str(R/'.claude/worktrees/p6-arch-review-60ab'),
  'frozen_head':'60abde459d105332a07ff2518aa62757930e41db','role':'ONECLAIMED_TEMPORARY_TEST_REVIEW_COPY_NO_MEMORY_CACHE_OWNER',
  'source_review_Core':'9286867b365eb8475257b443600b4e765eeb68f927b667a0fbac73c161c4766d',
  'source_review_UID':'d3805d7359c9321d0e48834baa9cb811bbd7c3ceb3d26bafd80252a5d954375b'},indent=2)+'\n',encoding='utf-8')
