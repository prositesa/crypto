import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO')
W=B/'.claude/worktrees/wf_9d669769-6a3-9'
O=pathlib.Path(__file__).parent/'current-main84-integration'
O.mkdir(exist_ok=False)
def git(root,*args,check=True):
    p=subprocess.run(['git','-C',str(root),*args],check=check,capture_output=True)
    return p.stdout.decode('utf-8').strip()
assert not git(W,'status','--porcelain')
before=git(W,'rev-parse','HEAD'); incoming=git(B,'rev-parse','HEAD')
assert git(W,'branch','--show-current')=='claude/p6-attestd-runkinds'
review=pathlib.Path(__file__).parent/'parent-core-domain-repair/INTEGRATED-ACTUAL-CORE-DOMAIN-V2-RESULT-REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='8a232452afb751e6e606e43ae361e4189617cd26ccfa5f5de00f4bd7dec946da'
git(W,'merge','--no-commit','--no-ff','main',check=False)
conflicts=git(W,'diff','--name-only','--diff-filter=U').splitlines()
for path in conflicts:
    for stage in (1,2,3):
        p=O/f'conflict{stage}'/path;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(git(W,'show',f':{stage}:{path}',check=False),encoding='utf-8')
assert not set(conflicts)-{'docs/HANDOFF.md'},conflicts
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8'); lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 actual current-main integration CURRENT'):
        lines[i]='- **P6 actual current-main integration CURRENT (ROOT01a187fc / win-naji):** Ordinaryactualmain84union afterboundednative73ab/SAMEactualreview8a232. New5inputs: factory81/SI5echo77/fills82/journal84; exactdelta/sourcecriticalclosure must qualify BEFOREaffectedstatic/native. Prior644+430/nativepair remain their own unchanged source inputs, no automatic transfer. FullgateRED/phase/factory/P0/size/releaseOPEN; NEXT changedpackage architecture+affected scopes and SAMEinput review.'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line.replace('P6actualboundednativequeryQUALIFIED73ab/SAMEactualreview8a232closed/source+ownedcleanupheld/targetfactoryOPEN','P6actualboundednativequeryQUALIFIED73ab/SAME8a232; actualmain84integration/affectedqualificationNEXT/targetfactoryOPEN')
new='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_text(new,encoding='utf-8')
    git(root,'add','docs/HANDOFF.md')
    git(root,'commit','-m','merge: qualify actual main journal and SI5 inputs for Phase6' if root==W else 'docs: record actual main84 Phase6 dependency integration')
head=git(W,'rev-parse','HEAD')
delta=git(W,'diff','--name-status',before,head)
raw=git(W,'diff','--raw',before,head)
proof={'before':before,'incoming_main':incoming,'head':head,'actual_native_source':'3ab9010c517d5be1c150672814099ff463e48411','actual_result_sha256':'73ab8cc5a67d39297e8d9bb5e6256dbe93697c68f304fc9e05a8a1a300ad04bd','same_review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(),'delta':delta,'raw':raw,'native_transfer_claim':False,'affected_qualification_unrun':True,'phase_closed':False}
(O/'INTEGRATED-CURRENT-INPUTS.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
