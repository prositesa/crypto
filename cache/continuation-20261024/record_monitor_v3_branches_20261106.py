from pathlib import Path
import hashlib
import json
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
helper=runpy.run_path(str(root/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
proof=root/'.cache/p6-full-closure/fixture-diag-95-127-monitor-v3/OFFLINE_PROGRESS_PREFIX_QUALIFICATION_ROOT.json'
assert hashlib.sha256(proof.read_bytes()).hexdigest()=='75bc0b385d96d06748734fbe3399540fe65594e485fed85b28275ae30156f0b4'
shared=(' ActualreviewedMonitoringV3 f6cf32642/adapter8c259949/RootIRfe0be87e CLOSED0SOURCE +checkedwrapper993b/IR7af45a2 sourceclosed. ExplicitcompositeactualPR1271356/2111Git+EXACT2observeroverlays2113/allGitfalse/ZIP57311254516cd6e53a01e51ec8f7d8af8d7f0f3f0fed3c226dce169abe9b301a. FIRSTexactfailedscopeA2PASS rawc24d4f7a8013ecda410c4bb5c9dd701e073b7a8111051119105be96428bdc33b andB1PASS raw546cc6a9fb67aaff7d47cf6f0510559b8465d9411c65199f4cdc4443c7b6ad6f. ActualnativePy3.14.8/source-image-CIDheld, threecorrectreportnodes/availabletrue/events[] intentionallysuppressedonPASS. InitialwrapperINFRA1 merelyquietpytestleadingprogressdot preserved; Rootofflineexactone-dotprefixqualification75bc0b385d96d06748734fbe3399540fe65594e485fed85b28275ae30156f0b4 changednoactualraw/source/oracle andreranNOTHING. ClassificationNONREPRODUCTION_CONTEXT_UNKNOWN/DIAGNOSTIC_UNQUALIFIED ONLY, originalwholeREDunchanged/no innercause/workerfailurecontext/COMMIT orloadcausalityproved. No unchangedisolatedGREEN replay; retainreviewedpre-unwindobserver onlyforgenuinelyrequirednewsource/currentwholecontext. No budgetincrease/assertdrop/productionrepairinvented. CurrentnativeE2 actualproducer in separatelyclaimed24pathbranch, originalsource/gates/mainmerge/full5/6 remainOPEN.')
jobs=[
    (Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO'),'4dd7d60bb1790a30e9a60c95d2ba6bfdb75c90e6','- **P5 E11 execution configuration integration CURRENT','| P5 E11 execution configuration integration |',
     'OriginalcurrentPR95 b890907020c7121d399dbff4f4eed2d1ac7a21ca/full2107GitZIP3a6f WHOLEGATE RED38c74382b58db401c6b4534187229c89ce5cdd5834add8094d04ee37caad534c: ToolsGREEN,A48650P1F/B48650P1F each1approvedSI5skip. BothOMS setupmark_sent failDB_WRITE_FAILEDfromNone BEFOREintendedoracles; innercauseUNKNOWN. All15sourcepins/HEAD/index/physicalZIP/imageheld. Oldfc356 whole48117EACH GREEN belongsoldsourceonly. PassivepostunwindA2/B1passes7b507/77c859 events[] retainedunqualified; no upgrade.'),
    (root/'.claude/worktrees/p5-financial-owner-facade','e4cc1581f9d2d9d1f7dcd56a421a415524e6118d','- **P5 E17 async native-job / financial facade goals (','| P5 E17 async financial publication ownership |',
     'OriginalcurrentPR1271356c8a941ca00a54945804ec3d42e103b6e01e9/full2111GitZIPc451 WHOLEGATE RED8a15c27c67cbbb63c0e80cdaccb257ff20e0974b34ae285ae05d0a6eda87ad43: ToolsGREEN,A48665P1F/B48666P each1approvedSI5skip. SoleAretained_job[25-10000-deadline-fill] failsnativeACKsetup Future.result0.5 waitTimeout beforetargetbody, callback-vs-schedulingcauseUNKNOWN. Allsourcephysical/HEAD/index/ZIP/imageheld. B7BOTH/ARCH20X86/IRceddb80f retainedbounded/parentsPR95-92unaccepted; no upgrade.')
]
out={}
for tree,head,now,row,original in jobs:
    text=(tree/'docs/HANDOFF.md').read_text(encoding='utf-8')
    nowline=next(x for x in text.splitlines() if x.startswith(now))
    heading=nowline.split('**',2)[1]
    description=original+shared
    replacements=[(now,'- **'+heading+'** '+description),(row,row+' Root01a187fc / win-naji; currentbranch DRAFT | '+description+' |')]
    out[str(tree)]=helper['update'](tree,head,'docs: preserve actual pre-unwind nonreproduction without upgrading whole gate',replacements,
       '- ROOT تشخيص المراقبة قبل فك المكدس انتهى بمرور الحالات الثلاث فقط، دون تكرار الخطأ أو إثبات سببه. حُفظ خلل قراءة علامة التقرير وصُحّح تقييمه من السجل نفسه دون إعادة فحص؛ البوابة الكاملة الأصلية باقية حمراء.',cleanup_root_summaries=True)
(root/'.cache/p6-full-closure/fixture-diag-95-127-monitor-v3/BRANCH_TERMINAL_RECORDS.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
