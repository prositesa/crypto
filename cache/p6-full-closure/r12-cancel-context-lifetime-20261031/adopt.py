from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('branch','--show-current')=='claude/p6-attestd-runkinds' and not git('status','--porcelain')
assert sha(HERE/'READY.json')=='5af1a62fe11a6dfea28af7e6dbce14feccd4bad96d194da9fc4e241da3513295'
ready=load(HERE/'READY.json')
for name,pin in ready['evidence_hashes'].items():assert sha(HERE/name)==pin,name
for name,pin in ready['before_CAS'].items():assert sha(WORK/name)==pin,name
for name,pin in ready['source_pins'].items():
    assert sha(HERE/'files'/name)==pin,name
    if name not in ready['before_CAS']:assert not (WORK/name).exists(),name
readonly=load(HERE/'readonly-input-pins.json')['inputs']
for name,row in readonly.items():assert sha(WORK/name)==row['sha256'],name
static=load(HERE/'static-final.json');assert static['all_green'] is True
receipt=dict(format='p6.cancel-lifetime-parent-adoption.v1',owner='ROOT01a187fc/win-naji',source_before=git('rev-parse','HEAD'),ready_sha256=sha(HERE/'READY.json'),before_CAS=ready['before_CAS'],source_after=ready['source_pins'],readonly_inputs_held={n:r['sha256'] for n,r in readonly.items()},static_receipt_sha256=sha(HERE/'static-final.json'),static_reused_on_exact_source_and_inputs=True,source_review='Parent reviewed67line delta: cancellation blocks admission immediately, dispatched original permit held until matched cleanup, late current report is cleanup-only, UNKNOWN unchanged; no Rootfence/wire/budget change.',native='UNRUN',IR26_actual_causal_Root_witness='OPEN',phase_ready=False)
out=HERE/'parent-adoption.json';assert not out.exists();out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
for name,pin in ready['source_pins'].items():
    target=WORK/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((HERE/'files'/name).read_bytes());assert sha(target)==pin
p=WORK/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 integrated startup CURRENT CLAIM'):
        lines[i]+=' Cancellationrepair e8e50a50 nowSOURCE2ADOPTED afterimmutableREADY5af1a62/baseRuntime7534CAS/readonly14/static2held: Runtime02cd6274/newtest2bad0bc9, fouroldfunctions+threehelpers,104otherdefs/defaults/budgets andoriginalreport/ACKguards held. Canceladmissionimmediate; exactdispatched/UNKNOWNpermit retainedunrenewed, knownunsent/cleanretirednow; matchedACK/currentlateCANCELLINGreport onlycleanup, neverreport/DONE_OK/UNKNOWNrelease. New9functions/20DATAcases FIRSTnativeUNRUN; affectedold5controls unchanged/unqualifieduntilactualrun. ActualRootcausalwitness/target/SAMEreview/fullphase remainsOPEN. ParentP6adoption/tests parallelwithP5StoreReadsauthor cacheonly; user5+6ownerdecision remains.'
    if line.startswith('| P6 R12 cancellation context lifetime |'):
        lines[i]='| P6 R12 cancellation context lifetime | ROOT01a187fc / win-naji; sourceauthor completedREADY5af1a62, parentadopted | SourceRuntime02cd/newtest2bad afterbaseCAS/readonly14/statics2 held; canceladmissionimmediate, exactpermitretirement onlyaftergenuinecleanup fordispatchedwork, latecurrentreportcleanup-only/UNKNOWNheld. FIRST20DATA+actuallyaffectedold5nativeUNRUN; oldtestsnotedited. IR26sourcecompositionremedy only, actualRootcausalwitness/SAMEreview/target/fullphaseOPEN. |'
    if line.startswith('- 2026-10-30 (ROOT '):lines[i]+=' P6cancelRuntime02cd/newtest2bad SOURCEadoptedfrom5af1a62/baseCAS/readonly14/static2; FIRST20+affectedold5nativeUNRUN, actualRootIR26witness/reviewOPEN. P5StoreReads3newfilescodeauthorRUNNING/cacheonly inparallel.'
assert p.read_bytes()==original;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
names=[*ready['source_pins'],'docs/HANDOFF.md']
for a in (['git','add',*names],['git','commit','-m','fix(p6): retain dispatched STATUS context until confirmed cleanup'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps({'source':git('rev-parse','HEAD'),'adopted':list(ready['source_pins']),'native':'UNRUN','phase_ready':False}),flush=True)
