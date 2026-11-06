from pathlib import Path
import hashlib
import json
import runpy
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/existing-ledger-startup'
A=R/'.cache/continuation-20261024/linux-archives/P6-LEDGER-R2-MARGIN-CONTEXT-DIAGNOSTIC-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
evidence=[]
for p in A.iterdir():
    if p.is_file() and p.suffix=='.json':
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        if digest=='8881f9b7c6ef56eb8eeacaf22416171060ab4521fb979872742a916801113364':evidence.append(str(p))
assert len(evidence)==1
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 existing ledger startup precondition CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state[:state.index(' NEWPRECLAIM')]
state+=(' FIRSTisolatedR2MARGIN_TYPE x86A withEXACTunchangedpassiveplugin198c actual1PASS/4.19s/log11fb79736440f8928485c32b56436198f48bf86023397f890dbcb450df5e16b4, plugin[] =>NONREPRODUCTION_CONTEXT_UNKNOWN ONLY; originalR2A1FAIL/Bkilled unchanged. '
 'Actual0a7Git2061+ONEpluginexplicitoverlay2062/notpureGit ZIP239e7cfc/manifest135c4d69/source+ZIPbeforeAFTERheld, slot4removed/other5untouched; terminalqualification8881f9b7. Imageb04fIDobservedAFTERonly/missingBEFOREpin =>IMAGEIDENTITYUNQUALIFIED/no nativeacceptance; summaryheadunknown qualifiedONLYasexplicitbaseGitarchive+oneoverlay/sourceidentity. '
 'Firstorchestrationinvocationmissingselector preflightSTOPbeforelaunch preserved, secondactualONErunonly; no retry/wholeGREEN/diagnosticcauseupgrade. Workertraceproposalda5581 DEFERRED/notminimal. '
 'Next UIDreadonlyminimalSI9root.sock-onlySTUCK/UNRESTORED/nativeinit flow/genesisbinding scopepreflight reusesexisting430809/ce05/currentSI7298/CLAUDESI8waitingcomposition; exactsourceleasebeforecode. No sourcebehavior/budget/workerhook/callback/schedule changes/no productcontainer orpoweraction.')
repls=[(prefix,prefix+' (Root01a187fc / UID SI9 preflight / win-naji; PR106DRAFT):** '+state),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / UID SI9 preflight / win-naji; PR106DRAFT | '+state+' |')]
summary='- ROOT الحالةالمنفردة من إخفاقبوابةالخزنة لم تتكرر، وملحقالتشخيص لم يلتقطسببًا. حُفظت النتيجة وحدودبصمةالصورة؛ البوابةالأصلية باقيةحمراء وغيرمكتملة. لا إعادةللتشغيلنفسه؛ التالي تحديدإصلاحSI9 الفعلي الذييتيحroot.sock والتهيئةعندUNRESTORED دون فتحالتوقيع.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: retain passive ledger nonreproduction without upgrading full-gate RED',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record bounded ledger diagnostic limits and actual SI9 next scope',repls,summary,cleanup_root_summaries=True)
(A/'ROOT_TERMINAL_HANDOFF_RECORD.json').write_text(json.dumps({'branch':branch,'main':main,'qualification':evidence[0],'classification':'NONREPRODUCTION_CONTEXT_UNKNOWN_DIAGNOSTIC_UNQUALIFIED','phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main}),flush=True)
