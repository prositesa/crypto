from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CORE=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
def output(work,*args):
    return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
assert output(CORE,'branch','--show-current')=='codex/p6-status-intent'
assert not output(CORE,'status','--porcelain')
updates={
    '- **P6 R12 Core STATUS CURRENT':'- **P6 R12 Core STATUS CURRENT (ROOT01a187fc / win-naji; PR70 DRAFT):** BoundedCoreR12/currentSTATUSintent/cancelphysicaldebt/client86ad/strictEOF sourcee4f7216ea isnowincluded byordinarymerge305cf9be0 onPR48; PR70notmainmerged andnotclosed. Actualoriginalfirstnative15 on e4/2166/ZIPc043240d1678PASS+1FAIL preserved; exactKRconsent/clonecontrolrepairONLYonefailedtest actualPASS d669/2166/ZIPd74aef2d/resultb8b049e4, allother2164filesheld. No inventedfresh1679wholegate. RootSTATUS3/new58/pin4 retained incombinedPR48; actualcombinedCLOCKpositive on387396026/2173/ZIPde1cad7d PASS/result4d068b19 withclient86ad, strictsourceZIP/image/FD/process/custody/ownCIDcleanupheld. No installedfactory/provider/signature/ARM/P0/wholephaseclaim. NEXT continueONLYcombinedPR48runtime forSBoxSTATUSproposalCAS, Runner/actualinstalledidentity+HELLO/factory/portal/accountlifecycle, actualRoot/nativeARM/P0/fullgates/mutations/SIZE/manualclassifier/integratedreview/verifiedmainmerges/release/deploy/SI9. Oldmergereconcile/native58pendingclaims superseded; originalreceipts preserved. Effectivecontract511/Brain854c/Linux3991/SIfef0/FV6240/amendmentsunchanged/noCoreexchangewrites. NoPhase5takeover/7/8/LIVE/paid/secrets/RouterOS. Evidence .cache/p6-full-closure/{pr70-main73-integration-20261031,r12-root-clock-combined-20261031}/; canonicalpointerisonlycoordination.',
    '| P6 R12 protected Core STATUS intent |':'| P6 R12 protected Core STATUS intent | ROOT01a187fc / win-naji; PR70 DRAFT/sourcee4f7216ea integratedordinarymerge305cf9be0 intoPR48 | BOUNDEDsource/oldEOF qualificationdelivered; actual1678originalPASS+KRfailedONErepairedPASS preserved, combinedRootCLOCK4d068b19withclient86adPASS. ContinuePR48SBox/Runner/factory/currentidentity/portal/Root+ARM+P0/fullgates/review/release/deploy, notmainaccepted orfullphasecomplete. No stalebranchreconcilewaitingclaim. |',
}
for work in (CORE,WORK):
    p=work/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines()
    for prefix,value in updates.items():
        at=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(at)==1,prefix
        lines[at[0]]=value
    if work==CORE:
        at=[i for i,x in enumerate(lines) if x.startswith('- 2026-10-30 (ROOT ')];assert len(at)==1
        lines[at[0]]='- 2026-10-30 (ROOT current2026-10-31): Phase6OPEN. PR70boundedCore/strictEOF sourceincludedordinarymerge305cf9be0 intoPR48; old1678PASS+repairedONE notfreshwholegate. CombinedactualRootCLOCKpositive on3873/2173/result4d068b19PASSwithclient86ad. ContinuePR48SBox/Runner/factory/currentidentity/portal/accounts/P0/ARM/wholegates/release/deploy/SI9; sourcePR70notmainmerged.'
    assert p.read_bytes()==original;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): reconcile current Core STATUS integration state'],['git','push','origin',output(work,'branch','--show-current')]):
        subprocess.run(argv,cwd=work,check=True)
print('Root-owned Core pointers updated; no source or other owner edits.',flush=True)
