from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
head=api['checked'](W,'git','rev-parse','HEAD')
assert head=='60abde459d105332a07ff2518aa62757930e41db'
paths=['deploy/router/brain_clock_probe.py','deploy/router/brain_root_policy.py','tests/unit/deploy/test_image_context.py']
pins={n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in paths}
lease={'status':'RELEASED_TO_CLAUDE_85437152_SOURCE_STACKING_ONLY',
 'source_parent':head,'source_commit':'c188074a4897459c47e576c9b9e78fe1052758f9',
 'assistant':'Claude85437152 / win-naji','goal':'Finding29 real busy-provider renewal; unblock coordinator exact-source pin chain',
 'newly_released_paths':pins,
 'constraints':['Only pin-chain changes caused by the reviewed finding29 coordinator repair in these3 paths.',
  'Keep whole test_image_context, prior assertion/control/policy/Root-owner AST; no budget, UID, mount, release trust or factory waiver.',
  'Original coordinator and whole coordinator tests remain Claude-owned; no metadata33/grants/manifest/supervisor_image edits.',
  'Use one stacked reviewable branch/PR based on published current PR48 source. Claude never pushes PR48; Root adopts by ordinary verified parent merge.',
  'No repeated GREEN on unchanged files; run changed/failed/affected source, preserve all causal failures, integrate batch review before main merge.'],
 'finding31_reack':'ALREADY_RELEASED_SOURCE_STACKING_ONLY by Root303493c0246c2f471de884296618882bccd10dd2; published operator/context parentdefa/b715+bounded4ARM, no parentacceptance. Continue existing container_checks ownership, not reserved waiting for an acceptance claim.',
 'not_accepted':['wholePR48','fullTools+A+B','Rootfactory/clock/mounts','imagebundle/classifier','routerproductiondeployment','Phases5/6']}
dest=P/'ROOT_RELEASE_FINDING29_PIN_CHAIN_20261106.json';assert not dest.exists()
dest.write_text(json.dumps(lease,indent=2)+'\n',encoding='utf-8')
lease_sha=hashlib.sha256(dest.read_bytes()).hexdigest()
doc=R/'docs/HANDOFF.md';s=doc.read_text(encoding='utf-8');lines=s.splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
current=next(x for x in lines if x.startswith(prefix))
old=current.split(':** ',1)[1]
status=old.replace('actualremedy7 job77887 queued.',
 'actualremedy7 terminal7PASS/qualifiednativeX86RootOnly/log6aa3694db1df966903692bd7ce6006b60bc6918c58dd8c13687b278e6156d5e7/retained7a7baeb1; notimage/clock/factoryacceptance.')
status=status.replace('authorv3 fixing.',
 'Root3V3 READYab470/FREEZEacf997 nowindependentdeltaIR425f30fe CLOSED0SOURCE; PREFIX01+CLAIM02 source-remediedpendingnative. ClaimedUNKNOWN/NOT_STARTED trueproducer/codec mismatch retainedaa791d asseparateOPENdebt, nevernormalizedintocleanresult.')
status=status.replace('E11completefrontierV2 READY54608564/14files50newcases, UIDcrossbootV2 READY829b0337/12files(new6; originald2dd preserved), Root3V2 READYc686fc99 stillPREFIX01 residualSTART findingOPEN perIRb55b, CLAIM02 source-remediedpendingnative;',
 'E11V2 READY54608564/14files50newcases independentIRc2e060 confirmsP2 RETAINED-PREFIX01 knownUNKNOWN.result/TERMINAL branch bypass; E11authorV3 fixing. UIDV2 READY829b/12files IRd5c124 confirmsP2 oneClockdeadline-renewal afterspentconnect; UIDauthorV3 fixing;')
status=status.replace('renewal29 pinchainrelease coordinationOPEN.',
 'renewal29 pin-only3paths RELEASED toClaude viaROOT_RELEASE_FINDING29_PIN_CHAIN_20261106.json SHA'+lease_sha+' onexact60ab parent, metadata33 untouched.')
status=status.replace('newerClaude rowreservation mustbereconciled explicitly.',
 'source-stackingrelease REACKnowledged; notreservedpendingparentacceptance.')
status=status.replace('SI12classifier absentCURRENTsource per2ab0, reusefinderpending;',
 'SI12boundedreuseauditf303c392 findsno retainedexecutableclassifier inprojectindexes/refs/sync-stateinventory; originalSI11candidate17paths+schemas/tests retainedcache, unadoptedwithhistoricalRED1563P1F, reusebeforeimplementation;')
status=status.replace('NEXT onlyfailed2+changedStore/boot whole3tests+newgrantchecks, not87replay.',
 'NEXT onlyfailed2+changedStore/boot whole3tests+newgrantchecks, not87replay; preflight20cabdce/60ab lockBUSY zeroTests preserved, queue67828 read-onlywait thenoriginalofficialrunneronce; PR48HEADmustremain60ab whilepending.')
assert status!=old
claude_prefix='- **P6 RELEASED REPAIRS CURRENT'
cl=next(x for x in lines if x.startswith(claude_prefix))
cl += ' ROOT ADDENDUM 2026-11-06: finding29 pin-only3path lease RELEASED onexactPR48 60ab via ROOT_RELEASE_FINDING29_PIN_CHAIN_20261106.json SHA'+lease_sha+'; finding31 already SOURCE_STACKING_RELEASED303493, continuewithoutwaitingforparentacceptance. Root residualKERNEL_SHA/entrypoint/PID remain Root-owned; nativelegs still notaccepted untilactualreceipt.'
row_prefix='| P6 released repairs [2][9][26,27][29] |'
row=next(x for x in lines if x.startswith(row_prefix))
row=row.replace('[29] needs Root pin release; [31] reserved', '[29] pin-only3path RELEASED60ab SHA'+lease_sha[:12]+'; [31] SOURCE_STACKING_RELEASED303493 REACK, notwaitingparentacceptance')
assert row!=next(x for x in lines if x.startswith(row_prefix))
mainhead=api['checked'](R,'git','rev-parse','HEAD')
out=api['update'](R,mainhead,'docs: record Root controls and reviews and release renewal pin chain',[
 (prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core14 / UID12 / p6Root3 / Rootserialized4 / win-naji | '+status+' |'),
 (claude_prefix,cl),(row_prefix,row)],
 '- ROOT اجتاز إصلاح نشر السياسة ضوابط Root السبعة. أُغلقت مراجعة تصحيح قارئ Root مصدرًا؛ ملاحظتا الاسترجاع الباقيتان عند صاحبيهما. سُلّمت لكلاودي سلسلة بصمات إصلاح29 وأُعيد تثبيت تسليم31، لمنع الانتظار والتعارض. فحص إصلاحي المعمارية ينتظر قفل حاوية الاختبار؛ لا قبول للمرحلتين أو نشر نهائي بعد.',cleanup_root_summaries=True)
(P/'ROOT_RESULTS_AND_CLAUDE_RELEASE29_HANDOFF_PROOF.json').write_text(json.dumps(
 {'main':out,'branch_head_held':head,'lease_sha256':lease_sha,'native_queue_session':67828,
  'branch_record_pending':'HEAD frozen for queued official affected test; update branch same terminal/source commit next'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':out,'lease_sha256':lease_sha}),flush=True)
