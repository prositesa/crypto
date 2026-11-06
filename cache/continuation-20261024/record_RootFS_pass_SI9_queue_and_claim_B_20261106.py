from pathlib import Path
import hashlib, json, runpy

R=Path('C:/Users/NSDAA/CRYPTO')
helpers=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
update, checked=helpers['update'],helpers['checked']
root_result=R/'.cache/p6-full-closure/ssh-maintenance-r2-3609/P6-ROOT-SSH-MAINTENANCE-R2-3609/result.json'
d=json.loads(root_result.read_text(encoding='utf-8'))
assert d['qualified'] and d['exit']==0 and d['owned_label_removed'] and d['before']==d['after']==[]
assert d['head']=='360938d9a749dd0d439107cf1b481685d6db518e'
assert d['log_sha256']=='e665e5a410a0d85a8269247e8ecd488e5b591a001e0d433492e3fe31727de532'
assert d['report']=={'status':'ROOT_MAINTENANCE_FS_ONLY_PASS','ssh_or_release_accepted':False}
ssh=('CURRENT source360938d9a749dd0d439107cf1b481685d6db518e: reviewed WHOLEfixture d9d22, production43e1 kernelc799/image4108 held. '
 'Actual RootFS R2 TERMINAL QUALIFIED_SUPPLEMENTAL_ROOT_ONLY exit0/loge665e5a410a0d85a8269247e8ecd488e5b591a001e0d433492e3fe31727de532; '
 'full2309GitZIP8f53af43/manifest75a4, runner0e72/READY1774. NativeRoot0 real filesystem/FD/UID/Core1001/os.replace groups executed: '
 'maintenance graph, prewrite fault, actual postreplace directory-fsync fault with real newPID observed, retirement-fsync refusal. '
 'Genuine module report ROOT_MAINTENANCE_FS_ONLY_PASS/ssh_or_release_accepted=false; no invented pytest count. '
 'Original RUN5/source+ZIP+image beforeAFTER/census/nlink1 all held, actual own Docker label empty before+after/removedtrue; retained tar alone not cleanup proof. '
 'R1 3c1aff remains RED/partial at eagerly constructed malformed-group fixture before refusal context; no postcommit groups were reached there. '
 'Only this constructor frontier corrected at360938, all assertions/other functions/PID3 preserved. '
 'Ordinary ARM first15 on43e1=10PASS5FAILc3bd, fixture6614 failed5-only=5PASS4546bb; original10 not replayed/no fresh15-run result. '
 'Source reviews CLOSED0; genuine SSH-only uses actual Root control/output logs, data faults hold product and unsafe Root/auth/PID retirement fails closed. '
 'Next current-input architecture/old supervisor integration and actual SSH/stop/reap/factory/mount/Clock evidence, current full gates/mutations/integrated review/verified MAIN merge/release/deploy. '
 'RootFS is bounded X86 filesystem evidence, not SSH/ARM/factory/fullphase acceptance. Claude29/31 leases held; no P0 rerun/credentials/RouterOS/LIVE/paid/product-data/laptop power action.')
si9=('CURRENT production30c3694ecd5ebd8097d706b8b1d81713186c4ac2 / docs3e737e on SAME PR106 DRAFT: reviewed root-only V2 '
 'sbxd0fefc64/server5811c676/MFcanonicalLF467399d6/testfcc547, original ledger guard exact. '
 'Old-main causal missing/empty/corrupt ARM3 allFAIL3e0149 on e5d682/full2062ZIP91608; real children exit78 before root.sock. '
 'V1 socket-ownership review7ca9 retained; V2 READYcefb9/FREEZE68b6/delta7d66 CLOSED0_SOURCE: genuine0700parent/0600flock/O_PATH+parentFD/native same-process bind, '
 'live owner refuses, stale endpoint requires ECONNREFUSED/inode check, cleanup retains replacements; malicious sameUID final-check/unlink atomicity not claimed. '
 'No Ledger/Journal/IO/KeySource/selftest/signing/side listeners/private state creation; root UID0 positive native PID admission retained, empty maintenance handlers/no init success ACK. '
 'First36 dispatch stopped PREnative at MFphysicalCRLF vs GitLF; originalraw354 preserved/exact byteinverse+233TOML rows equal. Working MF restored ONLY to existing committedLF467; no source behavior/guard relaxation. '
 'Actual first36 attempt on3e737/full2062GitZIP5e3eae17 returned BUSYexit3/ZERO TESTS, log9e53f074b4ff8c7a24396ef905fe3e48682e8db7480a0c992fdc2868dc51277f; source/archive held. '
 'Claude official train3-arm-20261106T042448Z/pid15873/pgid15870/start115955021 held .3 runner lock. '
 'UID successor owns TURN_QUEUE then FIRST36 via original router-pytest only after lock naturally free; no foreign kill/lock clearing/ad-hoc native tests/duplicate arm runs. '
 'Freeze current committed docs successor/preflight literal selectors/reservednames/sourceZIPbeforeAFTER; keep branch immutable until terminal, Root serializes main. '
 'Root-only native acceptance PENDING. Actual ROLE=sbox/RootCLI/UID1010FD3, init/import/restore/authenticated AEAD genesis/pins/state/mount binding, affected+full gates/integrated review/verified merge/release remain OPEN. '
 'Prior wholeR2 remains INFRA/RED728389 A48075P1F/Bkilled, isolated1PASS11fb unknown-cause diagnostic only. Claude SI8 later shared-file claim held; SI11/SI12 not initial5/6 blockers. No credentials/cross-import/RouterOS/LIVE/paid/productcontainer/power actions.')
b=('CLAIMED actual GoalB successor Root01a187fc / e11_integrated_review / win-naji: '
 'branch codex/p5-financial-owner-facade, temporary reviewtree .claude/worktrees/p5-financial-owner-facade; canonical owns cache/shared memory. '
 'Start latest actualmain; fetch actual PR95 docs9e1d159/sourcefc356 and PR92 currenthead, ordinary dependency merges PR95 thenPR92, preserve all3HANDOFF stages/current rows. '
 'DEPENDENCY_HELD until both parents accepted/verified MAIN; DRAFT PR to main may include parent diffs, not genuine final2file scope yet. '
 'No parent branch/main writes, rebase/reset/force or readiness shortcut. Preserve all15 PR95 d164pins and A retained_job aa965/testb5bc. '
 'Adopt ONLY reviewed financial_owner.py54ff2169eb24281ffe9a5d9afbfe111e8f06f9a0a9ac46a0b62abe298ba0da24 '
 'and WHOLEtest_financial_owner.pye18c25ac3c976b16948d5d25343532c924205a062222d3da5488743184074ea0. '
 'Historical integration-map146a captured older main/parents; requalify actual Risk/cash/durable/config/grants/package inputs after ordinary merges. '
 'Existing sourceIR74a/fixtureIR66e628 CLOSED0 reused; prototype2050 X86 first6PASS1FAILfc2a +correctedfailed1-onlyPASSb9d7 retained, no prior6 replay/fresh7GREEN/actualcommittedB/ARM transfer. '
 'Commit/push branch claim before source; source+meaningful static/AST/first current committedB7 X86 with source/archive beforeAFTER, ARM queued with Root/UID. '
 'Preserve whole financial transaction/zeroargpostcommitfence/lock order/no late writes; no duplicate genericA/stale config copies. '
 'Actual Engine/appAsyncExitStack/Risk→OMS→B→Engine/retained-pool reap before Store disposal/Guard/Recon/streams/nativeOMS10/current full gates/review/verified merges/fullE17/full5/6 remain OPEN.')
out={}
wp=R/'.claude/worktrees/p6-attestd-runkinds'
out['pr48']=update(wp,checked(wp,'git','rev-parse','HEAD'),'docs: qualify actual RootFS maintenance and PID fault proofs',[
 ('- **P6 Root SSH management continuity residual CURRENT','- **P6 Root SSH management continuity residual CURRENT (Root01a187fc / win-naji):** '+ssh),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / win-naji | '+ssh+' |')],
 '- ROOT نجح فحص RootFS المصحح فعليًا، بما فيه إخفاق الكتابة وتبديل PID ومزامنة المجلد؛ ثبت المصدر والتنظيف. هذا دليل ملفات محدود، وفحص SSH الفعلي والإطلاق ما زالا مطلوبين.')
wp=R/'.claude/worktrees/existing-ledger-startup'
out['pr106']=update(wp,checked(wp,'git','rev-parse','HEAD'),'docs: preserve zero-test router busy result and claim first SI9 native turn',[
 ('- **P6 SafeBox production bootstrap preflight CURRENT','- **P6 SafeBox production bootstrap preflight CURRENT (Root01a187fc / UID successor / win-naji; PR106DRAFT):** '+si9),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / UID successor / win-naji; PR106DRAFT | '+si9+' |')],
 '- ROOT أول محاولة36 لاختبارات الخزنة لم تبدأ لأن حاوية الفحص محجوزة لفحص كلاودي؛ حُفظت BUSY وصفر اختبارات. حجزنا الدور التالي بدون إيقاف فحصه. البوابة الحمراء السابقة محفوظة.')
out['main']=update(R,checked(R,'git','rev-parse','HEAD'),'docs: record RootFS pass and claim actual financial facade and SI9 native turn',[
 ('- **P6 Root SSH management continuity residual CURRENT','- **P6 Root SSH management continuity residual CURRENT (Root01a187fc / win-naji):** '+ssh+' Branch record '+out['pr48']+'.'),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / win-naji | '+ssh+' |'),
 ('- **P6 SafeBox production bootstrap preflight CURRENT','- **P6 SafeBox production bootstrap preflight CURRENT (Root01a187fc / UID successor / win-naji; PR106DRAFT):** '+si9+' Branch record '+out['pr106']+'.'),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / UID successor / win-naji; PR106DRAFT | '+si9+' |'),
 ('- **P5 E17 async native-job / financial facade goals CLAIM','- **P5 E17 async native-job / financial facade goals CLAIM (Root01a187fc / E11 successor / win-naji):** '+b),
 ('| P5 E17 async financial publication ownership |','| P5 E17 async financial publication ownership | Root01a187fc / E11 successor / win-naji | '+b+' |')],
 '- ROOT نجح فحص ملفات Root المصحح بأدلته. حجزنا دور فحص الخزنة بعد كلاودي، وبدأنا ملكية دمج واجهة المعاملات المالية على فرع مراجعة مستقل؛ لا قبول كامل للمرحلتين أو نشر بعد.',cleanup_root_summaries=True)
(root_result.parent/'ROOT_TERMINAL_HANDOFF_RECORD.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
